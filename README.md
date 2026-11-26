# market-hours

**Is the market open right now, and when does it next open or close, in your time zone?**

`market-hours` answers that for major stock exchanges (with their 2026-2027 holidays and early closes), CME
futures, the planned US overnight session, crypto venues and tokenized US-stock perpetuals on Hyperliquid. Every
session and every dated row (holiday, early close, changed or unknown hours) carries the URL of a page on the
operator's own site (exchange, platform or its documentation), the date it was read and how it was checked. When the sources this dataset read do not give the hours for a case, the tool answers
**UNKNOWN** instead of open or closed.

It ships as a **Claude Code skill** (your own Claude runs it when you ask "is the LSE open on Christmas Eve?")
and as a small Python tool with **no dependencies**. Code: MIT. Data: CC BY 4.0 (see [License](#license)).

It was reviewed blind, in several rounds, by AI models (Claude) acting as outside reviewers. **No human expert has
audited it.** Their BLOCKING and IMPORTANT findings, what the tool does about each today and the test that covers it
(or that it is only declared) are in
[`ATTACKS.md`](ATTACKS.md).

## What it is

A dataset of trading sessions, holidays and early closes (<!-- gen:venue_count -->17 venues<!-- /gen:venue_count -->), each
row pointing to an official page, plus a tool that turns them into "open / closed / unknown at this moment, and what
comes next" for any moment and time zone. Daylight-saving changes come from the IANA time-zone database, not from
hand-typed offsets. `status` is the core: one moment, one answer per venue. `day` and `week` list sessions from the
same intervals `status` uses and say so in their output; they do not give the next open. `day` prints what the
data says about the date (holiday, early close, cancelled evening session, changed or unknown hours); `week` prints the
note of each row and nothing about the gaps.

## What it is not

- **Not a live feed.** Trading halts, outages, circuit breakers and same-day weather closures are not in it.
- **Not independently verified.** The rows were typed from the operators' pages by the maintainers. Most of those
  pages are on sites that forbid or refuse automated reading, so nobody outside can re-check them with a program (see
  the first known limit).
- **Not complete.** Only the venues in the table below. Bogotá's BVC is left out because its official page and its
  latest announced hours disagree; options, bonds and most futures products are not covered.
- **Not a broker's view.** Whether *your* broker lets you trade pre-market or overnight is up to the broker.
- **Not trading advice.**

## Known limits

### 1. Who can check the data

<!-- gen:checkable_summary -->
For 12 of the 17 venues no outside reader can re-check a single row with a program, because every page they cite is on a site that forbids or refuses automated access: `binance`, `bmv`, `cme_crypto`, `cme_equity_index`, `hkex`, `kraken`, `lse`, `nasdaq`, `nyse`, `nyse_arca`, `santiago` and `tradexyz`. Partly checkable: `coinbase_exchange`. Every cited page fetchable: `bvl`, `hyperliquid`, `tse` and `xetra`.
<!-- /gen:checkable_summary -->

<!-- gen:checkable_table -->
| Venue | Cited pages | The shipped checker tries to fetch | Left for a person |
|---|---|---|---|
| `binance` | 1 | 0 | 1 |
| `bmv` | 2 | 0 | 2 |
| `bvl` | 2 | 2 | 0 |
| `cme_crypto` | 16 | 0 | 16 |
| `cme_equity_index` | 21 | 0 | 21 |
| `coinbase_exchange` | 2 | 1 | 1 |
| `hkex` | 3 | 0 | 3 |
| `hyperliquid` | 1 | 1 | 0 |
| `kraken` | 2 | 0 | 2 |
| `lse` | 3 | 0 | 3 |
| `nasdaq` | 3 | 0 | 3 |
| `nyse` | 1 | 0 | 1 |
| `nyse_arca` | 2 | 0 | 2 |
| `santiago` | 1 | 0 | 1 |
| `tradexyz` | 3 | 0 | 3 |
| `tse` | 3 | 3 | 0 |
| `xetra` | 5 | 5 | 0 |
<!-- /gen:checkable_table -->

The shipped checker (`tools/check_sources.py`) only notices that a page it may fetch has changed; it does not compare
hours. For the venues with nothing fetchable, the only check is a person opening the page (`sources VENUE` prints each URL, the venue's notes and its other cited pages). The tests show that the engine reads the data as written; they do not show that the data is right.

### 2. UNKNOWN, one rule

A session on a date is answered OPEN or CLOSED only when a source the dataset read states its hours for that date:
the operator's regular schedule, or a dated row (holiday, early close, changed hours). In the other cases the maintainers type the
row as `unknown`, and inside an `unknown` span the tool answers `UNKNOWN` (`"open": null` in JSON) and, in any state,
gives no next open that jumps over it (tested on every venue). Whether every doubtful case was typed as `unknown` is
a judgement made row by row; no test can show it. The cases, each with its clause:

- a source read marks the date as different without giving the hours;
- the source gives the day's change but not that session's hours;
- the hours would have to be inferred from something else on the page;
- the operator has changed that date by separate notice in earlier years and no notice is in the sources read
  (for Santiago the earlier change is known from press reports only);
- the operator announced an interruption of trading on the modelled market;
- the source describes a change this dataset does not model.

Every `unknown` row in the data (the validator requires each to name its clause, and a test walks all of them through
`status`, `day`, `week` and JSON):

<!-- gen:unknown_table -->
| Venue | Sessions | Span (venue time) | Dates | Why (clause of the UNKNOWN rule) |
|---|---|---|---|---|
| `bvl` | every session | whole session | 2026-12-24, 2026-12-31 | the operator has changed this date by separate notice before; no notice in the sources read |
| `coinbase_exchange` | continuous | 15:00 to 19:00 | 2026-12-05 | the operator announced an interruption of trading |
| `kraken` | continuous | 08:01 to 08:16 | 2026-11-26 | the operator announced an interruption of trading |
| `nasdaq` | after_hours | 13:00 to 20:00 | 2026-11-27, 2026-12-24, 2027-11-26 | the source gives the day's change but not this session's hours |
| `nyse_arca` | late | 13:00 to 17:00 | 2026-11-27, 2026-12-24, 2027-11-26 | the hours would have to be inferred |
| `santiago` | every session | whole session | 2026-12-24, 2026-12-30 | the operator has changed this date by separate notice before; no notice in the sources read |
| `tradexyz` | external_price | 20:05 to 24:00 | 2026-09-06, 2027-01-17, 2027-02-14, 2027-05-30, 2027-07-04, 2027-09-05 | the source describes a change this dataset does not model |
| `tradexyz` | external_price | whole session | 2026-09-07, 2026-11-26, 2026-12-25, 2027-01-01, 2027-01-18, 2027-02-15, 2027-03-26, 2027-05-31, 2027-06-18, 2027-07-05, 2027-09-06, 2027-11-25, 2027-12-24 | the source describes a change this dataset does not model |
| `tradexyz` | external_price | 00:00 to 04:00 | 2026-09-08, 2026-11-27, 2027-01-19, 2027-02-16, 2027-06-01, 2027-07-06, 2027-09-07, 2027-11-26 | the source describes a change this dataset does not model |
| `tradexyz` | external_price | 20:00 to 24:00 | 2026-11-25, 2026-12-31, 2027-03-25, 2027-06-17, 2027-11-24, 2027-12-23 | the source describes a change this dataset does not model |
| `tradexyz` | external_price | 13:00 to 20:00 | 2026-11-27, 2027-11-26 | the source describes a change this dataset does not model |
| `tradexyz` | external_price | 13:00 to 24:00 | 2026-12-24 | the source describes a change this dataset does not model |
| `xetra` | extended_retail_late | 14:00 to 22:00 | 2026-12-30 | the source gives the day's change but not this session's hours |
| `xetra` | every session | whole session | 2027-05-06, 2027-05-17, 2027-05-27, 2027-12-30 | a source read marks the date as different, without the hours |
<!-- /gen:unknown_table -->

One level up, the same idea for a whole venue: when the operator's page does not state the regular hours outright, the
venue is `provisional` and every `status`, `day`, `week`, `holidays`, `sources` and `list` answer for it says so, in
text and, where the command has `--json`, in JSON
(<!-- gen:provisional -->`binance`, `coinbase_exchange`, `hyperliquid` and `kraken`<!-- /gen:provisional -->: their pages describe crypto as 24/7 in general, or say nothing
about hours). Otherwise it is `official`. The validator checks that the label agrees with the `states_hours` field
typed next to each primary session; it cannot check the page.

What UNKNOWN does not cover: a change the sources read did not announce. A venue can still shorten a day the data
shows as normal.

### 3. The rest

"Answer" below means a row or block that gives a state or a list of sessions for a venue. An error, or a line that
only says a venue is outside its calendar, carries the data date and nothing else.

- **Calendars end where the official lists end**
  (<!-- gen:calendar_ends -->`bmv`, `bvl` and `santiago` end 2026-12-31; `binance`, `cme_crypto`, `cme_equity_index`, `coinbase_exchange`, `hkex`, `hyperliquid`, `kraken`, `lse`, `nasdaq`, `nyse`, `nyse_arca`, `tradexyz`, `tse` and `xetra` end 2027-12-31<!-- /gen:calendar_ends -->). BMV, Lima and Santiago stop in 2026 because their 2027
  holidays were not published when the data was read; 24/7 venues are answered only for the period the data was
  checked for. For a named venue outside its range the tool returns an error (exit 1); `status` with no venue named
  lists such venues as "outside the calendar" and still answers for the rest (exit 0); `week` stops at the range end
  and says so. `list` shows each range.
- **`day` and `week` are lists, not verdicts.** `day VENUE --date D` lists every session open at any moment of
  calendar date D in the venue's own zone, including one that started the day before (CME's session that began the
  previous evening) or that opens that evening (CME on a Sunday, the overnight session). Without `--extended` it
  counts only the primary session and names the others it left out. Neither command gives the
  next open, and `week` says nothing about a gap; a test checks that for every venue the state `status` gives at a moment is the one their lists imply.
- **The US overnight session is planned, not yet running.** It starts Sunday 6 Dec 2026, 21:00 New York time,
  per NYSE Arca's regulatory memo of 10 Nov 2026; Nasdaq's page says the start is expected, pending readiness of the
  consolidated data feeds and SEC rule changes. `status`, `day` and `week` print "planned" next to the session.
- **Known conflicts are printed.** The BMV's web hours tab shows 07:30-14:00 without a season while its rulebook
  says 08:30-15:00 when the US is on standard time; the tool follows the rulebook and prints the conflict with every
  BMV `status`, `day`, `week`, `holidays` and `sources` answer, in text and in JSON (`notes`). (A market-data vendor's 5-minute bars for 24-25 Nov 2026 start
  at 08:30; that is not an official source.)
- **CME.** CME finalises holiday hours about two weeks before each holiday, so 2027 rows may change (a note on
  every equity-futures `status`, `day`, `week`, `holidays` and `sources` answer). Crypto futures: the regular Saturday 02:00-04:00 CT maintenance is in the data; CME
  extends it on some Saturdays and those dates are not (same note on every crypto-futures answer). The daily
  16:00-16:02 CT pause is a note on the next close, not the next close itself (during those two minutes the answer is
  CLOSED, opening at 16:02); while open, the next open given is the one after that close.
- **Auctions are simplified.** Auctions with random or extendable ends are shown with one time: the earliest
  scheduled end for LSE, Xetra and Lima (the real end can be up to 30 s later in London, with extensions, and up to
  60 s in Lima), the latest for HKEX (16:10). BMV's opening auction ends at a random time just before 08:30. Tokyo's
  closing auction is not a separate session here: the afternoon session is shown to 15:30 although continuous trading
  ends at 15:25 (JPX), so for those five minutes OPEN means the closing auction; the random close JPX plans from
  12 Oct 2027 (up to 30 s before 15:30) is not modelled. Intraday
  auctions, expiry-day auctions and segment-specific timings are not modelled.
- **Crypto maintenance is mostly not in the data.** Venues announce it case by case on their status pages, often a day
  ahead, so this part of the data is out of date within a day of being read. Only windows already announced for
  trading on the modelled market when the data was read are in it
  (<!-- gen:maintenance -->announced trading-maintenance windows in the data: coinbase_exchange 2026-12-05 15:00-19:00 UTC; kraken 2026-11-26 08:01-08:16 UTC<!-- /gen:maintenance -->); wallet-only maintenance and other platforms' maintenance are
  left out. The Kraken window is kept as announced; the operator's status page later showed a shorter interruption.
  Every crypto `status`, `day`, `week`, `holidays` and `sources` answer carries a note saying so, in text and in JSON
  (for Kraken, Coinbase and Binance with the page to check).
- **trade[XYZ]: trading is 24/7; only the price source has hours.** `status`, `day` and `week` say whether the US-market reference
  price applies by the weekly window. On US market holidays, from 20:00 the evening before, and after 13:00 on US
  early-close days, and until 04:00 the morning after a holiday, it answers UNKNOWN for the price source (the platform's holiday page lists closures of the external
  market, for 2026 only; the dataset does not model the exact switch times).
- **Hong Kong's "Extended Morning Session".** HKEX's hours page lists a 12:00-13:00 row; under HKEX Rule 501A it
  applies only to designated Extended Trading Securities. The data models the lunch break that applies to ordinary
  shares. On half days `status` says the session ends early and when the next one opens; `day` names the early close.
- **Tested on macOS only.** The tool needs to know your time zone: it reads `TZ` or `/etc/localtime`, and if it
  cannot (as on Windows), it refuses and asks for `--tz` rather than falling back to UTC. Windows is not tested.
- **The data has a date.** `status`, `day`, `week`, `holidays` and `list` print the oldest date on which a venue's
  sources were read (rows were read <!-- gen:read_dates -->2026-11-25 to 2026-11-26<!-- /gen:read_dates -->) and warn once the data is more
  than 120 days old. Exchanges change hours: Tokyo adds a random close from 12 Oct 2027 (JPX), and press reports (not
  HKEX itself, as of 25 Nov 2026) say Hong Kong may end its lunch break.

## Install

As a Claude Code plugin:

```bash
claude plugin marketplace add arturoabreuhd/market-hours
claude plugin install market-hours@market-hours
```

The repository is not public yet: until it is, both commands above and below fail for anyone but the maintainers,
and so does "open a GitHub issue". From a copy of the files, the `python3` line works as is.

Or just clone and run with any Python 3.9+ (on Windows also `pip install tzdata`):

```bash
git clone https://github.com/arturoabreuhd/market-hours && cd market-hours
python3 skills/market-hours/scripts/market_hours.py status
```

## Examples (real output)

Christmas Eve 2026, seen from Mexico City. NYSE, London and CME equity futures closed early; CME crypto futures, BMV and the tokenized-stock perps are trading (the CME crypto 16:00 two-minute pause is a note, not a close):

```console
$ python3 skills/market-hours/scripts/market_hours.py status nyse lse cme bmv tradexyz --at "2026-12-24 12:30" --tz America/Mexico_City
At Thu 24 Dec 12:30 CST (2026-12-24 18:30 UTC). Times in America/Mexico_City.
Data read from official sources on 2026-11-25 (market-hours 0.6.0).

VENUE             STATUS   NEXT CHANGE                                             VENUE LOCAL TIME      NOTE
nyse              CLOSED   opens Mon 28 Dec 08:30 CST                              Thu 24 Dec 13:30 EST  closed early today at 13:00 New York time: Christmas Eve
lse               CLOSED   opens Tue 29 Dec 02:00 CST                              Thu 24 Dec 18:30 GMT  closed early today at 12:30 London time: Christmas Holiday half day
cme_crypto        OPEN     closes Sat 26 Dec 02:00 CST (pause 16:00-16:02 first)   Thu 24 Dec 12:30 CST  brief pause Thu 16:00-16:02 CST; Saturday maintenance shown as 02:00-04:00 CT; CME can extend it on specific Saturdays and those dates are not in this dataset. Check cmegroup.com/trading-hours.html for a given Saturday
cme_equity_index  CLOSED   opens Sun 27 Dec 17:00 CST                              Thu 24 Dec 12:30 CST  closed early today at 12:15 Chicago time: Christmas Eve; CME says holiday hours are usually finalised about two weeks before each holiday; 2027 holiday rows may still change
bmv               OPEN     closes Thu 24 Dec 15:00 CST                             Thu 24 Dec 12:30 CST  hours follow the BMV rulebook; the BMV web hours tab shows 07:30-14:00 without a season (conflict, see `sources bmv`)
tradexyz          OPEN     no close within 21 days                                 Thu 24 Dec 13:30 EST  US-market reference price (weekly window for extended-coverage US stocks): UNKNOWN until Fri 25 Dec 20:00 EST, not in this dataset's sources (US early close (Christmas Eve): price source not known after 13:00)
```

"Is Tokyo open on 30 December?" A date is a different moment in each venue's zone, so `day` lists the sessions of that date in each venue's own zone, converted to yours:

```console
$ python3 skills/market-hours/scripts/market_hours.py day tse hkex --date 2026-12-30 --tz America/New_York
Date 2026-12-30 in each venue's own time zone. Times in America/New_York; venue time in brackets.
Lists every session open at any moment of that date, also one that started the day before or ends the day after, from the same intervals `status` uses. For the state at one moment or the next open, ask `status --at`.
Data read from official sources on 2026-11-25 (market-hours 0.6.0).

tse (Tokyo Stock Exchange), 2026-12-30: at least one session is open on this date (listed below)
  morning              Tue 29 Dec 19:00 EST -> Tue 29 Dec 21:30 EST   [Wed 30 Dec 09:00 JST -> Wed 30 Dec 11:30 JST]
  afternoon            Tue 29 Dec 22:30 EST -> Wed 30 Dec 01:30 EST   [Wed 30 Dec 12:30 JST -> Wed 30 Dec 15:30 JST]

hkex (Hong Kong Exchanges (securities market)), 2026-12-30: at least one session is open on this date (listed below)
  morning              Tue 29 Dec 20:30 EST -> Tue 29 Dec 23:00 EST   [Wed 30 Dec 09:30 HKT -> Wed 30 Dec 12:00 HKT]
  afternoon            Wed 30 Dec 00:00 EST -> Wed 30 Dec 03:00 EST   [Wed 30 Dec 13:00 HKT -> Wed 30 Dec 16:00 HKT]
  note: not counted without --extended, but open or listed on this date: closing_auction, pre_opening (run again with --extended)
```

When the sources this dataset read do not give the hours, the answer is UNKNOWN, not open or closed:

```console
$ python3 skills/market-hours/scripts/market_hours.py status bvl santiago --at "2026-12-24 10:00" --tz America/Lima
At Thu 24 Dec 10:00 -05 (2026-12-24 15:00 UTC). Times in America/Lima.
Data read from official sources on 2026-11-25 (market-hours 0.6.0).

VENUE     STATUS   NEXT CHANGE                                             VENUE LOCAL TIME      NOTE
bvl       UNKNOWN  hours not in dataset sources                            Thu 24 Dec 10:00 -05  regular on 2026-12-24, 09:30-15:50 -05: hours not in the sources this dataset read (possible reduced hours (no notice in the sources read as of 2026-11-24)); check the operator
santiago  UNKNOWN  hours not in dataset sources                            Thu 24 Dec 12:00 -03  regular on 2026-12-24, 09:05-16:05 -03: hours not in the sources this dataset read (possible reduced session (not on the official page as of 2026-11-25)); check the operator
```

"Do ES futures trade on Sunday?" The session that opens Sunday evening is on Sunday's list, and so is the reopening on a holiday (Thanksgiving shown):

```console
$ python3 skills/market-hours/scripts/market_hours.py day cme_equity_index --date 2026-11-29 --tz America/New_York
Date 2026-11-29 in each venue's own time zone. Times in America/New_York; venue time in brackets.
Lists every session open at any moment of that date, also one that started the day before or ends the day after, from the same intervals `status` uses. For the state at one moment or the next open, ask `status --at`.
Data read from official sources on 2026-11-25 (market-hours 0.6.0).

cme_equity_index (CME Globex equity index futures (E-mini S&P 500, E-mini Nasdaq-100)), 2026-11-29: at least one session is open on this date (listed below)
  globex               Sun 29 Nov 18:00 EST -> Mon 30 Nov 17:00 EST   [Sun 29 Nov 17:00 CST -> Mon 30 Nov 16:00 CST] (continues past this date)
  note: CME says holiday hours are usually finalised about two weeks before each holiday; 2027 holiday rows may still change
```

```console
$ python3 skills/market-hours/scripts/market_hours.py day cme_equity_index --date 2026-11-26 --tz America/Chicago
Date 2026-11-26 in each venue's own time zone. Times in America/Chicago; venue time in brackets.
Lists every session open at any moment of that date, also one that started the day before or ends the day after, from the same intervals `status` uses. For the state at one moment or the next open, ask `status --at`.
Data read from official sources on 2026-11-25 (market-hours 0.6.0).

cme_equity_index (CME Globex equity index futures (E-mini S&P 500, E-mini Nasdaq-100)), 2026-11-26: at least one session is open on this date (listed below)
  globex               Wed 25 Nov 17:00 CST -> Thu 26 Nov 12:00 CST   [Wed 25 Nov 17:00 CST -> Thu 26 Nov 12:00 CST] (open since before this date)   early close: Thanksgiving Day
  globex               Thu 26 Nov 17:00 CST -> Fri 27 Nov 12:15 CST   [Thu 26 Nov 17:00 CST -> Fri 27 Nov 12:15 CST] (continues past this date)   early close: Day after Thanksgiving
  note: CME says holiday hours are usually finalised about two weeks before each holiday; 2027 holiday rows may still change
```

The US overnight session is planned from Sunday 6 December 2026 (Nasdaq shown; `--extended` includes pre-market, after-hours and overnight):

```console
$ python3 skills/market-hours/scripts/market_hours.py week nasdaq --at "2026-12-04 18:00" --days 3 --extended --tz America/New_York
Data read from official sources on 2026-11-25 (market-hours 0.6.0).
Sessions only, from the same intervals `status` uses: a gap means closed, UNKNOWN or past the calendar end, and `week` does not say which or why; times are cut to the window asked for; ask `status --at` for a given moment.

The Nasdaq Stock Market (nasdaq), 3 days from Fri 04 Dec 18:00 EST. Times in America/New_York; venue time in brackets.
  after_hours          Fri 04 Dec 18:00 EST -> Fri 04 Dec 20:00 EST   [Fri 18:00 EST -> Fri 20:00 EST] (opened earlier)
  overnight            Sun 06 Dec 21:00 EST -> Mon 07 Dec 03:55 EST   [Sun 21:00 EST -> Mon 03:55 EST]   overnight session: planned start Sun 2026-12-06 21:00 ET. NYSE Arca's memo RM-26-08 states it as firm; Nasdaq's 23/5 page says it is expected, pending SIP readiness and SEC rule changes
  pre_market           Mon 07 Dec 04:00 EST -> Mon 07 Dec 09:30 EST   [Mon 04:00 EST -> Mon 09:30 EST]
  regular              Mon 07 Dec 09:30 EST -> Mon 07 Dec 16:00 EST   [Mon 09:30 EST -> Mon 16:00 EST]
  after_hours          Mon 07 Dec 16:00 EST -> Mon 07 Dec 18:00 EST   [Mon 16:00 EST -> Mon 18:00 EST] (continues)
```

Outside the published calendar the tool refuses instead of guessing (exit code 1):

```console
$ python3 skills/market-hours/scripts/market_hours.py status bmv --at "2027-01-04 09:00" --tz America/Mexico_City
error: bmv: the calendar in this dataset ends 2026-12-31; cannot answer for 2027-01-04. Check the operator's own calendar (https://www.bmv.com.mx/es/grupo-bmv/calendario-de-dias-festivos).
Data read from official sources on 2026-11-25 (market-hours 0.6.0).
```

A local time that happens twice on a daylight-saving change is refused until you give an offset (exit code 2):

```console
$ python3 skills/market-hours/scripts/market_hours.py status nyse --at "2026-11-01 01:30" --tz America/New_York
error: 2026-11-01 01:30 happens twice in America/New_York (clocks fall back). Give an offset: 2026-11-01 01:30-04:00 or 2026-11-01 01:30-05:00.
```

With a Claude Code agent you just ask: *"Is the London Stock Exchange open on Christmas Eve at 12:30 Mexico City time?"* The skill runs the same command and answers in your language, passing on any flag the tool prints.

## Venues

<!-- gen:venue_table -->
| id | Market | Time zone | Calendar in data | Data status | Sites cited |
|---|---|---|---|---|---|
| `binance` | Binance (spot crypto) | UTC | 2026-01-01 to 2027-12-31 | provisional | binance.com |
| `bmv` | Bolsa Mexicana de Valores | America/Mexico_City | 2026-01-01 to 2026-12-31 | official | bmv.com.mx |
| `bvl` | Bolsa de Valores de Lima (nuam) | America/Lima | 2026-04-27 to 2026-12-31 | official | documents.bvl.com.pe |
| `cme_crypto` | CME Globex cryptocurrency futures (Bitcoin, Ether) | America/Chicago | 2026-05-30 to 2027-12-31 | official | cmegroup.com |
| `cme_equity_index` | CME Globex equity index futures (E-mini S&P 500, E-mini Nasdaq-100) | America/Chicago | 2026-01-01 to 2027-12-31 | official | cmegroup.com |
| `coinbase_exchange` | Coinbase Exchange (spot crypto) | UTC | 2026-01-01 to 2027-12-31 | provisional | coinbase.com, status.exchange.coinbase.com |
| `hkex` | Hong Kong Exchanges (securities market) | Asia/Hong_Kong | 2026-01-01 to 2027-12-31 | official | hkex.com.hk |
| `hyperliquid` | Hyperliquid (perpetuals, core markets) | UTC | 2026-01-01 to 2027-12-31 | provisional | hyperliquid.gitbook.io |
| `kraken` | Kraken (spot crypto) | UTC | 2026-01-01 to 2027-12-31 | provisional | kraken.com, status.kraken.com |
| `lse` | London Stock Exchange (SETS order book) | Europe/London | 2026-01-01 to 2027-12-31 | official | londonstockexchange.com |
| `nasdaq` | The Nasdaq Stock Market | America/New_York | 2026-01-01 to 2027-12-31 | official | nasdaq.com |
| `nyse` | New York Stock Exchange | America/New_York | 2026-01-01 to 2027-12-31 | official | nyse.com |
| `nyse_arca` | NYSE Arca Equities | America/New_York | 2026-01-01 to 2027-12-31 | official | nyse.com |
| `santiago` | Bolsa de Santiago (nuam) | America/Santiago | 2026-11-25 to 2026-12-31 | official | bolsadesantiago.com |
| `tradexyz` | trade[XYZ] tokenized US-stock perpetuals on Hyperliquid (HIP-3) | America/New_York | 2026-08-13 to 2027-12-31 | official | docs.trade.xyz |
| `tse` | Tokyo Stock Exchange | Asia/Tokyo | 2026-01-01 to 2027-12-31 | official | jpx.co.jp |
| `xetra` | Xetra (Deutsche Börse) | Europe/Berlin | 2026-01-01 to 2027-12-31 | official | cashmarket.deutsche-boerse.com |
<!-- /gen:venue_table -->

`sources VENUE` prints the official page behind every session and behind the dated rows, when each was read and how it was checked. Not included: Bogotá (BVC), whose official
page and latest announced hours disagree; other CME products (FX, energy, rates, metals); Cboe EDGX and 24X overnight
sessions (start dates conditional).

## Commands

| Command | What it does |
|---|---|
| `status [VENUES...] [--at T] [--tz Z] [--extended] [--json]` | Open / closed / unknown at T (default now), and what comes next. Default command. |
| `day VENUES... --date D [--extended] [--json]` | One calendar date in each venue's own time zone: every session open at any moment of it (also one that began the day before or opens that evening). A list, not a verdict. |
| `week VENUES... [--at T] [--days N] [--extended] [--json]` | Every session of each venue in the next N×24 hours (N = 1-60), cut at the calendar end. A date alone starts at 00:00 in `--tz`; a date with an offset and no time is refused. A list, not a verdict. |
| `holidays [VENUES...] --year Y [--json]` | The dated rows of a year: closures, early closes, changed or unknown hours, and dates recorded as checked with normal hours. |
| `sources [VENUES...]` | The official page behind each session and behind the dated rows (date read, how checked), and what is unconfirmed. |
| `list [--json]` | Venues, time zones, calendar ranges, data status. |

`VENUES` are ids, ISO MIC codes (`XNYS`), aliases (`"Bolsa Mexicana"`, `cme` for both CME venues) or a kind
(`equities`, `futures`, `crypto`, `tokenized`). `--at` takes `YYYY-MM-DD HH:MM` (read in `--tz`) or ISO 8601 with an
offset. `status` refuses a date without a time, because "30 Dec" is a different moment in Tokyo and in New York; use
`day VENUE --date 2026-12-30` to ask about that date in the venue's own zone. `--tz` takes IANA names that contain a slash (`America/New_York`,
case-insensitive; older links such as `US/Eastern` work too) or `UTC`; `GMT`, every other name without a slash (`Japan`, `CET`) and every name under `Etc/` except `Etc/UTC` are refused; abbreviations like `EST`, fixed offsets like `Etc/GMT+5` and POSIX rules like `EST5EDT` are refused
because they ignore or misstate summer time. The default is this machine's zone (`TZ` or `/etc/localtime`); if it
cannot be determined the tool refuses and asks for `--tz`. The output says which zone it used. Day-first dates like `24/12/2026` are refused, and so is a local time that happens twice or never on a
daylight-saving change: the tool asks for an offset instead of shifting the answer by an hour.

`OPEN` means the main continuous session (for Tokyo and Hong Kong, morning or afternoon). `--extended` also counts
every other session in the venue's file: pre-market, after-hours, overnight sessions, auctions, Xetra's extended retail
service and the order-entry pre-open phases of Lima and Santiago. Open is inclusive and close exclusive: at 16:00:00 a
09:30-16:00 market is closed.

Exit codes: `0` every venue answered; `1` some venue (or `holidays` year) is outside its calendar (the others are still printed;
in JSON they are in `errors`, or marked `"covered": false` by `holidays`); `2` bad input (unknown venue, unreadable time or time zone).

## How the data works

One JSON file per venue in [`skills/market-hours/data/venues/`](skills/market-hours/data/venues/), format in
[`SCHEMA.md`](skills/market-hours/data/SCHEMA.md). In short: weekly sessions in the venue's local time, schedule
versions with start dates (e.g. the overnight session from 2026-12-06), and dated exceptions (closed, early close,
changed hours, unknown) keyed by the local date on which the session closes. BMV and Lima tie their hours to
New York's daylight-saving time, by rule (BMV) or by announced dates (Lima); both are modelled from their own notices.

**How the rows were checked.** `python3 tools/source_stats.py` counts them:
<!-- gen:source_counts -->
372 source rows on 55 distinct pages, read 2026-11-25 to 2026-11-26. When the data was compiled, 309 rows were checked by script (the relevant text was found in the page as saved that day) and 63 by hand (tables, charts or colour-coded calendars with no quotable text, pages opened in a browser, and rows that record what a page does not say).
<!-- /gen:source_counts -->
The quoted text is kept by the maintainers as evidence and is not shipped.

The shipped checker, `tools/check_sources.py`, does not compare hours. It compares a fingerprint of each page it may
read with `tools/sources.lock.json` (and, with `--evidence FILE`, checks that the quotes kept by the maintainers are
still on the page):
<!-- gen:checker_counts -->
of the 55 cited pages it tries to fetch 12 (6 of them PDFs, for which it only notices that the file changed) and lists the other 43 for a person to open in a browser: 40 on sites whose terms forbid automated access (bmv.com.mx, docs.trade.xyz, status.kraken.com, www.bmv.com.mx, www.cmegroup.com, www.hkex.com.hk, www.kraken.com, www.londonstockexchange.com, www.nasdaq.com, www.nyse.com) and 3 on sites that refuse automated readers (www.binance.com, www.bolsadesantiago.com, www.coinbase.com).
<!-- /gen:checker_counts -->
A site can also refuse the checker on a given day; it then lists that page for a person too, and prints the counts of
that run. `--strict` makes skipped or PDF-only sources fail the run. How the sources were read in the first version is
in [`NOTICE.md`](skills/market-hours/data/NOTICE.md).

The checker identifies itself as `market-hours-source-check` and does not pretend to be a browser. A ready-made weekly GitHub Actions job is in `ci/` (not active until copied to
`.github/workflows/`); it runs the tests and the checker and opens an issue when something changed.

```bash
./check.sh                         # data validation + tests (offline)
python3 tools/check_sources.py     # re-read the cited pages whose sites allow it (network)
python3 tools/source_stats.py      # count source rows and how they were checked
```

`check.sh` runs the data validation, the documentation check (`tools/docs.py --check`: the counts, tables and
console examples of this file that are marked as generated are rebuilt and compared) and the tests, on Python 3.9 when `uv` is installed. The tests
include: the March and October 2026 and 2027 daylight-saving switches in London and Frankfurt and the 2026-2027
switches in New York; <!-- gen:us_days -->the 20 US full-day holidays and the 3 early closes of 2026-2027 in the NYSE rows<!-- /gen:us_days -->, on NYSE, Nasdaq and NYSE Arca; the start of the
overnight session and its holiday rule; CME holiday halts and the halt-and-reopen on each Monday holiday; Sundays and
holiday evenings in `day`; half days in London and Hong Kong; the BMV hour change that follows New York; every
`unknown` row; `status` against `day` and `week` on every venue; the calendar edge; and bad inputs. Most expected
values were typed from the same official pages the data comes from, so a row misread from a page would pass.
Santiago is tested on summer time only: no Chilean clock change falls inside its calendar range.

## Maintenance

Reviewed blind by AI models only (see the top of this file and [`ATTACKS.md`](ATTACKS.md)); no human expert has
audited it.

- **Maintainer:** Emergence (https://emergence.augmentedjudgment.com).
- **Report a wrong row:** open a GitHub issue with the official page that shows the right hours.
- **Refresh:** the source check is meant to run weekly once the CI job is enabled; holiday calendars are added when
  exchanges publish the next year (usually in December). Answers show the date the data was read (see below what
  counts as an answer).

## License

Code: [MIT](LICENSE). Data in `skills/market-hours/data/`: [CC BY 4.0](LICENSE-DATA); the package metadata says
`MIT AND CC-BY-4.0`. The data is a compilation of facts (session times, dates, links); no text from the operators'
pages is shipped. Some operators restrict the commercial collection or reuse of data from their websites in their site
terms (JPX, Nasdaq and CME, for example); whether that reaches a compilation like this one has not been assessed. See
[`NOTICE.md`](skills/market-hours/data/NOTICE.md), shipped with the package. This is not legal advice.
