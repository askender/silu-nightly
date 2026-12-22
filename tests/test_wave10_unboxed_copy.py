"""Wave 10: the UNBOXED copy - a typed container name bound from a
DYNAMIC value - is followed like every other detached copy.

On the compiled planes a typed container (`ys: list[int]`) and a dynamic
one (a PyObject*) are two representations of one Python object. The
direction typed -> dynamic is followed by the detached-alias check of
`silu/typed_codegen.py` (wave 8: a copy made where the program would see
two objects is refused). The other direction - a DYNAMIC value unboxed
into a typed slot (`ys: list[int] = v`, a typed ABI returning it) - makes
a copy nobody followed, so

    def f(v):
        ys: list[int] = v
        ys[0] = 9
        print(v[0], ys[0])      # CPython 9 9; the planes answered 7 9

compiled and answered wrongly on both typed planes (`silu build` and the
self-hosted `siluc1`) alike.

Now the copy is recorded with the identity of the dynamic object it is a
copy of (the provenance of a name or element, the binding identity of a
fresh literal held by a dynamic name, the keeper a callee stored its
argument in) and followed by the same machinery: refused where the
program changes one and reads the other, where a function changes it in
place while its source lives on, and where a typed ABI answers it while
the source lives; programs that never see the two apart compile with
unchanged bytes.

Expectations come from real CPython (the record-class shapes from the
reference interpreter, whose record fields are copies by design).
"""

import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

from tests import refusal_words  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

PLANES = ["python", "selfhosted"]
WORKERS = min(4, (os.cpu_count() or 2) * 2)

_HEAD = "a2: list[int] = [3, 4]\nkeep = []\n"
_PASS = "def idem(v):\n    return v\n"
_GETK = "def getk(v):\n    keep.append(v)\n    return v\n"
_PRE = _HEAD + _PASS + _GETK

# ---------------------------------------------------------------------------
# 1. Values: byte for byte CPython's (no divergence the copies could show)
# ---------------------------------------------------------------------------
MATCH_CPYTHON = [
    # bound from a dynamic name, only read
    ("param_direct_read",
     _PRE + "def f(v):\n    ys: list[int] = v\n    print(ys[0], v[0], len(ys))\n"
     "f([7])\n"),
    # a dynamic name holding a fresh literal, the copy only read
    ("loc_direct_read",
     _PRE + "def f(v):\n    t = [7]\n    ys: list[int] = t\n"
     "    print(ys[0], t[0], len(ys))\n    t[0] = 3\n    print(t[0])\nf([7])\n"),
    # a fresh local's object, changed through the copy after the source
    # name was re-bound: nothing reaches the old object any more
    ("loc_rebound_then_changed",
     _PRE + "def f(v):\n    t = [7]\n    ys: list[int] = t\n    t = [8]\n"
     "    ys[0] = 9\n    print(ys[0], t[0])\n    t[0] = 5\n    print(t[0])\n"
     "f([7])\n"),
    # a typed-ABI function answers the copy of a fresh local nobody holds
    ("ret_loc_fresh",
     _PRE + "def f() -> list[int]:\n    t = [7]\n    return idem(t)\n"
     "r = f()\nr[0] = 9\nprint(r)\n"),
    ("retbind_loc_fresh",
     _PRE + "def f() -> list[int]:\n    t = [7]\n    ys: list[int] = idem(t)\n"
     "    return ys\nr = f()\nr[0] = 9\nprint(r)\n"),
    # ... changed through the returned copy after its only name is gone
    ("ret_loc_fresh_changed_after",
     _PRE + "def f() -> list[int]:\n    t = [7]\n    ys: list[int] = idem(t)\n"
     "    return ys\nb = f()\nb[0] = 9\nprint(b)\n"),
    # the answer of a callee that keeps its argument, bound to a DYNAMIC
    # name: the answer is that very object (no copy at all)
    ("keeper_dyn_binding",
     _PRE + "ys = getk([7])\nys.append(9)\nprint(keep[0], ys)\n"),
    ("keeper_dyn_binding_fn",
     _PRE + "def h():\n    ys = getk([7])\n    ys.append(9)\n    print(keep[0])\n"
     "h()\n"),
    ("keeper_dyn_arg",
     _PRE + "t = [7]\nys = getk(t)\nys.append(9)\nprint(t, keep[0])\n"),
    # ... and a typed name bound to the answer that is only read
    ("keeper_typed_read",
     _PRE + "def h():\n    ys: list[int] = getk([7])\n    print(keep[0])\n"
     "h()\n"),
    ("keeper_typed_read_ys",
     _PRE + "def g() -> list[int]:\n    return getk([7])\nys = g()\n"
     "print(ys[0], len(keep))\n"),
    # a callee that only answers its parameter (no keeper): the copy is
    # the answer, followed from there
    ("pass_answer_dyn_binding",
     _PRE + "def h():\n    z = idem([7])\n    z.append(9)\n    print(z)\n"
     "h()\n"),
    # a typed-ABI function answering a module-level TYPED container is the
    # container itself (the negative control of the other direction)
    ("typed_module_answer",
     _HEAD + "def f() -> list[int]:\n    return a2\nr = f()\nr[0] = 9\n"
     "print(a2[0], r[0])\n"),
    # a dynamic name re-bound after the copy: the old object is nobody's
    ("mod_rebound_then_changed",
     _HEAD + "dl = [7]\nys: list[int] = dl\ndl = [8]\ndl[0] = 5\n"
     "ys[0] = 9\nprint(dl[0], ys[0])\n"),
    # the unbox of a literal or of an expression the program built itself
    # is nobody's copy: slices, comprehensions, list()
    ("fresh_expressions",
     _PRE + "def f(v):\n    ys: list[int] = [1, 2]\n    zs: list[int] = a2[:]\n"
     "    ws: list[int] = list(v)\n    ys[0] = 9\n    zs[0] = 9\n    ws[0] = 9\n"
     "    print(ys, zs, ws, a2)\nf([7])\n"),
]

