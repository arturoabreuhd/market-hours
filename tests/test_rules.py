"""The rules the README states, checked on every venue: the UNKNOWN rule, `day`/`week` against `status`,
Sundays and holiday evenings in `day`, and the documentation generated from the data."""
import datetime as dt
import json
import os
import random
import re
import subprocess
import sys

import pytest

HERE = os.path.dirname(__file__)
ROOT = os.path.join(HERE, "..")
SCRIPT = os.path.join(ROOT, "skills", "market-hours", "scripts", "market_hours.py")
sys.path.insert(0, os.path.join(ROOT, "skills", "market-hours", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from markethours.cli import STALE_DAYS  # noqa: E402
from markethours.data import load_all  # noqa: E402
from markethours.engine import DAY, MarketHoursError, ZoneInfo, local_dt, merged  # noqa: E402
from markethours.query import SHORT_PAUSE, day_view, status  # noqa: E402
import docs  # noqa: E402
import validate_data  # noqa: E402

UTC = dt.timezone.utc
V = load_all()
NY, CT = "America/New_York", "America/Chicago"
MIN = dt.timedelta(minutes=1)


def run(*args):
    r = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def unknown_rows():
    for v in V.values():
        for d, exs in sorted(v.exceptions.items()):
            for ex in exs:
                if ex.kind == "unknown":
                    yield v, ex


def span_of(v, ex):
    """UTC spans of doubt this row produces, per session, read back from the engine's own intervals."""
    a = local_dt(v.tz, ex.date, "00:00").astimezone(UTC)
    return [iv for iv in v.intervals(a - 2 * DAY, a + 3 * DAY)
            if iv.unknown and iv.trading_date == ex.date and iv.session in ex.sessions and iv.note.endswith(ex.name)]


# ---------------- the UNKNOWN rule, on every unknown row of every venue ----------------
def test_there_are_unknown_rows_and_each_names_its_clause():
    rows = list(unknown_rows())
    assert rows and all(ex.why in validate_data.WHY for _, ex in rows)


@pytest.mark.parametrize("vid,date,sessions", [(v.id, str(ex.date), "+".join(ex.sessions)) for v, ex in unknown_rows()])
def test_unknown_rule_holds_in_status_day_week_and_json(vid, date, sessions):
    v = V[vid]
    ex = next(e for e in v.exceptions[dt.date.fromisoformat(date)] if e.kind == "unknown" and "+".join(e.sessions) == sessions)
    spans = span_of(v, ex)
    assert spans, "the row produces no span of doubt"
    for iv in spans:
        mid = iv.start + (iv.end - iv.start) / 2
        ext = iv.session not in v.primary
        s = status(v, mid, extended=ext)
        local_day = mid.astimezone(v.tz).date()
        dv = day_view(v, local_day, extended=ext)
        if iv.session in v.info:
            # an info window never changes open/closed; the note must say UNKNOWN, never yes or no
            note = next(n for n in s.notes if n.startswith(v.info[iv.session]))
            assert ": UNKNOWN until" in note and ": yes" not in note and ": no" not in note
            assert any(r["iv"].unknown and r["iv"].start <= mid < r["iv"].end for r in dv.info_rows)
            wk = (iv.start - MIN).strftime("%Y-%m-%dT%H:%M:%S+00:00")
            code, out, _ = run("week", vid, "--at", wk, "--days", "2", "--tz", "UTC", "--json")
            assert any(not r["hours_known"] for r in json.loads(out)["venues"][0]["info"])
            assert "UNKNOWN" in run("week", vid, "--at", wk, "--days", "2", "--tz", "UTC")[1]
            continue
        known_now = [x for x in v.intervals(mid - DAY, mid + DAY) if not x.unknown and x.session not in v.info
                     and (ext or x.session in v.primary) and x.start <= mid < x.end]
        if known_now:
            continue  # another session with known hours is open at that moment; the answer is OPEN and that is right
        assert s.state == "unknown" and s.open is None and s.next_open is None and s.closes_at is None
        assert dv.state == "unknown" and any(r["iv"].unknown and r["iv"].start <= mid < r["iv"].end for r in dv.rows)
        # one minute before the doubt starts: never a next open that jumps over it
        before = status(v, iv.start - MIN, extended=ext)
        assert before.next_open is None or before.next_open.start < iv.start
        if before.next_open is None and before.state != "unknown":
            assert before.next_unknown is not None
        # command line: status text and JSON, day and week
        at = mid.strftime("%Y-%m-%dT%H:%M:%S+00:00")
        flags = ["--extended"] if ext else []
        code, out, _ = run("status", vid, "--at", at, "--tz", "UTC", "--json", *flags)
        j = json.loads(out)["venues"][0]
        assert j["state"] == "unknown" and j["open"] is None and j["next_open_utc"] is None
        code, out, _ = run("status", vid, "--at", at, "--tz", "UTC", *flags)
        assert "UNKNOWN" in out and "hours not in dataset sources" in out
        code, out, _ = run("day", vid, "--date", str(local_day), "--tz", "UTC", "--json", *flags)
        j = json.loads(out)["venues"][0]
        assert j["state"] == "unknown" and any(not r["hours_known"] for r in j["sessions"])
        code, out, _ = run("week", vid, "--at", (iv.start - MIN).strftime("%Y-%m-%dT%H:%M:%S+00:00"), "--days", "2",
                           "--tz", "UTC", "--json", *flags)
        assert any(not r["hours_known"] for r in json.loads(out)["venues"][0]["sessions"])


def test_validator_enforces_the_unknown_rule(tmp_path):
    d = json.load(open(os.path.join(ROOT, "skills", "market-hours", "data", "venues", "nyse_arca.json")))
    row = next(e for e in d["exceptions"] if e["kind"] == "unknown")
    del row["why"]
    p = tmp_path / "nyse_arca.json"
    p.write_text(json.dumps(d))
    assert any("needs why" in e for e in validate_data.validate(p))
    d = json.load(open(os.path.join(ROOT, "skills", "market-hours", "data", "venues", "nyse_arca.json")))
    row = next(e for e in d["exceptions"] if e["kind"] == "modified")
    row["source"]["note"] = "Start 13:00 inferred from the core close."
    p.write_text(json.dumps(d))
    assert any("must be unknown" in e for e in validate_data.validate(p))


def test_no_stale_wording_for_unknown():
    """UNKNOWN means 'not in the sources read', never 'not published by the operator' (rounds 2 and 3)."""
    for name in docs.DOCS + ["skills/market-hours/scripts/markethours/cli.py",
                             "skills/market-hours/scripts/markethours/query.py",
                             "skills/market-hours/scripts/markethours/engine.py"]:
        text = open(os.path.join(ROOT, name), encoding="utf-8").read()
        if name in ("CHANGELOG.md", "ATTACKS.md"):
            continue  # they quote the old wording when describing what changed
        assert "hours not published" not in text and "hours_published" not in text, name
    code, out, _ = run("sources")
    assert code == 0 and "not published'" not in out and "hours not published" not in out
    for v in V.values():   # every string the data can print about an unknown or unconfirmed case
        blob = json.dumps(v.raw.get("unconfirmed", [])) + json.dumps([e for e in v.raw["exceptions"] if e["kind"] == "unknown"])
        assert "not published'" not in blob and "hours not published" not in blob and "are not published yet" not in blob, v.id
    code, out, _ = run("week", "coinbase_exchange", "--at", "2026-12-04", "--days", "3", "--tz", "UTC")
    assert "not published" not in out and "(UNKNOWN)" in out and "hours not in dataset sources" in out


# ---------------- day and week say what status says, on every venue ----------------
def probe_times(v, rng, n=120):
    lo = dt.datetime.combine(v.coverage_from, dt.time(12), v.tz).astimezone(UTC) + DAY
    hi = dt.datetime.combine(v.coverage_to, dt.time(12), v.tz).astimezone(UTC) - 2 * DAY
    out = []
    for _ in range(n):
        t = lo + (hi - lo) * rng.random()
        t = t.replace(second=0, microsecond=0)
        ivs = v.intervals(t - DAY, t + DAY)
        edges = [e for iv in ivs for e in (iv.start, iv.end)]
        if edges and rng.random() < 0.7:
            e = rng.choice(edges)
            t = e + rng.choice([-MIN, dt.timedelta(0), MIN])
        if lo <= t <= hi:
            out.append(t)
    return out


def state_from_rows(rows, t):
    if any(not r["iv"].unknown and r["iv"].start <= t < r["iv"].end for r in rows):
        return "open"
    if any(r["iv"].unknown and r["iv"].start <= t < r["iv"].end for r in rows):
        return "unknown"
    return "closed"


@pytest.mark.parametrize("vid", sorted(V))
@pytest.mark.parametrize("extended", [False, True])
def test_day_and_week_imply_the_state_status_gives(vid, extended):
    v = V[vid]
    rng = random.Random(f"{vid}-{extended}")
    for t in probe_times(v, rng):
        want = status(v, t, extended=extended).state
        dv = day_view(v, t.astimezone(v.tz).date(), extended=extended)
        assert state_from_rows(dv.rows, t) == want, (vid, t, extended)
        s = status(v, t, extended=extended)
        if s.next_open is not None:   # round 5: in every state, no span of doubt before the next open it gives
            doubt = [x for x in v.intervals(t - DAY, s.next_open.start + DAY) if x.unknown and x.session not in v.info
                     and (extended or x.session in v.primary) and x.end > t and x.start < s.next_open.start]
            assert not doubt, (vid, t, extended, s.state)
        # week's list (same construction as the command)
        ivs = [iv for iv in v.intervals(t - 8 * DAY, t + 9 * DAY) if iv.session not in v.info
               and (extended or iv.session in v.primary)]
        wk = [{"iv": iv} for iv in merged(ivs) if iv.end > t and iv.start < t + DAY]
        assert state_from_rows(wk, t) == want, (vid, t, extended)


def test_week_command_matches_status_at_its_start():
    for vid, at in (("cme_equity_index", "2026-11-29T23:30:00+00:00"), ("nasdaq", "2026-12-07T02:30:00+00:00"),
                    ("lse", "2026-12-24T12:31:00+00:00"), ("kraken", "2026-11-26T08:05:00+00:00")):
        _, out, _ = run("week", vid, "--at", at, "--days", "1", "--tz", "UTC", "--extended", "--json")
        rows = json.loads(out)["venues"][0]["sessions"]
        t = dt.datetime.fromisoformat(at)
        inside = [r for r in rows if dt.datetime.fromisoformat(r["start_utc"]) <= t < dt.datetime.fromisoformat(r["end_utc"])]
        want = status(V[vid], t, extended=True).state
        got = "open" if any(r["hours_known"] for r in inside) else "unknown" if inside else "closed"
        assert got == want, (vid, at)


# ---------------- round 3, B1: Sundays, launch night and holiday evenings in `day` ----------------
SUNDAYS = [d for d in (dt.date(2026, 1, 4) + dt.timedelta(days=7 * i) for i in range(104))]


def test_day_lists_the_cme_session_that_opens_every_sunday_evening():
    v = V["cme_equity_index"]
    for d in SUNDAYS:
        dv = day_view(v, d)
        opens = status(v, local_dt(v.tz, d, "18:00"))
        if opens.state == "open":
            assert dv.state == "sessions" and "weekend" not in dv.summary, d
            assert any(r["iv"].start == local_dt(v.tz, d, "17:00").astimezone(UTC) for r in dv.rows), d
        else:  # the Sunday before a holiday with no evening session
            assert dv.state in ("no_session", "closed") or all(r["iv"].start != local_dt(v.tz, d, "17:00") for r in dv.rows)


def test_day_on_the_overnight_launch_sunday():
    for vid in ("nasdaq", "nyse_arca"):
        code, out, _ = run("day", vid, "--date", "2026-12-06", "--extended", "--tz", NY)
        assert "no session" not in out and "overnight" in out and "Sun 06 Dec 21:00 EST" in out
        assert "planned start" in out   # round 3, I1
        code, out, _ = run("day", vid, "--date", "2026-12-06", "--extended", "--tz", NY, "--json")
        j = json.loads(out)["venues"][0]
        assert j["state"] == "sessions" and j["sessions"][0]["session"] == "overnight" and "planned" in j["sessions"][0]["flag"]
        # without --extended there is no primary session, and the answer names what it left out
        code, out, _ = run("day", vid, "--date", "2026-12-06", "--tz", NY)
        assert "not counted without --extended" in out and "overnight" in out
        code, out, _ = run("day", vid, "--date", "2026-12-07", "--extended", "--tz", NY)
        assert out.count("planned start") >= 1


CME_HALT_AND_REOPEN = ["2026-01-19", "2026-02-16", "2026-05-25", "2026-09-07", "2026-11-26", "2027-01-18", "2027-02-15",
                       "2027-05-31", "2027-09-06", "2027-11-25"]


@pytest.mark.parametrize("day", CME_HALT_AND_REOPEN)
def test_day_shows_the_evening_reopening_on_cme_holidays(day):
    v = V["cme_equity_index"]
    d = dt.date.fromisoformat(day)
    dv = day_view(v, d)
    reopen = local_dt(v.tz, d, "17:00").astimezone(UTC)
    assert status(v, reopen + MIN).state == "open"
    assert any(r["iv"].start == reopen for r in dv.rows), [str(r["iv"].start) for r in dv.rows]
    assert any(r["iv"].end <= reopen for r in dv.rows)   # the part that halts before the reopening is listed too


def test_day_says_when_the_evening_session_is_cancelled():
    code, out, _ = run("day", "cme_equity_index", "--date", "2026-12-24", "--tz", CT)
    assert "no evening session on this date: 2026-12-25 is a holiday" in out
    assert status(V["cme_equity_index"], local_dt(ZoneInfo(CT), dt.date(2026, 12, 24), "18:00")).state == "closed"


def test_day_notes_belong_to_the_rows_shown():
    code, out, _ = run("day", "lse", "--date", "2026-12-31", "--tz", "Europe/London")
    assert "closing auction" not in out          # round 3, NIT 5: no note for a session that is not listed
    code, out, _ = run("day", "kraken", "--date", "2026-11-26", "--tz", "UTC")
    assert "note: unknown 08:16" not in out and "continuous (UNKNOWN) Thu 26 Nov 08:01 UTC -> Thu 26 Nov 08:16 UTC" in out


def test_day_and_week_state_their_scope():
    code, out, _ = run("day", "nyse", "--date", "2026-12-30", "--tz", NY)
    assert "ask `status --at`" in out
    code, out, _ = run("week", "nyse", "--at", "2026-12-30", "--days", "1", "--tz", NY)
    assert "does not say which or why" in out
    assert "scope" in json.loads(run("week", "nyse", "--at", "2026-12-30", "--days", "1", "--tz", NY, "--json")[1])


# ---------------- round 3, I3: the three places the rule was uneven ----------------
def test_tradexyz_price_source_is_unknown_on_us_holidays():
    v = V["tradexyz"]
    s = status(v, dt.datetime(2026, 11, 26, 12, tzinfo=ZoneInfo(NY)))
    assert s.state == "open"                                     # trading itself is 24/7
    note = next(n for n in s.notes if n.startswith("US-market reference price"))
    assert "UNKNOWN until" in note and "yes" not in note
    s = status(v, dt.datetime(2026, 11, 24, 12, tzinfo=ZoneInfo(NY)))
    assert any(": yes, until" in n for n in s.notes)
    s = status(v, dt.datetime(2026, 11, 27, 1, tzinfo=ZoneInfo(NY)))    # night after the holiday: no source gives the switch
    assert any("UNKNOWN until Fri 27 Nov 04:00" in n for n in s.notes)
    s = status(v, dt.datetime(2026, 11, 27, 10, tzinfo=ZoneInfo(NY)))
    assert any(": yes, until Fri 27 Nov 13:00" in n for n in s.notes)
    s = status(v, dt.datetime(2026, 11, 27, 14, tzinfo=ZoneInfo(NY)))   # early-close day, after 13:00
    assert any("UNKNOWN until" in n for n in s.notes)
    nyse_closed = {d for d, exs in V["nyse"].exceptions.items() if any(e.kind == "closed" for e in exs) and d >= v.coverage_from}
    assert nyse_closed and all(d in v.exceptions for d in nyse_closed)


# ---------------- round 3, I6 ----------------
def test_a_date_with_an_offset_and_no_time_is_refused_everywhere():
    for cmd in (("week", "nyse", "--at", "2026-12-30Z", "--days", "1"), ("week", "nyse", "--at", "2026-12-30+09:00"),
                ("status", "nyse", "--at", "2026-12-30Z")):
        code, out, err = run(*cmd, "--tz", "Asia/Tokyo")
        assert code == 2 and "Traceback" not in err and out == ""
    code, out, _ = run("week", "nyse", "--at", "2026-12-30T00:00Z", "--days", "1", "--tz", "Asia/Tokyo")
    assert code == 0 and "from Wed 30 Dec 09:00 JST" in out


# ---------------- documentation: nothing countable typed by hand ----------------
def test_generated_parts_of_the_docs_are_up_to_date():
    assert docs.stale_files() == [], "run: python3 tools/docs.py --write"


COUNT_WORD = (r"(?<![\d:/.-])\b(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|seventeen)\s+"
              r"(venues?|source rows?|rows?|distinct pages?|pages?|PDFs?|tests?|windows?|quotes?|citations?|markets?)\b")


@pytest.mark.parametrize("name", docs.DOCS)
def test_no_count_typed_by_hand(name):
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        pytest.skip("not present")
    text = open(path, encoding="utf-8").read()
    text = docs.GEN.sub("", text)
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    hits = [m.group(0) for m in re.finditer(COUNT_WORD, text, flags=re.I)]
    assert hits == [], f"{name}: counts outside generated blocks: {hits}"


def test_numbers_in_generated_blocks_come_from_the_data():
    b = docs.blocks()
    raw = [json.load(open(os.path.join(ROOT, "skills", "market-hours", "data", "venues", f)))
           for f in sorted(os.listdir(os.path.join(ROOT, "skills", "market-hours", "data", "venues")))]
    assert b["venue_count"] == f"{len(raw)} venues" == f"{len(V)} venues"
    n_unknown = sum(1 for d in raw for e in d["exceptions"] if e["kind"] == "unknown")
    assert sum(len(line.split("|")[4].split(",")) for line in b["unknown_table"].splitlines()[2:]) == n_unknown
    stats = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "source_stats.py")], capture_output=True, text=True).stdout
    rows, pages = re.search(r"source rows: (\d+) \((\d+) distinct pages\)", stats).groups()
    by_script = re.search(r"by script when compiled: (\d+)", stats).group(1)
    by_hand = re.search(r"checked by hand: (\d+)", stats).group(1)
    assert f"{rows} source rows on {pages} distinct pages" in b["source_counts"]
    assert f"{by_script} rows were checked by script" in b["source_counts"]
    assert f"and {by_hand} by hand" in b["source_counts"]
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    assert f"more\n  than {STALE_DAYS} days old" in readme or f"more than {STALE_DAYS} days old" in readme
    assert f"under {int(SHORT_PAUSE.total_seconds() // 60)} minutes" in open(os.path.join(ROOT, "ATTACKS.md"), encoding="utf-8").read()


