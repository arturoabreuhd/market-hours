#!/usr/bin/env python3
"""Offline checks on the venue files: every row sourced, dates inside coverage, no closed/other clash and no
overlapping rows of the same kind (unknown or modified) for the same date and session, times well formed,
official/provisional by one rule, and the UNKNOWN rule (each unknown row names its clause; no row that sets hours
says they are inferred).
Exit 0 = clean. Run by the test suite."""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "market-hours" / "scripts"))
from markethours.engine import MarketHoursError, load_venue, parse_hhmm  # noqa: E402

DATA = ROOT / "skills" / "market-hours" / "data" / "venues"
KINDS = {"closed", "early_close", "late_open", "modified", "unknown", "special", "regular"}
# The UNKNOWN rule (SCHEMA.md): every `unknown` row names the clause that makes it unknown.
WHY = {"source_flags_date", "source_silent_for_this_case", "inferred", "separate_notice_pending",
       "announced_interruption", "not_modelled"}
GUESS_WORDS = ("inferred", "assumed", "estimated", "presumably", "probably")


def check_source(where: str, src: dict, errs: list) -> None:
    if not src or not src.get("url", "").startswith("https://"):
        errs.append(f"{where}: missing https source url")
        return
    if not src.get("retrieved"):
        errs.append(f"{where}: missing retrieved date")
    if src.get("check") not in ("script", "manual"):
        errs.append(f"{where}: check must be 'script' or 'manual'")
    if "quote" in src:
        errs.append(f"{where}: quotes are not shipped (keep them in the local evidence file)")


def validate(path: Path) -> list:
    errs: list = []
    d = json.loads(path.read_text(encoding="utf-8"))
    name = path.name
    if path.stem != d.get("id"):
        errs.append(f"{name}: file name must equal id")
    try:
        v = load_venue(d)
    except (MarketHoursError, KeyError) as e:
        return [f"{name}: {e}"]
    if not d.get("data_as_of"):
        errs.append(f"{name}: missing data_as_of")
    if d.get("status") not in ("official", "provisional"):
        errs.append(f"{name}: status must be official or provisional")
    names = set()
    for i, ver in enumerate(d["schedule"]):
        for s in ver["sessions"]:
            names.add(s["name"])
            check_source(f"{name} schedule[{i}] {s['name']}", s.get("source") or ver.get("source"), errs)
            if not s["days"] or any(x not in range(7) for x in s["days"]):
                errs.append(f"{name}: bad days in {s['name']}")
    for p in v.primary:
        if p not in names:
            errs.append(f"{name}: primary session {p!r} is not in the schedule")
    for i, src in enumerate(d.get("extra_sources", [])):
        check_source(f"{name} extra_sources[{i}]", src, errs)
    seen = {}
    for e in d.get("exceptions", []):
        where = f"{name} {e.get('date')} {e.get('name')}"
        if e.get("kind") not in KINDS:
            errs.append(f"{where}: bad kind {e.get('kind')}")
        check_source(where, e.get("source"), errs)
        date = dt.date.fromisoformat(e["date"])
        if v.coverage_from and not (v.coverage_from <= date <= v.coverage_to):
            errs.append(f"{where}: outside calendar_coverage")
        if e["kind"] == "early_close" and not e.get("close"):
            errs.append(f"{where}: early_close needs close")
            continue
        if e["kind"] == "late_open" and not e.get("open"):
            errs.append(f"{where}: late_open needs open")
            continue
        if e.get("sessions"):
            for s in e["sessions"]:
                if s not in names:
                    errs.append(f"{where}: unknown session {s!r}")
        if e["kind"] == "special":
            for sp in e.get("special") or []:
                if parse_hhmm(sp["close"]) <= parse_hhmm(sp["open"]):
                    errs.append(f"{where}: special session cannot cross midnight")
        if e["kind"] == "unknown" and e.get("why") not in WHY:
            errs.append(f"{where}: an unknown row needs why, one of {sorted(WHY)}")
        if e["kind"] != "unknown" and e.get("why"):
            errs.append(f"{where}: why is only for unknown rows")
        text = (e.get("name", "") + " " + (e.get("source") or {}).get("note", "")).lower()
        if e["kind"] not in ("unknown", "closed", "regular") and any(w in text for w in GUESS_WORDS):
            errs.append(f"{where}: a row that sets hours says they are inferred; by the UNKNOWN rule it must be unknown")
        if e["kind"] in ("modified", "unknown") and not e.get("sessions"):
            errs.append(f"{where}: {e['kind']} needs a sessions list")
        for o in d.get("exceptions", []):
            if o is e or o["date"] != e["date"] or o["kind"] != e["kind"] or e["kind"] not in ("unknown", "modified"):
                continue  # an unknown row may sit on top of a modified one (it is applied after it); two of a kind may not overlap
            shared = set(o.get("sessions") or names) & set(e.get("sessions") or names)
            if shared and id(o) < id(e):
                a1, b1 = e.get("open") or "00:00", e.get("close") or "24:00"
                a2, b2 = o.get("open") or "00:00", o.get("close") or "24:00"
                if a1 < b2 and a2 < b1:
                    errs.append(f"{where}: overlaps another {o['kind']} row on the same date and session ({', '.join(sorted(shared))})")
        key = (e["date"], tuple(e.get("sessions") or ()))
        if key in seen and "closed" in (seen[key], e["kind"]):
            errs.append(f"{where}: contradicts another exception on the same date")
        seen[key] = e["kind"]
    has_holidays = bool(d.get("exceptions"))
    info = set(d.get("info_sessions", {}))
    always = all(s["open"] == "00:00" and s["close"] == "24:00" and len(s["days"]) == 7
                 for ver in d["schedule"] for s in ver["sessions"] if s["name"] not in info)
    if not always and not d.get("calendar_coverage"):
        errs.append(f"{name}: a venue with a weekly schedule needs calendar_coverage")
    if has_holidays and not d.get("calendar_coverage"):
        errs.append(f"{name}: exceptions without calendar_coverage")
    # One rule: official <=> the operator's own page states the hours of every primary session.
    stated = [s.get("source", {}).get("states_hours") for ver in d["schedule"] for s in ver["sessions"]
              if s["name"] in v.primary]
    if any(x is None for x in stated):
        errs.append(f"{name}: every primary session needs source.states_hours (true/false)")
    expected = "official" if stated and all(stated) else "provisional"
    if d.get("status") != expected:
        errs.append(f"{name}: status must be {expected!r} (official only when the operator states the hours of every primary session)")
    return errs


def main() -> int:
    errs = []
    files = sorted(DATA.glob("*.json"))
    for f in files:
        errs += validate(f)
    for e in errs:
        print(e)
    print(f"{len(files)} venue files, {len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