# ---------------------------------------------------------------------------
# 2. The program sees the copy and the original apart: refused by name
# ---------------------------------------------------------------------------
REFUSED = [
    # the copy changed in place while its source lives (here: a
    # parameter's object): the change reaches nobody, and a function
    # cannot tell whether its caller still holds the argument
    ("param_copy_changed_only",
     _PRE + "def f(v):\n    ys: list[int] = v\n    ys[0] = 9\n    print(ys[0])\n"
     "f([7])\n",
     ["function 'f'", "changes in place a detached COPY of the list 'v'",
      "gives the change to nobody"]),
    # the copy changed, the source read
    ("param_chg_copy_read_src",
     _PRE + "def f(v):\n    ys: list[int] = v\n    ys[0] = 9\n    print(v[0])\n"
     "f([7])\n",
     ["cannot compile the assignment of 'v' (a dynamic list) to the typed",
      "typed name 'ys'", "'ys' holds a detached COPY of the list",
      "changes 'ys' in place and then reads 'v'"]),
    # the source changed, the copy read
    ("param_chg_src_read_copy",
     _PRE + "def f(v):\n    ys: list[int] = v\n    v[0] = 5\n    print(ys[0])\n"
     "f([7])\n",
     ["cannot compile the assignment of 'v' (a dynamic list) to the typed",
      "changes 'v' in place and then reads 'ys'"]),
    # a module-level dynamic name as the source
    ("mod_chg_copy_read_src",
     _HEAD + "dl = [7]\nys: list[int] = dl\nys[0] = 9\nprint(dl[0])\n",
     ["cannot compile the assignment of 'dl' (a dynamic list) to the typed",
      "changes 'ys' in place and then reads 'dl'"]),
    # a fresh local's object: the source name still reaches it
    ("loc_chg_copy_read_src",
     _PRE + "def f(v):\n    t = [7]\n    ys: list[int] = t\n    ys[0] = 9\n"
     "    print(t[0])\n    t[0] = 5\n    print(t[0])\nf([7])\n",
     ["cannot compile the assignment of 't' (a dynamic list) to the typed",
      "changes 'ys' in place and then reads 't'"]),
    # a dynamic local that is the parameter's object
    ("locp_chg_copy_read_src",
     _PRE + "def f(v):\n    t = v\n    ys: list[int] = t\n    ys[0] = 9\n"
     "    print(v[0])\nf([7])\n",
     ["cannot compile the assignment of 't' (a dynamic list) to the typed",
      "changes 'ys' in place (through 'v') and then reads 't'"]),
    # the answer of a pure pass-through: the copy is of the argument's
    # object, changed after
    ("call_chg_src_read_copy",
     _PRE + "def f(v):\n    t = [7]\n    ys: list[int] = idem(t)\n    t[0] = 5\n"
     "    print(ys[0])\nf([7])\n",
     ["cannot compile the call of 'idem'",
      "its answer is a detached COPY of 't' (a typed container)",
      "changes 't' in place and then reads that copy"]),
    # a typed-ABI function answers the copy while its source lives: the
    # caller would get the copy
    ("ret_param_chg_copy",
     _HEAD + "def f(v) -> list[int]:\n    ys: list[int] = v\n    ys[0] = 9\n"
     "    return ys\nz = [7]\nr = f(z)\nprint(z[0], r[0])\n",
     ["function 'f'", "changes in place a detached COPY of the list 'v'",
      "gives the change to nobody"]),
    # a function changes the copy in place while its source lives on: the
    # change reaches nobody
    ("fn_changed_gives_nothing",
     _HEAD + "def f(v) -> int:\n    ys: list[int] = v\n    ys[0] = 9\n"
     "    return ys[0]\nz = [7]\nprint(f(z), z[0])\n",
     ["function 'f'", "changes in place a detached COPY of the list 'v'",
      "gives the change to nobody"]),
    # the answer of a callee that keeps its argument, unboxed into a
    # typed name, then changed and the keeper read
    ("keeper_chg_copy_read_keep",
     _PRE + "def h():\n    ys: list[int] = getk([7])\n    ys.append(9)\n"
     "    print(keep[0])\nh()\n",
     ["cannot compile the call of 'getk'",
      "a detached COPY of the dynamic name 'keep'",
      "changes that copy in place and then reads the dynamic name 'keep'"]),
    ("keeper_g_chg_read_keep",
     _PRE + "def g() -> list[int]:\n    return getk([7])\nys = g()\n"
     "ys.append(9)\nprint(keep[0])\n",
     ["cannot compile the call of 'g'",
      "a detached COPY of the dynamic name 'keep'",
      "changes that copy in place and then reads the dynamic name 'keep'"]),
    # an `object`-annotated field read: the unbox copies what the
    # instance holds (the interpreter binds the one object)
    ("field_read_dynamic",
     "class B:\n    v: object\n\ndef f(b: B):\n    ys: list[int] = b.v\n"
     "    ys[0] = 9\n    print(b.v[0], ys[0])\nb = B([7])\nf(b)\n",
     ["cannot compile the assignment of the field 'v' of an instance",
      "typed name 'ys'", "'ys' holds a detached COPY of the list"]),
    # ... the keeper's element changed, the copy read
    ("keeper_chg_keep_read_copy",
     _PRE + "def h():\n    ys: list[int] = getk([7])\n    keep[0].append(9)\n"
     "    print(ys)\nh()\n",
     ["cannot compile the call of 'getk'",
      "a detached COPY of the dynamic name 'keep'",
      "changes the dynamic name 'keep' in place and then reads that copy"]),
]

