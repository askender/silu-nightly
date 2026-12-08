"""Wave 4 evaluation-order, cross-type membership, and counting-idiom gate.

Covers the three closely-related semantic fixes in Commit 3:
1. `a in b` / `a not in b` evaluates `a` before `b` (CPython order) and
   handles cross-type membership soundly across `list[int]`, `list[float]`,
   `list[str]`, `dict[int, int]`, `dict[str, int]`, `str`, and dynamic
   containers (including `object`-typed dynamic items).
2. Counting-idiom fusion (`d[k] = d.get(k, default) <op> rhs`) only fires
   on pure operands for numeric value kinds (`int`/`float`) and valid
   arithmetic ops; impure operands and non-numeric/comparison forms fall
   back to normal CPython-order evaluation while pure counting idioms
   (including slice keys) stay on the fused `rawdict_str_entry` fast path.
3. Subscript assignment `obj[idx] = val` evaluates `val`, then `obj`, then
   `idx` (CPython order), preserving `rawstr` temporary ownership safety
   under real AddressSanitizer.

Every expected output is produced by running real CPython at test time.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUST_DIR = os.path.join(REPO, "reference", "rust")
RUST_CONV = os.path.join(RUST_DIR, "target", "debug", "silu-conv")
# silu-conv drives silu-fe (same directory) as a subprocess: both binaries
# are stale when any of their sources is younger
RUST_SOURCES = (
    os.path.join(RUST_DIR, "src", "bin", "silu-conv.rs"),
    os.path.join(RUST_DIR, "src", "main.rs"),
    os.path.join(RUST_DIR, "Cargo.toml"),
)
RUST_BINARIES = (
    RUST_CONV,
    os.path.join(RUST_DIR, "target", "debug", "silu-fe"),
)

sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "tests"))
sys.path.insert(0, os.path.join(REPO, "reference"))

import asan_run  # noqa: E402
import diff_harness as dh  # noqa: E402
from tests import asan_programs as ap  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

_RUST_READY = False


def _ensure_rust_conv():
    """The `silu-conv` path, after a rebuild when a binary is older than
    the Rust sources (a stale oracle must never be measured). Skips the
    test when a rebuild is needed and cargo is not available."""
    global _RUST_READY
    if not _RUST_READY:
        need = any(
            not os.path.exists(binary)
            or os.path.getmtime(binary) < os.path.getmtime(source)
            for binary in RUST_BINARIES
            for source in RUST_SOURCES if os.path.exists(source)
        )
        if need:
            cargo = shutil.which("cargo")
            if cargo is None:
                cand = os.path.expanduser("~/.cargo/bin/cargo")
                cargo = cand if os.path.exists(cand) else None
            if cargo is None:
                pytest.skip("cargo not available to build silu-conv")
            r = subprocess.run(
                [cargo, "build", "--manifest-path",
                 os.path.join(RUST_DIR, "Cargo.toml")],
                capture_output=True, text=True, cwd=REPO, timeout=1800,
            )
            assert r.returncode == 0, f"cargo build failed:\n{r.stderr}"
        _RUST_READY = True
    return RUST_CONV


def _cpython(src: str):
    r = subprocess.run(
        [sys.executable, "-c", src], capture_output=True, text=True, timeout=60
    )
    return r.returncode, r.stdout, r.stderr


def _rust_ll(src: str):
    conv = _ensure_rust_conv()
    with tempfile.TemporaryDirectory() as td:
        si = os.path.join(td, "p.si")
        with open(si, "w") as h:
            h.write(src)
        r = subprocess.run(
            [conv, si], capture_output=True, text=True, cwd=REPO, timeout=180
        )
        if r.returncode != 0:
            return None, (r.stderr + r.stdout).strip().split("\n")[-1]
        return r.stdout, ""


def _rust_and_run(src: str):
    ll_text, err = _rust_ll(src)
    if ll_text is None:
        return None, err
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "p.ll")
        bin_ = os.path.join(td, "p")
        with open(ll, "w") as h:
            h.write(ll_text)
        c = subprocess.run(
            ["clang", "-O1", ll, "-lm", "-o", bin_],
            capture_output=True, text=True, timeout=300,
        )
        if c.returncode != 0:
            return None, "clang: " + c.stderr.strip().split("\n")[-1]
        r = subprocess.run([bin_], capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout


def _run_plane(plane: str, src: str):
    if plane == "pybuild":
        return sem._build_and_run(src)
    if plane == "siluc1":
        return sem._selfhosted_and_run(src)
    if plane == "rust":
        return _rust_and_run(src)
    raise ValueError(f"unknown plane {plane!r}")


def _extract_main_body(ll_text: str) -> str:
    m = re.search(r"define i32 @\"?main\"?\([^)]*\)[^{]*\{(.*?)\n\}", ll_text, re.S)
    assert m is not None, "no @main definition in module"
    return m.group(1)


# =========================================================================
# 1. `left() in right()` / `left() not in right()` evaluation order
# =========================================================================

MEMBERSHIP_ORDER_ALL_PLANES = {
    "dyn_list": """\
