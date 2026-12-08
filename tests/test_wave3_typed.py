"""Wave 3 typed converter soundness tests.

Pins five pure converter soundness fixes in silu/typed_codegen.py across
CPython (or silu interpret for Silu-only record/strbuf constructs),
pybuild (`silu build`), and self-hosted `siluc1`:

  1. `_to_i1_cond`: F64 uses `fcmp une` (NaN is truthy), BUF / RAWCHAR_VIEW /
     RAWLIST_KINDS (null-checked) / RAWDICT_KINDS (null-checked) /
     `_is_inst` (null-checked) / `func:` truthiness.
  2. `_emit_isinstance`: multi-type tuple static checks for all 6 typed kinds
     plus record classes; loud compile-time refusal for unknown type names
     or non-name tuple elements (mirrored in Rust oracle).
  3. Augmented assignment on `RAWSTR`: `s *= n` works (owned, borrowed, loop,
     pooled single-char, dynamic count; verified memory-safe under real ASan);
     unsupported `s -= ...` / `s /= ...` loudly refused at compile time.
  4. `if_expr`: mixed-kind arms (including F64 + I64/str/None) box to `OBJ`
     instead of forcing F64 coercion.
  5. `_convert_obj_number`: boxed `int(INT64_MAX)` / `int(INT64_MIN)` skips
     `_float_to_int_checked` on non-float numeric tags, while still panicking
     on boxed float NaN / out-of-range overflow.
"""

import json
import os
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "tests"))
sys.path.insert(0, os.path.join(REPO, "reference"))

import asan_run  # noqa: E402
import diff_harness as dh  # noqa: E402
from silu import typed_codegen  # noqa: E402
from silu.importer import parse_with_imports  # noqa: E402
from silu.ir_generator import SiluIRGenerator  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

SILUC1 = os.path.join(REPO, "siluc1")
SILU_CONV = os.path.join(
    REPO, "reference", "rust", "target", "debug", "silu-conv"
)

PLANES = ["python", "selfhosted"]


def _interpret_run(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, "-m", "silu", "interpret", path],
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=60,
        )
        return r.returncode, r.stdout


def _compile_ll(src: str, plane: str) -> str:
    if plane == "python":
        tree = parse_with_imports(src)
        ir_json = json.dumps(SiluIRGenerator().visit(tree))
        return typed_codegen.TypedCodegen().convert(ir_json)
    sem._ensure_siluc1()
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


# ---------------------------------------------------------------------------
# 1. _to_i1_cond: typed truthiness (CPython-matching cases)
# ---------------------------------------------------------------------------

TRUTHY_CPYTHON_CASES = [
    (
        "f64_nan_and_specials",
        """\
def check(x: float) -> int:
    a = 1 if x else 0
    b = 1 if (not x) else 0
    c = 0
    if x:
        c = 1
    d = 1 if (x and 1) else 0
    return a * 1000 + b * 100 + c * 10 + d

nan: float = float("nan")
z: float = 0.0
nz: float = -0.0
inf: float = float("inf")
ninf: float = float("-inf")
v: float = 1.5
print(check(nan), check(z), check(nz), check(inf), check(ninf), check(v))
""",
    ),
    (
        "rawchar_view_truthy",
        """\
def check_char(s: str) -> None:
    if s[0]:
        print("t0")
    else:
        print("f0")
    print(not s[0])
    if s[1]:
        print("t1")

check_char("a\\u00e9")
""",
    ),
    (
        "rawlist_empty_nonempty_none",
        """\
def check_i(xs: list[int]) -> int:
    a = 1 if xs else 0
    b = 0 if (not xs) else 1
    return a * 10 + b

def check_f(xs: list[float]) -> int:
    return 1 if xs else 0

def check_s(xs: list[str]) -> int:
    return 1 if xs else 0

li_empty: list[int] = []
li_full: list[int] = [0]
li_none: list[int] = None
lf_empty: list[float] = []
lf_full: list[float] = [0.0]
lf_none: list[float] = None
ls_empty: list[str] = []
ls_full: list[str] = [""]
ls_none: list[str] = None
print(check_i(li_empty), check_i(li_full), check_i(li_none))
print(check_f(lf_empty), check_f(lf_full), check_f(lf_none))
print(check_s(ls_empty), check_s(ls_full), check_s(ls_none))
if li_none:
    print("bad")
else:
    print("ok_none")
if li_full:
    print("ok_full")
""",
    ),
    (
        "rawdict_empty_nonempty_none_and_delete",
        """\
def check_si(d: dict[str, int]) -> int:
    a = 1 if d else 0
    b = 0 if (not d) else 1
    return a * 10 + b

def check_ii(d: dict[int, int]) -> int:
    return 1 if d else 0

def check_ss(d: dict[str, str]) -> int:
    return 1 if d else 0

dsi_e: dict[str, int] = {}
dsi_f: dict[str, int] = {"a": 0}
dsi_n: dict[str, int] = None
dii_e: dict[int, int] = {}
dii_f: dict[int, int] = {0: 0}
dii_n: dict[int, int] = None
dss_e: dict[str, str] = {}
dss_f: dict[str, str] = {"k": ""}
dss_n: dict[str, str] = None
print(check_si(dsi_e), check_si(dsi_f), check_si(dsi_n))
print(check_ii(dii_e), check_ii(dii_f), check_ii(dii_n))
print(check_ss(dss_e), check_ss(dss_f), check_ss(dss_n))
del dsi_f["a"]
print(check_si(dsi_f))
if dsi_n:
    print("bad")
else:
    print("ok_none")
""",
    ),
    (
        "func_ref_truthy",
        """\
def helper(n: int) -> int:
    return n + 1

if helper:
    print("fn_true")
else:
    print("fn_false")
print(not helper)
""",
    ),
]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src", TRUTHY_CPYTHON_CASES, ids=[c[0] for c in TRUTHY_CPYTHON_CASES])
def test_truthiness_matches_cpython(plane, cid, src):
    py_rc, py_out = sem._cpython(src)
    assert py_rc == 0
    rc, out = sem._plane(plane)(src)
    assert rc == 0, f"{plane} failed on {cid}: {out}"
    assert out == py_out


