"""Regression tests for definite-assignment (_bind_checks) edge cases and
statement-walker consistency across _collect_rebound_names, rebound_names,
and find_returns.

Each program is checked against real CPython on both compiled planes
(Python `silu build` and self-hosted `siluc1`), and against the Rust oracle
(`silu-conv`):
  - For maybe-unbound cases: CPython raises UnboundLocalError / NameError,
    both compiled planes panic with the same exception at run time, and
    `silu-conv` refuses loudly (never silently emits broken IR).
  - For matching-output cases: both compiled planes produce CPython's exact
    stdout, and `silu-conv` either refuses loudly or produces CPython's
    exact stdout when compiled and run.
"""

import os
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILUC1 = os.path.join(REPO, "siluc1")
RUST_CONV = os.path.join(
    REPO, "reference", "rust", "target", "debug", "silu-conv"
)


_SILUC1_READY = False
_RUST_READY = False


def _ensure_siluc1():
    global _SILUC1_READY
    if _SILUC1_READY:
        return
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build

    selfhost_build.ensure_siluc()
    _SILUC1_READY = True


def _ensure_rust():
    global _RUST_READY
    if _RUST_READY:
        return
    sys.path.insert(0, os.path.join(REPO, "reference"))
    import diff_harness as dh

    assert dh._ensure_planes({"rustconv"}, [])
    _RUST_READY = True


def _cpython(src: str):
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "p.py")
        with open(p, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, p],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return r.returncode, r.stdout, r.stderr


def _pybuild_run(src: str):
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "p.si")
        bin_ = os.path.join(td, "p")
        with open(p, "w", encoding="utf-8") as h:
            h.write(src)
        b = subprocess.run(
            [sys.executable, "-m", "silu", "build", p, "-o", bin_],
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=300,
        )
        if b.returncode != 0:
            return None, b.stdout, b.stderr
        r = subprocess.run(
            [bin_], capture_output=True, text=True, timeout=60
        )
        return r.returncode, r.stdout, r.stderr


def _siluc1_run(src: str):
    _ensure_siluc1()
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "p.ll")
        bin_ = os.path.join(td, "p")
        b = subprocess.run(
            [SILUC1],
            input=src,
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=300,
        )
        if b.returncode != 0:
            return None, b.stdout, b.stderr
        with open(ll, "w", encoding="utf-8") as h:
            h.write(b.stdout)
        c = subprocess.run(
            ["clang", "-O0", ll, "-lm", "-o", bin_],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if c.returncode != 0:
            return None, c.stdout, "clang: " + c.stderr
        r = subprocess.run(
            [bin_], capture_output=True, text=True, timeout=60
        )
        return r.returncode, r.stdout, r.stderr


def _rust_conv_run(src: str):
    """Run silu-conv; returns ('refused', stderr) if silu-conv refuses loudly,
    or ('ran', (rc, stdout, stderr)) if it emits .ll and runs."""
    _ensure_rust()
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "p.si")
        ll = os.path.join(td, "p.ll")
        bin_ = os.path.join(td, "p")
        with open(p, "w", encoding="utf-8") as h:
            h.write(src)
        b = subprocess.run(
            [RUST_CONV, p],
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=120,
        )
        if b.returncode != 0:
            return "refused", (b.stderr + b.stdout).strip()
        with open(ll, "w", encoding="utf-8") as h:
            h.write(b.stdout)
        c = subprocess.run(
            ["clang", "-O0", ll, "-lm", "-o", bin_],
            capture_output=True,
            text=True,
            timeout=300,
        )
        assert c.returncode == 0, f"rust emitted invalid .ll: {c.stderr}"
        r = subprocess.run(
            [bin_], capture_output=True, text=True, timeout=60
        )
        return "ran", (r.returncode, r.stdout, r.stderr)


