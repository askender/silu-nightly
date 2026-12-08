"""Wave 4 dual-implementation small fixes gate.

Covers two changes mirrored byte-for-byte across Python (pybuild / pyll),
self-hosted (siluc1), and the Rust oracle (silu-conv):

  1. Negative-base guard on the `** 0.5` `llvm.sqrt.f64` fast path:
     - `base >= 0.0` and `nan` stay on the hot `llvm.sqrt.f64` path
     - `base < 0.0` routes to `float_pow_checked(base, 0.5)`: finite negative
       bases panic loudly (`ValueError: negative number cannot be raised to a
       fractional power`), while `(-inf) ** 0.5` returns `+inf` like CPython.
     - `SILU_CHECKS=0` preserves the direct `llvm.sqrt.f64` emission.

  2. Key-before-value evaluation order for typed dict literals `{k(): v()}`
     (variable assignment, class field dict, Json dict) and
     `d.setdefault(k(), v())` across all rawdict kinds, verified memory-safe
     under real AddressSanitizer.
"""

import json
import os
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILUC1 = os.path.join(REPO, "siluc1")
SILU_CONV = os.path.join(
    REPO, "reference", "rust", "target", "debug", "silu-conv"
)

sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, REPO)

import asan_run  # noqa: E402
from silu import typed_codegen  # noqa: E402
from silu.importer import parse_with_imports  # noqa: E402
from silu.ir_generator import SiluIRGenerator  # noqa: E402

ALL_PLANES = ["python", "selfhosted", "rust"]
NATIVE_PLANES = ["python", "selfhosted"]


def _ensure_siluc1():
    import selfhost_build

    selfhost_build.ensure_siluc()


_RUST_READY = False


def _ensure_rust():
    global _RUST_READY
    if not _RUST_READY:
        env = dict(os.environ)
        env["PATH"] = (
            os.path.expanduser("~/.cargo/bin")
            + os.pathsep
            + env.get("PATH", "")
        )
        subprocess.run(
            ["cargo", "build", "-q"],
            cwd=os.path.join(REPO, "reference", "rust"),
            env=env,
            check=True,
            capture_output=True,
        )
        _RUST_READY = True


def _cpython(src: str):
    r = subprocess.run(
        [sys.executable, "-c", src],
        capture_output=True,
        text=True,
        timeout=30,
    )
    return r.returncode, r.stdout, r.stderr


def _interp(src: str):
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
    return r.returncode, r.stdout, r.stderr


def _compile_ll(src: str, plane: str) -> str:
    if plane == "python":
        tree = parse_with_imports(src)
        ir_json = json.dumps(SiluIRGenerator().visit(tree))
        return typed_codegen.TypedCodegen().convert(ir_json)
    if plane == "selfhosted":
        _ensure_siluc1()
        r = subprocess.run(
            [SILUC1],
            input=src,
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=600,
        )
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout
    if plane == "rust":
        _ensure_rust()
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "p.si")
            with open(path, "w", encoding="utf-8") as h:
                h.write(src)
            r = subprocess.run(
                [SILU_CONV, path],
                capture_output=True,
                text=True,
                cwd=REPO,
                timeout=600,
            )
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout
    raise ValueError(f"unknown plane: {plane}")


def _run_ll(ll_text: str):
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "p.ll")
        bin_ = os.path.join(td, "p")
        with open(ll, "w", encoding="utf-8") as h:
            h.write(ll_text)
        c = subprocess.run(
            ["clang", "-O1", ll, "-lm", "-o", bin_],
            capture_output=True,
            text=True,
            timeout=300,
        )
        assert c.returncode == 0, "clang: " + c.stderr
        r = subprocess.run(
            [bin_], capture_output=True, text=True, timeout=60
        )
        return r.returncode, r.stdout, r.stdout + r.stderr


