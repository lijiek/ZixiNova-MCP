"""Shared test configuration: put scripts/ on sys.path for the mock upstream."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
