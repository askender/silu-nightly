"""Structural IR-validity guard and B1-B10 regressions for the Rust oracle.

Hard constraint #3 of AGENTS.md ("bail loudly, never emit invalid or wrong
LLVM IR"): every program that `silu-conv` accepts with exit 0 MUST pass
`llvmlite.binding.parse_assembly(...).verify()`.

This test module has two layers:
1. A zero-exclusion sweep of the entire `tools/probe_battery.py` suite
   (`_pinned()` + `EXPLORATORY`): every accepted probe must verify cleanly
   under `llvmlite.binding`.
2. Focused regression tests covering B1-B10 and related shapes uncovered
   during the wave-5 oracle audit (for-target slot collisions, class-pattern
   validation & function-local captures, `emit_slice_view` local base &
   bare-slice-key / local int-key dict store, comprehension-target scope
   leak, typed dict value coercion / `Json` stores, module & function
   re-annotation, single-evaluation `str.join`, per-scope `enumerate`
   counters, module-global typed loop-target collisions, statically-known
   non-int keys on dynamic sequences, and crash-class guards).
"""

from concurrent.futures import ThreadPoolExecutor
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap

import llvmlite.binding as llvm
import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUST_DIR = os.path.join(REPO, "reference", "rust")
DEBUG_DIR = os.path.join(RUST_DIR, "target", "debug")
SILU_CONV = os.path.join(DEBUG_DIR, "silu-conv")
SILU_FE = os.path.join(DEBUG_DIR, "silu-fe")
SILUC1 = os.path.join(REPO, "siluc1")

if REPO not in sys.path:
    sys.path.insert(0, REPO)
if os.path.join(REPO, "reference") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "reference"))
if os.path.join(REPO, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "tools"))

import diff_harness as dh  # noqa: E402
import probe_battery as pb  # noqa: E402

_LLVM_READY = False
_RUST_BUILT = False
_SILUC1_BUILT = False


def _init_llvm():
    global _LLVM_READY
    if _LLVM_READY:
        return
    try:
        llvm.initialize()
    except RuntimeError as exc:
        msg = str(exc).lower()
        if "already initialized" not in msg and "deprecated" not in msg:
            raise
    _LLVM_READY = True


def _verify_ll(ll_text: str) -> str | None:
    _init_llvm()
    try:
        mod = llvm.parse_assembly(ll_text)
        mod.verify()
    except RuntimeError as exc:
        return str(exc)
    return None


def _rust_sources_mtime() -> float:
    newest = 0.0
    for name in ("Cargo.toml", "const_prefix.ll", "tagged_prefix.ll"):
        p = os.path.join(RUST_DIR, name)
        if os.path.exists(p):
            newest = max(newest, os.path.getmtime(p))
    for root, _, files in os.walk(os.path.join(RUST_DIR, "src")):
        for fn in files:
            if fn.endswith(".rs"):
                newest = max(newest, os.path.getmtime(os.path.join(root, fn)))
    return newest


def _ensure_rust_binaries():
    global _RUST_BUILT
    if _RUST_BUILT:
        return
    src_mtime = _rust_sources_mtime()
    stale = any(
        not os.path.exists(b) or os.path.getmtime(b) < src_mtime
        for b in (SILU_CONV, SILU_FE)
    )
    if stale:
        env = dict(os.environ)
        cargo_bin = os.path.expanduser("~/.cargo/bin")
        env["PATH"] = cargo_bin + os.pathsep + env.get("PATH", "")
        cargo = shutil.which("cargo", path=env["PATH"])
        if cargo is None:
            pytest.skip("cargo is unavailable to rebuild silu-conv / silu-fe")
        r = subprocess.run(
            [cargo, "build", "--manifest-path",
             os.path.join(RUST_DIR, "Cargo.toml")],
            cwd=REPO, env=env, capture_output=True, text=True, timeout=300,
        )
        assert r.returncode == 0, f"cargo build failed:\n{r.stderr}"
    if not (os.path.exists(SILU_CONV) and os.path.exists(SILU_FE)):
        pytest.skip("silu-conv / silu-fe binaries are missing")
    _RUST_BUILT = True