def left():
    print("L")
    return 2

def right():
    print("R")
    return [1, 2, 3]

print(left() in right())
print(left() not in right())
""",
    "dyn_dict": """\
def left():
    print("L")
    return "b"

def right():
    print("R")
    return {"b": 2}

print(left() in right())
print(left() not in right())
""",
    "str": """\
def left() -> str:
    print("L")
    return "b"

def right() -> str:
    print("R")
    return "abc"

print(left() in right())
print(left() not in right())
""",
    "list_int_name": """\
def left() -> int:
    print("L")
    return 2

xs: list[int] = [1, 2, 3]
print(left() in xs)
print(left() not in xs)
""",
    "list_str_name": """\
def left() -> str:
    print("L")
    return "b"

xs: list[str] = ["a", "b"]
print(left() in xs)
print(left() not in xs)
""",
    "list_float_name": """\
def left() -> float:
    print("L")
    return 2.0

xs: list[float] = [1.0, 2.0]
print(left() in xs)
print(left() not in xs)
""",
    "dict_si_name": """\
def left() -> str:
    print("L")
    return "b"

xs: dict[str, int] = {"b": 2}
print(left() in xs)
print(left() not in xs)
""",
    "dict_ii_name": """\
def left() -> int:
    print("L")
    return 2

xs: dict[int, int] = {2: 2}
print(left() in xs)
print(left() not in xs)
""",
}

# Typed containers returned from `right()` or selected by an `if_expr`:
# both operands print side effects so item-before-container is directly
# observable on stdout (pybuild + siluc1; Rust oracle bails on typed
# container returns and main if_expr).
MEMBERSHIP_ORDER_TYPED_RIGHT = {
    "list_int_call": """\
def left() -> int:
    print("L")
    return 2

def right() -> list[int]:
    print("R")
    return xs

xs: list[int] = [1, 2, 3]
print(left() in right())
print(left() not in right())
""",
    "list_str_call": """\
def left() -> str:
    print("L")
    return "b"

def right() -> list[str]:
    print("R")
    return xs

xs: list[str] = ["a", "b"]
print(left() in right())
print(left() not in right())
""",
    "dict_si_call": """\
def left() -> str:
    print("L")
    return "b"

def right() -> dict[str, int]:
    print("R")
    return xs

xs: dict[str, int] = {"b": 2}
print(left() in right())
print(left() not in right())
""",
    "dict_ii_call": """\
def left() -> int:
    print("L")
    return 2

def right() -> dict[int, int]:
    print("R")
    return xs

xs: dict[int, int] = {2: 2}
print(left() in right())
print(left() not in right())
""",
    "list_int_ifexpr": """\
def left() -> int:
    print("L")
    return 2

def pick() -> bool:
    print("R")
    return True

a: list[int] = [1, 2, 3]
b: list[int] = []
print(left() in (a if pick() else b))
print(left() not in (a if pick() else b))
""",
    "list_str_ifexpr": """\
def left() -> str:
    print("L")
    return "b"

def pick() -> bool:
    print("R")
    return True

a: list[str] = ["a", "b"]
b: list[str] = []
print(left() in (a if pick() else b))
print(left() not in (a if pick() else b))
""",
    "dict_si_ifexpr": """\
def left() -> str:
    print("L")
    return "b"

def pick() -> bool:
    print("R")
    return True

a: dict[str, int] = {"b": 2}
b: dict[str, int] = {}
print(left() in (a if pick() else b))
print(left() not in (a if pick() else b))
""",
    "dict_ii_ifexpr": """\
def left() -> int:
    print("L")
    return 2

def pick() -> bool:
    print("R")
    return True

