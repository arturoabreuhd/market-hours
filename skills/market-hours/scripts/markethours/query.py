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
    next_unknown: Optional[Interval] = None   # a session whose hours are not published comes before next_open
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
    if cur is not None:
        state = OPEN
        end_eff = next((b.end for b in bridged if b.start <= t < b.end), cur.end)
        if cov_end and end_eff >= cov_end:
            beyond = True
            notes.append(f"stays open to the end of the calendar in this dataset ({v.coverage_to}); later hours not covered")
        elif end_eff >= t + HORIZON - DAY:
            notes.append("no scheduled close in the next 21 days")
        else:
            closes_at = end_eff
            if nxt_unknown and nxt_unknown.start <= end_eff:
                notes.append(f"then {nxt_unknown.session} {nxt_unknown.start.astimezone(v.tz):%H:%M}-"
                             f"{nxt_unknown.end.astimezone(v.tz):%H:%M %Z}: hours not in this dataset's sources "
                             f"({nxt_unknown.note.split(': ', 1)[-1]})")
        if cur.note:
            notes.append(cur.note)
        half = _early_close_of_this_session(v, cur, nxt)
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
        nxt = None  # never jump over a day whose hours are not published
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
        if inside:
            notes.append(f"{label}: yes, until {inside.end.astimezone(v.tz):%a %d %b %H:%M %Z}")
        elif after:
            notes.append(f"{label}: no, until {after.start.astimezone(v.tz):%a %d %b %H:%M %Z}")
    for name in sessions_open:
        flag = v.session_flags.get(name)
        if flag and flag not in notes and state != OPEN:
            notes.append(flag)
    for iv in filter(None, [cur, cur_unknown] if (cur or cur_unknown) else [nxt, next_unknown]):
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


def _early_close_of_this_session(v: Venue, cur: Interval, nxt: Optional[Interval]) -> Optional[str]:
    """When the session now open ends at an early close of its own trading date, say so and when the next session
    starts (keyed by the session's trading date, so CME's evening session after a holiday halt is not affected)."""
    for ex in _primary_early_closes(v, cur.trading_date):
        cut = local_dt(v.tz, cur.trading_date, ex.close).astimezone(UTC)
        if cur.end <= cut + dt.timedelta(minutes=1):
            after = f"; next session opens {nxt.start.astimezone(v.tz):%a %d %b %H:%M %Z}" if nxt else ""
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
                        "open": ex.open, "sessions": ex.sessions, "source": ex.source.get("url")})
    return out
