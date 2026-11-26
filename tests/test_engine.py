"""Engine semantics on small hand-written venues (independent of the real dataset)."""
import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skills", "market-hours", "scripts"))
from markethours.cli import parse_at  # noqa: E402
from markethours.engine import MarketHoursError, ZoneInfo, load_venue  # noqa: E402
from markethours.query import status  # noqa: E402

UTC = dt.timezone.utc
NY = ZoneInfo("America/New_York")
SRC = {"url": "https://example.invalid", "quote": "x"}


def ny(y, m, d, h, mi=0):
    return dt.datetime(y, m, d, h, mi, tzinfo=NY)


def day_venue(**kw):
    d = {"id": "t", "name": "Test", "tz": "America/New_York", "primary_session": "regular",
         "calendar_coverage": {"from": "2026-01-01", "to": "2027-12-31"},
         "schedule": [{"sessions": [{"name": "regular", "days": [0, 1, 2, 3, 4], "open": "09:30", "close": "16:00"}],
                       "source": SRC}],
         "exceptions": [
             {"date": "2026-11-26", "kind": "closed", "name": "Thanksgiving", "source": SRC},
             {"date": "2026-11-27", "kind": "early_close", "close": "13:00", "name": "Day after", "source": SRC},
         ]}
    d.update(kw)
    return load_venue(d)


def globex_venue():
    return load_venue({
        "id": "g", "name": "Globex-like", "tz": "America/Chicago", "primary_session": "globex",
        "calendar_coverage": {"from": "2026-01-01", "to": "2027-12-31"},
        "schedule": [{"sessions": [{"name": "globex", "days": [6, 0, 1, 2, 3], "open": "17:00", "close": "16:00"}],
                      "source": SRC}],
        "exceptions": [
            {"date": "2026-11-26", "kind": "early_close", "close": "12:00", "name": "Thanksgiving", "source": SRC},
            {"date": "2026-12-25", "kind": "closed", "name": "Christmas", "source": SRC},
        ]})


def test_open_and_next_close():
    s = status(day_venue(), ny(2026, 11, 25, 10))
    assert s.open and s.closes_at == ny(2026, 11, 25, 16).astimezone(UTC)


def test_holiday_closed_with_reason_and_next_open_is_early_close_day():
    s = status(day_venue(), ny(2026, 11, 26, 11))
    assert not s.open and "Thanksgiving" in s.reason
    assert s.next_open.start == ny(2026, 11, 27, 9, 30).astimezone(UTC)
    s2 = status(day_venue(), ny(2026, 11, 27, 12, 59))
    assert s2.open and s2.closes_at == ny(2026, 11, 27, 13).astimezone(UTC)
    assert not status(day_venue(), ny(2026, 11, 27, 13, 0)).open  # close is exclusive


def test_open_is_inclusive_close_is_exclusive():
    v = day_venue()
    assert status(v, ny(2026, 11, 25, 9, 30)).open
    assert not status(v, ny(2026, 11, 25, 9, 29)).open
    assert not status(v, ny(2026, 11, 25, 16, 0)).open


def test_weekend_reason():
    s = status(day_venue(), ny(2026, 11, 28, 12))
    assert not s.open and s.reason == "weekend"
    assert s.next_open.start == ny(2026, 11, 30, 9, 30).astimezone(UTC)


def test_dst_spring_forward_keeps_local_wall_clock():
    # US DST starts 2026-03-08. 09:30 New York is 14:30 UTC before and 13:30 UTC after.
    v = day_venue()
    fri = status(v, ny(2026, 3, 6, 10)).current.start
    mon = status(v, ny(2026, 3, 9, 10)).current.start
    assert fri.hour == 14 and fri.minute == 30
    assert mon.hour == 13 and mon.minute == 30


def test_dst_fall_back_keeps_local_wall_clock():
    v = day_venue()
    assert status(v, ny(2026, 10, 30, 10)).current.start.hour == 13  # EDT
    assert status(v, ny(2026, 11, 2, 10)).current.start.hour == 14   # EST