def test_lock_file_has_only_pages_the_checker_fetches():
    read, manual = docs._checker_pages()
    lock = json.load(open(os.path.join(ROOT, "tools", "sources.lock.json")))
    assert set(lock) <= read and not (set(lock) & set(manual))


def test_readme_examples_are_real_output():
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    examples = docs.CONSOLE.findall(readme)
    assert len(examples) >= 6
    for cmd, shown in examples:
        assert docs.run_example(cmd) == shown, cmd


# ---------------- ATTACKS.md: every attack names a test that exists ----------------
def test_every_attack_names_tests_that_exist():
    text = open(os.path.join(ROOT, "ATTACKS.md"), encoding="utf-8").read()
    names = set(re.findall(r"`(test_[a-z0-9_]+)`", text))
    assert len(names) >= 20
    defined = set()
    for f in os.listdir(HERE):
        if f.startswith("test_") and f.endswith(".py"):
            defined |= set(re.findall(r"^def (test_[a-z0-9_]+)\(", open(os.path.join(HERE, f)).read(), flags=re.M))
    assert names <= defined, sorted(names - defined)
    rows = [line for line in text.splitlines() if re.match(r"\| (R\d|[A-Z]\d)", line)]
    assert rows and all("`test_" in r or "declared" in r.lower() or "not fixed" in r.lower() for r in rows)


