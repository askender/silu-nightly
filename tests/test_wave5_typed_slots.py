"""Wave 5 typed-slot kind-safety gate.

An explicitly annotated typed slot (``q: list[int]``, ``a: str``,
``t: T``) keeps its annotated representation, so a value of ANOTHER kind
must never be bound to it silently: refused at compile time when the
kind is known there, by a tag-checked unbox at run time when the value
is dynamic. Before this wave three binding paths did not check kinds:

- loop targets: ``q: list[int] = [1]`` + ``for q in [1, 2]`` unboxed
  each int box as a list struct (SIGSEGV) and a tuple ``(1, "a")``
  printed as ``[1, 1]``;
- assignments of a literal of another kind (``q = {'a': 1}``,
  ``q = (1, 2)``, ``q = "xy"``) and of a dynamic value: the list
  unboxers read the payload whatever the PyObject tag was, and read
  every ELEMENT unchecked (a dynamic ``[1, "a"]`` in a ``list[int]``
  slot printed ``[1, 1]``; a 9 appended to a ``list[float]`` printed as
  ``4.4e-323``);
- module-level re-annotation with a kind change (``a = 1`` +
  ``a: str = "x"``): ``_declare_var`` returned silently and the store
  that followed hit the old slot (invalid IR on pybuild, SIGSEGV or a
  pointer printed as an int on siluc1);
- an instance slot fed with a non-instance box: the box address itself
  was used as the instance (``t.x`` answered 0), and an int literal
  was turned into an address.

Every plane decision here is made twice - pybuild (``python -m silu
build``) and a fresh siluc1 (``clang -O1 x.ll -lm``) - and the two must
agree: the same accept / refuse decision, and for a refusal the same
``TypeError`` text. Expected values come from CPython at run time (or
from ``silu interpret`` for Silu record classes); the refusal and
panic texts are constants, the ones the two compilers print.
"""

import ast
import json
import os
import re
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILUC1 = os.path.join(REPO, "siluc1")
sys.path.insert(0, REPO)

from silu.ir_generator import SiluIRGenerator  # noqa: E402
from silu.typed_codegen import TypedCodegen  # noqa: E402

# a function whose parameter and return stay dynamic: called with
# mixed kinds, so the cross-function inference cannot give it a raw ABI
_DYN = (
    "def pick(v):\n"
    "    return v\n"
    "_a = pick(1)\n"
    "_b = pick('x')\n"
)


def _ensure_siluc1():
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build

    selfhost_build.ensure_siluc()


