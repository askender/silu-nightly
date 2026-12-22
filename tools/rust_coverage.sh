#!/bin/sh
# Line coverage of the Rust oracle (reference/rust), measured over the
# work that runs it: the two differential planes of diff_harness, the
# tests that execute the oracle, and the probe battery's rust plane.
#
#   tools/rust_coverage.sh             measure (about half an hour) and report
#   tools/rust_coverage.sh report      print the last measurement again
#   tools/rust_coverage.sh --cases     only the control, on the last measurement
#   tools/rust_coverage.sh --missing   say what is not installed (exit 1)
#
# The run ends with a control (tools/cov_control.py). A merged profile
# cannot say whether all of the run reached it, so functions that only
# one known part of the workload executes must appear executed in it;
# the same check is then run on a profile of the last few parts alone,
# where it must FAIL - a control that passes on a truncated profile has
# no teeth, and the run is red then too. A listed test that writes no
# profile is red as well. `--cases` runs just that control.
#
# cargo builds the oracle IN PLACE with RUSTFLAGS=-Cinstrument-coverage.
# The tests find it at reference/rust/target/debug/silu-{fe,conv} and
# several of them run `cargo build` themselves with the inherited
# environment, so an instrumented binary copied there from another
# target directory is replaced by cargo's own artifact at the first such
# call (seen: checksums flipped back, no profile written). The plain
# rebuild in restore() puts the tree back; its checksum is compared with
# the one taken before the run. Do not run gates in this tree while this
# runs - they would be running an instrumented oracle.
#
# llvm-profdata and llvm-cov must be rustc's own LLVM (the rustup
# component llvm-tools): rustc 1.100 writes raw profile format 11, the
# LLVM 21 tools of Homebrew read 10 and merge nothing.
#
#   rustup component add llvm-tools-preview
#
# The profiles are archived under the test that produced them, and
# merged in two steps (one part per test, then the parts): a single
# command line cannot carry the thousands of profiles a run writes.
# `xargs` splits the list into several invocations and each one writes
# -o, so the last chunk's files replace all the work before it - three
# runs reported 60-79% where the whole set gives 88%, with nothing to
# show for it.
# (Archiving per test also keeps a wrapped pid - macOS restarts at 99999
# - from overwriting an earlier test's profile; that was not seen here,
# the per-test counts were identical across runs.)
set -u

REPO=$(cd "$(dirname "$0")/.." && pwd)
cd "$REPO" || exit 2
RUST=$REPO/reference/rust
W=${SILU_RUST_COV_DIR:-/tmp/silu-rust-cov}

DEFAULT_PY=/opt/homebrew/Caskroom/miniforge/base/envs/py312/bin/python3
if [ -n "${PY:-}" ]; then
    :
elif [ -x "$DEFAULT_PY" ]; then
    PY=$DEFAULT_PY
else
    PY=python3
fi
export PATH="$HOME/.cargo/bin:$PATH"

# every tests/test_*.py that executes the oracle (a run of each adds
# profiles under $W/prof); keep the list in step when a test starts or
# stops using it
ORACLE_TESTS="
tests/test_rust_oracle_ir_validity.py
tests/test_frontend_parity_corpus.py
tests/test_frontend_malformed.py
tests/test_frontend_agreement.py
tests/test_rust_return_types.py
tests/test_wave3_loops.py
tests/test_wave3_typed.py
tests/test_wave4_dual_small.py
tests/test_wave4_eval_order.py
tests/test_wave7_alias_call.py
tests/test_wave8_alias_assign.py
tests/test_wave8_entry_exit_code.py
tests/test_wave8_oracle_scope.py
tests/test_wave9_names.py
tests/test_wave9_runtime_keys.py
tests/test_wave10_cnames.py
tests/test_wave11_answer_call.py
tests/test_wave11_pydict_unbox.py
tests/test_call_arity.py
tests/test_deep_nesting.py
tests/test_inline_policy.py
tests/test_name_collisions.py
tests/test_rust_oracle_gaps.py
tests/test_missing_module.py
tests/test_reserved_fmt.py
tests/test_dynamic_semantics.py
tests/test_bind_edges.py
tests/test_probe_battery.py
"