def _ensure_siluc1():
    global _SILUC1_BUILT
    if _SILUC1_BUILT:
        return
    assert dh._ensure_planes({"conv"}, dh.CORPUS_LL)
    _SILUC1_BUILT = True


def _run_rust_conv(src: str):
    _ensure_rust_binaries()
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "prog.si")
        with open(path, "w") as h:
            h.write(src)
        return subprocess.run(
            [SILU_CONV, path],
            cwd=REPO, capture_output=True, text=True, timeout=120,
        )


def _run_siluc1(src: str):
    _ensure_siluc1()
    return subprocess.run(
        [SILUC1], input=src,
        cwd=REPO, capture_output=True, text=True, timeout=120,
    )


def _build_and_run_ll(ll_text: str):
    err = _verify_ll(ll_text)
    assert err is None, f"llvmlite verifier failed:\n{err}"
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "prog.ll")
        bin_ = os.path.join(td, "prog")
        with open(ll, "w") as h:
            h.write(ll_text)
        cc = subprocess.run(
            ["clang", "-Wno-override-module", ll, "-lm", "-o", bin_],
            capture_output=True, text=True, timeout=180,
        )
        assert cc.returncode == 0, f"clang failed:\n{cc.stderr}"
        run = subprocess.run(
            [bin_], capture_output=True, text=True, timeout=60,
        )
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


def _run_interpreter(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "prog.si")
        with open(path, "w") as h:
            h.write(src)
        run = subprocess.run(
            [sys.executable, "-m", "silu", "interpret", path],
            cwd=REPO, capture_output=True, text=True, timeout=60,
        )
        return run.returncode, run.stdout


def _check_probe_ir(probe):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w") as h:
            h.write(probe.src)
        r = subprocess.run(
            [SILU_CONV, path],
            cwd=REPO, capture_output=True, text=True, timeout=120,
        )
        if r.returncode != 0:
            return probe.key, "refused", None
        err = _verify_ll(r.stdout)
        if err is not None:
            return probe.key, "invalid", err
        return probe.key, "valid", None


def test_every_accepted_battery_probe_verifies():
    """Zero-exclusion structural guard: every probe_battery program that
    silu-conv accepts (rc == 0) must pass llvmlite assembly + verify."""
    _ensure_rust_binaries()
    _init_llvm()
    probes = pb._pinned() + pb.EXPLORATORY
    assert len(probes) > 400
    invalid = []
    accepted = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for key, status, err in pool.map(_check_probe_ir, probes):
            if status == "valid":
                accepted += 1
            elif status == "invalid":
                invalid.append((key, err))
    assert accepted > 100, f"unexpectedly few probes accepted: {accepted}"
    assert not invalid, (
        f"{len(invalid)} battery probe(s) emitted invalid LLVM IR:\n"
        + "\n".join(f"  {k}: {e}" for k, e in invalid)
    )