a: dict[int, int] = {2: 2}
b: dict[int, int] = {}
print(left() in (a if pick() else b))
print(left() not in (a if pick() else b))
""",
}


@pytest.mark.parametrize("plane", ["pybuild", "siluc1", "rust"])
@pytest.mark.parametrize("name", sorted(MEMBERSHIP_ORDER_ALL_PLANES))
def test_membership_order_all_planes(plane, name):
    src = MEMBERSHIP_ORDER_ALL_PLANES[name]
    cp_rc, cp_out, cp_err = _cpython(src)
    assert cp_rc == 0, f"CPython failed on {name}: {cp_err}"
    rc, out = _run_plane(plane, src)
    assert rc == 0, f"{plane} failed on {name}: {out}"
    assert out == cp_out, f"{plane} on {name}: got {out!r}, want {cp_out!r}"


@pytest.mark.parametrize("plane", ["pybuild", "siluc1"])
@pytest.mark.parametrize("name", sorted(MEMBERSHIP_ORDER_TYPED_RIGHT))
def test_membership_order_typed_right(plane, name):
    src = MEMBERSHIP_ORDER_TYPED_RIGHT[name]
    cp_rc, cp_out, cp_err = _cpython(src)
    assert cp_rc == 0, f"CPython failed on {name}: {cp_err}"
    rc, out = _run_plane(plane, src)
    assert rc == 0, f"{plane} failed on {name}: {out}"
    assert out == cp_out, f"{plane} on {name}: got {out!r}, want {cp_out!r}"


@pytest.mark.parametrize(
    "name",
    ["list_int_name", "list_str_name", "list_float_name",
     "dict_si_name", "dict_ii_name"],
)
def test_membership_ir_evaluates_item_before_container_load(name):
    """On typed name containers, `call @"left"()` must precede `load @"xs"`
    in main on both `siluc1` and `silu-conv`, with byte-identical IR."""
    src = MEMBERSHIP_ORDER_ALL_PLANES[name]
    conv_ll = ap.selfhosted_ll(src.encode())
    rust_ll, err = _rust_ll(src)
    assert rust_ll is not None, f"rust bailed on {name}: {err}"
    for label, ll in (("siluc1", conv_ll), ("rust", rust_ll)):
        body = _extract_main_body(ll)
        call_pos = body.find('@"left"()')
        load_pos = body.find('load i8*, i8** @"xs"')
        assert call_pos != -1 and load_pos != -1, f"{label} missing call/load"
        assert call_pos < load_pos, (
            f"{label} on {name}: container loaded before left() was called"
        )
    a = dh._canonical_ll(conv_ll.encode())
    b = dh._canonical_ll(rust_ll.encode())
    assert a == b, f"conv vs rust diff on {name}: {dh._locate_diff(a, b)}"


# =========================================================================
# 2. Cross-type membership soundness
# =========================================================================

_ID_DYN = """\
def id_dyn(x: object) -> object:
    return x

"""

CROSS_TYPE_ALL_PLANES = {
    "literal_lists": """\
print(1.5 in [1, 2], 1.0 in [1, 2], 1e30 in [1, 2], "a" in [1, 2], None in [1, 2])
print(1 in ["a", "b"], 1.5 in ["a", "b"], None in ["a", "b"], "a" in ["a", "b"])
print(1.5 not in [1, 2], 1.0 not in [1, 2], 1 not in ["a", "b"])
""",
    "literal_nan_inf": """\
print(float("nan") in [1, 2], float("nan") not in [1, 2])
print(float("inf") in [1, 2], -float("inf") in [1, 2])
""",
    "typed_list_int": """\
xs: list[int] = [1, 2]
print(1.5 in xs, 1.0 in xs, 1e30 in xs, -1e30 in xs, 1e18 in xs, 4503599627370496.5 in xs)
print("a" in xs, None in xs, True in xs, False in xs, 1 in xs, 3 in xs)
print(1.5 not in xs, 1.0 not in xs, "a" not in xs)
n: int = 1
f: float = 1.0
g: float = 1.5
s: str = "a"
print(n in xs, f in xs, g in xs, s in xs)
""",
    "typed_list_int_nan_inf": """\
xs: list[int] = [1, 2]
print(float("nan") in xs, float("inf") in xs, -float("inf") in xs)
""",
    "typed_list_float": """\
ys: list[float] = [1.0, 2.5]
print(1 in ys, True in ys, 1.5 in ys, "a" in ys, None in ys, 2 in ys, 1.0 in ys)
n: int = 1
print(n in ys)
""",
    "typed_list_str": """\
ws: list[str] = ["a", "b"]
print(1 in ws, 1.5 in ws, None in ws, True in ws, "a" in ws, "z" in ws)
print(1 not in ws, "z" not in ws)
s: str = "a"
print(s in ws)
""",
    "typed_dict_ii": """\
d: dict[int, int] = {1: 1, 2: 2}
print(1.5 in d, 1.0 in d, 1e30 in d, -1e30 in d, "a" in d, None in d, True in d, False in d)
print(1 in d, 3 in d, 1.5 not in d, 1.0 not in d)
""",
    "typed_dict_ii_nan": """\
d: dict[int, int] = {1: 1, 2: 2}
print(float("nan") in d, float("inf") in d, -float("inf") in d)
""",
    "typed_dict_si": """\
