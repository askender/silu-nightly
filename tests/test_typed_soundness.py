"""Soundness tests for typed_expr, typed_call, and typed_match fixes.

Every plain-Python program is compared against real CPython on both the
Python compiler plane (`silu build` / `pybuild`) and the self-hosted
native plane (`siluc` / `silu_conv`). Record-class and Json programs use
the reference Silu interpreter (`silu interpret`) as their oracle.
"""

import ast
import json
import os
import subprocess
import sys
import tempfile

import pytest

from silu.ir_generator import SiluIRGenerator

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILUC = os.path.join(REPO, "siluc")
SILU_CONV = os.path.join(REPO, "silu_conv")


def _ensure_selfhost():
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build

    selfhost_build.ensure_siluc()
    selfhost_build.ensure_converter()


def _run_cpython(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.py")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, path],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return r.returncode, r.stdout, r.stderr


def _run_interp(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, "-m", "silu", "interpret", path],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=120,
        )
        return r.returncode, r.stdout, r.stderr


def _run_pybuild(src: str):
    """Returns (rc, stdout, stderr) or (None, '', build_err)."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        bin_ = os.path.join(td, "p")
        with open(path, "w") as h:
            h.write(src)
        c = subprocess.run(
            [sys.executable, "-m", "silu", "build", path, "-o", bin_],
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=300,
        )
        if c.returncode != 0:
            msg = (c.stderr + "\n" + c.stdout).strip().splitlines()[-1]
            return None, "", msg
        r = subprocess.run([bin_], capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout, r.stderr


def _run_siluc(src: str):
    """Returns (rc, stdout, stderr) or (None, '', build_err)."""
    _ensure_selfhost()
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        bin_ = os.path.join(td, "p")
        with open(path, "w") as h:
            h.write(src)
        c = subprocess.run(
            [SILUC, path, "-o", bin_],
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=300,
        )
        if c.returncode != 0:
            msg = (c.stderr + "\n" + c.stdout).strip().splitlines()[-1]
            return None, "", msg
        r = subprocess.run([bin_], capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout, r.stderr


def _run_silu_conv(src: str):
    """Python front end -> self-hosted silu_conv -> clang -> run.
    Used for constructs the self-hosted front end does not yet parse
    (e.g. match_singleton True/False) while still exercising the
    flattened typed_codegen_flat.si converter."""
    _ensure_selfhost()
    ir_json = json.dumps(SiluIRGenerator().visit(ast.parse(src)))
    c = subprocess.run(
        [SILU_CONV],
        input=ir_json,
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=300,
    )
    if c.returncode != 0:
        msg = (c.stderr + "\n" + c.stdout).strip().splitlines()[-1]
        return None, "", msg
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "p.ll")
        bin_ = os.path.join(td, "p")
        with open(ll, "w") as h:
            h.write(c.stdout)
        cc = subprocess.run(
            ["clang", "-O1", ll, "-lm", "-o", bin_],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if cc.returncode != 0:
            return None, "", "clang: " + cc.stderr.strip().splitlines()[-1]
        r = subprocess.run([bin_], capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout, r.stderr


PLANES = [("pybuild", _run_pybuild), ("siluc", _run_siluc)]

# ----------------------------------------------------------------
# Programs whose stdout must match CPython byte-for-byte on BOTH
# pybuild and siluc
# ----------------------------------------------------------------
MATCH_CPYTHON = [
    # 1. _rawstr_at_eq_fusion: impure index evaluated once in all orders
    (
        "rawstr_at_eq_impure_index_lhs",
        "n = [0]\n"
        "def idx() -> int:\n"
        "    n[0] += 1\n"
        "    return 0\n"
        's: str = "abc"\n'
        'print(s[idx()] == "a", s[idx()] != "b", n[0])\n',
    ),
    (
        "rawstr_at_eq_impure_index_rhs",
        "n = [0]\n"
        "def idx() -> int:\n"
        "    n[0] += 1\n"
        "    return 1\n"
        's: str = "abc"\n'
        'print("b" == s[idx()], "z" != s[idx()], n[0])\n',
    ),
    (
        "rawstr_at_cmp_impure_index",
        "n = [0]\n"
        "def idx() -> int:\n"
        "    n[0] += 1\n"
        "    return 0\n"
        's: str = "abc"\n'
        'print(s[idx()] < "z", s[idx()] <= "a", "a" <= s[idx()], n[0])\n',
    ),
    (
        "rawstr_at_chained_compare_impure_index",
        "n = [0]\n"
        "def idx() -> int:\n"
        "    n[0] += 1\n"
        "    return 0\n"
        's: str = "abc"\n'
        'print(s[idx()] == "a" == "a", "a" == s[idx()] == "a", n[0])\n',
    ),
    (
        "rawstr_at_eq_impure_index_utf8",
        "n = [0]\n"
        "def idx() -> int:\n"
        "    n[0] += 1\n"
        "    return 1\n"
        's: str = "你好世界"\n'
        'print(s[idx()] == "好", "好" == s[idx()], s[idx()] != "你", n[0])\n',
    ),
    (
        "rawstr_at_eq_impure_index_in_expr",
        "n = [0]\n"
        "def idx() -> int:\n"
        "    n[0] += 1\n"
        "    return 0\n"
        's: str = "xyz"\n'
        'print(s[idx() + 1] == "y", n[0])\n',
    ),
    # 5. list[float].pop() returns bitcast double, not raw i64 bits
    (
        "list_float_pop_values_and_arith",
        "xs: list[float] = [1.5, 2.25, -3.5]\n"
        "a: float = xs.pop()\n"
        "b: float = xs.pop()\n"
        "print(a, b, a + b, xs.pop(), len(xs))\n",
    ),
    (
        "list_float_pop_in_function",
        "def pop_sum(xs: list[float]) -> float:\n"
        "    x: float = xs.pop()\n"
        "    return x + 0.5\n"
        "a: list[float] = [1.0, 4.25]\n"
        "print(pop_sum(a), a)\n",
    ),
    # 6. __getitem__ hit on dynamic dict/list/tuple
    (
        "dunder_getitem_hits",
        'd = {"a": 42, "b": 99}\n'
        "xs = [10, 20, 30]\n"
        "t = (7, 8)\n"
        'print(d.__getitem__("a"), xs.__getitem__(1), t.__getitem__(0))\n',
    ),
    # 7. dynamic-ABI list params still accept matching typed lists and
    # supported dynamic list literals
    (
        "dyn_abi_matching_typed_lists",
        "def sum_i(xs: list[int]):\n"
        "    return xs[0] + xs[1]\n"
        "def sum_f(xs: list[float]):\n"
        "    return xs[0] + xs[1]\n"
        "def join_s(ws: list[str]):\n"
        '    return "-".join(ws)\n'
        "ns: list[int] = [1, 2]\n"
        "fs: list[float] = [1.5, 2.5]\n"
        'ss: list[str] = ["x", "y"]\n'
        'print(sum_i(ns), sum_i([3, 4]), sum_f(fs), join_s(ss), join_s(["a", "b"]))\n',
    ),
    # 10b. str.join() evaluates its iterable argument once
    (
        "str_join_dynamic_arg_once",
        "n = [0]\n"
        "def mk():\n"
        "    n[0] += 1\n"
        '    return ["a", "b", "c"]\n'
        'print(",".join(mk()), n[0])\n',
    ),
    (
        "str_join_rawstr_and_charview_sep_arg_once",
        "n = [0]\n"
        "def mk():\n"
        "    n[0] += 1\n"
        '    return ["x", "y"]\n'
        'sep: str = ",-"\n'
        'a: str = "-"\n'
        'b: str = ">"\n'
        "print(sep.join(mk()), sep[0].join(mk()), (a + b).join(mk()), n[0])\n",
    ),
    (
        "str_join_typed_list_arg_once",
        "n = [0]\n"
        "def mk() -> list[str]:\n"
        "    n[0] += 1\n"
        '    xs: list[str] = ["p", "q"]\n'
        "    return xs\n"
        'print("-".join(mk()), n[0])\n',
    ),
]


@pytest.mark.parametrize("plane_name,runner", PLANES, ids=["pybuild", "siluc"])
@pytest.mark.parametrize(
    "name,src", MATCH_CPYTHON, ids=[c[0] for c in MATCH_CPYTHON]
)
def test_matches_cpython(plane_name, runner, name, src):
    py_rc, py_out, py_err = _run_cpython(src)
    assert py_rc == 0, f"CPython failed on {name}: {py_err}"
    rc, out, err = runner(src)
    assert rc == 0, f"{plane_name} failed on {name}: rc={rc} err={err}"
    assert out == py_out, f"{plane_name} mismatch on {name}: {out!r} != {py_out!r}"


# ----------------------------------------------------------------
# Silu-only constructs (record classes, Json): compare against silu
# interpret on BOTH pybuild and siluc
# ----------------------------------------------------------------
MATCH_INTERP = [
    # 5. list[Json].pop()
    (
        "list_json_pop",
        "xs: list[Json] = [10, 20]\n"
        "j: Json = xs.pop()\n"
        "print(json_int(j), len(xs))\n",
    ),
    # 10a. compound instance receivers evaluated once
    (
        "make_method_receiver_once",
        "n = [0]\n"
        "class Box:\n"
        "    v: int\n"
        "    def get(self) -> int:\n"
        "        return self.v\n"
        "def make() -> Box:\n"
        "    n[0] += 1\n"
        "    return Box(42)\n"
        "print(make().get(), n[0])\n",
    ),
    (
        "instance_list_subscript_receiver_once",
        "n = [0]\n"
        "class Box:\n"
        "    v: int\n"
        "    def get(self) -> int:\n"
        "        return self.v\n"
        "def idx() -> int:\n"
        "    n[0] += 1\n"
        "    return 1\n"
        "xs: list[Box] = [Box(10), Box(20)]\n"
        "print(xs[idx()].get(), n[0])\n",
    ),
    (
        "chained_attr_method_receiver_once",
        "n = [0]\n"
        "class Inner:\n"
        "    k: int\n"
        "    def val(self) -> int:\n"
        "        return self.k\n"
        "class Outer:\n"
        "    inner: Inner\n"
        "def make() -> Outer:\n"
        "    n[0] += 1\n"
        "    return Outer(Inner(99))\n"
        "print(make().inner.val(), n[0])\n",
    ),
]


@pytest.mark.parametrize("plane_name,runner", PLANES, ids=["pybuild", "siluc"])
@pytest.mark.parametrize(
    "name,src", MATCH_INTERP, ids=[c[0] for c in MATCH_INTERP]
)
def test_matches_interpreter(plane_name, runner, name, src):
    i_rc, i_out, i_err = _run_interp(src)
    assert i_rc == 0, f"interpret failed on {name}: {i_err}"
    rc, out, err = runner(src)
    assert rc == 0, f"{plane_name} failed on {name}: rc={rc} err={err}"
    assert out == i_out, f"{plane_name} mismatch on {name}: {out!r} != {i_out!r}"


# ----------------------------------------------------------------
# Runtime panics that must fail loudly (matching CPython's exception)
# ----------------------------------------------------------------
MUST_PANIC = [
    # 6. d.__getitem__("missing") must raise KeyError, not return None
    (
        "dict_dunder_getitem_missing",
        'd = {"a": 1}\nprint("before")\nprint(d.__getitem__("missing"))\n',
        "before\n",
        "KeyError",
    ),
    (
        "list_dunder_getitem_oob",
        'xs = [1, 2]\nprint("before")\nprint(xs.__getitem__(9))\n',
        "before\n",
        "IndexError",
    ),
    (
        "none_dunder_getitem_attr_error",
        'def get_none() -> object:\n    return None\n'
        'x = get_none()\nprint("before")\nprint(x.__getitem__(0))\n',
        "before\n",
        "AttributeError",
    ),
    # 5. empty list[float].pop() panics IndexError
    (
        "list_float_pop_empty",
        'xs: list[float] = []\nprint("before")\nprint(xs.pop())\n',
        "before\n",
        "IndexError",
    ),
]


@pytest.mark.parametrize("plane_name,runner", PLANES, ids=["pybuild", "siluc"])
@pytest.mark.parametrize(
    "name,src,before,needle", MUST_PANIC, ids=[c[0] for c in MUST_PANIC]
)
def test_runtime_panics_loudly(plane_name, runner, name, src, before, needle):
    py_rc, py_out, py_err = _run_cpython(src)
    assert py_rc != 0 and needle in py_err, f"CPython did not raise {needle}"
    rc, out, err = runner(src)
    assert rc is not None and rc != 0, (
        f"{plane_name} did not panic on {name}: rc={rc} out={out!r}"
    )
    assert out.startswith(before), (
        f"{plane_name} stdout prefix mismatch on {name}: {out!r}"
    )
    tail = out[len(before):] + err
    assert needle in tail, f"{plane_name} missing {needle!r}: {tail!r}"


# ----------------------------------------------------------------
# Compile-time refusals (loud TypeError / NotImplementedError)
# ----------------------------------------------------------------
MUST_REJECT = [
    # 2. float bitwise / shift operators
    ("float_bitor_int", "print(1.0 | 2)\n", "unsupported operand type(s) for |"),
    ("int_bitor_float", "print(2 | 1.0)\n", "unsupported operand type(s) for |"),
    ("float_bitand_int", "print(1.0 & 2)\n", "unsupported operand type(s) for &"),
    ("float_bitxor_int", "print(1.0 ^ 2)\n", "unsupported operand type(s) for ^"),
    ("float_shl_int", "print(1.0 << 2)\n", "unsupported operand type(s) for <<"),
    ("float_shr_int", "print(1.0 >> 2)\n", "unsupported operand type(s) for >>"),
    ("float_bitor_float", "print(1.0 | 2.0)\n", "unsupported operand type(s) for |"),
    ("float_bitor_bool", "print(1.0 | True)\n", "unsupported operand type(s) for |"),
    (
        "float_aug_bitor",
        "x: float = 1.0\nx |= 2\nprint(x)\n",
        "unsupported operand type(s) for |",
    ),
    (
        "int_aug_shl_float",
        "x: int = 1\nx <<= 2.0\nprint(x)\n",
        "unsupported operand type(s) for <<",
    ),
    # 4. int() / float() on typed containers and instances
    (
        "int_of_typed_list_int",
        "xs: list[int] = [1, 2]\nprint(int(xs))\n",
        "int() argument must be",
    ),
    (
        "float_of_typed_list_str",
        'xs: list[str] = ["1"]\nprint(float(xs))\n',
        "float() argument must be",
    ),
    (
        "int_of_typed_dict",
        'd: dict[str, int] = {"a": 1}\nprint(int(d))\n',
        "int() argument must be",
    ),
    (
        "float_of_typed_dict",
        'd: dict[str, int] = {"a": 1}\nprint(float(d))\n',
        "float() argument must be",
    ),
    (
        "int_of_instance",
        "class Box:\n    v: int\nb = Box(1)\nprint(int(b))\n",
        "int() argument must be",
    ),
    (
        "float_of_instance",
        "class Box:\n    v: int\nb = Box(1)\nprint(float(b))\n",
        "float() argument must be",
    ),
    (
        "int_of_strbuf",
        'b: strbuf = strbuf("42")\nprint(int(b))\n',
        "int() argument must be",
    ),
    # 7. dynamic-ABI RAWLIST_* parameter kind mismatch
    (
        "dyn_list_int_to_float_param",
        "def f(xs: list[float]):\n    print(xs[0])\n"
        "a: list[int] = [1, 2]\nf(a)\n",
        "expected rawlist_f64, got rawlist_i64",
    ),
    (
        "dyn_list_float_to_int_param",
        "def f(xs: list[int]):\n    print(xs[0])\n"
        "a: list[float] = [1.5, 2.5]\nf(a)\n",
        "expected rawlist_i64, got rawlist_f64",
    ),
    (
        "dyn_list_int_to_str_param",
        "def f(xs: list[str]):\n    print(xs[0])\n"
        "a: list[int] = [1, 2]\nf(a)\n",
        "expected rawlist_str, got rawlist_i64",
    ),
    (
        "dyn_list_str_to_int_param",
        "def f(xs: list[int]):\n    print(xs[0])\n"
        'a: list[str] = ["a", "b"]\nf(a)\n',
        "expected rawlist_i64, got rawlist_str",
    ),
    (
        "dyn_list_float_to_str_param",
        "def f(xs: list[str]):\n    print(xs[0])\n"
        "a: list[float] = [1.5]\nf(a)\n",
        "expected rawlist_str, got rawlist_f64",
    ),
    # 8. unsupported builtins fail with clean message (no _builtin_ leak)
    ("unsupported_bool", "print(bool(1))\n", "builtin 'bool' is not supported"),
    ("unsupported_all", "print(all([1, 2]))\n", "builtin 'all' is not supported"),
    (
        "unsupported_sorted",
        "print(sorted([3, 1, 2]))\n",
        "builtin 'sorted' is not supported",
    ),
    (
        "unsupported_zip",
        "print(zip([1], [2]))\n",
        "builtin 'zip' is not supported",
    ),
]


@pytest.mark.parametrize("plane_name,runner", PLANES, ids=["pybuild", "siluc"])
@pytest.mark.parametrize(
    "name,src,needle", MUST_REJECT, ids=[c[0] for c in MUST_REJECT]
)
def test_compile_time_refusal(plane_name, runner, name, src, needle):
    rc, _out, err = runner(src)
    assert rc is None, f"{plane_name} unexpectedly compiled {name}"
    assert needle in err, f"{plane_name} wrong error for {name}: {err!r}"
    assert "_builtin_" not in err, f"{plane_name} leaked internal shim name: {err!r}"


# ----------------------------------------------------------------
# 9. match_singleton True/False (PEP 634 identity semantics)
# Tested on BOTH pybuild and silu_conv (self-hosted converter) vs
# CPython (selfhost/silu_fe.si does not parse `case True:` yet).
# ----------------------------------------------------------------
MATCH_SINGLETON_CASES = [
    (
        "int_1_does_not_match_true",
        "x: int = 1\n"
        "match x:\n"
        "    case True:\n"
        '        print("true")\n'
        "    case 1:\n"
        '        print("one")\n',
    ),
    (
        "int_0_does_not_match_false",
        "x: int = 0\n"
        "match x:\n"
        "    case False:\n"
        '        print("false")\n'
        "    case 0:\n"
        '        print("zero")\n',
    ),
    (
        "float_1_0_does_not_match_true",
        "f: float = 1.0\n"
        "match f:\n"
        "    case True:\n"
        '        print("true")\n'
        "    case 1.0:\n"
        '        print("one_f")\n',
    ),
    (
        "str_does_not_match_true",
        's: str = "a"\n'
        "match s:\n"
        "    case True:\n"
        '        print("true")\n'
        '    case "a":\n'
        '        print("str_a")\n',
    ),
    (
        "bool_matches_true_and_false",
        "def classify(b: bool) -> str:\n"
        "    match b:\n"
        "        case True:\n"
        '            return "T"\n'
        "        case False:\n"
        '            return "F"\n'
        '    return "?"\n'
        "print(classify(True), classify(False))\n",
    ),
    (
        "int_or_pattern_with_true_and_1",
        "def f(x: int) -> str:\n"
        "    match x:\n"
        "        case True | 2:\n"
        '            return "hit"\n'
        "        case _:\n"
        '            return "miss"\n'
        "print(f(1), f(2), f(0))\n",
    ),
    (
        "boxed_obj_singleton_identity",
        'for x in [1, True, 0, False, 1.0, 0.0, None, "", "a"]:\n'
        "    match x:\n"
        "        case True:\n"
        '            print("T")\n'
        "        case False:\n"
        '            print("F")\n'
        "        case _:\n"
        '            print("other", x)\n',
    ),
    (
        "boxed_obj_or_singleton",
        "for x in [1, True, 0, False, None]:\n"
        "    match x:\n"
        "        case True | False:\n"
        '            print("bool", x)\n'
        "        case _:\n"
        '            print("other", x)\n',
    ),
]


@pytest.mark.parametrize(
    "plane_name,runner",
    [("pybuild", _run_pybuild), ("silu_conv", _run_silu_conv)],
    ids=["pybuild", "silu_conv"],
)
@pytest.mark.parametrize(
    "name,src",
    MATCH_SINGLETON_CASES,
    ids=[c[0] for c in MATCH_SINGLETON_CASES],
)
def test_match_singleton_matches_cpython(plane_name, runner, name, src):
    py_rc, py_out, py_err = _run_cpython(src)
    assert py_rc == 0, f"CPython failed on {name}: {py_err}"
    rc, out, err = runner(src)
    assert rc == 0, f"{plane_name} failed on {name}: rc={rc} err={err}"
    assert out == py_out, f"{plane_name} mismatch on {name}: {out!r} != {py_out!r}"
