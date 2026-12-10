"""Wave 8: a name a function rebinds is the function's own.

A module-level typed name and a function's own parameter or local under
the same name are two variables (CPython: the function's binding is
local). Two planes answered for the local with the MODULE's object.

1. The Rust oracle. Its container dispatches asked the module registries
   by NAME (`STR_SLOTS`, `LST_SLOTS`, `DCT_SLOTS`, `DCT_KEYS` ... and
   the module's tail of declared globals) before the function's own
   dynamic slot: `def g(d): print(d["a"])` beside a module-level
   `d: dict[str, int]`, called as `g({"a": 5})`, printed `1` for `5`;
   `def g(xs): xs[0] = 5` beside `xs: list[int]`, called as `g(e)`, lost
   the store. Since ee95000 such a function was refused wholesale
   (`... is also the name of a module-level typed container`).

   Root fix: at a function's entry every name the function rebinds (its
   parameters and every name its body binds - the Python plane's
   `_forget_module_bindings`) is taken out of the ten module registries
   (restored at the function's end), and the two readers of the module's
   tail (`is_declared`, `declared_global_ty`) do not answer for it
   either. The refusal is gone: the oracle emits the twin's bytes.

2. The Python plane's cross-function inference (`_infer_function_
   signatures`) resolved the ARGUMENTS of every call in the MODULE's
   kinds - a call written inside a function too, because the scan of the
   module's statement list walks into every function body. A call in `g`
   passing g's own dynamic parameter `s` beside a module-level `s: str`
   resolved the argument to the module's str and pinned the callee's
   parameter to a raw one: `def f(x): return len(x)` called through
   `print(g([1, 2]))` raised `TypeError: expected str` where CPython
   printed `2`, on `silu build` and on the twin alike (the oracle was
   right). Now a call site is resolved in the scope it is written in,
   and a name the calling function rebinds never falls into the module's
   kind tables: it is answered as dynamic, which is what the same call
   resolves to when the module holds nothing under that name. (The
   stronger rule - the function's OWN kinds - is not the oracle's: it
   does not pin parameters from call sites at all, and that rule changes
   programs with no shadowing in them.)

3. The same plane emitted a thunk for a module-level function whose
   name a function rebinds (`silu_fnref_thunk_v` and a funcref-table
   entry nobody called): the walk that collects "functions referenced
   as values" walked into function bodies under the module's names.

The property pinned here, on every plane: a function that rebinds a
name is compiled exactly as if the module held nothing under it - the
program and the same program with the module's binding renamed emit the
same module (byte for byte, the two host header lines aside), or refuse
in the same words.

Expected values come from real CPython at test time; the record-class
programs (CPython has no implicit record constructor) from the reference
interpreter.
"""

import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

from tests import asan_programs as ap  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402
from tests import test_wave7_alias_call as wave7  # noqa: E402

asan_run = ap.asan_run

RUST = os.path.join(REPO, "reference", "rust", "target", "debug",
                    "silu-conv")
WORKERS = min(8, (os.cpu_count() or 2) * 2)

# the module-level name every shape shadows (`v`), and the same name in
# the control program: the module's binding renamed, the function keeps
# its own `v`
NAME = "v"
RENAMED = "v_renamed"
THUNK = "silu_fnref_thunk_" + NAME


def _host_independent(text):
    """The module with its two host header lines replaced by fixed words
    (the wave-7 helper)."""
    return wave7._host_independent(text)


def _same_module(left, right):
    return (_host_independent(left).rstrip("\n")
            == _host_independent(right).rstrip("\n"))


def _without_function(text, name):
    """The module with the body of `define ... @"name"` blanked."""
    return re.sub(r'^define [^\n]*@"%s"\([^\n]*\n\{\n.*?\n\}\n'
                  % re.escape(name), "<%s>\n" % name, text, flags=re.S | re.M)


def _plane(plane, src):
    """(exit code, module text, last line) of a Python-plane converter
    (`conv`: the self-hosted twin, `pyll`: `silu build`'s converter)."""
    try:
        return 0, ap.plane_ll(plane, src.encode("utf-8")), ""
    except ap.PlaneRefused as refusal:
        return 1, "", str(refusal).strip().split("\n")[-1]


def _rust(src):
    """(exit code, module text, last line of stderr) of the oracle, or
    None when it is not built."""
    if not os.path.exists(RUST):
        return None
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w", encoding="utf-8") as h:
            h.write(src)
        r = subprocess.run([RUST, path], capture_output=True, text=True,
                           cwd=REPO, timeout=600)
    assert r.returncode == 0 or r.stdout == "", (r.returncode, r.stdout[:200])
    words = r.stderr.rstrip("\n").split("\n")[-1].replace(
        "silu-conv: unsupported in R2 milestone: ", "", 1)
    return r.returncode, r.stdout, words


def _renamed(answer):
    """The control program's answer with the module's name put back."""
    code, text, words = answer
    return code, text.replace(RENAMED, NAME), words.replace(RENAMED, NAME)


def _same_as_control(shadow, control):
    control = _renamed(control)
    return (control[0] == shadow[0] and control[2] == shadow[2]
            and (shadow[0] != 0 or _same_module(control[1], shadow[1])))


def _run_module(text):
    """(rc, stdout) of a module through clang, then run."""
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "m.ll")
        bin_ = os.path.join(td, "m")
        with open(ll, "w", encoding="utf-8") as h:
            h.write(text)
        c = subprocess.run(["clang", "-O1", ll, "-lm", "-o", bin_],
                           capture_output=True, text=True, timeout=300)
        assert c.returncode == 0, c.stderr[-800:]
        p = subprocess.run([bin_], stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=60)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def _asan(text):
    """(report kind, rc, stdout) of the oracle's module under ASan."""
    with tempfile.TemporaryDirectory() as td:
        result = asan_run.run(asan_run.build(text, td), b"", timeout=120)
    return (result.kind, result.returncode,
            result.stdout.decode("utf-8", "replace"))


