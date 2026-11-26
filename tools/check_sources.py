#!/usr/bin/env python3
"""Re-reads the official pages cited in the data and reports what changed.

The shipped data carries a URL and a retrieval date per row, not quoted text. For each cited page that this checker
may read (sites whose terms forbid automated access, or that refuse it, are only listed as MANUAL):
  * the page is downloaded (standard library only) and reduced to text;
  * a fingerprint of its schedule-looking text is compared with tools/sources.lock.json;
  * with --evidence FILE (a local file of the quotes found when the data was compiled, not shipped), each quote for a
    date not yet past must still appear in the page.

Exit code 0 = nothing changed among the pages read; 1 = something to review; 2 = usage error. It prints how many pages
it read and skipped. It never edits the data: a person reads the page and updates the JSON by hand.

  python3 tools/check_sources.py                          # check fingerprints
  python3 tools/check_sources.py --evidence evidence/quotes-2026-11-25.json
  python3 tools/check_sources.py --update-lock            # after reviewing, accept current fingerprints
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "skills" / "market-hours" / "data" / "venues"
LOCK = ROOT / "tools" / "sources.lock.json"
UA = "market-hours-source-check/0.2 (+https://github.com/arturoabreuhd/market-hours)"
# Honest identification on purpose: a site that refuses this client is listed as MANUAL (see BLOCKED below),
# never fetched by pretending to be a browser.


def _cell_number(txt: str) -> str:
    """Spreadsheet times are fractions of a day; show them as HH:MM:SS like the spreadsheet does."""
    try:
        x = float(txt)
    except ValueError:
        return txt
    if 0 <= x < 1 and "." in txt:
        secs = round(x * 86400)
        return f"{secs // 3600:02d}:{secs % 3600 // 60:02d}:{secs % 60:02d}"
    return txt


def xlsx_text(raw: bytes) -> str:
    """Rows of every sheet, cells joined with ' | ' (the format used for quotes from spreadsheets)."""
    import io
    import xml.etree.ElementTree as ET
    import zipfile
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    z = zipfile.ZipFile(io.BytesIO(raw))
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
    lines = []
    for name in sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet")):
        for row in ET.fromstring(z.read(name)).iter("{%s}row" % ns["m"]):
            cells = []
            for c in row.findall("m:c", ns):
                v = c.find("m:v", ns)
                t = c.find("m:is/m:t", ns)
                if c.get("t") == "s" and v is not None:
                    cells.append(shared[int(v.text)])
                elif t is not None:
                    cells.append(t.text or "")
                elif v is not None:
                    cells.append(_cell_number(v.text or ""))
            if cells:
                lines.append(" | ".join(cells))
    return "\n".join(lines)


def page_text(raw: bytes, content_type: str = "") -> str:
    if "pdf" in content_type or raw[:4] == b"%PDF":
        return ""  # no PDF parser in the standard library; fingerprint only
    if raw[:2] == b"PK":
        try:
            return xlsx_text(raw)
        except Exception:
            return ""
    t = raw.decode("utf-8", errors="replace")
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    return html.unescape(t)


def norm(s: str) -> str:
    s = s.replace(" ", " ").replace("’", "'").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip().lower()


_SCHEDULE_WORDS = re.compile(
    r"\b\d{1,2}[:.]\d{2}\b|\b(19|20)\d{2}\b|january|february|march|april|may|june|july|august|september|"
    r"october|november|december|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|"
    r"noviembre|diciembre|holiday|feriado|festivo|closed|cerrad|early close|half.day")


def fingerprint(text: str, raw: bytes) -> str:
    """Hash of the schedule-looking fragments only, so ads, tokens and footers do not count as changes."""
    if not text:
        return hashlib.sha256(raw).hexdigest()
    frags = [f for f in re.split(r"(?<=[.;|])\s+|\s{2,}", text) if _SCHEDULE_WORDS.search(f) and len(f) < 400]
    if not frags:  # nothing schedule-like: fall back to the whole text so a change is still noticed
        return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
    return hashlib.sha256("\n".join(frags).encode("utf-8", "replace")).hexdigest()


manual: dict = {}
fetch_as: dict = {}
EVIDENCE: dict = {}

# Sites whose terms of use forbid robots, scripts or scraping (read 2026-11-26; see skills/market-hours/data/NOTICE.md).
# The checker never fetches them: their sources are listed for a person to open in a browser.
TERMS_NO_AUTOMATION = {
    "www.nyse.com": "https://www.ice.com/privacy-security-center/terms-of-use",
    "www.nasdaq.com": "https://www.nasdaq.com/legal",
    "www.cmegroup.com": "https://www.cmegroup.com/files/terms-of-use.pdf",
    "www.londonstockexchange.com": "https://www.lseg.com/en/policies/website-disclaimer",
    "www.hkex.com.hk": "https://www.hkex.com.hk/Global/Exchange/Terms-of-Use?sc_lang=en",
    "www.kraken.com": "https://www.kraken.com/legal/global-terms",
    "status.kraken.com": "https://www.kraken.com/legal/global-terms",
    "docs.trade.xyz": "https://trade.xyz/terms",
    "www.bmv.com.mx": "https://www.bmv.com.mx/en/terms-of-use",
    "bmv.com.mx": "https://www.bmv.com.mx/en/terms-of-use",
}


def collect():
    pairs = {}
    for f in sorted(DATA.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        rows = [v.get("source", {}) for v in d.get("schedule", [])]
        rows += [s.get("source", {}) for v in d.get("schedule", []) for s in v.get("sessions", [])]
        rows += [e.get("source", {}) for e in d.get("exceptions", [])]
        rows += d.get("extra_sources", [])
        today = __import__("datetime").date.today().isoformat()
        past = {id(e.get("source")) for e in d.get("exceptions", []) if e.get("date", "9999") < today}
        for src in rows:
            u = src.get("url")
            if not u:
                continue
            host = u.split("/")[2]
            if host in TERMS_NO_AUTOMATION:
                manual[u] = f"site terms forbid automated access ({TERMS_NO_AUTOMATION[host]})"
                continue
            if src.get("manual_check"):
                manual[u] = src["manual_check"]
                continue
            if id(src) in past:
                pairs.setdefault(u, set())  # page still fingerprinted; a past date may drop off the page
                continue
            if src.get("fetch_url"):
                fetch_as[u] = src["fetch_url"]
            pairs.setdefault(u, set())
            pairs[u].add("")  # fingerprint check
    today = __import__("datetime").date.today().isoformat()
    for vid, rows in EVIDENCE.items():
        for r in rows:
            if r["url"] in pairs and (r.get("date") or "9999") >= today:
                pairs[r["url"]].add(r["quote"])
    return pairs


def fetch(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                                               "Accept": "text/html,application/xhtml+xml,*/*"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.read(), r.headers.get("Content-Type", "")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--update-lock", action="store_true")
    ap.add_argument("--evidence", help="local JSON of quotes found when the data was compiled (not shipped)")
    ap.add_argument("--strict", action="store_true", help="exit 1 also when sources were skipped (MANUAL) or PDF-only")
    ap.add_argument("--offline", help="directory with saved copies named <sha1 of url>.html/.pdf/.txt")
    a = ap.parse_args(argv)
    if a.evidence:
        EVIDENCE.update(json.loads(Path(a.evidence).read_text(encoding="utf-8")))
    lock = json.loads(LOCK.read_text()) if LOCK.exists() else {}
    problems, new_lock, pdf_only = [], {}, []
    n_quotes_checked = n_pages = 0
    for url, quotes in sorted(collect().items()):
        try:
            if a.offline:
                key = hashlib.sha1(url.encode()).hexdigest()
                hits = list(Path(a.offline).glob(key + ".*"))
                if not hits:
                    problems.append(f"NO COPY      {url}")
                    continue
                raw, ctype = hits[0].read_bytes(), ("pdf" if hits[0].suffix == ".pdf" else "")
            else:
                raw, ctype = fetch(fetch_as.get(url, url))
                time.sleep(1)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                manual[url] = f"refused this checker (HTTP {e.code})"
            else:
                problems.append(f"FETCH FAILED {url}  ({e})")
            continue
        except (urllib.error.URLError, OSError) as e:
            problems.append(f"FETCH FAILED {url}  ({e})")
            continue
        text = norm(page_text(raw, ctype))
        fp = fingerprint(text, raw)
        is_pdf = "pdf" in ctype or raw[:4] == b"%PDF"
        if not text and not is_pdf:
            problems.append(f"EMPTY PAGE   {url}  (no text extracted; the page may now need a browser)")
        if is_pdf:
            pdf_only.append(url)
        n_quotes_checked += 0 if not text else len([x for x in quotes if x])
        n_pages += 1
        new_lock[url] = fp
        for q in sorted(x for x in quotes if x):
            if not text:
                continue  # PDF: covered by the fingerprint
            if norm(q) not in text:
                problems.append(f"QUOTE GONE   {url}\n             \"{q}\"")
        if url in lock and lock[url] != fp and not a.update_lock:
            problems.append(f"PAGE CHANGED {url}")
    hosts: dict = {}
    for u, why in sorted(manual.items()):
        hosts.setdefault(u.split("/")[2], (why, []))[1].append(u)
    for h, (why, urls) in sorted(hosts.items()):
        print(f"MANUAL       {h}: {len(urls)} page(s), {why}; open them in a browser and compare with the data")
    if a.update_lock:
        LOCK.write_text(json.dumps(new_lock, indent=1, sort_keys=True) + "\n")
        print(f"lock updated: {len(new_lock)} sources")
    for p in problems:
        print(p)
    skipped = sum(1 for _ in manual)
    print(f"pages read: {n_pages}; quotes compared: {n_quotes_checked}; PDFs (fingerprint only, quotes not compared): "
          f"{len(pdf_only)}; pages skipped (MANUAL): {skipped}")
    print(f"{len(problems)} item(s) to review" if problems else "all pages read match (see the counts above for what was not read)")
    if problems:
        return 1
    return 1 if a.strict and (skipped or pdf_only) else 0


if __name__ == "__main__":
    sys.exit(main())
