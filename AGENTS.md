# AGENTS.md

For any coding agent (Claude Code, Codex, Gemini, Cursor, ...) that **uses** this repo to answer
"is market X open?" or **changes** its data or code.

## Using it

The procedure is in [`skills/market-hours/SKILL.md`](skills/market-hours/SKILL.md). Short version:

```bash
python3 skills/market-hours/scripts/market_hours.py status nyse lse --at "2026-12-24 12:00" --tz America/New_York
python3 skills/market-hours/scripts/market_hours.py list
```

- Python 3.9+, standard library only (Windows also needs `pip install tzdata`).
- Always state the time zone you used. Pass on every flag the tool prints (PROVISIONAL, UNKNOWN, planned,
  outside calendar). Never fill a gap from memory. For a whole day use `day VENUE --date D` (a list of the sessions
  open at any moment of that date in the venue's zone; add `--extended` for pre-market, after-hours and overnight).
- It is a published calendar, not a live feed: halts and outages are not in it.

## Changing the data

- One JSON per venue in `skills/market-hours/data/venues/`; format in `skills/market-hours/data/SCHEMA.md`.
- **Every session and every exception needs an official source** (the exchange, its operator's documentation,
  or a regulator): `url`, `retrieved` and `check` (`script` if a script found the text in the saved page, `manual` if
  read by hand). Primary sessions also need `states_hours` (does the page state these hours?); the validator derives
  official/provisional from it. Quoted text is not shipped: keep it in the local evidence file, outside git. Press
  articles, data vendors and Wikipedia are not sources here.
- If the hours of a session on a date are not stated by a source you read (flagged as different, inferred, pending a
  separate notice, an announced interruption, or not modelled), add an `unknown` exception with its `why` so the tool
  answers UNKNOWN: the rule is in SCHEMA.md, "The UNKNOWN rule". Never type an inferred hour. If the regular hours
  themselves are not stated outright, set `"status": "provisional"`.
- Keep `calendar_coverage` honest: it ends where the official holiday list ends.
- Daylight-saving time comes from the IANA database; never encode UTC offsets in the data.
- No count or list typed by hand in the docs: after any change run `python3 tools/docs.py --write` (it regenerates
  the marked blocks and the README console examples); the tests fail if they are stale.
- After editing: `python3 tools/validate_data.py`, `python3 -m pytest -q tests`, and
  `python3 tools/check_sources.py` (needs network; `--update-lock` after reviewing a changed page). It does not read
  sites whose terms forbid automated access; open those pages in a browser.

## Changing the code

- Code: `skills/market-hours/scripts/markethours/` (`engine.py` builds intervals, `query.py` answers, `cli.py`).
  It lives inside the skill so the skill works when copied alone; `pyproject.toml` packages the same folder.
- Tests must pass on Python 3.9. Add a test for every new rule, with the expected value checked against the
  cited source.
- No trading rules, signals or advice in code, data, tests or examples.
