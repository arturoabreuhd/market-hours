# Venue data format

One JSON file per venue in `venues/`. Data license: CC BY 4.0 (see `LICENSE-DATA` at the repo root).
Every session and every exception carries its own `source`: `url`, `retrieved`, `check` (`script` or `manual`), and
for primary sessions `states_hours`. A row without an official source does not go in. One rule for the label: a venue
is `"status": "official"` when the operator's page states the hours of every primary session (`states_hours: true`),
otherwise `"provisional"`; the validator enforces it. No quoted text is shipped.

```jsonc
{
  "id": "nyse",                         // what users type; lowercase
  "mic": "XNYS",                        // ISO 10383 market identifier, when there is one
  "aliases": ["new york stock exchange"],
  "name": "New York Stock Exchange",
  "kind": "equities",                   // equities | futures | crypto | tokenized
  "tz": "America/New_York",             // IANA zone; all times below are local wall-clock times
  "status": "official",                 // official | provisional
  "primary_sessions": ["regular"],      // what counts as OPEN without --extended
  "calendar_coverage": {"from": "2026-01-01", "to": "2027-12-31"},  // holiday list is complete for these dates
  "calendar_url": "https://...",        // where to look outside the coverage
  "schedule": [                         // one or more versions; the one active on the OPEN date applies
    {"effective_from": null, "effective_to": null,
     "sessions": [
       {"name": "regular", "days": [0,1,2,3,4], "open": "09:30", "close": "16:00",
        "source": {"url": "https://...", "retrieved": "2026-11-25", "check": "script", "states_hours": true}}
     ]}
  ],
  "exceptions": [                       // keyed by TRADING DATE (see below)
    {"date": "2026-11-26", "kind": "closed", "name": "Thanksgiving Day", "source": {...}},
    {"date": "2026-11-27", "kind": "early_close", "close": "13:00", "name": "...", "source": {...}},
    {"date": "...", "kind": "late_open", "open": "...", "sessions": ["regular"], ...},
    {"date": "...", "kind": "special", "special": [{"name": "regular", "open": "...", "close": "..."}], ...}
  ],
  "info_sessions": {"external_price": "reference price from the underlying market"},  // optional, see below
  "unconfirmed": ["what was looked for and not found in an official source"],
  "notes": "auctions, random closes, anything the model does not capture"
}
```

## Rules the engine applies

- A schedule version may carry `"while_dst_in": {"zone": "America/New_York", "dst": true}`: it is active only on local
  dates when that zone is on daylight-saving time at noon (or not, with `false`). For venues whose rulebook ties their
  hours to New York's (BMV). The switch dates then come from the IANA database, not from the data.
- `days`: 0 = Monday … 6 = Sunday, the local day the session **opens**.
- `close` earlier than or equal to `open` means the session closes the **next** local day (CME: Sunday 17:00 → Monday 16:00).
  `"24:00"` means midnight at the end of the opening day.
- Exceptions are keyed by the **local calendar date on which a session closes** (for `24:00`, the opening date),
  called "trading date" in the code. They apply to every session closing that date, or only to the names in
  `sessions`. This is close to, but not the same as, an exchange's own trade date: CME, for example, assigns
  holiday-day trades to the next business day's trade date; the data keys the row to the calendar date of the halt.
- `closed` removes the sessions; `early_close` cuts them at `close`; `late_open` starts them at `open`;
  `modified` (with `sessions`) replaces the open and/or close of those sessions; `unknown` (with `sessions`, optional
  `open`/`close` for the span of doubt) marks those sessions as "hours not published": the tool answers UNKNOWN inside
  that span and never computes a next open that skips over it;
  `special` removes the regular sessions of that date and adds the listed ones (a special session cannot cross
  midnight; the validator refuses close <= open); `regular` changes nothing and records that the date was checked and
  has the normal hours (used for CME crypto on US holidays). An `unknown` span inside a session (e.g. a maintenance
  window on a 24/7 venue) keeps the known parts before and after it.
- Sessions named in `info_sessions` never count as open (not even with `--extended`); the tool only says whether the
  time falls inside one, e.g. whether a 24/7 tokenized-stock market is priced from the underlying exchange or internally.
- Open is inclusive, close is exclusive: at 16:00:00 a 09:30–16:00 session is closed.
- Outside `calendar_coverage` the tool refuses to answer for that date and generates no session after its end (it
  does not guess holidays). 24/7 venues also have a range: the period the data was checked for.
- `data_as_of` (required): the date the sources were read; printed with every answer.
- `session_flags` (optional): `{session name: caveat}` printed whenever that session is involved (e.g. a planned start).
- `venue_note` (optional): a caveat printed with every answer for the venue (e.g. a conflict between official pages).
- `manual_check` / `fetch_url` in a source: the site refuses automated readers / where the checker reads the text.
- Daylight-saving time comes from the IANA database (`zoneinfo`), never from the data.
- `check`: `script` = when the data was compiled, a script found the relevant text in the page as saved on the
  retrieval date; `manual` = read by a person, or a row recording what the page does not say (then `note` says why).
