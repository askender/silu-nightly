"""Wave 5: comprehension scope and Json evaluation (2026-12-09).

Three ways the typed converter answered wrongly or crashed with an
internal error, on both converter planes (the Python module behind
`silu build` and the Silu twin that builds `siluc1`).

1. Comprehension targets are scoped to their comprehension in Python 3.
   A target that had no slot before (`ys = [q for q in xs]` with no
   other `q`) kept the slot the comprehension created, and a read
   afterwards answered the last element: `print(q)` printed 3 (the
   empty iterable: None) where CPython raises NameError. The name is
   now unknown again after its comprehension - a read is refused at
   compile time exactly like a read of a never-defined name - while any
   later real binding of the same name takes the slot back (no second
   `@"q"`, and the bytes of every such program are unchanged).

2. A list / dict literal stored for a Json value was evaluated twice:
   once as a dynamic container, then rebuilt as the raw Json one, so
   every element ran twice (`xs: list[Json] = [[f()]]` - three times
   for `[[[h()]]]`). Each part is now evaluated exactly once.

2b. `q: int = 3` on a DYNAMIC module variable stored the raw int into
   the box slot: invalid IR on the Python plane, a far-away crash on
   the self-hosted one. The annotated value is stored boxed now. This
   is what makes `q: int = 3` after a comprehension work at module
   level; the function level always made a second, typed slot.

3. The tagged runtime is emitted lazily by Json annotations; a
   `json_*` builtin in a module without one used it with nothing
   emitted: `AttributeError: 'TypedCodegen' object has no attribute
   'tagged_new_scalar'`. It is emitted on first use now and the
   builtins answer as the interpreter does.

Expected values come from running CPython (plain Python programs) or
`silu interpret` (Json is a Silu built-in) when the test runs; they are
never hand-written. The refusal text of a leak is compared with the
refusal text of a never-defined name compiled in the same run.
"""

import os
import re
import subprocess
import sys
import tempfile
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "tests"))

import asan_run  # noqa: E402
import runtime_reach as rr  # noqa: E402
from tests import asan_programs as ap  # noqa: E402
from tests import refusal_words  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

PY = sys.executable
SILUC1 = os.path.join(REPO, "siluc1")
PLANES = ("pybuild", "siluc1")

# rc / stdout of the run, the last line of a refusal, the module text
Run = namedtuple("Run", "rc stdout msg ll")


def _last(text):
    return text.strip().split("\n")[-1]


def _pybuild(src):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        binary = os.path.join(td, "p")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([PY, "-m", "silu", "build", path, "-o", binary],
                           capture_output=True, text=True, cwd=REPO,
                           timeout=600)
        if r.returncode != 0:
            return Run(None, "", _last(r.stderr + r.stdout), None)
        r2 = subprocess.run([binary], capture_output=True, text=True,
                            timeout=120)
        return Run(r2.returncode, r2.stdout, "", None)


def _selfhosted(src):
    sem._ensure_siluc1()
    r = subprocess.run([SILUC1], input=src, capture_output=True, text=True,
                       cwd=REPO, timeout=600)
    if r.returncode != 0 or not r.stdout:
        return Run(None, "", _last(r.stdout + r.stderr), None)
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "p.ll")
        binary = os.path.join(td, "p")
        with open(ll, "w") as h:
            h.write(r.stdout)
        c = subprocess.run(["clang", "-O1", ll, "-lm", "-o", binary],
                           capture_output=True, text=True, timeout=600)
        if c.returncode != 0:
            return Run("BADCODE", "", "clang: " + _last(c.stderr), r.stdout)
        r2 = subprocess.run([binary], capture_output=True, text=True,
                            timeout=120)
    return Run(r2.returncode, r2.stdout, "", r.stdout)


_PLANE_RUN = {"pybuild": _pybuild, "siluc1": _selfhosted}


def _reference(kind, src):
    """CPython (`py`) or the Silu interpreter (`interp`): (rc, stdout,
    stderr) - the reference planes, each in one process."""
    with tempfile.TemporaryDirectory() as td:
        if kind == "py":
            path = os.path.join(td, "p.py")
            cmd = [PY, path]
        else:
            path = os.path.join(td, "p.si")
            cmd = [PY, "-m", "silu", "interpret", path]
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run(cmd, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, cwd=REPO, timeout=300)
    return r.returncode, r.stdout, r.stderr