# ---------------------------------------------------------------------------
# 3. Record-class shapes: the interpreter is the reference
# ---------------------------------------------------------------------------
RECORD_CASES = []


def _words(message):
    message = re.sub(r"^Error building \S+: ", "", message)
    return refusal_words(re.sub(r"^[A-Za-z]+Error: ", "", message))


@pytest.fixture(scope="module")
def results():
    sem._ensure_siluc1()
    jobs = {}
    for group, cases in (("ok", MATCH_CPYTHON), ("refused", REFUSED),
                         ("record", RECORD_CASES)):
        for case in cases:
            jobs[(group, case[0])] = case[1]

    def run_one(item):
        key, src = item
        return key, {"cpy": sem._cpython(src),
                     "interp": sem._interp(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


@pytest.mark.parametrize("cid,src", MATCH_CPYTHON, ids=[c[0] for c in MATCH_CPYTHON])
@pytest.mark.parametrize("plane", PLANES)
def test_values_match_cpython(results, cid, src, plane):
    res = results[("ok", cid)]
    c_rc, c_out = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed"
    assert res[plane] == (0, c_out), (
        f"{cid} [{plane}]: {res[plane]!r} != CPython {(0, c_out)!r}")


@pytest.mark.parametrize("cid,src,fragments", REFUSED, ids=[c[0] for c in REFUSED])
@pytest.mark.parametrize("plane", PLANES)
def test_the_copy_the_program_sees_is_refused(results, cid, src, fragments, plane):
    res = results[("refused", cid)]
    if "class " not in src:
        assert res["cpy"][0] == 0, f"{cid}: expected a program CPython runs"
    else:
        # a record class has no constructor in CPython: the interpreter
        # binds the one object there
        assert res["interp"][0] == 0, f"{cid}: the interpreter failed"
    rc, message = res[plane]
    assert rc is None, (
        f"{cid} [{plane}]: the program was compiled and answered {message!r}")
    for fragment in fragments:
        assert fragment in message, f"{cid} [{plane}]: {fragment!r} not in {message!r}"


def test_both_planes_refuse_in_the_same_words(results):
    for cid, _src, _fragments in REFUSED:
        python = _words(results[("refused", cid)]["python"][1])
        twin = _words(results[("refused", cid)]["selfhosted"][1])
        assert twin == python, (cid, python, twin)


@pytest.mark.parametrize("cid,src", RECORD_CASES, ids=[c[0] for c in RECORD_CASES])
@pytest.mark.parametrize("plane", PLANES)
def test_record_class_shapes_match_the_interpreter(results, cid, src, plane):
    res = results[("record", cid)]
    assert res["interp"][0] == 0, f"{cid}: the interpreter failed"
    assert res[plane] == (0, res["interp"][1]), (
        f"{cid} [{plane}]: {res[plane]!r} != interpreter {res['interp']!r}")
