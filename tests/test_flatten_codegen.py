"""The flattener (tools/flatten_codegen.py --si) produces the
self-hosted Silu twin of the Python converter. The .si has no default
parameters, so the omitted trailing arguments of llvmlite builder calls
are filled in. Only a receiver known to be a builder may be padded: the
rule used to pad every receiver but a blacklist of container names, and
a set under a new name had `.add(x)` silently turned into
`.add(x, "", "")` - compiled set.add ignores extra arguments, so only
the interpreted twin raised (tests/test_llvmlite_text.py)."""

import ast
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import flatten_codegen as fc  # noqa: E402


def _receiver(text):
    """The receiver of the method call written in `text` (`b.add(x)`)."""
    return ast.parse(text, mode="eval").body.func.value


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