e: dict[str, int] = {"a": 1}
print(1 in e, 1.5 in e, True in e, None in e, "a" in e, "z" in e)
print(1 not in e, "z" not in e)
""",
    "dyn_items_literal_lists": _ID_DYN + """\
print(id_dyn(1.5) in [1, 2], id_dyn(1.0) in [1, 2])
print(id_dyn("a") in [1, 2], id_dyn(1) in ["a"])
print(id_dyn(None) in [1, 2], id_dyn(None) in ["a"])
print(id_dyn("a") in ["a"], id_dyn(2) in [1, 2])
""",
    "dyn_items_typed_int_list": _ID_DYN + """\
xs: list[int] = [1, 2]
print(id_dyn(1.5) in xs, id_dyn(1.0) in xs, id_dyn(2) in xs, id_dyn(True) in xs)
print(id_dyn("a") in xs, id_dyn(None) in xs, id_dyn("a") not in xs, id_dyn(None) not in xs)
""",
    "dyn_items_typed_float_list": _ID_DYN + """\
ys: list[float] = [1.0, 2.5]
print(id_dyn(1) in ys, id_dyn(2.5) in ys, id_dyn(True) in ys, id_dyn(1.5) in ys)
print(id_dyn("a") in ys, id_dyn(None) in ys, id_dyn(None) not in ys)
""",
    "dyn_items_typed_str_list": _ID_DYN + """\
ws: list[str] = ["a"]
print(id_dyn("a") in ws, id_dyn("z") in ws)
print(id_dyn(1) in ws, id_dyn(None) in ws, id_dyn(1.5) in ws, id_dyn(None) not in ws)
""",
    "dyn_items_typed_int_dict": _ID_DYN + """\
d: dict[int, int] = {1: 1, 2: 2}
print(id_dyn(1.5) in d, id_dyn(1.0) in d, id_dyn(2) in d, id_dyn(True) in d)
print(id_dyn("a") in d, id_dyn(None) in d, id_dyn(None) not in d)
""",
    "dyn_items_typed_str_dict": _ID_DYN + """\
e: dict[str, int] = {"a": 1}
print(id_dyn("a") in e, id_dyn("z") in e)
print(id_dyn(1) in e, id_dyn(None) in e, id_dyn(1.5) in e, id_dyn(None) not in e)
""",
    "dyn_items_in_function": """\
def has(xs: list[int], item: object) -> bool:
    return item in xs

xs: list[int] = [1, 2]
print(has(xs, 1.0), has(xs, 1.5), has(xs, "a"), has(xs, None), has(xs, True))
""",
}


@pytest.mark.parametrize("plane", ["pybuild", "siluc1", "rust"])
@pytest.mark.parametrize("name", sorted(CROSS_TYPE_ALL_PLANES))
def test_cross_type_membership(plane, name):
    src = CROSS_TYPE_ALL_PLANES[name]
    cp_rc, cp_out, cp_err = _cpython(src)
    assert cp_rc == 0, f"CPython failed on {name}: {cp_err}"
    rc, out = _run_plane(plane, src)
    assert rc == 0, f"{plane} failed on {name}: {out}"
    assert out == cp_out, f"{plane} on {name}: got {out!r}, want {cp_out!r}"


@pytest.mark.parametrize("plane", ["pybuild", "siluc1", "rust"])
def test_str_container_keeps_typeerror_on_non_str(plane):
    """`x in s` for a `str` container still rejects non-str needles (static
    compile-time rejection, dynamic TypeError panic at run time)."""
    for bad in ('s: str = "abc"\nprint(1 in s)\n',
                's: str = "abc"\nprint(None in s)\n'):
        rc, _ = _run_plane(plane, bad)
        assert rc is None, f"{plane} should reject static non-str in str"

    dyn = _ID_DYN + 's: str = "abc"\nprint(id_dyn("b") in s)\nprint(id_dyn(1) in s)\n'
    cp_rc, _, _ = _cpython(dyn)
    assert cp_rc != 0
    rc, out = _run_plane(plane, dyn)
    assert rc is not None and rc != 0, f"{plane} should panic on id_dyn(1) in s"
    assert out.startswith("True\n"), f"{plane} stdout before panic: {out!r}"
    assert "TypeError" in out, f"{plane} expected TypeError message, got: {out!r}"


# =========================================================================
# 3. Counting-idiom fusion guard
# =========================================================================

COUNTING_IDIOM_ALL_PLANES = {
    "dict_str_value": """\
d: dict[str, str] = {}
d["a"] = d.get("a", "x") + "y"
print(d["a"])
""",
    "dict_int_cmp_value": """\