def _run_plane(src: str, plane: str):
    if plane == "python":
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "p.si")
            bin_ = os.path.join(td, "p")
            with open(path, "w", encoding="utf-8") as h:
                h.write(src)
            r = subprocess.run(
                [sys.executable, "-m", "silu", "build", path, "-o", bin_],
                capture_output=True,
                text=True,
                cwd=REPO,
                timeout=300,
            )
            assert r.returncode == 0, r.stderr + r.stdout
            run = subprocess.run(
                [bin_], capture_output=True, text=True, timeout=60
            )
            return run.returncode, run.stdout, run.stdout + run.stderr
    return _run_ll(_compile_ll(src, plane))


# ---------------------------------------------------------------------------
# 1. `** 0.5` negative-base guard on `llvm.sqrt.f64` fast path
# ---------------------------------------------------------------------------

SQRT_MATCH_CPYTHON = [
    (
        "sqrt_constants_and_specials",
        """\
print(0.0 ** 0.5)
print(4.0 ** 0.5)
a: float = float("nan")
print(a ** 0.5)
b: float = float("-inf")
print(b ** 0.5)
c: float = float("inf")
print(c ** 0.5)
""",
    ),
    (
        "sqrt_in_function_and_int_base",
        """\
def root(x: float) -> float:
    return x ** 0.5

print(root(0.0))
print(root(4.0))
print(root(float("nan")))
print(root(float("-inf")))
print(root(float("inf")))
n: int = 9
print(n ** 0.5)
print(0 ** 0.5)
""",
    ),
]

SQRT_MUST_PANIC = [
    (
        "neg_const_half",
        """\
print("before")
print((-1.0) ** 0.5)
""",
        "before\n",
        "ValueError: negative number cannot be raised to a fractional power",
    ),
    (
        "neg_var_half",
        """\
x: float = -4.0
print("before")
print(x ** 0.5)
""",
        "before\n",
        "ValueError: negative number cannot be raised to a fractional power",
    ),
    (
        "neg_param_half",
        """\
def root(x: float) -> float:
    return x ** 0.5

print(root(4.0))
print(root(-9.0))
""",
        "2.0\n",
        "ValueError: negative number cannot be raised to a fractional power",
    ),
    (
        "neg_int_half",
        """\
n: int = -4
print("before")
print(n ** 0.5)
""",
        "before\n",
        "ValueError: negative number cannot be raised to a fractional power",
    ),
]


@pytest.mark.parametrize("plane", ALL_PLANES)
@pytest.mark.parametrize(
    "name,src", SQRT_MATCH_CPYTHON, ids=[c[0] for c in SQRT_MATCH_CPYTHON]
)
def test_sqrt_specials_match_cpython(plane, name, src):
    crc, cout, cerr = _cpython(src)
    assert crc == 0, cerr
    rc, out, combined = _run_plane(src, plane)
    assert (rc, out) == (crc, cout), combined


@pytest.mark.parametrize("plane", ALL_PLANES)
@pytest.mark.parametrize(
    "name,src,before,expected_msg",
    SQRT_MUST_PANIC,
    ids=[c[0] for c in SQRT_MUST_PANIC],
)
def test_sqrt_negative_panics(plane, name, src, before, expected_msg):
    rc, out, combined = _run_plane(src, plane)
    assert rc != 0, f"expected panic on {plane}, got rc=0 out={out!r}"
    assert out.startswith(before), combined
    assert expected_msg in combined[len(before):], combined


def test_sqrt_unchecked_keeps_direct_intrinsic():
    src = "x: float = 4.0\nprint(x ** 0.5)\n"
    tree = parse_with_imports(src)
    ir_json = json.dumps(SiluIRGenerator().visit(tree))
    cg = typed_codegen.TypedCodegen()
    cg.checks = False
    ll = cg.convert(ir_json)
    main_idx = ll.index('define i32 @"main"')
    main_ll = ll[main_idx:]
    assert '@"llvm.sqrt.f64"' in main_ll
    assert "sqrt_neg" not in main_ll
    assert '@"float_pow_checked"' not in main_ll


# ---------------------------------------------------------------------------
# 2. Typed dict literal `{k(): v()}` & `d.setdefault(k(), v())` eval order
# ---------------------------------------------------------------------------

