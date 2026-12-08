"""Wave 4 Group-A soundness gate.

Covers all 7 verified soundness fixes across CPython (or `silu interpret`
for Silu record classes / Json), `pybuild`, and `siluc1`, plus real ASan
runs via `tools/asan_run.py` for string list repetition and RAWSTR-to-OBJ
loop boxing:

1. Constant `x << C` (1..63) overflow checks + runtime `1 << 63` overflow
   (removing the buggy `is_min` wrap while preserving `(-1) << 63`).
2. Typed list repetition `[f()] * count`: single left-to-right evaluation
   before `count`, plus `list[str]`, `list[Json]`, and `list[Inst]` repeat.
3. Dynamic attribute assignment evaluation order (`get_obj().x = get_val()`).
4. Augmented attribute assignment receiver single-evaluation
   (`get_box().x += delta`, `boxes[idx()].x += delta`, `b.x += call()`).
5. Typed dict slice-key lookup single-evaluation (`d[mk(True)[0:2]]`).
6. Keyword argument evaluation order in static functions, dynamic functions,
   and class constructors.
7. `for` loop target collisions with existing differently-typed variables
   (dynamic promotion for unannotated tuple targets, boxing into `OBJ`,
   compile-time `TypeError` for incompatible annotated typed targets).
"""

import ast
import json
import os
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILUC1 = os.path.join(REPO, "siluc1")
sys.path.insert(0, REPO)

from silu.ir_generator import SiluIRGenerator  # noqa: E402
from silu.typed_codegen import TypedCodegen  # noqa: E402


def _ensure_siluc1():
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build

    selfhost_build.ensure_siluc()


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
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, "-m", "silu", "interpret", path],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=60,
        )
    return r.returncode, r.stdout, r.stderr


