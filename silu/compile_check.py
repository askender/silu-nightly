"""How far the compiler takes a source file, short of clang and of
running it.

`silu check` without `--build` runs a file under the reference
interpreter: it answers "does the interpreter take it", and it executes
the program to find out. A file can pass that and still be refused by
the compiler (a bytes literal did: `silu check` said ok, `silu build`
refused it). This module asks the compiler's question instead: the two
parse-time refusal tables, the IR and the typed converter run; nothing
is executed, clang is never called and no file is written.

One place for `silu check --build` and for the acceptance measurement
(tools/acceptance.py). It answers for the LLVM plane of `silu build`
only - the C backend and wasm have their own boundaries.
"""

import importlib.util
import json
import os
import sys
from dataclasses import dataclass, field
from typing import Optional

# in order; a verdict names the last one it reached
STAGES = ("read", "front end", "IR", "codegen")


@dataclass
class Verdict:
    """The outcome of `check_source`. `stage` is the last stage reached:
    the one that refused the file when `ok` is False."""

    stage: str
    ok: bool
    reason: str = ""
    llvm_ir: Optional[str] = field(default=None, repr=False)


def _expand(source: str, base_dir: str, compiler: bool = True):
    """The module tree of a source, imports expanded; raises the
    refusal when a parse-time table has one."""
    from silu.importer import expand_imports_tree

    return expand_imports_tree(source, base_dir, front_end=compiler)


def front_end(source: str, base_dir: str, compiler: bool = True):
    """The parse-time refusal tables, and nothing after them: None when
    the file passes, the reason when it does not. `compiler=False` runs
    the interpreter's table alone (what `silu check` asks without
    `--build`); `compiler=True` adds the table of what the compilers do
    not translate."""
    try:
        _expand(source, base_dir, compiler)
    except Exception as e:  # a refusal is an exception with a message
        return str(e)
    return None


def llvm_of_ir(ir_json: str) -> str:
    """The `.ll` that `silu build` would hand to clang (SILU_CODEGEN as
    in the build)."""
    if os.environ.get("SILU_CODEGEN", "typed") == "dynamic":
        from silu.silu_ir_to_llvm import SiluToLLVMConverter

        return SiluToLLVMConverter().convert(ir_json)
    from silu.typed_codegen import TypedCodegen

    return TypedCodegen().convert(ir_json)


def check_source(path: str) -> Verdict:
    """Take one file through read, front end, IR and codegen; stop at
    the first stage that refuses it."""
    stage = "read"
    try:
        with open(path, "r", encoding="utf-8") as handle:
            source = handle.read()
    except FileNotFoundError:
        return Verdict(stage, False, "file not found")
    except PermissionError:
        return Verdict(stage, False, "permission denied")
    except UnicodeDecodeError:
        return Verdict(stage, False, "file encoding error")
    except OSError as e:
        return Verdict(stage, False, str(e))
    if not source.strip():
        return Verdict(stage, False, "empty file")
    base_dir = os.path.dirname(os.path.abspath(path))

    stage = "front end"
    try:
        tree = _expand(source, base_dir)
    except Exception as e:
        return Verdict(stage, False, str(e))

    stage = "IR"
    try:
        from silu.ir_generator import SiluIRGenerator
        from silu.ir_utils import ir_to_json

        ir_json = ir_to_json(SiluIRGenerator().visit(tree))
    except Exception as e:
        return Verdict(stage, False, str(e))

    stage = "codegen"
    if importlib.util.find_spec("llvmlite") is None:
        return Verdict(stage, False, "llvmlite is not installed")
    try:
        return Verdict(stage, True, "", llvm_of_ir(ir_json))
    except Exception as e:
        return Verdict(stage, False, str(e))


def _main(argv) -> int:
    """`python -m silu.compile_check FILE`: the verdict as one JSON line,
    for a caller that wants the compiler's answer out of process - a crash
    or a hang in the converter must not take the caller with it
    (tools/acceptance.py measures a few hundred files that way)."""
    if len(argv) != 2:
        print("usage: python -m silu.compile_check FILE", file=sys.stderr)
        return 2
    # the planes recurse as deep as CPython's parser takes (silu.cli.main)
    own = sys.getrecursionlimit()
    sys.setrecursionlimit(max(own, 1_000_000))
    try:
        verdict = check_source(argv[1])
    finally:
        sys.setrecursionlimit(own)
    print(json.dumps({"stage": verdict.stage, "ok": verdict.ok,
                      "reason": verdict.reason}))
    return 0 if verdict.ok else 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
