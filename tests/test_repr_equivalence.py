"""Representation-independence gate: typed annotations must never change semantics.

Silu's core architectural promise is that adding or removing type annotations
(int/float/bool/str/list[T]/dict[K,V]) selects machine representation without
silently altering observable behavior. Each pair below runs both the annotated
and unannotated programs on both compiled planes (pybuild and siluc1) and
verifies identical stdout matching real CPython.
"""

import os
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILUC1 = os.path.join(REPO, "siluc1")

# (name, typed_source, untyped_source)
PAIRS = [
    (
        "scalar_arithmetic_and_casts",
        'a: int = 7\nb: int = 3\nf: float = 1.5\nflag: bool = True\n'
        'print(a + b, a - b, a * b, a // b, a % b, a / b)\n'
        'print(f + flag, float(flag), float(False), int(f), int(flag))\n',
        'box = [7, 3, 1.5, True, "x"]\n'
        'a = box[0]\nb = box[1]\nf = box[2]\nflag = box[3]\n'
        'print(a + b, a - b, a * b, a // b, a % b, a / b)\n'
        'print(f + flag, float(flag), float(False), int(f), int(flag))\n',
    ),
    (
        "numeric_parsing_and_float_repr",
        'si: str = "1_000"\nsx: str = "0x_1F"\nsf: str = ".5_5"\n'
        'f1: float = 1e15\nf2: float = 1e16\nf3: float = 1e-320\n'
        'print(int(si), int(sx, 0), float(sf))\n'
        'print(f1, f2, f3, str(f1), repr(f3))\n',
        'box = ["1_000", "0x_1F", ".5_5", 1e15, 1e16, 1e-320, 0]\n'
        'si = box[0]\nsx = box[1]\nsf = box[2]\n'
        'f1 = box[3]\nf2 = box[4]\nf3 = box[5]\n'
        'print(int(si), int(sx, 0), float(sf))\n'
        'print(f1, f2, f3, str(f1), repr(f3))\n',
    ),
    (
        "str_ops_repeat_slice_utf8",
        's: str = "你好ab"\nn: int = 3\n'
        'print(len(s), s[0], s[-1], s[1:3], s + "!", s * n, n * s, s * 0)\n'
        'print(s.find("好"), s.find("a", 1, 4), s.rfind("b"))\n'
        'print(s.startswith("你好"), s.endswith("ab"), s.count("a"), repr(s))\n',
        'box = ["你好ab", 3, 0.0]\n'
        's = box[0]\nn = box[1]\n'
        'print(len(s), s[0], s[-1], s[1:3], s + "!", s * n, n * s, s * 0)\n'
        'print(s.find("好"), s.find("a", 1, 4), s.rfind("b"))\n'
        'print(s.startswith("你好"), s.endswith("ab"), s.count("a"), repr(s))\n',
    ),
    (
        "list_int_operations",
        'xs: list[int] = [10, 20, 30]\n'
        'xs.append(40)\ndel xs[1]\n'
        'print(len(xs), xs[0], xs[-1], 30 in xs, 99 in xs, xs.pop())\n'
        'print(xs, str(xs), repr(xs), xs[0:2])\n',
        'xs = [10, 20, 30]\n'
        'xs.append(40)\ndel xs[1]\n'
        'print(len(xs), xs[0], xs[-1], 30 in xs, 99 in xs, xs.pop())\n'
        'print(xs, str(xs), repr(xs), xs[0:2])\n',
    ),
    (
        "dict_str_int_operations",
        'd: dict[str, int] = {"a": 1, "b": 2}\n'
        'd["a"] += 10\n'
        'print(len(d), d["a"], d.get("a"), d.get("z"), d.get("z", 9))\n'
        'print(d.setdefault("b", 99), d.setdefault("c", 3), "c" in d)\n'
        'print(d.pop("a", 0), d.pop("zz", -1), str(d), repr(d))\n',
        'd = {"a": 1, "b": 2}\n'
        'd["a"] += 10\n'
        'print(len(d), d["a"], d.get("a"), d.get("z"), d.get("z", 9))\n'
        'print(d.setdefault("b", 99), d.setdefault("c", 3), "c" in d)\n'
        'print(d.pop("a", 0), d.pop("zz", -1), str(d), repr(d))\n',
    ),
    (
        "dict_str_str_2arg_operations",
        'd: dict[str, str] = {"a": "alpha", "b": "beta"}\n'
        'd["a"] += "!"\n'
        'print(len(d), d["a"], d.get("a", ""), d.get("z", "def"))\n'
        'print(d.setdefault("b", "x"), d.setdefault("c", "gamma"), "c" in d)\n'
        'print(d.pop("a", ""), d.pop("zz", "none"), str(d), repr(d))\n',
        'd = {"a": "alpha", "b": "beta"}\n'
        'd["a"] += "!"\n'
        'print(len(d), d["a"], d.get("a", ""), d.get("z", "def"))\n'
        'print(d.setdefault("b", "x"), d.setdefault("c", "gamma"), "c" in d)\n'
        'print(d.pop("a", ""), d.pop("zz", "none"), str(d), repr(d))\n',
    ),
    (
        "function_returns_and_fstrings",
        'def pick(x: int) -> int:\n'
        '    if x > 0:\n        return x * 2\n'
        '    return -x\n'
        'v: int = pick(5)\nw: int = pick(-3)\n'
        'print(v, w, f"v={v} w={w}")\n',
        'def pick(x):\n'
        '    if x > 0:\n        return x * 2\n'
        '    return -x\n'
        'v = pick(5)\nw = pick(-3)\n'
        'print(v, w, f"v={v} w={w}")\n',
    ),
]


