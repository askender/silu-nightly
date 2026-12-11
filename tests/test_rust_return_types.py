"""Regression tests for Rust oracle (silu-conv.rs) function return types.

Unannotated and `-> object` functions whose inferred return type is `"none"`
declare an LLVM return type of `{i32, i8*}*`. Previously `conv_stmt`'s
`"return"` arm:
- fell through to an unguarded `ret i64` when returning a module int global
  or uninferred local int (`m04`, `m07`, `m18`, `def f() -> object: return z`),
  producing invalid LLVM IR rejected by clang;
- freed local rawstrs before boxing (and double-freed them on bare `return`
  when `rty == "none"` returned a `Typed::Pyo`);
- disagreed between `sig_of` (`FN_SIGS`) and `convert_func` on inferred
  `bool`/`buf`/`json` returns, causing caller/callee ABI mismatches;
- omitted `"bool"`/`"json"`/`"buf"` in trailing `match` fallthrough returns
  (emitting `ret i64 0` in `i1`/`i8*` functions);
- mis-boxed raw dicts, record instances, and `Json` values via
  `rawstr_to_pystr` inside `to_pyobj_expr`.

Every accepted case here is checked with llvmlite verification, clang
compilation, execution against CPython (or `siluc1` for Silu-only constructs),
and `.ll` parity with `siluc1` where both lower the same ABI.
"""

import os
import subprocess
import sys
import tempfile
import textwrap

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "reference"))

import diff_harness as dh  # noqa: E402

SILUC1 = os.path.join(REPO, "siluc1")
SILU_CONV = os.path.join(REPO, "reference", "rust", "target", "debug",
                         "silu-conv")

_ENSURED = False


def _ensure_planes():
    global _ENSURED
    if not _ENSURED:
        assert dh._ensure_planes({"conv", "rustconv"}, dh.CORPUS_LL)
        _ENSURED = True


def _compile_rust(src: str):
    _ensure_planes()
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "prog.si")
        with open(path, "w") as h:
            h.write(src)
        return subprocess.run(
            [SILU_CONV, path],
            capture_output=True, text=True, cwd=REPO, timeout=300,
        )


def _compile_siluc1(src: str):
    _ensure_planes()
    return subprocess.run(
        [SILUC1], input=src,
        capture_output=True, text=True, cwd=REPO, timeout=300,
    )


def _build_and_run_ll(ll_text: str):
    err = dh._verifier_error(ll_text)
    assert err is None, f"llvmlite verifier failed:\n{err}"
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "prog.ll")
        bin_ = os.path.join(td, "prog")
        with open(ll, "w") as h:
            h.write(ll_text)
        cc = subprocess.run(
            ["clang", "-Wno-override-module", ll, "-lm", "-o", bin_],
            capture_output=True, text=True, timeout=300,
        )
        assert cc.returncode == 0, f"clang failed:\n{cc.stderr}"
        run = subprocess.run([bin_], capture_output=True, text=True, timeout=60)
        return run.returncode, run.stdout, run.stderr


def _run_cpython(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "prog.py")
        with open(path, "w") as h:
            h.write(src)
        run = subprocess.run(
            [sys.executable, path], capture_output=True, text=True, timeout=60,
        )
        return run.returncode, run.stdout


# Valid Python programs: verify IR, compile with clang, match CPython output,
# and (when expect_ll_parity is True) match siluc1 byte-for-byte.
CPYTHON_CASES = [
    ("m04_bind_before_call", True, """\
        def f():
            return z

        z = 5
        print(f())
    """),
    ("m07_call_then_bind_then_read", True, """\
        def f():
            return z

        print("start")
        z = 5
        print(f())
    """),
    ("m18_shadowing_local", True, """\
        z = 1
        def f():
            z = 2
            return z
        print(f())
        z = 5
        print(f(), z)
    """),
    ("mod_int_before", True, """\
        z = 5
        def f():
            return z
        print(f())
    """),
    ("mod_int_expr", True, """\
        z = 5
        def f():
            return z + 1
        print(f())
    """),
    ("mod_int_obj", True, """\
        z = 5
        def f() -> object:
            return z
        print(f())
    """),
    ("mod_float", True, """\
        z = 2.5
        def f():
            return z
        print(f())
    """),
    ("mod_float_expr", True, """\
        z = 2.5
        def f():
            return z + 1
        print(f())
    """),
    ("mod_str", True, """\
        z = "hi"
        def f():
            return z
        print(f())
    """),
    ("mod_str_expr", True, """\
        z = "hi"
        def f():
            return z + "!"
        print(f())
    """),
    ("mod_rawdict_si", True, """\
        z: dict[str, int] = {"a": 1}
        def f():
            return z
        print(f())
    """),
    ("mod_rawdict_ss", True, """\
        z: dict[str, str] = {"a": "b"}
        def f():
            return z
        print(f())
    """),
    ("mod_rawdict_param", False, """\
        z: dict[str, int] = {"a": 1}
        def f(x):
            return z
        print(f(1))
    """),
    # a typed local unboxed from a dynamic answer keeps the annotated
    # element kind: the oracle unboxed every list with the str
    # conversion, so `ys` held int elements read as pointers and the run
    # died in "TypeError: expected str" (the Python plane answers 8)
    ("unbox_answer_list_int", False, """\
        def get(v):
            return v
        def g() -> int:
            ys: list[int] = get([7])
            return len(ys) + ys[0]
        print(g())
    """),
    # len of a typed-ABI function's list answer reads the rawlist header
    # (it read a rawlist where a str header belongs and answered 0)
    ("len_of_list_answer", False, """\
        a2: list[int] = [3, 4]
        def g() -> list[int]:
            return a2
        print(len(g()))
    """),
    ("mod_list_int", True, """\
        z: list[int] = [1, 2]
        def f():
            return z
        print(f())
    """),
    ("mod_list_str", True, """\
        z: list[str] = ["a", "b"]
        def f():
            return z
        print(f())
    """),
    ("loc_str_mod_int", True, """\
        z = 5
        def f():
            s = "hi"
            return z
        print(f())
    """),
    ("loc_str_ret_s_obj", True, """\
        def f() -> object:
            s = "hi"
            return s
        print(f())
    """),
    ("loc_str_bare_ret_no_double_free", True, """\
        def f() -> None:
            s = "hi"
            return
        print(f())
    """),
    ("ret_bool_lit", True, """\
        def f():
            return True
        print(f())
    """),
    ("ret_call_bool", True, """\
        def ok() -> bool:
            return True
        def f():
            return ok()
        print(f())
    """),
    ("ret_call_bool_forward", True, """\
        def f():
            return ok()
        def ok() -> bool:
            return True
        print(f())
    """),
    ("ret_int_or_none", True, """\
        def f(x: int):
            if x > 0:
                return 1
            return None
        print(f(1), f(0))
    """),
    ("ret_int_or_bare", True, """\
        def f(x: int):
            if x > 0:
                return 1
            return
        print(f(1), f(0))
    """),
    ("ret_unary_neg_float", True, """\
        def f():
            return -1.5
        print(f())
    """),
    ("ret_truediv", True, """\
        def f():
            return 5 / 2
        print(f())
    """),
    ("mod_int_from_fn", True, """\
        z = 5
        def f():
            return z
        def g():
            return f()
        print(g())
    """),
    ("match_bool_ret", False, """\
        def f(x: int) -> bool:
            match x:
                case 1:
                    return True
                case _:
                    return False
        print(f(1), f(2))
    """),
]