def _why(run):
    """What a refusal says about the program: the plane's prefix
    (Error building <path>:, the exception class) stripped."""
    msg = re.sub(r"^Error building .*/p\.si: ", "", run.msg)
    return refusal_words(re.sub(r"^[A-Za-z]+Error: ", "", msg))


# ---------------------------------------------------------------- programs

# the read of a comprehension-only target, in the forms a name can be
# read; each is compared with the same read of a never-defined name
NEVER_DEFINED_READS = {
    "print(q)": "print({name})\n",
    "attribute": "print({name}.x)\n",
    "called": "{name}(1)\n",
    "aug_assign": "{name} += 1\n",
}

LEAKS = [
    # (id, source, target, read form)
    ("module",
     "xs = [1, 2, 3]\nys = [q for q in xs]\nprint(ys)\nprint(q)\n", "q",
     "print(q)"),
    ("function",
     "def f(xs):\n    ys = [q for q in xs]\n    return ys, q\n"
     "print(f([1, 2, 3]))\n", "q", "print(q)"),
    ("empty_iterable",
     "xs = []\nys = [q for q in xs]\nprint(ys)\nprint(q)\n", "q",
     "print(q)"),
    ("empty_iterable_in_function",
     "def f(xs):\n    ys = [q for q in xs]\n    return q\nprint(f([]))\n",
     "q", "print(q)"),
    ("dict_comp",
     "d = {q: q for q in [1, 2]}\nprint(d)\nprint(q)\n", "q", "print(q)"),
    ("set_comp",
     "s = {q for q in [1, 2]}\nprint(s)\nprint(q)\n", "q", "print(q)"),
    ("tuple_target_first",
     "rows = [(1, 'a'), (2, 'b')]\nys = [n for n, s in rows]\n"
     "print(ys)\nprint(n)\n", "n", "print(q)"),
    ("tuple_target_second",
     "rows = [(1, 'a'), (2, 'b')]\nys = [n for n, s in rows]\n"
     "print(ys)\nprint(s)\n", "s", "print(q)"),
    ("nested_inner",
     "ys = [[y for y in row] for row in [[1], [2]]]\nprint(ys)\n"
     "print(y)\n", "y", "print(q)"),
    ("nested_outer",
     "ys = [[y for y in row] for row in [[1], [2]]]\nprint(ys)\n"
     "print(row)\n", "row", "print(q)"),
    ("str_target",
     'ws = ["a", "b"]\nys = [w for w in ws]\nprint(ys)\nprint(w)\n', "w",
     "print(q)"),
    ("aug_assign",
     "xs = [1]\nys = [q for q in xs]\nq += 1\n", "q", "aug_assign"),
    ("inside_expression",
     "xs = [1]\nys = [q for q in xs]\nprint(1 + q)\n", "q", "print(q)"),
    ("call_argument",
     "xs = [1]\nys = [q for q in xs]\nprint(len(str(q)))\n", "q",
     "print(q)"),
    ("attribute",
     "xs = [1]\nys = [q for q in xs]\nprint(q.x)\n", "q", "attribute"),
    ("called",
     "xs = [1]\nys = [q for q in xs]\nq(1)\n", "q", "called"),
    ("read_before_later_binding",
     "ys = [q for q in [1]]\nprint(q)\nq = 5\nprint(ys, q)\n", "q",
     "print(q)"),
    ("second_comprehension",
     "ys = [q for q in [1, 2]]\nzs = [q for q in [3]]\nprint(zs)\n"
     "print(q)\n", "q", "print(q)"),
    ("function_reads_module_target",
     "ys = [q for q in [1]]\ndef f():\n    return q + 1\nprint(f())\n",
     "q", "print(q)"),
]

