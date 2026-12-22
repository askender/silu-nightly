#!/bin/sh
# One command = every gate, in CI order, with a single verdict line.
#
#   tools/gates.sh            ruff + IR planes + .ll planes + probe battery
#                             + the wasm layer + full pytest
#   tools/gates.sh --no-pytest  the planes and the battery only (minutes)
#   tools/gates.sh --wasm       add the wasm layer to a --no-pytest run
#   tools/gates.sh --no-wasm    leave the wasm layer out
#
# "All gates green" means this script exited 0 AND the CI run for the
# pushed HEAD is green. The last line says so only then; a run that left
# a gate out (--no-pytest, no wasm toolchain) ends with GATES GREEN and
# the list of what ran, what did not, and CI's verdict - the scope used
# to be in this header only.
# A push to main only triggers CI's fast job; the self-hosting gates run
# here, and so does the wasm layer (tools/wasm_gates.sh - it needs node,
# wabt and ~/wasi-sdk, and says SKIP, not PASS, without them).
# The harness refreshes its own plane binaries; nothing here can pass on
# a stale siluc1 / silu_fe.
#
# Environment: PY selects the interpreter (must have llvmlite - the bare
# homebrew python3 hides the build/llvm subcommands and turns every gate
# red with "invalid choice"). The gates measure the default planes: a
# SILU_* / SILUC_* switch that selects another one stops the run before
# any gate (see MEASURED_SWITCHES below).
set -u

REPO=$(cd "$(dirname "$0")/.." && pwd)
cd "$REPO" || exit 2

DEFAULT_PY=/opt/homebrew/Caskroom/miniforge/base/envs/py312/bin/python3
if [ -n "${PY:-}" ]; then
    :
elif [ -x "$DEFAULT_PY" ]; then
    PY=$DEFAULT_PY
else
    PY=python3
fi

RUN_PYTEST=1
RUN_WASM=auto
for arg in "$@"; do
    case "$arg" in
        --no-pytest) RUN_PYTEST=0 ;;
        --wasm) RUN_WASM=1 ;;
        --no-wasm) RUN_WASM=0 ;;
        *) echo "usage: tools/gates.sh [--no-pytest] [--wasm|--no-wasm]" >&2; exit 2 ;;
    esac
done

if ! "$PY" -c "import llvmlite" 2>/dev/null; then
    echo "FAIL python: $PY has no llvmlite" >&2
    exit 1
fi

# Switches that change what the gates would measure: SILU_CODEGEN selects
# the dynamic backend, SILU_LLVM_IR=text the text layer for the Python
# plane, SILU_CHECKS=0 and SILU_SCALARS=0 another .ll from it,
# SILUC_DAEMON answers from the daemon's cache, SILUC_DEBUG and SILU_TB
# add output, SILU_IR2C_SOURCE another C backend. The run used to take
# whatever they selected and print the same verdict over it.
MEASURED_SWITCHES="SILU_CODEGEN SILU_LLVM_IR SILU_CHECKS SILU_SCALARS \
    SILUC_DAEMON SILUC_DEBUG SILU_TB SILU_IR2C_SOURCE"
for name in $MEASURED_SWITCHES; do
    eval "value=\${$name:-}"
    if [ -n "$value" ]; then
        echo "gates: $name is set to '$value' - it changes what the gates measure; unset it first" >&2
        exit 2
    fi
done
# the one switch that only slows the run down; the last line says it
declared=
case "${SILU_RUNTIME_CACHE:-}" in
    "" | 1) ;;
    0) declared="SILU_RUNTIME_CACHE=0 (the runtime cache is off)" ;;
    *) echo "gates: SILU_RUNTIME_CACHE='${SILU_RUNTIME_CACHE}' - 0 or 1" >&2; exit 2 ;;
esac

ran="ruff, ir fe/rustfe, ir fe/pyir, ll conv/rustconv, ll conv/pyll, rust prefix snapshot"
skipped=

