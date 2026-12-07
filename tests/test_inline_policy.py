"""The always-inline rule: a typed function is `alwaysinline` only up to
ALWAYSINLINE_MAX_IR_NODES IR nodes (silu/typed_helpers.py: ir_size). The
Rust oracle carries the same number and the self-hosted converter is
generated from the same source - all three must put the line in the
same place.

The converter used to force-inline every typed function. For a body
made of many small helpers that call each other that is exponential -
the always-inliner copies each callee into every caller, including into
the copies - so the C backend's rewrite (9,000 lines of IR) became
115,000 lines after always-inline and clang -O2 took 137 s instead of
6. The corpus pin selfhost/int_chain.si straddles the line; the ll
gates hold the three converters byte-identical on it, this module
states the rule itself on each plane.
"""

import ast
import json
import os
import re
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from silu.ir_generator import SiluIRGenerator  # noqa: E402
from silu.typed_codegen import TypedCodegen  # noqa: E402
from silu.typed_helpers import (  # noqa: E402
    ALWAYSINLINE_MAX_IR_NODES,
    ir_size,
)

PIN = os.path.join(REPO, "selfhost", "int_chain.si")
SILUC1 = os.path.join(REPO, "siluc1")
SILU_CONV = os.path.join(REPO, "reference", "rust", "target", "debug",
                         "silu-conv")

DEFINE = re.compile(r'^define internal [^\n]*?"([^"]+)"[^\n]*', re.M)


def _headers(ll_text):
    """{function name: its define line} of the internal functions."""
    return {m.group(1): m.group(0) for m in DEFINE.finditer(ll_text)}


def _python_plane(path):
    ir_json = json.dumps(SiluIRGenerator().visit(ast.parse(open(path).read())))
    return str(TypedCodegen().convert(ir_json))


def _ensure_binaries():
    """siluc1 and silu-conv, rebuilt from every source they are made
    from (tools/selfhost_build.py knows the dependency lists)."""
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build
    selfhost_build.ensure_siluc()
    if not os.path.exists(SILU_CONV):
        env = dict(os.environ)
        env["PATH"] = os.path.expanduser("~/.cargo/bin") + os.pathsep + \
            env.get("PATH", "")
        subprocess.run(["cargo", "build", "-q"],
                       cwd=os.path.join(REPO, "reference", "rust"),
                       env=env, check=True, capture_output=True)


def test_ir_size_counts_every_node():
    assert ir_size("name") == 0
    assert ir_size(7) == 0
    assert ir_size(None) == 0
    # the node itself and every nested one, list or tuple; a leaf
    # that is not a node (a tag, a constant) counts for nothing
    assert ir_size([]) == 1
    assert ir_size(["const", 1]) == 1
    assert ir_size(["f", ["g", 1], ("h", [2])]) == 4
    assert ir_size([[[["x"]]]]) == 4


def test_the_pin_straddles_the_line():
    ir = SiluIRGenerator().visit(ast.parse(open(PIN).read()))
    sizes = {st[1]: ir_size(st[3]) for st in ir[1]
             if isinstance(st, (list, tuple)) and st[0] == "func_def"}
    assert sizes["classify"] > ALWAYSINLINE_MAX_IR_NODES
    assert sizes["name_of"] <= ALWAYSINLINE_MAX_IR_NODES
    assert sizes["small"] <= ALWAYSINLINE_MAX_IR_NODES


def test_the_python_plane_puts_the_line_at_the_threshold():
    headers = _headers(_python_plane(PIN))
    assert "alwaysinline" not in headers["classify"]
    assert headers["classify"].startswith("define internal ")
    assert headers["name_of"].endswith(" alwaysinline")
    assert headers["small"].endswith(" alwaysinline")


@pytest.mark.parametrize("plane", ["selfhosted", "rust"])
def test_the_other_planes_agree_with_the_python_plane(plane):
    _ensure_binaries()
    if plane == "selfhosted":
        binary, cwd = SILUC1, REPO
    else:
        binary, cwd = SILU_CONV, os.path.dirname(PIN)
    r = subprocess.run([binary, PIN] if plane == "rust" else [binary],
                       input=open(PIN, "rb").read() if plane != "rust" else None,
                       capture_output=True, cwd=cwd, timeout=600)
    assert r.returncode == 0, (r.stdout + r.stderr).decode()[-800:]
    other = _headers(r.stdout.decode())
    expected = _headers(_python_plane(PIN))
    assert set(other) == set(expected) >= {"classify", "name_of", "small"}
    for name in expected:
        assert other[name] == expected[name], name
    assert "alwaysinline" not in other["classify"]
    assert other["small"].endswith(" alwaysinline")