# ---------------- declared limits that must be printed, and what the checker may fetch ----------------
@pytest.mark.parametrize("vid,phrase", [("bmv", "conflict"), ("cme_crypto", "CME can extend it"),
                                        ("cme_equity_index", "2027 holiday rows may still change"),
                                        ("kraken", "check status.kraken.com"), ("coinbase_exchange", "PROVISIONAL")])
def test_declared_caveats_are_printed_by_status_day_week_and_holidays(vid, phrase):
    v = V[vid]
    d = max(v.coverage_from, dt.date(2026, 12, 1))
    for cmd in (("status", vid, "--at", f"{d} 12:00"), ("day", vid, "--date", str(d)),
                ("week", vid, "--at", f"{d} 12:00", "--days", "2"), ("holidays", vid, "--year", "2026")):
        tzargs = [] if cmd[0] == "holidays" else ["--tz", "UTC"]
        code, out, _ = run(*cmd, *tzargs)
        assert phrase in out, (cmd, out[-300:])
        code, out, _ = run(*cmd, *tzargs, "--json")
        j = json.loads(out)["venues"][0]
        assert phrase in " ".join(j["notes"]) and j["data_status"] == v.status, (cmd, j.get("notes"))
    j = json.loads(run("list", "--json")[1])
    assert "Data read from official sources" in j["data"]
    assert phrase in " ".join(next(x for x in j["venues"] if x["id"] == vid)["notes"])


