#!/usr/bin/env python3
"""Entry point that works without installing: python3 market_hours.py status nyse"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from markethours.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
