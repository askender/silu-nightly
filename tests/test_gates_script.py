"""tools/gates.sh ends with the scope of its run, and does not start
under a switch that would change what it measures.

Before 2026-12-23 (RATTLE_PLAN B4) a `--no-pytest` run, a run on a
machine without the wasm toolchain and a full one all ended with
`=== ALL GATES GREEN ===`; the scope was in the script's header only.
And a switch in the environment was taken silently: SILU_CHECKS=0 makes
the Python converter emit another .ll, SILU_CODEGEN=dynamic another
backend, SILUC_DAEMON=1 answers from the daemon's cache - the verdict
was printed over whichever planes they selected.

The verdict line is composed by tools/gates_verdict.sh, so it is tested
on its own; the refusal is tested on the script itself (it stops before
any gate runs). `PY=/usr/bin/true` stands in for the interpreter in
the run that must go through: every gate "passes" in a second.
"""

import os
import subprocess

import pytest

from tests import REPO

GATES = os.path.join(REPO, "tools", "gates.sh")
VERDICT = os.path.join(REPO, "tools", "gates_verdict.sh")

# what ran and what did not, as tools/gates.sh hands them to the verdict
PLANES = ("ruff, ir fe/rustfe, ir fe/pyir, ll conv/rustconv, ll conv/pyll, "
          "rust prefix snapshot")
NOT_IN_A_PLANES_RUN = ("wasm (not in a --no-pytest run unless --wasm), "
                       "pytest (--no-pytest)")
CACHE_OFF = "SILU_RUNTIME_CACHE=0 (the runtime cache is off)"

# each one selects other planes than the default; the gates measure the
# default ones
MEASURED_SWITCHES = [
    "SILU_CODEGEN", "SILU_LLVM_IR", "SILU_CHECKS", "SILU_SCALARS",
    "SILUC_DAEMON", "SILUC_DEBUG", "SILU_TB", "SILU_IR2C_SOURCE",
]


def _verdict(failed, ran, skipped, ci, declared=""):
    args = [str(failed), ran, skipped, ci] + ([declared] if declared else [])
    r = subprocess.run([VERDICT, *args], capture_output=True, text=True,
                       timeout=60)
    return r.returncode, r.stdout.strip()


@pytest.mark.parametrize("failed,ran,skipped,ci,declared,expected", [
    (0, PLANES, "", "PASS", "",
     "=== ALL GATES GREEN ==="),
    (0, PLANES, "", "pending / unreachable", "",
     "=== GATES GREEN - ran: %s; ci: pending / unreachable ===" % PLANES),
    (0, PLANES + ", probe battery", NOT_IN_A_PLANES_RUN, "not pushed yet", "",
     "=== GATES GREEN - ran: %s, probe battery; not run: %s; ci: not pushed yet ==="
     % (PLANES, NOT_IN_A_PLANES_RUN)),
    (0, PLANES, "", "PASS", CACHE_OFF,
     "=== GATES GREEN - ran: %s; ci: PASS; %s ===" % (PLANES, CACHE_OFF)),
    (1, PLANES, "", "FAIL (cancelled)", "",
     "=== GATES FAILED - ran: %s; ci: FAIL (cancelled) ===" % PLANES),
    (1, PLANES, "pytest (--no-pytest)", "not pushed yet", "",
     "=== GATES FAILED - ran: %s; not run: pytest (--no-pytest); ci: not pushed yet ==="
     % PLANES),
])
def test_the_verdict_line_says_all_gates_green_only_for_a_full_run(
        failed, ran, skipped, ci, declared, expected):
    code, line = _verdict(failed, ran, skipped, ci, declared)
    assert (code, line) == (failed, expected)


def _clean_env(**switches):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("SILU", "SILUC"))}
    env.update(switches)
    return env


def _gates(env, *args):
    return subprocess.run([GATES, *args], capture_output=True, text=True,
                          cwd=REPO, env=env, timeout=120)


@pytest.mark.parametrize("name", MEASURED_SWITCHES)
def test_a_switch_that_changes_the_planes_stops_the_run(name):
    r = _gates(_clean_env(**{name: "1"}), "--no-pytest")
    assert r.returncode == 2, (r.returncode, r.stderr)
    assert f"gates: {name} is set to '1' - it changes what the gates measure" in r.stderr
    assert "ruff (silu/ tools/)" not in r.stdout, "a gate ran under the switch"


def test_a_bad_value_of_the_allowed_switch_is_refused():
    r = _gates(_clean_env(SILU_RUNTIME_CACHE="maybe"), "--no-pytest")
    assert r.returncode == 2, (r.returncode, r.stderr)
    assert "SILU_RUNTIME_CACHE='maybe' - 0 or 1" in r.stderr


def test_a_run_that_goes_through_ends_with_its_scope():
    """/usr/bin/true for the interpreter: every gate "passes" at once,
    and the last line is the verdict with the scope of a --no-pytest
    run - not ALL GATES GREEN."""
    r = _gates(_clean_env(PY="/usr/bin/true"), "--no-pytest")
    assert r.returncode == 0, r.stderr
    last = r.stdout.strip().split("\n")[-1]
    assert last.startswith("=== GATES GREEN - ran: %s, probe battery; " % PLANES), last
    assert f"not run: {NOT_IN_A_PLANES_RUN}; ci: " in last, last
    assert "SILU_RUNTIME_CACHE" not in last

    r = _gates(_clean_env(PY="/usr/bin/true", SILU_RUNTIME_CACHE="0"), "--no-pytest")
    assert r.returncode == 0, r.stderr
    last = r.stdout.strip().split("\n")[-1]
    assert last.endswith(f"; {CACHE_OFF} ==="), last


def test_a_failed_step_ends_in_a_failed_verdict(tmp_path):
    """With an interpreter that passes the llvmlite probe and fails
    every step, the verdict is FAILED and the exit status is 1."""
    stand_in = tmp_path / "py"
    stand_in.write_text('#!/bin/sh\ncase "$1" in -c) exit 0;; esac\nexit 1\n')
    stand_in.chmod(0o755)
    r = _gates(_clean_env(PY=str(stand_in)), "--no-pytest")
    assert r.returncode == 1
    last = r.stdout.strip().split("\n")[-1]
    assert last.startswith("=== GATES FAILED - ran: "), last