def _reference(sid, src):
    """The answer every plane owes: CPython's; the record-class shapes
    (`inst...`) take the reference interpreter's (CPython has no
    implicit record constructor)."""
    answer = sem._interp(src) if sid.startswith("inst") else sem._cpython(src)
    assert answer[0] == 0, (sid, "the reference failed", answer)
    return answer[1]


@pytest.fixture(scope="module")
def asan_control():
    """The proof that this toolchain really reports an over-read."""
    kind = asan_run.control()
    assert kind == "heap-buffer-overflow", (
        f"a silent sanitizer is worse than none: the control over-read "
        f"answered {kind!r}")


# ---------------------------------------------------------------------------
# 1. The matrix: every module kind x every binder x every use
# ---------------------------------------------------------------------------
# (id, the module's declaration of `{n}`, a module-level print that
# shows the module's own binding intact after the call)
MODULES = (
    ("str", '{n}: str = "abcd"', "print({n}, len({n}))"),
    ("int", "{n}: int = 7", "print({n})"),
    ("float", "{n}: float = 1.5", "print({n} + 1)"),
    ("list", "{n}: list[int] = [1, 2]", "print({n}[0], len({n}))"),
    ("dict", '{n}: dict[str, int] = {"a": 1}', 'print({n}["a"])'),
    ("func", "def {n}(a: int) -> int:\n    return a + 1", "print({n}(1))"),
    ("inst", "class P:\n    x: int\n\n{n}: P = P(3)", "print({n}.x)"),
)

# (id, the flavour of the value the function receives, the use: lines
# of the function's body, in which the function's own `v` is read)
ARGUMENT = {"list": "[3, 4]", "dict": '{"k": 5, "j": 6}'}
TYPED = {"list": "list[int]", "dict": "dict[str, int]"}
USES = (
    ("sub_read", "list", ["print(v[0])"]),
    ("sub_write", "list", ["v[0] = 5", "print(len(v))"]),
    ("sub_aug", "list", ["v[0] += 5", "print(len(v))"]),
    ("del", "list", ["del v[0]", "print(len(v))"]),
    ("method", "list", ["v.append(9)", "print(len(v))"]),
    ("len", "list", ["print(len(v))"]),
    ("for", "list", ["for it in v:", "    print(it)"]),
    ("in", "list", ["print(3 in v)"]),
    ("arg", "list", ["h(v)"]),
    ("d_read", "dict", ['print(v["k"])']),
    ("d_write", "dict", ['v["k"] = 7', "print(len(v))"]),
    ("d_del", "dict", ['del v["k"]', "print(len(v))"]),
    ("d_pop", "dict", ['print(v.pop("k"))']),
    ("d_in", "dict", ['print("k" in v)']),
    ("d_arg", "dict", ["h(v)"]),
)

# how the function comes to rebind the name: its dynamic parameter; a
# typed local (a literal); a TYPED parameter of that name (a dynamic
# local bound from a parameter is among the hand-written shapes)
BINDERS = ("param", "local_lit", "typed")


def _program(module, binder, use, name):
    _mid, declaration, tail = module
    _uid, flavour, lines = use
    arg = ARGUMENT[flavour]
    body = "".join("    " + line + "\n" for line in lines)
    if binder == "param":
        func, call = "def g(v):\n" + body, "g(%s)" % arg
    elif binder == "local":
        func, call = "def g(a):\n    v = a\n" + body, "g(%s)" % arg
    elif binder == "local_lit":
        func, call = "def g():\n    v = %s\n%s" % (arg, body), "g()"
    else:
        typed = TYPED[flavour]
        func = "def g(v: %s):\n%s" % (typed, body)
        call = "w: %s = %s\ng(w)" % (typed, arg)
    return "".join((
        "def h(z):\n    print(len(z))\n\n",
        declaration.replace("{n}", name), "\n\n",
        func, "\n", call, "\n",
        tail.replace("{n}", name), "\n"))


SHAPES = [
    (f"{m[0]}__{b}__{u[0]}", m, b, u)
    for m in MODULES for b in BINDERS for u in USES
]
SHAPE_IDS = [s[0] for s in SHAPES]
_SOURCES = {s[0]: {name: _program(s[1], s[2], s[3], name)
                   for name in (NAME, RENAMED)} for s in SHAPES}


def _shape_gap(sid):
    """Why the oracle refuses a shape of the matrix: a rule of its own
    alphabet, nothing to do with the name - the renamed control is
    refused in the same words. None when it compiles the shape."""
    _kind, binder, use = sid.split("__")
    if binder == "typed" and use.startswith("d_"):
        return "call arg type"  # a typed dict as a parameter
    if use in ("del", "d_del"):
        return "delete"  # `del` on a dynamic container
    if use == "d_pop":
        return "method base type"  # pop on a dynamic dict
    return None


def _bytes_differ(sid):
    """Why the oracle's module differs from the twin's for a shape both
    compile: not the name (the program and its renamed control differ in
    the same lines) and older than this work - the Python plane emits
    the bytes it always did. None when they are the same."""
    _kind, binder, use = sid.split("__")
    if binder == "typed" and use == "for":
        return ("the allocas of the loop target and of the range"
                " iterator are declared in the other order")
    if binder == "typed" and use == "arg":
        return ("a typed list handed to a dynamic parameter: the twin"
                " copies it out and back (wave 7), the oracle boxes it"
                " once")
    return None