def test_checker_never_fetches_sites_that_forbid_or_refuse_it():
    read, manual = docs._checker_pages()
    forbidden = ("nyse.com", "nasdaq.com", "cmegroup.com", "londonstockexchange.com", "hkex.com.hk", "bmv.com.mx",
                 "kraken.com", "trade.xyz", "bolsadesantiago.com", "www.coinbase.com", "binance.com")
    assert not [u for u in read if any(h in u for h in forbidden)]
    assert all(any(h in u for h in forbidden) for u in manual)
    import check_sources
    assert "Mozilla" not in check_sources.UA and "market-hours-source-check" in check_sources.UA


# ---------------- round 4 ----------------
def test_gmt_is_refused_like_other_abbreviations(monkeypatch):
    for z in ("GMT", "gmt", "Etc/GMT", "Etc/GMT+5", "CET", "EST", "Japan"):
        code, out, err = run("status", "lse", "--at", "2026-07-15 16:15", "--tz", z)
        assert code == 2 and out == "" and "not a region time zone" in err, z
    r = subprocess.run([sys.executable, SCRIPT, "status", "lse", "--at", "2026-07-15 16:15"], capture_output=True, text=True,
                       env=dict(os.environ, TZ="GMT"))
    assert r.returncode == 2
    for z in ("UTC", "Etc/UTC", "Europe/London"):
        assert run("status", "lse", "--at", "2026-07-15 16:15", "--tz", z)[0] == 0