LLVM_BIN=
find_tools() {
    [ -x "$HOME/.cargo/bin/cargo" ] || { echo "cargo (~/.cargo/bin)"; return 1; }
    sysroot=$(rustc --print sysroot 2>/dev/null) || { echo "rustc"; return 1; }
    host=$(rustc -vV 2>/dev/null | sed -n 's/^host: //p')
    dir=$sysroot/lib/rustlib/$host/bin
    if [ -x "$dir/llvm-profdata" ] && [ -x "$dir/llvm-cov" ]; then
        LLVM_BIN=$dir
        return 0
    fi
    echo "llvm-tools (rustup component add llvm-tools-preview)"
    return 1
}

shas() {
    (cd "$RUST" && shasum -a 256 target/debug/silu-fe target/debug/silu-conv)
}

restore() {
    if [ -z "$SWAPPED" ]; then
        return 0
    fi
    unset RUSTFLAGS LLVM_PROFILE_FILE
    (cd "$RUST" && cargo build -q)
    if (cd "$RUST" && shasum -a 256 -c "$W/orig.sha256" >/dev/null 2>&1); then
        echo "restore: original binaries back in place" | tee -a "$SUMMARY"
        return 0
    fi
    # cargo kept its cached artifact: make the sources newer than it
    echo "restore: plain build did not restore, forcing a rebuild" | tee -a "$SUMMARY"
    touch "$RUST/src/main.rs" "$RUST/src/bin/silu-conv.rs"
    (cd "$RUST" && cargo build -q)
    if (cd "$RUST" && shasum -a 256 -c "$W/orig.sha256" >/dev/null 2>&1); then
        echo "restore: original binaries rebuilt (same checksums)" | tee -a "$SUMMARY"
    else
        echo "RESTORE FAILED: reference/rust/target/debug is not the plain build - run: (cd reference/rust && cargo build)" | tee -a "$SUMMARY"
    fi
}

report() {
    if [ ! -f "$W/cov.profdata" ] || [ ! -x "$W/inst/silu-conv" ]; then
        echo "no measurement under $W (run tools/rust_coverage.sh first)" >&2
        return 1
    fi
    "$LLVM_BIN/llvm-cov" report --instr-profile="$W/cov.profdata" \
        --object "$W/inst/silu-fe" --object "$W/inst/silu-conv"
    echo
    echo "per function: $LLVM_BIN/llvm-cov report --instr-profile=$W/cov.profdata \\"
    echo "    --object $W/inst/silu-fe --object $W/inst/silu-conv --show-functions -sources reference/rust/src/bin/silu-conv.rs"
}

if [ "${1:-}" = "--missing" ]; then
    missing=$(find_tools)
    [ -z "$missing" ] && exit 0
    echo "$missing"
    exit 1
fi
find_tools >/dev/null || {
    echo "rust_coverage: not installed: $(find_tools)" >&2
    exit 3
}

if [ "${1:-}" = "report" ]; then
    report
    exit $?
fi

