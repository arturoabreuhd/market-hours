"""The shipped dataset: holidays and early closes of 2026-2027, daylight-saving changes, and edge cases.

Each expected value below was checked against the official source cited in the venue file.
"""
import datetime as dt
import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(__file__)
ROOT = os.path.join(HERE, "..")
SCRIPT = os.path.join(ROOT, "skills", "market-hours", "scripts", "market_hours.py")
sys.path.insert(0, os.path.join(ROOT, "skills", "market-hours", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from markethours.data import load_all, resolve  # noqa: E402
from markethours.engine import MarketHoursError, ZoneInfo  # noqa: E402
from markethours.query import status  # noqa: E402
import validate_data  # noqa: E402

UTC = dt.timezone.utc
V = load_all()


def at(zone, *a):
    return dt.datetime(*a, tzinfo=ZoneInfo(zone))


def st(venue, zone, *a, extended=False):
    return status(V[venue], at(zone, *a), extended=extended)


def utc(*a):
    return dt.datetime(*a, tzinfo=UTC)


def test_dataset_validates():
    assert validate_data.main() == 0


# ---------------- United States ----------------
NY = "America/New_York"


US_CLOSED = ["2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03",
             "2026-09-07", "2026-11-26", "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26",
             "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24"]


@pytest.mark.parametrize("day", US_CLOSED)
@pytest.mark.parametrize("venue", ["nyse", "nasdaq", "nyse_arca"])
def test_us_full_holidays(venue, day):
    y, m, d = map(int, day.split("-"))
    s = st(venue, NY, y, m, d, 11)
    assert not s.open and s.reason.startswith("holiday")


@pytest.mark.parametrize("venue", ["nyse", "nasdaq", "nyse_arca"])
@pytest.mark.parametrize("day", [(2026, 11, 27), (2026, 12, 24), (2027, 11, 26)])
def test_us_early_closes_at_1pm(venue, day):
    s = st(venue, NY, *day, 12, 59)
    assert s.open and s.closes_at == at(NY, *day, 13).astimezone(UTC)
    assert not st(venue, NY, *day, 13, 0).open


def test_us_no_early_close_on_july_2_2026_or_dec_23_2027():
    assert st("nyse", NY, 2026, 7, 2, 15).open
    assert st("nyse", NY, 2027, 12, 23, 15).open


def test_nyse_dst_2026_and_2027():
    # 09:30 New York in UTC: 14:30 in winter, 13:30 in summer. Switches: 8 Mar / 1 Nov 2026, 14 Mar / 7 Nov 2027.
    assert st("nyse", NY, 2026, 3, 6, 10).current.start == utc(2026, 3, 6, 14, 30)
    assert st("nyse", NY, 2026, 3, 9, 10).current.start == utc(2026, 3, 9, 13, 30)
    assert st("nyse", NY, 2026, 10, 30, 10).current.start == utc(2026, 10, 30, 13, 30)
    assert st("nyse", NY, 2026, 11, 2, 10).current.start == utc(2026, 11, 2, 14, 30)
    assert st("nyse", NY, 2027, 3, 12, 10).current.start == utc(2027, 3, 12, 14, 30)
    assert st("nyse", NY, 2027, 3, 15, 10).current.start == utc(2027, 3, 15, 13, 30)
    assert st("nyse", NY, 2027, 11, 8, 10).current.start == utc(2027, 11, 8, 14, 30)


def test_overnight_session_starts_sunday_6_dec_2026():
    for venue in ("nasdaq", "nyse_arca"):
        s = st(venue, NY, 2026, 11, 29, 22, extended=True)  # Sunday before launch: nothing
        assert not s.open
        s = st(venue, NY, 2026, 12, 4, 22, extended=True)   # Friday night: next is Sunday 6 Dec 21:00
        assert not s.open and s.next_open.start == at(NY, 2026, 12, 6, 21).astimezone(UTC)
        assert st(venue, NY, 2026, 12, 6, 23, extended=True).open
    # without --extended the regular session is what counts
    assert not st("nasdaq", NY, 2026, 12, 6, 23).open


def test_nasdaq_overnight_pause_and_close_times():
    s = st("nasdaq", NY, 2026, 12, 7, 2, extended=True)
    assert s.open and s.closes_at == at(NY, 2026, 12, 7, 3, 55).astimezone(UTC)
    s = st("nasdaq", NY, 2026, 12, 7, 3, 57, extended=True)
    assert not s.open and s.next_open.start == at(NY, 2026, 12, 7, 4).astimezone(UTC)
    # NYSE Arca: overnight runs into early session at 04:00 without a gap -> one block until 20:00
    s = st("nyse_arca", NY, 2026, 12, 7, 2, extended=True)
    assert s.open and s.closes_at == at(NY, 2026, 12, 7, 20).astimezone(UTC)


def test_overnight_skips_night_before_holiday_and_resumes_on_holiday_evening():
    # Thanksgiving 2027 (Thu 25 Nov): no session Wed 24 21:00; one from Thu 25 21:00.
    s = st("nasdaq", NY, 2027, 11, 24, 22, extended=True)
    assert not s.open and s.next_open.start == at(NY, 2027, 11, 25, 21).astimezone(UTC)
    # Christmas 2026 (Fri): nothing from Thu 24 Dec until Sunday 27 Dec 21:00.
    s = st("nasdaq", NY, 2026, 12, 24, 22, extended=True)
    assert not s.open and s.next_open.start == at(NY, 2026, 12, 27, 21).astimezone(UTC)


def test_arca_late_session_on_early_close_day():
    # the page gives the 17:00 end, not the start: UNKNOWN from the 13:00 core close to 17:00, closed after it
    assert st("nyse_arca", NY, 2026, 11, 27, 16, 30, extended=True).state == "unknown"
    assert st("nyse_arca", NY, 2026, 11, 27, 13, 0, extended=True).state == "unknown"
    assert st("nyse_arca", NY, 2026, 11, 27, 17, 0, extended=True).state == "closed"
    assert st("nyse_arca", NY, 2026, 11, 27, 12, 59, extended=True).state == "open"


def test_nasdaq_after_hours_on_early_close_day_is_reported_unknown():
    s = st("nasdaq", NY, 2026, 12, 24, 16, 30, extended=True)
    assert s.state == "unknown" and any("not in the sources this dataset read" in n for n in s.notes)


# ---------------- Mexico ----------------
MX = "America/Mexico_City"


def test_bmv_follows_new_york_dst():
    # Mexico has no DST; the BMV opens 07:30 local while New York is on DST, 08:30 otherwise.
    assert st("bmv", MX, 2026, 3, 6, 10).current.start == at(MX, 2026, 3, 6, 8, 30).astimezone(UTC)
    assert st("bmv", MX, 2026, 3, 9, 10).current.start == at(MX, 2026, 3, 9, 7, 30).astimezone(UTC)
    s = st("bmv", MX, 2026, 10, 30, 13, 59)
    assert s.open and s.closes_at == at(MX, 2026, 10, 30, 14).astimezone(UTC)
    s = st("bmv", MX, 2026, 11, 3, 14, 30)
    assert s.open and s.closes_at == at(MX, 2026, 11, 3, 15).astimezone(UTC)
    # the same wall-clock open in New York (09:30) all year
    for d in ((2026, 3, 9), (2026, 11, 3)):
        assert st("bmv", MX, *d, 10).current.start.astimezone(ZoneInfo(NY)).strftime("%H:%M") == "09:30"


def test_bmv_holidays_2026_and_no_2027_calendar():
    assert not st("bmv", MX, 2026, 11, 2, 10).open
    assert not st("bmv", MX, 2026, 11, 16, 10).open
    assert not st("bmv", MX, 2026, 4, 2, 10).open
    with pytest.raises(MarketHoursError, match="ends 2026-12-31"):
        st("bmv", MX, 2027, 1, 4, 10)


# ---------------- Europe ----------------
LON, FRA = "Europe/London", "Europe/Berlin"


@pytest.mark.parametrize("venue,zone,local_open,switches", [
    # (date before, date after) for each switch; local open time must stay fixed, UTC must move by one hour
    ("lse", LON, (8, 0), [((2026, 3, 27), (2026, 3, 30)), ((2026, 10, 23), (2026, 10, 26)),
                          ((2027, 3, 25), (2027, 3, 30)), ((2027, 10, 29), (2027, 11, 1))]),
    ("xetra", FRA, (9, 0), [((2026, 3, 27), (2026, 3, 30)), ((2026, 10, 23), (2026, 10, 26)),
                            ((2027, 3, 25), (2027, 3, 30)), ((2027, 10, 29), (2027, 11, 1))]),
])
def test_european_dst_switches_2026_2027(venue, zone, local_open, switches):
    for before, after in switches:
        a = st(venue, zone, *before, 11).current.start
        b = st(venue, zone, *after, 11).current.start
        for x, d in ((a, before), (b, after)):
            assert x.astimezone(ZoneInfo(zone)).timetuple()[3:5] == local_open, (venue, d)
        assert abs(a.hour - b.hour) == 1, (venue, before, after)


def test_lse_bst_and_half_days():
    assert st("lse", LON, 2026, 10, 23, 9).current.start == utc(2026, 10, 23, 7)   # BST
    assert st("lse", LON, 2026, 10, 26, 9).current.start == utc(2026, 10, 26, 8)   # GMT
    assert st("lse", LON, 2027, 3, 30, 9).current.start == utc(2027, 3, 30, 7)     # BST again (28 Mar 2027)
    s = st("lse", LON, 2026, 12, 24, 12)
    assert s.open and s.closes_at == utc(2026, 12, 24, 12, 30)
    for d in ((2026, 12, 28), (2027, 3, 29), (2027, 8, 30), (2027, 12, 27), (2027, 12, 28)):
        assert not st("lse", LON, *d, 10).open


def test_xetra_year_end_and_coverage():
    s = st("xetra", FRA, 2026, 12, 30, 13)
    assert s.open and s.closes_at == at(FRA, 2026, 12, 30, 14).astimezone(UTC)
    assert not st("xetra", FRA, 2026, 12, 24, 10).open
    assert not st("xetra", FRA, 2027, 3, 29, 10).open
    for day in (6, 17, 27):   # 2027 calendar marks these like 30 Dec 2027: hours may differ
        assert st("xetra", FRA, 2027, 5, day, 10).state == "unknown"
    assert st("xetra", FRA, 2027, 5, 7, 10).open
    assert st("xetra", FRA, 2027, 12, 30, 10).state == "unknown"   # 2027 calendar: hours may differ
    assert not st("xetra", FRA, 2027, 12, 31, 10).open             # closed
    with pytest.raises(MarketHoursError):
        st("xetra", FRA, 2028, 1, 3, 10)
    # CEST -> CET on 25 Oct 2026: 09:00 Frankfurt = 07:00 UTC before, 08:00 UTC after
    assert st("xetra", FRA, 2026, 10, 23, 10).current.start == utc(2026, 10, 23, 7)
    assert st("xetra", FRA, 2026, 10, 26, 10).current.start == utc(2026, 10, 26, 8)


# ---------------- Asia ----------------
TK, HK = "Asia/Tokyo", "Asia/Hong_Kong"


def test_tse_lunch_break_and_holidays():
    s = st("tse", TK, 2026, 11, 25, 11, 45)
    assert not s.open and s.next_open.start == at(TK, 2026, 11, 25, 12, 30).astimezone(UTC)
    for d in ((2026, 9, 22), (2026, 12, 31), (2027, 1, 1), (2027, 3, 22), (2027, 9, 20)):
        assert not st("tse", TK, *d, 10).open
    s = st("tse", TK, 2026, 12, 30, 15, 29)
    assert s.open and s.closes_at == at(TK, 2026, 12, 30, 15, 30).astimezone(UTC)


def test_hkex_half_days_and_lunar_new_year():
    s = st("hkex", HK, 2026, 12, 24, 11)
    assert s.open and s.closes_at == at(HK, 2026, 12, 24, 12).astimezone(UTC)
    s = st("hkex", HK, 2026, 12, 24, 13, 30)
    assert not s.open and s.next_open.start == at(HK, 2026, 12, 28, 9, 30).astimezone(UTC)
    s = st("hkex", HK, 2027, 2, 5, 12, 5, extended=True)
    assert s.open  # closing auction 12:00-12:10 on half days
    assert not st("hkex", HK, 2027, 2, 8, 10).open and not st("hkex", HK, 2027, 2, 9, 10).open


# ---------------- South America ----------------
SCL, LIM = "America/Santiago", "America/Lima"


def test_santiago_local_hours_in_summer_time():
    # Chile is on summer time (UTC-3) in December: 09:05 local = 12:05 UTC. (No Chilean clock change falls
    # inside the dataset's Santiago range, so no switch is tested.)
    assert st("santiago", SCL, 2026, 12, 15, 10).current.start == utc(2026, 12, 15, 12, 5)
    assert not st("santiago", SCL, 2026, 12, 31, 10).open
    with pytest.raises(MarketHoursError):
        st("santiago", SCL, 2026, 11, 2, 10)


def test_bvl_moved_with_us_dst_in_2026():
    assert st("bvl", LIM, 2026, 10, 30, 9).current.start == at(LIM, 2026, 10, 30, 8, 30).astimezone(UTC)
    assert st("bvl", LIM, 2026, 11, 25, 10).current.start == at(LIM, 2026, 11, 25, 9, 30).astimezone(UTC)
    s = st("bvl", LIM, 2026, 12, 24, 10)
    assert s.state == "unknown" and any("not in the sources this dataset read" in n for n in s.notes)


# ---------------- 24/7 ----------------
def test_crypto_and_tokenized_open_on_christmas_and_weekends():
    for v in ("kraken", "binance", "coinbase_exchange", "hyperliquid", "tradexyz"):
        s = status(V[v], utc(2026, 12, 25, 15))
        assert s.open and s.closes_at is None
    s = status(V["tradexyz"], at(NY, 2026, 11, 28, 12))  # Saturday
    assert s.open and any("no, until Sun 29 Nov 20:05" in n for n in s.notes)
    s = status(V["tradexyz"], at(NY, 2026, 11, 30, 12))
    assert any("yes, until Fri 04 Dec 20:00" in n for n in s.notes)


def test_provisional_flag():
    assert V["binance"].status == "provisional" and V["nyse"].status == "official"


# ---------------- command line ----------------
def run(*args):
    r = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def test_cli_json_and_errors():
    code, out, _ = run("status", "nyse", "xnas", "--at", "2026-11-27T12:00-05:00", "--json")
    d = json.loads(out)
    assert code == 0 and [v["venue"] for v in d["venues"]] == ["nyse", "nasdaq"]
    assert d["venues"][0]["closes_at_utc"] == "2026-11-27T18:00:00+00:00"
    code, _, err = run("status", "nysee")
    assert code == 2 and "Did you mean" in err
    code, _, err = run("status", "nyse", "--at", "27/11/2026")
    assert code == 2 and "not accepted" in err
    code, _, err = run("status", "nyse", "--at", "2026-11-01 01:30", "--tz", NY)
    assert code == 2 and "happens twice" in err
    code, _, err = run("status", "nyse", "--tz", "Mexico City")
    assert code == 2 and "IANA name" in err
    code, _, err = run("week", "nyse", "--days", "0")
    assert code == 2 and "between 1 and 60" in err
    code, out, err = run("status", "bmv", "--at", "2027-02-01 10:00", "--tz", MX)
    assert code == 1 and "ends 2026-12-31" in err and "Traceback" not in err


def test_resolve_by_alias_and_kind():
    assert [v.id for v in resolve(V, ["XLON", "Bolsa Mexicana"])] == ["lse", "bmv"]
    assert {v.id for v in resolve(V, ["crypto"])} >= {"kraken", "binance"}


# ---------------- CME ----------------
CT = "America/Chicago"


def test_cme_equity_index_week_and_daily_break():
    s = st("cme_equity_index", CT, 2026, 12, 1, 16, 30)
    assert not s.open and s.next_open.start == at(CT, 2026, 12, 1, 17).astimezone(UTC)
    s = st("cme_equity_index", CT, 2026, 12, 4, 15)
    assert s.open and s.closes_at == at(CT, 2026, 12, 4, 16).astimezone(UTC)
    s = st("cme_equity_index", CT, 2026, 12, 5, 12)
    assert not s.open and s.next_open.start == at(CT, 2026, 12, 6, 17).astimezone(UTC)


def test_cme_equity_index_holidays():
    # Thanksgiving 2026: halt 12:00 Thu, reopen 17:00, Friday closes 12:15.
    s = st("cme_equity_index", CT, 2026, 11, 26, 11)
    assert s.open and s.closes_at == at(CT, 2026, 11, 26, 12).astimezone(UTC)
    s = st("cme_equity_index", CT, 2026, 11, 26, 13)
    assert not s.open and s.next_open.start == at(CT, 2026, 11, 26, 17).astimezone(UTC)
    s = st("cme_equity_index", CT, 2026, 11, 27, 9)
    assert s.closes_at == at(CT, 2026, 11, 27, 12, 15).astimezone(UTC)
    # Christmas 2026: 12:15 close on Thu 24, closed Fri 25, back Sunday 27 at 17:00.
    s = st("cme_equity_index", CT, 2026, 12, 24, 13)
    assert not s.open and s.next_open.start == at(CT, 2026, 12, 27, 17).astimezone(UTC)
    # Good Friday 2027 closed all day: Thursday session ends normally at 16:00, next open Sunday.
    s = st("cme_equity_index", CT, 2027, 3, 25, 16, 30)
    assert not s.open and s.next_open.start == at(CT, 2027, 3, 28, 17).astimezone(UTC)
    # MLK 2027: halt at 12:00, reopen 17:00 the same day.
    s = st("cme_equity_index", CT, 2027, 1, 18, 12, 30)
    assert not s.open and s.next_open.start == at(CT, 2027, 1, 18, 17).astimezone(UTC)


def test_cme_crypto_trades_weekends_with_maintenance_windows():
    assert st("cme_crypto", CT, 2026, 11, 28, 12).open      # Saturday
    assert st("cme_crypto", CT, 2026, 12, 25, 12).open      # Christmas
    s = st("cme_crypto", CT, 2026, 11, 28, 3)               # Saturday 02:00-04:00 maintenance
    assert not s.open and s.next_open.start == at(CT, 2026, 11, 28, 4).astimezone(UTC)
    s = st("cme_crypto", CT, 2026, 12, 1, 16, 1)            # weekday 16:00-16:02
    assert not s.open and s.next_open.start == at(CT, 2026, 12, 1, 16, 2).astimezone(UTC)
    s = st("cme_crypto", CT, 2026, 11, 28, 12)
    # the 2-minute 16:00 pauses are notes, not closes: the next real close is the Saturday maintenance
    assert s.closes_at == at(CT, 2026, 12, 5, 2).astimezone(UTC)
    assert any(n.startswith("brief pause Mon 16:00-16:02") for n in s.notes)
    with pytest.raises(MarketHoursError):
        st("cme_crypto", CT, 2026, 5, 23, 12)                 # before the 24/7 regime: not modelled


def test_cme_alias_returns_both():
    assert {v.id for v in resolve(V, ["cme"])} == {"cme_equity_index", "cme_crypto"}


def test_closed_early_reason_gives_the_time_and_week_joins_pieces():
    s = st("nyse", NY, 2026, 12, 24, 14)
    assert s.reason == "closed early today at 13:00 New York time: Christmas Eve"
    code, out, _ = run("week", "cme_crypto", "--at", "2026-11-27T12:00Z", "--days", "4", "--tz", "UTC")
    assert code == 0 and "Sat 28 Nov 10:00 UTC -> Mon 30 Nov 22:00 UTC" in out


# ---------------- calendar edges, unknown hours, wording ----------------
def test_week_stops_at_calendar_end_and_says_so():
    code, out, _ = run("week", "bmv", "--at", "2026-12-29", "--days", "10", "--tz", MX)
    assert code == 0 and "Jan" not in out.split("calendar in this dataset ends")[0].split("\n", 2)[-1]
    assert "calendar in this dataset ends 2026-12-31" in out
    code, out, _ = run("week", "bmv", "--at", "2026-12-31", "--days", "2", "--tz", MX, "--json")
    d = json.loads(out)["venues"][0]
    assert d["truncated_at_calendar_end"] is True
    assert all(x["start_local"].startswith("2026") for x in d["sessions"])
    code, out, _ = run("week", "xetra", "--at", "2027-12-28", "--days", "10", "--tz", FRA)
    assert "(UNKNOWN)" in out and "31 Dec" not in out and "Jan" not in out.split("Times in")[1].split("calendar")[0]


def test_status_does_not_print_a_time_after_calendar_end():
    s = st("bmv", MX, 2026, 12, 31, 16)
    assert s.state == "closed" and s.next_open is None and s.beyond_coverage


def test_unknown_hours_are_a_third_state():
    s = st("bvl", LIM, 2026, 12, 24, 10)
    assert s.state == "unknown" and s.open is None and s.next_open is None
    s = st("bvl", LIM, 2026, 12, 23, 17)
    assert s.state == "closed" and s.next_open is None and s.next_unknown is not None
    s = st("nasdaq", NY, 2026, 11, 27, 14, extended=True)
    assert s.state == "unknown"
    code, out, _ = run("status", "bvl", "--at", "2026-12-24 10:00", "--tz", LIM, "--json")
    v = json.loads(out)["venues"][0]
    assert v["state"] == "unknown" and v["open"] is None and v["next_open_utc"] is None


def test_early_close_wording_depends_on_the_time():
    s = st("nyse", NY, 2026, 11, 27, 8)
    assert s.reason == "outside trading hours" and any(n.startswith("early close today at 13:00") for n in s.notes)
    assert st("nyse", NY, 2026, 11, 27, 14).reason.startswith("closed early today at 13:00")


def test_week_lists_every_matching_venue():
    code, out, _ = run("week", "cme", "--at", "2026-12-24", "--days", "2", "--tz", CT)
    assert "(cme_equity_index)" in out and "(cme_crypto)" in out


def test_24_7_venues_are_bounded_and_flags_are_printed():
    with pytest.raises(MarketHoursError):
        status(V["kraken"], utc(1999, 1, 1, 12))
    with pytest.raises(MarketHoursError):
        status(V["hyperliquid"], utc(2028, 6, 1, 12))
    with pytest.raises(MarketHoursError):
        status(V["tradexyz"], utc(2026, 8, 1, 12))
    assert V["kraken"].status == "provisional"
    s = st("nasdaq", NY, 2026, 12, 6, 22, extended=True)
    assert any("planned start" in n for n in s.notes)
    assert any("rulebook" in n for n in st("bmv", MX, 2026, 11, 25, 10).notes)


def test_xetra_extended_retail_ends_20_on_public_holidays_with_trading():
    s = st("xetra", FRA, 2026, 6, 4, 19, extended=True)
    assert s.state == "open" and s.closes_at == at(FRA, 2026, 6, 4, 20).astimezone(UTC)
    assert st("xetra", FRA, 2027, 5, 6, 21, extended=True).state == "unknown"  # 2027: "may differ", not published


def test_data_date_is_printed_and_in_json():
    code, out, _ = run("status", "nyse", "--at", "2026-12-01 10:00", "--tz", NY)
    assert "Data read from official sources on 2026-11-25" in out
    code, out, _ = run("status", "nyse", "--at", "2026-12-01 10:00", "--tz", NY, "--json")
    assert json.loads(out)["venues"][0]["data_as_of"] == "2026-11-25"


@pytest.mark.parametrize("args", [
    ["status", "kraken", "--at", "9999-12-31 23:59", "--tz", "UTC"],
    ["status", "kraken", "--at", "0001-01-01 00:00", "--tz", "Asia/Tokyo"],
    ["status", "nyse", "--tz", "EST"],
    ["status", "nyse", "--tz", ""],
])
def test_bad_inputs_exit_2_without_traceback(args):
    code, _, err = run(*args)
    assert code == 2 and "Traceback" not in err and err.startswith("error:")


def test_offset_without_colon_and_case_insensitive_zone():
    code, out, _ = run("status", "nyse", "--at", "2026-12-24 12:00+0530", "--tz", "america/new_york")
    assert code == 0 and "America/New_York" in out


def test_calendar_error_exit_code_is_1_in_status_and_week():
    assert run("status", "bmv", "--at", "2027-02-01 10:00", "--tz", MX)[0] == 1
    assert run("week", "bmv", "--at", "2027-02-01 10:00", "--tz", MX)[0] == 1
    code, out, err = run("status", "bmv", "nyse", "--at", "2027-02-01 10:00", "--tz", MX)
    assert code == 1 and "nyse" in out and "bmv" in err


# ---------------- sources, pauses, zones ----------------
def test_cme_crypto_us_holidays_are_sourced_rows():
    v = V["cme_crypto"]
    days = {d.isoformat() for d in v.exceptions}
    assert {"2026-11-26", "2026-12-25", "2027-01-01", "2027-03-26", "2027-12-24"} <= days
    assert all(ex.kind == "regular" and ex.source.get("check") == "script" for exs in v.exceptions.values() for ex in exs)
    assert st("cme_crypto", CT, 2026, 12, 25, 10).state == "open"


def test_short_pause_is_not_a_close_but_nasdaq_5_minute_pause_is():
    s = st("cme_crypto", CT, 2026, 12, 24, 12, 30)
    assert s.closes_at != at(CT, 2026, 12, 24, 16).astimezone(UTC)
    s = st("nasdaq", NY, 2026, 12, 7, 2, extended=True)
    assert s.closes_at == at(NY, 2026, 12, 7, 3, 55).astimezone(UTC)


def test_machine_zone_undetermined_is_an_error(monkeypatch):
    import markethours.cli as cli
    monkeypatch.delenv("TZ", raising=False)
    monkeypatch.setattr(cli.os.path, "realpath", lambda p: "/nowhere")
    with pytest.raises(MarketHoursError, match="pass --tz"):
        cli.machine_tz_name()


def test_hkex_extended_morning_session_is_explained():
    v = V["hkex"]
    assert "Rule 501A" in v.raw["notes"] and v.raw.get("extra_sources")


def test_checker_counts_and_empty_fingerprint():
    import check_sources as cs
    assert cs.fingerprint("", b"") != cs.fingerprint("", b"x")
    assert cs.fingerprint("some text without schedule words", b"") != \
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def test_brief_pause_shown_in_next_change_and_json():
    code, out, _ = run("status", "cme_crypto", "--at", "2026-12-25 15:59", "--tz", CT)
    assert "(pause 16:00-16:02 first)" in out
    code, out, _ = run("status", "cme_crypto", "--at", "2026-12-25 15:59", "--tz", CT, "--json")
    v = json.loads(out)["venues"][0]
    assert v["brief_pause_before_close_utc"][0].startswith("2026-12-25T22:00")


# ---------------- days, maintenance windows, half days, zones ----------------
def test_status_refuses_a_bare_date_and_day_uses_the_venue_date():
    code, _, err = run("status", "tse", "--at", "2026-12-30", "--tz", NY)
    assert code == 2 and "day VENUE --date 2026-12-30" in err
    code, _, err = run("status", "tse", "--at", "2026-12-30Z", "--tz", NY)
    assert code == 2
    code, out, _ = run("day", "tse", "--date", "2026-12-30", "--tz", NY, "--json")
    v = json.loads(out)["venues"][0]
    assert code == 0 and v["state"] == "sessions"
    assert v["sessions"][0]["start_local"].startswith("2026-12-30T09:00")
    code, out, _ = run("day", "tse", "--date", "2026-12-31", "--tz", NY, "--json")
    assert json.loads(out)["venues"][0]["state"] == "closed"


def test_day_shows_unknown_and_outside_calendar():
    code, out, _ = run("day", "bvl", "--date", "2026-12-24", "--tz", LIM, "--json")
    assert "UNKNOWN" in json.loads(out)["venues"][0]["summary"]
    code, _, err = run("day", "bmv", "--date", "2027-01-04", "--tz", MX)
    assert code == 1 and "outside the calendar" in err


def test_announced_crypto_maintenance_is_unknown_and_note_on_every_crypto_answer():
    s = status(V["coinbase_exchange"], utc(2026, 12, 5, 16))
    assert s.state == "unknown"
    s = status(V["coinbase_exchange"], utc(2026, 12, 5, 12))
    assert s.state == "open" and s.closes_at == utc(2026, 12, 5, 15)
    assert status(V["coinbase_exchange"], utc(2026, 12, 5, 20)).state == "open"
    for vid in ("kraken", "binance", "coinbase_exchange", "hyperliquid"):
        assert any("maintenance" in n for n in status(V[vid], utc(2026, 12, 9, 12)).notes), vid


def test_hkex_half_day_says_no_afternoon_while_open():
    s = st("hkex", HK, 2026, 12, 24, 11)
    assert s.state == "open" and any("next session opens Mon 28 Dec 09:30" in n for n in s.notes)


def test_cme_reason_the_evening_before_good_friday():
    assert "2027-03-26 is a holiday" in st("cme_equity_index", CT, 2027, 3, 25, 18).reason


def test_overnight_flag_not_printed_while_the_day_session_is_open():
    s = st("nasdaq", NY, 2026, 12, 24, 12, extended=True)
    assert not any("planned start" in n for n in s.notes)


def test_xcme_and_globex_cover_both_cme_venues():
    for alias in ("XCME", "globex"):
        assert {v.id for v in resolve(V, [alias])} == {"cme_equity_index", "cme_crypto"}


@pytest.mark.parametrize("args,code", [
    (["status", "nyse", "--tz", "Etc/GMT+5"], 2),
    (["status", "nyse", "--tz", "EST5EDT"], 2),
    (["holidays", "nyse", "--year", "2030"], 1),
    (["holidays", "nyse", "--year", "99999"], 2),
])
def test_zone_and_year_rules(args, code):
    assert run(*args)[0] == code


def test_tz_env_given_as_a_path_is_accepted():
    env = dict(os.environ, TZ="/usr/share/zoneinfo/Asia/Tokyo")
    r = subprocess.run([sys.executable, SCRIPT, "status", "tse", "--at", "2026-12-01 10:00"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "Asia/Tokyo" in r.stdout


def test_holidays_prints_data_date_and_fractional_seconds_accepted():
    assert "Data read from official sources" in run("holidays", "nyse", "--year", "2026")[1]
    assert run("status", "nyse", "--at", "2026-12-01 10:00:00.5", "--tz", NY)[0] == 0


def test_wheel_metadata_declares_both_licenses():
    text = open(os.path.join(ROOT, "pyproject.toml")).read()
    assert 'license = "MIT AND CC-BY-4.0"' in text and "NOTICE.md" in text



# ---------------- same rule everywhere ----------------
def test_santiago_year_end_days_are_unknown_like_lima():
    for d in ((2026, 12, 24), (2026, 12, 30)):
        assert st("santiago", SCL, *d, 15).state == "unknown"
    assert not st("santiago", SCL, 2026, 12, 31, 10).open


def test_xetra_30_dec_2026_closing_auction_hours_come_from_the_circular():
    s = st("xetra", FRA, 2026, 12, 30, 14, 2, extended=True)
    assert s.state == "open" and s.closes_at == at(FRA, 2026, 12, 30, 14, 5).astimezone(UTC)
    assert st("xetra", FRA, 2026, 12, 30, 16, extended=True).state == "unknown"


def test_status_rule_is_one_and_enforced():
    for v in V.values():
        primary = [s["source"]["states_hours"] for ver in v.raw["schedule"] for s in ver["sessions"] if s["name"] in v.primary]
        assert v.status == ("official" if all(primary) else "provisional"), v.id
    assert {v.id for v in V.values() if v.status == "provisional"} == {"kraken", "binance", "coinbase_exchange", "hyperliquid"}


def test_no_quotes_are_shipped():
    for v in V.values():
        assert '"quote"' not in json.dumps(v.raw), v.id


def test_all_venues_default_exits_0_after_three_calendars_end():
    code, out, err = run("status", "--at", "2027-01-04 10:00", "--tz", "UTC")
    assert code == 0 and "outside the calendar in this dataset" in out and "nyse" in out
    assert run("status", "bmv", "--at", "2027-01-04 10:00", "--tz", "UTC")[0] == 1


def test_overnight_open_now_while_closed_carries_the_planned_flag():
    s = st("nasdaq", NY, 2026, 12, 6, 21, 30)
    assert s.state == "closed" and "overnight" in s.sessions_open and any("planned start" in n for n in s.notes)


def test_week_prints_data_date_even_if_first_venue_errors():
    code, out, _ = run("week", "santiago", "nyse", "--at", "2027-01-04 00:00", "--days", "2", "--tz", "UTC")
    assert "Data read from official sources" in out and "(nyse)" in out


def test_hour_without_leading_zero():
    assert run("status", "nyse", "--at", "2026-12-01 9:45", "--tz", NY)[0] == 0



# ---------------- holiday halts, overlapping windows, JSON ----------------
CME_MONDAY_HALTS = ["2026-01-19", "2026-02-16", "2026-05-25", "2026-09-07", "2027-01-18", "2027-02-15",
                    "2027-05-31", "2027-07-05", "2027-09-06"]


@pytest.mark.parametrize("day", CME_MONDAY_HALTS)
def test_cme_monday_holiday_evening_session_has_no_false_half_day_note(day):
    y, m, d = map(int, day.split("-"))
    morning = st("cme_equity_index", CT, y, m, d, 10)
    assert any(f"next session opens" in n and "17:00" in n for n in morning.notes), day
    evening = st("cme_equity_index", CT, y, m, d, 18)
    assert evening.state == "open"
    assert not any("early close" in n for n in evening.notes), (day, evening.notes)


def test_every_unknown_span_applies_not_only_the_first():
    from markethours.engine import load_venue
    v = load_venue({"id": "z", "name": "z", "tz": "UTC", "primary_sessions": ["c"],
                    "calendar_coverage": {"from": "2026-01-01", "to": "2026-12-31"},
                    "schedule": [{"sessions": [{"name": "c", "days": [0, 1, 2, 3, 4, 5, 6], "open": "00:00", "close": "24:00",
                                                "source": {}}]}],
                    "exceptions": [{"date": "2026-06-01", "kind": "unknown", "name": "a", "sessions": ["c"], "open": "08:00", "close": "09:00"},
                                   {"date": "2026-06-01", "kind": "unknown", "name": "b", "sessions": ["c"], "open": "12:00", "close": "13:00"}]})
    assert status(v, utc(2026, 6, 1, 8, 30)).state == "unknown"
    assert status(v, utc(2026, 6, 1, 10)).state == "open"
    assert status(v, utc(2026, 6, 1, 12, 30)).state == "unknown"


def test_validator_rejects_overlapping_unknown_rows(tmp_path):
    import shutil
    src = os.path.join(ROOT, "skills", "market-hours", "data", "venues", "kraken.json")
    d = json.load(open(src))
    d["exceptions"].append(dict(d["exceptions"][0], open="08:00", close="08:15"))
    errs = validate_data.validate(_write(tmp_path, d))
    assert any("overlaps" in e for e in errs)


def _write(tmp_path, d):
    p = tmp_path / (d["id"] + ".json")
    p.write_text(json.dumps(d))
    return p


def test_only_trading_maintenance_is_in_the_data():
    assert not V["binance"].exceptions   # wallet-only maintenance does not stop trading
    k = [ex for exs in V["kraken"].exceptions.values() for ex in exs]
    assert len(k) == 1 and (k[0].open, k[0].close) == ("08:01", "08:16")
    assert status(V["kraken"], utc(2026, 11, 26, 8, 5)).state == "unknown"


def test_holidays_json_is_one_document():
    code, out, _ = run("holidays", "nyse", "lse", "--year", "2026", "--json")
    d = json.loads(out)
    assert [v["venue"] for v in d["venues"]] == ["nyse", "lse"]
    json.loads(run("holidays", "--year", "2026", "--json")[1])


def test_sunday_before_monday_holiday_is_weekend_for_regular_session():
    assert st("nasdaq", NY, 2027, 1, 17, 12).reason == "weekend"


def test_checker_does_not_read_kraken_status_page():
    import check_sources as cs
    assert "status.kraken.com" in cs.TERMS_NO_AUTOMATION
