"""Dynamic-layer semantics gate: Silu must answer CPython, or say why it
cannot - never a third thing.

tools/probe_battery.py swept programs whose compiled answer was neither
CPython's nor a loud refusal: `x = 10; x /= 4` panicked where `x = x / 4`
answered 2.5, an annotated function that fell off the end returned "" /
0 / a null pointer instead of None, None flowed into a str slot and
printed the empty string, `x.foo` on None dereferenced a null box,
`INT64_MIN // -1` wrapped or trapped, `{**a}` built a dict without the
items of `a`. Each fix is pinned here on every plane that can run it:

    python      `silu build` (the Python converter)
    selfhosted  siluc1's .ll through clang (the Silu twin of the converter)
    driver      `siluc file.si -o prog` (the C driver: LTO link against
                the cached runtime object)
    rust        the Rust oracle's .ll through clang
    interpret   the reference interpreter

Expected values come from CPython when the test runs, never from a file
(MUST_PANIC programs are the documented divergences: CPython succeeds
or raises, the compiled planes fail loudly after the same stdout).

Every program runs as a subprocess: a panic under MCJIT inside pytest
kills the whole pytest process without a word.
"""

import ast
import os
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "tests"))
sys.path.insert(0, os.path.join(REPO, "reference"))

import diff_harness as dh  # noqa: E402
import test_semantics_vs_cpython as sem  # noqa: E402

SILUC = os.path.join(REPO, "siluc")
SILU_CONV = os.path.join(REPO, "reference", "rust", "target", "debug",
                         "silu-conv")

PRODUCT = ["python", "selfhosted", "driver"]
COMPILED = PRODUCT + ["rust"]

# the driver caches ONE runtime object for every worktree on the machine
# (~/.cache/silu-runtime/driver, keyed by nothing): a build from another
# worktree can swap it under this one. A private cache home keeps the
# driver plane honest; silu build's cache is content-keyed and needs none.
_CACHE_HOME = None


def _planes():
    """Fresh binaries: siluc1 / siluc / silu-conv never older than their
    sources."""
    global _CACHE_HOME
    if _CACHE_HOME is None:
        assert dh._ensure_planes({"conv", "rustconv"}, dh.CORPUS_LL)
        _CACHE_HOME = tempfile.mkdtemp(prefix="dynsem-cache-")
    return _CACHE_HOME


def _env():
    return dict(os.environ, XDG_CACHE_HOME=_planes())


def _driver_and_run(src: str):
    """(rc, stdout) of `siluc p.si -o p`, then run; (None, last line of
    the driver's message) when the driver refuses the program."""
    _planes()
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        bin_ = os.path.join(td, "p")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([SILUC, path, "-o", bin_], capture_output=True,
                           text=True, cwd=REPO, timeout=600, env=_env())
        if r.returncode != 0 or not os.path.exists(bin_):
            return None, (r.stderr + r.stdout).strip().split("\n")[-1]
        r = subprocess.run([bin_], capture_output=True, text=True,
                           timeout=60)
        return r.returncode, r.stdout


def _rust_and_run(src: str):
    """(rc, stdout) of the Rust oracle's .ll through clang, then run;
    (None, message) when the oracle bails."""
    _planes()
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        ll = os.path.join(td, "p.ll")
        bin_ = os.path.join(td, "p")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([SILU_CONV, path], capture_output=True, text=True,
                           cwd=REPO, timeout=600)
        if r.returncode != 0:
            return None, (r.stdout + r.stderr).strip().split("\n")[-1]
        with open(ll, "w") as h:
            h.write(r.stdout)
        c = subprocess.run(["clang", "-O1", ll, "-lm", "-o", bin_],
                           capture_output=True, text=True, timeout=300)
        if c.returncode != 0:
            return None, "clang: " + c.stderr.strip().split("\n")[-1]
        r = subprocess.run([bin_], capture_output=True, text=True,
                           timeout=60)
        return r.returncode, r.stdout


