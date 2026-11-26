---
name: market-hours
description: Answers whether a stock exchange, futures market, crypto venue or tokenized-stock market is open now or at a given date and time, and when it next opens or closes, from a dataset where every session and dated row cites a page on the operator's own site. Use when the user asks "is the market open", "when does NYSE/Nasdaq/LSE/Xetra/Tokyo/Hong Kong/BMV/Lima/Santiago open or close", about holidays or early closes in 2026-2027, about the US overnight (23/5) session from 6 Dec 2026, about CME futures hours, or whether crypto or Hyperliquid stock perps trade on a weekend; also for converting a market's hours into the user's time zone.
---

# market-hours

Tells which markets are open at a moment and when the next open or close is, in the user's time zone. Pure
Python 3.9+, no dependencies (on Windows: `pip install tzdata`). Data: `data/venues/*.json`, one file per venue,
each session and each holiday with the URL of its official page, the date it was read and how it was checked.

## Steps

1. **Work out the moment and the user's time zone.** If the user gives a time without a zone, ask or use the zone
   they have been speaking in; say which one you used. Never guess a zone silently: a one-hour error is the failure
   this tool exists to prevent.
2. **Run it** (the script is in this skill's folder):
   ```bash
   python3 "<this skill's base directory>/scripts/market_hours.py" status [VENUES...] [--at "YYYY-MM-DD HH:MM"] --tz <IANA zone> [--extended] [--json]
   ```
   - `VENUES`: ids (`nyse`, `nasdaq`, `nyse_arca`, `lse`, `xetra`, `tse`, `hkex`, `bmv`, `bvl`, `santiago`,
     `kraken`, `coinbase_exchange`, `binance`, `hyperliquid`, `tradexyz`, ...), MIC codes (`XNYS`), aliases, or a
     kind (`equities`, `futures`, `crypto`, `tokenized`). Nothing = all. `list` shows every venue and its calendar range.
   - `--at` accepts `YYYY-MM-DD HH:MM` (read in `--tz`) or ISO 8601 with an offset. **A date alone is refused by
     `status`**: "30 Dec" starts at a different moment in Tokyo and in New York. When the user asks about a day
     ("is Tokyo open on 30 Dec?", "do futures trade on Sunday?"), run `day VENUE --date 2026-12-30`: it lists every
     session open at any moment of that date in the venue's own zone (also one that began the day before or opens
     that evening), converted to `--tz`. Read the rows, not only the summary line: say from when to when, and add
     `--extended` when the question is about pre-market, after-hours or overnight trading (without it `day` names
     the sessions it left out). `day` and `week` are lists; for "is it open at HH:MM", the reason for a closure or
     the next open, use `status --at`. If the tool says a
     local time happens twice or does not exist (daylight-saving change), ask the user which one they mean and
     pass an offset.
   - Run the script as a single command per call (no `cd ... &&` chains): some agent setups only allow plain
     `python3` calls.
   - `--extended` counts pre-market, after-hours, overnight sessions and auctions as open.
   - Other commands: `day VENUES --date D` (the sessions of one calendar date per venue), `week VENUES` (sessions
     for the next days, cut at the calendar end), `holidays VENUE --year 2027`, `sources VENUE`.
3. **Answer in plain words**, in the user's language and time zone: open or closed, until when or since when the next
   open is, and why when the tool gives a reason (holiday name, early close). Mention the venue's local time when it
   helps.
4. **Pass on every flag the tool prints**: `PROVISIONAL data`, `planned start`, conflicts, `after calendar end`,
   and errors about dates outside the calendar. Do not fill those gaps from memory.
5. **Early closes:** when the note says "early close at ... ; next session opens ...", give both times as printed.
   Do not say the market does not reopen "today" unless the next session the tool gives is on a later date.
6. **`UNKNOWN` means "this dataset does not know".** When the status is `UNKNOWN` (JSON `"open": null`), a row is
   marked `(UNKNOWN)`, or the next change says `hours not in dataset sources` / `hours not in sources`, tell the user
   that the sources this dataset read do not give those hours, repeat the reason in the tool's note, and send them to
   the operator's page (`sources VENUE`). Do not say the operator "has not published" them: the tool does not know
   that. Never turn it into "open" or "closed", and do not lean either way ("probably open"): give the window the
   note gives and say it is not confirmed.
7. **Only what the tool says.** Do not add market colour the tool did not print (volumes, settlement prices, how
   likely a closure is, "as planned").
8. `status`, `day`, `week`, `holidays` and `list` print the date the data was read. If the tool prints a WARNING that the data is old, say so.

## When not to use it, and what to say instead

- **Halts and outages** (a stock halted, a circuit breaker, an exchange outage, a typhoon closure announced today):
  the data is a published calendar, not a live feed. Say so and point to the exchange's status page.
- **Venues or instruments not in `list`** (Bogotá's BVC, Shanghai, Toronto, options, bonds, a specific broker's
  extended hours): say it is not covered; do not improvise hours from memory.
- **Dates outside a venue's calendar range** (`list` shows it, e.g. BMV ends 2026-12-31 because 2027 is not
  published): the tool refuses on purpose. Tell the user the calendar in this dataset ends there and give the
  `calendar_url` line that `sources VENUE` prints (for 24/7 venues it says there is none: point to the pages it lists).
- **Whether a particular broker lets them trade** in an extended or overnight session: depends on the broker.
- **Trading advice** of any kind (best time to trade, what happens at the open): out of scope.

## Facts worth knowing (from the data; `sources VENUE` gives each page)

- US overnight (23/5) trading is planned to start Sunday 6 Dec 2026, 21:00 New York time, on NYSE Arca (firm in its
  regulatory memo) and Nasdaq (its page says expected, pending data-feed readiness and SEC rule changes). Shown with
  `--extended`; the NYSE itself keeps 09:30-16:00. Say "planned".
- BMV (Mexico) moves its hours one hour earlier while New York is on daylight-saving time (rulebook). Lima did the
  same in 2026 by individual notices (27 Apr to 1 Nov); 2027 is not in the data. Santiago keeps 09:05-16:05 local
  time all year.
- trade[XYZ] tokenized-stock perpetuals on Hyperliquid trade 24/7; what changes is whether the price follows the
  US market (Sunday 20:05 to Friday 20:00 New York) or an internal price with movement limits. On US market
  holidays, the evening before them and after 13:00 on US early-close days the tool answers UNKNOWN for the price
  source; pass that on.
- Crypto spot venues have no holidays; maintenance is announced case by case. Only trading-maintenance windows
  already announced when the data was read are in it (they show as UNKNOWN); every crypto answer carries a note
  saying so (for Kraken, Coinbase and Binance, with the page to check). Binance,
  Coinbase Exchange, Hyperliquid and Kraken are marked PROVISIONAL because no rulebook or support page states their
  hours outright.
- CME crypto futures: the data has the regular Saturday maintenance (02:00-04:00 CT); CME extends it on some
  Saturdays, which the data does not know. For a Saturday morning, tell the user to confirm on CME's page.
