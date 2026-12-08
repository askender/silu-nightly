"""Regression suite for chained assignment (`multi_assign`) semantics.

Verifies CPython semantics across `pybuild` (`silu build`), fresh self-hosted
`siluc1` (`tools.selfhost_build.ensure_siluc()`), the reference AST
interpreter (`silu interpret`), the IR interpreter (`IRInterpreter`), and
real AddressSanitizer (`tools/asan_run.py`):

  1. Shared RHS evaluated ONCE (`a = b = f()`).
  2. Mutable container & record aliasing (`a = b = [1]`, `{"k": 1}`, `[]`,
     `Rec(1, 2)`, `toks[0]`, typed `list[int]` / `dict[str, int]` chains,
     and untyped chains from typed-list-returning functions).
  3. Evaluation order: RHS evaluated ONCE before target expressions
     (`xs[idx()] = a = val()`, `obj.v = a = val()`, `a = b = a + 1`,
     `a = a = a + 1`).
  4. Owned `str` and char-pool value semantics (`a = b = s1 + s2`,
     `a = b = s[0]`, `s = b = s`, `a = b = d["k"]`, `d["k"] = p = d["k"]`)
     in functions and loops — verified under real ASan with zero leaks
     and zero double-free / use-after-free.
  5. Tuple unpacking chains (`a, b = c = mk_pair()`, `c = a, b = mk_pair()`,
     `a, b = c = (side(1), side(2))`), function references (`a = b = fn`,
     nested def, lambda), and `None` literal chains.
  6. Unbound-variable analysis (`_bind_checks`): `mark_bound` preserved in
     place inside `multi_assign`; conditional unbound RHS, conditional
     target read (`xs[a] = a = 0`), `a = xs[a] = 0`, and late module globals.
  7. Structural IR invariants: zero `alloca` instructions outside entry
     blocks for `multi_assign` inside loops, and byte-identical `.ll`
     (quoting `"multi_rhs N"`) between Python and self-hosted converters.
"""

import io
import json
import os
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "tests"))

import asan_run  # noqa: E402
import selfhost_build  # noqa: E402
from silu import typed_codegen  # noqa: E402
from silu.importer import parse_with_imports  # noqa: E402
from silu.ir_generator import SiluIRGenerator  # noqa: E402
from silu.ir_interpreter import execute_ir_from_string  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

SILUC1 = os.path.join(REPO, "siluc1")
PLANES = ["python", "selfhosted"]


def _compile_ll(src: str, plane: str) -> str:
    if plane == "python":
        tree = parse_with_imports(src)
        ir_json = json.dumps(SiluIRGenerator().visit(tree))
        return typed_codegen.TypedCodegen().convert(ir_json)
    selfhost_build.ensure_siluc()
    r = subprocess.run(
        [SILUC1],
        input=src,
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=600,
    )
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def _ir_interp_run(src: str):
    tree = parse_with_imports(src, front_end=False)
    ir_json = json.dumps(SiluIRGenerator().visit(tree))
    buf = io.StringIO()
    with redirect_stdout(buf):
        execute_ir_from_string(ir_json)
    return buf.getvalue()


def _non_entry_allocas(ll_text: str, func_name: str):
    """Return any `alloca` lines inside `func_name` after its entry block."""
    in_fn = False
    in_entry = False
    bad = []
    marker = f'@"{func_name}"('
    marker_plain = f"@{func_name}("
    for line in ll_text.splitlines():
        if line.startswith("define ") and (marker in line or marker_plain in line):
            in_fn = True
            in_entry = True
            continue
        if not in_fn:
            continue
        if line.startswith("}"):
            break
        if line and not line[0].isspace() and line.rstrip().endswith(":"):
            label = line.split(":", 1)[0].strip()
            if label != "entry":
                in_entry = False
            continue
        if not in_entry and " = alloca " in line:
            bad.append(line.strip())
    return bad


# ---------------------------------------------------------------------------
# 1. CPython-matching cases on pybuild, selfhosted (siluc1), and interpret
# ---------------------------------------------------------------------------