# Programs that silu-conv MUST accept, emit verifying IR, execute with the
# same output as CPython, and (when check_parity is True) match siluc1's .ll
# byte-for-byte.
ACCEPT_CPYTHON_CASES = [
    # B1: dynamic for-target colliding with earlier scalar binding in function
    ("B1_for_target_collides_int_local", True, """\
        def f(xs) -> int:
            i = 0
            acc = 0
            for i in xs:
                acc += 1
            return i + acc
        print(f([1, 2, 3]))
    """),
    ("B1_for_target_collides_float_local", True, """\
        def f(xs):
            x = 1.5
            for x in xs:
                pass_v = x
            return x
        print(f([7, 8]))
    """),
    ("B1_for_target_aug_after_loop", True, """\
        def f(xs):
            i = 0
            for i in xs:
                k = i
            i += 1
            return i
        print(f([1, 2, 3]))
    """),
    # B3: emit_slice_view local str base + function-local dict[int, int] store
    ("B3_slice_view_local_str_param", True, """\
        def count2(s: str) -> int:
            d: dict[str, int] = {}
            i: int = 0
            while i + 2 <= len(s):
                d[s[i:i + 2]] = d.get(s[i:i + 2], 0) + 1
                i += 1
            return d.get("ab", 0)
        print(count2("abxab"))
    """),
    ("B3_local_dict_int_int_store", True, """\
        def f() -> int:
            d: dict[int, int] = {}
            d[1] = 42
            return d[1]
        print(f())
    """),
    # B4: valid comprehension scope shapes (shadowing, later assign, two comps)
    ("B4_comp_shadows_dynamic_var", True, """\
        q = [9]
        xs = [q for q in range(3)]
        print(q)
    """),
    ("B4_comp_then_later_real_assign_module", True, """\
        xs = [q for q in range(3)]
        q = 7
        print(q)
    """),
    ("B4_comp_then_later_real_assign_fn", True, """\
        def f():
            xs = [q for q in range(3)]
            q = 7
            return q
        print(f())
    """),
    ("B4_two_consecutive_comps_same_target", True, """\
        a = [q for q in range(3)]
        b = [q for q in range(2)]
        print(a, b)
    """),
    # B5: typed dict coercion fixes
    ("B5_dict_str_float_dyn_value", False, """\
        d: dict[str, float] = {}
        def f(x):
            d["a"] = x
        f(2.5)
        print(d["a"])
    """),
    ("B5_dict_str_int_dyn_value", False, """\
        d: dict[str, int] = {}
        def f(x):
            d["a"] = x
        f(7)
        print(d["a"])
    """),
    ("B5_dict_str_float_literal", True, """\
        d: dict[str, float] = {"a": 1.5}
        print(d["a"])
    """),
    # B6: same-kind module-level & function-level re-annotation
    ("B6_mod_reann_int", True, """\
        a = 1
        a: int = 2
        print(a)
    """),
    ("B6_mod_reann_str", True, """\
        a = "hi"
        a: str = "yo"
        print(a)
    """),
    ("B6_mod_reann_float", True, """\
        a = 1.5
        a: float = 2.5
        print(a)
    """),
    ("B6_mod_reann_list_int", True, """\
        a: list[int] = [1]
        a: list[int] = [2, 3]
        print(len(a))
    """),
    ("B6_mod_reann_dict_str_int", True, """\
        a: dict[str, int] = {"x": 1}
        a: dict[str, int] = {"y": 2}
        print(a["y"])
    """),
    ("B6_fn_reann_list_int", False, """\
        def f():
            xs: list[int] = []
            xs: list[int] = []
            return len(xs)
        print(f())
    """),
    ("B6_fn_reann_dict_str_int", False, """\
        def f():
            d: dict[str, int] = {}
            d: dict[str, int] = {}
            return len(d)
        print(f())
    """),
    # B7: single evaluation of str.join argument
    ("B7_join_single_eval", True, """\
        def p(x):
            print(x)
            return x
        print(",".join(p(["a", "b"])))
    """),
    # B8: enumerate counter at module level and over typed list[str]
    ("B8_enumerate_call_module", True, """\
        def p(x):
            print(x)
            return x
        for i, v in enumerate(p(["a", "b"])):
            print(i, v)
    """),
    ("B8_enumerate_typed_str_list_module", True, """\
        words: list[str] = ["aa", "bb"]
        for i, w in enumerate(words):
            print(i, w)
    """),
    ("B8_enumerate_str_list_return", True, """\
        def mk() -> list[str]:
            xs: list[str] = ["hi", "yo"]
            return xs
        for i, w in enumerate(mk()):
            print(i, w)
    """),
    # B9: right-kind loop target reuse stays working
    ("B9_right_kind_fn_range_for_target", True, """\
        def f() -> int:
            q: int = 1
            s: int = 0
            for q in range(3):
                s += q
            return s + q
        print(f())
    """),
    ("B9_right_kind_fn_str_for_target", True, """\
        def f(s: str) -> str:
            q: str = "a"
            for q in s:
                t: str = q
            return q
        print(f("xy"))
    """),
    ("B9_right_kind_mod_pyobj_for_target", True, """\
        q = [1]
        for q in [2, 3]:
            print(q)
    """),
    # B10: bool key, merely-dynamic key, and dynamic dict stay accepted
    ("B10_keep_bool_key_on_list", True, """\
        xs = [10, 20, 30]
        print(xs[True])
    """),
    ("B10_keep_dynamic_param_key", False, """\
        def f(xs, k):
            return xs[k]
        print(f([10, 20, 30], 1))
    """),
    ("B10_keep_dynamic_key_on_local_list", False, """\
        def f(k):
            xs = [10, 20, 30]
            return xs[k]
        print(f(1))
    """),
    ("B10_keep_dynamic_dict_str_key", True, """\
        d = {"a": 1}
        print(d["a"])
        d["a"] = 2
        d["a"] += 3
        print(d["a"])
    """),
    ("B10_keep_rebound_list_to_dict", True, """\
        x = [1, 2]
        x = {"a": 9}
        print(x["a"])
    """),
    # Additional matrix fixes: pyobj aug-assign + typed container alias
    ("extra_pyobj_aug_list_concat", True, """\
        e = [1]
        e += [2, 3]
        print(e)
    """),
    ("extra_typed_list_alias_boxes", True, """\
        xs: list[int] = [10, 20]
        y = xs
        print(len(y), y[1])
    """),
    # wave 7: a None step is the step 1 (py's _step_is_one), in every
    # shape the oracle already took with the step 1
    ("wave7_none_step_str_slice", True, """\
        s = "abcde"
        print(s[1:4:None], s[1:4:1])
    """),
    ("wave7_none_step_key_view", True, """\
        dna = "abcdef"
        d: dict[str, int] = {"bcd": 1}
        print(d[dna[1:4:None]], d[dna[1:4:1]])
    """),
    ("wave7_none_step_get_key", True, """\
        dna = "abcdef"
        d: dict[str, int] = {"bcd": 1}
        print(d.get(dna[1:4:None], -1))
    """),
    ("wave7_none_step_counting_idiom", True, """\
        dna = "abcdef"
        d: dict[str, int] = {"bcd": 1}
        d[dna[1:4:None]] = d.get(dna[1:4:None], 0) + 1
        print(d.get("bcd", -1))
    """),
    # ... and the key view is the UNSTEPPED slice: a step that is not
    # the step 1 goes the general way. The view used to ignore it
    # (`d[dna[1:4:2]]` read the key dna[1:4] and printed 1)
    ("wave7_key_view_honours_the_step", False, """\
        dna = "abcdef"
        d: dict[str, int] = {"bcd": 1, "bd": 7}
        print(d[dna[1:4:2]], d[dna[1:4]])
    """),
    ("wave7_key_view_dynamic_step", False, """\
        dna = "abcdef"
        d: dict[str, int] = {"bcd": 1, "bd": 7}
        n = 2
        print(d[dna[1:4:n]])
    """),
    ("wave7_key_view_dynamic_none_step", False, """\
        dna = "abcdef"
        d: dict[str, int] = {"bcd": 1}
        n = None
        print(d[dna[1:4:n]])
    """),
]


