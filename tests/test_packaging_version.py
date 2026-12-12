"""The package version has one source: the `__version__` literal in
`silu/__init__.py`.

`pyproject.toml` reads it through `[tool.setuptools.dynamic]` and
`setup.py` reads the same literal, so a release re-pins one line and the
docs' pinned version. The old `[project] version = "1.19.0"` had drifted
four minor releases behind the tag while `pip install -e .` kept
building a `pysilu-1.19.0` wheel.
"""

import ast
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _version_literal():
    text = (ROOT / "silu" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__ = "([^"]+)"$', text, re.M)
    assert match, "silu/__init__.py must spell __version__ as a literal"
    version = match.group(1)
    assert re.fullmatch(r"\d+\.\d+\.\d+", version), version
    return version


def test_pyproject_takes_the_version_from_the_package():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]
    assert "version" not in project, (
        "a literal version in [project] is a second source that can drift")
    assert project.get("dynamic") == ["version"]
    attr = data["tool"]["setuptools"]["dynamic"]["version"]["attr"]
    assert attr == "silu.__version__"


def test_setup_py_does_not_copy_the_version():
    tree = ast.parse((ROOT / "setup.py").read_text(encoding="utf-8"))
    calls = [node for node in ast.walk(tree)
             if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name)
             and node.func.id == "setup"]
    assert len(calls) == 1, "expected one setup() call"
    keywords = [kw for kw in calls[0].keywords if kw.arg == "version"]
    assert len(keywords) == 1
    value = keywords[0].value
    assert not (isinstance(value, ast.Constant) and isinstance(value.value, str)), (
        "setup.py copies the version instead of reading silu/__init__.py")


def test_the_docs_pin_the_same_version():
    version = _version_literal()
    readme = (ROOT / "reference" / "README.md").read_text(encoding="utf-8")
    match = re.search(r"Pinned version\*\*: silu (\d+\.\d+\.\d+)", readme)
    assert match, "reference/README.md has no pinned version line"
    assert match.group(1) == version