# (id, source): compile, run, and answer as CPython does
UNCHANGED = [
    # a later real assignment of the same name, at module level
    ("later_assign_int_module",
     "xs = [1, 2, 3]\nys = [q for q in xs]\nq = 5\nprint(ys, q)\n"),
    ("later_assign_str_module",
     'xs = [1, 2, 3]\nys = [q for q in xs]\nq = "s"\nprint(ys, q)\n'),
    ("later_assign_list_module",
     "xs = [1, 2, 3]\nys = [q for q in xs]\nq = [1]\nprint(ys, q)\n"),
    ("later_assign_float_module",
     "xs = [1, 2, 3]\nys = [q for q in xs]\nq = 2.5\nprint(ys, q)\n"),
    ("later_ann_int_module",
     "xs = [1, 2, 3]\nys = [q for q in xs]\nq: int = 3\nprint(ys, q)\n"),
    # ... and inside a function
    ("later_assign_int_function",
     "def f(xs):\n    ys = [q for q in xs]\n    q = 5\n    return ys, q\n"
     "print(f([1, 2, 3]))\n"),
    ("later_assign_str_function",
     'def f(xs):\n    ys = [q for q in xs]\n    q = "s"\n    return ys, q\n'
     "print(f([1, 2, 3]))\n"),
    ("later_assign_list_function",
     "def f(xs):\n    ys = [q for q in xs]\n    q = [1]\n    return ys, q\n"
     "print(f([1, 2, 3]))\n"),
    ("later_ann_int_function",
     "def f(xs):\n    ys = [q for q in xs]\n    q: int = 3\n    return ys, q\n"
     "print(f([1, 2, 3]))\n"),
    ("later_ann_str_function",
     'def f(xs):\n    ys = [q for q in xs]\n    q: str = "s"\n'
     "    return ys, q\nprint(f([1, 2, 3]))\n"),
    # shadowing: a name that already holds a dynamic value gets it back
    ("dynamic_shadow",
     "q = [0]\nys = [q for q in [1, 2, 3]]\nprint(ys, q)\n"),
    ("dynamic_shadow_in_function",
     "q = [9]\ndef f(xs):\n    return [q for q in xs]\nprint(f([1]), q)\n"),
    # the target inside its own comprehension
    ("target_in_element_and_condition",
     "xs = [1, 2, 3, 4, 5, 6]\n"
     "ys = [x * 10 for x in xs if x % 2 == 0 if x > 2]\nprint(ys)\n"),
    ("nested_shared_names",
     "rows = [[1, 2], [3]]\nys = [[y for y in row] for row in rows]\n"
     "print(ys)\n"),
    ("str_targets",
     "ws = ['ab', 'cd']\nys = [w for w in ws]\nzs = [c for c in 'hey']\n"
     "print(ys, zs)\n"),
    ("tuple_target",
     "rows = [(1, 'a'), (2, 'b')]\nys = [n for n, s in rows]\nprint(ys)\n"),
    # a function whose comprehension target is a module-level
    # comprehension-only name: its own, and the module's stays retired
    ("function_target_like_module_target",
     "xs = [1]\nys = [q for q in xs]\ndef f(zs):\n    return [q for q in zs]\n"
     "print(ys, f([2]))\nq = 7\nprint(q)\n"),
    ("function_rebinds_module_target",
     "xs = [1]\nys = [q for q in xs]\ndef f():\n    q = 5\n    return q\n"
     "print(ys, f())\nq = 7\nprint(q)\n"),
    # every other binding form after the comprehension
    ("rebind_for_range",
     "ys = [q for q in [1, 2, 3]]\nfor q in range(3):\n    print(q)\n"),
    ("rebind_for_list",
     "xs = [7, 8]\nys = [q for q in [1, 2, 3]]\nfor q in xs:\n    print(q)\n"),
    ("rebind_for_str",
     "ys = [q for q in [1, 2, 3]]\nfor q in \"abc\":\n    print(q)\n"),
    ("rebind_for_typed_str_list",
     "ws: list[str] = ['a', 'b']\nys = [q for q in [1, 2, 3]]\n"
     "for q in ws:\n    print(q)\n"),
    ("rebind_for_tuple",
     "rows = [(1, 2), (3, 4)]\nys = [q for q in [1, 2, 3]]\n"
     "for q, r in rows:\n    print(q, r)\n"),
    ("rebind_tuple_assign",
     "ys = [q for q in [1, 2, 3]]\nq, r = 4, 5\nprint(ys, q, r)\n"),
    ("rebind_multi_assign",
     "ys = [q for q in [1, 2, 3]]\nq = r = 4\nprint(ys, q, r)\n"),
    ("rebind_aug_after_assign",
     "ys = [q for q in [1, 2]]\nq = 1\nq += 5\nprint(ys, q)\n"),
    ("rebind_match_capture_in_function",
     "def f(xs):\n    ys = [q for q in xs]\n    v = 5\n    match v:\n"
     "        case q:\n            pass\n    return ys, q\nprint(f([1]))\n"),
    ("rebind_none_bool_call",
     "def g():\n    return 9\nys = [q for q in [1]]\nq = None\nprint(q)\n"
     "q = True\nprint(q)\nq = g()\nprint(ys, q)\n"),
    ("second_comprehension_then_binding",
     "ys = [q for q in [1, 2, 3]]\nzs = [q for q in [4, 5]]\nq = 9\n"
     "print(ys, zs, q)\n"),
]