# (id, src, expected_error_fragment) - must panic on pybuild + siluc1 with the
# same exception CPython raises, and silu-conv MUST refuse loudly.
MUST_UNBOUND = [
    # 1. aug_assign RHS not scanned when target is a plain name
    (
        "aug_assign_rhs_unbound",
        "def f(c: bool) -> int:\n"
        "    x = 1\n"
        "    if c:\n"
        "        y = 2\n"
        "    x += y\n"
        "    return x\n"
        "print(f(False))\n",
        "UnboundLocalError",
    ),
    (
        "aug_assign_str_rhs_unbound",
        "def f(c: bool) -> str:\n"
        "    s = 'a'\n"
        "    if c:\n"
        "        t = 'b'\n"
        "    s += t\n"
        "    return s\n"
        "print(f(False))\n",
        "UnboundLocalError",
    ),
    # 2. for over mutated/emptied non-empty literal container
    (
        "for_mutated_list_clear",
        "def f() -> int:\n"
        "    xs = [1, 2]\n"
        "    xs.clear()\n"
        "    for i in xs:\n"
        "        y = i\n"
        "    return y\n"
        "print(f())\n",
        "UnboundLocalError",
    ),
    (
        "for_mutated_list_pop",
        "def f() -> int:\n"
        "    xs = [1]\n"
        "    xs.pop()\n"
        "    for i in xs:\n"
        "        y = i\n"
        "    return y\n"
        "print(f())\n",
        "UnboundLocalError",
    ),
    (
        "for_mutated_list_del",
        "def f() -> int:\n"
        "    xs = [1]\n"
        "    del xs[0]\n"
        "    for i in xs:\n"
        "        y = i\n"
        "    return y\n"
        "print(f())\n",
        "UnboundLocalError",
    ),
    (
        "for_mutated_dict_clear",
        "def f() -> str:\n"
        "    d = {'a': 1}\n"
        "    d.clear()\n"
        "    for k in d:\n"
        "        y = k\n"
        "    return y\n"
        "print(f())\n",
        "UnboundLocalError",
    ),
    (
        "for_mutated_list_passed_to_fn",
        "def wipe(a: list[int]) -> None:\n"
        "    a.clear()\n"
        "def f() -> int:\n"
        "    xs: list[int] = [1, 2]\n"
        "    wipe(xs)\n"
        "    for i in xs:\n"
        "        y = i\n"
        "    return y\n"
        "print(f())\n",
        "UnboundLocalError",
    ),
    (
        "for_mutated_list_aliased",
        "def f() -> int:\n"
        "    xs = [1, 2]\n"
        "    ys = xs\n"
        "    ys.clear()\n"
        "    for i in xs:\n"
        "        y = i\n"
        "    return y\n"
        "print(f())\n",
        "UnboundLocalError",
    ),
    (
        "for_mutated_list_aug_mul_zero",
        "def f() -> int:\n"
        "    xs = [1, 2]\n"
        "    xs *= 0\n"
        "    for i in xs:\n"
        "        y = i\n"
        "    return y\n"
        "print(f())\n",
        "UnboundLocalError",
    ),
    # 3. for with break / continue before body assignment
    (
        "for_break_before_assign",
        "def f(c: bool) -> int:\n"
        "    for i in range(3):\n"
        "        if c:\n"
        "            break\n"
        "        y = i\n"
        "    return y\n"
        "print(f(True))\n",
        "UnboundLocalError",
    ),
    (
        "for_continue_before_assign",
        "def f(c: bool) -> int:\n"
        "    for i in range(3):\n"
        "        if c:\n"
        "            continue\n"
        "        y = i\n"
        "    return y\n"
        "print(f(True))\n",
        "UnboundLocalError",
    ),
    # 4. unbound local read inside match value / or-value pattern
    (
        "match_value_pattern_unbound",
        "class C:\n"
        "    v: int = 1\n"
        "def f(flag: bool, x: int) -> int:\n"
        "    if flag:\n"
        "        c = C()\n"
        "    match x:\n"
        "        case c.v:\n"
        "            return 10\n"
        "        case _:\n"
        "            return 20\n"
        "print(f(False, 1))\n",
        "UnboundLocalError",
    ),
    (
        "match_second_case_value_pattern_unbound",
        "class C:\n"
        "    v: int = 1\n"
        "def f(flag: bool, x: int) -> int:\n"
        "    if flag:\n"
        "        c = C()\n"
        "    match x:\n"
        "        case 99:\n"
        "            return 5\n"
        "        case c.v:\n"
        "            return 10\n"
        "        case _:\n"
        "            return 20\n"
        "print(f(False, 1))\n",
        "UnboundLocalError",
    ),
    # 5. s = s + rhs and ch = s[i] fast paths bypassing _unbound_check
    (
        "str_self_add_fast_path_unbound",
        "def f(c: bool) -> str:\n"
        "    if c:\n"
        "        s = 'a'\n"
        "    s = s + 'b'\n"
        "    return s\n"
        "print(f(False))\n",
        "UnboundLocalError",
    ),
    (
        "str_char_index_fast_path_unbound",
        "def f(c: bool) -> str:\n"
        "    if c:\n"
        "        s = 'ab'\n"
        "    ch = s[0]\n"
        "    return ch\n"
        "print(f(False))\n",
        "UnboundLocalError",
    ),
    (
        "str_char_index_late_module_global",
        "def f() -> str:\n"
        "    ch = s[0]\n"
        "    return ch\n"
        "print(f())\n"
        "s = 'ab'\n",
        "NameError",
    ),
    # 6b. dict_comp / set_comp iterable still reads outer unbound local
    (
        "dict_comp_unbound_iterable",
        "def f(c: bool):\n"
        "    if c:\n"
        "        x = [1, 2]\n"
        "    return {x: x for x in x}\n"
        "print(f(False))\n",
        "UnboundLocalError",
    ),
    (
        "set_comp_unbound_iterable",
        "def f(c: bool):\n"
        "    if c:\n"
        "        x = [1, 2]\n"
        "    return {x for x in x}\n"
        "print(f(False))\n",
        "UnboundLocalError",
    ),
]