# Silu-only constructs (record classes & strbuf): compare against silu interpret
SILU_ONLY_CASES = [
    (
        "inst_truthy_none_and_nonnull",
        """\
class Node:
    val: int

def check_node(p: Node) -> int:
    a = 1 if p else 0
    b = 0 if (not p) else 1
    return a * 10 + b

p0: Node = None
p1: Node = Node(0)
p2: Node = Node(7)
print(check_node(p0), check_node(p1), check_node(p2))
if p0:
    print("bad")
else:
    print("null_false")
if p1:
    print("zero_field_true")
""",
    ),
    (
        "isinstance_record_multi_tuple",
        """\
class Alpha:
    x: int

class Beta:
    y: int

def test_rec(a: Alpha, b: Beta) -> None:
    print(isinstance(a, (Alpha, int)))
    print(isinstance(a, (Beta, Alpha)))
    print(isinstance(a, (Beta, int)))
    print(isinstance(b, (Alpha, Beta)))
    print(isinstance(b, (Alpha, str)))

test_rec(Alpha(1), Beta(2))
""",
    ),
]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src", SILU_ONLY_CASES, ids=[c[0] for c in SILU_ONLY_CASES])
def test_silu_only_matches_interpreter(plane, cid, src):
    irc, iout = _interpret_run(src)
    assert irc == 0, f"interpret failed on {cid}: {iout}"
    rc, out = sem._plane(plane)(src)
    assert rc == 0, f"{plane} failed on {cid}: {out}"
    assert out == iout


STRBUF_TRUTHY_SRC = """\
def check_buf(b: strbuf) -> int:
    a = 1 if b else 0
    b2 = 0 if (not b) else 1
    return a * 10 + b2

buf: strbuf = strbuf()
print(check_buf(buf))
buf.push("hi")
print(check_buf(buf))
"""


@pytest.mark.parametrize("plane", PLANES)
def test_strbuf_truthiness(plane):
    rc, out = sem._plane(plane)(STRBUF_TRUTHY_SRC)
    assert rc == 0, f"{plane} failed on strbuf_truthy: {out}"
    assert out == "0\n11\n"


# ---------------------------------------------------------------------------
# 2. _emit_isinstance: multi-type tuple static checks & invalid-type refusals
# ---------------------------------------------------------------------------