d: dict[str, int] = {}
d["a"] = d.get("a", 0) == 0
print(d["a"] == 1)
d["b"] = int(d.get("b", 0) == 0)
print(d["b"])
""",
    "impure_rhs_order": """\
def rhs() -> int:
    print("R")
    return 2

d: dict[str, int] = {"a": 5}
d["a"] = d.get("a", 0) + rhs()
print(d["a"])
""",
    "impure_default_order": """\
def dft() -> int:
    print("F")
    return 7

d: dict[str, int] = {}
d["a"] = d.get("a", dft()) + 1
print(d["a"])
""",
    "pure_int_key_dict": """\
d: dict[int, int] = {1: 6}
d[1] = d.get(1, 0) + 1
d[2] = d.get(2, 0) - 1
d[1] = d.get(1, 0) * 2
print(d[1], d[2])
""",
    "pure_float_dict": """\
d: dict[str, float] = {"a": 1.5}
d["a"] = d.get("a", 0.0) + 2.25
d["a"] = d.get("a", 0.0) * 2.0
d["a"] = d.get("a", 0.0) / 4.0
d["b"] = d.get("b", 0.0) - 1.0
print(d["a"], d["b"])
""",
    "pure_slice_key_fused": """\
s: str = "abcdefgh"
d: dict[str, int] = {}
i = 1
k = 2
d[s[i:i + k]] = d.get(s[i:i + k], 0) + 1
d[s[i:i + k]] = d.get(s[i:i + k], 0) + 1
print(d["bc"], len(d))
""",
    "other_receiver_and_key": """\
d: dict[str, int] = {"a": 5}
e: dict[str, int] = {"a": 100}
e["a"] = d.get("a", 0) + 1
d["b"] = d.get("a", 0) + 1
print(d["a"], e["a"], d["b"])
""",
}

COUNTING_IDIOM_PY_SELFHOST = {
    "gd_gk_dft_rhs_order": """\
def gd() -> dict[str, int]:
    print("D")
    return d

def gk() -> str:
    print("K")
    return "a"

def dft() -> int:
    print("F")
    return 0

def rhs() -> int:
    print("R")
    return 1

d: dict[str, int] = {"a": 5}
gd()[gk()] = gd().get(gk(), dft()) + rhs()
print(d["a"])
""",
    "name_gk_dft_rhs_order": """\
def gk() -> str:
    print("K")
    return "a"

def dft() -> int:
    print("F")
    return 7

def rhs() -> int:
    print("R")
    return 1

d: dict[str, int] = {"a": 5}
d[gk()] = d.get(gk(), dft()) + rhs()
print(d["a"])
e: dict[str, int] = {}
e[gk()] = e.get(gk(), dft()) + rhs()
print(e["a"])
""",
    "pure_int_ops": """\
d: dict[str, int] = {"a": 7}
d["a"] = d.get("a", 1) + 3
d["a"] = d.get("a", 1) - 2
d["a"] = d.get("a", 1) * 3
d["a"] = d.get("a", 1) // 2
d["a"] = d.get("a", 1) % 5
d["a"] = d.get("a", 1) | 8
d["a"] = d.get("a", 1) & 12
d["a"] = d.get("a", 1) ^ 5
d["a"] = d.get("a", 1) << 2
d["a"] = d.get("a", 1) >> 1
print(d["a"])
""",
    "dict_str_value_multi": """\