def _cpython(src: str):
    r = subprocess.run(
        [sys.executable, "-c", src],
        capture_output=True, text=True, timeout=30,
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
            capture_output=True, text=True, cwd=REPO, timeout=60,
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
            capture_output=True, text=True, timeout=300,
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
            capture_output=True, text=True, cwd=REPO, timeout=300,
        )
        if r.returncode != 0:
            msg = (r.stderr + r.stdout).strip().split("\n")[-1]
            return None, msg, r.stderr + r.stdout
        r = subprocess.run([bin_], capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout, r.stdout + r.stderr


def _siluc1(src: str):
    _ensure_siluc1()
    r = subprocess.run(
        [SILUC1], input=src, capture_output=True, text=True,
        cwd=REPO, timeout=600,
    )
    if r.returncode != 0:
        msg = (r.stdout + r.stderr).strip().split("\n")[-1]
        return None, msg, r.stdout + r.stderr
    return _run_ll(r.stdout)


PLANES = (("pybuild", _pybuild), ("siluc1", _siluc1))

_PYBUILD_FRAMING = re.compile(r"^Error building \S+\.si: ")
_CLASS_FRAMING = re.compile(r"^[A-Za-z]+Error: ")


from tests import refusal_words  # noqa: E402


def _refusal_text(msg: str, plane: str) -> str:
    """The converter's message without the plane's framing: pybuild
    prefixes ``Error building <path>: ``, the self-hosted plane the
    Python exception class (``TypeError: ``)."""
    if plane == "pybuild":
        return refusal_words(_PYBUILD_FRAMING.sub("", msg))
    return refusal_words(_CLASS_FRAMING.sub("", msg))


def _no_signal(rc, plane):
    assert rc is None or rc >= 0, f"{plane}: the program died by signal (rc={rc})"


# -----------------------------------------------------------------------
# 1. Plain-Python programs that keep matching CPython on both planes
# -----------------------------------------------------------------------

MATCH_CPYTHON = [
    (
        "dyn_dict_arg_into_dict_si_param",
        "def f(d: dict[str, int]) -> int:\n    return d['a']\n"
        "def mk():\n    return {'a': 1}\nprint(f(mk()))\n",
    ),
    # --- a dynamic value of the RIGHT kind still binds
    (
        "dyn_list_into_unannotated_name",
        "def mk():\n    return [1, 2]\nq = mk()\nprint(q)\n",
    ),
    (
        "dyn_list_arg_into_list_int_param",
        "def f(xs: list[int]) -> int:\n    return xs[0] + xs[1]\n"
        "ys = [1, 2]\nprint(f(ys))\n",
    ),
    (
        "dyn_list_arg_into_list_str_param",
        "def f(xs: list[str]) -> int:\n    return len(xs)\n"
        "ys = ['a', 'b']\nprint(f(ys))\n",
    ),
    ("for_x_in_typed_list", "xs: list[int] = [1, 2]\nfor x in xs:\n    print(x)\n"),
    (
        "annot_list_int_from_dyn_call",
        "def mk():\n    return [1, 2]\nq: list[int] = mk()\nprint(q)\n",
    ),
    (
        "annot_list_str_from_dyn_call",
        "def mk():\n    return ['a', 'b']\nq: list[str] = mk()\nprint(q)\n",
    ),
    (
        "annot_list_int_reassigned_dyn_right_kind",
        "def mk():\n    return [3, 4]\nq: list[int] = [1]\nq = mk()\nprint(q)\n",
    ),
    (
        "dyn_list_loop_in_typed_param",
        "def f(xs: list[int]) -> int:\n    t = 0\n    for x in xs:\n"
        "        t += x\n    return t\nys = [1, 2, 3]\nprint(f(ys))\n",
    ),
    (
        "comprehension_into_list_int_slot",
        "q: list[int] = [1]\nq = [x for x in range(3)]\nprint(q)\n",
    ),
    (
        "annot_scalars_from_dyn_call",
        "def mki():\n    return 5\n"
        "def mks():\n    return 'xy'\n"
        "n: int = mki()\ns: str = mks()\nprint(n, s)\n",
    ),
    (
        "dyn_loop_element_into_annot_int_and_str",
        "def mk():\n    return [1, 2]\nn: int = 0\nfor n in mk():\n"
        "    print(n)\nc: str = ''\nfor c in ['a', 'b']:\n    print(c)\n",
    ),
    (
        "dyn_list_writeback_int_and_str",
        "def g(xs):\n    xs.append(9)\nq: list[int] = [1, 2]\ng(q)\n"
        "print(q)\ndef h(ws):\n    ws.append('z')\n"
        "ws: list[str] = ['a']\nh(ws)\nprint(ws)\n",
    ),
    (
        "annot_list_reassigned_literal_and_aug",
        "q: list[int] = [1]\nq = [2, 3]\nq += [4]\nprint(q)\n",
    ),
    (
        "annot_dict_reassigned_literal",
        "q: dict[str, int] = {'a': 1}\nq = {'b': 2}\nprint(q)\n",
    ),
    (
        "list_int_rebound_to_tuple_unannotated",
        "q = [1]\nq = (1, 2)\nprint(q)\nq = {'a': 1}\nprint(q)\n",
    ),
    # --- unannotated names that collide stay dynamic (1bb92db)
    (
        "unannotated_collision_module",
        "i = 1.5\nfor i in range(3):\n    print('r1', i)\nprint('after', i)\n"
        "b = True\nfor b in range(2):\n    print('r2', b)\n"
        "ei = 1.5\nfor ei, ev in enumerate(['p', 'q']):\n    print('en', ei, ev)\n"
        "print('after_en', ei, ev)\n"
        "a = 'hi'\nfor a, bb in [(1, 2), (3, 4)]:\n    print('tu', a, bb)\n"
        "print('after_tu', a, bb)\n"
        "x = 5\nfs: list[float] = [1.5, 2.5]\nfor x in fs:\n    print('fl', x)\n"
        "print('after_fl', x)\n"
        "c = 1\ns: str = 'a\u00e9b'\nfor c in s:\n    print('ch', c)\n"
        "print('after_ch', c)\n"
        "w = 1\nws: list[str] = ['hi', 'yo']\nfor w in ws:\n    print('ws', w)\n"
        "print('after_ws', w)\n"
        "k = 10\nd: dict[str, int] = {'a': 1, 'b': 2}\nfor k in d:\n"
        "    print('dk', k)\n"
        "k2 = 10\nv2 = 'z'\nfor k2, v2 in d.items():\n    print('di', k2, v2)\n",
    ),
    (
        "unannotated_collision_in_function",
        "def run():\n    i = 1.5\n    for i in range(2):\n        print('fi', i)\n"
        "    ei = 2.5\n    for ei, ch in enumerate('ab'):\n"
        "        print('fen', ei, ch)\n"
        "    a = 'hello'\n    for a, b in [(10, 20)]:\n        print('ftu', a, b)\n"
        "    c = 99\n    s: str = 'a\u00e9'\n    for c in s:\n        print('fc', c)\n"
        "    x = 5\n    fs: list[float] = [0.5, 1.5]\n    for x in fs:\n"
        "        print('ff', x)\n"
        "    print('done', i, ei, a, c, x)\nrun()\n",
    ),
    (
        "unannotated_loop_target_over_dynamic_list",
        "def mk():\n    return [(1, 'a'), (2, 'b')]\n"
        "for q in mk():\n    print(q)\n"
        "q = 1\nfor q in [(1, 'a')]:\n    print(q)\n",
    ),
    # --- re-annotation that stays legal
    ("reannotate_same_kind_module", "a = 1\na: int = 2\nprint(a)\n"),
    ("reannotate_same_kind_twice", "a: int = 1\na: int = 2\nprint(a)\n"),
    ("reannotate_same_kind_in_two_branches", "if True:\n    a: int = 1\nelse:\n    a: int = 2\nprint(a)\n"),
    ("reannotate_same_kind_in_loop", "for i in range(2):\n    z: int = i\nprint(z)\n"),
    (
        "reannotate_other_kind_in_function",
        'def f():\n    a = 1\n    a: str = "x"\n    return a\nprint(f())\n',
    ),
    (
        "reannotate_other_kind_in_function2",
        'def f():\n    a: int = 1\n    a: str = "x"\n    return a\nprint(f())\n',
    ),
    (
        "reannotate_list_to_str_in_function",
        'def f():\n    a = [1]\n    a: str = "x"\n    return a\nprint(f())\n',
    ),
    (
        "reannotate_int_to_list_in_function",
        "def f():\n    a = 1\n    a: list[int] = [1, 2]\n    return a\nprint(f())\n",
    ),
    (
        "function_local_shadows_module_of_other_kind",
        'a = 1\ndef f(a: str) -> str:\n    return a\nprint(f(\'k\'), a)\n',
    ),
    ("plain_rebind_other_kind_module", 'a = 1\na = "x"\nprint(a)\n'),
    ("plain_rebind_list_to_dict_module", "a = [1]\na = {'k': 2}\nprint(a)\n"),
    ("ann_without_value_changes_nothing", "a = 1\na: str\nprint(a)\n"),
    # --- None keeps its meaning
    (
        "none_literal_is_null_container_and_null_instance",
        "q: list[int] = None\nclass T:\n    x: int\n"
        "t: T = None\nprint(q is None, t is None)\n",
    ),
    # --- an unannotated name rebound to a char (module scope)
    (
        "ch_int_then_char",
        'ch = 1\ns: str = "abc"\nch = s[0]\nprint(ch)\n',
    ),
    (
        "ch_float_then_char",
        'ch = 1.5\ns: str = "abc"\nch = s[0]\nprint(ch)\n',
    ),
    (
        "w_int_then_list_str_elem",
        'w = 1\nwords: list[str] = ["ab"]\nw = words[0]\nprint(w)\n',
    ),
    ("match_capture_same_kind", "n: int = 0\nmatch 5:\n    case n:\n        pass\nprint(n)\n"),
]


# -----------------------------------------------------------------------
# 2. Record-class programs that keep matching `silu interpret`
# -----------------------------------------------------------------------

_TOK = (
    "class Tok:\n    k: int\n"
    "class Holder:\n    items: list[Tok]\n"
    "toks: list[Tok] = [Tok(1), Tok(2), Tok(5), Tok(6)]\n"
    "h: Holder = Holder([Tok(3), Tok(8)])\n"
    "def f(t: Tok) -> int:\n    return t.k\n"
)

MATCH_INTERPRETER = [
    (
        "inst_slot_from_dyn_inst",
        "class T:\n    x: int\n" + _DYN
        + "t: T = T(1)\nt = pick(T(7))\nprint(t.x)\n",
    ),
    (
        "inst_slot_loop_over_dyn_insts",
        "class T:\n    x: int\n" + _DYN
        + "t: T = T(1)\nfor t in pick([T(3), T(4)]):\n    pass\nprint(t.x)\n",
    ),
    (
        "inst_param_from_dyn_inst",
        "class T:\n    x: int\n" + _DYN
        + "def f(t: T) -> int:\n    return t.x\nprint(f(pick(T(9))))\n",
    ),
    # None keeps being the null instance, through the checked unbox
    (
        "dyn_none_is_null_instance",
        "class T:\n    x: int\n" + _DYN + "t: T = T(1)\nt = pick(None)\nprint(t is None)\n",
    ),
    (
        "dyn_none_is_null_instance_param",
        "class T:\n    x: int\n" + _DYN
        + "def f(t: T) -> bool:\n    return t is None\nprint(f(pick(None)))\n",
    ),
    ("inst_reannotate_other_class", "class A:\n    x: int\nclass B:\n    y: int\na = A(1)\na: B = B(2)\nprint(a.y)\n"),
    ("inst_slot_two_classes_alias", "class A:\n    x: int\nclass B:\n    y: int\na: A = A(1)\nb: B = B(2)\na = b\nprint(a.y)\n"),
    (
        # the int an instance slot accepts: an instance WORD. Every
        # form of one must keep working - the int-word rule refuses
        # only what is an int. A `list[Class]` PARAMETER keeps no
        # element class on record: its elements are plain words
        "inst_word_forms_keep_working",
        _TOK + "w = toks[0]\n"
        "t: Tok = Tok(0)\nt = toks[0]\nprint(t.k)\n"
        "t = toks.pop()\nprint(t.k)\n"
        "t = w\nprint(t.k)\n"
        "t = h.items[0]\nprint(t.k)\n"
        "t = h.items.pop()\nprint(t.k)\n"
        "print(f(toks[0]), f(w), f(toks.pop()), f(h.items.pop()))\n"
        "t2: Tok = Tok(0)\nt, t2 = w, toks[0]\nprint(t.k, t2.k)\n"
        "t3: Tok = Tok(0)\nt4: Tok = Tok(0)\nt3, t4 = toks[0], toks[1]\nprint(t3.k, t4.k)\n"
        "def scan(items: list[Tok]) -> int:\n"
        "    total: int = 0\n    i: int = 0\n"
        "    while i < len(items):\n        it: Tok = items[i]\n"
        "        total += it.k\n        i += 1\n    return total\n"
        "print(scan([Tok(4), Tok(9)]))\n"
        "def first(items: list[Tok]) -> int:\n"
        "    it: Tok = items.pop()\n    return it.k\n"
        "print(first([Tok(7)]))\n",
    ),
    (
        "inst_list_elem_loop_word",
        _TOK + "t: Tok = Tok(0)\nfor t in toks:\n    pass\nprint(t.k)\n",
    ),
]


# -----------------------------------------------------------------------
# 3. Compile-time refusals: the same TypeError text on both planes
# -----------------------------------------------------------------------

_FOR_OBJ_I = "for-loop target 'q' has type rawlist_i64; cannot assign obj"
_FOR_OBJ_S = "for-loop target 'q' has type rawlist_str; cannot assign obj"
_REDECL = "name 'a' already holds a value of kind "

MUST_REJECT = [
    # --- A. loop targets: an element of another kind into a typed slot
    ("for_int_into_list_int", "q: list[int] = [1]\nfor q in [1, 2]:\n    pass\nprint(q)\n", _FOR_OBJ_I),
    ("for_str_into_list_str", 'q: list[str] = ["a"]\nfor q in ["a", "b"]:\n    pass\nprint(q)\n', _FOR_OBJ_S),
    ("for_mixed_into_list_int", 'q: list[int] = [1]\nfor q in [1, "a"]:\n    pass\nprint(q)\n', _FOR_OBJ_I),
    ("for_floats_into_list_float", "q: list[float] = [1.0]\nfor q in [1, 2]:\n    pass\nprint(q)\n", "for-loop target 'q' has type rawlist_f64; cannot assign obj"),
    ("for_tuple_into_list_int", 'q: list[int] = [1]\nfor q in [(1, "a")]:\n    print(q)\n', _FOR_OBJ_I),
    ("for_list_of_lists_into_list_int", "q: list[int] = [1]\nfor q in [[1], [2]]:\n    print(q)\n", _FOR_OBJ_I),
    ("for_call_result_into_list_int", "def mk():\n    return [1, 2]\nq: list[int] = [1]\nfor q in mk():\n    pass\nprint(q)\n", _FOR_OBJ_I),
    ("for_call_result_lists_into_list_int", "def mk():\n    return [[1], [2]]\nq: list[int] = [9]\nfor q in mk():\n    print(q)\n", _FOR_OBJ_I),
    ("enumerate_value_into_list_int", "q: list[int] = [1]\nfor i, q in enumerate([1, 2]):\n    pass\nprint(q)\n", _FOR_OBJ_I),
    ("enumerate_index_into_list_int", "q: list[int] = [1]\nfor q, x in enumerate([1, 2]):\n    pass\nprint(q)\n", "for-loop target 'q' has type rawlist_i64; cannot assign i64"),
    ("tuple_unpack_first_into_list_int", 'q: list[int] = [1]\nfor q, z in [(1, "a")]:\n    pass\nprint(q)\n', _FOR_OBJ_I),
    ("tuple_unpack_second_into_list_str", 'q: list[str] = ["a"]\nfor a, q in [(1, "b")]:\n    print(q)\n', _FOR_OBJ_S),
    ("items_pair_into_list_int", "d = {'a': 1}\nq: list[int] = [1]\nfor q in d.items():\n    print(q)\n", _FOR_OBJ_I),
    ("dyn_dict_keys_into_list_int", "def mk():\n    return {'a': 1}\nq: list[int] = [1]\nfor q in mk():\n    pass\nprint(q)\n", _FOR_OBJ_I),
    ("dyn_dict_items_value_into_list_int", "def mk():\n    return {'a': 1}\nq: list[int] = [1]\nfor k, q in mk().items():\n    pass\nprint(q)\n", _FOR_OBJ_I),
    ("for_in_function_local", "def f():\n    q: list[int] = [1]\n    for q in [1, 2]:\n        pass\n    return q\nprint(f())\n", _FOR_OBJ_I),
    ("for_in_annotated_param", "def f(q: list[int]) -> int:\n    for q in [1, 2]:\n        pass\n    return len(q)\nprint(f([0]))\n", _FOR_OBJ_I),
    ("for_in_nested_function", "def f():\n    q: list[int] = [1]\n    def g():\n        return [1, 2]\n    for q in g():\n        pass\n    return q\nprint(f())\n", _FOR_OBJ_I),
    # the two kinds that were already refused (their text is kept)
    ("for_range_into_list_int", "q: list[int] = [1]\nfor q in range(3):\n    pass\nprint(q)\n", "for-loop target 'q' has type rawlist_i64; cannot assign i64"),
    ("for_str_literal_into_list_int", 'q: list[int] = [1]\nfor q in "ab":\n    pass\nprint(q)\n', "for-loop target 'q' has type rawlist_i64; cannot assign rawstr"),
    ("for_dict_into_dict_si", 'q: dict[str, int] = {"a": 1}\nfor q in [{"b": 2}]:\n    pass\nprint(q)\n', "for-loop target 'q' has type rawdict_si; cannot assign obj"),
    ("for_int_into_dict_si", 'q: dict[str, int] = {"a": 1}\nfor q in [1, 2]:\n    pass\nprint(q)\n', "for-loop target 'q' has type rawdict_si; cannot assign obj"),
    # --- B. a value of a kind known at compile time into a raw container slot
    ("assign_dict_literal_into_list_int", "q: list[int] = [1]\nq = {'a': 1}\nprint(q)\n", "cannot coerce dict to rawlist_i64"),
    ("assign_tuple_literal_into_list_int", "q: list[int] = [1]\nq = (1, 2)\nprint(q)\n", "cannot coerce tuple to rawlist_i64"),
    ("assign_tuple_literal_into_list_str", 'q: list[str] = ["a"]\nq = (1, 2)\nprint(q)\n', "cannot coerce tuple to rawlist_str"),
    ("assign_dict_literal_into_list_str", 'q: list[str] = ["a"]\nq = {"a": 1}\nprint(q)\n', "cannot coerce dict to rawlist_str"),
    ("assign_str_literal_into_list_str", 'q: list[str] = ["a"]\nq = "xy"\nprint(q)\n', "cannot coerce rawstr to rawlist_str"),
    ("assign_str_literal_into_list_int", 'q: list[int] = [1]\nq = "xy"\nprint(q)\n', "cannot coerce rawstr to rawlist_i64"),
    ("assign_set_literal_into_list_int", "q: list[int] = [1]\nq = {1, 2}\nprint(q)\n", "cannot coerce set to rawlist_i64"),
    ("assign_empty_tuple_into_list_int", "q: list[int] = [1]\nq = ()\nprint(q)\n", "cannot coerce tuple to rawlist_i64"),
    ("assign_empty_dict_into_list_int", "q: list[int] = [1]\nq = {}\nprint(q)\n", "cannot coerce dict to rawlist_i64"),
    ("assign_list_literal_into_dict_si", "d: dict[str, int] = {'a': 1}\nd = [1]\nprint(d)\n", "cannot coerce list to rawdict_si"),
    ("assign_tuple_literal_into_dict_si", "d: dict[str, int] = {'a': 1}\nd = ('a', 1)\nprint(d)\n", "cannot coerce tuple to rawdict_si"),
    ("assign_dict_literal_into_list_in_function", "def f():\n    q: list[int] = [1]\n    q = {'a': 1}\n    return q\nprint(f())\n", "cannot coerce dict to rawlist_i64"),
    ("assign_dict_literal_in_annotated_param", "def f(q: list[int]):\n    q = {'a': 1}\n    return q\nprint(f([0]))\n", "cannot coerce dict to rawlist_i64"),
    ("tuple_assign_dict_into_list_int", "q: list[int] = [1]\nq, z = {'a': 1}, 2\nprint(q, z)\n", "cannot coerce dict to rawlist_i64"),
    ("tuple_assign_str_into_list_str", 'q: list[str] = ["a"]\nq, z = "xy", 2\nprint(q, z)\n', "cannot coerce rawstr to rawlist_str"),
    # a typed name of another container kind
    ("assign_list_str_name_into_list_int", 'qs: list[str] = ["a"]\nq: list[int] = [1]\nq = qs\nprint(q)\n', "cannot coerce rawlist_str to rawlist_i64"),
    ("assign_list_int_name_into_list_str", 'qs: list[int] = [1]\nq: list[str] = ["a"]\nq = qs\nprint(q)\n', "cannot coerce rawlist_i64 to rawlist_str"),
    ("assign_list_int_name_into_dict_si", "qs: list[int] = [1]\nd: dict[str, int] = {}\nd = qs\n", "cannot coerce rawlist_i64 to rawdict_si"),
    # already refused (the self-hosted plane said ValueError): now TypeError
    ("assign_int_literal_into_list_int", "q: list[int] = [1]\nq = 5\n", "cannot coerce i64 to rawlist_i64"),
    ("assign_float_literal_into_list_int", "q: list[int] = [1]\nq = 2.5\n", "cannot coerce f64 to rawlist_i64"),
    ("assign_int_literal_into_dict_si", "d: dict[str, int] = {}\nd = 5\n", "cannot coerce i64 to rawdict_si"),
    ("assign_int_name_into_list_int", "q: list[int] = [1]\nn: int = 2\nq = n\n", "cannot coerce i64 to rawlist_i64"),
    # a call the inference proved to return an int is a static kind too
    ("assign_int_call_into_list_int", "def mk():\n    return 7\nq: list[int] = [1]\nq = mk()\nprint(q)\n", "cannot coerce i64 to rawlist_i64"),
    # --- C. module-level re-annotation with a kind change
    ("reannotate_int_then_str", 'a = 1\na: str = "x"\nprint(a)\n', _REDECL + "i64 and cannot be redeclared as rawstr"),
    ("reannotate_int_ann_then_str", 'a: int = 1\na: str = "x"\nprint(a)\n', _REDECL + "i64 and cannot be redeclared as rawstr"),
    ("reannotate_list_then_str", 'a = [1]\na: str = "x"\nprint(a)\n', _REDECL + "obj and cannot be redeclared as rawstr"),
    ("reannotate_int_then_list", "a = 1\na: list[int] = [1, 2]\nprint(a)\n", _REDECL + "i64 and cannot be redeclared as rawlist_i64"),
    ("reannotate_str_then_int", 'a = "x"\na: int = 2\nprint(a)\n', _REDECL + "rawstr and cannot be redeclared as i64"),
    ("reannotate_bool_then_int", "a = True\na: int = 2\nprint(a)\n", _REDECL + "i1 and cannot be redeclared as i64"),
    ("reannotate_int_then_float", "a = 1\na: float = 2.5\nprint(a)\n", _REDECL + "i64 and cannot be redeclared as f64"),
    ("reannotate_float_then_int", "a = 1.5\na: int = 2\nprint(a)\n", _REDECL + "f64 and cannot be redeclared as i64"),
    ("reannotate_list_then_dict", "a = [1]\na: dict[str, int] = {'k': 1}\nprint(a)\n", _REDECL + "obj and cannot be redeclared as rawdict_si"),
    ("reannotate_object_then_str", "a: object = 1\na: str = 'x'\nprint(a)\n", _REDECL + "obj and cannot be redeclared as rawstr"),
    ("reannotate_str_then_object", "a: str = 'x'\na: object = 1\nprint(a)\n", _REDECL + "rawstr and cannot be redeclared as obj"),
    ("reannotate_object_then_list", "a: object = 'x'\na: list[int] = [1]\nprint(a)\n", _REDECL + "obj and cannot be redeclared as rawlist_i64"),
    ("reannotate_list_then_object", "a: list[int] = [1]\na: object = 'x'\nprint(a)\n", _REDECL + "rawlist_i64 and cannot be redeclared as obj"),
    ("reannotate_int_then_bare_list", "a: int = 1\na: list = [2]\nprint(a)\n", _REDECL + "i64 and cannot be redeclared as obj"),
    ("reannotate_bare_list_then_int", "a: list = [1]\na: int = 2\nprint(a)\n", _REDECL + "obj and cannot be redeclared as i64"),
    ("reannotate_after_aug_assign", "a = 1\na += 1\na: str = 'x'\nprint(a)\n", _REDECL + "i64 and cannot be redeclared as rawstr"),
    ("reannotate_in_loop_body", "z = 'q'\nfor i in range(2):\n    z: int = i\nprint(z)\n", "name 'z' already holds a value of kind rawstr and cannot be redeclared as i64"),
    ("reannotate_in_else_branch", "if True:\n    a: int = 1\nelse:\n    a: str = 'x'\nprint(a)\n", _REDECL + "i64 and cannot be redeclared as rawstr"),
    ("reannotate_twice_same_then_other", "a: int = 1\na: int = 2\na: str = 'x'\nprint(a)\n", _REDECL + "i64 and cannot be redeclared as rawstr"),
    ("reannotate_funcref_then_int", "def f():\n    return 1\na = f\na: int = 2\nprint(a)\n", _REDECL + "obj and cannot be redeclared as i64"),
    ("reannotate_after_read_in_loop", "a = 1\nfor i in range(2):\n    print(a)\na: str = 'x'\nprint(a)\n", _REDECL + "i64 and cannot be redeclared as rawstr"),
    ("reannotate_read_by_function", "a = 1\ndef f() -> int:\n    return a\nprint(f())\na: str = 'x'\nprint(a)\n", _REDECL + "i64 and cannot be redeclared as rawstr"),
    # the same root, without an annotation: a capture into a typed slot
    ("match_capture_into_list_slot", "q: list[int] = [1]\nmatch 5:\n    case q:\n        pass\nprint(q)\n", "name 'q' already holds a value of kind rawlist_i64 and cannot be redeclared as i64"),
    # --- an int is an instance slot's only as a word
    ("assign_int_literal_to_instance_slot", "class T:\n    x: int\nt: T = T(1)\nt = 5\nprint(t.x)\n", "cannot coerce i64 to instance:T"),
    ("assign_int_call_to_instance_slot", "class T:\n    x: int\ndef mk():\n    return 5\nt: T = T(1)\nt = mk()\nprint(t.x)\n", "cannot coerce i64 to instance:T"),
    ("assign_arithmetic_to_instance_slot", "class T:\n    x: int\nt: T = T(1)\nn = 2\nt = n + 1\nprint(t.x)\n", "cannot coerce i64 to instance:T"),
    ("assign_int_name_to_instance_slot", "class T:\n    x: int\nt: T = T(1)\nn: int = 2\nt = n\nprint(t.x)\n", "cannot coerce i64 to instance:T"),
    ("assign_len_to_instance_slot", _TOK + "t: Tok = Tok(0)\nt = len(toks)\nprint(t.k)\n", "cannot coerce i64 to instance:Tok"),
    ("int_literal_into_instance_param", "class T:\n    x: int\ndef f(t: T) -> int:\n    return t.x\nprint(f(5))\n", "cannot coerce i64 to instance"),
    ("int_call_into_instance_param", "class T:\n    x: int\ndef f(t: T) -> int:\n    return t.x\ndef mk():\n    return 5\nprint(f(mk()))\n", "cannot coerce i64 to instance"),
    ("int_literal_into_dynamic_instance_param", _TOK + "def g(t: Tok):\n    print(t.k)\ng(5)\n", "cannot coerce i64 to instance"),
    ("tuple_assign_int_into_instance_slot", _TOK + "t: Tok = Tok(0)\nt, n = 5, 1\n", "cannot coerce i64 to instance:Tok"),
]


# -----------------------------------------------------------------------
# 4. Accepted by both planes, refused at run time by the tag-checked
#    unbox: the same text on both planes, exit 1, never a signal
# -----------------------------------------------------------------------

_LIST = "TypeError: expected a list"
_INT = "TypeError: expected an int value"
_FLT = "TypeError: expected a float value"
_INST = "TypeError: expected an instance"

MUST_PANIC = [
    # a dynamic value of the wrong kind into a list slot
    ("dyn_tuple_into_list_int", "def mk():\n    return (1, 2)\nq: list[int] = [1]\nq = mk()\nprint(q)\n", _LIST),
    ("dyn_tuple_into_list_str", "def mk():\n    return ('a',)\nq: list[str] = ['x']\nq = mk()\nprint(q)\n", _LIST),
    ("dyn_none_into_list_int", "def mk():\n    return None\nq: list[int] = [1]\nq = mk()\nprint(q)\n", _LIST),
    ("dyn_none_into_list_str", "def mk():\n    return None\nq: list[str] = ['a']\nq = mk()\nprint(q)\n", _LIST),
    ("dyn_dict_into_list_int", "def mk():\n    return {'a': 1}\nq: list[int] = [1]\nq = mk()\nprint(q)\n", _LIST),
    # `q = b'ab'` used to land here (a box that fails the list unbox); a
    # bytes literal is now refused at compile time before any slot is
    # built - tests/test_semantics_vs_cpython.py's MUST_REJECT pins it.
    ("multi_assign_dict_into_list_int", "q: list[int] = [1]\nz = 0\nq = z = {'a': 1}\nprint(q)\n", _LIST),
    # ... into a typed list parameter
    ("dict_literal_into_list_int_param", "def f(xs: list[int]) -> int:\n    return len(xs)\nprint(f({'a': 1}))\n", _LIST),
    ("tuple_into_list_int_param", "def f(xs: list[int]) -> int:\n    return len(xs)\nprint(f((1, 2)))\n", _LIST),
    ("str_literal_into_list_int_param", "def f(xs: list[int]) -> int:\n    return len(xs)\nprint(f('ab'))\n", _LIST),
    ("dict_literal_into_list_str_param", "def f(xs: list[str]) -> int:\n    return len(xs)\nprint(f({'a': 1}))\n", _LIST),
    ("dyn_none_into_list_int_param", "def mk():\n    return None\ndef f(xs: list[int]) -> int:\n    return len(xs)\nprint(f(mk()))\n", _LIST),
    # an ELEMENT of the wrong kind (it was read unchecked: [1, "a"] as [1, 1])
    ("dyn_mixed_list_into_list_int", 'def mk():\n    return [1, "a"]\nq: list[int] = mk()\nprint(q)\n', _INT),
    ("dyn_mixed_list_assigned_to_list_int", 'def mk():\n    return [1, "a"]\nq: list[int] = [0]\nq = mk()\nprint(q)\n', _INT),
    ("dyn_none_element_into_list_int", "def mk():\n    return [None, 2]\nq: list[int] = mk()\nprint(q)\n", _INT),
    ("dyn_list_element_into_list_int", "def mk():\n    return [[1], 2]\nq: list[int] = mk()\nprint(q)\n", _INT),
    ("str_elements_into_list_int_param", "def f(xs: list[int]) -> int:\n    return len(xs)\nprint(f(['a', 'b']))\n", _INT),
    ("float_elements_into_list_int_param", "def f(xs: list[int]) -> int:\n    return len(xs)\nprint(f([1.5]))\n", _INT),
    ("literal_list_str_into_list_int", "q: list[int] = [1]\nq = ['a']\n", _INT),
    ("list_of_lists_literal_into_list_int", "q: list[int] = [1]\nq = [[1], 2]\nprint(q)\n", _INT),
    ("int_elements_into_list_str_param", "def f(xs: list[str]) -> int:\n    return len(xs)\nprint(f([1, 2]))\n", "TypeError: expected str"),
    # the write-back of a typed list a dynamic callee changed
    ("writeback_str_appended_to_int_list", "def g(xs):\n    xs.append('x')\nq: list[int] = [1]\ng(q)\nprint(q)\n", _INT),
    ("writeback_float_appended_to_int_list", "def g(xs):\n    xs.append(2.5)\nq: list[int] = [1]\ng(q)\nprint(q)\n", _INT),
    ("writeback_none_appended_to_int_list", "def g(xs):\n    xs.append(None)\nq: list[int] = [1]\ng(q)\nprint(q)\n", _INT),
    ("writeback_list_appended_to_int_list", "def g(xs):\n    xs.append([5])\nq: list[int] = [1]\ng(q)\nprint(q)\n", _INT),
    ("writeback_str_appended_to_float_list", "def g(xs):\n    xs.append('x')\nfs: list[float] = [1.5]\ng(fs)\nprint(fs)\n", _FLT),
    ("writeback_none_appended_to_float_list", "def g(xs):\n    xs.append(None)\nfs: list[float] = [1.5]\ng(fs)\nprint(fs)\n", _FLT),
    ("writeback_list_appended_to_float_list", "def g(xs):\n    xs.append([1])\nfs: list[float] = [1.5]\ng(fs)\nprint(fs)\n", _FLT),
    ("writeback_int_appended_to_str_list", "def g(xs):\n    xs.append(5)\nws: list[str] = ['a']\ng(ws)\nprint(ws)\n", "TypeError: expected str"),
    # an instance slot / parameter fed with a non-instance box
    ("int_loop_into_instance_slot", "class T:\n    x: int\nt: T = T(1)\nfor t in [1, 2]:\n    pass\nprint(t.x)\n", _INST),
    ("str_literal_into_instance_slot", "class T:\n    x: int\nt: T = T(1)\nt = 'abc'\nprint(t.x)\n", _INST),
    ("dyn_int_into_instance_slot", "class T:\n    x: int\n" + _DYN + "t: T = T(1)\nt = pick(5)\nprint(t.x)\n", _INST),
    ("dyn_str_into_instance_slot", "class T:\n    x: int\n" + _DYN + "t: T = T(1)\nt = pick('abc')\nprint(t.x)\n", _INST),
    ("dyn_list_into_instance_slot", "class T:\n    x: int\n" + _DYN + "t: T = T(1)\nt = pick([1])\nprint(t.x)\n", _INST),
    ("dyn_int_loop_into_instance_slot", "class T:\n    x: int\n" + _DYN + "t: T = T(1)\nfor t in pick([1, 2]):\n    pass\nprint(t.x)\n", _INST),
    ("dyn_int_into_instance_param", "class T:\n    x: int\n" + _DYN + "def f(t: T) -> int:\n    return t.x\nprint(f(pick(5)))\n", _INST),
    ("dyn_int_into_dynamic_instance_param", _TOK + "def g(t: Tok):\n    print(t.k)\n" + _DYN + "g(pick(5))\n", _INST),
    # scalars and str keep the run-time check they already had
    ("dyn_str_into_int_slot", "n: int = 0\n" + _DYN + "n = pick('a')\nprint(n)\n", _INT),
    ("dyn_int_loop_into_str_slot", "c: str = ''\n" + _DYN + "for c in pick([1, 2]):\n    print(c)\n", "TypeError: expected str"),
]


# -----------------------------------------------------------------------
# 5. Both planes agree on Silu's typed answer (it differs from
#    CPython's only in the representation: an int in a list[int]
#    slot, an int widened in a list[float] slot)
# -----------------------------------------------------------------------

TYPED_ANSWER = [
    (
        "writeback_int_appended_to_float_list_widens",
        "def g(xs):\n    xs.append(9)\nfs: list[float] = [1.5]\ng(fs)\nprint(fs)\n",
        "[1.5, 9.0]\n",
    ),
    (
        "writeback_bool_appended_to_float_list_widens",
        "def g(xs):\n    xs.append(True)\nfs: list[float] = [1.5]\ng(fs)\nprint(fs)\n",
        "[1.5, 1.0]\n",
    ),
    (
        "writeback_int_appended_to_int_list",
        "def g(xs):\n    xs.append(9)\nq: list[int] = [1]\ng(q)\nprint(q)\n",
        "[1, 9]\n",
    ),
    (
        "dyn_bool_list_into_list_int",
        "def mk():\n    return [True, False]\nq: list[int] = mk()\nprint(q)\n",
        "[1, 0]\n",
    ),
    (
        "int_list_widens_into_float_writeback",
        "def g(xs):\n    return len(xs)\nfs: list[float] = [1, 2]\nprint(g(fs), fs)\n",
        "2 [1.0, 2.0]\n",
    ),
]


# -----------------------------------------------------------------------
# 6. Real ASan on the run-time-checked path, .ll of both planes
# -----------------------------------------------------------------------

# (id, source, expected stdout - None when the program must panic -
#  the text the panic must carry)
ASAN_PROGRAMS = [
    ("asan_dyn_list_arg_right_kind",
     "def f(xs: list[int]) -> int:\n    return xs[0] + xs[1]\nys = [1, 2]\nprint(f(ys))\n",
     "3\n", None),
    ("asan_dyn_list_str_arg_right_kind",
     "def f(xs: list[str]) -> int:\n    return len(xs)\nys = ['a', 'b']\nprint(f(ys))\n",
     "2\n", None),
    ("asan_dict_literal_arg_into_list_int_param",
     "def f(xs: list[int]) -> int:\n    return len(xs)\nprint(f({'a': 1}))\n",
     None, _LIST),
    ("asan_tuple_arg_into_list_int_param",
     "def f(xs: list[int]) -> int:\n    return len(xs)\nprint(f((1, 2)))\n",
     None, _LIST),
    ("asan_dyn_none_arg_into_list_int_param",
     "def mk():\n    return None\ndef f(xs: list[int]) -> int:\n    return len(xs)\nprint(f(mk()))\n",
     None, _LIST),
    ("asan_dyn_list_assign_right_kind",
     "def mk():\n    return [3, 4]\nq: list[int] = [1]\nq = mk()\nprint(q)\n",
     "[3, 4]\n", None),
    ("asan_dyn_list_str_assign_right_kind",
     "def mk():\n    return ['a', 'b']\nq: list[str] = mk()\nprint(q)\n",
     "['a', 'b']\n", None),
    ("asan_dyn_tuple_assign_into_list_int",
     "def mk():\n    return (1, 2)\nq: list[int] = [1]\nq = mk()\nprint(q)\n",
     None, _LIST),
    ("asan_dyn_none_assign_into_list_int",
     "def mk():\n    return None\nq: list[int] = [1]\nq = mk()\nprint(q)\n",
     None, _LIST),
    ("asan_dyn_mixed_list_assign_into_list_int",
     'def mk():\n    return [1, "a"]\nq: list[int] = [0]\nq = mk()\nprint(q)\n',
     None, _INT),
    ("asan_dyn_none_element_assign_into_list_int",
     "def mk():\n    return [None, 2]\nq: list[int] = mk()\nprint(q)\n",
     None, _INT),
    ("asan_writeback_int_into_float_list",
     "def g(xs):\n    xs.append(9)\nfs: list[float] = [1.5]\ng(fs)\nprint(fs)\n",
     "[1.5, 9.0]\n", None),
    ("asan_writeback_str_into_int_list",
     "def g(xs):\n    xs.append('x')\nq: list[int] = [1]\ng(q)\nprint(q)\n",
     None, _INT),
    ("asan_writeback_str_into_float_list",
     "def g(xs):\n    xs.append('x')\nfs: list[float] = [1.5]\ng(fs)\nprint(fs)\n",
     None, _FLT),
    ("asan_inst_dyn_int_into_slot",
     "class T:\n    x: int\n" + _DYN + "t: T = T(1)\nt = pick(5)\nprint(t.x)\n",
     None, _INST),
    ("asan_inst_dyn_int_into_param",
     "class T:\n    x: int\n" + _DYN + "def f(t: T) -> int:\n    return t.x\nprint(f(pick(5)))\n",
     None, _INST),
    ("asan_inst_dyn_inst_right_kind_and_none",
     "class T:\n    x: int\n" + _DYN
     + "t: T = T(1)\nt = pick(T(7))\nprint(t.x)\nt = pick(None)\nprint(t is None)\n",
     "7\nTrue\n", None),
]


def _emit_ll_py(src: str) -> str:
    ir_tree = SiluIRGenerator().visit(ast.parse(src))
    return str(TypedCodegen().convert(json.dumps(ir_tree)))


def _emit_ll_siluc1(src: str) -> str:
    _ensure_siluc1()
    r = subprocess.run(
        [SILUC1], input=src, capture_output=True, text=True,
        cwd=REPO, timeout=600,
    )
    assert r.returncode == 0, f"siluc1 failed:\n{r.stderr}\n{r.stdout}"
    return r.stdout


# -----------------------------------------------------------------------
# the tests
# -----------------------------------------------------------------------


@pytest.mark.parametrize("name,src", MATCH_CPYTHON, ids=[c[0] for c in MATCH_CPYTHON])
def test_match_cpython(name, src):
    ref_rc, ref_out, ref_err = _cpython(src)
    assert ref_rc == 0, f"CPython failed on {name}: {ref_err}"
    for plane, fn in PLANES:
        rc, out, err = fn(src)
        _no_signal(rc, plane)
        assert rc == 0, f"{plane} failed on {name}: rc={rc}, err={err[-400:]}"
        assert out == ref_out, (
            f"{plane} output mismatch on {name}:\n"
            f"  expected: {ref_out!r}\n  got:      {out!r}"
        )


@pytest.mark.parametrize("name,src", MATCH_INTERPRETER, ids=[c[0] for c in MATCH_INTERPRETER])
def test_match_interpreter(name, src):
    ref_rc, ref_out, ref_err = _interp(src)
    assert ref_rc == 0, f"silu interpret failed on {name}: {ref_err}"
    for plane, fn in PLANES:
        rc, out, err = fn(src)
        _no_signal(rc, plane)
        assert rc == 0, f"{plane} failed on {name}: rc={rc}, err={err[-400:]}"
        assert out == ref_out, (
            f"{plane} output mismatch on {name}:\n"
            f"  expected: {ref_out!r}\n  got:      {out!r}"
        )


@pytest.mark.parametrize("name,src,message", MUST_REJECT, ids=[c[0] for c in MUST_REJECT])
def test_must_reject(name, src, message):
    """Refused at compile time by BOTH planes, with the same text, as a
    TypeError - never a signal, never invalid IR the compiler emitted."""
    texts = {}
    for plane, fn in PLANES:
        rc, msg, combined = fn(src)
        _no_signal(rc, plane)
        assert rc is None, (
            f"{plane} unexpectedly accepted {name}: rc={rc}, out={msg!r}"
        )
        assert "clang:" not in msg, (
            f"{plane} emitted invalid IR instead of refusing {name}: {combined[-400:]}"
        )
        assert _refusal_text(msg, plane) == message, (
            f"{plane} refusal of {name}:\n"
            f"  got:      {msg!r}\n  expected: {message!r}"
        )
        texts[plane] = msg
    assert texts["siluc1"].startswith("TypeError: "), texts["siluc1"]


@pytest.mark.parametrize("name,src,expected", MUST_PANIC, ids=[c[0] for c in MUST_PANIC])
def test_must_panic(name, src, expected):
    outs = {}
    for plane, fn in PLANES:
        rc, out, err = fn(src)
        _no_signal(rc, plane)
        assert rc is not None, (
            f"{plane} refused {name} at compile time: {err.strip().splitlines()[-1:]}"
        )
        assert rc == 1, f"{plane} {name}: exit {rc}, output {out!r}"
        assert expected in out, (
            f"{plane} {name}: output {out!r} lacks {expected!r}"
        )
        outs[plane] = out
    assert outs["pybuild"] == outs["siluc1"], (
        f"{name}: the two planes describe the failure differently:\n"
        f"  pybuild: {outs['pybuild']!r}\n  siluc1:  {outs['siluc1']!r}"
    )


@pytest.mark.parametrize("name,src,want", TYPED_ANSWER, ids=[c[0] for c in TYPED_ANSWER])
def test_typed_answer_agrees(name, src, want):
    outs = {}
    for plane, fn in PLANES:
        rc, out, err = fn(src)
        _no_signal(rc, plane)
        assert rc == 0, f"{plane} failed on {name}: rc={rc}, err={err[-400:]}"
        assert out == want, f"{plane} {name}: got {out!r}, want {want!r}"
        outs[plane] = out
    assert outs["pybuild"] == outs["siluc1"]


def test_asan_control():
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import asan_run

    assert asan_run.control() == "heap-buffer-overflow"


@pytest.mark.parametrize("name,src,want_out,panic", ASAN_PROGRAMS,
                         ids=[c[0] for c in ASAN_PROGRAMS])
def test_asan_clean(name, src, want_out, panic):
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import asan_run

    for plane, emit in (("pyll", _emit_ll_py), ("siluc1", _emit_ll_siluc1)):
        ll_text = emit(src)
        with tempfile.TemporaryDirectory() as td:
            binary = asan_run.build(ll_text, td)
            res = asan_run.run(binary)
        out = res.stdout.decode("utf-8", "replace")
        assert res.kind is None, (
            f"ASan {res.kind} on {name} ({plane}): {res.summary}\n{res.stderr[-1500:]}"
        )
        assert res.returncode is not None and res.returncode >= 0, (
            f"{name} ({plane}) died by signal {res.returncode}"
        )
        if panic is None:
            assert res.returncode == 0, f"{name} ({plane}) exited {res.returncode}: {out!r}"
            assert out == want_out, f"{name} ({plane}): got {out!r}, want {want_out!r}"
        else:
            assert res.returncode == 1, f"{name} ({plane}) exited {res.returncode}: {out!r}"
            assert panic in out, f"{name} ({plane}): {out!r} lacks {panic!r}"