fail=0
step() {
    name=$1
    shift
    printf '%-34s' "$name"
    if out=$("$@" 2>&1); then
        echo "PASS  $(printf '%s' "$out" | tail -1)"
    else
        echo "FAIL"
        printf '%s\n' "$out" | tail -25
        fail=1
        # the tail hides most of a large failure list (164 red tests
        # showed 24): keep the whole run and name the files
        log="$REPO/gates-last-failure.log"
        printf '%s\n' "$out" > "$log"
        n=$(printf '%s\n' "$out" | grep -c '^FAILED ')
        if [ "$n" -gt 25 ]; then
            echo "  $n failures in full - $log; per file:"
            printf '%s\n' "$out" | grep '^FAILED ' \
                | awk -F'::' '{print $1}' | sort | uniq -c | sort -rn
        fi
    fi
}

step "ruff (silu/ tools/)"      "$PY" -m ruff check silu/ tools/
step "ir  fe vs rustfe"         "$PY" reference/diff_harness.py ir fe rustfe
step "ir  fe vs pyir"           "$PY" reference/diff_harness.py ir fe pyir
step "ll  conv vs rustconv"     "$PY" reference/diff_harness.py ll conv rustconv
step "ll  conv vs pyll"         "$PY" reference/diff_harness.py ll conv pyll
step "rust prefix snapshot"     "$PY" tools/regen_rust_prefix.py --check
# the byte gates above prove the planes agree with each other; this one
# runs every probe (the semantics gate's pins and the exploratory probes)
# on all six planes against CPython itself and adds two cross-plane checks
# on every probe: both converters must emit the same .ll (the ll gate's
# comparison, on the battery as corpus - `parity`) and the compiled
# planes must report one failure with one text (`panicmsg`). Both lists
# live in tools/probe_battery_baseline.json and may only shrink. The
# summary line is its last: probes, cells, findings, both lists.
step "probe battery (6 planes)" "$PY" tools/probe_battery.py
ran="$ran, probe battery"
# CI runs the wasm layer only on the weekly schedule, on demand and at
# tags - never for a push - so it is run here (about 2 minutes). A full
# run skips it only when the toolchain is absent, and says so; --wasm
# makes a missing toolchain a failure
if [ "$RUN_WASM" = 1 ] || { [ "$RUN_WASM" = auto ] && [ "$RUN_PYTEST" = 1 ]; }; then
    if need=$(tools/wasm_gates.sh --missing); then
        step "wasm (shim/run/backend/...)" tools/wasm_gates.sh
        ran="$ran, wasm"
    else
        printf '%-34s' "wasm (shim/run/backend/...)"
        skipped="$skipped, wasm (not installed:$need)"
        if [ "$RUN_WASM" = 1 ]; then
            echo "FAIL  not installed:$need"
            fail=1
        else
            echo "SKIP  not installed:$need (the CI wasm job is not run for a push either)"
        fi
    fi
else
    # --no-wasm, or a planes-only run (the wasm layer is added to one
    # of those with --wasm)
    if [ "$RUN_WASM" = 0 ]; then
        skipped="$skipped, wasm (--no-wasm)"
    else
        skipped="$skipped, wasm (not in a --no-pytest run unless --wasm)"
    fi
fi
if [ "$RUN_PYTEST" = 1 ]; then
    step "pytest (full)"        "$PY" -m pytest tests/ -q -p no:cacheprovider
    ran="$ran, pytest (full)"
else
    skipped="$skipped, pytest (--no-pytest)"
fi

# the verdict of the run GitHub actually executed for this commit, when
# the commit is pushed and gh is available - a red run here means the
# gates are not green whatever the local result says
if command -v gh >/dev/null 2>&1 && command -v git >/dev/null 2>&1; then
    head_sha=$(git rev-parse HEAD 2>/dev/null)
    if [ -n "$head_sha" ] && git merge-base --is-ancestor "$head_sha" nightly/main 2>/dev/null; then
        ci=$(gh run list -R askender/silu-nightly --commit "$head_sha" --json conclusion,name \
             --jq '[.[] | select(.name == "ci") | (.conclusion // "in_progress")] | first // "unknown"' 2>/dev/null)
        case "$ci" in
            success)                ci_text=PASS ;;
            in_progress|unknown|'') ci_text="pending / unreachable" ;;
            *)                      ci_text="FAIL ($ci)"; fail=1 ;;
        esac
    else
        ci_text="not pushed yet"
    fi
    echo "ci   (GitHub, HEAD)            $ci_text"
else
    ci_text="gh not available"
fi

tools/gates_verdict.sh "$fail" "$ran" "${skipped#, }" "$ci_text" "$declared"
