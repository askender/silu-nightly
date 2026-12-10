"""Wave 8: statements after a raise at module level.

`raise ValueError("v")` with one more statement below it - a print, an
assignment, a `def` - produced IR clang refuses (`expected instruction
opcode`) on both converter planes: the raise ends its block with
`exit(1)` + `unreachable`, and the module's loop converted the
statements below into that same, already terminated, block, so the
module's own `ret` was never written. The reference interpreter and the
C backend answered as CPython does.

The statements below a terminated statement are now converted in a
block no edge reaches (`mod_dead`): the module stays well formed, and
whatever they register is still registered - a class defined below the
raise is known to a function defined above it. Nothing of it runs: the
exit code and the output before it are CPython's. A program whose last
statement is the raise emits the IR it always did.

Expected values come from real CPython at test time.
"""

import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests import asan_programs as ap
from tests import test_semantics_vs_cpython as sem

PLANES = ["python", "selfhosted"]
WORKERS = min(6, (os.cpu_count() or 2) * 2)

# (id, source, what the compiled planes print after CPython's own
# output: the error's text, or None when no raise runs)
RAISES = [
    ("print_below",
     'print("start")\nraise ValueError("v")\nprint("unreachable")\n',
     "ValueError: v\n"),
    ("assignment_below",
     'raise ValueError("v")\nxs = [1, 2]\nxs.append(3)\n',
     "ValueError: v\n"),
    ("def_below",
     'raise ValueError("v")\n\ndef later(n):\n    return n + 1\n',
     "ValueError: v\n"),
    ("a_class_below_is_still_registered",
     "def f(c):\n    return c.x\n"
     'print("a")\nraise ValueError("v")\n\nclass C:\n    x: int\n\n'
     "print(f(C(3)))\n",
     "ValueError: v\n"),
    ("an_entry_below",
     'raise ValueError("v")\n\ndef main() -> int:\n    print("main")\n'
     "    return 2\n",
     "ValueError: v\n"),
    ("loop_below",
     "raise ValueError(\"v\")\nxs = []\n"
     "for i in range(3):\n    xs.append(i)\n",
     "ValueError: v\n"),
    ("two_raises",
     'raise ValueError("first")\nraise ValueError("second")\n',
     "ValueError: first\n"),
    ("system_exit_with_a_status_below_it",
     'print("start")\nraise SystemExit(3)\nprint("after")\n',
     ""),
    ("raise_inside_an_if",
     "n = 1\nif n > 5:\n    raise ValueError(\"big\")\nprint(\"ok\")\n",
     None),  # no raise runs
    ("raise_in_a_loop_below_more_statements",
     "for i in range(3):\n"
     '    if i == 1:\n        raise ValueError("mid")\nprint("after")\n',
     "ValueError: mid\n"),
    # the shape that already worked: the raise is the last statement
    ("raise_last",
     'print("start")\nraise ValueError("v")\n',
     "ValueError: v\n"),
]


def _cpython(src):
    """(rc, stdout, last stderr line) of the reference, at test time."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.py")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run([sys.executable, "-I", path],
                           capture_output=True, text=True, timeout=60)
    lines = [ln for ln in r.stderr.strip().splitlines() if ln.strip()]
    return r.returncode, r.stdout, lines[-1] if lines else ""


@pytest.fixture(scope="module")
def results():
    sem._ensure_siluc1()
    jobs = {cid: (src, tail) for cid, src, tail in RAISES}

    def run_one(item):
        cid, (src, _tail) = item
        return cid, {"cpy": _cpython(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


@pytest.mark.parametrize("cid,src,tail", RAISES, ids=[c[0] for c in RAISES])
@pytest.mark.parametrize("plane", PLANES)
def test_the_module_stops_at_the_raise(results, cid, src, tail, plane):
    c_rc, c_out, c_err = results[cid]["cpy"]
    if tail is None:
        assert c_rc == 0, f"{cid}: expected CPython to finish: {c_err!r}"
    else:
        # SystemExit with a status says nothing on stderr
        assert c_rc != 0 and (not c_err or c_err == tail.strip()), (
            f"{cid}: expected CPython to raise, got rc={c_rc} err={c_err!r}")
    got = results[cid][plane]
    if got[0] is None:
        assert False, f"{cid} [{plane}]: not built: {got[1]}"
    rc, out = got
    assert rc == c_rc, f"{cid} [{plane}]: rc {rc} != CPython {c_rc}"
    # the compiled planes print the error's text on stdout
    want = c_out + (tail if tail is not None else "")
    assert out == want, f"{cid} [{plane}]: {out!r} != {want!r}"


# ---------------------------------------------------------------------------
# The shape of the fix: no instruction follows a terminator in any block
# ---------------------------------------------------------------------------
_TERMINATOR = re.compile(r'^\s*(?:ret\b|br\b|unreachable$|switch\b)')


def _instructions_after_a_terminator(module_text):
    """The lines of `main` that sit below a terminator in their block."""
    m = re.search(r'^define i32 @"main"\(\).*?\n\}\n', module_text, re.S | re.M)
    assert m, "main not found"
    bad, terminated = [], False
    for ln in m.group(0).splitlines()[1:]:
        if ln.endswith(":"):
            terminated = False
        elif ln.strip() == "}":
            pass
        elif _TERMINATOR.match(ln):
            terminated = True
        elif terminated and ln.strip():
            bad.append(ln)
    return bad


@pytest.mark.parametrize("plane", ap.PLANE_NAMES)
def test_no_instruction_follows_a_terminator(plane):
    for cid, src, _tail in RAISES:
        bad = _instructions_after_a_terminator(ap.plane_ll(plane, src.encode()))
        assert not bad, f"{cid} [{plane}]: {bad[:2]}"


def test_the_unreached_statements_have_their_own_block():
    src = RAISES[0][1].encode("utf-8")
    for plane in ap.PLANE_NAMES:
        main = re.search(r'^define i32 @"main"\(\).*?\n\}\n',
                         ap.plane_ll(plane, src), re.S | re.M).group(0)
        assert re.search(r"^%?\"?mod_dead\"?:$", main, re.M), plane
        # the block has no predecessor: nothing branches to it
        assert 'label %"mod_dead"' not in main, plane
