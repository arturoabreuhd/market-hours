#!/usr/bin/env bash
# Runs every offline check: data validation and the test suite (Python 3.9 if uv is available).
set -euo pipefail
cd "$(dirname "$0")"
python3 tools/validate_data.py
if command -v uv >/dev/null 2>&1; then
  uv run --no-project --python 3.9 --with pytest python -m pytest -q tests
else
  python3 -m pytest -q tests
fi
echo PASS