@pytest.fixture(scope="module")
def matrix():
    """For every shape: the twin's and the oracle's answer for the
    program and for its renamed control; where both compile it, the
    reference answer and the oracle's module run."""
    sem._ensure_siluc1()

    def compile_one(job):
        sid, name = job
        return job, (_plane("conv", _SOURCES[sid][name]),
                     _rust(_SOURCES[sid][name]))

    out = {sid: {} for sid in SHAPE_IDS}
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        jobs = [(sid, name) for sid in SHAPE_IDS for name in (NAME, RENAMED)]
        for (sid, name), (conv, oracle) in ex.map(compile_one, jobs):
            out[sid][name] = {"conv": conv, "rs": oracle}

    def run_one(sid):
        src = _SOURCES[sid][NAME]
        return sid, {"expected": _reference(sid, src),
                     "run": _run_module(out[sid][NAME]["rs"][1])}

    accepted = [sid for sid in SHAPE_IDS
                if out[sid][NAME]["conv"][0] == 0
                and out[sid][NAME]["rs"] is not None
                and out[sid][NAME]["rs"][0] == 0]
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for sid, res in ex.map(run_one, accepted):
            out[sid][NAME].update(res)
    return out


@pytest.mark.parametrize("sid", SHAPE_IDS)
def test_the_shadowing_function_is_compiled_as_if_the_module_held_nothing(
        matrix, sid):
    """The property of the root fix, on the twin and on the oracle: the
    program and the same program with the module's binding renamed give
    the same module, byte for byte (host lines aside) - or refuse in the
    same words."""
    row = matrix[sid]
    for plane in ("conv", "rs"):
        shadow, control = row[NAME][plane], row[RENAMED][plane]
        if shadow is None:
            assert control is None
            continue
        assert _same_as_control(shadow, control), (
            plane, shadow[2], control[2],
            "the module depends on the module's binding under the"
            " function's own name")


@pytest.mark.parametrize("sid", SHAPE_IDS)
def test_the_oracle_emits_the_twin_s_bytes_or_names_what_it_cannot_do(
        matrix, sid):
    """The oracle compiles what the twin compiles into the same bytes,
    or refuses it - a shape it cannot do, pinned with its reason - and
    never compiles what the twin refuses. Where its bytes differ, the
    function `g` is the only place and the reason is pinned."""
    shadow = matrix[sid][NAME]
    twin, oracle = shadow["conv"], shadow["rs"]
    if oracle is None:
        pytest.skip("silu-conv is not built")
    if twin[0] != 0:
        assert oracle[0] != 0, (
            f"{sid}: the twin refuses {twin[2]!r}, the oracle emits bytes")
        return
    if oracle[0] != 0:
        assert _shape_gap(sid) is not None, f"{sid}: the oracle refuses it"
        assert _shape_gap(sid) in oracle[2], (oracle[2],)
        return
    assert _shape_gap(sid) is None, (
        f"{sid}: the oracle compiles it now - {_shape_gap(sid)!r} is stale")
    if _bytes_differ(sid) is None:
        assert _same_module(oracle[1], twin[1]), sid
    else:
        assert _same_module(_without_function(oracle[1], "g"),
                            _without_function(twin[1], "g")), sid


@pytest.mark.parametrize("sid", SHAPE_IDS)
def test_the_matrix_answers_what_the_reference_answers(matrix, sid):
    """Where the twin and the oracle both compile the shape, the oracle's
    module prints the reference answer."""
    shadow = matrix[sid][NAME]
    if "run" not in shadow:
        pytest.skip(f"{sid}: not compiled by both ({shadow['rs'][2]})")
    assert shadow["run"] == (0, shadow["expected"]), (
        f"{sid}: {shadow['run']!r} != {(0, shadow['expected'])!r}")


# ---------------------------------------------------------------------------
# 2. The call sites: the argument of a call written inside a function
# ---------------------------------------------------------------------------
# The callee's parameter has no annotation: cross-function inference
# pins it to a raw kind only when every call site passes one and the
# same raw scalar. The module holds a raw scalar (or a typed container)
# under the same name as the caller's own value, and the caller passes a
# dynamic container: the argument resolved to the module's kind pinned
# the callee (TypeError where CPython printed the answer) or refused
# the call.
CALLEE = "def h(z):\n    print(len(z))\n\n"
CALL_MODULES = MODULES[:3] + MODULES[4:6]
CALL_ARGUMENTS = (
    ("list", "[3, 4]"), ("dict_si", '{"k": 5}'),
    ("dict_ii", "{2: 5}"), ("dict_ss", '{"k": "q"}'),
)


def _call_site(module, binder, argument, name):
    """`g` rebinds `v` (its parameter, an alias of a parameter, or a
    literal) and passes it to the unannotated `h`; the module holds
    something under the same name."""
    _mid, declaration, tail = module
    literal = argument[1]
    if binder == "param":
        func, call = "def g(v):\n    h(v)\n", "g(%s)" % literal
    elif binder == "alias":
        func, call = "def g(a):\n    v = a\n    h(v)\n", "g(%s)" % literal
    else:
        func = "def g():\n    v = %s\n    h(v)\n" % literal
        call = "g()"
    return "".join((
        CALLEE, declaration.replace("{n}", name), "\n\n",
        func, "\n", call, "\n",
        tail.replace("{n}", name), "\n"))


