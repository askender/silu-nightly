"""The flattener (tools/flatten_codegen.py --si) produces the
self-hosted Silu twin of the Python converter. The .si has no default
parameters, so the omitted trailing arguments of llvmlite builder calls
are filled in. Only a receiver known to be a builder may be padded: the
rule used to pad every receiver but a blacklist of container names, and
a set under a new name had `.add(x)` silently turned into
`.add(x, "", "")` - compiled set.add ignores extra arguments, so only
the interpreted twin raised (tests/test_llvmlite_text.py).

Nor does Silu have try/except or `with`. The transformer kept every
try's body and dropped its handlers, and a with's body without its
context managers. Two guards in the converter sources are lowered that
way on purpose and by shape (the host's LLVM initialization, the IR
JSON reader); anything else still in the tree when it is complete is
refused."""

import ast
import os
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import flatten_codegen as fc  # noqa: E402


def _receiver(text):
    """The receiver of the method call written in `text` (`b.add(x)`)."""
    return ast.parse(text, mode="eval").body.func.value


def _try_of(text):
    """The try statement a function body starts with in `text`."""
    return ast.parse(text).body[0].body[0]


def test_only_builders_are_treated_as_builders():
    for call in ("b.add(x)", "self.current_builder.add(x)",
                 "repr_builder.load(p)", "eb.gep(x)", "cs_b.call(f)"):
        assert fc.is_builder_receiver(_receiver(call)), call
    for call in ("s.add(x)", "rebound.add(x)", "self._exported_funcs.add(x)",
                 "fn.attributes.add(x)", "owned_copies.add(index)"):
        assert not fc.is_builder_receiver(_receiver(call)), call


def test_the_flattened_twin_never_pads_a_containers_add():
    flat = subprocess.run(
        [sys.executable, os.path.join(REPO, "tools", "flatten_codegen.py"),
         "--si"],
        capture_output=True, text=True, cwd=REPO, timeout=600,
    )
    assert flat.returncode == 0, flat.stderr[-2000:]
    adds = [n for n in ast.walk(ast.parse(flat.stdout))
            if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute) and n.func.attr == "add"]
    container_adds = [n for n in adds
                      if not fc.is_builder_receiver(n.func.value)]
    assert container_adds, "the converter keeps no set any more - stale test"
    assert any(len(n.args) == 3 for n in adds
               if fc.is_builder_receiver(n.func.value)), (
        "no builder .add got its result-name argument filled - the "
        "padding rule changed, this test is stale")
    padded = sorted(
        f"{ast.unparse(n.func.value)}.add(...) with {len(n.args)} arguments"
        for n in container_adds if len(n.args) != 1)
    assert not padded, (
        f"{padded}: a set's .add was padded with builder arguments")
    # and nothing Silu has no form for reached it (the two guards were
    # lowered by shape, the host-only pieces removed whole)
    left = [
        n for n in ast.walk(ast.parse(flat.stdout))
        if isinstance(n, (ast.Try, ast.TryStar, ast.With, ast.AsyncWith))
    ]
    assert not left, f"the twin holds a {[type(n).__name__ for n in left]}"


def test_only_the_two_known_guards_keep_their_body():
    llvm = _try_of(
        "def f():\n"
        "    try:\n"
        "        llvm.initialize()\n"
        "    except RuntimeError:\n"
        "        pass\n"
    )
    parse = _try_of(
        "def f():\n"
        "    try:\n"
        "        ir_data = parse_ir_from_json_string(ir_json)\n"
        "    except IRParseError as e:\n"
        "        raise ValueError(f'Failed to parse IR: {e}')\n"
    )
    assert fc._is_known_guard(llvm)
    assert fc._is_known_guard(parse)
    for other in (
        # a second statement under the known guard
        "def f():\n    try:\n        llvm.initialize()\n"
        "        llvm.initialize_native_target()\n"
        "    except RuntimeError:\n        pass\n",
        # a handler that does something
        "def f():\n    try:\n        llvm.initialize()\n"
        "    except RuntimeError:\n        print('again')\n",
        # the known exception around another call
        "def f():\n    try:\n        data = load(ir_json)\n"
        "    except IRParseError as e:\n"
        "        raise ValueError(f'Failed to parse IR: {e}')\n",
        # a handler that answers instead of raising
        "def f():\n    try:\n"
        "        ir_data = parse_ir_from_json_string(ir_json)\n"
        "    except IRParseError as e:\n        return None\n",
        # a finally
        "def f():\n    try:\n"
        "        ir_data = parse_ir_from_json_string(ir_json)\n"
        "    finally:\n        cleanup()\n",
        # another exception
        "def f():\n    try:\n        f()\n"
        "    except TypeError:\n        pass\n",
    ):
        assert not fc._is_known_guard(_try_of(other)), other


def test_a_try_or_a_with_left_in_the_twin_is_refused():
    for text, what in (
        ("def convert(self):\n    try:\n        self.load()\n"
         "    except OSError:\n        pass\n", "try/except"),
        ("class TypedCodegen:\n    def save(self, name):\n"
         "        with open(name) as h:\n            h.write('x')\n",
         "with"),
    ):
        with pytest.raises(SystemExit) as caught:
            fc._reject_unlowered(ast.parse(text), "")
        assert f"{what} has no form in Silu" in str(caught.value)
        assert "silently drop the rest" in str(caught.value)
    # the message says where
    with pytest.raises(SystemExit) as caught:
        fc._reject_unlowered(ast.parse(
            "class TypedCodegen:\n    def save(self, name):\n"
            "        with open(name) as h:\n            pass\n"), "")
    assert str(caught.value).startswith(
        "flatten: TypedCodegen.save(): line 3: with has no form in Silu")
    # a tree without either passes
    fc._reject_unlowered(ast.parse("def f(x):\n    return x + 1\n"), "")
