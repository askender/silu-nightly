"""Wave 11: a typed dict bound from a DYNAMIC value is unboxed.

`_unbox` (silu/typed_codegen.py) is the one place every "dynamic value
into a typed slot" conversion goes through. It had checked unboxers for
int / float / bool / str / instances and the list family
(`pylist_to_rawlist`, `_str`, `_f64`) - and none for dicts, so

    def get(v):
        return v
    def g() -> dict[str, int]:
        return get({"k": 7})
    e = g()
    e["k"] = 9
    print(e["k"])                   # CPython 9

was refused at compile time with `TypeError: cannot unbox into
rawdict_si` on both typed planes (the oracle bailed earlier: it had no
`dict[...]` return type at all). Every path that hands a typed dict a
dynamic value hit it: an annotated return, an `ann_assign`, a typed
parameter, a field.

Now `pydict_to_rawdict_{ii,if,si,sf,ss}` (created after the alias
calls' copy-back converters, which they call) build a fresh rawdict of
the annotated kind from the box: the same entry walk, the same
per-element tag checks and the same panic wording as a dynamic callee's
copy poured back into a typed dict. `dict[str, Json]` has neither a
boundary converter nor an unboxer and stays a compile-time refusal.

Values here are CPython's, byte for byte; a value of the wrong kind is
a run-time `TypeError` (CPython does not check annotations, so these
are pinned as panels, not compared with it).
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
sys.path.insert(0, os.path.join(REPO, "reference"))
sys.path.insert(0, REPO)

import diff_harness as dh  # noqa: E402
from tests import refusal_words  # noqa: E402
from tests import test_semantics_vs_cpython as sem  # noqa: E402

PLANES = ["python", "selfhosted"]
WORKERS = min(4, (os.cpu_count() or 2) * 2)
SILUC1 = os.path.join(REPO, "siluc1")
SILU_CONV = os.path.join(REPO, "reference", "rust", "target", "debug",
                         "silu-conv")

_PASS = "def get(v):\n    return v\n"

# ---------------------------------------------------------------------------
# 1. Values: byte for byte CPython's
# ---------------------------------------------------------------------------
MATCH_CPYTHON = [
    # the shape of the wave: an annotated return of a dynamic answer,
    # then the name it was bound to
    ("ret_si",
     _PASS + "def g() -> dict[str, int]:\n    return get({\"k\": 7})\n\n"
     "e = g()\ne[\"k\"] = 9\nprint(e[\"k\"])\nprint(e)\nprint(len(e))\n"),
    ("ret_ii",
     _PASS + "def g() -> dict[int, int]:\n    return get({1: 2, 3: 4})\n\n"
     "d = g()\nd[1] = 5\nprint(d[1], d[3], len(d))\nprint(d)\n"),
    ("ret_if",
     _PASS + "def g() -> dict[int, float]:\n    return get({1: 2.5})\n\n"
     "d = g()\nprint(d[1])\nprint(d)\n"),
    ("ret_sf",
     _PASS + "def g() -> dict[str, float]:\n    return get({\"pi\": 3.5})\n\n"
     "d = g()\nprint(d[\"pi\"])\nprint(d)\n"),
    ("ret_ss",
     _PASS + "def g() -> dict[str, str]:\n    return get({\"a\": \"xy\"})\n\n"
     "d = g()\nprint(d[\"a\"])\nprint(d)\nprint(len(d[\"a\"]))\n"),
    # a typed parameter fed a dynamic value: unboxed at the call site
    ("param_si",
     _PASS + "def h(d: dict[str, int]):\n    print(d[\"k\"], len(d))\n\n"
     "h(get({\"k\": 7}))\n"),
    # a function-local annotated dict from a dynamic value
    ("local_si",
     _PASS + "def h():\n    d: dict[str, int] = get({\"k\": 7})\n"
     "    d[\"j\"] = 3\n    print(d[\"k\"], d[\"j\"], len(d))\n\nh()\n"),
    # a module-level annotated dict from a dynamic value
    ("module_ann_si",
     _PASS + "d: dict[str, int] = get({\"k\": 7})\n"
     "d[\"j\"] = 2\nprint(d[\"k\"], d[\"j\"], len(d))\n"),
    # an int dict's int key from a dynamic box
    ("ret_ii_bool_key",
     _PASS + "def g() -> dict[int, int]:\n    return get({True: 4})\n\n"
     "d = g()\nprint(d[1])\n"),
]

# An int slot is an int: like an element of a `list[int]`, a bool
# unboxed into it is its word (CPython would print True). Pinned so the
# lossy read cannot change silently.
LOSSY = [
    ("int_value_in_float_dict",
     _PASS + "def g() -> dict[str, float]:\n    return get({\"k\": 2})\n\n"
     "d = g()\nprint(d[\"k\"])\n",
     "2.0\n"),
    ("bool_value_in_int_dict",
     _PASS + "def g() -> dict[str, int]:\n    return get({\"k\": True})\n\n"
     "d = g()\nprint(d[\"k\"])\n",
     "1\n"),
]

# ---------------------------------------------------------------------------
# 2. A value of the wrong kind: a run-time TypeError (CPython checks no
#    annotations - these are the planes' own contract, not CPython's)
# ---------------------------------------------------------------------------
PANICS = [
    ("int_value_from_str",
     _PASS + "def g() -> dict[str, int]:\n    return get({\"k\": \"x\"})\n\n"
     "print(g())\n",
     "TypeError: expected an int value"),
    ("str_value_from_int",
     _PASS + "def g() -> dict[str, str]:\n    return get({\"k\": 7})\n\n"
     "print(g())\n",
     "TypeError: expected str"),
    ("box_is_a_list",
     _PASS + "def g() -> dict[str, int]:\n    return get([1, 2])\n\n"
     "print(g())\n",
     "TypeError: expected a dict"),
    ("box_is_none",
     _PASS + "def g() -> dict[str, int]:\n    return get(None)\n\n"
     "print(g())\n",
     "TypeError: expected a dict"),
    ("int_key_from_str_key",
     _PASS + "def g() -> dict[int, int]:\n    return get({\"k\": 7})\n\n"
     "print(g())\n",
     "TypeError: expected an int dict key"),
    ("float_value_from_str",
     _PASS + "def g() -> dict[str, float]:\n    return get({\"k\": \"x\"})\n\n"
     "print(g())\n",
     "TypeError: expected a float value"),
]

# ---------------------------------------------------------------------------
# 3. .ll parity: the Python plane, the self-hosted twin and the oracle
#    agree byte for byte (shapes all three accept)
# ---------------------------------------------------------------------------
PARITY = [
    # without the whole-dict print (the oracle prints no typed dict yet)
    ("ret_si",
     _PASS + "def g() -> dict[str, int]:\n    return get({\"k\": 7})\n\n"
     "e = g()\ne[\"k\"] = 9\nprint(e[\"k\"])\nprint(len(e))\n"),
    ("ret_ii",
     _PASS + "def g() -> dict[int, int]:\n    return get({1: 2, 3: 4})\n\n"
     "d = g()\nd[1] = 5\nprint(d[1], d[3], len(d))\n"),
    ("ret_if",
     _PASS + "def g() -> dict[int, float]:\n    return get({1: 2.5})\n\n"
     "d = g()\nprint(d[1], len(d))\n"),
    ("ret_sf",
     _PASS + "def g() -> dict[str, float]:\n    return get({\"pi\": 3.5})\n\n"
     "d = g()\nprint(d[\"pi\"], len(d))\n"),
    ("ret_ss",
     _PASS + "def g() -> dict[str, str]:\n    return get({\"a\": \"xy\"})\n\n"
     "d = g()\nprint(d[\"a\"], len(d[\"a\"]))\n"),
    ("param_si", dict(MATCH_CPYTHON)["param_si"]),
    ("local_si", dict(MATCH_CPYTHON)["local_si"]),
    ("ret_ii_bool_key", dict(MATCH_CPYTHON)["ret_ii_bool_key"]),
    ("bool_value_in_int_dict", LOSSY[0][1]),
]

# Shapes the oracle cannot express today, refused LOUDLY by it (never
# answered with bytes): it prints no whole typed dict yet, and its
# module-level dict declaration takes a literal only.
ORACLE_BAILS = [
    ("whole_dict_print",
     _PASS + "def g() -> dict[str, int]:\n    return get({\"k\": 7})\n\n"
     "e = g()\nprint(e)\n"),
    ("module_ann_from_dynamic",
     _PASS + "d: dict[str, int] = get({\"k\": 7})\nprint(d[\"k\"])\n"),
    ("whole_dict_print_ii",
     _PASS + "def g() -> dict[int, int]:\n    return get({1: 2})\n\n"
     "print(g())\n"),
    # the unbox is a copy, and this oracle has no analysis that follows
    # one: a box that may be a name's container, and a callee that may
    # change the copy in place, stop it by name (the Python planes either
    # follow the copy or refuse the copy-back)
    ("mutating_dict_param_from_dynamic",
     _PASS + "def h(d: dict[str, int]):\n    d[\"k\"] = 9\n"
     "    print(d[\"k\"])\n\nz = {\"k\": 1}\nh(get(z))\nprint(z[\"k\"])\n"),
    ("return_of_a_named_dynamic_source",
     _PASS + "src = {\"k\": 1}\n\ndef g() -> dict[str, int]:\n"
     "    return get(src)\n\ne = g()\ne[\"k\"] = 9\n"
     "print(src[\"k\"], e[\"k\"])\n"),
    ("local_ann_assign_of_a_named_source",
     _PASS + "z = {\"k\": 1}\n\ndef h():\n"
     "    d: dict[str, int] = get(z)\n    d[\"k\"] = 9\n"
     "    print(z[\"k\"], d[\"k\"])\n\nh()\n"),
]

# The unbox is a COPY of the box's dict - the same rule the list
# family follows. The copy is followed like every detached copy (wave
# 10): a program that changes it and then reads the source is refused
# by name, never answered with a stale copy.
REFUSED_COPY = [
    ("copy_changed_source_read",
     _PASS + "src = {\"k\": 1}\n\n"
     "def g() -> dict[str, int]:\n    return get(src)\n\n"
     "e = g()\ne[\"k\"] = 9\nprint(src[\"k\"], e[\"k\"])\n",
     ["cannot compile the call of 'g'",
      "its answer is a detached COPY of 'src' (a typed container)",
      "typed name 'e'"]),
]

# dict[str, Json] has no boundary converter and no unboxer
REFUSED = [
    ("dict_str_json",
     _PASS + "def g() -> dict[str, Json]:\n    return get({\"k\": 7})\n"),
]


def _words(message):
    message = re.sub(r"^Error building \S+: ", "", message)
    return refusal_words(re.sub(r"^[A-Za-z]+Error: ", "", message))


def _py_ll(src):
    """The Python plane's .ll text (the converter directly)."""
    import json

    from silu import typed_codegen
    from silu.importer import parse_with_imports
    from silu.ir_generator import SiluIRGenerator

    tree = parse_with_imports(src)
    ir_json = json.dumps(SiluIRGenerator().visit(tree))
    return typed_codegen.TypedCodegen().convert(ir_json)


