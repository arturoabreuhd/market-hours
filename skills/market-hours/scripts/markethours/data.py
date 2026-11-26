"""Finds and loads the venue JSON files."""
from __future__ import annotations

import difflib
import json
import os
from pathlib import Path
from typing import Dict, List, Optional

from .engine import MarketHoursError, Venue, load_venue

_HERE = Path(__file__).resolve().parent
_CANDIDATES = [
    _HERE.parent.parent / "data" / "venues",   # repo / copied skill: skills/market-hours/data/venues
    _HERE / "_data" / "venues",                # installed wheel
]


def data_dir() -> Path:
    env = os.environ.get("MARKET_HOURS_DATA")
    if env:
        p = Path(env)
        if not p.is_dir():
            raise MarketHoursError(f"MARKET_HOURS_DATA={env} is not a directory")
        return p
    for p in _CANDIDATES:
        if p.is_dir():
            return p
    raise MarketHoursError("venue data not found (expected skills/market-hours/data/venues next to the scripts)")


def load_raw(directory: Optional[Path] = None) -> Dict[str, dict]:
    directory = directory or data_dir()
    out = {}
    for f in sorted(directory.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise MarketHoursError(f"{f.name}: invalid JSON ({e})")
        out[d["id"]] = d
    return out


def load_all(directory: Optional[Path] = None) -> Dict[str, Venue]:
    return {k: load_venue(v) for k, v in load_raw(directory).items()}


def resolve(venues: Dict[str, Venue], names: List[str]) -> List[Venue]:
    """Match ids, MIC codes and aliases, case-insensitively. Groups: 'all', or a kind ('equities'...)."""
    if not names:
        return list(venues.values())
    index: Dict[str, List[Venue]] = {}
    for v in venues.values():
        for key in [v.id, v.raw.get("mic", "")] + list(v.raw.get("aliases", [])):
            if key:
                index.setdefault(key.lower(), []).append(v)
    out: List[Venue] = []
    for n in names:
        k = n.lower().strip()
        if k == "all":
            out.extend(venues.values())
        elif k in index:
            out.extend(index[k])
        elif any(v.kind == k for v in venues.values()):
            out.extend(v for v in venues.values() if v.kind == k)
        else:
            close = difflib.get_close_matches(k, list(index), n=3)
            hint = f" Did you mean: {', '.join(close)}?" if close else ""
            raise MarketHoursError(f"unknown venue {n!r}.{hint} Run `list` to see all venues.")
    seen, uniq = set(), []
    for v in out:
        if v.id not in seen:
            seen.add(v.id)
            uniq.append(v)
    return uniq
