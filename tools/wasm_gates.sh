#!/bin/sh
# The wasm layer of .github/workflows/ci.yml, run locally. A push to main
# does not run that job (only the weekly schedule, workflow_dispatch and
# tags do), so "all gates green" has twice hidden a red wasm layer.
#
#   tools/wasm_gates.sh              every step, one line each; exit 1 if
#                                    any step fails
#   tools/wasm_gates.sh --missing   print what is not installed and exit 1
#                                    (exit 0, printing nothing, when all
#                                    prerequisites are there)
#
# About 2.5 minutes. Needs node, wabt's wat2wasm and wasi-sdk (~/wasi-sdk,
# or $WASI_SDK). tools/gates.sh calls this in a full run.
set -u

REPO=$(cd "$(dirname "$0")/.." && pwd)
cd "$REPO" || exit 2

DEFAULT_PY=/opt/homebrew/Caskroom/miniforge/base/envs/py312/bin/python3
PY=${PY:-$([ -x "$DEFAULT_PY" ] && echo "$DEFAULT_PY" || echo python3)}
WASI_SDK=${WASI_SDK:-$HOME/wasi-sdk}

missing=
command -v node >/dev/null 2>&1 || missing="$missing node"
command -v wat2wasm >/dev/null 2>&1 || missing="$missing wat2wasm (wabt)"
[ -x "$WASI_SDK/bin/clang" ] || missing="$missing wasi-sdk at $WASI_SDK"

if [ "${1:-}" = "--missing" ]; then
    [ -z "$missing" ] && exit 0
    echo "$missing" | sed 's/^ //'
    exit 1
fi
if [ -n "$missing" ]; then
    echo "wasm: not installed:$missing" >&2
    exit 3
fi

fail=0
# A step that waits on a terminal or on a stuck child must fail in
# minutes, not hang for hours: one local run of this script once sat at
# "wasm backend gate" with zero CPU for four hours. Every step now gets
# a closed stdin and a wall-clock bound (WASM_STEP_TIMEOUT overrides the
# 600 s default). The bound is polled rather than delegated to
# coreutils' timeout, which macOS does not ship.
STEP_TIMEOUT=${WASM_STEP_TIMEOUT:-600}
step() {
    name=$1
    shift
    printf '%-26s' "$name"
    out_file=$(mktemp)
    "$@" </dev/null >"$out_file" 2>&1 &
    pid=$!
    waited=0
    while kill -0 "$pid" 2>/dev/null; do
        if [ "$waited" -ge "$STEP_TIMEOUT" ]; then
            kill -TERM "$pid" 2>/dev/null
            sleep 2
            kill -KILL "$pid" 2>/dev/null
            echo "TIMEOUT after ${STEP_TIMEOUT}s"
            grep '^FAIL' "$out_file" | head -5
            tail -25 "$out_file"
            rm -f "$out_file"
            fail=1
            return 1
        fi
        sleep 1
        waited=$((waited + 1))
    done
    wait "$pid"
    rc=$?
    out=$(cat "$out_file")
    rm -f "$out_file"
    if [ "$rc" -eq 0 ]; then
        echo "PASS  $(printf '%s' "$out" | tail -1 | cut -c1-90)"
        return 0
    fi
    echo "FAIL"
    # a gate may print many PASS lines after a failing one; name the
    # failures first so the tail cannot hide them
    printf '%s\n' "$out" | grep '^FAIL' | head -5
    printf '%s\n' "$out" | tail -25
    fail=1
    return 1
}

# the playground build rewrites the committed size stamp; a gate must not
# dirty the tree, so the stamp goes back afterwards
stamp=wasm/web/BUILD_INFO.txt
saved_stamp=
restore_stamp() {
    if [ -n "$saved_stamp" ]; then
        cp "$saved_stamp" "$stamp"
        rm -f "$saved_stamp"
        saved_stamp=
    fi
}
trap restore_stamp EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
if [ -f "$stamp" ]; then
    saved_stamp=$(mktemp)
    cp "$stamp" "$saved_stamp"
fi

step "wasm backend (native)" "$PY" -m silu build selfhost/wasm_backend.si -o /tmp/wasm_backend_native
step "wasm web build"        "$PY" wasm/build.py web
step "wasm shim"             node wasm/test_shim.mjs
step "wasm run"              node wasm/test_run.mjs
step "wasm backend gate"     node wasm/test_backend.mjs
step "wasm corpus"           node wasm/test_corpus.mjs
step "wasm wat2wasm"         node wasm/test_wat2wasm.mjs
step "wasm compile"          node wasm/test_compile.mjs

restore_stamp

if [ "$fail" = 0 ]; then
    echo "wasm layer: all steps green"
else
    echo "wasm layer: FAILED"
fi
exit "$fail"