# (id, src) - stdout must match CPython on pybuild and siluc1; silu-conv must
# either match CPython or refuse loudly.
MATCH_CPYTHON = [
    # Positive counterparts for _bind_checks bugs 1, 2, 3, 4, 5, 6
    (
        "aug_assign_rhs_bound",
        "def f(c: bool) -> int:\n"
        "    x = 1\n"
        "    if c:\n"
        "        y = 2\n"
        "    x += y\n"
        "    return x\n"
        "print(f(True))\n",
    ),
    (
        "for_immutable_str_literal_runs",
        "def f() -> str:\n"
        "    s = 'ab'\n"
        "    print(len(s))\n"
        "    for c in s:\n"
        "        y = c\n"
        "    return y\n"
        "print(f())\n",
    ),
    (
        "for_break_not_taken",
        "def f(c: bool) -> int:\n"
        "    for i in range(3):\n"
        "        if c:\n"
        "            break\n"
        "        y = i\n"
        "    return y\n"
        "print(f(False))\n",
    ),
    (
        "for_inner_break_does_not_break_outer",
        "def f(c: bool) -> int:\n"
        "    for i in range(2):\n"
        "        for j in range(2):\n"
        "            if c:\n"
        "                break\n"
        "        y = i\n"
        "    return y\n"
        "print(f(True))\n",
    ),
    (
        "match_value_pattern_bound",
        "class C:\n"
        "    v: int = 1\n"
        "def f(flag: bool, x: int) -> int:\n"
        "    if flag:\n"
        "        c = C()\n"
        "    match x:\n"
        "        case c.v:\n"
        "            return 10\n"
        "        case _:\n"
        "            return 20\n"
        "print(f(True, 1), f(True, 2))\n",
    ),
    (
        "str_self_add_and_char_index_bound",
        "def f(c: bool) -> str:\n"
        "    if c:\n"
        "        s = 'a'\n"
        "    s = s + 'b'\n"
        "    ch = s[1]\n"
        "    return s + ':' + ch\n"
        "print(f(True))\n",
    ),
    # 6. dict_comp and set_comp target shadows a maybe-unbound outer local
    (
        "dict_comp_target_shadows_unbound_local",
        "def f(c: bool):\n"
        "    if c:\n"
        "        x = 99\n"
        "    d = {x: x * 2 for x in range(3)}\n"
        "    return d\n"
        "print(f(False))\n",
    ),
    (
        "set_comp_target_shadows_unbound_local",
        "def f(c: bool):\n"
        "    if c:\n"
        "        x = 99\n"
        "    s = {x + 1 for x in range(3)}\n"
        "    return (len(s), 1 in s, 2 in s, 3 in s, 99 in s)\n"
        "print(f(False))\n",
    ),
    # Part 2: _collect_rebound_names covers tuple_assign / multi_assign / match
    (
        "shadow_global_via_tuple_assign",
        "x = 'global_str'\n"
        "def f() -> int:\n"
        "    x, y = 2, 3\n"
        "    return x + y\n"
        "print(f(), x)\n",
    ),
    (
        "shadow_global_via_multi_assign",
        "x = 'global_str'\n"
        "def f() -> int:\n"
        "    x = y = 7\n"
        "    return x + y\n"
        "print(f(), x)\n",
    ),
    (
        "shadow_global_via_match_capture",
        "x = 'global_str'\n"
        "def f(v: int) -> int:\n"
        "    match v:\n"
        "        case x:\n"
        "            return x + 1\n"
        "print(f(4), x)\n",
    ),
    (
        "shadow_global_via_match_body",
        "x = 'global_str'\n"
        "def f(v: int) -> int:\n"
        "    match v:\n"
        "        case 1:\n"
        "            x = 10\n"
        "        case _:\n"
        "            x = 20\n"
        "    return x\n"
        "print(f(1), f(2), x)\n",
    ),
    # Part 2: rebound_names in _infer_function_signatures covers
    # tuple_assign / multi_assign / match (param passed int, rebound to str)
    (
        "param_rebound_via_tuple_assign",
        "def f(x):\n"
        "    x, y = 'hi', '!'\n"
        "    return x + y\n"
        "print(f(1))\n",
    ),
    (
        "param_rebound_via_multi_assign",
        "def f(x):\n"
        "    x = y = 'hi'\n"
        "    return x + y\n"
        "print(f(1))\n",
    ),
    (
        "param_rebound_via_match_capture",
        "def f(x, s: str):\n"
        "    match s:\n"
        "        case x:\n"
        "            return x + '!'\n"
        "print(f(1, 'ok'))\n",
    ),
    (
        "param_rebound_via_match_body",
        "def f(x, n: int):\n"
        "    match n:\n"
        "        case 1:\n"
        "            x = 'one'\n"
        "        case _:\n"
        "            x = 'other'\n"
        "    return x\n"
        "print(f(1, 1), f(2, 9))\n",
    ),
    # Part 2: find_returns in _infer_function_signatures covers match
    (
        "find_returns_mixed_match_and_fallthrough",
        "def f(n: int):\n"
        "    match n:\n"
        "        case 1:\n"
        "            return 'hi'\n"
        "    return 10\n"
        "print(f(1), f(2))\n",
    ),
    (
        "find_returns_all_inside_match",
        "def f(n: int):\n"
        "    match n:\n"
        "        case 1:\n"
        "            return 10\n"
        "        case _:\n"
        "            return 20\n"
        "print(f(1), f(2))\n",
    ),
    (
        "find_returns_mixed_inside_match",
        "def f(n: int):\n"
        "    match n:\n"
        "        case 1:\n"
        "            return 10\n"
        "        case _:\n"
        "            return 'twenty'\n"
        "print(f(1), f(2))\n",
    ),
]