def test_open_answer_mentions_an_unknown_span_already_running():
    s = status(V["xetra"], dt.datetime(2026, 12, 30, 14, 2, tzinfo=ZoneInfo("Europe/Berlin")), extended=True)
    assert s.state == "open" and any("meanwhile and after extended_retail_late" in n and "hours not in this dataset's sources" in n
                                     for n in s.notes)
    assert status(V["xetra"], dt.datetime(2026, 12, 30, 14, 6, tzinfo=ZoneInfo("Europe/Berlin")), extended=True).state == "unknown"


def test_day_marks_a_half_day_whose_cut_equals_a_session_end():
    code, out, _ = run("day", "hkex", "--date", "2026-12-24", "--tz", "Asia/Hong_Kong")
    assert "early close at 12:00 Hong Kong time" in out and "afternoon" not in out.split("note:")[0]
    code, out, _ = run("day", "hkex", "--date", "2026-12-23", "--tz", "Asia/Hong_Kong")
    assert "early close" not in out


def test_sources_prints_calendar_url_and_command_must_come_first():
    code, out, _ = run("sources", "bmv")
    assert "calendar_url" in out and "https://www.bmv.com.mx" in out
    code, out, err = run("--tz", "UTC", "status", "nyse")
    assert code == 2 and "put the command first" in err


