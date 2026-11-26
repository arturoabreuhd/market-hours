"""Turns a venue's weekly schedule plus its dated exceptions into concrete open intervals.

Model (documented in data/SCHEMA.md):

* A venue has a time zone (IANA) and one or more schedule versions, each valid from a local date.
* A schedule is a list of weekly sessions: ``days`` (0 = Monday ... 6 = Sunday, the local day the
  session OPENS), ``open`` and ``close`` as local HH:MM. ``close`` <= ``open`` means the session closes
  the next local day (e.g. CME 17:00 -> 16:00). ``24:00`` means midnight at the end of the open day.
* Every session belongs to a *trading date*: the local date on which it closes (for a ``24:00``
  close, the open day). Exceptions (holidays, early closes, late opens, special sessions) are keyed by
  trading date. This is how exchanges that trade across midnight (CME) publish their holiday hours.

All arithmetic is done on aware datetimes with ``zoneinfo``; daylight-saving changes come from the
IANA database installed on the machine (or the ``tzdata`` package).
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover - Python < 3.9
    raise SystemExit("error: Python 3.9 or newer is required (zoneinfo).")

UTC = dt.timezone.utc
DAY = dt.timedelta(days=1)


class MarketHoursError(ValueError):
    """An input or data problem, reported to the user as a one-line error."""


def parse_hhmm(s: str) -> Tuple[int, int]:
    try:
        h, m = s.split(":")
        h, m = int(h), int(m)
    except Exception:
        raise MarketHoursError(f"bad time {s!r} in data (expected HH:MM)")
    if not (0 <= h <= 24 and 0 <= m < 60) or (h == 24 and m != 0):
        raise MarketHoursError(f"bad time {s!r} in data (expected HH:MM, 00:00-24:00)")
    return h, m


def parse_date(s: str) -> dt.date:
    try:
        return dt.date.fromisoformat(s)
    except Exception:
        raise MarketHoursError(f"bad date {s!r} (expected YYYY-MM-DD)")


def local_dt(tz: ZoneInfo, day: dt.date, hhmm: str) -> dt.datetime:
    """Aware datetime for a local wall-clock time. 24:00 = next day 00:00.

    Wall-clock times that do not exist (inside a spring-forward gap) are moved forward by the gap,
    which is what ``zoneinfo`` does with fold=0; no venue in the data opens inside a gap (tested).
    """
    h, m = parse_hhmm(hhmm)
    if h == 24:
        day, h = day + DAY, 0
    naive = dt.datetime(day.year, day.month, day.day, h, m)
    aware = naive.replace(tzinfo=tz)
    # normalise non-existent times through a UTC round trip
    return aware.astimezone(UTC).astimezone(tz)


@dataclass
class Session:
    name: str
    days: List[int]
    open: str
    close: str

    @property
    def overnight(self) -> bool:
        return self.close != "24:00" and parse_hhmm(self.close) <= parse_hhmm(self.open)


@dataclass
class ScheduleVersion:
    effective_from: Optional[dt.date]
    effective_to: Optional[dt.date]  # inclusive
    sessions: List[Session]
    source: dict
    # Optional: only active while another zone is (or is not) on daylight-saving time at local noon.
    # Used by venues that move their hours to stay aligned with New York (e.g. BMV).
    dst_zone: Optional[ZoneInfo] = None
    dst_state: Optional[bool] = None

    def active(self, d: dt.date) -> bool:
        if self.effective_from and d < self.effective_from:
            return False
        if self.effective_to and d > self.effective_to:
            return False
        if self.dst_zone is not None:
            noon = dt.datetime(d.year, d.month, d.day, 12, tzinfo=self.dst_zone)
            if bool(noon.dst()) != self.dst_state:
                return False
        return True


@dataclass
class Exception_:
    date: dt.date
    kind: str  # closed | early_close | late_open | modified | unknown | special
    name: str
    why: Optional[str] = None  # for kind == unknown: which clause of the UNKNOWN rule (SCHEMA.md)
    close: Optional[str] = None
    open: Optional[str] = None
    sessions: Optional[List[str]] = None  # restrict to these session names (None = all)
    special: Optional[List[dict]] = None  # for kind == special: [{name, open, close}]
    source: dict = field(default_factory=dict)


@dataclass
class Interval:
    start: dt.datetime  # UTC
    end: dt.datetime    # UTC
    session: str
    trading_date: dt.date
    note: str = ""      # e.g. "early close: Day after Thanksgiving"
    unknown: bool = False  # hours for this session on this date are not in the sources the dataset read


@dataclass
class Venue:
    id: str
    name: str
    kind: str
    tz: ZoneInfo
    tz_name: str
    primary: List[str]  # sessions that count as 'open' without --extended
    versions: List[ScheduleVersion]
    exceptions: Dict[dt.date, List[Exception_]]
    coverage_from: Optional[dt.date]
    coverage_to: Optional[dt.date]
    status: str  # "official" | "provisional"
    raw: dict
    info: Dict[str, str] = field(default_factory=dict)  # session name -> label; reported as a note, never as "open"
    session_flags: Dict[str, str] = field(default_factory=dict)  # session name -> caveat printed when it is involved
    venue_note: str = ""   # caveat printed with every answer for this venue
    data_as_of: Optional[dt.date] = None

    # ---------- building intervals ----------
    def sessions_on(self, d: dt.date) -> List[Session]:
        for v in self.versions:
            if v.active(d):
                return [s for s in v.sessions if d.weekday() in s.days]
        return []

    def raw_intervals(self, first: dt.date, last: dt.date) -> List[Interval]:
        """Regular sessions that OPEN on local dates first..last, before exceptions."""
        out = []
        d = first
        while d <= last:
            for s in self.sessions_on(d):
                start = local_dt(self.tz, d, s.open)
                if s.close == "24:00":
                    end, td = local_dt(self.tz, d, "24:00"), d
                elif s.overnight:
                    end, td = local_dt(self.tz, d + DAY, s.close), d + DAY
                else:
                    end, td = local_dt(self.tz, d, s.close), d
                out.append(Interval(start.astimezone(UTC), end.astimezone(UTC), s.name, td))
            d += DAY
        return out

    def intervals(self, start_utc: dt.datetime, end_utc: dt.datetime) -> List[Interval]:
        """Open intervals (UTC) overlapping [start_utc, end_utc], exceptions applied, sorted."""
        first = start_utc.astimezone(self.tz).date() - 2 * DAY
        last = end_utc.astimezone(self.tz).date() + DAY
        ivs = self.raw_intervals(first, last)
        out: List[Interval] = []
        for iv in ivs:
            out.extend(self._apply(iv))
        # special sessions on dates with no regular session
        d = first
        while d <= last:
            for ex in self.exceptions.get(d, []):
                if ex.kind == "special":
                    for sp in ex.special or []:
                        a = local_dt(self.tz, d, sp["open"]).astimezone(UTC)
                        b = local_dt(self.tz, d, sp["close"]).astimezone(UTC)
                        out.append(Interval(a, b, sp.get("name", self.primary[0]), d, f"special session: {ex.name}"))
            d += DAY
        out = [iv for iv in out if iv.end > start_utc and iv.start < end_utc and iv.end > iv.start]
        # Nothing is generated outside the calendar range: the tool never guesses holidays.
        if self.coverage_to:
            out = [iv for iv in out if iv.trading_date <= self.coverage_to]
        if self.coverage_from:
            out = [iv for iv in out if iv.trading_date >= self.coverage_from]
        out.sort(key=lambda iv: (iv.start, iv.session))
        return out

    def _apply(self, iv: Interval) -> List[Interval]:
        exs = [ex for ex in self.exceptions.get(iv.trading_date, [])
               if ex.sessions is None or iv.session in ex.sessions]
        for ex in exs:
            if ex.kind in ("closed", "special"):
                return []
        for ex in exs:
            if ex.kind == "early_close":
                cut = local_dt(self.tz, iv.trading_date, ex.close).astimezone(UTC)
                if cut <= iv.start:
                    return []
                if cut < iv.end:
                    iv = Interval(iv.start, cut, iv.session, iv.trading_date, f"early close: {ex.name}")
            elif ex.kind == "modified":
                a = local_dt(self.tz, iv.trading_date, ex.open).astimezone(UTC) if ex.open else iv.start
                b = local_dt(self.tz, iv.trading_date, ex.close).astimezone(UTC) if ex.close else iv.end
                if b <= a:
                    return []
                iv = Interval(a, b, iv.session, iv.trading_date, f"modified hours: {ex.name}")
            elif ex.kind == "late_open":
                st = local_dt(self.tz, iv.trading_date, ex.open).astimezone(UTC)
                if st >= iv.end:
                    return []
                if st > iv.start:
                    iv = Interval(st, iv.end, iv.session, iv.trading_date, f"late open: {ex.name}")
        # Every span of doubt applies (their union), not only the first one: the known parts around them remain.
        spans = []
        for ex in exs:
            if ex.kind == "unknown":
                a = local_dt(self.tz, iv.trading_date, ex.open).astimezone(UTC) if ex.open else iv.start
                b = local_dt(self.tz, iv.trading_date, ex.close).astimezone(UTC) if ex.close else iv.end
                spans.append((a, b, ex.name))
        if not spans:
            return [iv]
        spans.sort()
        merged_spans = []
        for a, b, name in spans:
            if merged_spans and a <= merged_spans[-1][1]:
                pa, pb, pn = merged_spans[-1]
                merged_spans[-1] = (pa, max(pb, b), pn)
            else:
                merged_spans.append((a, b, name))
        parts, cursor = [], iv.start
        for a, b, name in merged_spans:
            if a > cursor and cursor < iv.end:
                parts.append(Interval(cursor, min(a, iv.end), iv.session, iv.trading_date, iv.note))
            parts.append(Interval(a, b, iv.session, iv.trading_date, f"hours not in dataset sources: {name}", True))
            cursor = max(cursor, b)
        if cursor < iv.end:
            parts.append(Interval(cursor, iv.end, iv.session, iv.trading_date, iv.note))
        return parts


def merged(ivs: List[Interval]) -> List[Interval]:
    """Join back-to-back intervals of the same session (24/7 markets, sessions split at midnight)."""
    out: List[Interval] = []
    for iv in sorted(ivs, key=lambda x: x.start):
        if out and out[-1].session == iv.session and out[-1].unknown == iv.unknown and out[-1].end >= iv.start:
            last = out[-1]
            out[-1] = Interval(last.start, max(last.end, iv.end), last.session, last.trading_date, last.note or iv.note,
                               last.unknown)
        else:
            out.append(iv)
    return out


def load_venue(d: dict) -> Venue:
    try:
        tz = ZoneInfo(d["tz"])
    except (ZoneInfoNotFoundError, KeyError) as e:
        raise MarketHoursError(f"venue {d.get('id')!r}: unknown time zone ({e}). On Windows: pip install tzdata")
    versions = []
    for v in d["schedule"]:
        sessions = [Session(s["name"], list(s["days"]), s["open"], s["close"]) for s in v["sessions"]]
        for s in sessions:
            parse_hhmm(s.open), parse_hhmm(s.close)
        cond = v.get("while_dst_in")
        dz, ds = None, None
        if cond:
            try:
                dz, ds = ZoneInfo(cond["zone"]), bool(cond["dst"])
            except (ZoneInfoNotFoundError, KeyError) as e:
                raise MarketHoursError(f"venue {d.get('id')!r}: bad while_dst_in ({e})")
        versions.append(ScheduleVersion(
            parse_date(v["effective_from"]) if v.get("effective_from") else None,
            parse_date(v["effective_to"]) if v.get("effective_to") else None,
            sessions, v.get("source", {}), dz, ds))
    exceptions: Dict[dt.date, List[Exception_]] = {}
    for e in d.get("exceptions", []):
        ex = Exception_(parse_date(e["date"]), e["kind"], e["name"], close=e.get("close"), open=e.get("open"),
                        sessions=e.get("sessions"), special=e.get("special"), source=e.get("source", {}),
                        why=e.get("why"))
        exceptions.setdefault(ex.date, []).append(ex)
    cov = d.get("calendar_coverage") or {}
    return Venue(
        id=d["id"], name=d["name"], kind=d.get("kind", ""), tz=tz, tz_name=d["tz"],
        primary=_primary(d), versions=versions, exceptions=exceptions,
        coverage_from=parse_date(cov["from"]) if cov.get("from") else None,
        coverage_to=parse_date(cov["to"]) if cov.get("to") else None,
        status=d.get("status", "official"), raw=d, info=dict(d.get("info_sessions", {})),
        session_flags=dict(d.get("session_flags", {})), venue_note=d.get("venue_note", ""),
        data_as_of=parse_date(d["data_as_of"]) if d.get("data_as_of") else None)


def _primary(d: dict) -> List[str]:
    p = d.get("primary_sessions") or d.get("primary_session") or ["regular"]
    return [p] if isinstance(p, str) else list(p)