CALL_BINDINGS = (
    [("param", a) for a in CALL_ARGUMENTS]
    + [("alias", a) for a in CALL_ARGUMENTS]
    + [("local", a) for a in CALL_ARGUMENTS[:2]]
)
CALL_SITES = [
    (f"call_{m[0]}__{b}__{a[0]}", m, b, a)
    for m in CALL_MODULES for b, a in CALL_BINDINGS
]
# a TYPED parameter of the caller under the name of a module-level str:
# the module's kind used to reach the callee as the list's kind
CALL_TYPED = (
    ("call_typed_list_str_param",
     CALLEE + 'w: list[str] = ["p", "q"]\n{n}: str = "abcd"\n'
     "def g(v: list[str]):\n    h(v)\ng(w)\nprint({n}, len({n}))\n"),
    ("call_typed_list_int_param",
     CALLEE + "w: list[int] = [3, 4]\n{n}: str = \"abcd\"\n"
     "def g(v: list[int]):\n    h(v)\ng(w)\nprint({n}, len({n}))\n"),
    ("call_typed_dict_param",
     CALLEE + 'w: dict[str, int] = {"k": 5}\n{n}: str = "abcd"\n'
     "def g(v: dict[str, int]):\n    h(v)\ng(w)\nprint({n}, len({n}))\n"),
)
CALL_SITE_IDS = [c[0] for c in CALL_SITES + list(CALL_TYPED)]
# what the oracle cannot do here (the renamed control is refused alike)
CALL_ORACLE_GAP = {"call_typed_dict_param": "call arg type"}
# ... and where its bytes differ for a reason older than this work
CALL_ORACLE_DIFFERS = ("call_typed_list_int_param",)


def _call_source(shape, name):
    if len(shape) == 2:
        return shape[1].replace("{n}", name)
    _sid, module, binder, argument = shape
    return _call_site(module, binder, argument, name)


@pytest.fixture(scope="module")
def call_sites():
    """Per call-site shape: the three converters' module for the program,
    the twin's and the oracle's answer for the renamed control, the
    reference answer, and `silu build`'s run."""
    sem._ensure_siluc1()

    def one(shape):
        src = _call_source(shape, NAME)
        control = _call_source(shape, RENAMED)
        return shape[0], {
            "conv": _plane("conv", src), "pyll": _plane("pyll", src),
            "rs": _rust(src),
            "control": {"conv": _plane("conv", control),
                        "rs": _rust(control)},
            "reference": _reference(shape[0], src),
            "pybuild": sem._build_and_run(src),
        }

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(one, list(CALL_SITES) + list(CALL_TYPED)))


@pytest.mark.parametrize("cid", CALL_SITE_IDS)
def test_a_call_inside_a_function_resolves_its_arguments_there(
        call_sites, cid):
    """All three converters emit the same module, and the program prints
    the reference answer on `silu build` and on the oracle's module (the
    twin's, byte for byte): the caller's own dynamic value stayed
    dynamic and the callee kept its boxed parameter."""
    row = call_sites[cid]
    conv, pyll, oracle = row["conv"], row["pyll"], row["rs"]
    assert conv[0] == 0, (cid, conv[2])
    assert pyll[0] == 0, (cid, pyll[2])
    assert _same_module(pyll[1], conv[1]), (cid, "silu build != twin")
    expected = (0, row["reference"])
    assert row["pybuild"] == expected, (cid, "silu build", row["pybuild"])
    if oracle is None:
        pytest.skip("silu-conv is not built")
    if cid in CALL_ORACLE_GAP:
        assert oracle[0] != 0 and CALL_ORACLE_GAP[cid] in oracle[2], oracle[2]
        return
    assert oracle[0] == 0, (cid, oracle[2])
    if cid in CALL_ORACLE_DIFFERS:
        assert _same_module(_without_function(oracle[1], "g"),
                            _without_function(conv[1], "g")), cid
    else:
        assert _same_module(oracle[1], conv[1]), (cid, "oracle != twin")
    assert _run_module(oracle[1]) == expected, (cid, "the oracle's module")


@pytest.mark.parametrize("cid", CALL_SITE_IDS)
def test_the_call_site_does_not_depend_on_the_module_s_binding(
        call_sites, cid):
    """Renaming the module's binding changes nothing in the module the
    twin and the oracle emit."""
    row = call_sites[cid]
    assert row["conv"][0] == 0, (cid, row["conv"][2])
    assert _same_as_control(row["conv"], row["control"]["conv"]), (
        cid, "twin: the bytes depend on the module's binding")
    if row["rs"] is None:
        pytest.skip("silu-conv is not built")
    assert _same_as_control(row["rs"], row["control"]["rs"]), (cid, "oracle")