@pytest.mark.parametrize("name,check_parity,raw", ACCEPT_CPYTHON_CASES,
                         ids=[c[0] for c in ACCEPT_CPYTHON_CASES])
def test_accepted_regressions_match_cpython(name, check_parity, raw):
    src = textwrap.dedent(raw)
    res = _run_rust_conv(src)
    assert res.returncode == 0, f"{name}: silu-conv failed:\n{res.stderr}"
    rc, out, err = _build_and_run_ll(res.stdout)
    py_rc, py_out = _run_cpython(src)
    assert rc == py_rc == 0, f"{name}: rc={rc} err={err!r} py_rc={py_rc}"
    assert out == py_out, f"{name}: got {out!r}, expected {py_out!r}"
    if check_parity:
        ref = _run_siluc1(src)
        assert ref.returncode == 0, f"{name}: siluc1 failed:\n{ref.stderr}"
        assert dh._canonical_ll(res.stdout.encode()) == dh._canonical_ll(
            ref.stdout.encode()
        ), f"{name}: .ll diverges from siluc1"


def test_b5_dict_str_float_coerces_int_values_like_siluc1():
    """dict[str, float] literal and store coerce ints via sitofp + bitcast
    (previously stored raw integer bit patterns like 5e-324)."""
    src = textwrap.dedent("""\
        d: dict[str, float] = {"a": 1}
        d["b"] = 3
        print(d["a"], d["b"])
    """)
    res = _run_rust_conv(src)
    assert res.returncode == 0, res.stderr
    rc, out, err = _build_and_run_ll(res.stdout)
    assert rc == 0, err
    assert out == "1.0 3.0\n", f"got {out!r}"
    ref = _run_siluc1(src)
    assert ref.returncode == 0, ref.stderr
    assert dh._canonical_ll(res.stdout.encode()) == dh._canonical_ll(
        ref.stdout.encode()
    )