ISINSTANCE_MULTI_SRC = """\
def check_all(
    n: int,
    fl: float,
    bo: bool,
    s: str,
    xs: list[int],
    d: dict[str, int],
) -> None:
    print(isinstance(n, (int, str)), isinstance(n, (str, float)), isinstance(n, (bool, str)), isinstance(n, (int, float)))
    print(isinstance(bo, (bool, str)), isinstance(bo, (int, str)), isinstance(bo, (float, str)))
    print(isinstance(fl, (int, float)), isinstance(fl, (float, str)), isinstance(fl, (int, str)))
    print(isinstance(s, (str, int)), isinstance(s, (int, float)))
    print(isinstance(s[0], (str, int)), isinstance(s[0], (int, float)))
    print(isinstance(xs, (list, tuple)), isinstance(xs, (dict, str)))
    print(isinstance(d, (dict, list)), isinstance(d, (list, str)))

li: list[int] = [1, 2]
di: dict[str, int] = {"a": 1}
check_all(7, 1.5, True, "abc", li, di)
print(isinstance(42, (int, str)), isinstance(1.25, (int, float)), isinstance(False, (int, str)))
"""


@pytest.mark.parametrize("plane", PLANES)
def test_isinstance_multi_type_tuples(plane):
    py_rc, py_out = sem._cpython(ISINSTANCE_MULTI_SRC)
    assert py_rc == 0
    rc, out = sem._plane(plane)(ISINSTANCE_MULTI_SRC)
    assert rc == 0, f"{plane} failed: {out}"
    assert out == py_out


ISINSTANCE_REFUSALS = [
    ("unknown_second_in_tuple", "print(isinstance(1, (int, NoSuchType)))\n"),
    ("unknown_first_in_tuple", "x = 1\nprint(isinstance(x, (NoSuchType, str)))\n"),
    ("non_name_element_in_tuple", "print(isinstance(1, (int, 123)))\n"),
    ("boxed_non_name_in_tuple", "def f(x):\n    return isinstance(x, (int, 1 + 2))\nprint(f(1))\n"),
]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src", ISINSTANCE_REFUSALS, ids=[c[0] for c in ISINSTANCE_REFUSALS])
def test_isinstance_invalid_types_refused(plane, cid, src):
    rc, msg = sem._plane(plane)(src)
    assert rc is None, f"{plane} should refuse {cid} at compile time, got rc={rc} out={msg!r}"


@pytest.mark.parametrize("cid,src", ISINSTANCE_REFUSALS, ids=[c[0] for c in ISINSTANCE_REFUSALS])
def test_isinstance_invalid_types_refused_by_rust_oracle(cid, src):
    assert dh._ensure_planes({"rustconv"}, dh.CORPUS_LL)
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run(
            [SILU_CONV, path],
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=120,
        )
        assert r.returncode != 0, f"rust oracle should refuse {cid}"


# ---------------------------------------------------------------------------
# 3. RAWSTR augmented assignment: s *= n (including ASan) & s -= "b" refusal
# ---------------------------------------------------------------------------

STR_MUL_AUG_SRC = """\
def id_dyn(x):
    return x

def repeat_param(s: str, n: int) -> str:
    s *= n
    return s

def repeat_in_loop() -> str:
    s: str = "x"
    for i in range(4):
        s *= 2
    return s

def repeat_pooled(src: str) -> str:
    c: str = src[0]
    c *= 4
    return c

g: str = "ab"
g *= 3
print(g)
g *= 0
print(len(g), g == "")
h: str = "hi"
h *= -2
print(len(h), h == "")
orig: str = "xy"
print(repeat_param(orig, 3), orig)
print(repeat_in_loop())
print(repeat_pooled("z!"))
d: str = "na"
d *= id_dyn(3)
print(d)
"""


@pytest.mark.parametrize("plane", PLANES)
def test_rawstr_mul_aug_matches_cpython(plane):
    py_rc, py_out = sem._cpython(STR_MUL_AUG_SRC)
    assert py_rc == 0
    rc, out = sem._plane(plane)(STR_MUL_AUG_SRC)
    assert rc == 0, f"{plane} failed: {out}"
    assert out == py_out


@pytest.mark.parametrize("plane", PLANES)
def test_rawstr_mul_aug_asan_clean(plane):
    assert asan_run.control() == "heap-buffer-overflow"
    ll_text = _compile_ll(STR_MUL_AUG_SRC, plane)
    py_rc, py_out = sem._cpython(STR_MUL_AUG_SRC)
    assert py_rc == 0
    with tempfile.TemporaryDirectory() as td:
        bin_ = asan_run.build(ll_text, td)
        res = asan_run.run(bin_)
        assert res.kind is None, f"ASan report ({plane}): {res.kind} {res.summary}\n{res.stderr}"
        assert res.returncode == 0, res.stderr
        assert res.stdout.decode("utf-8") == py_out