# ---------------------------------------------------------------------------
# 3. Hand-written shapes: the module's own object, loop targets, an
#    instance, a builtin's name, a module-level function
# ---------------------------------------------------------------------------
# (id, the program; `{n}` is the module's binding, the function's own
# name is `v`)
EXTRA = (
    # a dynamic parameter bound to the MODULE'S OWN typed container: the
    # change must land in the module's object
    ("own_list_store",
     "def g(v):\n    v[0] = 5\n\n{n}: list[int] = [1, 2]\ng({n})\nprint({n}[0])\n"),
    ("own_list_append",
     "def g(v):\n    v.append(9)\n\n{n}: list[int] = [1, 2]\ng({n})\n"
     "print(len({n}), {n}[0])\n"),
    ("own_list_pop",
     "def g(v):\n    v.pop()\n\n{n}: list[int] = [1, 2]\ng({n})\nprint(len({n}), {n}[0])\n"),
    ("own_dict_store",
     'def g(v):\n    v["a"] = 7\n\n{n}: dict[str, int] = {"a": 1, "b": 2}\ng({n})\n'
     'print({n}["a"], {n}["b"])\n'),
    # a dynamic local bound from a parameter
    ("alias_local_store",
     "def g(a):\n    v = a\n    v[0] = 5\n    return len(v)\nprint(g([3, 4]))\n\n"
     "{n}: list[int] = [1, 2]\nprint({n}[0])\n"),
    # another dynamic object, and a literal, under the shadowing name
    ("other_list_store",
     "def g(v):\n    v[0] = 5\n\n{n}: list[int] = [1, 2]\ne = [1, 2]\ng(e)\n"
     "print(e[0], {n}[0])\n"),
    ("other_dict_store",
     'def g(v):\n    v["a"] = 7\n\n{n}: dict[str, int] = {"a": 1}\ne = {"a": 1}\n'
     'g(e)\nprint(e["a"], {n}["a"])\n'),
    ("literal_list_append",
     "def g(v):\n    v.append(9)\n\n{n}: list[int] = [1, 2]\ng([1, 2])\n"
     "print(len({n}), {n}[0])\n"),
    ("literal_dict_read",
     'def g(v):\n    print(v["a"])\n\n{n}: dict[str, int] = {"a": 1}\ng({"a": 5})\n'),
    ("literal_list_read",
     "def g(v):\n    print(v[0])\n\n{n}: list[int] = [1, 2]\ng([5, 6])\n"),
    ("dict_len_in_get",
     'def g(v):\n    print(len(v), "a" in v, v.get("a"))\n\n'
     '{n}: dict[str, int] = {"a": 1}\ng({"a": 5, "b": 6})\n'),
    ("dict_store_and_len",
     'def g(v):\n    v["b"] = 2\n    print(len(v))\n\n{n}: dict[str, int] = {"a": 1}\n'
     'g({"a": 5, "b": 6, "c": 7})\n'),
    ("dict_pop_update",
     'def g(v):\n    v.pop("a")\n    v.update({"z": 1})\n    print(len(v))\n\n'
     '{n}: dict[str, int] = {"a": 1}\ng({"a": 5, "b": 6, "c": 7})\n'),
    ("dict_del_and_aug",
     'def g(v):\n    del v["a"]\n    v["b"] += 1\n\n'
     '{n}: dict[str, int] = {"a": 1, "b": 2}\ne = {"a": 1, "b": 2}\n'
     'g(e)\nprint(e["b"], len(e), {n}["a"])\n'),
    # a TYPED parameter of that name
    ("typed_param_pop_and_store",
     "def g(v: list[int]):\n    v.pop()\n    v[0] = 7\n\n{n}: list[int] = [1, 2, 3]\n"
     "g({n})\nprint(len({n}), {n}[0])\n"),
    ("typed_param_pop",
     "def g(v: list[int]):\n    v.pop()\n\n{n}: list[int] = [1, 2]\ng({n})\n"
     "print(len({n}), {n}[0])\n"),
    ("typed_param_store",
     "def g(v: list[int]):\n    v[0] = 7\n\n{n}: list[int] = [1, 2]\ng({n})\nprint({n}[0])\n"),
    ("typed_param_store_a_dynamic_list",
     "def g(v: list[int]):\n    v[0] = 7\n\n{n} = [1, 2]\ng({n})\nprint({n}[0])\n"),
    ("typed_param_append",
     "def g(v: list[int]):\n    v.append(9)\n\n{n}: list[int] = [1, 2]\ng({n})\n"
     "print(len({n}), {n}[2])\n"),
    ("typed_dict_param_store",
     'def g(v: dict[str, int]):\n    v["a"] = 7\n\n{n}: dict[str, int] = {"a": 1}\n'
     'g({n})\nprint({n}["a"])\n'),
    # a dynamic local of that name
    ("dynamic_local_list",
     "{n}: list[int] = [1, 2]\n\ndef g():\n    v = [5, 6]\n    print(v[0])\n\ng()\n"),
    ("dynamic_local_dict",
     '{n}: dict[str, int] = {"a": 1}\n\ndef g():\n    v = {"a": 5}\n    print(v["a"])\n\ng()\n'),
    ("local_bound_before_the_module_binds",
     "def g():\n    v = [5, 6]\n    print(v[0])\n\n{n}: list[int] = [1, 2]\ng()\n"),
    ("called_from_another_function",
     "def h():\n    g([5, 6])\n\ndef g(v):\n    print(v[0])\n\n{n}: list[int] = [1, 2]\nh()\n"),
    ("dynamic_local_len_only",
     '{n} = ["a"]\ndef f() -> int:\n    v = [1, 2]\n    return len(v)\nprint(f(), len({n}))\n'),
    # loop targets, comprehension targets, unpacking
    ("for_target_under_a_module_str",
     '{n}: str = "ab"\ndef g(v):\n    n = 0\n    for n in v:\n        print(n)\n'
     "g([7, 8])\nprint({n})\n"),
    ("for_target_under_an_unannotated_str",
     '{n} = "ab"\ndef g(v):\n    n = 0\n    for n in v:\n        print(n)\ng([7, 8])\n'
     "print({n})\n"),
    ("for_target_under_a_module_float",
     "{n}: float = 1.5\ndef g(v):\n    q = 1.5\n    for q in v:\n        print(q)\n"
     "g([7, 8])\nprint({n})\n"),
    ("comprehension_target_over_a_module_list",
     "{n}: list[int] = [1, 2]\ndef g(zs):\n    return [v[0] for v in zs]\n"
     "print(g([[3], [4]]))\nprint({n}[0])\n"),
    ("tuple_unpack_over_a_module_list",
     "{n}: list[int] = [1, 2]\ndef g(p):\n    v, w = p\n    print(v, w)\ng([5, 6])\n"
     "print({n}[0])\n"),
    ("for_unpack_over_a_module_int",
     "{n}: int = 1\ndef g(pairs):\n    for v, b in pairs:\n        print(v, b)\n"
     "g([[3, 4]])\nprint({n})\n"),
    ("aug_assign_a_shadowing_int",
     "{n}: int = 3\ndef g(v):\n    v += 1\n    print(v)\ng(5)\nprint({n})\n"),
    ("aug_assign_a_shadowing_int_local",
     "{n}: int = 3\ndef g():\n    v = 5\n    v += 1\n    print(v)\ng()\nprint({n})\n"),
    # an instance under that name (record classes: the interpreter is
    # the reference)
    ("inst_param",
     "class P:\n    x: int\n\n{n}: P = P(4)\ndef g(v):\n    print(v.x)\ng(P(8))\n"
     "print({n}.x)\n"),
    ("inst_local_bound_from_a_list",
     "class P:\n    x: int\n\n{n}: P = P(4)\ndef g(zs):\n    v = zs[0]\n    print(v.x)\n"
     "g([P(7)])\nprint({n}.x)\n"),
    ("inst_for_target",
     "class P:\n    x: int\n\n{n}: P = P(4)\ndef g(zs):\n    for v in zs:\n"
     "        print(v.x)\ng([P(7), P(8)])\nprint({n}.x)\n"),
    ("inst_for_unpack",
     "class P:\n    x: int\n\n{n}: P = P(4)\ndef g(pairs):\n    for v, b in pairs:\n"
     "        print(v, b)\ng([[3, 4]])\nprint({n}.x)\n"),
    # a builtin's name as a parameter / local
    ("builtin_len_as_a_parameter",
     "def g(len):\n    return len\nprint(g([1, 2]))\n"),
    ("builtin_len_as_a_local",
     "def g(a):\n    len = a\n    return len\nprint(g([1, 2]))\n"),
    ("builtin_len_passed_on",
     "def up(x):\n    return x + 1\n\ndef h(f):\n    return f(3)\n\n"
     "def g(len):\n    return h(len)\nprint(g(up))\n"),
    # a module-level FUNCTION whose name a function rebinds: no thunk
    ("thunk_subscript_read",
     "def {n}(a: int) -> int:\n    return a + 1\n\ndef g(v):\n    return v[0]\n"
     "print(g([3]))\nprint({n}(1))\n"),
    ("thunk_subscript_store",
     "def {n}(a: int) -> int:\n    return a + 1\n\ndef g(v):\n    v[0] = 5\n"
     "    return len(v)\nprint(g([3]))\nprint({n}(1))\n"),
    ("thunk_len",
     "def {n}(a: int) -> int:\n    return a + 1\n\ndef g(v):\n    return len(v)\n"
     "print(g([3]))\nprint({n}(1))\n"),
    ("thunk_method",
     "def {n}(a: int) -> int:\n    return a + 1\n\ndef g(v):\n    v.append(2)\n"
     "    return len(v)\nprint(g([3]))\nprint({n}(1))\n"),
    ("thunk_argument",
     "def h(z):\n    print(len(z))\n\ndef {n}(a: int) -> int:\n    return a + 1\n\n"
     "def g(v):\n    h(v)\nprint(g([3]))\nprint({n}(1))\n"),
    ("thunk_for",
     "def {n}(a: int) -> int:\n    return a + 1\n\ndef g(v):\n    for it in v:\n"
     "        print(it)\nprint(g([3]))\nprint({n}(1))\n"),
    ("thunk_local",
     "def {n}(a: int) -> int:\n    return a + 1\n\ndef g(a):\n    v = a\n"
     "    return v[0]\nprint(g([3]))\nprint({n}(1))\n"),
    ("thunk_for_target",
     "def {n}(a: int) -> int:\n    return a + 1\n\ndef g(zs):\n    out = []\n"
     "    for v in zs:\n        out.append(len(v))\n    return out\n"
     "print(g([[1], [2, 3]]))\nprint({n}(1))\n"),
    ("thunk_comprehension_target",
     "def {n}(a: int) -> int:\n    return a + 1\n\ndef g(zs):\n"
     "    return [len(v) for v in zs]\nprint(g([[1], [2, 3]]))\nprint({n}(1))\n"),
    # a module-level name bound to a function (no static function `v`)
    ("thunk_module_name_bound_to_a_function",
     "def mk(n):\n    return n * 3\n\n{n} = mk\n\ndef g(v):\n    return v(2)\n"
     "print(g(mk))\nprint({n}(1))\n"),
)
EXTRA_IDS = [e[0] for e in EXTRA]

