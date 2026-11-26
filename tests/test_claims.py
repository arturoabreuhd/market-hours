"""Each universal sentence in README.md, SCHEMA.md and SKILL.md ("every", "never", "always", "all") walked across every
venue, every state (open / closed / unknown), every command and both output forms. A sentence that could not be walked
this way was reduced in the documents to what is tested here."""
import contextlib
import datetime as dt
import io
import json
import os
import random
import sys

import pytest

HERE = os.path.dirname(__file__)
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "skills", "market-hours", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from markethours import cli  # noqa: E402
from markethours.data import load_all  # noqa: E402
from markethours.engine import DAY, MarketHoursError, ZoneInfo, load_venue, local_dt  # noqa: E402
from markethours.query import day_view, status  # noqa: E402
import source_stats  # noqa: E402

UTC = dt.timezone.utc
V = load_all()
MIN = dt.timedelta(minutes=1)
DATE_LINE = "Data read from official sources on"


def call(*argv):
    """Run the command line in-process: (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as e:  # argparse
            code = e.code
    return code, out.getvalue(), err.getvalue()


def moments(v, extended):
    """One moment per state the venue can be in (open, closed, unknown), searched over its whole calendar."""
    rng = random.Random(f"claims-{v.id}-{extended}")
    lo = dt.datetime.combine(v.coverage_from, dt.time(12), v.tz).astimezone(UTC) + DAY
    hi = dt.datetime.combine(v.coverage_to, dt.time(12), v.tz).astimezone(UTC) - 3 * DAY
    found = {}
    cands = [lo + (hi - lo) * rng.random() for _ in range(60)]
    for d, exs in v.exceptions.items():       # make sure unknown spans and holidays are tried
        for ex in exs:
            a = local_dt(v.tz, d, "00:00").astimezone(UTC)
            cands += [iv.start + (iv.end - iv.start) / 2 for iv in v.intervals(a - DAY, a + 2 * DAY) if iv.unknown]
            cands.append(local_dt(v.tz, d, "03:00").astimezone(UTC))
    for t in cands:
        t = t.replace(second=0, microsecond=0)
        if not lo <= t <= hi:
            continue
        found.setdefault(status(v, t, extended=extended).state, t)
    return found


CASES = [(vid, ext, state, t) for vid in sorted(V) for ext in (False, True)
         for state, t in sorted(moments(V[vid], ext).items())]


def test_the_walk_reaches_every_state_that_exists():
    seen = {}
    for vid, ext, state, _ in CASES:
        seen.setdefault(vid, set()).add(state)
    assert all("open" in s for s in seen.values())
    has_unknown = {v.id for v in V.values() for exs in v.exceptions.values() for ex in exs
                   if ex.kind == "unknown" and not set(ex.sessions) <= set(v.info)}
    assert has_unknown and all("unknown" in seen[vid] for vid in has_unknown)
    assert sum("closed" in s for s in seen.values()) >= 10


@pytest.mark.parametrize("vid,ext,state,t", CASES, ids=[f"{c[0]}-{'ext' if c[1] else 'std'}-{c[2]}" for c in CASES])
def test_every_answer_carries_date_zone_flags_and_caveats(vid, ext, state, t):
    """README: data date, PROVISIONAL, venue note (BMV conflict, CME notes, crypto note) and the zone used go with
    every status / day / week / holidays / sources answer, in text and in JSON."""
    v = V[vid]
    at = t.strftime("%Y-%m-%dT%H:%M:%S+00:00")
    local_day = str(t.astimezone(v.tz).date())
    e = ["--extended"] if ext else []
    tz = ["--tz", "Asia/Kolkata"]
    cmds = {"status": ["status", vid, "--at", at, *e, *tz], "day": ["day", vid, "--date", local_day, *e, *tz],
            "week": ["week", vid, "--at", at, "--days", "2", *e, *tz],
            "holidays": ["holidays", vid, "--year", str(t.astimezone(v.tz).year)], "sources": ["sources", vid]}
    must = (["PROVISIONAL"] if v.status != "official" else []) + ([v.venue_note] if v.venue_note else [])
    for name, argv in cmds.items():
        code, out, err = call(*argv)
        assert code == 0 and err == "", (name, err)
        assert (DATE_LINE in out) or (name == "sources" and f"read on {v.data_as_of}" in out), name
        for m in must:
            assert m in out, (name, m)
        if name in ("status", "day", "week"):
            assert "Times in Asia/Kolkata" in out, name
        if name == "sources":
            continue
        code, out, err = call(*argv, "--json")
        j = json.loads(out)
        assert code == 0 and DATE_LINE in j["data"], name
        row = j["venues"][0]
        assert row["data_status"] == v.status and row["data_as_of"] == str(v.data_as_of), name
        for m in must:
            assert m in " | ".join(row["notes"]), (name, m)
        if name in ("status", "day", "week"):
            assert j["display_tz"] == "Asia/Kolkata"
    # the same moment gives the same state in text and JSON, and it is the state the walk expects
    j = json.loads(call(*cmds["status"], "--json")[1])["venues"][0]
    assert j["state"] == state and j["open"] == {"open": True, "closed": False, "unknown": None}[state]
    assert f" {state.upper()} " in call(*cmds["status"])[1]
    # day and week say what they are (README: "say so in their output")
    assert "ask `status --at`" in call(*cmds["day"])[1] and "scope" in json.loads(call(*cmds["day"], "--json")[1])
    assert "ask `status --at`" in call(*cmds["week"])[1] and "scope" in json.loads(call(*cmds["week"], "--json")[1])


def test_list_shows_every_venue_range_flag_and_date():
    code, out, _ = call("list")
    j = json.loads(call("list", "--json")[1])
    assert DATE_LINE in out and DATE_LINE in j["data"] and {x["id"] for x in j["venues"]} == set(V)
    for v in V.values():
        line = next(ln for ln in out.splitlines() if ln.startswith(v.id + " "))
        assert f"{v.coverage_from}..{v.coverage_to}" in line and ("[PROVISIONAL]" in line) == (v.status != "official")
        x = next(x for x in j["venues"] if x["id"] == v.id)
        assert x["calendar"] == [str(v.coverage_from), str(v.coverage_to)] and x["data_status"] == v.status
        assert (v.venue_note in x["notes"]) if v.venue_note else True


def test_status_with_nothing_named_answers_for_all_venues():
    j = json.loads(call("status", "--at", "2026-12-01T12:00Z", "--tz", "UTC", "--json")[1])
    assert {x["venue"] for x in j["venues"]} == set(V) and j["not_covered"] == [] and j["errors"] == []


def test_every_crypto_venue_has_a_maintenance_note():
    crypto = [v for v in V.values() if v.kind == "crypto"]
    assert crypto and all("maintenance" in v.venue_note for v in crypto)


# ---------------- "planned" whenever the overnight session is involved ----------------
@pytest.mark.parametrize("vid", [v.id for v in V.values() if v.session_flags])
def test_session_flag_is_printed_whenever_its_session_is_involved(vid):
    v = V[vid]
    rng = random.Random("flags-" + vid)
    lo = dt.datetime(2026, 12, 1, tzinfo=UTC)
    n = 0
    for _ in range(400):
        t = (lo + dt.timedelta(days=380) * rng.random()).replace(second=0, microsecond=0)
        for ext in (False, True):
            s = status(v, t, extended=ext)
            involved = set(s.sessions_open)
            for iv in (s.current, s.next_open, s.next_unknown):
                if iv is not None:
                    involved |= set(iv.session.split("+"))
            for name, flag in v.session_flags.items():
                if name in involved:
                    n += 1
                    assert flag in s.notes, (vid, t, ext, name)
            dv = day_view(v, t.astimezone(v.tz).date(), extended=ext)
            for r in dv.rows:
                if r["iv"].session in v.session_flags:
                    assert r["flag"] == v.session_flags[r["iv"].session]
            if not ext:   # a flagged session left out by `day` still gets its flag
                a = local_dt(v.tz, dv.date, "00:00").astimezone(UTC)
                left = {iv.session for iv in v.intervals(a - DAY, a + 2 * DAY)
                        if iv.session in v.session_flags and iv.end > a and iv.start < a + DAY}
                for name in left:
                    assert v.session_flags[name] in dv.notes, (vid, dv.date)
    assert n > 50
    code, out, _ = call("week", vid, "--at", "2026-12-06T12:00Z", "--days", "3", "--extended", "--tz", "UTC")
    for name, flag in v.session_flags.items():
        rows = [ln for ln in out.splitlines() if ln.strip().startswith(name + " ")]
        assert rows and all(flag in ln for ln in rows)
    j = json.loads(call("week", vid, "--at", "2026-12-06T12:00Z", "--days", "3", "--extended", "--tz", "UTC", "--json")[1])
    assert all(r["flag"] == v.session_flags[r["session"]] for r in j["venues"][0]["sessions"] if r["session"] in v.session_flags)


# ---------------- every row has an official source; `sources` prints each page ----------------
OPERATOR_SITES = ("nyse.com", "nasdaq.com", "cmegroup.com", "londonstockexchange.com", "deutsche-boerse.com", "jpx.co.jp",
                  "hkex.com.hk", "bmv.com.mx", "bvl.com.pe", "bolsadesantiago.com", "kraken.com", "coinbase.com",
                  "binance.com", "trade.xyz", "hyperliquid.gitbook.io")


@pytest.mark.parametrize("vid", sorted(V))
def test_every_session_and_dated_row_has_url_date_and_check_on_an_operator_site(vid):
    d = V[vid].raw
    rows = []
    for ver in d["schedule"]:
        for s in ver["sessions"]:
            rows.append(s.get("source") or ver.get("source"))
    rows += [e.get("source") for e in d["exceptions"]]
    assert rows
    for src in rows:
        assert src and src["url"].startswith("https://") and src["retrieved"] and src["check"] in ("script", "manual")
        host = src["url"].split("/")[2]
        assert any(host == s or host.endswith("." + s) for s in OPERATOR_SITES), host
    counted = []
    source_stats.walk(d, counted)
    assert len(counted) >= len(rows)
    out = call("sources", vid)[1]
    for src in rows:
        assert src["url"] in out, src["url"]
    assert out.count("read 20") >= 1 and ("text found by script" in out or "read by a person" in out)


def test_no_utc_offsets_and_no_quotes_in_the_data():
    for v in V.values():
        blob = json.dumps(v.raw)
        assert '"quote"' not in blob and "utc_offset" not in blob and '"offset"' not in blob
        for ver in v.raw["schedule"]:
            for s in ver["sessions"]:
                assert len(s["open"]) == 5 and len(s["close"]) == 5 and s["open"][2] == ":" == s["close"][2]


# ---------------- calendars: refused outside, nothing generated after the end ----------------
@pytest.mark.parametrize("vid", sorted(V))
def test_outside_its_calendar_every_command_refuses_or_says_so(vid):
    v = V[vid]
    for d in (v.coverage_to + 2 * DAY, v.coverage_from - 2 * DAY):
        at = f"{d}T12:00:00+00:00"
        for argv in (["status", vid, "--at", at], ["day", vid, "--date", str(d)], ["week", vid, "--at", at, "--days", "2"]):
            code, out, err = call(*argv, "--tz", "UTC")
            assert code == 1 and "calendar in this dataset" in err and "Traceback" not in err, argv
            code, out, err = call(*argv, "--tz", "UTC", "--json")
            j = json.loads(out)
            assert code == 1 and j["errors"] and j["venues"] == [], argv
        with pytest.raises(MarketHoursError):
            status(v, dt.datetime.fromisoformat(at))
    for year in (v.coverage_to.year + 1, v.coverage_from.year - 1):
        code, out, _ = call("holidays", vid, "--year", str(year))
        assert code == 1 and "year not covered" in out
        assert json.loads(call("holidays", vid, "--year", str(year), "--json")[1])["venues"][0]["covered"] is False
    # no interval is generated outside the range, and `week` across the end says it was cut
    end = dt.datetime.combine(v.coverage_to, dt.time(12), v.tz).astimezone(UTC)
    assert all(v.coverage_from <= iv.trading_date <= v.coverage_to for iv in v.intervals(end - 5 * DAY, end + 20 * DAY))
    start = (end - DAY).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    code, out, _ = call("week", vid, "--at", start, "--days", "5", "--tz", "UTC")
    assert code == 0 and f"calendar in this dataset ends {v.coverage_to}" in out
    j = json.loads(call("week", vid, "--at", start, "--days", "5", "--tz", "UTC", "--json")[1])["venues"][0]
    assert j["truncated_at_calendar_end"] is True
    limit = dt.datetime.combine(v.coverage_to + DAY, dt.time(), v.tz).astimezone(UTC) + DAY
    assert all(dt.datetime.fromisoformat(r["start_utc"]) < limit for r in j["sessions"])


def test_default_command_lists_uncovered_venues_and_exits_0():
    code, out, err = call("status", "--at", "2027-06-01T12:00Z", "--tz", "UTC")
    gone = [v.id for v in V.values() if v.coverage_to < dt.date(2027, 6, 1)]
    assert code == 0 and gone and all(f"{g} " in out and "outside the calendar in this dataset" in out for g in gone)
    j = json.loads(call("status", "--at", "2027-06-01T12:00Z", "--tz", "UTC", "--json")[1])
    assert {x["venue"] for x in j["not_covered"]} == set(gone) and DATE_LINE in j["data"]


# ---------------- open inclusive, close exclusive; day names what it leaves out ----------------
@pytest.mark.parametrize("vid", sorted(V))
def test_open_is_inclusive_close_is_exclusive_and_day_names_left_out_sessions(vid):
    v = V[vid]
    rng = random.Random("edges-" + vid)
    lo = dt.datetime.combine(v.coverage_from, dt.time(12), v.tz).astimezone(UTC) + DAY
    hi = dt.datetime.combine(v.coverage_to, dt.time(12), v.tz).astimezone(UTC) - 3 * DAY
    for _ in range(40):
        t = lo + (hi - lo) * rng.random()
        ivs = [iv for iv in v.intervals(t - DAY, t + DAY) if iv.session in v.primary and not iv.unknown]
        for iv in ivs:
            if not lo <= iv.start <= hi:
                continue
            assert status(v, iv.start).state == "open"
            assert status(v, iv.end - dt.timedelta(seconds=1)).state == "open"
            later = [o for o in v.intervals(iv.end - MIN, iv.end + DAY) if o.session in v.primary and not o.unknown]
            if not any(o.start <= iv.end < o.end for o in later):
                assert status(v, iv.end).state != "open"
        d = t.astimezone(v.tz).date()
        a = local_dt(v.tz, d, "00:00").astimezone(UTC)
        left = {iv.session for iv in v.intervals(a - 2 * DAY, a + 2 * DAY) if iv.session not in v.primary
                and iv.session not in v.info and iv.end > a and iv.start < a + DAY}
        note = next((n for n in day_view(v, d).notes if n.startswith("not counted without --extended")), "")
        assert all(name in note for name in left) and bool(note) == bool(left)
        shown = {r["iv"].session for r in day_view(v, d, extended=True).rows}
        assert left <= shown


def test_info_sessions_never_count_as_open():
    v = load_venue({"id": "i", "name": "i", "tz": "UTC", "primary_sessions": ["main"],
                    "info_sessions": {"window": "label"},
                    "calendar_coverage": {"from": "2026-01-01", "to": "2026-12-31"},
                    "schedule": [{"sessions": [
                        {"name": "main", "days": [0], "open": "09:00", "close": "10:00", "source": {}},
                        {"name": "window", "days": [0, 1, 2, 3, 4, 5, 6], "open": "00:00", "close": "24:00", "source": {}}]}]})
    t = dt.datetime(2026, 6, 2, 12, tzinfo=UTC)   # a Tuesday: only the info window is running
    assert status(v, t).state == "closed" and status(v, t, extended=True).state == "closed"
    assert day_view(v, t.date(), extended=True).state == "no_session"


# ---------------- time zones and times: the stated rule, on every zone in the IANA database ----------------
def test_tz_rule_on_every_iana_name():
    from zoneinfo import available_timezones
    names = sorted(available_timezones())
    assert len(names) > 300
    for name in names:
        low = name.lower()
        allowed = name == "UTC" or ("/" in name and (not low.startswith("etc/") or low == "etc/utc"))
        try:
            cli.get_tz(name)
            ok = True
        except cli.InputError:
            ok = False
        assert ok == allowed, name
    for bad in ("GMT", "EST", "CET", "Japan", "EST5EDT", "Etc/GMT+5", "Etc/GMT", "", "Nowhere/City", "+02:00"):
        code, out, err = call("status", "nyse", "--at", "2026-07-01 12:00", "--tz", bad)
        assert code == 2 and out == "" and "Traceback" not in err, bad


@pytest.mark.parametrize("zone,gap,twice", [
    ("America/New_York", "2026-03-08 02:30", "2026-11-01 01:30"), ("America/Chicago", "2027-03-14 02:30", "2027-11-07 01:30"),
    ("Europe/London", "2026-03-29 01:30", "2026-10-25 01:30"), ("Europe/Berlin", "2027-03-28 02:30", "2027-10-31 02:30"),
    ("America/Santiago", "2026-09-06 00:30", "2026-04-04 23:30"), ("Australia/Lord_Howe", "2026-10-04 02:15", "2026-04-05 01:45")])
def test_a_local_time_that_never_happens_or_happens_twice_is_refused(zone, gap, twice):
    for cmd in ("status", "week"):
        for text, word in ((gap, "does not exist"), (twice, "happens twice")):
            code, out, err = call(cmd, "nyse", "--at", text, "--tz", zone)
            assert code == 2 and word in err and out == "", (cmd, text, err)
    for text in ("24/12/2026", "24-12-2026 10:00", "2026-12-24", "2026-12-24Z", "yesterday"):
        assert call("status", "nyse", "--at", text, "--tz", zone)[0] == 2, text


def test_exit_codes_0_1_2():
    assert call("status", "nyse", "lse", "--at", "2026-12-01T12:00Z", "--tz", "UTC")[0] == 0
    assert call("status", "nyse", "bmv", "--at", "2027-02-01T12:00Z", "--tz", "UTC")[0] == 1
    code, out, _ = call("status", "nyse", "bmv", "--at", "2027-02-01T12:00Z", "--tz", "UTC")
    assert "nyse" in out                                  # the others are still printed
    assert call("holidays", "bmv", "--year", "2027")[0] == 1
    for bad in (["status", "nowhere"], ["status", "nyse", "--at", "nonsense"], ["status", "nyse", "--tz", "EST"],
                ["day", "nyse", "--date", "30/12/2026"], ["week", "nyse", "--days", "0"], ["week", "nyse", "--days", "61"]):
        assert call(*bad)[0] == 2, bad


# ---------------- round 6 ----------------
@pytest.mark.parametrize("vid", sorted(V))
def test_sources_prints_notes_extra_pages_and_a_calendar_line_for_every_venue(vid):
    v = V[vid]
    out = call("sources", vid)[1]
    assert "calendar_url (where to look outside the calendar in this dataset): " in out
    if v.raw.get("calendar_url"):
        assert v.raw["calendar_url"] in out
    else:
        assert "none in the data" in out
    if v.raw.get("notes"):
        assert v.raw["notes"] in out
    counted = []
    source_stats.walk(v.raw, counted)
    for src in counted:                       # every page counted in the README is printed by `sources`
        assert src["url"] in out, src["url"]
    if vid == "hkex":
        assert "Rule 501A" in out


@pytest.mark.parametrize("vid", sorted(V))
@pytest.mark.parametrize("ext", [False, True])
def test_next_open_is_never_before_the_close_given(vid, ext):
    v = V[vid]
    rng = random.Random(f"order-{vid}-{ext}")
    lo = dt.datetime.combine(v.coverage_from, dt.time(12), v.tz).astimezone(UTC) + DAY
    hi = dt.datetime.combine(v.coverage_to, dt.time(12), v.tz).astimezone(UTC) - 3 * DAY
    for _ in range(150):
        t = (lo + (hi - lo) * rng.random()).replace(second=0, microsecond=0)
        s = status(v, t, extended=ext)
        if s.next_open is not None:
            assert s.next_open.start > t
            if s.state == "open":
                assert s.closes_at is not None and s.next_open.start >= s.closes_at, (vid, t, ext)
                # and nothing known opens between that close and the next open given
                between = [iv for iv in v.intervals(t, s.next_open.start + DAY) if not iv.unknown and iv.session not in v.info
                           and (ext or iv.session in v.primary) and s.closes_at <= iv.start < s.next_open.start]
                assert not between, (vid, t, ext)
    j = json.loads(call("status", "cme_crypto", "--at", "2026-12-02T15:00-06:00", "--tz", "UTC", "--json")[1])["venues"][0]
    assert j["closes_at_local"].startswith("2026-12-05T02:00") and j["next_open_local"].startswith("2026-12-05T04:00")


def test_venue_time_bracket_names_the_zone_at_each_end():
    out = call("week", "cme_crypto", "--at", "2027-03-13T12:00Z", "--days", "2", "--tz", "UTC")[1]
    assert "[Sat 06:00 CST -> Mon 07:00 CDT]" in out
    out = call("day", "tradexyz", "--date", "2027-03-14", "--tz", "UTC")[1]
    assert "[Sun 14 Mar 00:00 EST -> Mon 15 Mar 00:00 EDT]" in out


def test_stale_data_warning_appears_after_the_limit_in_every_command(monkeypatch):
    oldest = min(v.data_as_of for v in V.values())
    cmds = (["status", "nyse", "--at", "2026-12-01T12:00Z", "--tz", "UTC"], ["day", "nyse", "--date", "2026-12-01", "--tz", "UTC"],
            ["week", "nyse", "--at", "2026-12-01T12:00Z", "--tz", "UTC"], ["holidays", "nyse", "--year", "2026"], ["list"])
    for days, expected in ((cli.STALE_DAYS, False), (cli.STALE_DAYS + 1, True)):
        monkeypatch.setattr(cli, "_today", lambda d=days: oldest + dt.timedelta(days=d))
        for argv in cmds:
            assert ("WARNING" in call(*argv)[1]) == expected, (days, argv)
            assert ("WARNING" in json.loads(call(*argv, "--json")[1])["data"]) == expected, (days, argv)
        code, out, err = call("status", "bmv", "--at", "2027-03-01T12:00Z", "--tz", "UTC")
        assert code == 1 and ("WARNING" in err) == expected


def test_open_on_the_last_covered_day_says_the_calendar_ends():
    j = json.loads(call("status", "hkex", "--at", "2027-12-31T11:00+08:00", "--tz", "UTC", "--json")[1])["venues"][0]
    assert j["state"] == "open" and j["next_open_utc"] is None and j["beyond_calendar_in_dataset"] is True


def test_a_pipe_closed_early_gives_no_traceback():
    import subprocess
    script = os.path.join(ROOT, "skills", "market-hours", "scripts", "market_hours.py")
    for _ in range(5):
        r = subprocess.run(f'"{sys.executable}" "{script}" sources | head -1', shell=True, capture_output=True, text=True)
        assert r.stderr == "" and r.stdout.count("\n") == 1