STR_BAD_AUG_REFUSALS = [
    ("str_sub_str_lit", 's: str = "a"\ns -= "b"\nprint(s)\n'),
    ("str_sub_str_var", 's: str = "a"\nt: str = "b"\ns -= t\nprint(s)\n'),
    ("str_sub_int", 's: str = "a"\ns -= 1\nprint(s)\n'),
    ("str_truediv_str", 's: str = "a"\ns /= "b"\nprint(s)\n'),
    ("str_floordiv_int", 's: str = "a"\ns //= 2\nprint(s)\n'),
]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("cid,src", STR_BAD_AUG_REFUSALS, ids=[c[0] for c in STR_BAD_AUG_REFUSALS])
def test_rawstr_bad_aug_assign_refused(plane, cid, src):
    rc, msg = sem._plane(plane)(src)
    assert rc is None, f"{plane} should refuse {cid}, got rc={rc} out={msg!r}"


# ---------------------------------------------------------------------------
# 4. if_expr: no spurious F64 coercion across mixed kinds
# ---------------------------------------------------------------------------

IF_EXPR_MIXED_SRC = """\
def pick_num(flag: bool):
    return 1 if flag else 2.5

def pick_str(flag: bool):
    return 1.5 if flag else "abc"

def pick_none(flag: bool):
    return 1.5 if flag else None

def pick_typed_str(flag: bool, s: str):
    return 1.5 if flag else s

a = 1 if True else 2.5
print(a, isinstance(a, int), isinstance(a, float))
b = 1 if False else 2.5
print(b, isinstance(b, int), isinstance(b, float))
print(1.5 if False else "abc")
print(1.5 if False else None)
s: str = "abc"
print(1.5 if True else s)
print(1.5 if False else s)
r1 = pick_num(True)
r2 = pick_num(False)
print(r1, isinstance(r1, int), r2, isinstance(r2, float))
print(pick_str(True), pick_str(False))
print(pick_none(True), pick_none(False))
print(pick_typed_str(True, s), pick_typed_str(False, s))
"""


@pytest.mark.parametrize("plane", PLANES)
def test_if_expr_mixed_float_matches_cpython(plane):
    py_rc, py_out = sem._cpython(IF_EXPR_MIXED_SRC)
    assert py_rc == 0
    rc, out = sem._plane(plane)(IF_EXPR_MIXED_SRC)
    assert rc == 0, f"{plane} failed: {out}"
    assert out == py_out


# ---------------------------------------------------------------------------
# 5. _convert_obj_number: boxed int(INT64_MAX) without float rounding overflow
# ---------------------------------------------------------------------------

BOXED_INT_BOUNDARY_SRC = """\
def id_dyn(x):
    return x

imax = (1 << 62) + ((1 << 62) - 1)
imin = -imax - 1
print(int(id_dyn(imax)))
print(int(id_dyn(imax - 1)))
print(int(id_dyn(imin)))
print(int(id_dyn(3.9)))
print(int(id_dyn(-3.9)))
print(int(id_dyn(True)))
print(int(id_dyn(False)))
print(int(id_dyn("9223372036854775807")))
"""


@pytest.mark.parametrize("plane", PLANES)
def test_boxed_int_i64_boundaries_match_cpython(plane):
    py_rc, py_out = sem._cpython(BOXED_INT_BOUNDARY_SRC)
    assert py_rc == 0
    rc, out = sem._plane(plane)(BOXED_INT_BOUNDARY_SRC)
    assert rc == 0, f"{plane} failed: {out}"
    assert out == py_out


BOXED_INT_FLOAT_PANICS = [
    (
        "boxed_int_nan_panics",
        'def id_dyn(x):\n    return x\nprint(int(id_dyn(float("nan"))))\n',
        "ValueError",
    ),
    (
        "boxed_int_overflow_panics",
        "def id_dyn(x):\n    return x\nprint(int(id_dyn(1e30)))\n",
        "OverflowError",
    ),
]


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize(
    "cid,src,expected_err",
    BOXED_INT_FLOAT_PANICS,
    ids=[c[0] for c in BOXED_INT_FLOAT_PANICS],
)
def test_boxed_int_bad_float_still_panics(plane, cid, src, expected_err):
    rc, out = sem._plane(plane)(src)
    assert rc is not None and rc != 0, f"{plane} should panic on {cid}, got rc={rc} out={out!r}"
    assert expected_err in out, f"{plane} expected {expected_err} in {out!r}"