# the typed-shadow refusals are a separate, older boundary: unchanged
TYPED_SHADOW = [
    ("shadow_typed_int",
     "q = 7\nys = [q for q in [1, 2, 3]]\nprint(ys, q)\n",
     "comprehension target 'q' shadows a i64 variable and the elements "
     "are not of that kind - rename the target"),
    ("shadow_typed_str",
     "q = 'init'\ndef f(xs):\n    return [q for q in xs]\nprint(f([1]), q)\n",
     "comprehension target 'q' shadows a rawstr variable and the "
     "elements are not of that kind - rename the target"),
]

# Json-target container literals: the traced function must run exactly
# once (and have exactly one call site in the module); the interpreter
# is the reference (Json is a Silu built-in).
# (id, source, traced function, check under the sanitizer)
_TRACE_FN = "def f():\n    print('called')\n    return 1\n"

SINGLE_EVALUATION = [
    ("list_of_json_lists", _TRACE_FN +
     "xs: list[Json] = [[f()]]\nprint(len(xs))\n", "f", True),
    ("dict_of_json", "def v():\n    print('called')\n    return 1\n"
     "d: dict[str, Json] = {'a': [v()]}\nprint(len(d))\n", "v", True),
    ("dict_subscript_store", _TRACE_FN +
     "d: dict[str, Json] = {'a': 0}\nd['a'] = [f()]\nprint(len(d))\n", "f",
     True),
    ("list_subscript_store", _TRACE_FN +
     "xs: list[Json] = [0]\nxs[0] = [f()]\nprint(len(xs))\n", "f", True),
    ("scalar_after_nested", "def g():\n    print('called')\n    return 2\n"
     "xs: list[Json] = [[1, g()]]\nprint(len(xs))\n", "g", True),
    ("twice_nested", "def h():\n    print('called')\n    return 3\n"
     "xs: list[Json] = [[[h()]]]\nprint(len(xs))\n", "h", True),
    ("thrice_nested", _TRACE_FN +
     "xs: list[Json] = [[[[f()]]]]\nprint(len(xs))\n", "f", True),
    ("json_init_list", _TRACE_FN +
     "v: Json = [f()]\nprint(json_tag(v))\n", "f", False),
    ("json_init_dict", _TRACE_FN +
     "v: Json = {'a': f()}\nprint(json_tag(v))\n", "f", False),
    ("repeat_literal", _TRACE_FN +
     "xs: list[Json] = [[f()]] * 3\nprint(len(xs))\n", "f", True),
    ("dict_in_list", _TRACE_FN +
     "xs: list[Json] = [{'a': f()}]\nprint(len(xs))\n", "f", True),
    ("list_in_dict", _TRACE_FN +
     "d: dict[str, Json] = {'a': [f()]}\nprint(len(d))\n", "f", True),
    ("dict_in_dict", _TRACE_FN +
     "d: dict[str, Json] = {'a': {'b': f()}}\nprint(len(d))\n", "f", True),
    ("json_tag_nested", _TRACE_FN +
     "print(json_tag([[f()]]))\n", "f", False),
    ("json_list_nested", _TRACE_FN +
     "xs = json_list([f()])\nprint(len(xs))\n", "f", False),
    ("json_free_nested", _TRACE_FN +
     "print(json_free([[f()]]))\n", "f", False),
    ("field_constructor",
     "class C:\n    xs: list[Json]\n" + _TRACE_FN +
     "c = C([[f()]])\nprint(len(c.xs))\n", "f", True),
    ("field_write",
     "class C:\n    xs: list[Json]\n" + _TRACE_FN +
     "c = C([])\nc.xs = [[f()]]\nprint(len(c.xs))\n", "f", True),
    ("function_local", _TRACE_FN +
     "def g():\n    xs: list[Json] = [[f()]]\n    return len(xs)\n"
     "print(g())\n", "f", True),
    ("str_and_scalar_parts", _TRACE_FN +
     "xs: list[Json] = [['a', 1, 2.5, True], [f()]]\n"
     "print(json_tag(xs[1]))\n", "f", True),
]

