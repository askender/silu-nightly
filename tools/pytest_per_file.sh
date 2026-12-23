#!/bin/sh
# The full pytest layer, one pytest process per tests/test_*.py.
#
#   tools/pytest_per_file.sh [pytest arguments]      > summary.txt
#   LANES=5 tools/pytest_per_file.sh ...             five files at a time
#
# Why a layer of its own: a test that runs a compiled program in-process
# (MCJIT) kills the pytest that hosts it when that program panics - the
# whole run ends without a summary line and nothing says which file was
# running. One process per file keeps the damage inside its own file,
# and the summary names every red file.
#
# Run it before landing a commit that adds a compile-time refusal: the
# corpus, the battery and the examples do not hold every legal shape, and
# a refusal of a legal program shows up here as a test that used to pass
# (2744198 turned tests/test_rust_return_types.py red; no plane gate saw
# it, and main's CI stayed red until the next commit fixed it).
#
# LANES=N (default 1) runs N of those processes at once, each on its own
# file: under an hour on five lanes (51 and 59 minutes in the two full
# runs of 2026-12-23, each sharing the machine with other test runs).
# The lanes share
# /tmp and the caches, and a few tests and tools write fixed names there
# (tools/wasm_gates.sh, tools/irvm/*.sh, ...), so two files can collide.
# A file that is red in a lane is therefore run again, alone, before the
# summary: red alone is red; green alone is listed under "red in a lane,
# green alone" and is not counted - a collision or a flaky test to look
# at, not to land on.
#
# Environment: PY selects the interpreter (as in tools/gates.sh). A
# second worktree running the same tests wants its own XDG_CACHE_HOME.
# A file run again alone (above) gets PF_ALONE=1 in its environment.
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

LANES=${LANES:-1}
case "$LANES" in
    ''|*[!0-9]*|0)
        echo "pytest_per_file: LANES is a number from 1 up, not '$LANES'" >&2
        exit 2 ;;
esac

export PATH="$HOME/.cargo/bin:$PATH"
out=$(mktemp -d "${TMPDIR:-/tmp}/silu-pytest-per-file.XXXXXX") || exit 2
: > "$out/red.files"

# One file: its line goes to $out/lines (stdout at the end, in order),
# and its name to $out/red.files when it is red.
# Called as: run_one <file> <the pytest arguments>. stdin is /dev/null:
# in a lane the loop reads its list of files from stdin.
run_one() {
    f=$1
    shift
    n=$(basename "$f" .py)
    start=$(date +%s)
    "$PY" -m pytest "$f" -q -p no:cacheprovider "$@" > "$out/$n.log" 2>&1 \
        < /dev/null
    rc=$?
    end=$(date +%s)
    # 5 = no test collected (a file that holds no test now): not red,
    # the same way `pytest tests/` answers when the other files ran
    if [ "$rc" -ne 0 ] && [ "$rc" -ne 5 ]; then
        echo "$n" >> "$out/red.files"
    fi
    printf '%s\t%s\t%ss\t%s\n' "$n" "$rc" "$((end - start))" \
        "$(grep -E '^(=+ )?[0-9]+ (passed|failed|error|skipped)|no tests ran' "$out/$n.log" | tail -1 | cut -c1-110)" >> "$out/lines"
}

count=$(ls tests/test_*.py | wc -l | tr -d ' ')

if [ "$LANES" -eq 1 ]; then
    for f in tests/test_*.py; do
        run_one "$f" "$@"
    done
else
    # the files round-robin over the lanes, one list per lane
    l=0
    for f in tests/test_*.py; do
        echo "$f" >> "$out/lane.$l"
        l=$((l + 1))
        [ "$l" -lt "$LANES" ] || l=0
    done
    l=0
    while [ "$l" -lt "$LANES" ]; do
        (
            while read -r f; do
                [ -n "$f" ] && run_one "$f" "$@"
            done < "$out/lane.$l"
        ) &
        l=$((l + 1))
    done
    wait

    # what a lane found red, again alone (its lane's log is kept beside).
    # The process of that run sees PF_ALONE=1 - a test can tell the two
    # runs apart (the stand-in of tests/test_pytest_per_file_script.py
    # does)
    cp "$out/red.files" "$out/lane.red"
    : > "$out/red.files"
    PF_ALONE=1
    export PF_ALONE
    while read -r n; do
        [ -n "$n" ] || continue
        mv "$out/$n.log" "$out/$n.lane.log"
        run_one "tests/$n.py" "$@"
    done < "$out/lane.red"
    sort -u "$out/lane.red" > "$out/a"
    sort -u "$out/red.files" > "$out/b"
    comm -23 "$out/a" "$out/b" > "$out/green.alone"
fi

# one line per run, by file name (the order of the glob); a file that
# was run again keeps both its lines
LC_ALL=C sort "$out/lines"
red=$(wc -l < "$out/red.files" | tr -d ' ')
echo "files: $count   red: $red   logs: $out"
if [ -s "$out/green.alone" ]; then
    echo "red in a lane, green alone (not counted: a collision or a flaky test):"
    sed 's/^/  /' "$out/green.alone"
fi
[ "$red" -eq 0 ]