@pytest.mark.parametrize(
    "name,expect_ll_parity,src",
    CPYTHON_CASES,
    ids=[c[0] for c in CPYTHON_CASES],
)
def test_rust_return_matches_cpython(name, expect_ll_parity, src):
    code = textwrap.dedent(src)
    rs = _compile_rust(code)
    assert rs.returncode == 0, f"{name}: silu-conv bailed:\n{rs.stderr}"
    rc, out, err = _build_and_run_ll(rs.stdout)
    cp_rc, cp_out = _run_cpython(code)
    assert (rc, out) == (cp_rc, cp_out), (
        f"{name}: rs=({rc}, {out!r}, {err!r}) != cpython=({cp_rc}, {cp_out!r})"
    )
    if expect_ll_parity:
        py = _compile_siluc1(code)
        assert py.returncode == 0, f"{name}: siluc1 failed:\n{py.stderr}"
        assert dh._canonical_ll(rs.stdout.encode()) == dh._canonical_ll(
            py.stdout.encode()
        ), f"{name}: .ll differs from siluc1"


# Silu-only constructs (record classes, Json, implicit user main): verify IR,
# clang compile, execution parity with siluc1, and .ll parity where expected.
SILU_ONLY_CASES = [
    ("ret_inst_unann", True, """\
        class R:
            x: int
        def f():
            return R(1)
        r = f()
        print(r)
    """),
    ("ret_mod_inst_unann", True, """\
        class R:
            x: int
        z = R(7)
        def f():
            return z
        r = f()
        print(r)
    """),
    ("ret_mod_inst_ann", True, """\
        class R:
            x: int
        z: R = R(7)
        def f():
            return z
        r = f()
        print(r)
    """),
    ("ret_json_unann", True, """\
        def j() -> Json:
            return 1
        def f():
            return j()
        x = f()
        print(json_int(x))
    """),
    ("user_main_none", True, """\
        def main():
            print("hello")
    """),
]


@pytest.mark.parametrize(
    "name,expect_ll_parity,src",
    SILU_ONLY_CASES,
    ids=[c[0] for c in SILU_ONLY_CASES],
)
def test_rust_return_silu_only_matches_siluc1(name, expect_ll_parity, src):
    code = textwrap.dedent(src)
    rs = _compile_rust(code)
    assert rs.returncode == 0, f"{name}: silu-conv bailed:\n{rs.stderr}"
    py = _compile_siluc1(code)
    assert py.returncode == 0, f"{name}: siluc1 failed:\n{py.stderr}"
    rs_rc, rs_out, rs_err = _build_and_run_ll(rs.stdout)
    py_rc, py_out, py_err = _build_and_run_ll(py.stdout)
    assert (rs_rc, rs_out) == (py_rc, py_out), (
        f"{name}: rs=({rs_rc}, {rs_out!r}, {rs_err!r}) "
        f"!= siluc1=({py_rc}, {py_out!r}, {py_err!r})"
    )
    if expect_ll_parity:
        assert dh._canonical_ll(rs.stdout.encode()) == dh._canonical_ll(
            py.stdout.encode()
        ), f"{name}: .ll differs from siluc1"


def test_rust_refuses_unboxable_json_in_dynamic_return():
    code = textwrap.dedent("""\
        def j() -> Json:
            return 1
        def f(x):
            return j()
        print(f(0))
    """)
    rs = _compile_rust(code)
    assert rs.returncode != 0, "expected loud bail when boxing Json into pyobj"
    assert "Json" in rs.stderr