# what the oracle cannot do here: the shape, not the name (the renamed
# control is refused in the same words)
EXTRA_ORACLE_GAP = {
    "own_list_pop": "method base type",  # pop on a dynamic list
    "dict_len_in_get": "method base type",  # get on a dynamic dict
    "dict_pop_update": "method base type",
    "dict_del_and_aug": "delete",
    "typed_dict_param_store": "call arg type",  # a typed dict as a parameter
    "tuple_unpack_over_a_module_list": "tuple_assign",
    "inst_param": "attribute base",  # a field read on a dynamic value
    "inst_local_bound_from_a_list": "attribute base",
    "inst_for_target": "attribute base",
    "builtin_len_passed_on": "unknown name: up",  # a function as an argument
    "thunk_module_name_bound_to_a_function": "unknown name: mk",
    "thunk_referenced": "unknown name: v",  # a function as a value
}

# a shape the two Python planes refuse by name - loudly, CPython runs
# it - and the oracle refuses too (in its own words); the renamed
# control compiles on all three
BOTH_REFUSE = {
    "comprehension_target_over_a_module_list":
        ("shadows a rawlist_i64 variable", "shadows a typed variable"),
}

# the module-level function `v` is referenced as a value by nobody: no
# plane may emit a thunk for it
THUNK_SHAPES = tuple(e[0] for e in EXTRA if e[0].startswith("thunk_"))
# ... and where it IS referenced: the thunk is emitted, identically
THUNK_REFERENCED = (
    "thunk_referenced",
    "def {n}(a: int) -> int:\n    return a + 1\n\nf = {n}\nprint(f(1))\nprint({n}(2))\n",
)
# the shapes whose oracle module also runs under ASan: the dispatches
# that used to land on the module's object, and the thunk
ASAN_SHAPES = (
    "own_list_store", "own_dict_store", "dict_store_and_len",
    "for_target_under_a_module_str", "comprehension_target_over_a_module_list",
    "inst_for_target", "thunk_argument", "thunk_referenced",
)
_FN_TABLE = re.compile(r'^@"silu_fn_table" = internal global \[[0-9]* x i8\*\] \[(.*)\]$', re.M)