# Silu record-class programs (CPython has no positional record ctors;
# reference is the Silu interpreter).
ACCEPT_INTERP_CASES = [
    ("B2_pos_capture_in_fn", True, """\
        class P:
            n: int
        def f(x) -> int:
            match x:
                case P(y):
                    return y
                case _:
                    return 0
        print(f(P(7)))
    """),
    ("B2_kw_capture_in_fn_reuses_same_kind_local", True, """\
        class P:
            n: int
        def f(x) -> int:
            y = 99
            match x:
                case P(n=y):
                    return y
            return 0
        print(f(P(7)))
    """),
    ("B2_capture_shadows_module_global", True, """\
        class P:
            n: int
        y = 99
        def f(x) -> int:
            match x:
                case P(y):
                    return y
            return 0
        print(f(P(7)))
    """),
    ("B2_recursive_fn_local_capture", True, """\
        class P:
            n: int
        def f(x) -> int:
            match x:
                case P(n=y):
                    if y > 0:
                        return f(P(y - 1)) + 1
                    return 0
            return 0
        print(f(P(3)))
    """),
    ("B2_str_field_capture_in_fn", False, """\
        class P:
            s: str
        def f(x) -> int:
            match x:
                case P(s=t):
                    return len(t)
                case _:
                    return 0
        print(f(P("abcd")))
    """),
    # wave 7: a slice of a str field with a step is the stepped slice
    # (the step used to be ignored: len(self.src[1:4:2]) answered 3);
    # a None step is the step 1. (No byte parity here: the reference
    # boxes `t`, the oracle keeps it a str slot - a divergence this
    # shape has with or without the step.)
    ("wave7_stepped_field_slice", False, """\
        class P:
            src: str
            def part(self) -> str:
                return self.src[1:4:2]
        p = P("abcdef")
        t = p.part()
        print(len(t))
    """),
    ("wave7_none_step_field_slice", False, """\
        class P:
            src: str
            def part(self) -> str:
                return self.src[1:4:None]
        p = P("abcdef")
        t = p.part()
        print(len(t))
    """),
]


@pytest.mark.parametrize("name,check_parity,raw", ACCEPT_INTERP_CASES,
                         ids=[c[0] for c in ACCEPT_INTERP_CASES])
def test_accepted_record_regressions_match_interpreter(
    name, check_parity, raw
):
    src = textwrap.dedent(raw)
    res = _run_rust_conv(src)
    assert res.returncode == 0, f"{name}: silu-conv failed:\n{res.stderr}"
    rc, out, err = _build_and_run_ll(res.stdout)
    iref_rc, iref_out = _run_interpreter(src)
    assert rc == iref_rc == 0, f"{name}: rc={rc} err={err!r}"
    assert out == iref_out, f"{name}: got {out!r}, expected {iref_out!r}"
    if check_parity:
        ref = _run_siluc1(src)
        assert ref.returncode == 0, f"{name}: siluc1 failed:\n{ref.stderr}"
        assert dh._canonical_ll(res.stdout.encode()) == dh._canonical_ll(
            ref.stdout.encode()
        ), f"{name}: .ll diverges from siluc1"