d: dict[str, str] = {}
d["a"] = d.get("a", "x") + "y"
d["b"] = d.get("b", "p") + d["a"]
t: str = "t"
d["c"] = d.get("c", "") + t
print(d["a"], d["b"], d["c"])
""",
}


@pytest.mark.parametrize("plane", ["pybuild", "siluc1", "rust"])
@pytest.mark.parametrize("name", sorted(COUNTING_IDIOM_ALL_PLANES))
def test_counting_idiom_all_planes(plane, name):
    src = COUNTING_IDIOM_ALL_PLANES[name]
    cp_rc, cp_out, cp_err = _cpython(src)
    assert cp_rc == 0, f"CPython failed on {name}: {cp_err}"
    rc, out = _run_plane(plane, src)
    assert rc == 0, f"{plane} failed on {name}: {out}"
    assert out == cp_out, f"{plane} on {name}: got {out!r}, want {cp_out!r}"


@pytest.mark.parametrize("plane", ["pybuild", "siluc1"])
@pytest.mark.parametrize("name", sorted(COUNTING_IDIOM_PY_SELFHOST))
def test_counting_idiom_py_and_selfhost(plane, name):
    src = COUNTING_IDIOM_PY_SELFHOST[name]
    cp_rc, cp_out, cp_err = _cpython(src)
    assert cp_rc == 0, f"CPython failed on {name}: {cp_err}"
    rc, out = _run_plane(plane, src)
    assert rc == 0, f"{plane} failed on {name}: {out}"
    assert out == cp_out, f"{plane} on {name}: got {out!r}, want {cp_out!r}"


def test_counting_idiom_fusion_ir_pin():
    """Pure counting idioms (including slice keys) stay fused on
    `rawdict_str_entry`; impure and non-numeric forms must NOT fuse."""
    fused_src = COUNTING_IDIOM_ALL_PLANES["pure_slice_key_fused"]
    for ll in (ap.selfhosted_ll(fused_src.encode()), _rust_ll(fused_src)[0]):
        assert ll is not None
        assert '@"rawdict_str_entry"' in _extract_main_body(ll)

    for key in ("impure_rhs_order", "impure_default_order",
                "dict_str_value", "dict_int_cmp_value"):
        src = COUNTING_IDIOM_ALL_PLANES[key]
        body = _extract_main_body(ap.selfhosted_ll(src.encode()))
        assert '@"rawdict_str_entry"' not in body, f"{key} should not fuse"


# =========================================================================
# 4. Subscript assignment evaluation order (`val -> obj -> idx`)
# =========================================================================

def _sub_prog(decl, objret, idxret, idxval, valret, valval, read, obj_call):
    obj_expr = "obj()" if obj_call else "xs"
    obj_def = (
        f'def obj(){objret}:\n    print("O")\n    return xs\n\n'
        if obj_call else ""
    )
    return (
        f"{obj_def}"
        f'def idx(){idxret}:\n    print("I")\n    return {idxval}\n\n'
        f'def val(){valret}:\n    print("V")\n    return {valval}\n\n'
        f"{decl}{obj_expr}[idx()] = val()\nprint({read})\n"
    )


_SUB_SPECS = {
    "dyn_list": ("xs = [1, 2, 3]\n", "", "", "0", "", "9", "xs[0]"),
    "dyn_dict": ('xs = {"a": 1}\n', "", "", '"a"', "", "9", 'xs["a"]'),
    "list_int": ("xs: list[int] = [1, 2, 3]\n", " -> list[int]", " -> int", "0", " -> int", "9", "xs[0]"),
    "list_str": ('xs: list[str] = ["a", "b"]\n', " -> list[str]", " -> int", "0", " -> str", '"z"', "xs[0]"),
    "list_float": ("xs: list[float] = [1.0, 2.0]\n", " -> list[float]", " -> int", "0", " -> float", "9.5", "xs[0]"),
    "dict_si": ('xs: dict[str, int] = {"a": 1}\n', " -> dict[str, int]", " -> str", '"a"', " -> int", "9", 'xs["a"]'),
    "dict_ss": ('xs: dict[str, str] = {"a": "x"}\n', " -> dict[str, str]", " -> str", '"a"', " -> str", '"z"', 'xs["a"]'),
    "dict_ii": ("xs: dict[int, int] = {1: 1}\n", " -> dict[int, int]", " -> int", "1", " -> int", "9", "xs[1]"),
}

SUBSCRIPT_ORDER_CALL_OBJ = {
    k: _sub_prog(*v, obj_call=True) for k, v in _SUB_SPECS.items()
}
SUBSCRIPT_ORDER_NAME = {
    k: _sub_prog(*v, obj_call=False) for k, v in _SUB_SPECS.items()
}


@pytest.mark.parametrize("plane", ["pybuild", "siluc1"])
@pytest.mark.parametrize("name", sorted(SUBSCRIPT_ORDER_CALL_OBJ))
def test_subscript_assign_order_obj_call(plane, name):
    """`obj()[idx()] = val()` prints V, O, I and stores the value."""
    src = SUBSCRIPT_ORDER_CALL_OBJ[name]
    cp_rc, cp_out, cp_err = _cpython(src)
    assert cp_rc == 0, f"CPython failed on {name}: {cp_err}"
    rc, out = _run_plane(plane, src)
    assert rc == 0, f"{plane} failed on {name}: {out}"
    assert out == cp_out, f"{plane} on {name}: got {out!r}, want {cp_out!r}"


@pytest.mark.parametrize("plane", ["pybuild", "siluc1", "rust"])
@pytest.mark.parametrize("name", sorted(SUBSCRIPT_ORDER_NAME))
def test_subscript_assign_order_all_planes(plane, name):
    """`xs[idx()] = val()` prints V then I and stores the value on all
    three compiled planes (including `silu-conv`)."""
    src = SUBSCRIPT_ORDER_NAME[name]
    cp_rc, cp_out, cp_err = _cpython(src)
    assert cp_rc == 0, f"CPython failed on {name}: {cp_err}"
    rc, out = _run_plane(plane, src)
    assert rc == 0, f"{plane} failed on {name}: {out}"
    assert out == cp_out, f"{plane} on {name}: got {out!r}, want {cp_out!r}"


@pytest.mark.parametrize("name", sorted(SUBSCRIPT_ORDER_NAME))
def test_subscript_assign_ir_order_and_parity(name):
    """In main's IR for `xs[idx()] = val()`, `val()` precedes the load of
    `@"xs"`, which precedes `idx()`, and `siluc1` matches `silu-conv`
    byte-for-byte."""
    src = SUBSCRIPT_ORDER_NAME[name]
    conv_ll = ap.selfhosted_ll(src.encode())
    rust_ll, err = _rust_ll(src)
    assert rust_ll is not None, f"rust bailed on {name}: {err}"
    for label, ll in (("siluc1", conv_ll), ("rust", rust_ll)):
        body = _extract_main_body(ll)
        val_pos = body.find('@"val"()')
        idx_pos = body.find('@"idx"()')
        load_m = re.search(r'load (?:i8\*|\{i32, i8\*\}\*), .*@"xs"', body)
        assert val_pos != -1 and idx_pos != -1 and load_m is not None
        assert val_pos < load_m.start() < idx_pos, (
            f"{label} on {name}: expected val < load xs < idx"
        )
    a = dh._canonical_ll(conv_ll.encode())
    b = dh._canonical_ll(rust_ll.encode())
    assert a == b, f"conv vs rust diff on {name}: {dh._locate_diff(a, b)}"


@pytest.mark.parametrize("plane", ["pybuild", "siluc1", "rust"])
def test_subscript_assign_value_before_index_error(plane):
    """Out-of-range assignment evaluates `val()` and `idx()` before
    panicking on bounds."""
    src = """\