# CPython's order: elements left to right; a dict literal evaluates its
# key before its value; a subscript store evaluates the value first,
# then the container, then the key
EVALUATION_ORDER = [
    ("elements_left_to_right",
     "def a():\n    print('a')\n    return 1\n"
     "def b():\n    print('b')\n    return 2\n"
     "xs: list[Json] = [[a()], [b()], a()]\nprint(len(xs))\n"),
    ("key_before_value",
     "def k():\n    print('key')\n    return 'a'\n"
     "def v():\n    print('val')\n    return 1\n"
     "d: dict[str, Json] = {k(): [v(), v()]}\nprint(len(d))\n"),
    ("value_before_container_and_key",
     "def idx():\n    print('idx')\n    return 0\n" + _TRACE_FN +
     "xs: list[Json] = [0]\nxs[idx()] = [f()]\nprint(len(xs))\n"),
    ("value_before_dict_and_key",
     "def k():\n    print('key')\n    return 'b'\n" + _TRACE_FN +
     "d: dict[str, Json] = {'a': 0}\nd[k()] = [f()]\nprint(len(d))\n"),
]

# a container whose element kind only its evaluation tells: refused
# loudly, never evaluated twice
STORE_REFUSED = [
    ("field_subscript_store",
     "class C:\n    xs: list[Json]\n" + _TRACE_FN +
     "c = C([0])\nc.xs[0] = [f()]\nprint(len(c.xs))\n",
     "storing a list or dict literal here would evaluate its parts twice:"
     " the container's element kind is known only after the container"
     " itself is evaluated - bind the literal to a variable first"),
]

# the json_* builtins with no Json annotation anywhere in the module:
# the interpreter is the reference. (id, source)
JSON_BUILTINS = [
    ("tag_list", "print(json_tag([1, 2]))\n"),
    ("tag_int", "print(json_tag(1))\n"),
    ("tag_str", "print(json_tag('a'))\n"),
    ("tag_dict", "print(json_tag({'a': 1}))\n"),
    ("tag_float", "print(json_tag(1.5))\n"),
    ("tag_bool", "print(json_tag(True))\n"),
    ("tag_empty_list", "print(json_tag([]))\n"),
    ("tag_empty_dict", "print(json_tag({}))\n"),
    ("tag_nested_literal", "print(json_tag([1, [2, 3], {'a': 4}]))\n"),
    ("tag_call_once", _TRACE_FN + "print(json_tag([f()]))\n"),
    ("int_scalar", "print(json_int(1))\n"),
    ("int_neg", "print(json_int(-7))\n"),
    ("float_scalar", "print(json_float(1.5))\n"),
    ("bool_scalar", "print(json_bool(True))\n"),
    ("str_scalar", "print(json_str('ab'))\n"),
    ("free_int", "print(json_free(1))\n"),
    ("free_list", "print(json_free([1, 2]))\n"),
    ("list_of_scalar", "xs = json_list([1, 2])\nprint(len(xs))\n"),
    ("first_use_in_function",
     "def f():\n    return json_tag(7)\nprint(f())\n"),
    ("first_use_in_function_local",
     "def f():\n    v = json_int(7)\n    return v + 1\nprint(f())\n"),
    ("first_use_in_loop",
     "for i in range(3):\n    print(json_tag(i))\n"),
    ("chain", "print(json_tag(json_float(2.5)))\n"),
    ("chain_int", "print(json_tag(json_int(2)))\n"),
    ("chain_str", "print(json_str(json_str('ab')))\n"),
    ("of_float_variable", "x = 2.5\nprint(json_tag(x))\n"),
    ("of_bool_variable", "x = True\nprint(json_tag(x))\n"),
    ("of_str_variable", "x = 'abc'\nprint(json_tag(x))\n"),
]

# wrong-member uses: the checked unwrappers abort at run time, with
# the text both planes already use when a Json annotation exists
JSON_WRONG_MEMBER = [
    ("int_of_str", "print(1)\nprint(json_int('a'))\n"),
    ("int_of_list", "print(1)\nprint(json_int([1]))\n"),
    ("str_of_list", "print(1)\nprint(json_str([1]))\n"),
]

