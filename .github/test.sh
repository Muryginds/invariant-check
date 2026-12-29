#!/usr/bin/env bash
set -euo pipefail

# A failed or stale setup must never count a previous interpreter twice.
actual=$(python3 -IB --version)
echo "$actual"
[[ $actual == "Python $1".* ]] || { echo "::error::Expected Python $1"; exit 1; }

status=0
python3 -B invariant-check/scripts/demo.py || status=1
rc=0
negative=$(python3 -B invariant-check/scripts/demo.py --require-z3 2>&1) || rc=$?
if [[ $rc != 2 || $negative != *'--require-z3 needs --z3'* ]]; then
  echo "::error::Unexpected solver guard result: $rc $negative"
  status=1
fi

python3 -m pip install -r requirements-dev.txt || status=1
python3 -B invariant-check/scripts/demo.py --z3 --require-z3 || status=1
PYTHONPATH="$PWD/invariant-check/scripts${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -B -m unittest discover -s tests -v || status=1
python3 -B tests/exchange.py || status=1
python3 -B tests/mutations.py || status=1
exit "$status"