def test_overnight_session_belongs_to_next_trading_date():
    v = globex_venue()
    ct = ZoneInfo("America/Chicago")
    # Wednesday 25 Nov 18:00 CT: inside the session that trades for Thu 26 Nov -> cut at 12:00 Thu.
    s = status(v, dt.datetime(2026, 11, 25, 18, tzinfo=ct))
    assert s.open and s.closes_at == dt.datetime(2026, 11, 26, 12, tzinfo=ct).astimezone(UTC)
    # Thu 13:00 CT: closed, reopens 17:00 CT.
    s = status(v, dt.datetime(2026, 11, 26, 13, tzinfo=ct))
    assert not s.open and s.next_open.start == dt.datetime(2026, 11, 26, 17, tzinfo=ct).astimezone(UTC)
    # Christmas Fri 25 Dec 2026 is closed: the Thu 24 17:00 session (trade date 25) does not exist.
    s = status(v, dt.datetime(2026, 12, 24, 18, tzinfo=ct))
    assert not s.open and s.next_open.start == dt.datetime(2026, 12, 27, 17, tzinfo=ct).astimezone(UTC)


def test_sunday_open_across_dst_change():
    # 2026-11-01 is the US fall-back Sunday. The Sunday 17:00 CT open is 23:00 UTC (CST).
    v = globex_venue()
    ct = ZoneInfo("America/Chicago")
    s = status(v, dt.datetime(2026, 11, 1, 12, tzinfo=ct))
    assert s.next_open.start == dt.datetime(2026, 11, 1, 23, tzinfo=UTC)
    s = status(v, dt.datetime(2026, 3, 8, 12, tzinfo=ct))  # spring-forward Sunday: CDT, 22:00 UTC
    assert s.next_open.start == dt.datetime(2026, 3, 8, 22, tzinfo=UTC)


def test_24_7_has_no_close():
    v = load_venue({"id": "c", "name": "c", "tz": "UTC", "primary_session": "continuous",
                    "schedule": [{"sessions": [{"name": "continuous", "days": [0, 1, 2, 3, 4, 5, 6],
                                                "open": "00:00", "close": "24:00"}], "source": SRC}]})
    s = status(v, dt.datetime(2026, 12, 25, 3, tzinfo=UTC))
    assert s.open and s.closes_at is None and any("no scheduled close" in n for n in s.notes)


def test_schedule_version_effective_from():
    v = load_venue({"id": "o", "name": "o", "tz": "America/New_York", "primary_session": "overnight",
                    "calendar_coverage": {"from": "2026-01-01", "to": "2027-12-31"},
                    "schedule": [{"effective_from": "2026-12-06", "sessions": [
                        {"name": "overnight", "days": [6, 0, 1, 2, 3], "open": "21:00", "close": "04:00"}],
                        "source": SRC}]})
    s = status(v, ny(2026, 12, 4, 22))
    assert not s.open and s.next_open.start == ny(2026, 12, 6, 21).astimezone(UTC)
    assert status(v, ny(2026, 12, 6, 23)).open


def test_outside_coverage_is_a_clear_error():
    with pytest.raises(MarketHoursError, match="ends 2027-12-31"):
        status(day_venue(), ny(2028, 1, 3, 10))
    with pytest.raises(MarketHoursError, match="starts 2026-01-01"):
        status(day_venue(), ny(2025, 12, 31, 10))


def test_parse_at_rejects_ambiguous_and_missing_local_times():
    with pytest.raises(MarketHoursError, match="happens twice"):
        parse_at("2026-11-01 01:30", NY)
    with pytest.raises(MarketHoursError, match="does not exist"):
        parse_at("2026-03-08 02:30", NY)
    assert parse_at("2026-11-01 01:30-04:00", NY) == dt.datetime(2026, 11, 1, 5, 30, tzinfo=UTC)
    assert parse_at("2026-11-01T01:30-05:00", NY) == dt.datetime(2026, 11, 1, 6, 30, tzinfo=UTC)


@pytest.mark.parametrize("bad", ["24/12/2026", "2026-13-01", "2026-02-30 10:00", "tomorrow", "2026-12-24 25:00", ""])
def test_parse_at_bad_inputs(bad):
    with pytest.raises(MarketHoursError):
        parse_at(bad, NY)


def test_bad_data_is_reported():
    with pytest.raises(MarketHoursError, match="bad time"):
        day_venue(schedule=[{"sessions": [{"name": "regular", "days": [0], "open": "9.30", "close": "16:00"}]}])
    with pytest.raises(MarketHoursError, match="unknown time zone"):
        day_venue(tz="Mars/Olympus")
