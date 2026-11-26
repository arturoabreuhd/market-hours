#!/usr/bin/env python3
"""Generates every count, list and console example in the documentation from the data and the tool itself.

Nothing countable is typed by hand in README.md, SKILL.md, CHANGELOG.md, NOTICE.md, ATTACKS.md or AGENTS.md:
  * text between `<!-- gen:NAME -->` and `<!-- /gen:NAME -->` is produced by `blocks()` below;
  * the output under each `$ python3 ...` line of a ```console block in README.md is produced by running that line.

  python3 tools/docs.py --write    # rewrite the generated parts
  python3 tools/docs.py --check    # exit 1 if any generated part differs from what is in the files (run by the tests)
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "market-hours" / "scripts"))
sys.path.insert(0, str(ROOT / "tools"))
import check_sources  # noqa: E402
import source_stats  # noqa: E402
from markethours import __version__  # noqa: E402
from markethours.data import load_all  # noqa: E402

DATA = ROOT / "skills" / "market-hours" / "data" / "venues"
DOCS = ["README.md", "CHANGELOG.md", "ATTACKS.md", "AGENTS.md", "skills/market-hours/SKILL.md",
        "skills/market-hours/data/NOTICE.md", "skills/market-hours/data/SCHEMA.md"]
WHY_TEXT = {
    "source_flags_date": "a source read marks the date as different, without the hours",
    "source_silent_for_this_case": "the source gives the day's change but not this session's hours",
    "inferred": "the hours would have to be inferred",
    "separate_notice_pending": "the operator has changed this date by separate notice before; no notice in the sources read",
    "announced_interruption": "the operator announced an interruption of trading",
    "not_modelled": "the source describes a change this dataset does not model",
}


def _raw():
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(DATA.glob("*.json"))]


def _checker_pages():
    """Which cited pages the shipped checker would fetch, and which it lists for a person (decided offline)."""
    check_sources.manual.clear()
    read = set(check_sources.collect())
    return read, dict(check_sources.manual)


def _host(u: str) -> str:
    return u.split("/")[2]


def _venue_urls(d: dict) -> set:
    rows = []
    source_stats.walk(d, rows)
    return {r["url"] for r in rows}


def _join(xs):
    xs = list(xs)
    return ", ".join(xs[:-1]) + (" and " if len(xs) > 1 else "") + xs[-1] if xs else "none"


def blocks() -> dict:
    raw = _raw()
    venues = load_all()
    rows = []
    for d in raw:
        source_stats.walk(d, rows)
    c = Counter(r.get("check") for r in rows)
    pages = {r["url"] for r in rows}
    dates = sorted({r["retrieved"] for r in rows})
    read, manual = _checker_pages()
    pdfs = [u for u in read if u.lower().split("?")[0].endswith(".pdf")]
    terms_hosts = sorted({_host(u) for u, why in manual.items() if "terms forbid" in why})
    refuse_hosts = sorted({_host(u) for u, why in manual.items() if "terms forbid" not in why})
    b = {}
    b["venue_count"] = f"{len(raw)} venues"
    b["version"] = __version__
    b["read_dates"] = dates[0] if len(dates) == 1 else f"{dates[0]} to {dates[-1]}"
    b["source_counts"] = (
        f"{len(rows)} source rows on {len(pages)} distinct pages, read {b['read_dates']}. "
        f"When the data was compiled, {c['script']} rows were checked by script (the relevant text was found in the page "
        f"as saved that day) and {c['manual']} by hand (tables, charts or colour-coded calendars with no quotable text, "
        f"pages opened in a browser, and rows that record what a page does not say).")
    b["checker_counts"] = (
        f"of the {len(pages)} cited pages it tries to fetch {len(read)} ({len(pdfs)} of them PDFs, for which it only notices "
        f"that the file changed) and lists the other {len(manual)} for a person to open in a browser: "
        f"{sum(1 for w in manual.values() if 'terms forbid' in w)} on sites whose terms forbid automated access "
        f"({', '.join(terms_hosts)}) and {sum(1 for w in manual.values() if 'terms forbid' not in w)} on sites that "
        f"refuse automated readers ({', '.join(refuse_hosts)}).")

    # Who can re-check what: per venue, how many of its cited pages the shipped checker fetches.
    none, some, all_ = [], [], []
    lines = ["| Venue | Cited pages | The shipped checker tries to fetch | Left for a person |", "|---|---|---|---|"]
    for d in raw:
        urls = _venue_urls(d)
        r = len(urls & read)
        lines.append(f"| `{d['id']}` | {len(urls)} | {r} | {len(urls) - r} |")
        (none if r == 0 else all_ if r == len(urls) else some).append(f"`{d['id']}`")
    b["checkable_table"] = "\n".join(lines)
    b["checkable_summary"] = (
        f"For {len(none)} of the {len(raw)} venues no outside reader can re-check a single row with a program, because "
        f"every page they cite is on a site that forbids or refuses automated access: {_join(none)}. "
        f"Partly checkable: {_join(some)}. Every cited page fetchable: {_join(all_)}.")

    # Every UNKNOWN case in the data, grouped by venue, sessions, span and clause.
    groups = {}
    for d in raw:
        for e in d.get("exceptions", []):
            if e["kind"] != "unknown":
                continue
            span = f"{e.get('open') or 'session start'} to {e.get('close') or 'session end'}"
            if not e.get("open") and not e.get("close"):
                span = "whole session"
            sess = "every session" if len(e["sessions"]) > 1 and len(e["sessions"]) == len(
                {s["name"] for v in d["schedule"] for s in v["sessions"]}) else ", ".join(e["sessions"])
            groups.setdefault((d["id"], sess, span, e["why"]), []).append(e["date"])
    lines = ["| Venue | Sessions | Span (venue time) | Dates | Why (clause of the UNKNOWN rule) |", "|---|---|---|---|---|"]
    for (vid, sess, span, why), ds in groups.items():
        lines.append(f"| `{vid}` | {sess} | {span} | {', '.join(ds)} | {WHY_TEXT[why]} |")
    b["unknown_table"] = "\n".join(lines)
    maint = [f"{d['id']} {e['date']} {e.get('open')}-{e.get('close')} {d['tz']}" for d in raw
             for e in d.get("exceptions", []) if e["kind"] == "unknown" and e.get("why") == "announced_interruption"]
    b["maintenance"] = ("announced trading-maintenance windows in the data: " + ("; ".join(maint) if maint else "none"))
    b["provisional"] = _join(f"`{d['id']}`" for d in raw if d.get("status") != "official")

    lines = ["| id | Market | Time zone | Calendar in data | Data status | Sites cited |", "|---|---|---|---|---|---|"]
    for d in raw:
        cov = d["calendar_coverage"]
        hosts = sorted({_host(u).replace("www.", "") for u in _venue_urls(d)})
        lines.append(f"| `{d['id']}` | {d['name']} | {d['tz']} | {cov['from']} to {cov['to']} | {d.get('status')} | "
                     f"{', '.join(hosts)} |")
    b["venue_table"] = "\n".join(lines)
    b["calendar_ends"] = "; ".join(
        f"{_join('`' + d['id'] + '`' for d in raw if d['calendar_coverage']['to'] == end)} end {end}"
        for end in sorted({d["calendar_coverage"]["to"] for d in raw}))
    us = venues["nyse"]
    full = sorted(str(d) for d, exs in us.exceptions.items() if any(e.kind == "closed" for e in exs))
    early = sorted(str(d) for d, exs in us.exceptions.items() if any(e.kind == "early_close" for e in exs))
    b["us_days"] = (f"the {len(full)} US full-day holidays and the {len(early)} early closes of "
                    f"{full[0][:4]}-{full[-1][:4]} in the NYSE rows")
    return b


GEN = re.compile(r"(<!-- gen:([a-z_]+) -->)(.*?)(<!-- /gen:\2 -->)", re.S)
CONSOLE = re.compile(r"```console\n\$ (python3 [^\n]+)\n(.*?)```", re.S)
STALE = re.compile(r" WARNING: \d+ days old; exchanges change hours, check the sources\.")


def run_example(cmd: str) -> str:
    import shlex
    args = shlex.split(cmd)
    assert args[0] == "python3" and args[1].startswith("skills/market-hours/scripts/"), cmd
    r = subprocess.run([sys.executable] + args[1:], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return STALE.sub("", r.stdout)


def render(text: str, b: dict, examples: bool) -> str:
    def sub(m):
        name = m.group(2)
        if name not in b:
            raise SystemExit(f"unknown generated block: {name}")
        body = b[name]
        inline = "\n" not in m.group(3) and "\n" not in body
        return m.group(1) + (body if inline else "\n" + body + "\n") + m.group(4)
    text = GEN.sub(sub, text)
    if examples:
        text = CONSOLE.sub(lambda m: f"```console\n$ {m.group(1)}\n{run_example(m.group(1))}```", text)
    return text


def stale_files() -> list:
    b = blocks()
    out = []
    for name in DOCS:
        p = ROOT / name
        if p.exists() and render(p.read_text(encoding="utf-8"), b, name == "README.md") != p.read_text(encoding="utf-8"):
            out.append(name)
    return out


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--write"]:
        b = blocks()
        for name in DOCS:
            p = ROOT / name
            if p.exists():
                p.write_text(render(p.read_text(encoding="utf-8"), b, name == "README.md"), encoding="utf-8")
        # the lock keeps fingerprints only for pages the checker still fetches
        read, _ = _checker_pages()
        lock = json.loads(check_sources.LOCK.read_text())
        check_sources.LOCK.write_text(json.dumps({u: h for u, h in lock.items() if u in read}, indent=1, sort_keys=True) + "\n")
        print("generated parts written")
        return 0
    if argv == ["--check"]:
        bad = stale_files()
        for n in bad:
            print(f"out of date: {n} (run python3 tools/docs.py --write)")
        return 1 if bad else 0
    if argv == ["--print"]:
        for k, v in blocks().items():
            print(f"--- {k}\n{v}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