@pytest.mark.parametrize(
    "case_id,src,expected_err",
    MUST_UNBOUND,
    ids=[c[0] for c in MUST_UNBOUND],
)
def test_unbound_edge_panics_and_rust_refuses(case_id, src, expected_err):
    cp_rc, _cp_out, cp_err = _cpython(src)
    assert cp_rc != 0 and expected_err in cp_err, (
        f"CPython sanity check failed for {case_id}: rc={cp_rc}, err={cp_err!r}"
    )

    for plane_name, runner in (("pybuild", _pybuild_run), ("siluc1", _siluc1_run)):
        rc, out, err = runner(src)
        assert rc is not None, f"{plane_name} failed to build {case_id}: {err}"
        assert rc != 0, (
            f"{plane_name} silently exited 0 on {case_id}; stdout={out!r}"
        )
        assert expected_err in (err + out), (
            f"{plane_name} expected {expected_err!r} on {case_id}, "
            f"got out={out!r}, err={err!r}"
        )

    status, payload = _rust_conv_run(src)
    assert status == "refused", (
        f"silu-conv must refuse maybe-unbound {case_id} loudly, "
        f"instead ran with {payload!r}"
    )
    assert "may be read before any statement that assigns" in payload, (
        f"silu-conv refused {case_id} for an unexpected reason: {payload!r}"
    )


