"""Answers: is a venue open, closed or unknown at time t, and what comes next."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import List, Optional

from .engine import DAY, UTC, Interval, MarketHoursError, Venue, local_dt, merged

# How far ahead we look for the next open/close. Longest real closure in the data is a few days
# (Lunar New Year, Golden Week); 21 days is ample. Beyond it we say "none scheduled within 21 days".
HORIZON = dt.timedelta(days=21)

OPEN, CLOSED, UNKNOWN = "open", "closed", "unknown"


@dataclass
class Status:
    venue: Venue
    at: dt.datetime                     # UTC
    state: str                          # open | closed | unknown
    sessions_open: List[str]            # known session names open at `at` (all sessions, incl. extended)
    current: Optional[Interval]         # the counted interval containing `at` (open, or unknown)
    next_open: Optional[Interval]       # next known open, only when nothing unknown or uncovered comes first
    closes_at: Optional[dt.datetime]
    reason: str                         # why not open now, when known
    notes: List[str] = field(default_factory=list)
    next_unknown: Optional[Interval] = None   # a session whose hours are not in the sources comes before next_open
    next_pause: Optional[tuple] = None        # (start, end) of a pause under 5 minutes before closes_at
    beyond_coverage: bool = False       # the answer would need dates after the calendar in this dataset ends

    @property
    def open(self) -> Optional[bool]:
        return None if self.state == UNKNOWN else self.state == OPEN


def coverage_end(v: Venue) -> Optional[dt.datetime]:
    if not v.coverage_to:
        return None
    return dt.datetime.combine(v.coverage_to + DAY, dt.time(), v.tz).astimezone(UTC)


def check_coverage(v: Venue, t: dt.datetime) -> None:
    d = t.astimezone(v.tz).date()
    if v.coverage_from and d < v.coverage_from:
        raise MarketHoursError(
            f"{v.id}: the calendar in this dataset starts {v.coverage_from}; cannot answer for {d}.")
    if v.coverage_to and d > v.coverage_to:
        raise MarketHoursError(
            f"{v.id}: the calendar in this dataset ends {v.coverage_to}; cannot answer for {d}. "
            f"Check the operator's own calendar ({v.raw.get('calendar_url', 'see sources')}).")


def status(v: Venue, t: dt.datetime, extended: bool = False) -> Status:
    if t.tzinfo is None:
        raise MarketHoursError("internal: naive datetime")
    t = t.astimezone(UTC)
    check_coverage(v, t)
    ivs = v.intervals(t - 8 * DAY, t + HORIZON)
    info_ivs = [iv for iv in ivs if iv.session in v.info]
    ivs = [iv for iv in ivs if iv.session not in v.info]
    counted = [iv for iv in ivs if extended or iv.session in v.primary]
    known = [iv for iv in counted if not iv.unknown]
    unknown = [iv for iv in counted if iv.unknown]
    sel = _merge_all(known) if extended else merged(known)
    bridged, pauses = _bridge_short_pauses(sel)  # used only to find the next real close
    sessions_open = sorted({iv.session for iv in merged([iv for iv in ivs if not iv.unknown])
                            if iv.start <= t < iv.end})
    cur = next((iv for iv in sel if iv.start <= t < iv.end), None)
    cur_unknown = next((iv for iv in unknown if iv.start <= t < iv.end), None)
    nxt = next((iv for iv in sel if iv.start > t), None)
    nxt_unknown = next((iv for iv in unknown if iv.start > t), None)
    cov_end = coverage_end(v)

    notes: List[str] = []
    beyond = False
    closes_at = None
    next_unknown = None
    next_pause = None
    # The rule in every state: never a next open that jumps over a span whose hours are not in the sources.
    doubt_first = next((iv for iv in unknown if iv.end > t and (nxt is None or iv.start < nxt.start)), None)
    if cur is not None:
        state = OPEN
        end_eff = next((b.end for b in bridged if b.start <= t < b.end), cur.end)
        # the next open is the one after the close the answer gives (a pause under 5 minutes is not a close)
        nxt = next((iv for iv in sel if iv.start >= end_eff), None)
        doubt_first = next((iv for iv in unknown if iv.end > t and (nxt is None or iv.start < nxt.start)), None)
        if doubt_first is not None:
            next_unknown, nxt = doubt_first, None
        if nxt is None and next_unknown is None and cov_end and cov_end < t + HORIZON:
            beyond = True   # no next open to give: the calendar in this dataset ends first
        if cov_end and end_eff >= cov_end:
            beyond = True
            notes.append(f"stays open to the end of the calendar in this dataset ({v.coverage_to}); later hours not covered")
        elif end_eff >= t + HORIZON - DAY:
            notes.append("no scheduled close in the next 21 days")
        else:
            closes_at = end_eff
            nxt_unknown = next((iv for iv in unknown if iv.end > t and iv.start <= end_eff), None)
            if nxt_unknown:
                notes.append(f"{'meanwhile and after' if nxt_unknown.start <= t else 'then'} {nxt_unknown.session} {nxt_unknown.start.astimezone(v.tz):%H:%M}-"
                             f"{nxt_unknown.end.astimezone(v.tz):%H:%M %Z}: hours not in this dataset's sources "
                             f"({nxt_unknown.note.split(': ', 1)[-1]})")
        if cur.note:
            notes.append(cur.note)
        half = _early_close_of_this_session(v, cur, nxt, next_unknown)
        if half:
            notes = [n for n in notes if not n.startswith("early close")] + [half]
        for a, b in pauses:
            if t < a < (closes_at or end_eff):
                notes.append(f"brief pause {a.astimezone(v.tz):%a %H:%M}-{b.astimezone(v.tz):%H:%M %Z}")
                next_pause = (a, b)
                break
    elif cur_unknown is not None:
        state = UNKNOWN
        span = f"{cur_unknown.start.astimezone(v.tz):%H:%M}-{cur_unknown.end.astimezone(v.tz):%H:%M %Z}"
        notes.append(f"{cur_unknown.session} on {cur_unknown.trading_date}, {span}: hours not in the sources this "
                     f"dataset read ({cur_unknown.note.split(': ', 1)[-1]}); check the operator")
    else:
        state = CLOSED
    if state == UNKNOWN:
        nxt = None  # never jump over a day whose hours are not in the sources
    if state == CLOSED:
        if nxt_unknown and (nxt is None or nxt_unknown.start < nxt.start) and state == CLOSED:
            next_unknown = nxt_unknown
            nxt = None
        elif nxt is None and cov_end and cov_end < t + HORIZON:
            beyond = True
        elif nxt is not None and cov_end and nxt.start >= cov_end:
            nxt, beyond = None, True
    for name, label in v.info.items():
        m = merged([iv for iv in info_ivs if iv.session == name])
        inside = next((iv for iv in m if iv.start <= t < iv.end), None)
        after = next((iv for iv in m if iv.start > t), None)
        then = ", then not in this dataset's sources"
        if inside and inside.unknown:
            raw = next((iv for iv in info_ivs if iv.session == name and iv.unknown and iv.start <= t < iv.end), inside)
            inside = Interval(inside.start, inside.end, inside.session, inside.trading_date, raw.note, True)
            notes.append(f"{label}: UNKNOWN until {inside.end.astimezone(v.tz):%a %d %b %H:%M %Z}, not in this dataset's "
                         f"sources ({inside.note.split(': ', 1)[-1]})")
        elif inside:
            notes.append(f"{label}: yes, until {inside.end.astimezone(v.tz):%a %d %b %H:%M %Z}"
                         f"{then if after and after.unknown and after.start == inside.end else ''}")
        elif after:
            notes.append(f"{label}: no, until {after.start.astimezone(v.tz):%a %d %b %H:%M %Z}"
                         f"{then if after.unknown else ''}")
    for name in sessions_open:
        flag = v.session_flags.get(name)
        if flag and flag not in notes and state != OPEN:
            notes.append(flag)
    for iv in filter(None, [cur, cur_unknown, nxt, next_unknown]):  # what is open now and what the answer says comes next
        for part in iv.session.split("+"):
            flag = v.session_flags.get(part)
            if flag and flag not in notes:
                notes.append(flag)
    reason = ""
    if state == CLOSED:
        reason = _reason(v, t, extended)
    early = _early_close_later_today(v, t) if reason == "outside trading hours" else None
    if early:
        notes.append(early)
    if v.venue_note:
        notes.append(v.venue_note)
    return Status(v, t, state, sessions_open, cur or cur_unknown, nxt, closes_at, reason, notes,
                  next_unknown=next_unknown, next_pause=next_pause, beyond_coverage=beyond)


SHORT_PAUSE = dt.timedelta(minutes=5)  # pauses shorter than this are notes, not closes


def _bridge_short_pauses(ivs: List[Interval]):
    """Join intervals separated by a pause of 5 minutes or less (e.g. CME's 16:00-16:02 crypto maintenance):
    such a pause is reported as a note, not as a close. Returns (intervals, [(pause_start, pause_end)])."""
    out: List[Interval] = []
    pauses = []
    for iv in sorted(ivs, key=lambda x: x.start):
        if out and iv.start > out[-1].end and iv.start - out[-1].end < SHORT_PAUSE:
            last = out[-1]
            pauses.append((last.end, iv.start))
            out[-1] = Interval(last.start, max(last.end, iv.end), last.session, last.trading_date,
                               last.note or iv.note, last.unknown)
        else:
            out.append(iv)
    return out, pauses


def _merge_all(ivs: List[Interval]) -> List[Interval]:
    """For --extended: treat any known session as 'open' and join back-to-back segments."""
    out: List[Interval] = []
    for iv in sorted(ivs, key=lambda x: x.start):
        if out and out[-1].end >= iv.start:
            last = out[-1]
            out[-1] = Interval(last.start, max(last.end, iv.end), last.session + "+" + iv.session
                               if iv.session not in last.session.split("+") else last.session,
                               last.trading_date, last.note or iv.note)
        else:
            out.append(iv)
    return out


def _city(v: Venue) -> str:
    return v.tz_name.split("/")[-1].replace("_", " ")


def _primary_early_closes(v: Venue, d: dt.date):
    for ex in v.exceptions.get(d, []):
        if ex.kind == "early_close" and (ex.sessions is None or set(ex.sessions) & set(v.primary)):
            yield ex


def _reason(v: Venue, t: dt.datetime, extended: bool = False) -> str:
    local = t.astimezone(v.tz)
    d = local.date()
    for ex in v.exceptions.get(d, []):
        if ex.kind == "closed":
            return f"holiday: {ex.name}"
    for ex in ([] if extended else _primary_early_closes(v, d)):
        if t >= local_dt(v.tz, d, ex.close).astimezone(UTC):
            return f"closed early today at {ex.close} {_city(v)} time: {ex.name}"
    if any(s.overnight and (extended or s.name in v.primary) for ver in v.versions for s in ver.sessions):
        for ex in v.exceptions.get(d + DAY, []):
            if ex.kind == "closed":
                return f"no session tonight: {d + DAY} is a holiday ({ex.name})"
    if local.weekday() >= 5 and not [x for x in v.sessions_on(d) if extended or x.name in v.primary]:
        return "weekend"
    return "outside trading hours"


def _early_close_of_this_session(v: Venue, cur: Interval, nxt: Optional[Interval],
                                 doubt: Optional[Interval] = None) -> Optional[str]:
    """When the session now open ends at an early close of its own trading date, say so and when the next session
    starts (keyed by the session's trading date, so CME's evening session after a holiday halt is not affected)."""
    for ex in _primary_early_closes(v, cur.trading_date):
        cut = local_dt(v.tz, cur.trading_date, ex.close).astimezone(UTC)
        if cur.end <= cut + dt.timedelta(minutes=1):
            after = f"; next session opens {nxt.start.astimezone(v.tz):%a %d %b %H:%M %Z}" if nxt else ""
            if doubt is not None:
                after = "; what comes next is not in this dataset's sources (see the UNKNOWN span in this note)"
            return f"early close at {ex.close} {_city(v)} time: {ex.name}{after}"
    return None


def _early_close_later_today(v: Venue, t: dt.datetime) -> Optional[str]:
    d = t.astimezone(v.tz).date()
    for ex in _primary_early_closes(v, d):
        if t < local_dt(v.tz, d, ex.close).astimezone(UTC):
            return f"early close today at {ex.close} {_city(v)} time: {ex.name}"
    return None


def holidays(v: Venue, year: int) -> List[dict]:
    out = []
    for d in sorted(v.exceptions):
        if d.year != year:
            continue
        for ex in v.exceptions[d]:
            out.append({"date": d.isoformat(), "kind": ex.kind, "name": ex.name, "close": ex.close,
                        "open": ex.open, "sessions": ex.sessions, "why": ex.why,
                        "source": ex.source.get("url")})
    return out


DAY_SCOPE = ("every session open at any moment of that date, also one that started the day before or ends the day "
             "after, from the same intervals `status` uses")


@dataclass
class DayView:
    venue: Venue
    date: dt.date
    state: str                 # sessions | unknown | closed | no_session
    summary: str
    rows: List[dict]           # {"iv": Interval, "opened_before": bool, "continues_after": bool, "flag": str|None}
    info_rows: List[dict]      # same shape, for info sessions (never counted as open)
    notes: List[str]


def day_view(v: Venue, d: dt.date, extended: bool = False) -> DayView:
    """Everything open at any moment of local calendar date `d`, from the same intervals `status` uses.

    A session is listed when it overlaps [d 00:00, d+1 00:00) in the venue's zone, whatever its trading date:
    CME's Sunday 17:00 open is on Sunday's list, and so is the evening reopening on a holiday."""
    if (v.coverage_from and d < v.coverage_from) or (v.coverage_to and d > v.coverage_to):
        raise MarketHoursError(f"{v.id}: {d} is outside the calendar in this dataset ({v.coverage_from} to {v.coverage_to})")
    a = local_dt(v.tz, d, "00:00").astimezone(UTC)
    b = local_dt(v.tz, d, "24:00").astimezone(UTC)
    ivs = v.intervals(a - 3 * DAY, b + 3 * DAY)

    def rows_for(pick):
        sel = sorted([iv for iv in ivs if pick(iv)], key=lambda x: (x.start, x.session))
        joined = merged(sel)
        out = []
        for iv in sel:
            if not (iv.end > a and iv.start < b):
                continue
            m = next(j for j in joined if j.session == iv.session and j.unknown == iv.unknown
                     and j.start <= iv.start and j.end >= iv.end)
            out.append({"iv": iv, "opened_before": m.start < a, "continues_after": m.end > b,
                        "flag": v.session_flags.get(iv.session)})
        return out

    rows = rows_for(lambda iv: iv.session not in v.info and (extended or iv.session in v.primary))
    info_rows = rows_for(lambda iv: iv.session in v.info)
    closed = [ex for ex in v.exceptions.get(d, []) if ex.kind == "closed"
              and (extended or ex.sessions is None or set(ex.sessions) & set(v.primary))]
    notes: List[str] = []
    if any(r["iv"].unknown for r in rows):
        state, summary = "unknown", ("hours not in this dataset's sources for part or all of this date "
                                     "(rows marked UNKNOWN); do not read it as open or closed")
    elif rows:
        state, summary = "sessions", "at least one session is open on this date (listed below)"
    elif closed:
        state, summary = "closed", "closed: " + "; ".join(ex.name for ex in closed)
    elif d.weekday() >= 5:
        state, summary = "no_session", "no session on this date (weekend)"
    else:
        state, summary = "no_session", "no session on this date"
    if rows and closed:
        notes.append("holiday: " + "; ".join(ex.name for ex in closed) + f" (sessions that would close on {d} do not run)")
    # an evening session that normally opens on this date and is cancelled because the next date is a holiday
    opens_tonight = [s for s in v.sessions_on(d) if s.overnight and (extended or s.name in v.primary)]
    if opens_tonight:
        for ex in v.exceptions.get(d + DAY, []):
            if ex.kind == "closed" and (ex.sessions is None or {s.name for s in opens_tonight} & set(ex.sessions)):
                notes.append(f"no evening session on this date: {d + DAY} is a holiday ({ex.name})")
                break
    for ex in _primary_early_closes(v, d):
        if not any(ex.name in r["iv"].note for r in rows):
            notes.append(f"early close at {ex.close} {_city(v)} time: {ex.name} (no later primary session on this date)")
    if not extended:
        more = sorted({iv.session for iv in ivs if iv.session not in v.info and iv.session not in v.primary
                       and iv.end > a and iv.start < b})
        if more:
            notes.append("not counted without --extended, but open or listed on this date: " + ", ".join(more)
                         + " (run again with --extended)")
            notes.extend(v.session_flags[m] for m in more if m in v.session_flags)
    if v.status != "official":
        notes.append("PROVISIONAL data")
    if v.venue_note:
        notes.append(v.venue_note)
    return DayView(v, d, state, summary, rows, info_rows, notes)
