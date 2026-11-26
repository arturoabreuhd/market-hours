# market-hours

**Is the market open right now, and when does it next open or close, in your time zone?**

`market-hours` answers that for major stock exchanges (with their 2026-2027 holidays and early closes), CME
futures, the new US overnight session, crypto venues and tokenized US-stock perpetuals on Hyperliquid. Every session
and holiday row carries the URL of the operator's own page (exchange, platform or regulator), the date it was read and
how it was checked. When the sources this dataset read do not give the hours for a case, the tool answers **UNKNOWN**
instead of open or closed.

It ships as a **Claude Code skill** (your own Claude runs it when you ask "is the LSE open on Christmas Eve?")
and as a small Python tool with **no dependencies**. Code: MIT. Data: CC BY 4.0 (see [License](#license)).

## What it is, what it is not, known limits

**It is** a dataset of trading sessions, holidays and early closes, each row pointing to an official page, plus a
tool that turns them into "open / closed / unknown now, and what comes next" for any moment and time zone.
Daylight-saving changes come from the IANA time-zone database, not from hand-typed offsets.

**It is not**
- a live feed: trading halts, outages, circuit breakers and same-day weather closures are not in it;
- complete: 17 venues today (see the table). Bogotá's BVC is left out because its official page and its
  latest announced hours disagree; options, bonds and most futures products are not covered;
- a broker's view: whether *your* broker lets you trade pre-market or overnight is up to the broker;
- trading advice.

**Known limits**
- **Calendars end where the official lists end.** BMV, Lima and Santiago: 2026 only, because their 2027 holidays
  were not published when the data was read; 24/7 venues are answered for 2026-2027 only, the period the data was
  checked for. For a named venue outside its range the tool returns an error (exit 1); `status` with no venue named
  lists such venues as "outside the calendar" and still answers for the rest (exit 0); `week` stops at the range end
  and says so. `list` shows each range.
- **UNKNOWN is a third state.** When the sources this dataset read do not give a day's hours, the tool says
  `UNKNOWN` (`"open": null` in JSON) and does not compute a next open that jumps over that day. Cases: Nasdaq
  after-hours on early-close days; Lima on 24 and 31 Dec 2026 and Santiago on 24 and 30 Dec 2026 (both exchanges have
  shortened those days by separate notice in past years; no notice yet); Xetra's late retail session on 30 Dec 2026
  (the year-end circular gives the closing auction from 14:00 but lists no late session), its whole last session of
  2027 and the late session on 6, 17 and 27 May 2027 (calendar: "trading hours may differ"); the maintenance windows
  Coinbase and Kraken had announced when the data was read (Coinbase 5 Dec 2026 15:00-19:00 UTC, Kraken spot 26 Nov
  2026 08:01-08:16 UTC).
- **"Official" and "provisional", one rule.** A venue is `official` when the operator's own page states the hours of
  every primary session (the ones counted as open without `--extended`); otherwise `provisional`, flagged on every answer (Kraken, Binance, Coinbase
  Exchange, Hyperliquid: their pages describe crypto as 24/7 in general, or say nothing about hours). The validator
  enforces the rule.
- **The US overnight session is planned, not yet running.** It starts Sunday 6 Dec 2026, 21:00 New York time,
  per NYSE Arca's regulatory memo of 10 Nov 2026; Nasdaq's page says the start is expected, pending readiness of the
  consolidated data feeds and SEC rule changes. Answers say "planned" whenever an overnight session is open, about to
  open or listed as open now.
- **Known conflicts are printed.** The BMV's web hours tab shows 07:30-14:00 without a season while its rulebook
  says 08:30-15:00 when the US is on standard time; the tool follows the rulebook and prints the conflict with every
  BMV answer. (A market-data vendor's 5-minute bars for 24-25 Nov 2026 start at 08:30; that is not an official source.)
- **CME.** CME finalises holiday hours about two weeks before each holiday, so 2027 rows may change (printed with
  every equity-futures answer). Crypto futures: the regular Saturday 02:00-04:00 CT maintenance is in the data; CME
  extends it on some Saturdays and those dates are not (printed with every crypto-futures answer). The daily
  16:00-16:02 CT pause is a note on the next close, not the next close itself (during those two minutes the answer is
  CLOSED, opening at 16:02). US holidays in 2026-2027 are rows checked against CME's own holiday feed.
- **Auctions are simplified.** Auctions with random or extendable ends are shown with one time: the earliest
  scheduled end for LSE, Xetra and Lima (the real end can be up to 30 s later in London, with extensions, and up to
  60 s in Lima), the latest for HKEX (16:10). BMV's opening auction ends at a random time just before 08:30. Intraday
  auctions, expiry-day auctions and segment-specific timings are not modelled.
- **Crypto maintenance is mostly not in the data.** Venues announce it case by case on their status pages; only
  windows already announced for trading on the modelled market when the data was read are in it (two, listed by
  `tools/source_stats.py`; wallet-only maintenance and other platforms' maintenance are left out). Every crypto answer
  says so.
- **trade[XYZ] price-source window ignores US holidays.** The tool says when the US-market reference price applies
  by weekly schedule; on US holidays the platform may price internally (its own holiday page lists 2026 only).
- **Hong Kong's "Extended Morning Session".** HKEX's hours page lists a 12:00-13:00 row; under HKEX Rule 501A it
  applies only to designated Extended Trading Securities. The data models the lunch break that applies to ordinary
  shares. On half days the answer says the session ends early and when the next one opens.
- **Tested on macOS only.** The tool needs to know your time zone: it reads `TZ` or `/etc/localtime`, and if it
  cannot (as on Windows), it refuses and asks for `--tz` rather than falling back to UTC. Windows is not tested.
- **The data has a date.** `status`, `day`, `week`, `holidays` and `list` print when the sources were read
  (2026-11-25 for this release) and warn once the data is more than 120 days old. Exchanges change hours: Tokyo adds a
  random close from 12 Oct 2027 (JPX), and press reports (not HKEX itself, as of 25 Nov 2026) say Hong Kong may end
  its lunch break.

## Install

As a Claude Code plugin:

```bash
claude plugin marketplace add arturoabreuhd/market-hours
claude plugin install market-hours@market-hours
```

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
Data read from official sources on 2026-11-25 (market-hours 0.5.0).

VENUE             STATUS   NEXT CHANGE                                             VENUE LOCAL TIME      NOTE
nyse              CLOSED   opens Mon 28 Dec 08:30 CST                              Thu 24 Dec 13:30 EST  closed early today at 13:00 New York time: Christmas Eve
lse               CLOSED   opens Tue 29 Dec 02:00 CST                              Thu 24 Dec 18:30 GMT  closed early today at 12:30 London time: Christmas Holiday half day
cme_crypto        OPEN     closes Sat 26 Dec 02:00 CST (pause 16:00-16:02 first)   Thu 24 Dec 12:30 CST  brief pause Thu 16:00-16:02 CST; Saturday maintenance shown as 02:00-04:00 CT; CME can extend it on specific Saturdays and those dates are not in this dataset. Check cmegroup.com/trading-hours.html for a given Saturday
cme_equity_index  CLOSED   opens Sun 27 Dec 17:00 CST                              Thu 24 Dec 12:30 CST  closed early today at 12:15 Chicago time: Christmas Eve; CME says holiday hours are usually finalised about two weeks before each holiday; 2027 holiday rows may still change
bmv               OPEN     closes Thu 24 Dec 15:00 CST                             Thu 24 Dec 12:30 CST  hours follow the BMV rulebook; the BMV web hours tab shows 07:30-14:00 without a season (conflict, see `sources bmv`)
tradexyz          OPEN     no close within 21 days                                 Thu 24 Dec 13:30 EST  US-market reference price, weekly window for extended-coverage US stocks (holidays not applied): yes, until Fri 25 Dec 20:00 EST
```

"Is Tokyo open on 30 December?" A date is a different moment in each venue's zone, so `day` answers for each venue's own trading date, converted to your zone:

```console
$ python3 skills/market-hours/scripts/market_hours.py day tse hkex --date 2026-12-30 --tz America/New_York
Trading date 2026-12-30 as each venue counts it (its own time zone). Times in America/New_York; venue time in brackets.
Data read from official sources on 2026-11-25 (market-hours 0.5.0).

tse (Tokyo Stock Exchange), 2026-12-30: trading day
  morning              Tue 29 Dec 19:00 EST -> Tue 29 Dec 21:30 EST   [Wed 30 Dec 09:00 -> Wed 30 Dec 11:30 JST]
  afternoon            Tue 29 Dec 22:30 EST -> Wed 30 Dec 01:30 EST   [Wed 30 Dec 12:30 -> Wed 30 Dec 15:30 JST]

hkex (Hong Kong Exchanges (securities market)), 2026-12-30: trading day
  morning              Tue 29 Dec 20:30 EST -> Tue 29 Dec 23:00 EST   [Wed 30 Dec 09:30 -> Wed 30 Dec 12:00 HKT]
  afternoon            Wed 30 Dec 00:00 EST -> Wed 30 Dec 03:00 EST   [Wed 30 Dec 13:00 -> Wed 30 Dec 16:00 HKT]
```

When the sources this dataset read do not give the hours, the answer is UNKNOWN, not open or closed:

```console
$ python3 skills/market-hours/scripts/market_hours.py status bvl santiago --at "2026-12-24 10:00" --tz America/Lima
At Thu 24 Dec 10:00 -05 (2026-12-24 15:00 UTC). Times in America/Lima.
Data read from official sources on 2026-11-25 (market-hours 0.5.0).

VENUE     STATUS   NEXT CHANGE                                             VENUE LOCAL TIME      NOTE
bvl       UNKNOWN  hours not in dataset sources                            Thu 24 Dec 10:00 -05  regular on 2026-12-24, 09:30-15:50 -05: hours not in the sources this dataset read (possible reduced hours (not yet announced)); check the operator
santiago  UNKNOWN  hours not in dataset sources                            Thu 24 Dec 12:00 -03  regular on 2026-12-24, 09:05-16:05 -03: hours not in the sources this dataset read (possible reduced session (not on the official page as of 2026-11-25)); check the operator
```

The US overnight session is planned from Sunday 6 December 2026 (Nasdaq shown; `--extended` includes pre-market, after-hours and overnight):

```console
$ python3 skills/market-hours/scripts/market_hours.py week nasdaq --at "2026-12-04 18:00" --days 3 --extended --tz America/New_York
Data read from official sources on 2026-11-25 (market-hours 0.5.0).

The Nasdaq Stock Market (nasdaq), 3 days from Fri 04 Dec 18:00 EST. Times in America/New_York; venue time in brackets.
  after_hours          Fri 04 Dec 18:00 EST -> Fri 04 Dec 20:00 EST   [Fri 18:00 -> Fri 20:00 EST] (opened earlier)
  overnight            Sun 06 Dec 21:00 EST -> Mon 07 Dec 03:55 EST   [Sun 21:00 -> Mon 03:55 EST]   overnight session: planned start Sun 2026-12-06 21:00 ET. NYSE Arca's memo RM-26-08 states it as firm; Nasdaq's 23/5 page says it is expected, pending SIP readiness and SEC rule changes
  pre_market           Mon 07 Dec 04:00 EST -> Mon 07 Dec 09:30 EST   [Mon 04:00 -> Mon 09:30 EST]
  regular              Mon 07 Dec 09:30 EST -> Mon 07 Dec 16:00 EST   [Mon 09:30 -> Mon 16:00 EST]
  after_hours          Mon 07 Dec 16:00 EST -> Mon 07 Dec 18:00 EST   [Mon 16:00 -> Mon 18:00 EST] (continues)
```

Outside the published calendar the tool refuses instead of guessing (exit code 1):

```console
$ python3 skills/market-hours/scripts/market_hours.py status bmv --at "2027-01-04 09:00" --tz America/Mexico_City
error: bmv: the calendar in this dataset ends 2026-12-31; cannot answer for 2027-01-04. Check the operator's own calendar (https://www.bmv.com.mx/es/grupo-bmv/calendario-de-dias-festivos).
Data read from official sources on 2026-11-25 (market-hours 0.5.0).
```

A local time that happens twice on a daylight-saving change is refused until you give an offset (exit code 2):

```console
$ python3 skills/market-hours/scripts/market_hours.py status nyse --at "2026-11-01 01:30" --tz America/New_York
error: 2026-11-01 01:30 happens twice in America/New_York (clocks fall back). Give an offset: 2026-11-01 01:30-04:00 or 2026-11-01 01:30-05:00.
```

With a Claude Code agent you just ask: *"Is the London Stock Exchange open on Christmas Eve at 12:30 Mexico City time?"* The skill runs the same command and answers in your language, passing on any flag the tool prints.

## Venues

| id | Market | Time zone | Calendar in data | Main sources |
|---|---|---|---|---|
| `nyse` | New York Stock Exchange (core session) | America/New_York | 2026-2027 | nyse.com hours & calendars |
| `nyse_arca` | NYSE Arca Equities, overnight session planned from 2026-12-06 | America/New_York | 2026-2027 | nyse.com; NYSE memo RM-26-08 |
| `nasdaq` | The Nasdaq Stock Market, overnight session planned from 2026-12-06 | America/New_York | 2026-2027 | nasdaq.com holiday page, 2027 calendar PDF, 23/5 page |
| `cme_equity_index` | CME Globex E-mini S&P 500 / Nasdaq-100 futures | America/Chicago | 2026-2027 | cmegroup.com contract specs and holiday hours |
| `cme_crypto` | CME Globex Bitcoin and Ether futures (24/7 since Fri 2026-05-29 16:00 CT; data from the next day) | America/Chicago | 2026-05-30 to 2027-12-31 | cmegroup.com Bitcoin contract specs and holiday-hours feed |
| `lse` | London Stock Exchange (SETS) | Europe/London | 2026-2027 | londonstockexchange.com business days, trading parameters |
| `xetra` | Xetra (Deutsche Börse) | Europe/Berlin | 2026-2027 | cashmarket.deutsche-boerse.com calendars and circulars |
| `tse` | Tokyo Stock Exchange | Asia/Tokyo | 2026-2027 | jpx.co.jp hours and holidays |
| `hkex` | Hong Kong Exchanges (securities) | Asia/Hong_Kong | 2026-2027 | hkex.com.hk trading hours, holiday schedule, trading rules ch. 5 |
| `bmv` | Bolsa Mexicana de Valores | America/Mexico_City | 2026 | BMV Manual Operativo v1.97/2026; BMV holiday page |
| `bvl` | Bolsa de Valores de Lima | America/Lima | 2026-04-27 to 2026-12-31 | BVL daily bulletins (hours notices, holiday table) |
| `santiago` | Bolsa de Santiago | America/Santiago | 2026-11-25 to 2026-12-31 | bolsadesantiago.com hours & holidays |
| `kraken` | Kraken spot crypto (provisional) | UTC | 2026-2027 | kraken.com |
| `coinbase_exchange` | Coinbase Exchange spot crypto (provisional) | UTC | 2026-2027 | coinbase.com trading rules |
| `binance` | Binance spot crypto (provisional) | UTC | 2026-2027 | binance.com academy |
| `hyperliquid` | Hyperliquid core perpetuals (provisional) | UTC | 2026-2027 | Hyperliquid docs |
| `tradexyz` | trade[XYZ] tokenized-stock perps on Hyperliquid (HIP-3) | America/New_York | 2026-08-13 to 2027-12-31 | docs.trade.xyz |

`sources VENUE` prints the official page behind every session, when it was read and how it was checked. Not included: Bogotá (BVC), whose official
page and latest announced hours disagree; other CME products (FX, energy, rates, metals); Cboe EDGX and 24X overnight
sessions (start dates conditional).

## Commands

| Command | What it does |
|---|---|
| `status [VENUES...] [--at T] [--tz Z] [--extended] [--json]` | Open / closed / unknown at T (default now), and what comes next. Default command. |
| `day VENUES... --date D [--extended] [--json]` | One trading date as each venue counts it (in its own time zone): its sessions, or why there are none. |
| `week VENUES... [--at T] [--days N] [--extended] [--json]` | Every session of each venue in the next N×24 hours (N = 1-60), cut at the calendar end. A date alone starts at 00:00 in `--tz`. |
| `holidays [VENUES...] --year Y [--json]` | Closures, early closes and changed hours in a year. |
| `sources [VENUES...]` | The official page behind each session (date read, how checked), and what is unconfirmed. |
| `list [--json]` | Venues, time zones, calendar ranges, data status. |

`VENUES` are ids, ISO MIC codes (`XNYS`), aliases (`"Bolsa Mexicana"`, `cme` for both CME venues) or a kind
(`equities`, `futures`, `crypto`, `tokenized`). `--at` takes `YYYY-MM-DD HH:MM` (read in `--tz`) or ISO 8601 with an
offset. `status` refuses a date without a time, because "30 Dec" is a different moment in Tokyo and in New York; use
`day VENUE --date 2026-12-30` to ask about a venue's trading date. `--tz` takes IANA names only (`America/New_York`,
case-insensitive, or `UTC`); abbreviations like `EST`, fixed offsets like `Etc/GMT+5` and POSIX rules like `EST5EDT` are refused
because they ignore or misstate summer time. The default is this machine's zone (`TZ` or `/etc/localtime`); if it
cannot be determined the tool refuses and asks for `--tz`. The output says which zone it used. Day-first dates like `24/12/2026` are refused, and so is a local time that happens twice or never on a
daylight-saving change: the tool asks for an offset instead of shifting the answer by an hour.

`OPEN` means the main continuous session (for Tokyo and Hong Kong, morning or afternoon). `--extended` also counts
pre-market, after-hours, overnight sessions and auctions. Open is inclusive and close exclusive: at 16:00:00 a
09:30-16:00 market is closed.

Exit codes: `0` every venue answered; `1` at least one venue (or `holidays` year) is outside its calendar (the others are still printed;
in JSON they are in `errors`); `2` bad input (unknown venue, unreadable time or time zone).

## How the data works

One JSON file per venue in [`skills/market-hours/data/venues/`](skills/market-hours/data/venues/), format in
[`SCHEMA.md`](skills/market-hours/data/SCHEMA.md). In short: weekly sessions in the venue's local time, schedule
versions with start dates (e.g. the overnight session from 2026-12-06), and dated exceptions (closed, early close,
changed hours, not published) keyed by the local date on which the session closes. Two venues tie their hours to
New York's daylight-saving time, by rule (BMV) or by announced dates (Lima); both are modelled from their own notices.

**How the rows were checked.** `python3 tools/source_stats.py` counts them: 333 source rows on 54 distinct pages.
When the data was compiled (25-26 Nov 2026), 311 rows were checked by script (the relevant text was found in the page
as saved that day) and 22 by hand (tables, charts or colour-coded calendars with no quotable text, and rows that record
what a page does not say). The quoted text is kept by the maintainers as evidence and is not shipped. The tests show
that the engine reads the data correctly; they do not prove the data is right, which is what the per-row sources are
for.

The shipped checker, `tools/check_sources.py`, re-reads only sites whose terms allow automated access and that answer
it: in this release 12 pages (6 of them PDFs, for which it only notices that the file changed). It compares a
fingerprint of each page with `tools/sources.lock.json`, and with `--evidence FILE` also checks that the quotes kept
by the maintainers are still on the page. The other 42 pages, on sites whose terms forbid robots (NYSE, Nasdaq, CME,
LSEG, HKEX, BMV, Kraken including its status page, trade[XYZ]) or that refuse automated readers (Santiago, Coinbase's legal pages, Binance), are
listed for a person to open in a browser. It prints these counts on every run; `--strict` makes skipped or PDF-only
sources fail the run. How the sources were read in the first version is in
[`NOTICE.md`](skills/market-hours/data/NOTICE.md).

The checker identifies itself as `market-hours-source-check` and does not pretend to be a browser. A ready-made weekly GitHub Actions job is in `ci/` (not active until copied to
`.github/workflows/`); it runs the tests and the checker and opens an issue when something changed.

```bash
./check.sh                         # data validation + tests (offline)
python3 tools/check_sources.py     # re-read the cited pages whose sites allow it (network)
python3 tools/source_stats.py      # count source rows and how they were checked
```

`check.sh` runs 172 tests on Python 3.9. They include: the March and October 2026 and 2027 daylight-saving
switches in London and Frankfurt and the 2026-2027 switches in New York; all 20 US full-day holidays and the three
1 p.m. closes of 2026-2027 on NYSE, Nasdaq and NYSE Arca; the start of the overnight session and its holiday rule;
CME holiday halts; half days in London and Hong Kong; the CME halt-and-reopen on each Monday holiday; the BMV hour change that follows New York; unknown-hours days;
the calendar edge; and bad inputs. Most expected values were typed from the same official pages the data comes from. Santiago is tested on summer time only: no Chilean clock change falls inside its
calendar range.

## Maintenance

This project was reviewed blind, in several rounds, by AI models (Claude) acting as outside reviewers; their findings
were fixed or declared as limits above. No human expert has audited it.

- **Maintainer:** Emergence (https://emergence.augmentedjudgment.com).
- **Report a wrong row:** open a GitHub issue with the official page that shows the right hours.
- **Refresh:** the source check is meant to run weekly once the CI job is enabled; holiday calendars are added when
  exchanges publish the next year (usually in December). Every answer shows the date the data was read.

## License

Code: [MIT](LICENSE). Data in `skills/market-hours/data/`: [CC BY 4.0](LICENSE-DATA); the package metadata says
`MIT AND CC-BY-4.0`. The data is a compilation of facts (session times, dates, links); no text from the operators'
pages is shipped. Some operators restrict the commercial collection or reuse of data from their websites in their site
terms (JPX, Nasdaq and CME, for example); whether that reaches a compilation like this one has not been assessed. See
[`NOTICE.md`](skills/market-hours/data/NOTICE.md), shipped with the package. This is not legal advice.
