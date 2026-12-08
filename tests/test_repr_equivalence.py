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
if REPO not in sys.path:
    sys.path.insert(0, REPO)

import tools.selfhost_build as _shb  # noqa: E402

SILUC1 = _shb.SILUC1_BIN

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
    (
        "list_float_and_str_operations",
        'fs: list[float] = [1.5, 2.5, 3.5]\n'
        'fs.append(4.5)\n'
        'p: float = fs.pop()\n'
        'ws: list[str] = ["alpha", "你好"]\n'
        'ws.append("z")\n'
        'w: str = ws.pop()\n'
        'print(p, len(fs), fs[0], fs[-1], fs[1:3], str(fs))\n'
        'print(w, len(ws), ws[0], ws[1], "你好" in ws, "x" in ws, repr(ws))\n',
        'fs = [1.5, 2.5, 3.5]\n'
        'fs.append(4.5)\n'
        'p = fs.pop()\n'
        'ws = ["alpha", "你好"]\n'
        'ws.append("z")\n'
        'w = ws.pop()\n'
        'print(p, len(fs), fs[0], fs[-1], fs[1:3], str(fs))\n'
        'print(w, len(ws), ws[0], ws[1], "你好" in ws, "x" in ws, repr(ws))\n',
    ),
    (
        "dict_int_int_and_items_pairs",
        'di: dict[int, int] = {1: 10, 2: 20}\n'
        'di[1] += 5\n'
        'print(di.get(1), di.get(9, -1), di.setdefault(3, 30), 2 in di, 9 in di)\n'
        'for pair in di.items():\n'
        '    print(pair, isinstance(pair, tuple))\n'
        'for k, v in di.items():\n'
        '    print(k, v)\n'
        'ds: dict[str, float] = {"x": 1.25, "y": 2.5}\n'
        'for pair2 in ds.items():\n'
        '    print(pair2, isinstance(pair2, tuple))\n'
        'print(di.pop(2, -1), str(di), repr(di))\n',
        'di = {1: 10, 2: 20}\n'
        'di[1] += 5\n'
        'print(di.get(1), di.get(9, -1), di.setdefault(3, 30), 2 in di, 9 in di)\n'
        'for pair in di.items():\n'
        '    print(pair, isinstance(pair, tuple))\n'
        'for k, v in di.items():\n'
        '    print(k, v)\n'
        'ds = {"x": 1.25, "y": 2.5}\n'
        'for pair2 in ds.items():\n'
        '    print(pair2, isinstance(pair2, tuple))\n'
        'print(di.pop(2, -1), str(di), repr(di))\n',
    ),
    (
        "truthiness_containers_and_nan",
        'xs: list[int] = [1]\n'
        'xe: list[int] = []\n'
        'd: dict[str, int] = {"a": 1}\n'
        'de: dict[str, int] = {}\n'
        's: str = "x"\n'
        'se: str = ""\n'
        'nan: float = float("nan")\n'
        'z: float = 0.0\n'
        'print(1 if xs else 0, 1 if xe else 0, 1 if d else 0, 1 if de else 0)\n'
        'print(1 if s else 0, 1 if se else 0, 1 if nan else 0, 1 if z else 0)\n'
        'print(not nan, not z, nan and 7, z or 9)\n',
        'box = [[1], [], {"a": 1}, {}, "x", "", float("nan"), 0.0]\n'
        'xs = box[0]\nxe = box[1]\nd = box[2]\nde = box[3]\n'
        's = box[4]\nse = box[5]\nnan = box[6]\nz = box[7]\n'
        'print(1 if xs else 0, 1 if xe else 0, 1 if d else 0, 1 if de else 0)\n'
        'print(1 if s else 0, 1 if se else 0, 1 if nan else 0, 1 if z else 0)\n'
        'print(not nan, not z, nan and 7, z or 9)\n',
    ),
    (
        "isinstance_multi_type_tuples",
        'i: int = 5\nf: float = 1.5\ns: str = "hi"\nb: bool = True\n'
        'xs: list[int] = [1, 2]\nd: dict[str, int] = {"a": 1}\n'
        'print(isinstance(i, (int, str)), isinstance(i, (float, str)))\n'
        'print(isinstance(f, (int, float)), isinstance(f, (int, str)))\n'
        'print(isinstance(s, (str, int)), isinstance(s, (int, float)))\n'
        'print(isinstance(b, (bool, str)), isinstance(b, (int, str)), isinstance(b, (float, str)))\n'
        'print(isinstance(xs, (list, tuple)), isinstance(xs, (dict, str)))\n'
        'print(isinstance(d, (dict, list)), isinstance(d, (list, str)))\n',
        'box = [5, 1.5, "hi", True, [1, 2], {"a": 1}]\n'
        'i = box[0]\nf = box[1]\ns = box[2]\nb = box[3]\nxs = box[4]\nd = box[5]\n'
        'print(isinstance(i, (int, str)), isinstance(i, (float, str)))\n'
        'print(isinstance(f, (int, float)), isinstance(f, (int, str)))\n'
        'print(isinstance(s, (str, int)), isinstance(s, (int, float)))\n'
        'print(isinstance(b, (bool, str)), isinstance(b, (int, str)), isinstance(b, (float, str)))\n'
        'print(isinstance(xs, (list, tuple)), isinstance(xs, (dict, str)))\n'
        'print(isinstance(d, (dict, list)), isinstance(d, (list, str)))\n',
    ),
    (
        "if_expr_mixed_and_int64_bounds",
        'def id_any(x):\n    return x\n'
        'a: int = 1\nf: float = 2.5\ns: str = "abc"\n'
        'r1 = a if True else f\n'
        'r2 = f if False else s\n'
        'r3 = f if False else None\n'
        'mx: int = (1 << 62) + ((1 << 62) - 1)\n'
        'mn: int = -mx - 1\n'
        'print(r1, isinstance(r1, int), r2, r3)\n'
        'print(int(mx), int(id_any(mx)), int(id_any(mn)))\n',
        'def id_any(x):\n    return x\n'
        'box = [1, 2.5, "abc"]\n'
        'a = box[0]\nf = box[1]\ns = box[2]\n'
        'r1 = a if True else f\n'
        'r2 = f if False else s\n'
        'r3 = f if False else None\n'
        'mx = (1 << 62) + ((1 << 62) - 1)\n'
        'mn = -mx - 1\n'
        'print(r1, isinstance(r1, int), r2, r3)\n'
        'print(int(mx), int(id_any(mx)), int(id_any(mn)))\n',
    ),
    (
        "str_aug_repeat_and_char_pool",
        'def grow(s: str, n: int) -> str:\n'
        '    s *= n\n'
        '    s += "!"\n'
        '    return s\n'
        'src: str = "ab"\n'
        'c: str = src[0]\n'
        'c += "x"\n'
        't: str = "aé"\n'
        't = "éa"\n'
        'print(grow("hi", 3), grow("hi", 0), c, src[0], t[0], t[1])\n',
        'def grow(s, n):\n'
        '    s *= n\n'
        '    s += "!"\n'
        '    return s\n'
        'box = ["ab", "aé", "hi", 3, 0]\n'
        'src = box[0]\n'
        'c = src[0]\n'
        'c += "x"\n'
        't = box[1]\n'
        't = "éa"\n'
        'print(grow(box[2], box[3]), grow(box[2], box[4]), c, src[0], t[0], t[1])\n',
    ),
    (
        "for_and_comp_tuple_unpacking",
        'pairs = [(1, 2), (3, 4), (5, 6)]\n'
        'xs: list[int] = [10, 20, 30]\n'
        'acc: int = 0\n'
        'for a, b in pairs:\n'
        '    acc += a * 10 + b\n'
        'eacc: int = 0\n'
        'for idx, val in enumerate(xs):\n'
        '    eacc += idx * 100 + val\n'
        'lc = [a + b for a, b in pairs]\n'
        'dc = {a: b * 2 for a, b in pairs}\n'
        'print(acc, eacc, lc, dc[1], dc[5])\n',
        'pairs = [(1, 2), (3, 4), (5, 6)]\n'
        'xs = [10, 20, 30]\n'
        'acc = 0\n'
        'for a, b in pairs:\n'
        '    acc += a * 10 + b\n'
        'eacc = 0\n'
        'for idx, val in enumerate(xs):\n'
        '    eacc += idx * 100 + val\n'
        'lc = [a + b for a, b in pairs]\n'
        'dc = {a: b * 2 for a, b in pairs}\n'
        'print(acc, eacc, lc, dc[1], dc[5])\n',
    ),
    (
        "conditional_binding_and_match_guards",
        'def f(n: int) -> int:\n'
        '    for i in range(n):\n'
        '        pass\n'
        '    return i\n'
        'def g(n: int) -> list:\n'
        '    if n:\n'
        '        x: int = 99\n'
        '    return [x for x in range(3)]\n'
        'def classify(v: int) -> str:\n'
        '    match v:\n'
        '        case 0:\n'
        '            r: str = "zero"\n'
        '        case m if m > 10:\n'
        '            r = "big"\n'
        '        case _:\n'
        '            r = "small"\n'
        '    return r\n'
        'print(f(4), g(0), g(1), classify(0), classify(42), classify(5))\n',
        'def f(n):\n'
        '    for i in range(n):\n'
        '        pass\n'
        '    return i\n'
        'def g(n):\n'
        '    if n:\n'
        '        x = 99\n'
        '    return [x for x in range(3)]\n'
        'def classify(v):\n'
        '    match v:\n'
        '        case 0:\n'
        '            r = "zero"\n'
        '        case m if m > 10:\n'
        '            r = "big"\n'
        '        case _:\n'
        '            r = "small"\n'
        '    return r\n'
        'print(f(4), g(0), g(1), classify(0), classify(42), classify(5))\n',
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


_SILUC1_READY = False


def _ensure_siluc1():
    """Fresh siluc1 rebuilt from all converter/frontend sources (never stale)."""
    global _SILUC1_READY
    if not _SILUC1_READY:
        _shb.ensure_siluc()
        _SILUC1_READY = True


def _run_siluc1(tmp_path, tag, src):
    _ensure_siluc1()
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
    assert _run_siluc1(tmp_path, f"{name}_typed", typed_src) == cpy_t
    assert _run_siluc1(tmp_path, f"{name}_untyped", untyped_src) == cpy_u
