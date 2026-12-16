#!/usr/bin/env bash
# Run each HomeCare test type separately (Git Bash).
# Usage (from the backend folder):
#   ./run_tests.sh unit        -> unit testing        (tests/test_unit.py)
#   ./run_tests.sh whitebox    -> white box testing   (tests/test_whitebox.py)
#   ./run_tests.sh functional  -> functional/black box (tests/test_api_functional.py)
#   ./run_tests.sh integration -> integration testing (tests/test_integration.py)
#   ./run_tests.sh system      -> overall system e2e  (tests/e2e_flow.py)
#   ./run_tests.sh regression  -> regression testing  (tests/test_regression.py)
#   ./run_tests.sh retest      -> retesting defects   (tests/test_retest.py)
#   ./run_tests.sh all         -> every type, one after the other
#
# API tests need the local server running first:
#   ./venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# Logs are saved in backend/test-logs/<type>.txt

set -u
cd "$(dirname "$0")"
PY="./venv/Scripts/python.exe"
API_BASE="http://127.0.0.1:8000/api/v1"
OUT="test-logs"
mkdir -p "$OUT"

run_type() {
  local type="$1"
  local log="$OUT/$type.txt"
  echo "=== $type testing ==="
  case "$type" in
    unit)
      "$PY" -m pytest -v tests/test_unit.py > "$log" 2>&1 ; code=$? ;;
    whitebox)
      "$PY" -m pytest -v tests/test_whitebox.py > "$log" 2>&1 ; code=$? ;;
    functional)
      "$PY" -m pytest -v tests/test_api_functional.py > "$log" 2>&1 ; code=$? ;;
    integration)
      "$PY" -m pytest -v tests/test_integration.py > "$log" 2>&1 ; code=$? ;;
    system)
      "$PY" tests/e2e_flow.py --base "$API_BASE" > "$log" 2>&1 ; code=$? ;;
    regression)
      "$PY" -m pytest -v tests/test_regression.py > "$log" 2>&1 ; code=$? ;;
    retest)
      "$PY" -m pytest -v tests/test_retest.py > "$log" 2>&1 ; code=$? ;;
    *)
      echo "Unknown type: $type"; return 2 ;;
  esac
  tail -n 3 "$log"
  echo "Log: backend/$log (exit $code)"
  echo
  return $code
}

case "${1:-help}" in
  help|-h|--help)
    grep '^# ' "$0" | sed 's/^# \{0,1\}//' ;;
  all)
    for t in unit whitebox functional integration system regression retest; do
      run_type "$t" || true
    done ;;
  *)
    run_type "$1" ;;
esac
