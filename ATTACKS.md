# ATTACKS.md

The BLOCKING and IMPORTANT findings of the blind review rounds (and the smaller ones that led to a change or a
declared limit), what the tool does about each today, and the test that covers it.
The reviewers were AI models (Claude) with no knowledge of the author, told to obtain a false answer or to find a
statement in the repo that the code or data does not honour. No human expert has audited the project.

How to read it: **Fixed** = the false answer no longer comes out and the named test fails if it returns.
**Declared** = not fixed; it is a stated limit, in the README or only here, and where a test is named the tool prints
the caveat that test checks. A declared row with no test says so.
Tests are in `tests/`; run them with `./check.sh`. A test here shows that the engine and the documents behave as
written. It does not show that a row was typed correctly from its official page: for most venues nobody outside can
re-check that with a program (README, "Who can check the data").

## What no test in this repo covers

- Whether a row matches the operator's page today. Expected values in the tests were typed from the same pages as the
  data, so a misread page passes.
- Changes announced after the read date (holiday notices, crypto maintenance, CME's Saturday extensions).
- Halts, outages, weather closures, a broker's own hours.
- Windows and Linux (tested on macOS only), and Santiago across a Chilean clock change.
- Whether the US overnight session starts on the planned date.
- The network path of the source checker, and the wheel build.
- How an agent words the answer. The skill tells it to pass on flags and not to lean; reviewers saw agents add
  unsourced colour anyway.

## Round 1

| # | Attack | Today | Test |
|---|---|---|---|
| R1-1 | `week` listed sessions after the calendar end (BMV open on 1 Jan 2027), with no warning in JSON | Fixed: nothing is generated after the end; text and JSON say the list was cut | `test_week_stops_at_calendar_end_and_says_so`, `test_status_does_not_print_a_time_after_calendar_end` |
| R1-2 | Days with hours not given were answered CLOSED with a concrete next open | Fixed: third state UNKNOWN, no next open across it | `test_unknown_hours_are_a_third_state`, `test_unknown_rule_holds_in_status_day_week_and_json` |
| R1-3 | CME crypto Saturday maintenance is longer on specific dates than the data says | Declared: not in the data; caveat on every CME crypto answer, text and JSON | `test_declared_caveats_are_printed_by_status_day_week_and_holidays` |
| R1-4 | BMV web hours tab disagrees with the rulebook by one hour | Declared: the tool follows the rulebook and prints the conflict | `test_declared_caveats_are_printed_by_status_day_week_and_holidays`, `test_bmv_follows_new_york_dst` |
| R1-5 | README overstated what the tests cover | Fixed: the sentence lists what is tested and says expected values come from the same pages; the holiday count is generated | `test_generated_parts_of_the_docs_are_up_to_date`, `test_us_full_holidays` |
| R1-6 | "N quotes, each checked by script" was not what the shipped script did | Fixed: counts are generated from the data; quotes are not shipped | `test_numbers_in_generated_blocks_come_from_the_data`, `test_no_quotes_are_shipped` |
| R1-7 | The overnight session start was stated as fact | Fixed: "planned" printed by `status`, `week` and `day` next to the session | `test_overnight_open_now_while_closed_carries_the_planned_flag`, `test_day_on_the_overnight_launch_sunday` |
| R1-8 | "closed early today at 13:00" printed before the market had opened | Fixed | `test_early_close_wording_depends_on_the_time` |
| R1-9 | `week` dropped venues when a name matched more than one | Fixed | `test_week_lists_every_matching_venue` |
| R1-10 | Nothing said how old the data was | Fixed: data date on every `status`, `day`, `week`, `holidays`, `list`; warning when old | `test_data_date_is_printed_and_in_json`, `test_holidays_prints_data_date_and_fractional_seconds_accepted` |
| R1-11 | 24/7 venues answered for any date, even before they existed | Fixed: bounded to the checked period | `test_24_7_venues_are_bounded_and_flags_are_printed` |
| R1-12 | Kraken "official" on the same evidence that made Binance "provisional" | Fixed: one rule, checked by the validator | `test_status_rule_is_one_and_enforced`, `test_provisional_flag` |
| R1-13 | CME crypto: a holiday calendar with no holidays and no source for that | Fixed: each US holiday is a sourced row | `test_cme_crypto_us_holidays_are_sourced_rows` |
| R1-14 | On Windows the default zone was silently UTC | Fixed: the tool refuses and asks for `--tz`. Declared: Windows itself is untested | `test_machine_zone_undetermined_is_an_error` |
| R1-15 | HKEX page shows a 12:00-13:00 session the data omits | Declared: applies to designated securities only (Rule 501A); `sources hkex` prints the note and the rule's page | `test_sources_prints_notes_extra_pages_and_a_calendar_line_for_every_venue` |
| R1-16 | Xetra late retail shown until 22:00 on public holidays with trading | Fixed: 20:00 | `test_xetra_extended_retail_ends_20_on_public_holidays_with_trading` |
| R1-17 | Tracebacks and uneven exit codes on extreme years, `+0530`, `--tz EST`, empty zone | Fixed: one-line errors, exit codes 0 / 1 / 2 | `test_bad_inputs_exit_2_without_traceback`, `test_calendar_error_exit_code_is_1_in_status_and_week`, `test_offset_without_colon_and_case_insensitive_zone`, `test_zone_and_year_rules` |
| R1-18 | A page with no schedule-looking text had the fingerprint of an empty string | Fixed | `test_checker_counts_and_empty_fingerprint` |
| R1-19 | CME's two-minute daily pause was reported as the next close | Fixed: pauses under 5 minutes are notes; during the pause itself the answer is CLOSED | `test_short_pause_is_not_a_close_but_nasdaq_5_minute_pause_is`, `test_brief_pause_shown_in_next_change_and_json` |
| R1-20 | Data licence covered text the project does not own; site terms | Declared (licensing, not correctness): no page text is shipped; NOTICE lists each site's terms; not legally assessed | `test_no_quotes_are_shipped`, `test_wheel_metadata_declares_both_licenses` |

## Round 2

| # | Attack | Today | Test |
|---|---|---|---|
| R2-1 | Santiago answered OPEN to 16:05 on 24 and 30 Dec 2026 while Lima, same situation, was UNKNOWN | Fixed: UNKNOWN | `test_santiago_year_end_days_are_unknown_like_lima` |
| R2-2 | NOTICE misstated BMV's terms and the checker fetched bmv.com.mx | Fixed: NOTICE corrected; the checker does not fetch it | `test_checker_never_fetches_sites_that_forbid_or_refuse_it` |
| R2-3 | "Not published by the official source" was untrue for some UNKNOWN cases | Fixed: UNKNOWN reads "not in the sources this dataset read" everywhere | `test_no_stale_wording_for_unknown` |
| R2-4 | Official / provisional not applied by one rule | Fixed | `test_status_rule_is_one_and_enforced` |
| R2-5 | "Every answer prints the data date" was false for some commands | Fixed, and the README names the commands | `test_data_date_is_printed_and_in_json`, `test_week_prints_data_date_even_if_first_venue_errors` |
| R2-6 | The overnight flag was missing without `--extended` | Fixed | `test_overnight_open_now_while_closed_carries_the_planned_flag`, `test_overnight_flag_not_printed_while_the_day_session_is_open` |
| R2-7 | Random-end auctions described as "latest scheduled end"; for London, Xetra and Lima it is the earliest | Declared: README states which end each venue shows | not fixed in code; declared in README "Auctions are simplified" |
| R2-8 | The first version's checker posed as a browser and read sites that forbid it | Declared in NOTICE; the checker now names itself and skips them | `test_checker_never_fetches_sites_that_forbid_or_refuse_it` |
| R2-9 | The checker would start fetching Santiago once its rows were past | Fixed: manual flags are read first | `test_checker_never_fetches_sites_that_forbid_or_refuse_it` |
| R2-10 | From 1 Jan 2027 the default command exited 1 for everyone | Fixed: uncovered venues are listed, the rest answered, exit 0 | `test_all_venues_default_exits_0_after_three_calendars_end` |
| R2-11 | A date alone meant noon in the display zone: "is Tokyo open on 30 Dec?" answered about 31 Dec | Fixed: `status` refuses a bare date; `day` answers per venue date | `test_status_refuses_a_bare_date_and_day_uses_the_venue_date` |
| R2-12 | An announced maintenance window was answered plain OPEN | Fixed: UNKNOWN inside the window | `test_announced_crypto_maintenance_is_unknown_and_note_on_every_crypto_answer` |
| R2-13 | Hong Kong half day: the open answer did not say the afternoon was cancelled | Fixed | `test_hkex_half_day_says_no_afternoon_while_open` |
| R2-14 | `Etc/GMT+5`, POSIX zones accepted; fractional seconds refused; `XCME` gave only one CME venue; wrong reason the evening before Good Friday | Fixed | `test_zone_and_year_rules`, `test_holidays_prints_data_date_and_fractional_seconds_accepted`, `test_xcme_and_globex_cover_both_cme_venues`, `test_cme_reason_the_evening_before_good_friday` |
| R2-15 | Xetra 6, 17, 27 May 2027 carry the same "may differ" mark as 30 Dec 2027 but were answered as normal days | Fixed in 0.6.0: every session of those days is UNKNOWN | `test_xetra_year_end_and_coverage`, `test_unknown_rule_holds_in_status_day_week_and_json` |
| R2-16 | CC BY 4.0 on the compilation against several sources' site terms | Declared (licensing): not assessed; stated in README and NOTICE | not fixed; declared in README "License" |

## Round 3

| # | Attack | Today | Test |
|---|---|---|---|
| R3-1 | On Monday US holidays the note said "no later session today" while CME futures had reopened | Fixed: the note is keyed to the session and gives the next open | `test_cme_monday_holiday_evening_session_has_no_false_half_day_note` |
| R3-2 | The README gave the number of crypto maintenance windows by hand and it was wrong, twice | Fixed: the windows, and every count in the docs, are generated from the data | `test_generated_parts_of_the_docs_are_up_to_date`, `test_no_count_typed_by_hand`, `test_only_trading_maintenance_is_in_the_data` |
| R3-3 | Only the first `unknown` row of a day was applied; the validator let overlaps through | Fixed | `test_every_unknown_span_applies_not_only_the_first`, `test_validator_rejects_overlapping_unknown_rows` |
| R3-4 | `holidays --json` with several venues was not one JSON document | Fixed | `test_holidays_json_is_one_document` |
| R3-5 | Santiago's 09:05-16:05 might be a future platform's hours | Declared: re-read by a person in a browser on 2026-11-26; the page gives no start date for them | not fixed; declared in `sources santiago` |
| R3-6 | `day` said "no session (weekend)" on Sundays when CME opens that evening and on the overnight launch night, and hid the evening reopening on CME holidays. Size: every Sunday for CME futures, the launch Sunday for Nasdaq and Arca, every CME holiday with a halt and reopening | Fixed: `day` lists every session open at any moment of the date; without `--extended` it names the sessions it left out | `test_day_lists_the_cme_session_that_opens_every_sunday_evening`, `test_day_on_the_overnight_launch_sunday`, `test_day_shows_the_evening_reopening_on_cme_holidays`, `test_day_says_when_the_evening_session_is_cancelled`, `test_day_and_week_imply_the_state_status_gives` |
| R3-7 | `day` never printed "planned" for the overnight session | Fixed, text and JSON | `test_day_on_the_overnight_launch_sunday` |
| R3-8 | Old wording "hours not published" survived in `week`, JSON keys, SCHEMA, AGENTS and step 6 of the skill | Fixed; JSON keys are now `hours_known` and `next_session_hours_unknown` | `test_no_stale_wording_for_unknown` |
| R3-9 | The UNKNOWN rule was uneven: Xetra May 2027, trade[XYZ] price source on US holidays, Arca late-session start inferred but shown as known | Fixed: one written rule (SCHEMA.md), each `unknown` row names its clause, the validator refuses a row that sets inferred hours | `test_unknown_rule_holds_in_status_day_week_and_json`, `test_validator_enforces_the_unknown_rule`, `test_tradexyz_price_source_is_unknown_on_us_holidays`, `test_arca_late_session_on_early_close_day` |
| R3-10 | Kraken maintenance rows duplicated, one for another product; `day` printed "unknown 08:16" with no meaning | Fixed. Declared: the remaining row is the window as announced, longer than the interruption the status page later showed | `test_only_trading_maintenance_is_in_the_data`, `test_day_notes_belong_to_the_rows_shown` |
| R3-11 | Counts in README and `ci/` did not match the commit | Fixed: generated and compared | `test_generated_parts_of_the_docs_are_up_to_date`, `test_no_count_typed_by_hand`, `test_lock_file_has_only_pages_the_checker_fetches` |
| R3-12 | `week --at "2026-12-30Z"` dropped the offset | Fixed: a date with an offset and no time is refused | `test_a_date_with_an_offset_and_no_time_is_refused_everywhere` |
| R3-13 | "Flagged on every answer" was not true for `holidays`; `sources` labelled maintenance rows "holidays" | Fixed: `holidays` prints the flags; `sources` lists dated rows with date read and how checked | `test_declared_caveats_are_printed_by_status_day_week_and_holidays` |
| R3-14 | `--tz Japan`, `CET` refused although valid IANA names; `week` from a midnight that does not exist fails; `--days N` is N times 24 hours | Declared in README "Commands": only `Area/City` names and `UTC` are accepted; the rest is stated there | not fixed; declared |
| R3-15 | With `--extended`, the `sessions:` label lists the whole merged block, also sessions already over | Declared here; harmless to open / closed / unknown | not fixed; declared |
| R3-16 | Lima's after-market only runs if the closing auction trades a minimum amount; `--extended` counts it unconditionally | Declared here and in the venue notes | not fixed; declared |

## Round 4

| # | Attack | Today | Test |
|---|---|---|---|
| R4-1 | `week --json` and `holidays --json` dropped the caveats the README says go with every answer (BMV conflict, CME notes, crypto note, PROVISIONAL); `list --json` had no data date | Fixed: `notes` and `data_status` in every JSON form | `test_declared_caveats_are_printed_by_status_day_week_and_holidays` |
| R4-2 | `--tz GMT` was accepted although abbreviations are refused: in summer it is one hour off UK time | Fixed: refused, like `Etc/GMT` and `TZ=GMT` | `test_gmt_is_refused_like_other_abbreviations` |
| R4-3 | Xetra 30 Dec 2026 with `--extended`, during the closing auction: "closes 14:05" with no word that an UNKNOWN span is already running | Fixed: the note says so | `test_open_answer_mentions_an_unknown_span_already_running` |
| R4-4 | `sources` still printed "shown as 'not published'" from the data's own notes | Fixed in the data; the test now reads what `sources` prints for every venue | `test_no_stale_wording_for_unknown` |
| R4-5 | The README's install commands point at a repository that is not public yet | Declared in README "Install": every install command and the issue link fail until the repository is public | not fixed; declared, no test |
| R4-6 | trade[XYZ]: after a US holiday the price source flipped from UNKNOWN to "yes" at midnight, a time no source gives | Fixed: UNKNOWN until 04:00 the morning after | `test_tradexyz_price_source_is_unknown_on_us_holidays` |
| R4-7 | Hong Kong half days had no note in `day` | Fixed: `day` prints the early close | `test_day_marks_a_half_day_whose_cut_equals_a_session_end` |
| R4-8 | SKILL told the agent to give a `calendar_url` that `sources` did not print; an option before the command was read as a venue | Fixed | `test_sources_prints_calendar_url_and_command_must_come_first` |
| R4-9 | Reason wording: "Berlin time" for Xetra; "no session tonight" during Nasdaq's five-minute gap before 04:00 on a holiday eve; plain "outside trading hours" with `--extended` after a Hong Kong half day | Declared here: the times and states are right, the wording is loose | not fixed; declared, no test |
| R4-10 | The validator does not catch a mistyped weekend date, an early close later than the normal close, or a non-official URL | Declared here: sources are judged by a person | not fixed; declared, no test |

## Round 5

| # | Attack | Today | Test |
|---|---|---|---|
| R5-1 | While a venue was OPEN, the next open (JSON `next_open_*`, and the "next session opens" part of the early-close note) jumped over an UNKNOWN day or span: Xetra the day before Ascension 2027, Lima and Santiago on 23 Dec 2026, Arca and Nasdaq with `--extended` on early-close days | Fixed: in every state the next open is withheld when a span of doubt comes first, and `next_session_hours_unknown` names it | `test_next_open_never_jumps_over_doubt_in_any_state`, `test_unknown_rule_holds_in_status_day_week_and_json` |
| R5-2 | `week` never showed the trade[XYZ] price-source rows, UNKNOWN ones included | Fixed: `week` lists the price-source windows, text and JSON (`info`) | `test_unknown_rule_holds_in_status_day_week_and_json` |
| R5-3 | Tokyo's closing auction counts as OPEN without `--extended`; the random close planned from Oct 2027 is not modelled. Size: five minutes a day; up to 30 s | Declared in README "Auctions are simplified" | not fixed; declared, no test |
| R5-4 | `week --json` gave start and end times for 24/7 venues that were artefacts of the look-back window | Fixed: JSON times are cut to the window, as in the text form | `test_week_json_times_are_cut_to_the_window` |
| R5-5 | `--tz` also accepts older IANA links with a slash (`US/Eastern`); `TZ=/etc/localtime` is refused; hour-only offsets (`+05`) are refused; at the very end of its calendar trade[XYZ] prints no price-source line | Declared: README "Commands" for the zone names; the rest here. All refusals exit 2 | not fixed; declared, no test |

## Own pass on universal sentences (before round 6)

Rounds 3, 4 and 5 each found a sentence with "every" or "never" that held in some commands, states or output forms and
not in others. `tests/test_claims.py` now walks each such sentence of README.md, SCHEMA.md and SKILL.md across every
venue, the states open / closed / unknown, the commands and the text and JSON forms. Sentences that could not be walked
were reduced to what is tested.

| # | Found by the walk | Today | Test |
|---|---|---|---|
| P-1 | When a venue was open and the next session to open was the planned overnight one, `status` named it without the "planned" flag | Fixed | `test_session_flag_is_printed_whenever_its_session_is_involved` |
| P-2 | `sources` did not print the venue caveat or PROVISIONAL as a note, although SCHEMA said "every answer" | Fixed | `test_every_answer_carries_date_zone_flags_and_caveats` |
| P-3 | "In every other case the row is unknown", "every attack", "every count ... is generated" could not be tested | Reduced in the README to what is tested: the tool's behaviour inside a typed `unknown` span; BLOCKING and IMPORTANT findings; the parts marked as generated | `test_unknown_rule_holds_in_status_day_week_and_json`, `test_generated_parts_of_the_docs_are_up_to_date` |

## Round 6

| # | Attack | Today | Test |
|---|---|---|---|
| R6-1 | No command printed the Hong Kong Rule 501A caveat although R1-15 implied the tool prints it; `sources` left out the pages cited only in notes | Fixed: `sources` prints each venue's notes and those pages | `test_sources_prints_notes_extra_pages_and_a_calendar_line_for_every_venue` |
| R6-2 | The README said `day` does not explain a closure; it prints the holiday, the cancelled evening session, changed and unknown hours | Fixed: the README says what `day` and `week` print | `test_day_says_when_the_evening_session_is_cancelled` |
| R6-3 | The skill told the agent to quote a `calendar_url` line that `sources` did not print for the 24/7 venues | Fixed: the line is printed for every venue, saying "none" where there is none | `test_sources_prints_notes_extra_pages_and_a_calendar_line_for_every_venue` |
| R6-4 | JSON, while open: `next_open_*` could be earlier than `closes_at_*` when a pause under 5 minutes came before the close (CME crypto every weekday, Lima with `--extended`) | Fixed: the next open is the one after the close given | `test_next_open_is_never_before_the_close_given` |
| R6-5 | In `day` and `week` text the venue-time bracket had one zone abbreviation for both ends, wrong for the start across a clock change | Fixed: each end carries its own | `test_venue_time_bracket_names_the_zone_at_each_end` |
| R6-6 | The stale-data warning had no test | Fixed | `test_stale_data_warning_appears_after_the_limit_in_every_command` |
| R6-7 | "No session tonight" as the reason at moments where it explains nothing; `status all` exits 1 after a calendar ends while `status` with nothing named exits 0; while open on the last covered day the JSON did not say why there is no next open | The last one fixed (`beyond_calendar_in_dataset`). The others declared here: states and times are right | not fixed; declared, no test |
