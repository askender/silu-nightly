#!/bin/sh
# The last line of tools/gates.sh: the verdict, with what it covers.
#
#   tools/gates_verdict.sh <0|1: a gate failed> <what ran> <what did not
#                           run, and why> <the CI verdict> [a switch that
#                           was set and allowed]
#
# "ALL GATES GREEN" is said only when every gate ran and the CI run of
# HEAD is green. A run that left something out says what it left out: a
# `--no-pytest` run, or one on a machine without the wasm toolchain,
# used to end with the same line as a full one, and the scope was only
# in the script's header.
set -u

failed=$1
ran=$2
skipped=$3
ci=$4
declared=${5:-}

if [ "$failed" = 0 ] && [ -z "$skipped" ] && [ "$ci" = "PASS" ] && [ -z "$declared" ]; then
    echo "=== ALL GATES GREEN ==="
    exit 0
fi

if [ "$failed" = 0 ]; then word=GREEN; else word=FAILED; fi
line="=== GATES $word - ran: $ran"
[ -n "$skipped" ] && line="$line; not run: $skipped"
line="$line; ci: $ci"
[ -n "$declared" ] && line="$line; $declared"
echo "$line ==="
exit "$failed"