@pytest.fixture(scope="module")
def extra():
    """Per shape: the three converters' module for the program, the
    twin's and the oracle's answer for the renamed control, the reference
    answer, `silu build`'s run, the oracle's module run - and for
    ASAN_SHAPES that run under ASan."""
    sem._ensure_siluc1()

    def one(shape):
        eid, template = shape
        src, control = (template.replace("{n}", n) for n in (NAME, RENAMED))
        oracle = _rust(src)
        cell = {
            "conv": _plane("conv", src), "pyll": _plane("pyll", src),
            "rs": oracle,
            "control": {"conv": _plane("conv", control),
                        "rs": _rust(control)},
            "reference": _reference(eid, src),
            "pybuild": sem._build_and_run(src),
        }
        if oracle is not None and oracle[0] == 0:
            cell["run"] = _run_module(oracle[1])
            if eid in ASAN_SHAPES:
                cell["asan"] = _asan(oracle[1])
        if eid == THUNK_REFERENCED[0] and cell["conv"][0] == 0:
            cell["asan"] = _asan(cell["conv"][1])  # the twin's module
        return eid, cell

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(one, EXTRA + (THUNK_REFERENCED,)))


@pytest.mark.parametrize("eid", EXTRA_IDS + [THUNK_REFERENCED[0]])
def test_three_planes_agree_or_the_oracle_names_the_shape(extra, eid):
    """`silu build` and the twin emit the same module; the oracle emits it
    too, or refuses the shape with the pinned reason. A shape of
    BOTH_REFUSE is refused by name on the two Python planes and by the
    oracle - never approximate bytes."""
    row = extra[eid]
    conv, pyll, oracle = row["conv"], row["pyll"], row["rs"]
    if eid in BOTH_REFUSE:
        python_words, oracle_words = BOTH_REFUSE[eid]
        assert conv[0] != 0 and python_words in conv[2], (eid, conv[2])
        assert pyll[0] != 0 and python_words in pyll[2], (eid, pyll[2])
        if oracle is None:
            pytest.skip("silu-conv is not built")
        assert oracle[0] != 0 and oracle_words in oracle[2], (eid, oracle[2])
        return
    assert conv[0] == 0, (eid, conv[2])
    assert pyll[0] == 0, (eid, pyll[2])
    assert _same_module(pyll[1], conv[1]), (eid, "silu build != twin")
    if oracle is None:
        pytest.skip("silu-conv is not built")
    if eid in EXTRA_ORACLE_GAP:
        assert oracle[0] != 0, (
            f"{eid}: the oracle compiles it now - drop the entry")
        assert EXTRA_ORACLE_GAP[eid] in oracle[2], oracle[2]
        return
    assert oracle[0] == 0, (eid, oracle[2])
    assert _same_module(oracle[1], conv[1]), (eid, "oracle != twin")


@pytest.mark.parametrize("eid", EXTRA_IDS + [THUNK_REFERENCED[0]])
def test_the_shape_answers_the_reference_on_every_plane(
        extra, asan_control, eid):
    """The program prints the reference answer on `silu build` and on the
    oracle's own module (the twin's, byte for byte) - for ASAN_SHAPES
    sanitizer-clean."""
    row = extra[eid]
    expected = (0, row["reference"])
    if eid in BOTH_REFUSE:
        pytest.skip(f"{eid}: refused by name on the compiled planes")
    assert row["pybuild"] == expected, (eid, "silu build", row["pybuild"])
    if "run" not in row:
        assert row["rs"] is None or EXTRA_ORACLE_GAP.get(eid) in row["rs"][2], (
            eid, row["rs"][2])
        pytest.skip(f"{eid}: the oracle does not compile the shape")
    assert row["run"] == expected, (eid, "the oracle's module")
    if "asan" in row:
        assert row["asan"] == (None,) + expected, (
            eid, row["asan"], (None,) + expected)


@pytest.mark.parametrize("eid", EXTRA_IDS)
def test_the_shape_does_not_depend_on_the_module_s_binding(extra, eid):
    """The renamed control: the same module on the twin, the same module
    or the same refusal on the oracle. A shape of BOTH_REFUSE is the one
    deliberate exception - its refusal names the shadowing - so there the
    control alone is held to the three planes' agreement."""
    row = extra[eid]
    control = row["control"]
    if eid in BOTH_REFUSE:
        assert control["conv"][0] == 0, (eid, control["conv"][2])
        if control["rs"] is None:
            pytest.skip("silu-conv is not built")
        assert control["rs"][0] == 0, (eid, control["rs"][2])
        assert _same_module(control["rs"][1], control["conv"][1]), (eid)
        return
    assert _same_as_control(row["conv"], control["conv"]), (
        eid, "twin: the bytes depend on the module's binding")
    if control["rs"] is None:
        pytest.skip("silu-conv is not built")
    assert _same_as_control(row["rs"], control["rs"]), (eid, "oracle")


def _thunk_entries(text):
    """The function names in the module's funcref table."""
    table = _FN_TABLE.search(text)
    return re.findall(r'@"([^"]+)"', table.group(1)) if table else []