# not Json values for a Json slot: refused by name (the interpreter
# would convert some of them) - with these words. None of these may
# crash the converter. The last one is an older boundary, unchanged
# here: a Json builtin's result bound to an unannotated variable is a
# dynamic box, and a dynamic value does not become Json
# (`v: Json = json_float(2.5)` does).
JSON_REFUSED = [
    ("dynamic_variable", "xs = [1, 2]\nprint(json_tag(xs))\n",
     "cannot unbox into json"),
    ("none", "print(json_tag(None))\n", "cannot unbox into json"),
    ("typed_int_list", "xs: list[int] = [1, 2]\nprint(json_tag(xs))\n",
     "cannot coerce rawlist_i64 to json"),
    ("typed_str_int_dict",
     "d: dict[str, int] = {'a': 1}\nprint(json_tag(d))\n",
     "cannot coerce rawdict_si to json"),
    ("record_instance",
     "class P:\n    x: int\np = P(1)\nprint(json_tag(p))\n",
     "cannot coerce instance:P to json"),
    ("json_dict_into_dynamic", "d = json_dict({'a': 1})\nprint(len(d))\n",
     "cannot box a rawdict_sj into a dynamic value"),
    ("builtin_result_in_dynamic_variable",
     "v = json_float(2.5)\nprint(json_tag(v))\n", "cannot unbox into json"),
]

INTERNAL_ERROR = re.compile(
    r"has no attribute|KeyError|Traceback|'NoneType'|'TypedCodegen'")


# ---------------------------------------------------------------- runner

ALL = {}

ALL.update({pid: src for pid, src, _t, _f in LEAKS})
for pid, src, target, form in LEAKS:
    ALL["never/" + pid] = NEVER_DEFINED_READS[form].format(name=target)
ALL.update({pid: src for pid, src in UNCHANGED})
ALL.update({pid: src for pid, src, _text in TYPED_SHADOW})
ALL.update({pid: src for pid, src, _fn, _a in SINGLE_EVALUATION})
ALL.update({pid: src for pid, src in EVALUATION_ORDER})
ALL.update({pid: src for pid, src, _text in STORE_REFUSED})
ALL.update({pid: src for pid, src in JSON_BUILTINS})
ALL.update({pid: src for pid, src in JSON_WRONG_MEMBER})
ALL.update({pid: src for pid, src, _text in JSON_REFUSED})
assert len(ALL) == (
    len(LEAKS) * 2 + len(UNCHANGED) + len(TYPED_SHADOW)
    + len(SINGLE_EVALUATION) + len(EVALUATION_ORDER) + len(STORE_REFUSED)
    + len(JSON_BUILTINS) + len(JSON_WRONG_MEMBER) + len(JSON_REFUSED)), (
    "a program id is used twice")

# the programs CPython can run as they are (the rest use Json)
PYTHON_IDS = ([pid for pid, _s, _t, _f in LEAKS]
              + [pid for pid, _s in UNCHANGED]
              + [pid for pid, _s, _text in TYPED_SHADOW])

# light subprocesses (two compilers, clang, an interpreter): more of
# them in flight than the sanitizer builds, which are clang-heavy
WORKERS = min(24, (os.cpu_count() or 2) * 3)


def _run_job(job):
    kind, pid = job
    src = ALL[pid]
    if kind in ("interp", "py"):
        return job, _reference(kind, src)
    return job, _PLANE_RUN[kind](src)


JOBS = [(kind, pid) for pid in ALL for kind in PLANES]
JOBS += [("interp", pid) for pid in ALL]
JOBS += [("py", pid) for pid in PYTHON_IDS]


@pytest.fixture(scope="module")
def results():
    sem._ensure_siluc1()
    out = {}
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for job, result in ex.map(_run_job, JOBS):
            out[job] = result
    return out


ASAN_IDS = [s[0] for s in SINGLE_EVALUATION if s[3]]


@pytest.fixture(scope="module")
def asan_built():
    """{(program id, plane): (workdir, ASan binary, plain binary)}: the
    sanitizer builds of every program marked for it, made in parallel
    once for the whole module and removed afterwards."""
    cells = [(pid, ALL[pid].encode("utf-8"), b"", ap.PLANE_NAMES)
             for pid in ASAN_IDS]
    built = ap.build_cells(cells)
    yield built
    ap.discard(built)


def compiled(results, pid):
    """{plane: Run} of one program on both compiled planes."""
    return {plane: results[(plane, pid)] for plane in PLANES}


# ------------------------------------------------- 1. comprehension scope

@pytest.mark.parametrize("pid,src,target,form", LEAKS,
                         ids=[case[0] for case in LEAKS])
