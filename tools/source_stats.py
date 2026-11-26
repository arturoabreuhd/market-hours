#!/usr/bin/env python3
"""Counts the sources in the data, so the numbers in the README come from a script.

Each source row has `check`: "script" (when the data was compiled, a script found the cited text in the page as
saved on the retrieval date) or "manual" (read by a person from a table, chart or colour-coded calendar, or a row that
records what the page does not say).
"""
import json
import sys
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "skills" / "market-hours" / "data" / "venues"


def walk(o, out):
    if isinstance(o, dict):
        if "url" in o and "retrieved" in o:
            out.append(o)
        for v in o.values():
            walk(v, out)
    elif isinstance(o, list):
        for v in o:
            walk(v, out)


def main() -> int:
    rows = []
    for f in sorted(DATA.glob("*.json")):
        walk(json.loads(f.read_text(encoding="utf-8")), rows)
    c = Counter(r.get("check") for r in rows)
    print(f"source rows: {len(rows)} ({len({r['url'] for r in rows})} distinct pages)")
    print(f"  checked by script when compiled: {c['script']}")
    print(f"  checked by hand: {c['manual']}")
    print(f"  on sites that refuse automated readers (manual_check): {sum(1 for r in rows if r.get('manual_check'))}")
    print("announced maintenance windows in the data (crypto venues):")
    for f in sorted(DATA.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("kind") != "crypto":
            continue
        for e in d.get("exceptions", []):
            if e["kind"] == "unknown":
                print(f"  {d['id']}: {e['date']} {e.get('open')}-{e.get('close')} {d['tz']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