xs: list[int] = [1, 2]

def idx() -> int:
    print("I")
    return 9

def val() -> int:
    print("V")
    return 5

xs[idx()] = val()
"""
    cp_rc, cp_out, _ = _cpython(src)
    assert cp_rc != 0
    rc, out = _run_plane(plane, src)
    assert rc is not None and rc != 0
    assert out.startswith(cp_out), f"{plane}: expected prefix {cp_out!r}, got {out!r}"
    assert "IndexError" in out


# =========================================================================
# 5. Byte-for-byte IR parity (`siluc1` vs `silu-conv`)
# =========================================================================

PARITY_PROGRAMS = {
    "order_dyn_list": MEMBERSHIP_ORDER_ALL_PLANES["dyn_list"],
    "order_dyn_dict": MEMBERSHIP_ORDER_ALL_PLANES["dyn_dict"],
    "order_str": MEMBERSHIP_ORDER_ALL_PLANES["str"],
    "xt_literal_lists": CROSS_TYPE_ALL_PLANES["literal_lists"],
    "xt_typed_list_int": CROSS_TYPE_ALL_PLANES["typed_list_int"],
    "xt_typed_list_float": CROSS_TYPE_ALL_PLANES["typed_list_float"],
    "xt_typed_list_str": CROSS_TYPE_ALL_PLANES["typed_list_str"],
    "xt_typed_dict_ii": CROSS_TYPE_ALL_PLANES["typed_dict_ii"],
    "xt_typed_dict_si": CROSS_TYPE_ALL_PLANES["typed_dict_si"],
    "xt_dyn_items_literal": CROSS_TYPE_ALL_PLANES["dyn_items_literal_lists"],
    "xt_dyn_items_int_list": CROSS_TYPE_ALL_PLANES["dyn_items_typed_int_list"],
    "xt_dyn_items_str_list": CROSS_TYPE_ALL_PLANES["dyn_items_typed_str_list"],
    "xt_dyn_items_int_dict": CROSS_TYPE_ALL_PLANES["dyn_items_typed_int_dict"],
    "xt_dyn_items_str_dict": CROSS_TYPE_ALL_PLANES["dyn_items_typed_str_dict"],
    "xt_dyn_in_func": CROSS_TYPE_ALL_PLANES["dyn_items_in_function"],
    "ci_dict_str": COUNTING_IDIOM_ALL_PLANES["dict_str_value"],
    "ci_dict_cmp": COUNTING_IDIOM_ALL_PLANES["dict_int_cmp_value"],
    "ci_impure_rhs": COUNTING_IDIOM_ALL_PLANES["impure_rhs_order"],
    "ci_impure_default": COUNTING_IDIOM_ALL_PLANES["impure_default_order"],
    "ci_pure_slice_key": COUNTING_IDIOM_ALL_PLANES["pure_slice_key_fused"],
}


@pytest.mark.parametrize("name", sorted(PARITY_PROGRAMS))
def test_siluc1_vs_rust_ll_parity(name):
    """Canonical `.ll` from `siluc1` and `silu-conv` must be byte-identical."""
    src = PARITY_PROGRAMS[name]
    conv_ll = ap.selfhosted_ll(src.encode())
    rust_ll, err = _rust_ll(src)
    assert rust_ll is not None, f"rust bailed on {name}: {err}"
    a = dh._canonical_ll(conv_ll.encode())
    b = dh._canonical_ll(rust_ll.encode())
    assert a == b, f"conv vs rust diff on {name}: {dh._locate_diff(a, b)}"


# NOT pinned, on purpose - the parity of a still-fused idiom whose key is
# not a slice, of an int-keyed or float-valued dict, and of the ops beyond
# int + - * // % and float + - * / is a pre-existing divergence of the Rust
# oracle (verified on a pristine build of the tree before this change): the
# Python plane fuses through rawdict_*_entry, the oracle stores through
# get + set or bails on the op. Its answers are right wherever it answers;
# the byte shape is not mirrored outside the corpus (slice keys and
# variable keys: wordcount, knucleotide).


# =========================================================================
# 6. Real ASan on `dict[str, str]` / `list[str]` subscript assignment
#    with temporary strings
# =========================================================================

ASAN_STR_SUBSCRIPT_PROGRAMS = {
    "dict_ss_temporaries": (
        """\