def _twin_ll(src):
    """The self-hosted twin's .ll text (siluc1, stdin protocol)."""
    dh._ensure_planes({"conv"}, dh.CORPUS_LL)
    r = subprocess.run([SILUC1], input=src, capture_output=True,
                       text=True, cwd=REPO, timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def _rust_ll(src):
    """(rc, text): the oracle's .ll on success, its bail message else."""
    dh._ensure_planes({"conv", "rustconv"}, dh.CORPUS_LL)
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([SILU_CONV, path], capture_output=True,
                           text=True, cwd=REPO, timeout=300)
    return r.returncode, r.stdout if r.returncode == 0 else (
        r.stdout + r.stderr).strip()


@pytest.fixture(scope="module")
def results():
    sem._ensure_siluc1()
    jobs = {}
    for group, cases in (("ok", MATCH_CPYTHON), ("panic", PANICS)):
        for case in cases:
            jobs[(group, case[0])] = case[1]

    def run_one(item):
        key, src = item
        return key, {"cpy": sem._cpython(src),
                     "python": sem._build_and_run(src),
                     "selfhosted": sem._selfhosted_and_run(src)}

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return dict(ex.map(run_one, jobs.items()))


@pytest.mark.parametrize("cid,src", MATCH_CPYTHON,
                         ids=[c[0] for c in MATCH_CPYTHON])
@pytest.mark.parametrize("plane", PLANES)
def test_values_match_cpython(results, cid, src, plane):
    res = results[("ok", cid)]
    c_rc, c_out = res["cpy"]
    assert c_rc == 0, f"{cid}: CPython failed"
    assert res[plane] == (0, c_out), (
        f"{cid} [{plane}]: {res[plane]!r} != CPython {(0, c_out)!r}")


@pytest.mark.parametrize("cid,src,text", PANICS, ids=[c[0] for c in PANICS])
@pytest.mark.parametrize("plane", PLANES)
def test_wrong_kind_panics(results, cid, src, text, plane):
    rc, out = results[("panic", cid)][plane]
    assert rc == 1, f"{cid} [{plane}]: compiled and answered {rc!r}: {out!r}"
    last = out.strip().split("\n")[-1] if out.strip() else ""
    assert last.startswith(text + " (line "), (
        f"{cid} [{plane}]: {last!r} does not start with {text!r}")


def test_both_planes_panic_in_the_same_words(results):
    for cid, _src, _text in PANICS:
        python = results[("panic", cid)]["python"]
        twin = results[("panic", cid)]["selfhosted"]
        assert twin == python, (cid, python, twin)


@pytest.mark.parametrize("cid,src,out", LOSSY, ids=[c[0] for c in LOSSY])
@pytest.mark.parametrize("plane", PLANES)
def test_lossy_reads_are_pinned(cid, src, out, plane):
    fn = sem._plane(plane)
    assert fn(src) == (0, out), f"{cid} [{plane}]"


def _masked(text):
    """the harness's ll mask: the target triple and datalayout come from
    the build host's llvmlite (the embedded prefix was extracted on an
    arm64 mac), and the two serializers differ on the trailing newline -
    environment, not converter semantics (`diff_harness._canonical_ll`)"""
    return dh._canonical_ll(text.encode()).decode()


@pytest.mark.parametrize("cid,src", PARITY, ids=[c[0] for c in PARITY])
def test_three_planes_emit_the_same_bytes(cid, src):
    """Byte parity: the Python plane, the self-hosted twin (the same
    source flattened and rebuilt) and the oracle."""
    py = _py_ll(src)
    assert dh._verifier_error(py) is None, f"{cid}: the module does not verify"
    twin = _twin_ll(src)
    assert _masked(twin) == _masked(py), f"{cid} [selfhosted] differs from python"
    rc, rust = _rust_ll(src)
    assert rc == 0, f"{cid} [rust]: {rust}"
    assert _masked(rust) == _masked(py), f"{cid} [rust] differs from python"


@pytest.mark.parametrize("cid,src", ORACLE_BAILS,
                         ids=[c[0] for c in ORACLE_BAILS])
def test_oracle_refuses_loudly(cid, src):
    """The oracle has no ABI for these shapes yet; it must say so (exit
    3, a message), never emit bytes that could be wrong."""
    rc, text = _rust_ll(src)
    assert rc == 3, f"{cid}: the oracle answered {rc!r}"
    assert text.startswith("silu-conv:"), f"{cid}: {text!r}"


@pytest.mark.parametrize("cid,src,fragments", REFUSED_COPY,
                         ids=[c[0] for c in REFUSED_COPY])
@pytest.mark.parametrize("plane", PLANES)
def test_the_copy_the_program_sees_is_refused(cid, src, fragments, plane):
    fn = sem._plane(plane)
    rc, message = fn(src)
    assert rc is None, f"{cid} [{plane}]: compiled and answered {message!r}"
    for fragment in fragments:
        assert fragment in message, f"{cid} [{plane}]: {fragment!r} not in {message!r}"


def test_both_planes_refuse_the_copy_in_the_same_words():
    for cid, src, _fragments in REFUSED_COPY:
        python = _words(sem._build_and_run(src)[1])
        twin = _words(sem._selfhosted_and_run(src)[1])
        assert twin == python, (cid, python, twin)


@pytest.mark.parametrize("cid,src", REFUSED, ids=[c[0] for c in REFUSED])
def test_dict_str_json_stays_refused(cid, src):
    with pytest.raises(TypeError, match="cannot unbox into rawdict_sj"):
        _py_ll(src)