@pytest.mark.parametrize("eid", THUNK_SHAPES)
def test_no_thunk_for_a_function_whose_name_a_function_rebinds(extra, eid):
    """The module-level function is referenced as a value by nobody: no
    plane defines `silu_fnref_thunk_v`, and its funcref table does not
    carry it."""
    row = extra[eid]
    for plane in ("conv", "pyll", "rs"):
        answer = row[plane]
        if answer is None or answer[0] != 0:
            # the oracle's refusal of the shape is pinned above
            assert plane == "rs" and eid in EXTRA_ORACLE_GAP, (eid, plane)
            continue
        assert THUNK not in answer[1], (eid, plane)
        assert THUNK not in _thunk_entries(answer[1]), (eid, plane)


def test_the_thunk_is_still_emitted_where_the_function_is_a_value(extra):
    """The control of the test above: referenced at module level, the
    static function rides as a thunk - on both Python planes, the same
    module, the reference answer, sanitizer-clean on the twin's module.
    (The oracle refuses a function referenced as a value: `unknown
    name`, pinned in EXTRA_ORACLE_GAP.)"""
    row = extra[THUNK_REFERENCED[0]]
    assert row["conv"][0] == 0 and row["pyll"][0] == 0, (
        row["conv"], row["pyll"])
    assert THUNK in _thunk_entries(row["conv"][1])
    assert _same_module(row["pyll"][1], row["conv"][1])
    expected = (0, row["reference"])
    assert row["pybuild"] == expected, row["pybuild"]
    if "asan" in row:
        assert row["asan"] == (None,) + expected, row["asan"]


# ---------------------------------------------------------------------------
# 4. The two programs the Python plane got wrong
# ---------------------------------------------------------------------------
REPRO = (
    ("list_for_a_str_parameter",
     'def f(x):\n    return len(x)\n\ns: str = "ab"\ndef g(s):\n    return f(s)\n'
     'print(g([1, 2]))\n',
     "2\n"),
    ("float_under_a_float_name",
     "def h(z):\n    print(len(z))\n\nv: float = 1.5\ndef g(v):\n    h(v)\n"
     "g([3, 4])\nprint(v + 1)\n",
     "2\n2.5\n"),
)


@pytest.mark.parametrize("rid,src,answer", REPRO, ids=[r[0] for r in REPRO])
def test_the_argument_of_a_call_inside_a_function_is_not_the_module_s(
        rid, src, answer):
    """`TypeError: expected str` (the first) and `object of type 'float'
    has no len()` (the second) where CPython prints the answer, on both
    Python planes. The expected text is spelled out next to the program
    and checked against CPython at test time."""
    assert sem._cpython(src) == (0, answer)
    assert sem._interp(src) == (0, answer)
    assert sem._build_and_run(src) == (0, answer)
    assert sem._selfhosted_and_run(src) == (0, answer)
    conv, pyll = _plane("conv", src), _plane("pyll", src)
    assert conv[0] == 0 and pyll[0] == 0, (conv[2], pyll[2])
    assert _same_module(pyll[1], conv[1])
    oracle = _rust(src)
    if oracle is None:
        pytest.skip("silu-conv is not built")
    assert oracle[0] == 0, oracle[2]
    assert _same_module(oracle[1], conv[1])
    assert _run_module(oracle[1]) == (0, answer)


# ---------------------------------------------------------------------------
# 5. A call through a function-valued parameter or local that has the
#    name of a module-level function
# ---------------------------------------------------------------------------
# The third place where a function's own name was answered by the module:
# `v(2)` inside `g` called the module's `v` (`call i64 @"v"(i64 2)`), not
# the parameter - on `silu build` and on the twin, since before this
# work (3 where CPython answers 6). The named-call dispatch of
# `silu/typed_call.py` now leaves a callee that is the function's own
# variable to the call through its value. The oracle refuses these
# programs for a reason of its own (a function as an argument:
# `unknown name`) - it did before, and nothing is asked of it here.
CALL_THROUGH_A_SHADOWING_NAME = (
    ("through_a_parameter",
     "def {n}(a):\n    return a + 1\n\ndef mk(n):\n    return n * 3\n\n"
     "def g(v):\n    return v(2)\nprint(g(mk))\nprint({n}(1))\n"),
    ("through_a_local_over_a_static_function",
     "def {n}(a: int) -> int:\n    return a + 1\n\ndef mk(n):\n    return n * 3\n\n"
     "def g(f):\n    v = f\n    return v(2)\nprint(g(mk))\nprint({n}(1))\n"),
    ("through_a_local_over_a_dynamic_function",
     "def {n}(a):\n    return a + 1\n\ndef mk(n):\n    return n * 3\n\n"
     "def g(f):\n    v = f\n    return v(2)\nprint(g(mk))\nprint({n}(1))\n"),
)


@pytest.mark.parametrize("cid,template", CALL_THROUGH_A_SHADOWING_NAME,
                         ids=[c[0] for c in CALL_THROUGH_A_SHADOWING_NAME])
def test_a_call_through_a_function_valued_name_is_not_the_module_function(
        cid, template):
    src = template.replace("{n}", NAME)
    assert sem._cpython(src) == (0, "6\n2\n")
    assert sem._interp(src) == (0, "6\n2\n")
    assert sem._build_and_run(src) == (0, "6\n2\n")
    assert sem._selfhosted_and_run(src) == (0, "6\n2\n")
    conv, pyll = _plane("conv", src), _plane("pyll", src)
    assert conv[0] == 0 and pyll[0] == 0, (conv[2], pyll[2])
    assert _same_module(pyll[1], conv[1])
    oracle = _rust(src)
    if oracle is None:
        pytest.skip("silu-conv is not built")
    assert oracle[0] != 0 and "unknown name" in oracle[2], oracle[2]
