#!/bin/sh
# Runs every test file in its own Python process. Each file sets up its own home folder (DOODLE_HOME) before it imports
# doodled's modules, so running them all in one process (unittest discover) mixes their homes up and fails for no real reason.
#   sh tests/run_all.sh
cd "$(dirname "$0")/.." || exit 1
fail=0
for f in tests/test_*.py; do
  n=$(basename "$f" .py)
  out=$(python3 -m unittest "tests.$n" 2>&1)
  if [ $? -eq 0 ]; then
    printf 'ok    %s  %s\n' "$n" "$(printf '%s\n' "$out" | grep -E '^Ran ' | tail -1)"
  else
    fail=1
    printf 'FAIL  %s\n' "$n"
    printf '%s\n' "$out" | tail -25
  fi
done
exit $fail