# ---------------- round 5 ----------------
@pytest.mark.parametrize("vid,at,ext,zone", [
    ("xetra", (2027, 5, 5, 12), False, "Europe/Berlin"), ("santiago", (2026, 12, 23, 12), False, "America/Santiago"),
    ("bvl", (2026, 12, 23, 12), False, "America/Lima"), ("nyse_arca", (2026, 11, 27, 12, 30), True, NY),
    ("nasdaq", (2026, 12, 24, 12), True, NY), ("kraken", (2026, 11, 26, 7), False, "UTC")])
def test_next_open_never_jumps_over_doubt_in_any_state(vid, at, ext, zone):
    t = dt.datetime(*at, tzinfo=ZoneInfo(zone))
    s = status(V[vid], t, extended=ext)
    assert s.state == "open" and s.next_open is None and s.next_unknown is not None
    assert not any("next session opens" in n for n in s.notes)
    flags = ["--extended"] if ext else []
    j = json.loads(run("status", vid, "--at", t.isoformat(), "--tz", "UTC", "--json", *flags)[1])["venues"][0]
    assert j["next_open_utc"] is None and j["next_open_local"] is None and j["next_session_hours_unknown"] is not None


def test_week_json_times_are_cut_to_the_window():
    for vid in ("tradexyz", "kraken", "hyperliquid", "cme_crypto"):
        j = json.loads(run("week", vid, "--at", "2026-12-01T00:00Z", "--days", "3", "--tz", "UTC", "--json")[1])
        lo, hi = dt.datetime(2026, 12, 1, tzinfo=UTC), dt.datetime(2026, 12, 4, tzinfo=UTC)
        for r in j["venues"][0]["sessions"] + j["venues"][0]["info"]:
            assert lo <= dt.datetime.fromisoformat(r["start_utc"]) < dt.datetime.fromisoformat(r["end_utc"]) <= hi, (vid, r)
