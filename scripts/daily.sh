#!/bin/sh
# Make today's paper. If a step fails, the run stops and yesterday's paper stays on the Kobo.
# report.py keeps the outcome of each step for the morning message. It must never cost the paper.
set -eu
cd "$(dirname "$0")/.."
PY=${PYTHON:-.venv/bin/python}
if $PY scripts/pause.py; then exit 0; fi
note() { $PY scripts/report.py note "$@" || echo "outcome of $1 not saved"; }

# step NAME SECONDS: run scripts/NAME.py, show what it prints, and remember how it ended.
step() {
  out=$(mktemp)
  status=0
  timeout "$2" $PY -W ignore "scripts/$1.py" >"$out" 2>&1 || status=$?
  cat "$out"
  note "$1" "$status" <"$out"
  rm -f "$out"
  return "$status"
}

note start 0
trap 'note end 0' EXIT
step learn 480 || echo "learning failed; the paper uses the profile as it was"
step interests 2400
step curate 2400 || { echo "curation failed, trying once more in 5 minutes"; sleep "${RETRY_WAIT:-300}"; step curate 2400; }
step repo 600 || echo "no repository today"
step local 600 || echo "no local page today"
step backpage 420 || echo "no back page today"
step books 420 || echo "no book suggestions today"
step build 2400