# the control on the merged profile and on a profile of the last parts
# alone, which it must fail (tools/cov_control.py both)
control_of_the_run() {
    mkdir -p "$W/logs"
    last=$(ls "$W"/parts/*.profdata | sort | tail -n 6)
    "$LLVM_BIN/llvm-profdata" merge -sparse -o "$W/truncated.profdata" $last || return 2
    "$PY" tools/cov_control.py both "$W/cov.profdata" "$W/truncated.profdata" \
        --llvm-bin "$LLVM_BIN" --fe "$W/inst/silu-fe" --conv "$W/inst/silu-conv" \
        > "$W/logs/control.log" 2>&1 || bad=1
    cat "$W/logs/control.log" | tee -a "$SUMMARY"
    return ${bad:-0}
}

if [ "${1:-}" = "--cases" ]; then
    if [ ! -f "$W/cov.profdata" ] || [ ! -d "$W/parts" ]; then
        echo "rust_coverage: --cases needs a measurement under $W (run tools/rust_coverage.sh first)" >&2
        exit 2
    fi
    SUMMARY=$W/logs/cases.txt
    : > "$SUMMARY"
    control_of_the_run
    exit $?
fi

mkdir -p "$W/prof" "$W/logs"
SUMMARY=$W/logs/summary.txt
: > "$SUMMARY"
SWAPPED=
trap restore EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

(cd "$RUST" && cargo build -q) || exit 2
shas > "$W/orig.sha256"
grep -q . "$W/orig.sha256" || { echo "rust_coverage: no oracle binaries to checksum" >&2; exit 2; }

SWAPPED=1
export RUSTFLAGS="-Cinstrument-coverage"
(cd "$RUST" && cargo build -q) || { echo "rust_coverage: instrumented build failed" >&2; exit 2; }
rm -rf "$W/inst"
mkdir -p "$W/inst"
cp "$RUST/target/debug/silu-fe" "$RUST/target/debug/silu-conv" "$W/inst/"
# the build is reproducible: the copies are the binaries that ran
shas | sed 's/^/instrumented /' | tee -a "$SUMMARY"

rm -rf "$W/prof"
mkdir -p "$W/prof/incoming"
export LLVM_PROFILE_FILE="$W/prof/incoming/%p-%m.profraw"

# archive NAME: the profiles written so far move under prof/NAME
archive() {
    mkdir -p "$W/prof/$1"
    find "$W/prof/incoming" -name '*.profraw' -exec mv {} "$W/prof/$1/" \;
    echo "    profiles: $(ls "$W/prof/$1" | wc -l | tr -d ' ')"
}

for planes in "ir fe rustfe" "ll conv rustconv"; do
    t0=$(date +%s)
    log=$W/logs/harness-$(echo "$planes" | tr ' ' '-').log
    "$PY" reference/diff_harness.py $planes > "$log" 2>&1
    printf 'harness %s\trc=%s\t%ss\t%s\n' "$planes" "$?" "$(( $(date +%s) - t0 ))" \
        "$(tail -1 "$log" | cut -c1-100)" | tee -a "$SUMMARY"
    archive "harness-$(echo "$planes" | tr ' ' '-')" | tee -a "$SUMMARY"
done

red=0
for f in $ORACLE_TESTS; do
    n=$(basename "$f" .py)
    t0=$(date +%s)
    "$PY" -m pytest "$f" -q -p no:cacheprovider > "$W/logs/$n.log" 2>&1
    rc=$?
    [ "$rc" -eq 0 ] || red=$((red + 1))
    printf '%s\t%s\t%ss\t%s\n' "$n" "$rc" "$(( $(date +%s) - t0 ))" \
        "$(grep -E '^(=+ )?[0-9]+ (passed|failed|error|skipped)|no tests ran' "$W/logs/$n.log" | tail -1 | cut -c1-100)" \
        | tee -a "$SUMMARY"
    written=$(archive "$n" | tee -a "$SUMMARY" | sed -n 's/.*profiles: \([0-9]*\)$/\1/p')
    if [ "$written" = "0" ]; then
        echo "    $f is listed but wrote no profile: it did not run the oracle" | tee -a "$SUMMARY"
        red=$((red + 1))
    fi
done

# the battery's rust plane is a gate of its own (tools/gates.sh runs it
# over 477 probes); its pytest wrapper pins the tool without running the
# planes, so it has to be run here. --no-ensure: the instrumented oracle
# is already in place and nothing else may be rebuilt
t0=$(date +%s)
"$PY" tools/probe_battery.py -p rust --no-ensure -q > "$W/logs/battery-rust.log" 2>&1
rc=$?
[ "$rc" -eq 0 ] || red=$((red + 1))
printf 'battery rust plane\trc=%s\t%ss\t%s\n' "$rc" "$(( $(date +%s) - t0 ))" \
    "$(tail -1 "$W/logs/battery-rust.log" | cut -c1-100)" | tee -a "$SUMMARY"
archive battery-rust | tee -a "$SUMMARY"

restore
trap - EXIT

# one part per test (llvm-profdata reads a directory), then the parts:
# never one command line for every profile - see the head of this file
rm -rf "$W/parts"
mkdir -p "$W/parts"
for dir in "$W"/prof/*/; do
    [ -n "$(ls "$dir")" ] || continue
    "$LLVM_BIN/llvm-profdata" merge -sparse -o "$W/parts/$(basename "$dir").profdata" "$dir" || exit 2
done
"$LLVM_BIN/llvm-profdata" merge -sparse -o "$W/cov.profdata" "$W"/parts/*.profdata || exit 2
echo "profiles: $(find "$W/prof" -name '*.profraw' | wc -l | tr -d ' ') in $(ls "$W/parts" | wc -l | tr -d ' ') parts;   red test files: $red" | tee -a "$SUMMARY"
report
control_of_the_run || bad=1
[ "$red" -eq 0 ] && [ "${bad:-0}" -eq 0 ]