def _run_pybuild(tmp_path, tag, src):
    p = tmp_path / f"{tag}.si"
    b = tmp_path / f"{tag}_py"
    p.write_text(src)
    r = subprocess.run(
        [sys.executable, "-m", "silu", "build", str(p), "-o", str(b)],
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=180,
    )
    assert r.returncode == 0, f"pybuild failed on {tag}: {r.stderr[-400:]}"
    run = subprocess.run([str(b)], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, f"pybuild run failed on {tag}: {run.stdout}{run.stderr}"
    return run.stdout


def _run_siluc1(tmp_path, tag, src):
    ll = tmp_path / f"{tag}.ll"
    b = tmp_path / f"{tag}_si"
    r = subprocess.run(
        [SILUC1], input=src, capture_output=True, text=True, cwd=REPO, timeout=180
    )
    assert r.returncode == 0, f"siluc1 failed on {tag}: {r.stderr[-400:]}"
    ll.write_text(r.stdout)
    c = subprocess.run(
        ["clang", "-O1", str(ll), "-o", str(b), "-lm"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert c.returncode == 0, f"clang failed on {tag}: {c.stderr[-400:]}"
    run = subprocess.run([str(b)], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, f"siluc1 run failed on {tag}: {run.stdout}{run.stderr}"
    return run.stdout


@pytest.mark.parametrize("name,typed_src,untyped_src", PAIRS, ids=[p[0] for p in PAIRS])
def test_typed_and_untyped_match_cpython(tmp_path, name, typed_src, untyped_src):
    cpy_t = subprocess.run(
        [sys.executable, "-c", typed_src], capture_output=True, text=True, check=True
    ).stdout
    cpy_u = subprocess.run(
        [sys.executable, "-c", untyped_src], capture_output=True, text=True, check=True
    ).stdout
    assert cpy_t == cpy_u, f"probe bug: CPython differs between typed/untyped for {name}"

    assert _run_pybuild(tmp_path, f"{name}_typed", typed_src) == cpy_t
    assert _run_pybuild(tmp_path, f"{name}_untyped", untyped_src) == cpy_u
    if os.path.exists(SILUC1):
        assert _run_siluc1(tmp_path, f"{name}_typed", typed_src) == cpy_t
        assert _run_siluc1(tmp_path, f"{name}_untyped", untyped_src) == cpy_u