CPYTHON_CASES = [
    (
        "rhs_evaluated_once",
        """\
def f() -> int:
    print("f")
    return 1

a = b = f()
print(a, b)
""",
    ),
    (
        "rhs_reads_self_and_chain",
        """\
a = 1
a = b = a + 1
print(a, b)

def dbl(x: int) -> int:
    print("dbl", x)
    return x * 2

c = 5
c = d = dbl(c)
print(c, d)

e = 3
e = e = e + 1
print(e)
""",
    ),
    (
        "list_alias",
        """\
a = b = [1]
a.append(2)
print(a, b)
""",
    ),
    (
        "empty_list_alias",
        """\
a = b = []
a.append(3)
b.append(4)
print(a, b)
""",
    ),
    (
        "dict_alias",
        """\
a = b = {"k": 1}
a["j"] = 2
print(a, b)
""",
    ),
    (
        "typed_list_alias_lit_and_fn",
        """\
def mk() -> list[int]:
    print("mk")
    return [1, 2]

a: list[int] = [0]
b: list[int] = [0]
a = b = [10, 20]
a.append(30)
print(a, b)

c: list[int] = [0]
d: list[int] = [0]
c = d = mk()
c.append(3)
print(c, d)

u = v = mk()
u.append(9)
print(u, v)
""",
    ),
    (
        "typed_dict_and_float_list",
        """\
a: dict[str, int] = {}
b: dict[str, int] = {}
a = b = {"k": 1}
a["j"] = 2
print(a, b)

m: dict[str, int] = {}
m = n = {"x": 5}
print(m, n)

fl: list[float] = [0.0]
fl = fo = [1.5, 2.5]
print(fl, fo)
""",
    ),
    (
        "subscript_eval_order",
        """\
def idx() -> int:
    print("idx")
    return 0

def val() -> int:
    print("val")
    return 7

xs = [0, 0]
a = 0
xs[idx()] = a = val()
print(xs, a)
""",
    ),
    (
        "rawstr_value_semantics_fn_and_loop",
        """\
def f(s1: str, s2: str) -> None:
    a: str = ""
    b: str = ""
    a = b = s1 + s2
    a += "!"
    print(a, b)
    u = v = s1 + s2
    u += "?"
    print(u, v)
    i: int = 0
    while i < 5:
        p: str = ""
        q: str = ""
        p = q = s1 + str(i)
        p += "_"
        if i == 4:
            print(p, q)
        i += 1

f("ab", "cd")
""",
    ),
    (
        "charpool_value_semantics",
        """\
def f(s: str) -> None:
    a: str = ""
    b: str = ""
    a = b = s[0]
    a += "!"
    print(a, b, s[0])
    u = v = s[1]
    u += "?"
    print(u, v, s[1])

f("xyz")
""",
    ),
    (
        "borrowed_rawstr_self_and_dict",
        """\
def f() -> None:
    s: str = "hi"
    b: str = ""
    s = b = s
    s += "!"
    print(s, b)
    d: dict[str, str] = {"k": "hello"}
    p: str = ""
    q: str = ""
    p = q = d["k"]
    p += "?"
    print(p, q, d["k"])
    d["k"] = p = d["k"]
    print(p, d["k"])

f()
""",
    ),
    (
        "tuple_unpack_chains",
        """\
def mk_pair() -> list:
    print("mk")
    return [1, 2]

def side(n: int) -> int:
    print("s", n)
    return n

a, b = c = mk_pair()
c.append(3)
print(a, b, c)

d = e, f = mk_pair()
d.append(4)
print(d, e, f)

x, y = z = (side(10), side(20))
print(x, y, z)
""",
    ),
    (
        "funcref_module_nested_lambda",
        """\
def inc(n: int) -> int:
    return n + 1

a = b = inc
print(a(1), b(2))

def outer() -> int:
    def dec(n: int) -> int:
        return n - 1
    p = q = dec
    r = s = lambda x: x * 3
    return p(10) + q(5) + r(2) + s(4)

print(outer())
""",
    ),
    (
        "none_literal_typed_and_untyped",
        """\
a: list[int] = [1]
b: list[int] = [2]
a = b = None
u = v = None
print(a is None, b is None, u is None, v is None)
""",
    ),
    (
        "bind_checks_conditional_and_late_global_ok",
        """\
def f(cond: int) -> int:
    if cond:
        x = 5
    a = b = x
    return a + b

def g(cond: int) -> int:
    if cond:
        a = b = 7
    return a + b

def h(cond: int) -> int:
    xs = [10, 20]
    if cond:
        a = 1
    xs[a] = a = 0
    return xs[0] + xs[1] + a

def read_late() -> int:
    return late_b

late_a = late_b = 42
print(f(1), g(1), h(1), read_late(), late_a)
""",
    ),
]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src", CPYTHON_CASES, ids=[c[0] for c in CPYTHON_CASES])
def test_multi_assign_matches_cpython(plane, cid, src):
    exp_rc, exp_out = sem._cpython(src)
    assert exp_rc == 0, f"CPython failed on {cid}"
    got_rc, got_out = sem._plane(plane)(src)
    assert (got_rc, got_out) == (exp_rc, exp_out), (
        f"{cid} [{plane}]: got rc={got_rc} out={got_out!r}, want {exp_out!r}"
    )


@pytest.mark.parametrize("cid,src", CPYTHON_CASES, ids=[c[0] for c in CPYTHON_CASES])
def test_multi_assign_interpreter_matches_cpython(cid, src):
    exp_rc, exp_out = sem._cpython(src)
    assert exp_rc == 0
    got_rc, got_out = sem._interp(src)
    assert (got_rc, got_out) == (exp_rc, exp_out)


