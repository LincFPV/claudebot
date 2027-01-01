#!/bin/sh
# Runs every test file in a process of its own. The Build HAT library allows only one HAT per
# process, so files that share one would trip over each other.
cd "$(dirname "$0")/.." || exit 1
failed=
for f in tests/test_*.py; do
  echo "== $f"
  /venv/bin/python -m pytest -q -p no:cacheprovider "$f" || failed="$failed $f"
done
[ -z "$failed" ] && echo "All passed" || { echo "FAILED:$failed"; exit 1; }
