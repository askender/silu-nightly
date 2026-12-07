"""Corpus-wide front-end parity: the self-hosted front end (silu_fe)
must produce IR identical (parsed) to the Python front end for every
benchmark, both selfhost programs, and its own source. This is the
gap audit that governs front-end self-hosting: any construct where
the two front ends diverge shows up here first.
"""

import json
import os
import subprocess
import sys
import tempfile

import pytest

from tests import REPO, ensure_fe_binary


def _corpus():
    files = sorted(
        os.path.join(REPO, "benchmarks", f)
        for f in os.listdir(os.path.join(REPO, "benchmarks"))
        if f.endswith(".si")
    )
    files += [
        os.path.join(REPO, "selfhost", "calc.si"),
        os.path.join(REPO, "selfhost", "ir_interp.si"),
        # the front end parses its own source - the strongest member
        os.path.join(REPO, "selfhost", "silu_fe.si"),
        # and the flattened converter: the largest Silu program there is
        # (the memory regression guard: the copy-into assign matcher
        # once leaked a whole-source copy per lookahead slice here)
        os.path.join(REPO, "selfhost", "typed_codegen_flat.si"),
        # IEEE-754 boundary literals (subnormals, -0.0, DBL_MAX)
        os.path.join(REPO, "selfhost", "float_edge.si"),
        # comprehension tuple targets + the scope of a target that
        # shadows (three front ends parse it alike)
        os.path.join(REPO, "selfhost", "comp_unpack.si"),
        # an augmented assignment reads its target before its right-hand
        # side (index and value each record that they ran)
        os.path.join(REPO, "selfhost", "aug_order.si"),
        # a function-local binding shadows a same-named module global
        # with a slot and a kind of its own
        os.path.join(REPO, "selfhost", "scope_shadow.si"),
        # nested functions: a path-mangled name per enclosing function,
        # siblings resolved ahead of their def
        os.path.join(REPO, "selfhost", "nested_scope.si"),
        # the always-inline rule: one function above the size line, two
        # below it - three converters, one place where the line falls
        os.path.join(REPO, "selfhost", "int_chain.si"),
    ]
    return files


def _selfhost_build():
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build

    return selfhost_build


def test_non_finite_float_literal_rejected_by_every_front_end():
    """`1e400` is rejected at the literal choke point of all three front
    ends (the python half is tests/test_float_literal_range.py). Before
    the rule existed the self-hosted front end wrote a bare `inf` into
    the IR JSON and the converter's own parser returned a value without
    advancing - the shipped compiler spun forever on `print(1e400)`."""
    src = b"x = 1e400\nprint(x)\n"
    fe = ensure_fe_binary()
    sh = subprocess.run([fe], input=src, capture_output=True, timeout=120)
    assert sh.returncode != 0
    assert b"float literal out of range" in sh.stdout + sh.stderr

    rust = os.path.join(REPO, "reference", "rust", "target", "debug",
                        "silu-fe")
    if os.path.exists(rust):
        with tempfile.NamedTemporaryFile(suffix=".si", delete=False) as h:
            h.write(src)
            path = h.name
        try:
            rs = subprocess.run([rust, path], capture_output=True,
                                timeout=120)
        finally:
            os.unlink(path)
        assert rs.returncode != 0
        assert b"float literal out of range" in rs.stderr

    # the compiler monolith (siluc1: stdin .si -> stdout .ll) fails FAST
    # where it used to spin forever (a regression surfaces as
    # subprocess.TimeoutExpired)
    sb = _selfhost_build()
    sb.ensure_siluc()
    monolith = subprocess.run([sb.SILUC1_BIN], input=src,
                              capture_output=True, timeout=120)
    assert monolith.returncode != 0
    assert b"float literal out of range" in monolith.stdout + monolith.stderr