# ---------------------------------------------------------------------------
# 2. Subscript-after-name chain (`a = xs[a] = 0`): Python frontend + interp
#    (silu_fe.si only continues chains over name/tuple targets)
# ---------------------------------------------------------------------------

def test_a_eq_xs_a_eq_0_matches_cpython():
    src = """\
def f() -> None:
    xs = [10, 20]
    a = xs[a] = 0
    print(xs, a)

f()
"""
    exp_rc, exp_out = sem._cpython(src)
    assert exp_rc == 0
    assert sem._build_and_run(src) == (exp_rc, exp_out)
    assert sem._interp(src) == (exp_rc, exp_out)
    assert _ir_interp_run(src) == exp_out


# ---------------------------------------------------------------------------
# 3. Silu record-class cases (reference = silu interpret)
# ---------------------------------------------------------------------------

RECORD_CASES = [
    (
        "record_ctor_alias",
        """\
class Rec:
    x: int
    y: int

a = b = Rec(1, 2)
a.x = 9
print(a.x, b.x, a.y, b.y)
""",
    ),
    (
        "record_list_elem_alias",
        """\
class Tok:
    k: int
    name: str

toks: list[Tok] = [Tok(1, "a"), Tok(2, "b")]
a = b = toks[0]
a.k = 7
a.name = "z"
print(a.k, b.k, a.name, b.name, toks[0].k, toks[0].name)
""",
    ),
]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src", RECORD_CASES, ids=[c[0] for c in RECORD_CASES])
def test_multi_assign_records_match_interpreter(plane, cid, src):
    exp_rc, exp_out = sem._interp(src)
    assert exp_rc == 0
    got_rc, got_out = sem._plane(plane)(src)
    assert (got_rc, got_out) == (exp_rc, exp_out)


def test_multi_assign_attr_target_eval_order_selfhosted():
    """`obj.v = a = val()` evaluates `val()` ONCE before writing targets."""
    src = """\
class Box:
    v: int

def val() -> int:
    print("val")
    return 5

obj = Box(0)
a = 0
obj.v = a = val()
print(obj.v, a)
"""
    exp_rc, exp_out = sem._interp(src)
    assert exp_rc == 0
    assert exp_out == "val\n5 5\n"
    got_rc, got_out = sem._selfhosted_and_run(src)
    assert (got_rc, got_out) == (exp_rc, exp_out)


# ---------------------------------------------------------------------------
# 4. UnboundLocalError / NameError cases (matching CPython error class)
# ---------------------------------------------------------------------------

UNBOUND_PANIC_CASES = [
    (
        "cond_unbound_rhs",
        """\
def f(cond: int) -> int:
    if cond:
        x = 5
    a = b = x
    return a + b

print(f(0))
""",
        "UnboundLocalError",
    ),
    (
        "cond_multi_target_unbound",
        """\
def f(cond: int) -> int:
    if cond:
        a = b = 7
    return b

print(f(0))
""",
        "UnboundLocalError",
    ),
    (
        "cond_xs_a_eq_a_unbound",
        """\
def f(cond: int) -> int:
    xs = [10, 20]
    if cond:
        a = 1
    xs[a] = a = 0
    return xs[0]

print(f(0))
""",
        "UnboundLocalError",
    ),
    (
        "late_module_multi_unbound",
        """\
def read_b() -> int:
    return b

print(read_b())
a = b = 42
""",
        "NameError",
    ),
]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize(
    "cid,src,err_kind",
    UNBOUND_PANIC_CASES,
    ids=[c[0] for c in UNBOUND_PANIC_CASES],
)
def test_multi_assign_unbound_panics(plane, cid, src, err_kind):
    exp_rc, _ = sem._cpython(src)
    assert exp_rc != 0
    got_rc, got_out = sem._plane(plane)(src)
    assert got_rc == 1, f"{cid} [{plane}]: expected panic rc=1, got rc={got_rc} out={got_out!r}"
    assert err_kind in got_out, f"{cid} [{plane}]: expected {err_kind} in {got_out!r}"


# ---------------------------------------------------------------------------
# 5. IR interpreter tests
# ---------------------------------------------------------------------------

IR_INTERP_CASES = [
    (
        "call_once",
        """\
def f() -> int:
    print("f")
    return 1

a = b = f()
print(a, b)
""",
    ),
    (
        "list_dict_empty_alias",
        """\
a = b = [1]
a.append(2)
print(a, b)
c = d = {"k": 1}
c["j"] = 2
print(c, d)
e = g = []
e.append(3)
print(e, g)
""",
    ),
    (
        "subscript_order",
        """\
def idx() -> int:
    print("idx")
    return 0

def val() -> int:
    print("val")
    return 7

xs = [0, 0]
a = 0
xs[idx()] = a = val()
print(xs, a)
""",
    ),
    (
        "tuple_chain_and_selfref",
        """\
def mk_pair() -> list:
    print("mk")
    return [1, 2]

a, b = c = mk_pair()
c.append(3)
print(a, b, c)
x = 1
x = y = x + 1
print(x, y)
""",
    ),
]


