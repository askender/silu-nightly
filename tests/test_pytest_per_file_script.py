"""tools/pytest_per_file.sh runs the test files one process each, and
LANES=N runs N at a time without letting a collision in a lane count.

The script is the check before a commit that changes what the compiler
accepts; at one file at a time the layer takes about two hours, which
every round of fixes pays again. With lanes it is under an hour - but
the lanes share /tmp and the caches, and a few tests and tools write
fixed names there.

A stand-in interpreter stands in for pytest here: it reads the file name
from its arguments and answers as the test wants (2026-12-23).
"""

import os
import subprocess

import pytest

from tests import REPO

SCRIPT = os.path.join(REPO, "tools", "pytest_per_file.sh")
FILES = len([f for f in os.listdir(os.path.join(REPO, "tests"))
             if f.startswith("test_") and f.endswith(".py")])

# reads the file it is given; `case` says what to answer
STAND_IN = """#!/bin/sh
for a in "$@"; do
    case "$a" in tests/test_*.py) f=$a ;; esac
done
[ -n "${f:-}" ] && [ -f "$f" ] || { echo "no file in $*" >&2; exit 4; }
%s
"""


def _stand_in(tmp_path, body):
    path = tmp_path / "py"
    path.write_text(STAND_IN % body)
    path.chmod(0o755)
    return str(path)


def _run(py, *args, **env):
    # LANES is always one of `env`; PF_ALONE is neutralized - this file
    # itself may be running as the script's "again alone" run, with
    # PF_ALONE=1 in its own environment
    environment = dict(os.environ, PY=py, PF_ALONE="0", **env)
    return subprocess.run([SCRIPT, *args], capture_output=True, text=True,
                          env=environment, timeout=300)


ONE_RED = """if [ "$f" = tests/test_cli.py ]; then echo "1 failed"; exit 1; fi
echo "3 passed"
exit 0
"""

# fails in a lane, as a test that writes a fixed name another lane is
# writing would; passes when the script runs it again alone (it knows
# that run by PF_ALONE). Decided by the marker and not by timing: a
# stand-in that collided only while another one was running needed the
# lanes to start within 30 ms of each other, and under the load of the
# per-file run itself it did not collide at all
COLLIDING = """if [ "${PF_ALONE:-0}" = 1 ]; then echo "3 passed"; exit 0; fi
echo "collided"
exit 1
"""

@pytest.mark.parametrize("lanes", [1, 4])
def test_a_red_file_is_named_and_counted(tmp_path, lanes):
    py = _stand_in(tmp_path, ONE_RED)
    r = _run(py, LANES=str(lanes))
    assert r.returncode == 1, r.stderr
    lines = r.stdout.strip().split("\n")
    assert lines[-1].startswith(f"files: {FILES}   red: 1   logs: "), lines[-1]
    red = [line for line in lines if line.startswith("test_cli\t")]
    assert red and all(line.split("\t")[1] == "1" for line in red), red
    # run again alone in a lane (its lane's log is kept beside), once
    # when files run one at a time
    assert len(red) == (2 if lanes > 1 else 1), red


def test_a_collision_in_a_lane_is_not_counted(tmp_path):
    """Every file fails in its lane here and passes alone. The run is
    green, and the summary lists every file under "red in a lane, green
    alone" - not counted as red."""
    py = _stand_in(tmp_path, COLLIDING)
    r = _run(py, LANES="4")
    assert r.returncode == 0, (r.stdout[-400:], r.stderr)
    lines = r.stdout.strip().split("\n")
    at = next(i for i, line in enumerate(lines) if line.startswith("files: "))
    assert lines[at].startswith(f"files: {FILES}   red: 0   logs: "), lines[at]
    assert lines[at + 1] == (
        "red in a lane, green alone (not counted: a collision or a flaky "
        "test):"), lines[at + 1]
    listed = [line.strip() for line in lines[at + 2:]]
    assert len(listed) == FILES and "test_cli" in listed, listed[:5]
    logs = lines[at].split("logs: ")[1]
    # the lane's log of a collision, beside the one of the run alone
    for name in listed[:3] + ["test_cli"]:
        lane = os.path.join(logs, name + ".lane.log")
        alone = os.path.join(logs, name + ".log")
        assert "collided" in open(lane).read(), name
        assert "3 passed" in open(alone).read(), name


def test_a_bad_lane_count_is_refused(tmp_path):
    """0, a word, a fraction: refused before any file runs. (LANES= is
    the default, 1: an empty value is no value.)"""
    py = _stand_in(tmp_path, ONE_RED)
    for lanes in ("0", "many", "2.5"):
        r = _run(py, LANES=lanes)
        assert r.returncode == 2, (lanes, r.stdout, r.stderr)
        assert f"LANES is a number from 1 up, not '{lanes}'" in r.stderr
        assert "test_cli" not in r.stdout
