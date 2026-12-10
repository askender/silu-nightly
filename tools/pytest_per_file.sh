#!/bin/sh
# The full pytest layer, one pytest process per tests/test_*.py.
#
#   tools/pytest_per_file.sh [pytest arguments]      > summary.txt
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
# Environment: PY selects the interpreter (as in tools/gates.sh). A
# second worktree running the same tests wants its own XDG_CACHE_HOME.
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

export PATH="$HOME/.cargo/bin:$PATH"
out=$(mktemp -d "${TMPDIR:-/tmp}/silu-pytest-per-file.XXXXXX") || exit 2
red=0
count=0
for f in tests/test_*.py; do
    n=$(basename "$f" .py)
    start=$(date +%s)
    "$PY" -m pytest "$f" -q -p no:cacheprovider "$@" > "$out/$n.log" 2>&1
    rc=$?
    end=$(date +%s)
    count=$((count + 1))
    # 5 = no test collected (a file that holds no test now): not red,
    # the same way `pytest tests/` answers when the other files ran
    [ "$rc" -eq 0 ] || [ "$rc" -eq 5 ] || red=$((red + 1))
    printf '%s\t%s\t%ss\t%s\n' "$n" "$rc" "$((end - start))" \
        "$(grep -E '^(=+ )?[0-9]+ (passed|failed|error|skipped)|no tests ran' "$out/$n.log" | tail -1 | cut -c1-110)"
done
echo "files: $count   red: $red   logs: $out"
[ "$red" -eq 0 ]
