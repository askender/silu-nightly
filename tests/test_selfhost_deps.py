"""What makes the self-hosted binaries stale.

`silu_fe`, `silu_conv` and `siluc1` are compiled by the Python plane
(`python -m silu build`): the importer, the IR generator and the typed
converter decide which programs they accept and the bytes they are built
to. The build's dependency table listed the converter's own seven
sources (and for silu_conv alone), so an edit to `importer.py` or
`ir_generator.py`, or any converter change for `silu_fe`, left the old
binary in the tree for the tests to run (2026-12-24).

The build path reaches most of the package - the importer pulls the
interpreter's refusal table, the IR generator the AST processor and the
hoist pass - and a hand-kept list missed three of them the first time it
was written down. The dependency is every module of the package.

    python3 -m pytest tests/test_selfhost_deps.py -q
"""

import ast
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from tools import selfhost_build  # noqa: E402


def _imports(name, modules):
    """the package modules `silu/<name>.py` imports, at any depth."""
    with open(modules[name]) as source:
        tree = ast.parse(source.read())
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level >= 1:  # from .x import y / from silu.x import y
                if node.module:
                    out.add(node.module.split(".")[0])
                else:
                    out.update(alias.name for alias in node.names)
            elif node.module == "silu":
                out.update(alias.name for alias in node.names)
            elif node.module and node.module.startswith("silu."):
                out.add(node.module.split(".")[1])
        elif isinstance(node, ast.Import):
            out.update(
                alias.name.split(".")[1]
                for alias in node.names if alias.name.startswith("silu.")
            )
    return {target for target in out if target in modules and target != name}


def _closure(roots, modules):
    seen = set()
    stack = list(roots)
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        stack.extend(_imports(name, modules) - seen)
    return seen


def _modules():
    """name -> path of every module of the package."""
    directory = os.path.join(REPO, "silu")
    return {
        name[:-3]: os.path.join(directory, name)
        for name in os.listdir(directory) if name.endswith(".py")
    }


def _deps():
    return {os.path.basename(path) for path in selfhost_build.PY_DEPS}


def test_every_module_of_the_package_is_a_dependency():
    assert _deps() == {name + ".py" for name in _modules()}


def test_the_import_closure_of_the_build_path_is_in_it():
    """from the modules the build command runs: the importer, the IR
    generator, the converter and the runtime cache."""
    modules = _modules()
    roots = [
        "importer", "ir_generator", "typed_codegen", "runtime_cache",
        "silu_ir_to_llvm", "pyobj_runtime",
    ]
    reached = {name + ".py" for name in _closure(roots, modules)}
    # the shape of the build path this pin is about
    assert {"ast_processor.py", "nested_hoist.py", "interpreter.py",
            "llvmlite_text.py"} <= reached
    assert reached <= _deps(), sorted(reached - _deps())


def test_the_front_end_depends_on_the_python_plane():
    """silu_fe is compiled through the importer, the IR generator and
    the converter: none of the three may change without a rebuild."""
    names = {os.path.basename(path) for path in selfhost_build.FE_DEPS}
    for module in ("importer.py", "ir_generator.py", "typed_codegen.py",
                   "pyobj_runtime.py"):
        assert module in names, module
    names = {os.path.basename(path) for path in selfhost_build.SILUC_DEPS}
    assert "importer.py" in names


def test_the_flat_twin_regenerates_from_the_converter_sources():
    names = {os.path.basename(path) for path in selfhost_build.CONV_FLAT_DEPS}
    assert {
        "typed_codegen.py", "typed_helpers.py", "pyobj_runtime.py",
        "silu_ir_to_llvm.py", "typed_expr.py", "typed_match.py",
        "typed_call.py", "flatten_codegen.py", "flatten_si_tail.si",
    } <= names


def test_the_installed_wheels_fingerprint_covers_the_same_modules():
    from tools import bootstrap

    assert set(bootstrap._TOOLS) == _deps()


def test_the_runtime_text_key_follows_the_renderer(tmp_path, monkeypatch):
    """The cached runtime text is the converter's, rendered by the text
    layer: the key covered the seven emitters and not the renderer."""
    from silu import runtime_cache

    # on the real package: the renderer is among the sources
    assert "llvmlite_text.py" in runtime_cache._text_sources()
    (tmp_path / "emitter.py").write_text("x = 1\n")
    (tmp_path / "renderer.py").write_text("y = 2\n")
    with monkeypatch.context() as patched:
        patched.setattr(
            runtime_cache, "__file__", str(tmp_path / "runtime_cache.py"))
        first = runtime_cache._fingerprint()
        (tmp_path / "renderer.py").write_text("y = 3\n")
        assert runtime_cache._fingerprint() != first
