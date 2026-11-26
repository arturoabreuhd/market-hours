"""Command line: status / week / day / holidays / sources / list.

Exit codes: 0 = every venue answered; 1 = at least one venue could not answer (outside its calendar),
the others are still printed; 2 = bad input (unknown venue, unreadable time or zone).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from typing import List, Optional

from . import __version__
from .data import load_all, resolve
from .engine import DAY, UTC, MarketHoursError, ZoneInfo, ZoneInfoNotFoundError, merged
from .query import CLOSED, DAY_SCOPE, OPEN, UNKNOWN, check_coverage, coverage_end, day_view, holidays, status

STALE_DAYS = 120  # after this many days since the data was read, every answer carries a warning


class InputError(MarketHoursError):
    """Bad input from the user (exit code 2)."""


# ---------- time zones and time parsing ----------
def machine_tz_name() -> str:
    """This machine's IANA zone from TZ or /etc/localtime. If it cannot be determined (e.g. Windows), refuse
    rather than fall back to UTC: a silent wrong zone is the error this tool exists to prevent."""
    tzenv = os.environ.get("TZ", "").lstrip(":")
    if tzenv:
        return tzenv
    try:
        link = os.path.realpath("/etc/localtime")
        m = re.search(r"zoneinfo/(.+)$", link)
        if m:
            return m.group(1)
    except OSError:
        pass
    raise InputError("could not determine this machine's time zone; pass --tz with an IANA name "
                     "(e.g. --tz America/New_York)")


def _available() -> dict:
    try:
        from zoneinfo import available_timezones
        return {z.lower(): z for z in available_timezones()}
    except Exception:  # pragma: no cover
        return {}


def get_tz(name: str, what: str = "--tz") -> ZoneInfo:
    """IANA region names only, matched case-insensitively. Refused: abbreviations such as EST and fixed offsets such as
    Etc/GMT+5 (one hour off in summer for anyone who means 'New York time'), and POSIX rules such as EST5EDT."""
    n = (name or "").strip()
    n = re.sub(r"^.*?/zoneinfo/", "", n)  # TZ given as a path: /usr/share/zoneinfo/Asia/Tokyo
    if not n:
        raise InputError(f"{what}: empty time zone; use an IANA name such as America/New_York")
    canon = _available().get(n.lower(), n)
    fixed = canon.lower().startswith("etc/") and canon.lower() != "etc/utc"
    if fixed or ("/" not in canon and canon.upper() != "UTC"):
        raise InputError(f"{what}: {name!r} is not a region time zone (abbreviations, fixed offsets and POSIX rules "
                         "ignore or misstate summer time; GMT is not UK time in summer); use an IANA name such as "
                         "America/New_York, Europe/London or UTC")
    try:
        return ZoneInfo(canon)
    except (ZoneInfoNotFoundError, ValueError):
        raise InputError(f"{what}: unknown time zone {name!r} (use an IANA name such as America/New_York)")


def display_tz(args) -> ZoneInfo:
    if args.tz is not None:
        return get_tz(args.tz)
    env = os.environ.get("TZ", "").lstrip(":")
    return get_tz(machine_tz_name(), "TZ environment variable" if env else "this machine's time zone")


_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{1,2}:\d{2}(:\d{2}(\.\d{1,6})?)?)?(Z|[+-]\d{2}:?\d{2})?$")
_BARE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}(Z|[+-]\d{2}:?\d{2})?$")


def parse_at(text: Optional[str], tz: ZoneInfo, bare: str = "noon") -> dt.datetime:
    """'now', 'YYYY-MM-DD', 'YYYY-MM-DD HH:MM', or ISO 8601 with offset.

    A date without a time (`bare`): "refuse" (status: a day means a different instant in each venue's zone),
    "midnight" (start of that day in `tz`, for week) or "noon".

    A local time that happens twice (DST fall-back) or never (spring-forward gap) is an error:
    the user must give an offset, because guessing would silently shift the answer by an hour.
    """
    if text is None or text.strip().lower() == "now":
        return dt.datetime.now(UTC)
    s = text.strip()
    if not _ISO.match(s):
        raise InputError(
            f"cannot read time {text!r}. Use YYYY-MM-DD, 'YYYY-MM-DD HH:MM' or ISO 8601 with offset "
            "(e.g. 2026-12-24T12:00-05:00). Day-first formats like 24/12/2026 are not accepted on purpose.")
    if _BARE_DATE.match(s):
        if len(s) > 10:
            raise InputError(
                f"{text!r} is a date with an offset but no time. Give a time with the offset "
                f"(e.g. {s[:10]}T00:00{s[10:]}), or the date alone to start at 00:00 in --tz.")
        if bare == "refuse":
            raise InputError(
                f"{text!r} is a date without a time. A date is a different moment in each venue's time zone, so "
                f"`status` needs a time (e.g. '{s[:10]} 10:00'). For a whole trading day use: day VENUE --date {s[:10]}")
        s = s[:10] + (" 00:00" if bare == "midnight" else " 12:00")
    s2 = re.sub(r"([T ])(\d):", r"\g<1>0\2:", s.replace("Z", "+00:00"))  # 9:30 -> 09:30
    s2 = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", s2)  # +0530 -> +05:30 (Python 3.9 needs the colon)
    s2 = re.sub(r"\.(\d{1,6})", lambda m: "." + m.group(1).ljust(6, "0"), s2)  # 3.9 reads only 3 or 6 digits
    try:
        t = dt.datetime.fromisoformat(s2)
        if t.year < 1900 or t.year > 2200:
            raise ValueError("year out of the supported range 1900-2200")
        if t.tzinfo is not None:
            return t.astimezone(UTC)
        a = t.replace(tzinfo=tz, fold=0)
        b = t.replace(tzinfo=tz, fold=1)
        if a.utcoffset() != b.utcoffset():
            if a.astimezone(UTC).astimezone(tz).replace(tzinfo=None) != t:
                raise InputError(
                    f"{s} does not exist in {tz.key} (clocks jump forward). Give an offset, e.g. {s}{_fmt_off(a)}.")
            raise InputError(
                f"{s} happens twice in {tz.key} (clocks fall back). Give an offset: "
                f"{s}{_fmt_off(a)} or {s}{_fmt_off(b)}.")
        return a.astimezone(UTC)
    except InputError:
        raise
    except (ValueError, OverflowError) as e:
        raise InputError(f"invalid date/time {text!r}: {e}")


def _fmt_off(t: dt.datetime) -> str:
    off = t.utcoffset() or dt.timedelta(0)
    sign = "-" if off < dt.timedelta(0) else "+"
    off = abs(off)
    return f"{sign}{off.seconds // 3600:02d}:{(off.seconds % 3600) // 60:02d}"


def fmt(t: Optional[dt.datetime], tz: ZoneInfo) -> str:
    if t is None:
        return "-"
    return t.astimezone(tz).strftime("%a %d %b %H:%M %Z")


def _today() -> dt.date:
    return dt.date.today()


def data_line(venues) -> str:
    dates = sorted({v.data_as_of for v in venues if v.data_as_of})
    if not dates:
        return f"market-hours {__version__}"
    oldest = dates[0]
    age = (_today() - oldest).days
    warn = f" WARNING: {age} days old; exchanges change hours, check the sources." if age > STALE_DAYS else ""
    return f"Data read from official sources on {oldest} (market-hours {__version__}).{warn}"


# ---------- status ----------
def _next_text(s, tz) -> str:
    v = s.venue
    if s.state == OPEN:
        if s.closes_at:
            pause = f" (pause {s.next_pause[0].astimezone(tz):%H:%M}-{s.next_pause[1].astimezone(tz):%H:%M} first)" if s.next_pause else ""
            return f"closes {fmt(s.closes_at, tz)}{pause}"
        if s.beyond_coverage:
            return f"open past {v.coverage_to} (calendar end)"
        return "no close within 21 days"
    if s.state == UNKNOWN:
        return "hours not in dataset sources"
    if s.next_open:
        return f"opens {fmt(s.next_open.start, tz)}"
    if s.next_unknown:
        return f"next: {s.next_unknown.trading_date} hours not in sources"
    if s.beyond_coverage:
        return f"next open: after calendar end {v.coverage_to}"
    return "no open within 21 days"


def cmd_status(args, venues) -> int:
    tz = display_tz(args)
    at = parse_at(args.at, tz, bare="refuse")
    sel = resolve(venues, args.venues)
    rows, errors, uncovered = [], [], []
    for v in sel:
        try:
            rows.append(status(v, at, extended=args.extended))
        except MarketHoursError as e:
            # With no venue named (all venues), a venue outside its calendar is listed, not an error.
            (uncovered if not args.venues else errors).append((v, str(e)))
    code = 1 if errors else 0
    errors = [m for _, m in errors]
    if args.json:
        print(json.dumps({
            "at_utc": at.isoformat(), "display_tz": tz.key, "extended": args.extended,
            "data": data_line(sel), "venues": [_status_json(s) for s in rows],
            "not_covered": [{"venue": v.id, "reason": m} for v, m in uncovered], "errors": errors}, indent=2))
        return code
    for e in errors:
        print(f"error: {e}", file=sys.stderr)
    if not rows:
        print(data_line(sel), file=sys.stderr)
        return code
    print(f"At {fmt(at, tz)} ({at.strftime('%Y-%m-%d %H:%M')} UTC). Times in {tz.key}"
          f"{' (this machine, from TZ or /etc/localtime)' if args.tz is None else ''}.{' Extended hours included.' if args.extended else ''}")
    print(data_line(sel))
    print()
    w = max([len(s.venue.id) for s in rows] + [5])
    print(f"{'VENUE'.ljust(w)}  {'STATUS'.ljust(7)}  {'NEXT CHANGE'.ljust(54)}  {'VENUE LOCAL TIME'.ljust(20)}  NOTE")
    for s in rows:
        shown = [n for n in s.notes if not n.startswith("no scheduled close")]
        note = "; ".join(filter(None, [s.reason] + shown
                                + ([f"open now: {', '.join(s.sessions_open)}"] if (s.state == CLOSED and s.sessions_open) else [])
                                + (["PROVISIONAL data"] if s.venue.status != "official" else [])))
        if args.extended and s.state == OPEN and s.current:
            note = "; ".join(filter(None, [f"sessions: {s.current.session}", note]))
        print(f"{s.venue.id.ljust(w)}  {s.state.upper().ljust(7)}  {_next_text(s, tz).ljust(54)}  "
              f"{fmt(at, s.venue.tz).ljust(20)}  {note}")
    for v, m in uncovered:
        print(f"{v.id.ljust(w)}  {'-'.ljust(7)}  {'outside the calendar in this dataset'.ljust(54)}  "
              f"{fmt(at, v.tz).ljust(20)}  {m.split(': ', 1)[-1]}")
    return code


def _iso(t):
    return t.isoformat() if t else None


def _status_json(s) -> dict:
    v = s.venue
    return {
        "venue": v.id, "name": v.name, "tz": v.tz_name, "data_status": v.status,
        "data_as_of": str(v.data_as_of) if v.data_as_of else None,
        "state": s.state, "open": s.open, "sessions_open_now": s.sessions_open,
        "current_session": s.current.session if s.current else None,
        "closes_at_utc": _iso(s.closes_at),
        "brief_pause_before_close_utc": [_iso(s.next_pause[0]), _iso(s.next_pause[1])] if s.next_pause else None,
        "closes_at_local": _iso(s.closes_at.astimezone(v.tz) if s.closes_at else None),
        "next_open_utc": _iso(s.next_open.start if s.next_open else None),
        "next_open_local": _iso(s.next_open.start.astimezone(v.tz) if s.next_open else None),
        "next_open_session": s.next_open.session if s.next_open else None,
        "next_session_hours_unknown": ({"session": s.next_unknown.session,
                                              "trading_date": str(s.next_unknown.trading_date)}
                                             if s.next_unknown else None),
        "reason_closed": s.reason or None,
        "notes": s.notes + (["PROVISIONAL data"] if v.status != "official" else []),
        "beyond_calendar_in_dataset": s.beyond_coverage,
        "calendar_covers": [str(v.coverage_from) if v.coverage_from else None,
                            str(v.coverage_to) if v.coverage_to else None],
    }


def _venue_notes(v) -> list:
    """Caveats that go with every answer for a venue, in text and in JSON."""
    return (["PROVISIONAL data"] if v.status != "official" else []) + ([v.venue_note] if v.venue_note else [])


# ---------- week ----------
WEEK_SCOPE = ("sessions only, from the same intervals `status` uses: a gap means closed, UNKNOWN or past the calendar "
              "end, and `week` does not say which or why; times are cut to the window asked for; ask `status --at` for a "
              "given moment")


def cmd_week(args, venues) -> int:
    tz = display_tz(args)
    start = parse_at(args.at, tz, bare="midnight")
    end = start + args.days * DAY
    sel = resolve(venues, args.venues)
    out_json, errors = [], []
    if not args.json:
        print(data_line(sel))
        print(WEEK_SCOPE[0].upper() + WEEK_SCOPE[1:] + ".")
    for i, v in enumerate(sel):
        try:
            check_coverage(v, start)
        except MarketHoursError as e:
            errors.append(str(e))
            continue
        every = v.intervals(start - 8 * DAY, end + 8 * DAY)
        ivs = [iv for iv in every if iv.session not in v.info]
        if not args.extended:
            ivs = [iv for iv in ivs if iv.session in v.primary]
        ivs = [iv for iv in merged(ivs) if iv.end > start and iv.start < end]
        info = [iv for iv in merged([iv for iv in every if iv.session in v.info]) if iv.end > start and iv.start < end]
        cov_end = coverage_end(v)
        truncated = bool(cov_end and cov_end < end)
        if args.json:
            out_json.append({
                "venue": v.id, "data_status": v.status, "data_as_of": str(v.data_as_of) if v.data_as_of else None,
                "notes": _venue_notes(v), "calendar_ends": str(v.coverage_to) if v.coverage_to else None, "truncated_at_calendar_end": truncated,
                "sessions": [{"session": iv.session, "hours_known": not iv.unknown,
                              "opened_before_window": iv.start < start, "continues_after_window": iv.end > end,
                              "start_utc": max(iv.start, start).isoformat(), "end_utc": min(iv.end, end).isoformat(),
                              "start_local": max(iv.start, start).astimezone(v.tz).isoformat(),
                              "end_local": min(iv.end, end).astimezone(v.tz).isoformat(), "note": iv.note,
                              "flag": v.session_flags.get(iv.session)} for iv in ivs],
                "info": [{"label": v.info[iv.session], "hours_known": not iv.unknown,
                          "start_utc": max(iv.start, start).isoformat(), "end_utc": min(iv.end, end).isoformat(),
                          "note": iv.note} for iv in info]})
            continue
        print()
        print(f"{v.name} ({v.id}), {args.days} days from {fmt(start, tz)}. Times in {tz.key}; venue time in brackets.")
        for iv in ivs:
            a, b = max(iv.start, start), min(iv.end, end)
            since = " (opened earlier)" if iv.start < start else ""
            until = " (continues)" if iv.end > end else ""
            label = f"{iv.session} (UNKNOWN)" if iv.unknown else iv.session
            print(f"  {label.ljust(20)} {fmt(a, tz)} -> {fmt(b, tz)}   "
                  f"[{a.astimezone(v.tz):%a %H:%M %Z} -> {b.astimezone(v.tz):%a %H:%M %Z}]{since}{until}"
                  f"{'   ' + iv.note if iv.note else ''}"
                  f"{'   ' + v.session_flags[iv.session] if iv.session in v.session_flags else ''}")
        if not ivs:
            print("  (no sessions)")
        for iv in info:
            a, b = max(iv.start, start), min(iv.end, end)
            print(f"  info, not a session: {v.info[iv.session]}: {'UNKNOWN' if iv.unknown else 'yes'}  "
                  f"{fmt(a, tz)} -> {fmt(b, tz)}{'   ' + iv.note if iv.note else ''}")
        if truncated:
            print(f"  calendar in this dataset ends {v.coverage_to}: nothing is shown after it.")
        if v.status != "official":
            print("  PROVISIONAL data: see `sources " + v.id + "`.")
        if v.venue_note:
            print(f"  note: {v.venue_note}")
    if args.json:
        print(json.dumps({"from_utc": start.isoformat(), "days": args.days, "display_tz": tz.key,
                          "scope": WEEK_SCOPE, "data": data_line(sel), "venues": out_json, "errors": errors}, indent=2))
    else:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
    return 1 if errors else 0


# ---------- day ----------
def cmd_day(args, venues) -> int:
    """One calendar date in each venue's own zone: every session open at any moment of it, in the display zone."""
    tz = display_tz(args)
    try:
        d = dt.date.fromisoformat(args.date)
    except ValueError:
        raise InputError(f"--date must be YYYY-MM-DD, got {args.date!r}")
    sel = resolve(venues, args.venues)
    out_json, errors = [], []
    if not args.json:
        print(f"Date {d} in each venue's own time zone. Times in {tz.key}; venue time in brackets.")
        print(f"Lists {DAY_SCOPE}. For the state at one moment or the next open, ask `status --at`.")
        print(data_line(sel))

    def jrow(v, r):
        iv = r["iv"]
        return {"session": iv.session, "hours_known": not iv.unknown,
                "start_utc": iv.start.isoformat(), "end_utc": iv.end.isoformat(),
                "start_local": iv.start.astimezone(v.tz).isoformat(), "end_local": iv.end.astimezone(v.tz).isoformat(),
                "trading_date": str(iv.trading_date), "opened_before_this_date": r["opened_before"],
                "continues_after_this_date": r["continues_after"], "note": iv.note, "flag": r["flag"]}

    def trow(v, r, label):
        iv = r["iv"]
        marks = (" (open since before this date)" if r["opened_before"] else "") + \
                (" (continues past this date)" if r["continues_after"] else "")
        return (f"  {label.ljust(20)} {fmt(iv.start, tz)} -> {fmt(iv.end, tz)}   "
                f"[{iv.start.astimezone(v.tz):%a %d %b %H:%M %Z} -> {iv.end.astimezone(v.tz):%a %d %b %H:%M %Z}]{marks}"
                f"{'   ' + iv.note if iv.note else ''}{'   ' + r['flag'] if r['flag'] else ''}")

    for v in sel:
        try:
            dv = day_view(v, d, extended=args.extended)
        except MarketHoursError as e:
            errors.append(str(e))
            continue
        if args.json:
            out_json.append({"venue": v.id, "date": str(d), "state": dv.state, "summary": dv.summary,
                             "data_status": v.status, "data_as_of": str(v.data_as_of) if v.data_as_of else None,
                             "notes": dv.notes, "sessions": [jrow(v, r) for r in dv.rows],
                             "info": [dict(jrow(v, r), label=v.info[r["iv"].session]) for r in dv.info_rows]})
            continue
        print()
        print(f"{v.id} ({v.name}), {d}: {dv.summary}")
        for r in dv.rows:
            print(trow(v, r, f"{r['iv'].session} (UNKNOWN)" if r["iv"].unknown else r["iv"].session))
        for r in dv.info_rows:
            print(f"  info, not a session: {v.info[r['iv'].session]}: "
                  f"{'UNKNOWN' if r['iv'].unknown else 'yes'}")
            print(trow(v, r, "    window"))
        for n in dv.notes:
            print(f"  note: {n}")
    if args.json:
        print(json.dumps({"date": str(d), "display_tz": tz.key, "extended": args.extended, "scope": DAY_SCOPE,
                          "data": data_line(sel), "venues": out_json, "errors": errors}, indent=2))
    else:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
    return 1 if errors else 0


# ---------- holidays / sources / list ----------
def cmd_holidays(args, venues) -> int:
    if not 1900 <= args.year <= 2200:
        raise InputError("--year must be between 1900 and 2200")
    sel = resolve(venues, args.venues)
    code = 0
    out_json = []
    if not args.json:
        print(data_line(sel))
    for v in sel:
        hs = holidays(v, args.year)
        cov_years = (v.coverage_from.year, v.coverage_to.year) if v.coverage_to else None
        covered = cov_years is None or cov_years[0] <= args.year <= cov_years[1]
        if not covered:
            code = 1
        if args.json:
            out_json.append({"venue": v.id, "year": args.year, "covered": covered, "data_status": v.status,
                             "notes": _venue_notes(v),
                             "data_as_of": str(v.data_as_of) if v.data_as_of else None,
                             "calendar_covers": [str(v.coverage_from), str(v.coverage_to)] if v.coverage_to else None,
                             "days": hs})
            continue
        cov = f"calendar in dataset: {v.coverage_from} to {v.coverage_to}" if v.coverage_to else "no holiday calendar"
        print(f"{v.name} ({v.id}) {args.year} — {cov}")
        if not covered:
            print("  year not covered by this dataset")
            continue
        if v.coverage_to and (v.coverage_from > dt.date(args.year, 1, 1) or v.coverage_to < dt.date(args.year, 12, 31)):
            print(f"  only part of {args.year} is covered (see the range above)")
        for h in hs:
            extra = "".join(f" {k} {h[k]}" for k in ("open", "close") if h[k])
            if h["kind"] == "unknown":
                extra = " (hours not in dataset sources)" + extra
            only = f" ({', '.join(h['sessions'])} only)" if h["sessions"] else ""
            print(f"  {h['date']}  {h['kind']}{extra}{only}  {h['name']}")
        if not hs:
            print("  (none in the covered dates)")
        if v.status != "official":
            print("  PROVISIONAL data: see `sources " + v.id + "`.")
        if v.venue_note:
            print(f"  note: {v.venue_note}")
    if args.json:
        print(json.dumps({"year": args.year, "data": data_line(sel), "venues": out_json}, indent=2))
    return code


def cmd_sources(args, venues) -> int:
    for v in resolve(venues, args.venues):
        print(f"{v.name} ({v.id}) — data status: {v.status}; read on {v.data_as_of}")
        for ver, rawver in zip(v.versions, v.raw["schedule"]):
            rng = f"{ver.effective_from or '...'} to {ver.effective_to or '...'}"
            print(f"  schedule valid {rng}:")
            for s in rawver["sessions"]:
                src = s.get("source") or rawver.get("source") or {}
                print(f"    {s['name']} {s['open']}-{s['close']} days {s['days']}: {src.get('url')}")
                how = {"script": "text found by script in the saved page", "manual": "read by a person"}.get(src.get("check"), "?")
                if src.get("manual_check") and src.get("check") == "script":
                    how = "page saved in a browser, text found by script"
                print(f"      read {src.get('retrieved')}, {how}"
                      f"{'; page states these hours' if src.get('states_hours') else ''}"
                      f"{'; ' + src['note'] if src.get('note') else ''}")
        per_url = {}
        for d in sorted(v.exceptions):
            for ex in v.exceptions[d]:
                u = ex.source.get("url")
                if u:
                    x = per_url.setdefault(u, {"n": 0, "read": set(), "how": set()})
                    x["n"] += 1
                    x["read"].add(str(ex.source.get("retrieved")))
                    x["how"].add({"script": "text found by script in the saved page",
                                  "manual": "read by a person"}.get(ex.source.get("check"), "?"))
        for u, x in per_url.items():
            print(f"  dated rows (holidays, early closes, changed or unknown hours), {x['n']}: {u}")
            print(f"      read {', '.join(sorted(x['read']))}; {'; '.join(sorted(x['how']))}")
        for n in _venue_notes(v):
            print(f"  note: {n}")
        print("  calendar_url (where to look outside the calendar in this dataset): "
              + (v.raw.get("calendar_url") or "none in the data (a venue with no holiday calendar; see the pages above)"))
        if v.raw.get("notes"):
            print(f"  notes: {v.raw['notes']}")
        for x in v.raw.get("extra_sources", []):
            print(f"  other page cited in the notes: {x.get('url')} (read {x.get('retrieved')})")
        for n in v.raw.get("unconfirmed", []):
            print(f"  unconfirmed: {n}")
    return 0


def cmd_list(args, venues) -> int:
    if args.json:
        print(json.dumps({"data": data_line(venues.values()), "venues": [
            {"id": v.id, "name": v.name, "kind": v.kind, "tz": v.tz_name, "mic": v.raw.get("mic"),
             "data_status": v.status, "data_as_of": str(v.data_as_of), "notes": _venue_notes(v),
             "calendar": [str(v.coverage_from), str(v.coverage_to)]} for v in venues.values()]}, indent=2))
        return 0
    print(data_line(venues.values()))
    w = max(len(v.id) for v in venues.values())
    for v in sorted(venues.values(), key=lambda x: (x.kind, x.id)):
        cov = f"{v.coverage_from}..{v.coverage_to}"
        print(f"{v.id.ljust(w)}  {v.kind.ljust(10)}  {v.tz_name.ljust(20)}  {cov.ljust(22)}  {v.name}"
              f"{'  [PROVISIONAL]' if v.status != 'official' else ''}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="market-hours", description="Which markets are open now (or at a given time), and when the next open/close is. Every row in the data cites an official source.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd")

    def common(sp):
        sp.add_argument("--tz", help="IANA time zone for display and for reading --at without an offset (default: this machine's)")
        sp.add_argument("--json", action="store_true")

    s = sub.add_parser("status", help="open/closed/unknown now or at --at, with next change (default command)")
    s.add_argument("venues", nargs="*", help="venue ids, MIC codes, aliases, a kind (equities, futures, crypto, tokenized), or nothing for all")
    s.add_argument("--at", help="'now' (default), 'YYYY-MM-DD HH:MM' or ISO 8601 with offset (a date alone is refused: use `day`)")
    s.add_argument("--extended", action="store_true", help="count pre-market, after-hours, overnight sessions and auctions as open")
    common(s)

    w = sub.add_parser("week", help="list the sessions of one or more venues for the coming days")
    w.add_argument("venues", nargs="+")
    w.add_argument("--at", help="start time (default now)")
    w.add_argument("--days", type=int, default=7)
    w.add_argument("--extended", action="store_true")
    common(w)

    dy = sub.add_parser("day", help="every session open at any moment of one calendar date, per venue, in the venue's own time zone")
    dy.add_argument("venues", nargs="+")
    dy.add_argument("--date", required=True, help="YYYY-MM-DD, a calendar date in each venue's own time zone")
    dy.add_argument("--extended", action="store_true")
    common(dy)

    h = sub.add_parser("holidays", help="closures, early closes and changed hours in a year")
    h.add_argument("venues", nargs="*")
    h.add_argument("--year", type=int, default=dt.date.today().year)
    h.add_argument("--json", action="store_true")

    so = sub.add_parser("sources", help="official sources behind a venue's data")
    so.add_argument("venues", nargs="*")

    li = sub.add_parser("list", help="all venues in the dataset")
    li.add_argument("--json", action="store_true")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    commands = ("status", "week", "day", "holidays", "sources", "list")
    if not argv or (argv[0] not in commands + ("-h", "--help", "--version")):
        if any(a in commands for a in argv):
            print(f"error: put the command first: market-hours {next(a for a in argv if a in commands)} ... "
                  f"(got {argv[0]!r} before it)", file=sys.stderr)
            return 2
        argv = ["status"] + argv
    args = build_parser().parse_args(argv)
    try:
        venues = load_all()
        if args.cmd == "week" and not 1 <= args.days <= 60:
            raise InputError("--days must be between 1 and 60")
        return {"status": cmd_status, "week": cmd_week, "day": cmd_day, "holidays": cmd_holidays,
                "sources": cmd_sources, "list": cmd_list}[args.cmd](args, venues)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except MarketHoursError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2 if "unknown venue" in str(e) else 1


def run(argv: Optional[List[str]] = None) -> int:
    """main() for the entry points: a pipe closed early by the reader (`| head`) ends quietly, with no traceback."""
    try:
        code = main(argv)
        sys.stdout.flush()
        return code
    except BrokenPipeError:
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
        return 0


if __name__ == "__main__":
    sys.exit(run())