@pytest.mark.parametrize(
    "case_id,src",
    MATCH_CPYTHON,
    ids=[c[0] for c in MATCH_CPYTHON],
)
def test_bind_and_walker_edges_match_cpython(case_id, src):
    cp_rc, cp_out, cp_err = _cpython(src)
    assert cp_rc == 0, f"CPython failed on {case_id}: {cp_err}"

    for plane_name, runner in (("pybuild", _pybuild_run), ("siluc1", _siluc1_run)):
        rc, out, err = runner(src)
        assert rc == 0, (
            f"{plane_name} failed on {case_id}: rc={rc}, out={out!r}, err={err!r}"
        )
        assert out == cp_out, (
            f"{plane_name} mismatch on {case_id}: got {out!r}, expected {cp_out!r}"
        )

    status, payload = _rust_conv_run(src)
    if status == "ran":
        rc, out, err = payload
        assert rc == 0 and out == cp_out, (
            f"silu-conv produced wrong runtime result on {case_id}: "
            f"rc={rc}, out={out!r}, err={err!r}, expected={cp_out!r}"
        )
    elif case_id in (
        "dict_comp_target_shadows_unbound_local",
        "set_comp_target_shadows_unbound_local",
    ):
        assert "may be read before any statement that assigns" not in payload, (
            f"silu-conv falsely flagged shadowed comp target on {case_id}: "
            f"{payload!r}"
        )


def test_match_or_value_pattern_unbound_on_pybuild():
    """Or-patterns (`case 99 | c.v:`) are parsed by the Python front end;
    `_note_pattern_reads` descends into `match_or` so an unbound local
    inside an alternative raises UnboundLocalError."""
    src = (
        "class C:\n"
        "    v: int = 1\n"
        "def f(flag: bool, x: int) -> int:\n"
        "    if flag:\n"
        "        c = C()\n"
        "    match x:\n"
        "        case 99 | c.v:\n"
        "            return 10\n"
        "        case _:\n"
        "            return 20\n"
        "print(f(False, 1))\n"
    )
    cp_rc, _cp_out, cp_err = _cpython(src)
    assert cp_rc != 0 and "UnboundLocalError" in cp_err
    rc, out, err = _pybuild_run(src)
    assert rc is not None and rc != 0
    assert "UnboundLocalError" in (err + out), (out, err)