def _run_ll(ll_text: str):
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "p.ll")
        bin_ = os.path.join(td, "p")
        with open(ll, "w") as h:
            h.write(ll_text)
        c = subprocess.run(
            ["clang", "-O1", ll, "-lm", "-o", bin_],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if c.returncode != 0:
            return None, "clang: " + c.stderr.strip().split("\n")[-1], ""
        r = subprocess.run([bin_], capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout, r.stdout + r.stderr


def _pybuild(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        bin_ = os.path.join(td, "p")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, "-m", "silu", "build", path, "-o", bin_],
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=300,
        )
        if r.returncode != 0:
            msg = (r.stderr + r.stdout).strip().split("\n")[-1]
            return None, msg, r.stderr + r.stdout
        r = subprocess.run([bin_], capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout, r.stdout + r.stderr


def _siluc1(src: str):
    _ensure_siluc1()
    r = subprocess.run(
        [SILUC1],
        input=src,
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=600,
    )
    if r.returncode != 0:
        msg = (r.stdout + r.stderr).strip().split("\n")[-1]
        return None, msg, r.stdout + r.stderr
    return _run_ll(r.stdout)


def _emit_ll_py(src: str) -> str:
    ir_tree = SiluIRGenerator().visit(ast.parse(src))
    return str(TypedCodegen().convert(json.dumps(ir_tree)))


def _emit_ll_siluc1(src: str) -> str:
    _ensure_siluc1()
    r = subprocess.run(
        [SILUC1],
        input=src,
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=600,
    )
    assert r.returncode == 0, f"siluc1 failed:\n{r.stderr}\n{r.stdout}"
    return r.stdout


# -----------------------------------------------------------------------
# 1. Plain-Python programs matching CPython on pybuild and siluc1
# -----------------------------------------------------------------------

MATCH_CPYTHON = [
    # --- Fix 1: safe constant and runtime shifts
    (
        "shift_safe_const_and_runtime",
        """
z: int = 0
one: int = 1
neg: int = -1
print(z << 63, neg << 63, one << 62, neg << 62, one << 0, neg << 0)
print(z << 64, neg >> 63, one >> 64, (-7) >> 100)
n63: int = 63
n62: int = 62
n0: int = 0
n64: int = 64
print(neg << n63, one << n62, one << n0, z << n63, z << n64, (-7) >> n64)
""",
    ),
    # --- Fix 2: typed list repeat single-evaluation + list[str]
    (
        "list_repeat_int_const_single_eval",
        """
def mk(tag: int) -> int:
    print("mk", tag)
    return tag * 10

a: list[int] = [mk(1)] * 3
b: list[int] = [mk(2)] * 0
c: list[int] = [mk(3)] * -2
print(a, b, c)
""",
    ),
    (
        "list_repeat_int_runtime_order",
        """
def mk(tag: int) -> int:
    print("mk", tag)
    return tag + 5

def cnt(n: int) -> int:
    print("cnt", n)
    return n

a: list[int] = [mk(1), mk(2)] * cnt(2)
b: list[int] = [mk(3)] * cnt(0)
c: list[int] = [mk(4)] * cnt(-3)
print(a, b, c)
""",
    ),
    (
        "list_repeat_float_runtime_and_const",
        """
def fval(x: float) -> float:
    print("fval", x)
    return x

def cnt(n: int) -> int:
    print("cnt", n)
    return n

a: list[float] = [fval(1.5)] * 3
b: list[float] = [fval(2.5)] * cnt(2)
c: list[float] = [fval(3.5)] * cnt(0)
print(a, b, c)
""",
    ),
    (
        "list_repeat_str_const_and_runtime",
        """
def mks(tag: str) -> str:
    print("mks", tag)
    return tag + "!"

def cnt(n: int) -> int:
    print("cnt", n)
    return n

a: list[str] = ["ab"] * 3
b: list[str] = ["cd"] * 0
c: list[str] = [mks("x")] * 2
d: list[str] = [mks("y")] * cnt(3)
e: list[str] = [mks("z")] * cnt(0)
base: str = "hi"
f: list[str] = [base] * cnt(2)
base += "!"
print(a, b, c, d, e, f, base)
s: str = "aéb"
g: list[str] = [s[0], s[1]] * cnt(2)
print(g)
""",
    ),
    # --- Fix 5: typed dict slice-key lookup single-evaluation
    (
        "dict_slice_key_single_eval",
        """
def mk_dyn(flag):
    print("mk_dyn", flag)
    if flag:
        return "abcd"
    return "efgh"

def mk_str(flag: bool) -> str:
    print("mk_str", flag)
    if flag:
        return "abcd"
    return "efgh"

d: dict[str, int] = {"ab": 10, "ef": 20}
print(d[mk_dyn(True)[0:2]])
print(d[mk_dyn(False)[0:2]])
print(d[mk_str(True)[0:2]])
print(d[mk_str(False)[0:2]])
print(d.get(mk_dyn(True)[0:2], -1))
print(mk_str(False)[0:2] in d)
s: str = "abcd"
print(d[s[0:2]])
""",
    ),
    # --- Fix 6: keyword argument evaluation order
    (
        "kwargs_static_func_eval_order",
        """
def log_i(tag: str, v: int) -> int:
    print(tag, v)
    return v

def log_s(tag: str, v: str) -> str:
    print(tag, v)
    return v

def log_f(tag: str, v: float) -> float:
    print(tag, v)
    return v

def combine(a: int, b: str, c: float) -> str:
    return b + ":" + str(a) + ":" + str(c)

print(combine(c=log_f("first", 2.5), a=log_i("second", 7), b=log_s("third", "ok")))
print(combine(log_i("p1", 3), c=log_f("kw1", 1.5), b=log_s("kw2", "hi")))
""",
    ),
    (
        "kwargs_dynamic_func_eval_order",
        """
def log(tag, v):
    print(tag, v)
    return v

def pack(a, b, c):
    return [a, b, c]

print(pack(c=log("first", 30), a=log("second", 10), b=log("third", 20)))
print(pack(log("p1", 1), c=log("kw1", 3), b=log("kw2", 2)))
""",
    ),
    # --- Fix 7: unannotated for-target collisions (dynamic promotion & OBJ boxing)
    (
        "for_target_collision_unannotated_module",
        """
i = 1.5
for i in range(3):
    print("r1", i)
print("after_r1", i)

b = True
for b in range(2):
    print("r2", b)

ei = 1.5
for ei, ev in enumerate(["p", "q"]):
    print("en", ei, ev)
print("after_en", ei, ev)

a = "hi"
for a, bb in [(1, 2), (3, 4)]:
    print("tu", a, bb)
print("after_tu", a, bb)

x = 5
fs: list[float] = [1.5, 2.5]
for x in fs:
    print("fl", x)
print("after_fl", x)

c = 1
s: str = "aéb"
for c in s:
    print("ch", c)
print("after_ch", c)

c2 = 1
for (c2,) in "xy":
    print("ch2", c2)
print("after_ch2", c2)

w = 1
ws: list[str] = ["hi", "yo"]
for w in ws:
    print("ws", w)
print("after_ws", w)

k = 10
d: dict[str, int] = {"a": 1, "b": 2}
for k in d:
    print("dk", k)
k2 = 10
v2 = "z"
for k2, v2 in d.items():
    print("di", k2, v2)
k3 = "z"
d2: dict[int, int] = {7: 8}
for k3 in d2:
    print("d2", k3)
""",
    ),
    (
        "for_target_collision_unannotated_in_func",
        """
def run():
    i = 1.5
    for i in range(2):
        print("fi", i)
    ei = 2.5
    for ei, ch in enumerate("ab"):
        print("fen", ei, ch)
    a = "hello"
    for a, b in [(10, 20)]:
        print("ftu", a, b)
    c = 99
    s: str = "aé"
    for c in s:
        print("fc", c)
    x = 5
    fs: list[float] = [0.5, 1.5]
    for x in fs:
        print("ff", x)
    print("done", i, ei, a, c, x)

run()
""",
    ),
]


@pytest.mark.parametrize("name,src", MATCH_CPYTHON, ids=[c[0] for c in MATCH_CPYTHON])
def test_match_cpython(name, src):
    ref_rc, ref_out, ref_err = _cpython(src)
    assert ref_rc == 0, f"CPython failed on {name}: {ref_err}"
    for plane, fn in (("pybuild", _pybuild), ("siluc1", _siluc1)):
        rc, out, err = fn(src)
        assert rc == 0, f"{plane} failed on {name}: rc={rc}, out={out!r}, err={err}"
        assert out == ref_out, (
            f"{plane} output mismatch on {name}:\n"
            f"  expected: {ref_out!r}\n  got:      {out!r}"
        )


# -----------------------------------------------------------------------
# 2. Record-class and Json programs matching `silu interpret`
# -----------------------------------------------------------------------

MATCH_INTERPRETER = [
    # --- Fix 2: list[Inst] and list[Json] repeat
    (
        "list_repeat_inst_const_and_runtime",
        """
class Box:
    v: int

def make_box(v: int) -> Box:
    print("make_box", v)
    return Box(v)

def cnt(n: int) -> int:
    print("cnt", n)
    return n

a: list[Box] = [make_box(1)] * 3
b: list[Box] = [make_box(2)] * 0
c: list[Box] = [make_box(3)] * cnt(2)
d: list[Box] = [make_box(4)] * cnt(0)
a[0].v = 99
print(len(a), a[0].v, a[1].v, a[2].v, len(b), len(c), c[0].v, c[1].v, len(d))
""",
    ),
    (
        "list_repeat_json_const_and_runtime",
        """
def make_j(v: int) -> Json:
    print("make_j", v)
    return v

def cnt(n: int) -> int:
    print("cnt", n)
    return n

a: list[Json] = [make_j(7)] * 3
b: list[Json] = ["hi"] * cnt(2)
c: list[Json] = [make_j(9)] * cnt(0)
print(len(a), json_int(a[0]), json_int(a[2]), len(b), json_str(b[0]), json_str(b[1]), len(c))
""",
    ),
    # --- Fix 3: dynamic attribute assignment evaluation order
    (
        "dyn_attr_assign_rhs_before_recv",
        """
class Box:
    x: int

b: Box = Box(1)

def get_dyn(flag):
    print("get_dyn")
    if flag:
        return b
    return None

def get_val(v: int) -> int:
    print("get_val", v)
    return v

get_dyn(True).x = get_val(42)
print(b.x)
""",
    ),
    (
        "static_attr_assign_rhs_before_recv",
        """
class Box:
    x: int

b: Box = Box(1)

def get_box() -> Box:
    print("get_box")
    return b

def get_val(v: int) -> int:
    print("get_val", v)
    return v

get_box().x = get_val(77)
print(b.x)
""",
    ),
    # --- Fix 4: augmented attribute assignment receiver single-evaluation
    (
        "attr_aug_compound_receiver_single_eval",
        """
class Box:
    x: int
    s: str

b1: Box = Box(10, "hi")
b2: Box = Box(100, "yo")
boxes: list[Box] = [b1, b2]

def get_box() -> Box:
    print("get_box")
    return b1

def get_dyn(flag):
    print("get_dyn")
    if flag:
        return b2
    return None

def get_idx() -> int:
    print("get_idx")
    return 1

def delta(v: int) -> int:
    print("delta", v)
    return v

def suffix(t: str) -> str:
    print("suffix", t)
    return t

get_box().x += delta(5)
get_box().s += suffix("!")
get_dyn(True).x += delta(7)
boxes[get_idx()].x += delta(3)
b1.x += delta(2)
print(b1.x, b1.s, b2.x)
""",
    ),
    # --- Fix 6: constructor keyword argument evaluation order
    (
        "constructor_kwargs_eval_order",
        """
class Pair:
    a: int
    b: str
    c: int = 99

def log_i(tag: str, v: int) -> int:
    print(tag, v)
    return v

def log_s(tag: str, v: str) -> str:
    print(tag, v)
    return v

p1: Pair = Pair(b=log_s("first", "hello"), a=log_i("second", 5))
print(p1.a, p1.b, p1.c)
p2: Pair = Pair(c=log_i("k1", 3), a=log_i("k2", 1), b=log_s("k3", "ok"))
print(p2.a, p2.b, p2.c)
p3: Pair = Pair(log_i("pos1", 8), c=log_i("kw_c", 12), b=log_s("kw_b", "mid"))
print(p3.a, p3.b, p3.c)
""",
    ),
]


@pytest.mark.parametrize(
    "name,src", MATCH_INTERPRETER, ids=[c[0] for c in MATCH_INTERPRETER]
)
def test_match_interpreter(name, src):
    ref_rc, ref_out, ref_err = _interp(src)
    assert ref_rc == 0, f"interpret failed on {name}: {ref_err}"
    for plane, fn in (("pybuild", _pybuild), ("siluc1", _siluc1)):
        rc, out, err = fn(src)
        assert rc == 0, f"{plane} failed on {name}: rc={rc}, out={out!r}, err={err}"
        assert out == ref_out, (
            f"{plane} output mismatch on {name}:\n"
            f"  expected: {ref_out!r}\n  got:      {out!r}"
        )


# -----------------------------------------------------------------------
# 3. Runtime panics (Fix 1: constant and runtime shift overflows)
# -----------------------------------------------------------------------

MUST_PANIC = [
    ("shift_const_1_shl_63", "x: int = 1\nprint(x << 63)\n", "OverflowError"),
    ("shift_const_2_shl_62", "x: int = 2\nprint(x << 62)\n", "OverflowError"),
    ("shift_const_neg2_shl_63", "x: int = -2\nprint(x << 63)\n", "OverflowError"),
    (
        "shift_const_big_shl_1",
        "x: int = 5000000000000000000\nprint(x << 1)\n",
        "OverflowError",
    ),
    (
        "shift_runtime_1_shl_63",
        "n: int = 63\nx: int = 1\nprint(x << n)\n",
        "OverflowError",
    ),
    (
        "shift_runtime_neg2_shl_63",
        "n: int = 63\nx: int = -2\nprint(x << n)\n",
        "OverflowError",
    ),
]


@pytest.mark.parametrize("name,src,needle", MUST_PANIC, ids=[c[0] for c in MUST_PANIC])
def test_must_panic(name, src, needle):
    for plane, fn in (("pybuild", _pybuild), ("siluc1", _siluc1)):
        rc, out, combined = fn(src)
        assert rc is not None and rc != 0, (
            f"{plane} did not panic on {name}: rc={rc}, out={out!r}"
        )
        assert needle in combined, (
            f"{plane} panic on {name} missing {needle!r}: {combined!r}"
        )


# -----------------------------------------------------------------------
# 4. Compile-time rejections (Fix 7: incompatible annotated loop target)
# -----------------------------------------------------------------------

MUST_REJECT = [
    ("for_range_into_float", "i: float = 1.5\nfor i in range(3):\n    print(i)\n"),
    ("for_range_into_bool", "i: bool = True\nfor i in range(3):\n    print(i)\n"),
    ("for_range_into_str", "i: str = 'a'\nfor i in range(3):\n    print(i)\n"),
    (
        "for_rawlist_f_into_int",
        "x: int = 5\nfs: list[float] = [1.5]\nfor x in fs:\n    print(x)\n",
    ),
    (
        "for_rawlist_s_into_int",
        "x: int = 5\nxs: list[str] = ['a']\nfor x in xs:\n    print(x)\n",
    ),
    (
        "for_rawstr_into_int",
        "c: int = 1\ns: str = 'ab'\nfor c in s:\n    print(c)\n",
    ),
    (
        "for_rawstr_unpack_into_int",
        "c: int = 1\ns: str = 'ab'\nfor (c,) in s:\n    print(c)\n",
    ),
    (
        "for_enumerate_idx_into_float",
        "i: float = 1.5\nfor i, x in enumerate([10, 20]):\n    print(i, x)\n",
    ),
    (
        "for_enumerate_idx_into_bool",
        "i: bool = True\nfor i, x in enumerate([10, 20]):\n    print(i, x)\n",
    ),
    (
        "for_rawdict_int_key_into_float",
        "k: float = 1.5\nd: dict[int, int] = {1: 2}\nfor k in d:\n    print(k)\n",
    ),
    (
        "for_rawdict_float_val_into_int",
        "v: int = 5\nd: dict[str, float] = {'a': 1.5}\nfor k, v in d.items():\n    print(k, v)\n",
    ),
    (
        "for_rawlist_s_unpack_into_int",
        "a: int = 1\nxs: list[str] = ['xy']\nfor a, b in xs:\n    print(a, b)\n",
    ),
]


@pytest.mark.parametrize("name,src", MUST_REJECT, ids=[c[0] for c in MUST_REJECT])
def test_must_reject(name, src):
    for plane, fn in (("pybuild", _pybuild), ("siluc1", _siluc1)):
        rc, msg, combined = fn(src)
        assert rc is None, (
            f"{plane} unexpectedly accepted {name}: rc={rc}, out={msg!r}"
        )
        assert "clang:" not in msg, (
            f"{plane} emitted invalid IR instead of rejecting {name}: {combined}"
        )


# -----------------------------------------------------------------------
# 5. Real ASan checks (Fix 2 string repeat & Fix 7 RAWSTR->OBJ loop boxing)
# -----------------------------------------------------------------------

ASAN_PROGRAMS = [
    (
        "asan_list_str_repeat_all_forms",
        """
def mks(tag: str) -> str:
    print("mks", tag)
    return tag + "!"

def cnt(n: int) -> int:
    return n

a: list[str] = ["ab"] * 0
b: list[str] = ["ab"] * 3
c: list[str] = ["ab"] * cnt(0)
d: list[str] = ["ab"] * cnt(3)
e: list[str] = [mks("hi")] * 0
f: list[str] = [mks("yo")] * 3
g: list[str] = [mks("rt0")] * cnt(0)
h: list[str] = [mks("rt3")] * cnt(3)
s: str = "aéb"
p: list[str] = [s[0], s[1]] * cnt(2)
q: list[str] = [s[0], s[1]] * 0
print(len(a), b, len(c), d, len(e), f, len(g), h, p, len(q))
""",
    ),
    (
        "asan_rawstr_loop_box_into_obj",
        """
def run():
    c = 1
    s: str = "aéb€"
    for c in s:
        print(c)
    c2 = 1
    for (c2,) in s:
        print(c2)
    w = 1
    ws: list[str] = ["hi", "aé", ""]
    for w in ws:
        print(w)

run()
""",
    ),
]


def test_asan_control():
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import asan_run

    assert asan_run.control() == "heap-buffer-overflow"


@pytest.mark.parametrize("name,src", ASAN_PROGRAMS, ids=[c[0] for c in ASAN_PROGRAMS])
def test_asan_clean(name, src):
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import asan_run

    ref_rc, ref_out, ref_err = _cpython(src)
    assert ref_rc == 0, f"CPython failed on {name}: {ref_err}"
    for plane, emit in (("pyll", _emit_ll_py), ("siluc1", _emit_ll_siluc1)):
        ll_text = emit(src)
        with tempfile.TemporaryDirectory() as td:
            binary = asan_run.build(ll_text, td)
            res = asan_run.run(binary)
        assert res.kind is None, (
            f"ASan {res.kind} on {name} ({plane}): {res.summary}\n{res.stderr}"
        )
        assert res.returncode == 0, (
            f"ASan binary exited {res.returncode} on {name} ({plane}): {res.stderr}"
        )
        assert res.stdout.decode("utf-8") == ref_out
