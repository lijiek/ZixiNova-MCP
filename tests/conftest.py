"""Shared test configuration: put scripts/ on sys.path for the mock upstream.

Audit logging is disabled by default in tests (per-test cases may re-enable
it by pointing ZIXINOVA_AUDIT_LOG at a temp file).
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

os.environ.setdefault("ZIXINOVA_AUDIT_LOG", "off")