def test_comprehension_only_target_is_unknown_afterwards(results, pid, src,
                                                         target, form):
    """CPython raises NameError for the read; the compiled planes refuse
    it at compile time with the text they use for a never-defined name
    (the interpreter raises it at run time, after the same output)."""
    rc, stdout, stderr = results[("py", pid)]
    assert rc != 0 and "name '%s' is not defined" % target in stderr, stderr
    irc, istdout, _ierr = results[("interp", pid)]
    assert irc != 0 and istdout == stdout, (istdout, stdout)
    for plane, run in compiled(results, pid).items():
        assert run.rc is None, (plane, run.rc, run.stdout)   # refused
        never = results[(plane, "never/" + pid)]
        assert never.rc is None, (plane, never.msg)
        assert _why(run) == _why(never), (plane, _why(run), _why(never))


@pytest.mark.parametrize("pid,src", UNCHANGED, ids=[u[0] for u in UNCHANGED])
def test_later_bindings_and_shadowing_unchanged(results, pid, src):
    """The program still compiles, answers as CPython does, and its
    module is valid with no symbol defined twice."""
    want = results[("py", pid)]
    assert want[0] == 0, want
    for plane, run in compiled(results, pid).items():
        assert (run.rc, run.stdout) == (want[0], want[1]), (plane, run)
    _check_module(results[("siluc1", pid)].ll)


@pytest.mark.parametrize("pid,src,text", TYPED_SHADOW,
                         ids=[t[0] for t in TYPED_SHADOW])
def test_typed_shadow_refusal_unchanged(results, pid, src, text):
    """A typed slot shadowed by elements of another kind was refused
    before this change and still is, with the same words."""
    rc, _out, stderr = results[("py", pid)]
    assert rc == 0, stderr
    for plane, run in compiled(results, pid).items():
        assert run.rc is None and _why(run) == text, (plane, _why(run))


# ------------------------------------------------------ 2. single evaluation

@pytest.mark.parametrize("pid,src,traced,asan", SINGLE_EVALUATION,
                         ids=[s[0] for s in SINGLE_EVALUATION])
def test_json_container_literal_parts_run_once(results, pid, src, traced,
                                               asan):
    """Both planes answer as the interpreter does, the traced call ran
    exactly once, and the module has exactly one call site for it: no
    dynamic container is built and thrown away any more (that was the
    second evaluation, and a leak with it)."""
    want = results[("interp", pid)]
    assert want[0] == 0 and want[1].count("called\n") == 1, want
    for plane, run in compiled(results, pid).items():
        assert (run.rc, run.stdout) == (want[0], want[1]), (plane, run)
    ll = results[("siluc1", pid)].ll
    user = _user_code(ll)
    sites = user.count('@"%s"(' % traced)
    assert sites == 2, (sites, "the definition and ONE call site")
    if asan:
        # every container of the program is built raw, for its Json slot
        assert 'call {i32, i8*}* @"create_list"()' not in user
        assert 'call {i32, i8*}* @"create_dict"()' not in user
    _check_module(ll)


@pytest.mark.parametrize("pid,src", EVALUATION_ORDER,
                         ids=[e[0] for e in EVALUATION_ORDER])
def test_json_literal_evaluation_order(results, pid, src):
    want = results[("interp", pid)]
    assert want[0] == 0, want
    for plane, run in compiled(results, pid).items():
        assert (run.rc, run.stdout) == (want[0], want[1]), (plane, run)


@pytest.mark.parametrize("pid,src,text", STORE_REFUSED,
                         ids=[s[0] for s in STORE_REFUSED])
def test_store_into_unknown_container_is_refused_not_repeated(results, pid,
                                                               src, text):
    """The interpreter evaluates the literal once; a plane that cannot
    build it in place says so instead of evaluating it twice."""
    assert results[("interp", pid)][0] == 0
    for plane, run in compiled(results, pid).items():
        assert run.rc is None and _why(run) == text, (plane, _why(run))


def test_sanitizer_reports_a_known_overread():
    """The control: this toolchain really reports an over-read."""
    assert asan_run.control() == "heap-buffer-overflow"


@pytest.mark.parametrize("pid", ASAN_IDS, ids=ASAN_IDS)
def test_json_single_evaluation_under_asan(pid, results, asan_built):
    """Real AddressSanitizer on both planes: no report, and the
    instrumented program answers what the plain one and the
    interpreter do."""
    want = results[("interp", pid)]
    assert want[0] == 0, want
    for plane in ap.PLANE_NAMES:
        _work, asan_binary, plain_binary = asan_built[(pid, plane)]
        result, plain = ap.verdict(asan_binary, plain_binary)
        assert result.kind is None, (plane, result.summary,
                                     result.stderr[-3000:])
        assert plain == (want[0], want[1].encode("utf-8")), (plane, plain)
        assert (result.returncode, result.stdout) == plain, (plane, result)