DICT_ORDER_MATCH_CPYTHON = [
    (
        "dict_literal_str_int",
        """\
def k(tag: str) -> str:
    print("k:" + tag)
    return tag

def v(n: int) -> int:
    print("v:" + str(n))
    return n

d: dict[str, int] = {k("a"): v(1), k("b"): v(2)}
print(d["a"], d["b"])

def local_case() -> int:
    ld: dict[str, int] = {k("c"): v(3), k("d"): v(4)}
    return ld["c"] + ld["d"]

print(local_case())
""",
    ),
    (
        "dict_literal_str_str",
        """\
def k(tag: str) -> str:
    print("k:" + tag)
    return tag

def v(tag: str) -> str:
    print("v:" + tag)
    return tag

d: dict[str, str] = {k("a"): v("x"), k("b"): v("y")}
print(d["a"], d["b"])

def local_case() -> str:
    ld: dict[str, str] = {k("c"): v("p"), k("d"): v("q")}
    return ld["c"] + ld["d"]

print(local_case())
""",
    ),
    (
        "dict_literal_int_int",
        """\
def k(n: int) -> int:
    print("k:" + str(n))
    return n

def v(n: int) -> int:
    print("v:" + str(n))
    return n

d: dict[int, int] = {k(1): v(10), k(2): v(20)}
print(d[1], d[2])

def local_case() -> int:
    ld: dict[int, int] = {k(3): v(30), k(4): v(40)}
    return ld[3] + ld[4]

print(local_case())
""",
    ),
    (
        "dict_literal_str_float",
        """\
def k(tag: str) -> str:
    print("k:" + tag)
    return tag

def v(x: float) -> float:
    print("v:" + str(x))
    return x

d: dict[str, float] = {k("a"): v(1.5), k("b"): v(2.5)}
print(d["a"], d["b"])

def local_case() -> float:
    ld: dict[str, float] = {k("c"): v(3.5), k("d"): v(4.5)}
    return ld["c"] + ld["d"]

print(local_case())
""",
    ),
    (
        "setdefault_all_rawdict_kinds",
        """\
def ks(tag: str) -> str:
    print("k:" + tag)
    return tag

def ki(n: int) -> int:
    print("k:" + str(n))
    return n

def vi(n: int) -> int:
    print("v:" + str(n))
    return n

def vs(s: str) -> str:
    print("v:" + s)
    return s

def vf(x: float) -> float:
    print("v:" + str(x))
    return x

dsi: dict[str, int] = {"a": 1}
print(dsi.setdefault(ks("a"), vi(10)))
print(dsi.setdefault(ks("b"), vi(20)))
dsi.setdefault(ks("c"), vi(30))
print(dsi["a"], dsi["b"], dsi["c"])

dss: dict[str, str] = {"a": "old"}
print(dss.setdefault(ks("a"), vs("x")))
print(dss.setdefault(ks("b"), vs("y")))
dss.setdefault(ks("a"), vs("ignored"))
dss.setdefault(ks("c"), vs("z"))
print(dss["a"], dss["b"], dss["c"])

dii: dict[int, int] = {1: 100}
print(dii.setdefault(ki(1), vi(11)))
print(dii.setdefault(ki(2), vi(22)))
print(dii[1], dii[2])

dsf: dict[str, float] = {"a": 1.5}
print(dsf.setdefault(ks("a"), vf(9.5)))
print(dsf.setdefault(ks("b"), vf(8.5)))
print(dsf["a"], dsf["b"])

def in_fn() -> int:
    ld: dict[str, int] = {"p": 5}
    a: int = ld.setdefault(ks("p"), vi(50))
    b: int = ld.setdefault(ks("q"), vi(60))
    return a + b

print(in_fn())
""",
    ),
]