def _assert_front_ends_agree(text, label):
    """The python, self-hosted and Rust front ends hand over the same IR
    (and all three accept the program)."""
    fe = ensure_fe_binary()
    rust = os.path.join(REPO, "reference", "rust", "target", "debug",
                        "silu-fe")
    ref = subprocess.run(
        [sys.executable, "-m", "silu", "ir", "--source", text,
         "--format", "json"], capture_output=True, text=True,
        cwd=REPO, timeout=120,
    )
    assert ref.returncode == 0, (label, ref.stderr)
    got = subprocess.run([fe], input=text, capture_output=True, text=True,
                         cwd=REPO, timeout=120)
    assert got.returncode == 0, (label, got.stdout + got.stderr)
    assert json.loads(got.stdout) == json.loads(ref.stdout), label
    if os.path.exists(rust):
        with tempfile.NamedTemporaryFile(suffix=".si", delete=False) as h:
            h.write(text.encode())
            path = h.name
        try:
            rs = subprocess.run([rust, path], capture_output=True,
                                timeout=120)
        finally:
            os.unlink(path)
        assert rs.returncode == 0, (label, rs.stderr)
        assert json.loads(rs.stdout) == json.loads(ref.stdout), label


def test_nested_function_builtins_agree_across_front_ends():
    """A nested function may reference a builtin: the hoist pass keeps a
    table of their names, and the two twins were missing the six the
    python front end has (getattr, setattr, hasattr, bytes, bytearray,
    id) - a nested function using one was a "capture" there and plain IR
    here. The converters refuse these calls alike; the front ends must
    hand them the same IR."""
    for name in ("getattr", "setattr", "hasattr", "bytes", "bytearray",
                 "id"):
        _assert_front_ends_agree(
            "o = 5\n"
            "def outer() -> int:\n"
            "    def inner() -> int:\n"
            "        return id(o) - id(o)\n"
            "    return inner() + len(%s(o))\n"
            "print(outer())\n" % name,
            name,
        )


@pytest.mark.parametrize("binding,name", [
    ("for i in range(3):\n    pass\n", "i"),
    ("a, b = 10, 20\n", "a"),
    ("if True:\n    y = 7\n", "y"),
    ("while True:\n    z = 9\n    break\n", "z"),
    ("match 1:\n    case w if w > 0:\n        pass\n    case _:\n"
     "        w = 0\n", "w"),
], ids=["loop-target", "tuple-assignment", "if-branch", "while-body",
        "match-capture"])
def test_every_name_the_module_binds_is_a_global(binding, name):
    """A nested function reading a name the MODULE binds by a loop
    target, a tuple assignment, a branch or a match capture reads a
    global. The hoist pass collected plain assignments only and reported
    a capture - in all three front ends alike."""
    _assert_front_ends_agree(
        "def f() -> int:\n"
        "    def g() -> int:\n"
        "        return %s\n"
        "    return g()\n" % name + binding + "print(f(), %s)\n" % name,
        binding.splitlines()[0],
    )


def test_converter_json_parser_bails_on_unknown_token():
    """A hand-written IR JSON with a token the parser does not know
    (bare `inf`) is a loud parse error, never a value returned without
    advancing the cursor - that zero-progress return made the container
    reader re-parse the same token forever."""
    conv = _selfhost_build().ensure_converter()
    bad = b'["module", [["line", 1], ["assign", "x", ["const", inf], null]]]'
    r = subprocess.run([conv], input=bad, capture_output=True, timeout=120)
    assert r.returncode != 0
    assert b"bad json number" in r.stdout + r.stderr


def test_frontend_corpus_parity():
    fe = ensure_fe_binary()
    checked = 0
    for path in _corpus():
        ref = subprocess.run(
            [sys.executable, "-m", "silu", "ir", path, "--format", "json"],
            capture_output=True, text=True, cwd=REPO,
        )
        assert ref.returncode == 0, (path, ref.stderr)
        got = subprocess.run(
            [fe], stdin=open(path), capture_output=True, text=True,
            cwd=os.path.dirname(path),
        )
        assert got.returncode == 0, (path, got.stdout + got.stderr)
        assert json.loads(got.stdout) == json.loads(ref.stdout), (
            f"front ends diverge on {path}"
        )
        checked += 1
    # 25 benchmarks (incl. the Json-sum jsonparse twin + match_int +
    # concat_chain + the P9 char-pair pin + list_ops + pop_clear +
    # dict_ops + record_global + dict_local + str_methods + dict_str
    # ) + calc + ir_interp + silu_fe + flat converter + float_edge
    # + comp_unpack + aug_order + scope_shadow + nested_scope + int_chain
    assert checked == 35