# --------------------------------------------------- 3. json_* first use

@pytest.mark.parametrize("pid,src", JSON_BUILTINS,
                         ids=[j[0] for j in JSON_BUILTINS])
def test_json_builtins_without_annotation(results, pid, src):
    """No Json annotation in the module: both planes answer as the
    interpreter does (they crashed with an internal error)."""
    want = results[("interp", pid)]
    assert want[0] == 0, want
    for plane, run in compiled(results, pid).items():
        assert (run.rc, run.stdout) == (want[0], want[1]), (plane, run)
    _check_module(results[("siluc1", pid)].ll)


@pytest.mark.parametrize("pid,src", JSON_WRONG_MEMBER,
                         ids=[j[0] for j in JSON_WRONG_MEMBER])
def test_json_wrong_member_panics_the_same(results, pid, src):
    """A checked unwrapper on the wrong member: the compiled planes
    stop with the output printed so far (the interpreter stops too)."""
    irc, istdout, _ierr = results[("interp", pid)]
    assert irc != 0 and istdout == "1\n", (irc, istdout)
    for plane, run in compiled(results, pid).items():
        assert run.rc != 0, (plane, run.rc)
        lines = run.stdout.split("\n")
        assert lines[-2].startswith("TypeError: wrong Json member"), lines
        assert "\n".join(lines[:-2]) + "\n" == istdout, (plane, run.stdout)


@pytest.mark.parametrize("pid,src,text", JSON_REFUSED,
                         ids=[j[0] for j in JSON_REFUSED])
def test_json_refusals_are_named_not_internal(results, pid, src, text):
    """A value that is not a Json one is refused by name, with the same
    words on both planes - never an internal error or a crash."""
    for plane, run in compiled(results, pid).items():
        assert run.rc is None, (plane, run.rc, run.stdout)
        assert _why(run) == text, (plane, _why(run))


def test_no_internal_error_anywhere(results):
    """Sweep: no program of this module made a converter crash."""
    for (kind, pid), run in results.items():
        if kind in PLANES and isinstance(run, Run) and run.rc is None:
            assert run.msg and not INTERNAL_ERROR.search(run.msg), (
                kind, pid, run.msg)


# ---------------------------------------------------------- IR structure

_GLOBAL_DEF = re.compile(r'^@("[^"]+"|[^\s(=]+)\s*=', re.M)
_FUNC_DEF = re.compile(r'^define [^@]*@("[^"]+"|[^\s(]+)\(', re.M)
_LOCAL_DEF = re.compile(r'^\s+%("[^"]+"|[^\s=]+)\s*=', re.M)


def _duplicates(names):
    seen, twice = set(), set()
    for name in names:
        (twice if name in seen else seen).add(name)
    return sorted(twice)


def _user_code(ll):
    """The bodies of the functions the program defines (`main` among
    them): every function the runtime prefix does not define."""
    runtime = rr.runtime_functions()
    out = []
    for m in rr.DEFINE.finditer(ll):
        if m.group(1) not in runtime:
            end = ll.find("\n}\n", m.end())
            assert end >= 0, m.group(1)
            out.append(ll[m.start():end])
    return "\n".join(out)


def _check_module(ll):
    """The self-hosted module verifies, and defines no symbol twice: no
    second `@"q"` for a name a comprehension created a slot for, no
    second `%"q"`."""
    assert ll, "no module"
    from llvmlite import binding as llvm

    llvm.parse_assembly(ll).verify()
    assert not _duplicates(
        _GLOBAL_DEF.findall(ll) + _FUNC_DEF.findall(ll)), "global twice"
    for body in re.findall(r"^define .*?^\}", ll, re.M | re.S):
        assert not _duplicates(_LOCAL_DEF.findall(body)), (
            "local twice in\n" + body[:400])


def test_retired_then_rebound_name_has_one_slot():
    """`q` gets its slot from the comprehension and takes it back at the
    real assignment: `@"q"` is defined once, and both stores - the
    loop's bind and the assignment - go to that slot."""
    ll = _selfhosted(
        "xs = [1, 2, 3]\nys = [q for q in xs]\nq = 5\nprint(ys, q)\n").ll
    _check_module(ll)
    assert len([line for line in ll.split("\n")
                if line.startswith('@"q" =')]) == 1
    stores = [line for line in ll.split("\n")
              if line.startswith("  store ")
              and line.rstrip().endswith('{i32, i8*}** @"q"')]
    assert len(stores) == 2, stores