@pytest.mark.parametrize("cid,src", IR_INTERP_CASES, ids=[c[0] for c in IR_INTERP_CASES])
def test_ir_interpreter_multi_assign_matches_cpython(cid, src):
    exp_rc, exp_out = sem._cpython(src)
    assert exp_rc == 0
    assert _ir_interp_run(src) == exp_out


def test_ir_interpreter_record_alias():
    src = """\
class Rec:
    x: int
    y: int

a = b = Rec(1, 2)
a.x = 9
print(a.x, b.x, a.y, b.y)
"""
    assert _ir_interp_run(src) == "9 9 2 2\n"


# ---------------------------------------------------------------------------
# 6. Structural IR invariants: no in-loop allocas + py/selfhost .ll parity
# ---------------------------------------------------------------------------

LOOP_ALLOCA_SRC = """\
def work(n: int, s: str) -> int:
    i: int = 0
    total: int = 0
    while i < n:
        a = b = i + 1
        p: str = ""
        q: str = ""
        p = q = s + "x"
        total += a + b + len(p) + len(q)
        i += 1
    return total

print(work(5, "hi"))
"""


@pytest.mark.parametrize("plane", PLANES)
def test_multi_assign_no_in_loop_allocas(plane):
    ll = _compile_ll(LOOP_ALLOCA_SRC, plane)
    bad = _non_entry_allocas(ll, "work")
    assert bad == [], f"[{plane}] found in-loop allocas in work: {bad}"


def test_multi_assign_ll_parity_python_vs_selfhosted():
    """Both real llvmlite and selfhost/llvmlite.si quote `multi_rhs N`
    identically and produce matching user IR."""
    py_ll = _compile_ll(LOOP_ALLOCA_SRC, "python")
    sh_ll = _compile_ll(LOOP_ALLOCA_SRC, "selfhosted")
    assert '"multi_rhs 1"' in py_ll
    assert '"multi_rhs 1"' in sh_ll
    # Mask target header lines (same convention as reference/diff_harness.py)
    def norm(text):
        return "\n".join(
            ln for ln in text.splitlines()
            if not ln.startswith(("target ", "; ModuleID"))
        )
    assert norm(py_ll) == norm(sh_ll)


# ---------------------------------------------------------------------------
# 7. Real AddressSanitizer verification (loops, rawstr, char-pool, aliasing)
# ---------------------------------------------------------------------------

ASAN_MULTI_ASSIGN_SRC = """\
class Rec:
    x: int
    s: str

def run_str_loop(n: int, base: str) -> int:
    total: int = 0
    i: int = 0
    d: dict[str, str] = {"k": "seed"}
    while i < n:
        a: str = ""
        b: str = ""
        a = b = base + "!"
        a += "?"
        c: str = ""
        e: str = ""
        c = e = base[0]
        c += "+"
        a = e = a
        p: str = ""
        q: str = ""
        p = q = d["k"]
        p += "."
        d["k"] = q = d["k"]
        total += len(a) + len(b) + len(c) + len(e) + len(p) + len(q)
        i += 1
    return total

def run_containers() -> int:
    xs = ys = [1, 2]
    xs.append(3)
    d1 = d2 = {"a": 10}
    d1["b"] = 20
    r1 = r2 = Rec(1, "hi")
    r1.x = 5
    r1.s = "ok"
    toks: list[Rec] = [Rec(7, "t0"), Rec(8, "t1")]
    t1 = t2 = toks[0]
    t1.x = 99
    return len(ys) + d2["b"] + r2.x + len(r2.s) + t2.x

print(run_str_loop(100, "hello"), run_containers())
"""


@pytest.mark.parametrize("plane", PLANES)
def test_multi_assign_real_asan_clean(plane):
    assert asan_run.control() == "heap-buffer-overflow", (
        "ASan control failed — sanitizer is not instrumenting IR"
    )
    ll = _compile_ll(ASAN_MULTI_ASSIGN_SRC, plane)
    exp_rc, exp_out = sem._interp(ASAN_MULTI_ASSIGN_SRC)
    assert exp_rc == 0
    with tempfile.TemporaryDirectory() as td:
        binary = asan_run.build(ll, td)
        res = asan_run.run(binary)
    assert res.kind is None, f"[{plane}] ASan report: {res.summary}\n{res.stderr}"
    assert res.returncode == 0
    assert res.stdout.decode("utf-8") == exp_out