def _interp_full(src: str):
    """(rc, stdout, stderr) of the reference interpreter."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([sys.executable, "-m", "silu", "interpret", path],
                           stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, cwd=REPO, timeout=120)
        return r.returncode, r.stdout, r.stderr


_RUN = {
    "python": sem._build_and_run,
    "selfhosted": sem._selfhosted_and_run,
    "driver": _driver_and_run,
    "rust": _rust_and_run,
}


# (id, source) - stdout equals CPython's on every plane
MATCH_CPYTHON = [
    # --- int % -1: INT64_MIN % -1 is 0 in Python, but POISON for a bare
    # srem (clang folded the literal form into a trap instruction)
    ("int64_min_mod_minus_one",
     "a = -9223372036854775808\nb = -1\nprint(a % b, a % b == 0)\n"
     "print(-9223372036854775808 % -1 + 0 * -9223372036854775808)\n"),
    ("int64_min_mod_minus_one_computed",
     "a = -9223372036854775807 - 1\nb = 0 - 1\nprint(a % b, b, a)\n"),
    ("int64_min_mod_minus_one_functions",
     "def m(a: int, b: int) -> int:\n    return a % b\n\n"
     "def dm(a: object, b: object) -> object:\n    return a % b\n\n"
     "xs: list[int] = [-9223372036854775808]\n"
     "print(m(xs[0], -1), m(7, -2), m(-7, 2), m(0, -1))\n"
     "print(dm(xs[0], -1), dm(7, -2))\n"),
    ("floor_div_mod_sign_matrix",
     "print(7 // -2, 7 % -2, -7 // 2, -7 % 2, -7 // -2, -7 % -2)\n"
     "print(9223372036854775807 // 1, -9223372036854775807 // -1)\n"
     "print(-9223372036854775808 // 1, -9223372036854775808 // 2)\n"),
    # --- an annotated return type is a contract the compiler can check:
    # `while True:` with no break and a match behind a wildcard are
    # returns on every path, and must keep compiling (the self-hosted
    # front end's own tokenize() is the first shape)
    ("annotated_return_behind_while_true",
     "def w(n: int) -> int:\n    while True:\n        n += 1\n"
     "        if n > 3:\n            return n\n\n\n"
     "print(w(0), w(10))\n"),
    ("annotated_return_behind_exhaustive_match",
     "def m(n: int) -> int:\n    match n:\n        case 1:\n"
     "            return 10\n        case _:\n            return 20\n\n\n"
     "print(m(1), m(2))\n"),
    ("annotated_return_after_break_loop",
     "def f(n: int) -> int:\n    while True:\n"
     "        if n > 3:\n            break\n        n += 1\n    return n\n\n"
     "print(f(0), f(9))\n"),
    ("annotated_return_nested_if_else",
     "def f(n: int) -> int:\n    if n > 0:\n        if n > 5:\n"
     "            return 2\n        else:\n            return 1\n"
     "    return 0\n\n\ndef g(n: int) -> int:\n    if n > 0:\n"
     "        if n > 5:\n            return 2\n    return 1\n\n"
     "print(f(9), f(3), f(0), g(9), g(3), g(0))\n"),
]

# (id, source) - stdout equals CPython's on the product planes and the
# interpreter (the Rust oracle bails on these shapes: no dynamic aug)
MATCH_PRODUCT = [
    # --- `x /= 4` is `x = x / 4`: true division rebinds an int name to a
    # float. The kind inference compared the kinds of x and the rhs, so
    # the aug form kept the int slot and panicked "float cannot be used
    # as int" where the plain form answered 2.5
    ("aug_truediv_rebinds_to_float",
     "x = 10\nx /= 4\nprint(x)\ny = 7\ny /= 2.0\nprint(y)\n"
     "z = 10\nz /= 4\nz += 1\nprint(z)\n"
     "u = 10\nu = u / 4\nprint(u == x, x + u)\n"),
    ("aug_truediv_on_a_parameter",
     "def f(x):\n    x /= 4\n    return x\n\n\ndef g(x):\n"
     "    x = x / 4\n    return x\n\n\nprint(f(10), g(10), f(5), g(5))\n"),
    ("aug_truediv_under_a_condition_and_a_loop",
     "def f(n: int) -> object:\n    x = 10\n    if n:\n        x /= 4\n"
     "    return x\n\n\ndef h(n: int):\n    x = 10\n    if n:\n"
     "        x /= 4\n    return x\n\n\nt = 100\nfor i in range(2):\n"
     "    t /= 4\nprint(f(1), f(0), h(1), h(0), t)\n"),
    ("aug_assign_takes_the_operation_s_result_kind",
     "x = 7\nx *= 1.5\nb = True\nb += True\nn = 5\nn += 1.5\n"
     's = "a"\ns *= 3\nt = "ab"\nt += "cd"\n'
     "print(x, b, n, s, t, len(t))\n"),
    ("aug_truediv_while_one",
     "def f(n: int) -> int:\n    while 1:\n        n += 1\n"
     "        if n > 3:\n            return n\n\n\nprint(f(0))\n"),
    # the plain form's answers, unchanged
    ("dynamic_names_still_hold_none_and_other_kinds",
     's = "a"\ns = None\nprint(s)\ns = "b"\nprint(s, len(s))\n'
     'def g(n: int) -> object:\n    v = "x"\n    if n:\n        v = None\n'
     '    return v\nprint(g(1), g(0))\n'),
    ("object_value_unboxes_into_an_int_result",
     "def f(v: object) -> int:\n    return v\n\nprint(f(3), f(-7))\n"),
]

# CPython has no implicit record constructor, so these are compared with
# the interpreter (the convention of tests/test_semantics_vs_cpython.py).
# None in an instance / container field is a null pointer by design: the
# refusal of None in a str slot must not touch it.
MATCH_INTERPRETER = [
    ("instance_field_holds_none",
     "class Node:\n    kind: int\n    left: Node\n\n"
     "n = Node(1, None)\nprint(n.left is None, n.kind)\n"),
    ("container_field_holds_none",
     "class R:\n    xs: list[int]\n\nr = R(None)\nprint(r.xs is None)\n"
     "if r.xs is not None:\n    print(len(r.xs))\n"),
    ("none_terminated_tree_walk",
     "class Node:\n    kind: int\n    left: Node\n\n"
     "def walk(n: Node) -> int:\n    if n is None:\n        return 0\n"
     "    return 1 + walk(n.left)\n\n"
     "print(walk(Node(1, None)), walk(None))\n"),
    # --- a field read on a callee's answer. The callee is compiled with
    # its dynamic signature as soon as ONE call site passes a dynamic
    # value, so every call site gets a box. The typed field read took
    # the box for the instance block: an int field answered the box's
    # tag word (6), a str field crashed in rawstr_copy
    ("boxed_callee_answer_field_read",
     "class P:\n    n: int\n\ndef mk(v: object) -> P:\n    return P(v)\n\n"
     "def get() -> object:\n    return 7\n\n"
     "print(mk(5).n, mk(get()).n)\nprint(\"x\")\n"),
    # (every program has a dynamic call site too: that is what gives
    # the callee its dynamic signature)
    ("boxed_callee_answer_str_field",
     "class P:\n    name: str\n\ndef mk(v: object) -> P:\n"
     "    return P(v)\n\ndef get() -> object:\n    return \"c\"\n\n"
     "print(mk(\"a\").name)\np = mk(\"b\")\nprint(p.name, \"x\")\n"
     "q = mk(get())\nprint(q.name)\n"),
    ("boxed_callee_answer_nested_field",
     "class Inner:\n    k: int\n\nclass P:\n    inner: Inner\n"
     "    n: int\n\ndef mk(v: object) -> P:\n    return P(Inner(v), v)\n\n"
     "def get() -> object:\n    return 7\n\n"
     "print(mk(5).inner.k, mk(5).n, mk(get()).n)\nprint(\"x\")\n"),
    ("boxed_callee_answer_field_as_an_int",
     "class P:\n    n: int\n\ndef mk(v: object) -> P:\n    return P(v)\n\n"
     "def get() -> object:\n    return 7\n\n"
     "x: int = mk(5).n\ny: int = mk(get()).n\n"
     "print(x + 1, mk(5).n * 2, len([mk(5).n]), y)\nprint(\"x\")\n"),
]

# (id, source, stdout before the failure, text of the loud failure)
MUST_PANIC = [
    # --- INT64_MIN // -1 is 2**63: outside i64. The bare sdiv was POISON
    # - wrapped, answered a leftover register value, or trapped
    ("int64_min_floordiv_minus_one",
     "a = -9223372036854775808\nb = -1\nprint('before')\nprint(a // b)\n",
     "before\n", "OverflowError: integer overflow in floordiv"),
    ("int64_min_floordiv_minus_one_computed",
     "a = -9223372036854775807 - 1\nb = 0 - 1\nprint(a // b)\n",
     "", "OverflowError: integer overflow in floordiv"),
    ("int64_min_floordiv_functions",
     "def d(a: int, b: int) -> int:\n    return a // b\n\n"
     "def dm(a: object, b: object) -> object:\n    return a // b\n\n"
     "xs: list[int] = [-9223372036854775808]\nys: list[int] = [-1]\n"
     "print('before')\nprint(d(xs[0], ys[0]))\nprint(dm(xs[0], -1))\n",
     "before\n", "OverflowError: integer overflow in floordiv"),
    ("int64_min_floordiv_dynamic",
     "def f(a: object, b: object) -> object:\n    return a // b\n\n"
     "m = -9223372036854775807 - 1\nprint(f(m, -1))\n",
     "", "OverflowError: integer overflow in floordiv"),
    # --- None only appears at run time here (the literal is refused at
    # compile time below). It coalesced to "" through the str boundary
    ("none_reaches_a_str_slot_from_a_variable",
     "v = None\ns: str = v\nprint(s)\n", "", "None cannot be used as str"),
    ("none_reaches_a_str_slot_in_a_loop",
     'items = ["a", None]\ns: str = "z"\nfor it in items:\n    s = it\n'
     "print(s)\n", "", "None cannot be used as str"),
    # --- None reaches an operand at run time through a parameter (the
    # literal is a compile-time error, in MUST_REJECT below). The box is
    # null and the runtime functions read its tag first: a plain link
    # died with SIGSEGV, the driver's LTO link folded the load (`None +
    # 1` printed nothing and exited 0), and an ordering against it
    # answered False - a missing key's None in `n <= 0` took the "no"
    # branch and the program ran on. CPython's texts on every compiled
    # plane since 2026-12-24
    ("runtime_none_added_on_the_left",
     "def f(a, b):\n    print(a + b)\nprint('before')\nf(None, 1)\n",
     "before\n",
     "TypeError: unsupported operand type(s) for +: 'NoneType' and 'int'"),
    ("runtime_none_added_on_the_right",
     "def f(a, b):\n    print(a + b)\nprint('before')\nf(1, None)\n",
     "before\n",
     "TypeError: unsupported operand type(s) for +: 'int' and 'NoneType'"),
    ("runtime_none_subtracted",
     "def f(a, b):\n    print(a - b)\nprint('before')\nf(1, None)\n",
     "before\n",
     "TypeError: unsupported operand type(s) for -: 'int' and 'NoneType'"),
    ("runtime_none_multiplied",
     "def f(a, b):\n    print(a * b)\nprint('before')\nf(1, None)\n",
     "before\n",
     "TypeError: unsupported operand type(s) for *: 'int' and 'NoneType'"),
    ("runtime_none_divided",
     "def f(a, b):\n    print(a / b)\nprint('before')\nf(1, None)\n",
     "before\n",
     "TypeError: unsupported operand type(s) for /: 'int' and 'NoneType'"),
    ("runtime_none_floor_divided",
     "def f(a, b):\n    print(a // b)\nprint('before')\nf(1, None)\n",
     "before\n",
     "TypeError: unsupported operand type(s) for //: 'int' and 'NoneType'"),
    ("runtime_none_modulo",
     "def f(a, b):\n    print(a % b)\nprint('before')\nf(1, None)\n",
     "before\n",
     "TypeError: unsupported operand type(s) for %: 'int' and 'NoneType'"),
    ("runtime_none_ordered_lt",
     "def f(a, b):\n    print(a < b)\nprint('before')\nf(1, None)\n",
     "before\n",
     "TypeError: '<' not supported between instances of 'int' and 'NoneType'"),
    ("runtime_none_ordered_le",
     "def f(a, b):\n    print(a <= b)\nprint('before')\nf(1, None)\n",
     "before\n",
     "TypeError: '<=' not supported between instances of 'int' and 'NoneType'"),
    ("runtime_none_ordered_gt",
     "def f(a, b):\n    print(a > b)\nprint('before')\nf(1, None)\n",
     "before\n",
     "TypeError: '>' not supported between instances of 'int' and 'NoneType'"),
    ("runtime_none_ordered_ge",
     "def f(a, b):\n    print(a >= b)\nprint('before')\nf(1, None)\n",
     "before\n",
     "TypeError: '>=' not supported between instances of 'int' and 'NoneType'"),
    ("runtime_none_ordered_on_the_left",
     "def f(a, b):\n    print(a < b)\nprint('before')\nf(None, 1)\n",
     "before\n",
     "TypeError: '<' not supported between instances of 'NoneType' and 'int'"),
    ("runtime_none_from_a_container",
     "def f(a, b):\n    print(a[0] + 1)\nprint('before')\nf([None], 0)\n",
     "before\n",
     "TypeError: unsupported operand type(s) for +: 'NoneType' and 'int'"),
    ("runtime_none_after_a_missing_key",
     "def get(d, k):\n    if k in d:\n        return d[k]\n"
     "print('before')\nn = get({'a': 1}, 'b')\nprint(n * 2)\n",
     "before\n",
     "TypeError: unsupported operand type(s) for *: 'NoneType' and 'int'"),
    ("runtime_none_subscript",
     "def f(a, b):\n    print(a[0])\nprint('before')\nf(None, 0)\n",
     "before\n", "TypeError: 'NoneType' object is not subscriptable"),
    ("runtime_none_subscript_store",
     "def f(a, b):\n    a[0] = 1\nprint('before')\nf(None, 0)\n",
     "before\n",
     "TypeError: 'NoneType' object does not support item assignment"),
    ("runtime_none_membership",
     "def f(a, b):\n    print(1 in a)\nprint('before')\nf(None, 0)\n",
     "before\n",
     "TypeError: argument of type 'NoneType' is not iterable"),
    ("runtime_none_loop",
     "def f(a, b):\n    for x in a:\n        print(x)\nprint('before')\nf(None, 0)\n",
     "before\n", "TypeError: 'NoneType' object is not iterable"),
    ("runtime_none_comprehended",
     "def f(a):\n    print([x for x in a])\nprint('before')\nf(None)\n",
     "before\n", "TypeError: 'NoneType' object is not iterable"),
    # str_join_boxed read the tag of its parts argument before the list
    # test: the last function of the family found (2026-12-24)
    ("runtime_none_joined",
     "def f(a):\n    print('-'.join(a))\nprint('before')\nf(None)\n",
     "before\n", "TypeError: can only join an iterable"),
    ("runtime_none_augmented",
     "def f(a, b):\n    print('before')\n    a += b\n    print(a)\nf(1, None)\n",
     "before\n",
     "TypeError: unsupported operand type(s) for +: 'int' and 'NoneType'"),
]

# (id, source, stdout before the failure, text): product planes and the
# interpreter only - the Rust oracle bails on the construct outright
MUST_PANIC_PRODUCT = [
    # 2**63 itself leaves i64: the pow's own overflow check answers
    ("pow_two_to_the_63_leaves_i64",
     "print('before')\nprint(-2**63 // -1)\n", "before\n", "OverflowError"),
    ("int64_min_floordiv_aug",
     "a = -9223372036854775808\nb = -1\na //= b\nprint(a)\n",
     "", "OverflowError: integer overflow in floordiv"),
    ("none_from_a_dict_get_into_a_str_result",
     'd = {"a": "x"}\ndef f(k: str) -> str:\n    return d.get(k)\n\n'
     "print(f(\"a\"))\nprint(f(\"z\"))\n", "x\n", "None cannot be used as str"),
    ("none_literal_in_a_conditional_str_value",
     "p = False\ns: str = \"a\" if p else None\nprint(s)\n",
     "", "None cannot be used as str"),
    # --- None is a null box: reading its tag was a null dereference
    # (SIGSEGV / SIGTRAP on every compiled plane)
    ("attribute_of_none",
     "x = None\nprint('before')\nprint(x.foo)\n", "before\n",
     "AttributeError: 'NoneType' object has no attribute 'foo'"),
    ("attribute_of_a_none_result",
     "def f(n: int) -> object:\n    return None\n\n"
     "print(f(1).foo)\n", "",
     "AttributeError: 'NoneType' object has no attribute 'foo'"),
    ("attribute_store_on_none",
     "x = None\nx.foo = 3\n", "",
     "AttributeError: 'NoneType' object has no attribute 'foo'"),
    # unchanged behaviour, pinned: an int slot has no None form either
    ("int_slot_refuses_none_at_run_time",
     "x: int = None\nprint(x)\n", "", "TypeError: expected an int value"),
    # None called, None folded: the same entry guards as MUST_PANIC's
    # runtime_none rows (the oracle bails on both constructs)
    ("runtime_none_called",
     "def f(a, b):\n    print(a())\nprint('before')\nf(None, 0)\n",
     "before\n", "TypeError: 'NoneType' object is not callable"),
    ("runtime_none_summed",
     "def f(a, b):\n    print(sum(a))\nprint('before')\nf(None, 0)\n",
     "before\n", "TypeError: 'NoneType' object is not iterable"),
    ("runtime_none_unpacked",
     "def f(a, b):\n    x, y = b\nprint('before')\nf(0, None)\n",
     "before\n", "TypeError: cannot unpack non-iterable NoneType object"),
]

# (id, source, stdout before the failure, text): None reaches a str FIELD
# at run time (the literal shapes are refused at compile time below). The
# product planes and the interpreter - the Rust oracle bails on the shapes
# (record attribute access); CPython is no reference (no record ctor).
MUST_PANIC_RECORD = [
    ("none_reaches_a_str_field_from_the_constructor",
     "class R:\n    name: str\n    n: int\n\n"
     "def get(k: int) -> object:\n    return \"a\" if k else None\n\n"
     "r = R(get(0), 1)\nprint(\"made\", r.n)\n",
     "", "None cannot be used as str"),
    ("none_reaches_a_str_field_from_a_store",
     "class R:\n    name: str\n\n"
     "def get(k: int) -> object:\n    return \"a\" if k else None\n\n"
     "r = R(\"a\")\nprint(r.name)\nr.name = get(0)\nprint(r.name)\n",
     "a\n", "None cannot be used as str"),
    ("none_reaches_a_str_field_through_a_typed_parameter",
     "class R:\n    name: str\n\n"
     "def mk(v: object) -> R:\n    return R(v)\n\n"
     "print(mk(\"a\").name)\nr = mk(None)\nprint(r.name)\n",
     "a\n", "None cannot be used as str"),
]

# (id, source, text of the compile error, text of the interpreter's own
# refusal or None when the interpreter has no rule for it and answers
# like CPython). The Rust oracle must refuse too (any message).
MUST_REJECT = [
    # --- a str slot is never None: every str consumer reads its buffer.
    # The literal stored a null pointer (crash), and on the paths that
    # went through the str boundary None printed as ""
    ("str_slot_initialized_with_none",
     "x: str = None\nprint(x)\n", "None cannot be used as str",
     "None cannot be used as str"),
    ("str_slot_rebound_to_none",
     's: str = ""\ns = None\nprint(s)\n', "None cannot be used as str",
     None),
    ("str_function_returns_none",
     "def f(n: int) -> str:\n    return None\n\nprint(f(1))\n",
     "None cannot be used as str", "None cannot be used as str"),
    ("none_argument_for_a_str_parameter",
     'def g(s: str) -> str:\n    return s + "!"\n\nprint(g(None))\n',
     "None cannot be used as str", None),
    ("str_list_literal_holds_none",
     'xs: list[str] = ["a", None]\nprint(xs)\n',
     "None cannot be used as str", None),
    ("str_dict_literal_holds_none",
     'd: dict[str, str] = {"a": None}\nprint(d)\n',
     "None cannot be used as str", None),
    ("str_dict_store_of_none",
     'd: dict[str, str] = {}\nd["a"] = None\nprint(d)\n',
     "None cannot be used as str", None),
    ("str_list_store_of_none",
     'xs: list[str] = ["a"]\nxs[0] = None\nprint(xs)\n',
     "None cannot be used as str", None),
    ("str_field_initialized_with_none",
     "class R:\n    name: str\n    n: int\n\nr = R(None, 1)\nprint(r.n)\n",
     "None cannot be used as str", "None cannot be used as str"),
    ("str_field_rebound_to_none",
     "class R:\n    name: str\n\nr = R(\"a\")\nr.name = None\nprint(r.name)\n",
     "None cannot be used as str", "None cannot be used as str"),
    ("str_slot_holds_none_through_unpacking",
     's: str = ""\na, s = 1, None\nprint(s)\n',
     "None cannot be used as str", None),
    # --- an annotated return type cannot hold the None a function yields
    # by falling off the end. These returned "" / 0 / a null pointer
    ("falls_off_the_end_str",
     'def f(k: str) -> str:\n    if k:\n        return "v"\n\n'
     'print(f("a"), f(""))\n',
     "function 'f' can fall off the end without returning, but its"
     " '-> str' result cannot be None",
     "function 'f' can fall off the end without returning"),
    ("falls_off_the_end_pass",
     "def f() -> int:\n    pass\n\nprint(f())\n",
     "function 'f' can fall off the end without returning, but its"
     " '-> int' result cannot be None",
     "function 'f' can fall off the end without returning"),
    ("falls_off_the_end_one_path",
     "def g(n: int) -> int:\n    if n:\n        return 1\n\n"
     "print(g(1), g(0))\n",
     "function 'g' can fall off the end without returning",
     "function 'g' can fall off the end without returning"),
    ("falls_off_the_end_main",
     "def main() -> int:\n    print('hi')\n\nmain()\n",
     "function 'main' can fall off the end without returning, but its"
     " '-> int' result cannot be None",
     "function 'main' can fall off the end without returning"),
    ("falls_off_the_end_after_a_for_loop",
     "def f(n: int) -> int:\n    for i in range(3):\n"
     "        if i == n:\n            return i\n\nprint(f(1), f(9))\n",
     "function 'f' can fall off the end without returning",
     "function 'f' can fall off the end without returning"),
    ("falls_off_the_end_match_case_without_return",
     "def m(n: int) -> int:\n    match n:\n        case 1:\n"
     "            return 10\n        case _:\n            k = 0\n\n"
     "print(m(1), m(2))\n",
     "function 'm' can fall off the end without returning",
     "function 'm' can fall off the end without returning"),
    ("falls_off_the_end_match_without_wildcard",
     "def m(n: int) -> int:\n    match n:\n        case 1:\n"
     "            return 10\n\nprint(m(1), m(2))\n",
     "function 'm' can fall off the end without returning",
     "function 'm' can fall off the end without returning"),
    ("falls_off_the_end_after_break",
     "def f(n: int) -> int:\n    while True:\n        match n:\n"
     "            case 1:\n                break\n"
     "            case _:\n                n = n - 1\n\nprint(f(5))\n",
     "function 'f' can fall off the end without returning",
     "function 'f' can fall off the end without returning"),
    ("falls_off_the_end_elif_chain",
     "def f(n: int) -> int:\n    if n:\n        return 1\n"
     "    elif n == 0:\n        return 0\n\nprint(f(1), f(0), f(-5))\n",
     "function 'f' can fall off the end without returning",
     "function 'f' can fall off the end without returning"),
    ("falls_off_the_end_container",
     "def f(k: str) -> dict[str, int]:\n    if k:\n        return {k: 1}\n\n"
     'print(f("a"), f(""))\n',
     "function 'f' can fall off the end without returning, but its"
     " '-> dict[str, int]' result cannot be None",
     "function 'f' can fall off the end without returning"),
    # --- unpacking displays: the Python front end parsed them and
    # dropped the meaning ({**a} built a dict of one phantom entry that
    # printed {} and had length 1; dict(**a) built an empty dict). The
    # self-hosted and Rust front ends reject the tokens at parse time
    ("dict_display_unpacking",
     'a = {"x": 1, "y": 2}\nb = {**a}\nprint(b, len(b))\n',
     "'**' dictionary unpacking is not part of Silu",
     "'**' dictionary unpacking is not part of Silu"),
    ("dict_display_unpacking_with_a_literal_key",
     'a = {"x": 1, "y": 2}\nc = {**a, "k": 3}\nprint(c, len(c))\n',
     "'**' dictionary unpacking is not part of Silu",
     "'**' dictionary unpacking is not part of Silu"),
    ("typed_dict_display_unpacking",
     'a: dict[str, int] = {"x": 1, "y": 2}\nb = {**a, "k": 3}\n'
     "print(b, len(b))\n",
     "'**' dictionary unpacking is not part of Silu",
     "'**' dictionary unpacking is not part of Silu"),
    ("dict_unpacking_in_a_call",
     'a = {"x": 1}\nb = dict(**a)\nprint(b)\n',
     "'**' dictionary unpacking in a call is not part of Silu",
     "'**' dictionary unpacking in a call is not part of Silu"),
    ("keyword_unpacking_in_a_call",
     "def f(k: str, v: int) -> None:\n    print(k, v)\n\n"
     'd = {"k": "a", "v": 1}\nf(**d)\n',
     "'**' dictionary unpacking in a call is not part of Silu",
     "'**' dictionary unpacking in a call is not part of Silu"),
    ("star_unpacking_in_a_list",
     "a = [1, 2]\nb = [*a, 3]\nprint(b)\n",
     "'*' unpacking is not part of Silu", "'*' unpacking is not part of Silu"),
    ("star_unpacking_in_a_set",
     "a = {1, 2}\nb = {*a, 3}\nprint(b)\n",
     "'*' unpacking is not part of Silu", "'*' unpacking is not part of Silu"),
    # --- an integer literal outside i64: the Rust front end answered 0
    ("int_literal_out_of_i64_range",
     "print(9223372036854775808)\n", "out of i64 range", None),
    # --- a record is built with one argument per field. The oracle's
    # converter indexed the argument that was not there (a panic, exit
    # 101) and dropped an extra one without a word (a .ll for a program
    # the typed planes refuse); it refuses both since 2026-12-23.
    ("record_built_with_too_few_arguments",
     "class P:\n    x: int\n    y: int\n\nprint(P(1).x)\n",
     "P() missing required argument: 'y'",
     "P() missing required argument: 'y'"),
    ("record_built_with_too_many_arguments",
     "class P:\n    x: int\n    y: int\n\nprint(P(1, 2, 3).x)\n",
     "P() takes at most 2 arguments but 3 given",
     "P() takes at most 2 arguments but 3 given"),
    # (the interpreter builds the record field by field and refuses the
    # second x's value first)
    ("record_field_declared_twice",
     "class P:\n    x: int\n    x: int\n    name: str\n\n"
     "p = P(1, \"a\")\nprint(p.name)\n",
     "P() missing required argument: 'name'",
     "field annotated 'int' received value 'a'"),
    # --- the None literal in an operand position (2026-12-09 on the typed
    # planes; CPython's TypeError, at compile time). The oracle's converter
    # kept answering bytes for eight of the shapes until 2026-12-23 - the
    # literal became a null box or a null i8*, and the call read it
    # (rawstr_parse_float(i8* null), pyobj_mul(box, null),
    # pyobj_iter_keys(null)). The interpreter has no rule here: it runs
    # the program and answers CPython's own TypeError.
    ("none_literal_has_no_len",
     "print(len(None))\n",
     "object of type 'NoneType' has no len()", None),
    ("int_of_the_none_literal",
     "print(int(None))\n",
     "int() argument must be a string, a bytes-like object or a real "
     "number, not 'NoneType'", None),
    ("float_of_the_none_literal",
     "print(float(None))\n",
     "float() argument must be a string or a real number, not 'NoneType'",
     None),
    ("str_times_the_none_literal",
     "print('a' * None)\n",
     "unsupported operand type(s) for *: 'str' and 'NoneType'", None),
    ("str_concatenated_with_the_none_literal",
     's = "a"\nprint(s + None)\n',
     "unsupported operand type(s) for +: 'str' and 'NoneType'", None),
    ("str_format_with_the_none_literal",
     "print('%d' % None)\n",
     "unsupported operand type(s) for %: 'str' and 'NoneType'", None),
    ("list_times_the_none_literal",
     "print([1, 2] * None)\n",
     "unsupported operand type(s) for *: 'object' and 'NoneType'", None),
    ("for_over_the_none_literal",
     "for x in None:\n    print(x)\n",
     "'NoneType' object is not iterable", None),
    ("augmented_with_the_none_literal",
     "xs = [1]\nxs[0] += None\nprint(xs)\n",
     "unsupported operand type(s) for +=: 'object' and 'NoneType'", None),
    ("augmented_name_with_the_none_literal",
     "xs = [1]\nxs *= None\nprint(xs)\n",
     "unsupported operand type(s) for *=: 'object' and 'NoneType'", None),
    # the same literals where the converter meets them inside a function
    # (the oracle converts a function through its own paths)
    ("len_of_none_inside_a_function",
     "def f() -> int:\n    return len(None)\n\nprint(f())\n",
     "object of type 'NoneType' has no len()", None),
    ("for_over_none_inside_a_function",
     "def f() -> int:\n    for c in None:\n        print(c)\n    return 0\n\n"
     "print(f())\n",
     "'NoneType' object is not iterable", None),
]

# The self-hosted front end (the selfhosted plane, and the driver plane
# through siluc1) refuses the unpacking tokens at parse time, in its own
# words; everything else it refuses through the twin, with the same
# message as the Python plane. The Rust front end likewise, in its own.
# (id into MUST_REJECT, text on the self-hosted front end)
SELFHOSTED_TEXT = {
    "dict_display_unpacking": "unexpected token '**'",
    "dict_display_unpacking_with_a_literal_key": "unexpected token '**'",
    "typed_dict_display_unpacking": "unexpected token '**'",
    "dict_unpacking_in_a_call": "unexpected token '**'",
    "keyword_unpacking_in_a_call": "unexpected token '**'",
    "star_unpacking_in_a_list": "unexpected token '*'",
    "star_unpacking_in_a_set": "unexpected token '*'",
}

# the Rust oracle carries the mirror of a refusal (its other bails quote
# the shape it never learned). (id into MUST_REJECT, text)
RUST_MIRROR = {
    **SELFHOSTED_TEXT,
    "str_slot_initialized_with_none": "None cannot be used as str",
    "str_function_returns_none": "None cannot be used as str",
    "none_argument_for_a_str_parameter": "None cannot be used as str",
    "str_list_literal_holds_none": "None cannot be used as str",
    "falls_off_the_end_str": "function 'f' can fall off the end",
    "falls_off_the_end_pass": "function 'f' can fall off the end",
    "falls_off_the_end_one_path": "function 'g' can fall off the end",
    "falls_off_the_end_after_break": "function 'f' can fall off the end",
    "int_literal_out_of_i64_range": "integer literal out of i64 range",
    "record_built_with_too_few_arguments": "class ctor P: 1 args for 2 fields",
    "record_built_with_too_many_arguments": "class ctor P: 3 args for 2 fields",
    "record_field_declared_twice": "class ctor P: 2 args for 3 fields",
    # the None literal in an operand position: refuse_none_operand in the
    # oracle's converter, one site per place it meets the literal
    "none_literal_has_no_len": "len() with the None literal",
    "int_of_the_none_literal": "int() with the None literal",
    "float_of_the_none_literal": "float() with the None literal",
    "str_times_the_none_literal": "a binary operand with the None literal",
    "str_concatenated_with_the_none_literal":
        "str concatenation with the None literal",
    "str_format_with_the_none_literal": "a binary operand with the None literal",
    "list_times_the_none_literal": "a binary operand with the None literal",
    "for_over_the_none_literal":
        "the iterable of a for loop with the None literal",
    "augmented_with_the_none_literal":
        "an augmented assignment with the None literal",
    "augmented_name_with_the_none_literal":
        "an augmented assignment with the None literal",
    "len_of_none_inside_a_function": "len() with the None literal",
    "for_over_none_inside_a_function":
        "the iterable of a for loop with the None literal",
}

# (id, source, text): refused by the Rust oracle alone - the product
# planes answer CPython (these programs are in MATCH_PRODUCT)
RUST_ONLY_REFUSALS = [
    ("rust_oracle_refuses_a_name_rebound_to_another_kind",
     "x = 10\nx = x / 4\nprint(x)\n",
     "name 'x' is rebound to another kind"),
]


@pytest.mark.parametrize("plane", COMPILED + ["interpret"])
@pytest.mark.parametrize("name,src", MATCH_CPYTHON, ids=[c[0] for c in MATCH_CPYTHON])
def test_matches_cpython_on_every_plane(plane, name, src):
    crc, cout = sem._cpython(src)
    assert crc == 0, "case must be valid, succeeding CPython"
    rc, out = (_interp_full(src)[:2] if plane == "interpret"
               else _RUN[plane](src))
    assert rc is not None, f"{plane} refused the program: {out}"
    assert (rc, out) == (crc, cout)


@pytest.mark.parametrize("plane", PRODUCT + ["interpret"])
@pytest.mark.parametrize("name,src", MATCH_PRODUCT,
                         ids=[c[0] for c in MATCH_PRODUCT])
def test_matches_cpython_on_the_product_planes(plane, name, src):
    crc, cout = sem._cpython(src)
    assert crc == 0, "case must be valid, succeeding CPython"
    rc, out = (_interp_full(src)[:2] if plane == "interpret"
               else _RUN[plane](src))
    assert rc is not None, f"{plane} refused the program: {out}"
    assert (rc, out) == (crc, cout)


@pytest.mark.parametrize("plane", ["python", "selfhosted"])
@pytest.mark.parametrize("name,src", MATCH_INTERPRETER,
                         ids=[c[0] for c in MATCH_INTERPRETER])
def test_matches_the_interpreter(plane, name, src):
    irc, iout, _ = _interp_full(src)
    assert irc == 0, iout
    rc, out = _RUN[plane](src)
    assert rc is not None, f"{plane} refused the program: {out}"
    assert (rc, out) == (irc, iout)


@pytest.mark.parametrize("plane", COMPILED + ["interpret"])
@pytest.mark.parametrize("name,src,before,text", MUST_PANIC,
                         ids=[c[0] for c in MUST_PANIC])
def test_documented_divergence_panics_loudly(plane, name, src, before, text):
    if plane == "interpret":
        # Python's big ints and unenforced annotations: the interpreter
        # is the reference for `silu prove` and answers like CPython
        crc, cout = sem._cpython(src)
        assert (_interp_full(src)[:2]) == (crc, cout)
        return
    rc, out = _RUN[plane](src)
    assert rc is not None, f"{plane} refused the program: {out}"
    assert rc != 0 and out.startswith(before), out
    assert text in out[len(before):], out


@pytest.mark.parametrize("plane", PRODUCT + ["interpret"])
@pytest.mark.parametrize("name,src,before,text", MUST_PANIC_PRODUCT,
                         ids=[c[0] for c in MUST_PANIC_PRODUCT])
def test_documented_divergence_panics_loudly_on_product_planes(
        plane, name, src, before, text):
    if plane == "interpret":
        assert _interp_full(src)[:2] == sem._cpython(src)
        return
    rc, out = _RUN[plane](src)
    assert rc is not None, f"{plane} refused the program: {out}"
    assert rc != 0 and out.startswith(before), out
    assert text in out[len(before):], out


@pytest.mark.parametrize("plane", PRODUCT + ["interpret"])
@pytest.mark.parametrize("name,src,before,text", MUST_PANIC_RECORD,
                         ids=[c[0] for c in MUST_PANIC_RECORD])
def test_none_in_a_str_field_panics_loudly(plane, name, src, before, text):
    if plane == "interpret":
        # its field check runs when the value is stored
        irc, iout, ierr = _interp_full(src)
        assert irc != 0 and iout == before, (irc, iout, ierr)
        assert text in ierr, ierr
        return
    rc, out = _RUN[plane](src)
    assert rc is not None, f"{plane} refused the program: {out}"
    assert rc != 0 and out.startswith(before), out
    assert text in out[len(before):], out


def test_none_in_an_int_field_keeps_the_int_slot_rule():
    """Not a str slot: the literal is not refused at compile time (the
    documented `x: int = None` rule), the compiled planes say so at run
    time, the interpreter is untyped here like CPython."""
    src = "class R:\n    n: int\n\nr = R(None)\nprint(\"made\", r.n)\n"
    for plane in PRODUCT:
        rc, out = _RUN[plane](src)
        assert rc is not None and rc != 0, (plane, rc, out)
        assert out.startswith("TypeError: expected an int value"), out
    assert _interp_full(src)[:2] == (0, "made None\n")


@pytest.mark.parametrize("plane", PRODUCT + ["interpret"])
def test_a_none_answer_of_a_typed_callee_is_a_loud_attribute_error(plane):
    """The field read on a callee's answer goes through the dynamic
    attribute path, so a None answer is AttributeError there too (it
    used to read the None box as an instance block: SIGSEGV)."""
    src = ("class P:\n    n: int\n\n"
           "def mk(v: object) -> P:\n    if v is None:\n        return None\n"
           "    return P(v)\n\n"
           "print(mk(5).n)\nprint(\"before\")\nprint(mk(None).n)\n")
    text = "AttributeError: 'NoneType' object has no attribute 'n'"
    if plane == "interpret":
        # its message has no exception-class prefix
        irc, iout, ierr = _interp_full(src)
        assert irc != 0 and iout == "5\nbefore\n", (irc, iout, ierr)
        assert "'NoneType' object has no attribute 'n'" in ierr, ierr
        return
    rc, out = _RUN[plane](src)
    assert rc is not None, f"{plane} refused the program: {out}"
    # (the line in the panic is the callee's last one: `__silu_line` is
    # one global, not restored after a call inside the statement)
    assert rc != 0 and out.startswith("5\nbefore\n"), out
    assert text in out, out


# (id, source, text): `%` fails at run time between two dynamic values.
# The text is a printf format with the operator's symbol in it, and the
# symbol of `%` was pasted in as is until 2026-12-23: libc read `%:` as
# a conversion, the first type name went missing and the second came
# off a garbage pointer (`for %s' and '<junk>'`) - on both typed planes.
_FAILED_MOD = [
    # CPython's own text
    ("list_and_str",
     "def f(a: object, b: object) -> int:\n    print(a % b)\n    return 0\n\n"
     "def main() -> int:\n    f([1], \"a\")\n    return 0\n",
     "TypeError: unsupported operand type(s) for %: 'list' and 'str'"),
    # a format given a value it cannot take: CPython names the format
    # (`%d format: a real number is required, not list`); the planes say
    # which operator met which types
    ("format_and_list",
     "def f(a, b) -> int:\n    print(\"%d\" % b)\n    return 0\n\n"
     "def main() -> int:\n    f(5, [1])\n    return 0\n",
     "TypeError: unsupported operand type(s) for %: 'str' and 'list'"),
]


@pytest.mark.parametrize("plane", COMPILED)
@pytest.mark.parametrize("name,src,text", _FAILED_MOD, ids=[c[0] for c in _FAILED_MOD])
def test_a_failed_dynamic_mod_names_the_operator(plane, name, src, text):
    rc, out = _RUN[plane](src)
    assert rc is not None, f"{plane} refused the program: {out}"
    assert out.startswith(text), out


@pytest.mark.parametrize("plane", COMPILED)
@pytest.mark.parametrize("name,src,text,interp_text", MUST_REJECT,
                         ids=[c[0] for c in MUST_REJECT])
def test_unsupported_construct_is_a_compile_error(plane, name, src, text,
                                                  interp_text):
    rc, message = _RUN[plane](src)
    assert rc is None, f"{plane} compiled the program and ran: {message!r}"
    if plane == "rust":
        # the oracle's own refusals quote the shape it never learned;
        # where it mirrors the rule, the message is the same
        if name in RUST_MIRROR:
            assert RUST_MIRROR[name] in message, message
        return
    if plane == "python":
        assert text in message, message
    else:
        assert SELFHOSTED_TEXT.get(name, text) in message, message


@pytest.mark.parametrize("name,src,text,interp_text", MUST_REJECT,
                         ids=[c[0] for c in MUST_REJECT])
def test_interpreter_agrees_with_the_refusal(name, src, text, interp_text):
    """A refusal the interpreter can see without a type checker is its
    own preflight rule (the same words); every other one is a converter
    decision about an annotated slot, and the interpreter answers like
    CPython - as it does for `y: str = x[0]`."""
    irc, iout, ierr = _interp_full(src)
    if interp_text is None:
        assert (irc, iout) == sem._cpython(src), (irc, iout, ierr)
        return
    assert irc != 0 and not iout.strip(), (irc, iout)
    assert interp_text in ierr, ierr


@pytest.mark.parametrize("name,src,text", RUST_ONLY_REFUSALS,
                         ids=[c[0] for c in RUST_ONLY_REFUSALS])
def test_rust_oracle_refuses_what_it_cannot_express(name, src, text):
    """`x = 10; x = x / 4` keeps x dynamic. The oracle has no such slot
    for the name: it stored the double through the int global and
    print(x) showed the raw bits. It must bail, not answer."""
    rc, out = _rust_and_run(src)
    assert rc is None, f"rust oracle answered {out!r}"
    assert text in out, out


# --- the return analysis itself, on both of its forms ---------------------
# The converters run it on the IR (typed_helpers._definitely_returns),
# the interpreter's preflight on the AST (interpreter._definitely_returns).
# They must agree with each other and with the reading of the program.

_RETURN_ANALYSIS = [
    ("returns_on_every_path", "return 1\n", True),
    ("one_path_returns", "if n:\n    return 1\n", False),
    ("if_else_both_return",
     "if n:\n    return 1\nelse:\n    return 2\n", True),
    ("elif_chain_closed",
     "if n:\n    return 1\nelif n == 0:\n    return 0\nreturn -1\n", True),
    ("elif_chain_open",
     "if n:\n    return 1\nelif n == 0:\n    return 0\n", False),
    ("nested_if_else_open",
     "if n > 0:\n    if n > 5:\n        return 2\n    else:\n"
     "        return 1\n", False),
    ("nested_if_else_closed",
     "if n > 0:\n    if n > 5:\n        return 2\n    else:\n"
     "        return 1\nreturn 0\n", True),
    ("raise_exits", "raise ValueError('x')\n", True),
    ("empty_body", "pass\n", False),
    ("for_loop_can_finish",
     "for i in range(3):\n    if i == n:\n        return i\n", False),
    ("for_loop_with_a_return_after",
     "for i in range(3):\n    if i == n:\n        return i\nreturn -1\n", True),
    ("while_true_no_break",
     "while True:\n    n += 1\n    if n > 3:\n        return n\n", True),
    ("while_one_no_break",
     "while 1:\n    n += 1\n    if n > 3:\n        return n\n", True),
    ("while_true_with_a_break",
     "while True:\n    if n:\n        break\n", False),
    ("while_true_with_a_break_and_a_return_after",
     "while True:\n    if n > 3:\n        break\n    n += 1\nreturn n\n", True),
    ("while_true_break_inside_a_nested_loop",
     "while True:\n    for q in range(3):\n        if q:\n            break\n"
     "    if n > 3:\n        return n\n    n += 1\n", True),
    ("while_true_break_inside_a_nested_if",
     "while True:\n    if n > 3:\n        if n:\n            break\n", False),
    ("while_true_break_inside_a_match_case",
     "while True:\n    match n:\n        case 1:\n            break\n"
     "        case _:\n            n = n - 1\n", False),
    ("while_true_return_inside_a_match",
     "while True:\n    match n:\n        case 1:\n            return 10\n"
     "        case _:\n            n = n - 1\n", True),
    ("while_on_a_condition",
     "while n:\n    return 1\n", False),
    ("match_all_return_behind_a_wildcard",
     "match n:\n    case 1:\n        return 10\n    case _:\n"
     "        return 20\n", True),
    ("match_all_return_behind_a_capture",
     "match n:\n    case 1:\n        return 10\n    case x:\n"
     "        return x\n", True),
    ("match_wildcard_case_falls_through",
     "match n:\n    case 1:\n        return 10\n    case _:\n"
     "        k = 0\n", False),
    ("match_without_a_wildcard",
     "match n:\n    case 1:\n        return 10\n    case 2:\n"
     "        return 20\n", False),
    ("match_with_a_guarded_wildcard",
     "match n:\n    case 1:\n        return 10\n    case x if x:\n"
     "        return 1\n", False),
    ("match_nested_in_if_else",
     "if n:\n    match n:\n        case 1:\n            return 10\n"
     "        case _:\n            return 20\nelse:\n    return 0\n", True),
    ("statements_after_a_return_are_unreachable",
     "return 1\nn = 2\n", True),
]


def _ir_body(src: str):
    from silu.ir_generator import SiluIRGenerator

    module = SiluIRGenerator().visit(ast.parse(src))
    for stmt in module[1]:
        if isinstance(stmt, (list, tuple)) and stmt[0] == "func_def":
            return stmt[3]
    raise AssertionError("no function in the probe")


@pytest.mark.parametrize("name,body,expected", _RETURN_ANALYSIS,
                         ids=[c[0] for c in _RETURN_ANALYSIS])
def test_the_return_analysis_agrees_on_ir_and_ast(name, body, expected):
    from silu import interpreter, typed_helpers

    src = "def f(n: int) -> int:\n    " + body.replace("\n", "\n    ")
    assert typed_helpers._definitely_returns(_ir_body(src)) is expected
    fn = ast.parse(src).body[0]
    assert interpreter._definitely_returns(fn.body) is expected