# Programs that silu-conv MUST refuse loudly with exit 3 (never emit
# invalid IR, never emit miscompiled binaries).
REFUSE_CASES = [
    # B2: invalid / unsupported class patterns & conflicting capture slots
    ("B2_kw_value_pattern", "simple captures", """\
        class P:
            n: int
        def f(x) -> int:
            match x:
                case P(n=7):
                    return 1
                case _:
                    return 0
        print(f(P(7)))
    """),
    ("B2_pos_value_pattern", "simple captures", """\
        class P:
            n: int
        def f(x) -> int:
            match x:
                case P(7):
                    return 1
                case _:
                    return 0
        print(f(P(7)))
    """),
    ("B2_kw_wildcard_pattern", "simple captures", """\
        class P:
            n: int
        def f(x) -> int:
            match x:
                case P(n=_):
                    return 1
                case _:
                    return 0
        print(f(P(7)))
    """),
    ("B2_too_many_pos_captures", "more captures", """\
        class P:
            n: int
        def f(x) -> int:
            match x:
                case P(a, b):
                    return 1
                case _:
                    return 0
        print(f(P(7)))
    """),
    ("B2_unknown_field_capture", "unknown field", """\
        class P:
            n: int
        def f(x) -> int:
            match x:
                case P(q=y):
                    return y
                case _:
                    return 0
        print(f(P(7)))
    """),
    ("B2_duplicate_capture_name", "duplicate capture", """\
        class Q:
            a: int
            b: int
        def f(x) -> int:
            match x:
                case Q(a=y, b=y):
                    return y
                case _:
                    return 0
        print(f(Q(1, 2)))
    """),
    ("B2_class_pattern_with_guard", "match guard", """\
        class P:
            n: int
        def f(x) -> int:
            match x:
                case P(n=y) if y > 3:
                    return 1
                case _:
                    return 0
        print(f(P(7)))
    """),
    ("B2_capture_conflicts_with_param", "conflicts with existing", """\
        class P:
            n: int
        def f(x, y) -> int:
            match x:
                case P(n=y):
                    return y
            return 0
        print(f(P(7), 99))
    """),
    # B3 sibling: bare slice key on dict[str, int]
    ("B3_bare_slice_key_on_dict", "slice key", """\
        d: dict[str, int] = {"a": 1}
        print(d[0:2])
    """),
    # B4: comprehension-target scope leak
    ("B4_mod_comp_target_leak", "unknown name: q", """\
        xs = [q for q in range(3)]
        print(q)
    """),
    ("B4_fn_comp_target_leak", "unknown name: q", """\
        def f():
            xs = [q for q in range(3)]
            return q
        print(f())
    """),
    ("B4_fn_reads_mod_comp_target", "unknown name: q", """\
        xs = [q for q in range(3)]
        def f():
            return q
        print(f())
    """),
    ("B4_unpack_comp_target_leak", "unknown name: a", """\
        xs = [a + b for a, b in [(1, 2)]]
        print(a)
    """),
    # B5: dict[str, Json] non-Json stores, list[Json] elem bail, typed dict mismatch
    ("B5_dict_str_json_int_lit_and_list_store", "Json", """\
        def f():
            return 1
        d: dict[str, Json] = {"a": 0}
        d["a"] = [f()]
        print(d["a"])
    """),
    ("B5_dict_str_json_empty_then_list_store", "Json", """\
        def f():
            return 1
        d: dict[str, Json] = {}
        d["a"] = [f()]
        print(d["a"])
    """),
    ("B5_list_json_elem_type_kept", "elem type", """\
        def f():
            return 1
        xs: list[Json] = [[f()]]
        print(xs)
    """),
    ("B5_dict_str_str_int_value", "str", """\
        d: dict[str, str] = {}
        d["a"] = 42
        print(d["a"])
    """),
    ("B5_dict_str_int_float_value", "dict int value", """\
        d: dict[str, int] = {}
        d["a"] = 1.5
        print(d["a"])
    """),
    ("B5_json_int_on_plain_int", "json arg", """\
        print(json_int(5))
    """),
    # B6: kind-changing module & function re-annotation
    ("B6_mod_reann_int_to_str", "re-annotating module global", """\
        a = 1
        a: str = "x"
        print(a)
    """),
    ("B6_mod_reann_ann_int_to_str", "re-annotating module global", """\
        a: int = 1
        a: str = "x"
        print(a)
    """),
    ("B6_mod_reann_list_to_str", "re-annotating module global", """\
        a = [1]
        a: str = "x"
        print(a)
    """),
    ("B6_mod_reann_list_int_to_list_str", "re-annotating module global", """\
        a: list[int] = [1]
        a: list[str] = ["x"]
        print(len(a))
    """),
    ("B6_fn_reann_float_to_int", "re-annotating local", """\
        def f():
            x: float = 1.5
            x: int = 2
            return x
        print(f())
    """),
    # B7 sibling: str.join of rawstr
    ("B7_join_of_str_refused", "str.join() of a str", """\
        s = "abc"
        print(",".join(s))
    """),
    # B9: module-level typed container / scalar globals reused as loop targets
    ("B9_list_int_for_target", "slot of another kind", """\
        q: list[int] = [1]
        acc = 0
        for q in [1, 2]:
            acc += 1
        print(acc, q)
    """),
    ("B9_list_int_enumerate_target", "slot of another kind", """\
        q: list[int] = [1]
        for i, q in enumerate([1, 2]):
            print(i, q)
    """),
    ("B9_list_str_for_target", "slot of another kind", """\
        q: list[str] = ["a"]
        for q in ["x", "y"]:
            print(q)
    """),
    ("B9_float_for_target", "slot of another kind", """\
        q: float = 1.5
        for q in [1, 2]:
            print(q)
    """),
    ("B9_dict_for_target", "slot of another kind", """\
        q: dict[str, int] = {}
        for q in [{"a": 1}]:
            print(q)
    """),
    ("B9_tuple_unpack_typed_target", "is typed", """\
        q: list[int] = [1]
        for q, r in [(1, 2)]:
            print(q, r)
    """),
    # B10: statically-known non-int/non-bool keys on dynamic sequences
    ("B10_dyn_list_str_lit_read", "indices must be integers", """\
        xs = [10, 20, 30]
        print(xs["ab"])
    """),
    ("B10_dyn_tuple_str_lit_read", "indices must be integers", """\
        xs = (10, 20, 30)
        print(xs["ab"])
    """),
    ("B10_dyn_list_str_var_read", "indices must be integers", """\
        xs = [10, 20, 30]
        k = "ab"
        print(xs[k])
    """),
    ("B10_dyn_list_str_expr_read", "indices must be integers", """\
        xs = [10, 20, 30]
        k: str = "a"
        print(xs[k + "b"])
    """),
    ("B10_dyn_list_none_read", "indices must be integers", """\
        xs = [10, 20, 30]
        print(xs[None])
    """),
    ("B10_dyn_list_none_var_read", "indices must be integers", """\
        xs = [10, 20, 30]
        k = None
        print(xs[k])
    """),
    ("B10_dyn_list_float_read", "indices must be integers", """\
        xs = [10, 20, 30]
        print(xs[1.5])
    """),
    ("B10_dyn_list_container_key_read", "indices must be integers", """\
        xs = [10, 20, 30]
        print(xs[[0]])
    """),
    ("B10_dyn_list_str_write", "indices must be integers", """\
        xs = [10, 20, 30]
        xs["ab"] = 99
        print(xs)
    """),
    ("B10_dyn_list_none_write", "indices must be integers", """\
        xs = [10, 20, 30]
        xs[None] = 99
        print(xs)
    """),
    ("B10_dyn_list_float_write", "indices must be integers", """\
        xs = [10, 20, 30]
        xs[1.5] = 99
        print(xs)
    """),
    ("B10_dyn_list_str_aug", "indices must be integers", """\
        xs = [10, 20, 30]
        xs["ab"] += 1
        print(xs)
    """),
    ("B10_dyn_list_float_aug", "indices must be integers", """\
        xs = [10, 20, 30]
        xs[1.5] += 1
        print(xs)
    """),
    ("B10_dyn_list_none_aug", "indices must be integers", """\
        xs = [10, 20, 30]
        xs[None] += 1
        print(xs)
    """),
    ("B10_dyn_str_obj_str_key", "indices must be integers", """\
        s: object = "abc"
        print(s["a"])
    """),
    ("B10_strbuf_str_key", "indices must be integers", """\
        def f():
            b: strbuf = strbuf("abc")
            return b["a"]
        print(f())
    """),
    ("B10_keep_typed_list_str_key", "list key type", """\
        xs: list[int] = [10, 20]
        print(xs["a"])
    """),
    ("B10_keep_str_float_key", "str key type", """\
        s = "abc"
        print(s[1.0])
    """),
    # Additional crash-class guards uncovered by the matrix sweep
    ("extra_list_str_aug_int_rhs", "list[str]", """\
        xs: list[str] = ["a", "b"]
        xs[1] += 1
        print(xs[1])
    """),
    ("extra_int_key_dict_get_str_key", "dict.get(key)", """\
        d: dict[int, int] = {1: 2}
        print(d.get("a"))
    """),
    ("extra_typed_list_pop_with_index", "list.pop(index)", """\
        xs: list[int] = [1, 2, 3]
        print(xs.pop(0))
    """),
    ("extra_none_key_str_dict_store", "None cannot be used as str", """\
        d: dict[str, int] = {"a": 1}
        d[None] = 2
        print(len(d))
    """),
    # wave 7: a statically known list, dict or set is no needle for a
    # typed dict's membership test - py's _refuse_unhashable_item. The
    # rawdict probes answered a constant False (and `not in` a True)
    ("wave7_list_literal_needle", "unhashable type: 'list'", """\
        d: dict[str, int] = {"a": 1}
        print([1] in d)
    """),
    ("wave7_dict_literal_needle", "unhashable type: 'dict'", """\
        d: dict[int, int] = {1: 1}
        print({} in d)
    """),
    ("wave7_list_comprehension_needle", "unhashable type: 'list'", """\
        d: dict[str, int] = {"a": 1}
        print([x for x in [1]] in d)
    """),
    ("wave7_typed_list_needle", "unhashable type: 'list'", """\
        d: dict[str, int] = {"a": 1}
        xs: list[int] = [1]
        print(xs in d)
    """),
    ("wave7_typed_dict_needle", "unhashable type: 'dict'", """\
        d: dict[int, int] = {1: 1}
        e: dict[int, int] = {1: 1}
        print(e in d)
    """),
    ("wave7_not_in_literal_needle", "unhashable type: 'list'", """\
        d: dict[str, int] = {"a": 1}
        print([1] not in d)
    """),
    # ... and no key of a typed dict's operation either (py's
    # _refuse_unhashable_item at _rawdict_key_call_tv and the 1-arg get
    # arm): the tag check said "expected str key" at run time
    ("wave7_typed_pop_list_key", "unhashable type: 'list'", """\
        d: dict[str, int] = {"a": 1}
        print(d.pop([1]))
    """),
    ("wave7_typed_get_list_key", "unhashable type: 'list'", """\
        d: dict[str, int] = {"a": 1}
        print(d.get([1]))
    """),
    ("wave7_typed_sub_list_key", "unhashable type: 'list'", """\
        d: dict[str, int] = {"a": 1}
        print(d[[1]])
    """),
    ("wave7_typed_store_list_key", "unhashable type: 'list'", """\
        d: dict[str, int] = {"a": 1}
        d[[1]] = 2
    """),
    ("wave7_typed_count_list_key", "unhashable type: 'list'", """\
        d: dict[str, int] = {"a": 1}
        d[[1]] = d.get([1], 0) + 1
    """),
]


@pytest.mark.parametrize("name,expected_msg,raw", REFUSE_CASES,
                         ids=[c[0] for c in REFUSE_CASES])
def test_refused_regressions_exit_3(name, expected_msg, raw):
    src = textwrap.dedent(raw)
    res = _run_rust_conv(src)
    assert res.returncode == 3, (
        f"{name}: expected exit 3 refusal, got rc={res.returncode}\n"
        f"stderr={res.stderr!r}\nstdout_head={res.stdout[:200]!r}"
    )
    assert expected_msg in res.stderr, (
        f"{name}: expected {expected_msg!r} in stderr, got {res.stderr!r}"
    )