CLASS_AND_JSON_DICT_ORDER = [
    (
        "class_field_dict_str_int",
        """\
class C:
    d: dict[str, int]

def k(tag: str) -> str:
    print("k:" + tag)
    return tag

def v(n: int) -> int:
    print("v:" + str(n))
    return n

c: C = C({k("a"): v(1), k("b"): v(2)})
print(c.d["a"], c.d["b"])
""",
    ),
    (
        "class_field_dict_str_str",
        """\
class CS:
    d: dict[str, str]

def k(tag: str) -> str:
    print("k:" + tag)
    return tag

def v(s: str) -> str:
    print("v:" + s)
    return s

c: CS = CS({k("a"): v("alpha"), k("b"): v("beta")})
print(c.d["a"], c.d["b"])
""",
    ),
    (
        "dict_str_json_literal",
        """\
def k(tag: str) -> str:
    print("k:" + tag)
    return tag

def v(n: int) -> int:
    print("v:" + str(n))
    return n

jd: dict[str, Json] = {k("a"): v(1), k("b"): v(2)}
print(json_int(jd["a"]), json_int(jd["b"]))
""",
    ),
]


@pytest.mark.parametrize("plane", ALL_PLANES)
@pytest.mark.parametrize(
    "name,src",
    DICT_ORDER_MATCH_CPYTHON,
    ids=[c[0] for c in DICT_ORDER_MATCH_CPYTHON],
)
def test_dict_eval_order_match_cpython(plane, name, src):
    crc, cout, cerr = _cpython(src)
    assert crc == 0, cerr
    rc, out, combined = _run_plane(src, plane)
    assert (rc, out) == (crc, cout), combined


@pytest.mark.parametrize("plane", NATIVE_PLANES)
@pytest.mark.parametrize(
    "name,src",
    CLASS_AND_JSON_DICT_ORDER,
    ids=[c[0] for c in CLASS_AND_JSON_DICT_ORDER],
)
def test_class_field_and_json_dict_eval_order(plane, name, src):
    irc, iout, ierr = _interp(src)
    assert irc == 0, ierr
    rc, out, combined = _run_plane(src, plane)
    assert (rc, out) == (irc, iout), combined


# ---------------------------------------------------------------------------
# 3. ASan memory-safety check on fresh RAWSTR keys & values
# ---------------------------------------------------------------------------

ASAN_DICT_STR_SRC = """\
def mk_key(prefix: str, n: int) -> str:
    print("mk_k:" + prefix + str(n))
    return prefix + "_" + str(n)

def mk_val(prefix: str, n: int) -> str:
    print("mk_v:" + prefix + str(n))
    return prefix + "=" + str(n)

d: dict[str, str] = {
    mk_key("a", 1): mk_val("v", 10),
    mk_key("b", 2): mk_val("v", 20),
}
print(d["a_1"], d["b_2"])
s1: str = d.setdefault(mk_key("a", 1), mk_val("ign", 1))
s2: str = d.setdefault(mk_key("c", 3), mk_val("v", 30))
d.setdefault(mk_key("a", 1), mk_val("ign", 2))
d.setdefault(mk_key("d", 4), mk_val("v", 40))
s1 = s1 + "!"
s2 = s2 + "?"
print(s1, s2, d["a_1"], d["c_3"], d["d_4"])

def local_fresh() -> str:
    ld: dict[str, str] = {
        mk_key("x", 1) + "_k": mk_val("y", 1) + "_v",
        mk_key("x", 2) + "_k": mk_val("y", 2) + "_v",
    }
    r1: str = ld.setdefault(mk_key("x", 3) + "_k", mk_val("y", 3) + "_v")
    r2: str = ld.setdefault(mk_key("x", 1) + "_k", mk_val("ign", 9))
    return r1 + "|" + r2 + "|" + ld["x_2_k"]

print(local_fresh())
"""


@pytest.mark.parametrize("plane", ALL_PLANES)
def test_dict_str_fresh_keys_and_values_asan(plane):
    assert asan_run.control() == "heap-buffer-overflow"
    crc, cout, cerr = _cpython(ASAN_DICT_STR_SRC)
    assert crc == 0, cerr
    ll = _compile_ll(ASAN_DICT_STR_SRC, plane)
    with tempfile.TemporaryDirectory() as td:
        binary = asan_run.build(ll, td)
        res = asan_run.run(binary)
    assert res.kind is None, f"ASan {res.kind} on {plane}: {res.summary}\n{res.stderr}"
    assert res.returncode == 0, res.stderr
    assert res.stdout.decode("utf-8") == cout
