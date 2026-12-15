#!/usr/bin/env bash
# ZixiNova MCP QA acceptance one-click runner (tests/qa, no Makefile changes).
#
# - resolves pytest: local python -> uv fallback (`uv run --with pytest`)
# - runs the full tests/qa suite TWICE and compares junitxml results to prove
#   idempotency (acceptance-matrix QA-37)
# - writes artifacts to tests/qa/.last-run/
#
# Usage: bash tests/qa/run_acceptance.sh [--once]
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$REPO_ROOT"

OUT_DIR="$SCRIPT_DIR/.last-run"
mkdir -p "$OUT_DIR"

# -- resolve a pytest runner (bash array; supports multi-word commands) -----
PYTEST_CMD=()
if python3 -m pytest --version >/dev/null 2>&1; then
  PYTEST_CMD=(python3 -m pytest)
elif command -v uv >/dev/null 2>&1; then
  PYTEST_CMD=(uv run --with pytest pytest)
elif command -v pytest >/dev/null 2>&1; then
  PYTEST_CMD=(pytest)
fi
if [ ${#PYTEST_CMD[@]} -eq 0 ]; then
  echo "FATAL: no pytest available (tried python3 -m pytest, uv, pytest on PATH)" >&2
  exit 2
fi
echo "runner: ${PYTEST_CMD[*]}"

run_suite() { # $1 = junitxml path
  "${PYTEST_CMD[@]}" tests/qa -q --junitxml="$1" 2>&1
  return ${PIPESTATUS[0]}
}

# -- run 1 & 2 --------------------------------------------------------------
echo "=== round 1/2 ==="
run_suite "$OUT_DIR/run1.xml" | tee "$OUT_DIR/run1.log"
rc1=${PIPESTATUS[0]}
if [ "${1:-}" = "--once" ]; then
  echo "round-1 exit=$rc1 (single run)"
  exit "$rc1"
fi

echo "=== round 2/2 (idempotency check) ==="
run_suite "$OUT_DIR/run2.xml" | tee "$OUT_DIR/run2.log"
rc2=${PIPESTATUS[0]}

# -- compare -----------------------------------------------------------------
# comparison uses stdlib only, so plain python3 suffices
python3 - "$OUT_DIR/run1.xml" "$OUT_DIR/run2.xml" <<'PYEOF' || exit 3
import sys
import xml.etree.ElementTree as ET

def collect(path):
    root = ET.parse(path).getroot()
    results = {}
    for case in root.iter("testcase"):
        key = (case.get("classname", ""), case.get("name", ""))
        if case.find("failure") is not None:
            outcome = "failure"
        elif case.find("error") is not None:
            outcome = "error"
        elif case.find("skipped") is not None:
            sk = case.find("skipped")
            outcome = f"skip:{sk.get('message', '')[:60]}"
        else:
            outcome = "pass"
        results[key] = outcome
    return results

a = collect(sys.argv[1])
b = collect(sys.argv[2])
if set(a) != set(b):
    print("IDEMPOTENCY FAIL: test sets differ")
    print("  only round1:", sorted(set(a) - set(b)))
    print("  only round2:", sorted(set(b) - set(a)))
    sys.exit(1)
diff = {k: (a[k], b[k]) for k in a if a[k] != b[k]}
if diff:
    print("IDEMPOTENCY FAIL: outcomes differ between rounds")
    for k, (x, y) in sorted(diff.items()):
        print(f"  {k}: {x} -> {y}")
    sys.exit(1)
passes = sum(1 for v in a.values() if v == "pass")
fails = sum(1 for v in a.values() if v in ("failure", "error"))
skips = len(a) - passes - fails
print(f"IDEMPOTENCY OK: {len(a)} tests identical across 2 rounds "
      f"(pass={passes}, fail={fails}, skip={skips})")
PYEOF

echo "round-1 exit=$rc1 round-2 exit=$rc2"
if [ "$rc1" -ne 0 ] || [ "$rc2" -ne 0 ]; then
  echo "ACCEPTANCE: FAIL (see $OUT_DIR/run*.log)"
  exit 1
fi
echo "ACCEPTANCE: PASS (suite green and idempotent; artifacts in $OUT_DIR/)"
