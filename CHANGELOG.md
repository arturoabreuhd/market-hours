# Changelog

## 0.5.0 (unreleased)

Fixes from blind review round 3:
- Early-close note is keyed by the session's own trading date and says when the next session opens. It no longer says
  "no later session today" on CME Monday-holiday evenings, when the market has already reopened.
- Crypto maintenance: only windows that stop trading on the modelled market are in the data. A Binance row (wallet-only
  maintenance, trading unaffected) and a Kraken derivatives row were removed; the data keeps Coinbase 5 Dec 2026 and
  Kraken spot 26 Nov 2026. (The 0.3.0 entry below said only Coinbase; that was wrong about the shipped data.)
- Every unknown span of a day applies (their union), not only the first; the validator rejects overlapping
  unknown/modified rows for the same date and session.
- `holidays --json` prints one JSON document for any number of venues.
- The checker does not read status.kraken.com (Kraken's terms). Weekend reason restored for regular sessions on the
  Sunday before a Monday holiday. `sources` says when a page was saved in a browser. No traceback on a closed pipe.
- Tests: 157 -> 172.

## 0.4.0 (unreleased)

Fixes from blind review round 2 (second reviewer) and a maintainer decision:
- No quoted text from the operators' pages is shipped: each row has the page URL, the date it was read and how it
  was checked (`script` or `manual`). Quotes are kept by the maintainers as local evidence; the checker can use them
  with `--evidence`.
- Same rule everywhere for days whose hours are not in the sources: Santiago 24 and 30 Dec 2026 are UNKNOWN, like
  Lima. Xetra 30 Dec 2026: closing auction from the year-end circular (14:00-14:05); only the late retail session is
  UNKNOWN. UNKNOWN now reads "not in the sources this dataset read", not "not published by the operator".
- One written rule for official/provisional (`states_hours` on every primary session), enforced by the validator.
- `status` with no venue named answers for every covered venue and lists the others as outside their calendar
  (exit 0); a named venue outside its calendar still exits 1.
- "planned" flag also when the overnight session is listed as open now; `week` prints the data date once at the top;
  hours without a leading zero accepted; early-close reason not used in `--extended`; UNKNOWN rows in `week` show the
  session; `frankfurt` alias removed (Börse Frankfurt is another venue); CME 2027 holiday rows flagged as subject to
  change.
- NOTICE: BMV and JPX rows corrected from their terms pages; BMV added to the sites the checker does not read; how the
  sources were read in 0.1.0 stated plainly. README: auction ends described per venue; counts from
  `tools/source_stats.py`.
- Tests: 149 -> 157.

## 0.3.0 (unreleased)

Fixes from blind review round 2:
- `status` refuses a date without a time; new `day VENUES --date D` answers for each venue's own trading date.
- Announced crypto maintenance windows are UNKNOWN (Coinbase, 5 Dec 2026); every crypto answer says maintenance is
  announced case by case. An unknown span inside a session keeps the known parts around it.
- Half days say "no later session today" while open (HKEX 12:00 is not the lunch break on those days).
- CME: "no session tonight" the evening before a holiday; `XCME` and `globex` cover both CME venues.
- Xetra 2027: 6, 17, 27 May extended session and 30 Dec shown as not published (calendar: "may differ"); 31 Dec
  closed; calendar now to 2027-12-31.
- Licensing: wheel declares `MIT AND CC-BY-4.0` and ships NOTICE.md, LICENSE-DATA and SCHEMA.md; README states the
  compilation is offered as facts and which publishers restrict their text.
- Zones: fixed offsets (`Etc/GMT+5`) and POSIX rules refused; `TZ` as a path accepted; errors name their origin.
- `holidays` prints the data date and exits 1 for an uncovered year; fractional seconds accepted.
- Quote counts come from `tools/quote_stats.py`; checker reads manual flags before the past-date shortcut; CI opens
  an issue when tests fail too.
- Tests: 135 -> 149.

## 0.2.0 (unreleased)

Fixes from blind review round 1:
- Third state UNKNOWN (`"open": null`) when the official source has not published the hours; no next open that
  jumps over such a day.
- `week` stops at the calendar end and says so (text and JSON); `status` no longer prints a time after the end.
- "closed early today" only after the early close; before it, "early close today at ...".
- `week` takes several venues and lists every match (`cme` gives both CME venues); output is cut to the requested window.
- Data date printed with every answer, and a warning after 120 days.
- 24/7 venues bounded to the checked period; trade[XYZ] from 2026-08-13 (price-window change).
- Overnight session flagged as planned; BMV web/rulebook conflict printed; CME crypto Saturday caveat printed.
- Kraken marked provisional (same rule as Binance).
- Xetra: extended retail ends 20:00 on public holidays with trading (2026 and 2027).
- Holiday quotes lengthened (year or holiday name included where the page allows).
- Inputs: abbreviations like EST refused, empty zone refused, zone names case-insensitive, `+0530` offsets accepted,
  extreme years give a one-line error. Exit codes documented (0/1/2).
- Source checker identifies itself honestly; refusing sites become MANUAL. Data license notice for quoted text.
- CME crypto: US holidays 2026-2027 are rows checked against CME's holiday feed; pauses under 5 minutes are notes.
- HKEX: the "Extended Morning Session" row explained (Rule 501A).
- This machine's time zone: refuse instead of falling back to UTC when it cannot be read.
- Source checker: prints pages read / quotes compared / skipped; `--strict`; empty-page and empty-fingerprint fixes.
- Tests: 77 -> 135.

## 0.1.0 (unreleased)

- First version: `status`, `week`, `holidays`, `sources`, `list`.
- Venues: NYSE, NYSE Arca, Nasdaq (with the overnight session from 2026-12-06), LSE, Xetra, Tokyo, Hong Kong,
  BMV, Lima, Santiago, CME futures, Kraken, Coinbase Exchange, Binance, Hyperliquid, trade[XYZ].
- Data sources retrieved 2026-11-25.