def idx() -> str:
    print("I")
    return "k" + "1"

def val() -> str:
    print("V")
    return "v" + "1"

e: dict[str, str] = {"a": "x"}
t: str = "t1" + "t2"
e[idx()] = val()
e["b"] = e["a"] + "r"
e["c"] = t
e["d"] = "p" + "q"
e["a"] = e["b"]
print(e["k1"], e["b"], e["c"], e["d"], e["a"])
i = 0
while i < 50:
    e[idx()] = val()
    e["c"] = t + "!"
    i += 1
print(e["k1"], len(e["c"]))
""",
        ("pyll", "conv", "rust"),
    ),
    "list_str_temporaries": (
        """\
def val() -> str:
    print("V")
    return "v" + "1"

def idx() -> int:
    print("I")
    return 0

ws: list[str] = ["a"]
t: str = "t1" + "t2"
ws[idx()] = val()
ws[0] = ws[0] + "r"
ws[0] = t
ws[0] = "p" + "q"
print(ws[0])
i = 0
while i < 50:
    ws[idx()] = val()
    ws[0] = ws[0] + "!"
    i += 1
print(len(ws[0]))
""",
        ("pyll", "conv", "rust"),
    ),
    "dict_ss_source_mutated_by_key": (
        """\
log = []

def idx(e: dict[str, str]) -> str:
    e["src"] = "rewritten-" + str(len(log))
    log.append(1)
    return "dst"

e: dict[str, str] = {"src": "original"}
e[idx(e)] = e["src"]
print(e["dst"])
""",
        ("pyll", "conv"),
    ),
}


@pytest.fixture(scope="module")
def _asan_control():
    kind = asan_run.control()
    assert kind == "heap-buffer-overflow", (
        f"ASan control check failed: expected heap-buffer-overflow, got {kind!r}"
    )


@pytest.mark.parametrize(
    "name,plane",
    [(n, p) for n, (_, planes) in sorted(ASAN_STR_SUBSCRIPT_PROGRAMS.items())
     for p in planes],
)
def test_asan_str_subscript_assign_with_temps(_asan_control, name, plane):
    """Real ASan (every `define` carrying `sanitize_address`) over
    `dict[str, str]` and `list[str]` subscript stores with temporary strings."""
    src, _ = ASAN_STR_SUBSCRIPT_PROGRAMS[name]
    cp_rc, cp_out, cp_err = _cpython(src)
    assert cp_rc == 0, f"CPython failed on {name}: {cp_err}"

    if plane == "pyll":
        ll = ap.python_ll(src.encode())
    elif plane == "conv":
        ll = ap.selfhosted_ll(src.encode())
    elif plane == "rust":
        ll, err = _rust_ll(src)
        assert ll is not None, f"rust bailed on {name}: {err}"
    else:
        raise ValueError(plane)

    with tempfile.TemporaryDirectory() as td:
        exe = asan_run.build(ll, td)
        res = asan_run.run(exe)
    assert res.kind is None, f"ASan {res.kind} on {name} ({plane}): {res.summary}\n{res.stderr}"
    assert res.returncode == 0, f"rc={res.returncode} on {name} ({plane}): {res.stderr}"
    assert res.stdout.decode("utf-8", "replace") == cp_out
