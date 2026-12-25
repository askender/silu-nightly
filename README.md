# Silu Programming Language

**English** | [简体中文](README_zh.md)

**A concise, self-hosted compiled language with Python syntax.** Silu
(斯路) accepts a documented Python-syntax subset and provides a reference
interpreter, a Z3-backed symbolic executor and prover, and an LLVM
native compiler.

## Performance

The v1.9.0 report (2026-10-25, Apple Silicon) covers 15 programs
(including a Json twin) and reports **15.6× CPython and 515× the
reference interpreter** in geometric mean. Against the hand-written
Rust twins, the same report is 0.9× overall — some programs faster,
some slower. Later toolchain changes are described in the
[benchmark report](docs/benchmarks.md), which includes the full table
and methodology.

## Why Silu

- **Native compilation** — Type annotations drive unboxed
  machine representations (`int`/`float`/`bool` scalars,
  `list[int]`/`list[float]` arrays, `dict[int, int]`/`dict[int, float]`
  hash maps, `str` as Rust-String-style owned buffers), and a
  conservative inference gives unannotated code the same treatment
  whenever it is provably safe. Python semantics are preserved
  everywhere the proof does not reach.
- **Proofs and counterexamples** — `silu prove` checks division by
  zero, index bounds and dictionary keys, using Z3 rather than input
  sampling. Loops have a finite verification bound; unproved
  obligations are reported rather than assumed safe.
- **One IR, many backends** — Every program lowers to a small
  tuple-based IR that can be interpreted, converted back to source,
  symbolically analyzed, or compiled to native code via LLVM.
- **Python-compatible subset** — Silu reuses Python's parser, so most
  simple Python programs run unchanged. `silu check program.py` runs a
  file under the reference interpreter and prints the reason when it is
  outside the subset; `silu check --build program.py` asks the compiler
  instead (it stops before clang). Every known difference from CPython
  is listed in [Python differences](docs/python_differences.md).
- **Beyond Silu source** — The same IR and symbolic-execution
  toolchain also accepts **C programs** (via pycparser), enabling
  path analysis and test-case generation for existing C code.

## Installation

### Prebuilt compiler (no Python required)

The self-hosted `siluc` toolchain ships as checksummed archives for
macOS (arm64, x86_64) and Linux (aarch64, x86_64). The example below
uses v1.27.0 on macOS arm64; see the
[Releases page](https://github.com/askender/silu-lang/releases) for the
current version and the other platforms:

```bash
curl -sSLO https://github.com/askender/silu-lang/releases/download/v1.27.0/siluc-1.27.0-macos-arm64.tar.gz
curl -sSLO https://github.com/askender/silu-lang/releases/download/v1.27.0/siluc-1.27.0-macos-arm64.tar.gz.sha256
shasum -a 256 -c siluc-1.27.0-macos-arm64.tar.gz.sha256  # Linux: sha256sum -c
tar -xzf siluc-1.27.0-macos-arm64.tar.gz
cd siluc-1.27.0-macos-arm64
./siluc program.si -o program
```

`clang` must be on PATH (Xcode Command Line Tools on macOS,
`apt install clang` on Debian/Ubuntu). `siluc` itself does not run
Python; keep `siluc` and `siluc1` in the same directory. The release
workflow builds these four archives only — Windows, bare-metal and
musl targets are not supported.

### From source (development)

Requires Python 3.11+.

```bash
# Using pip
pip install -e .

# Using uv (recommended for development)
uv sync && uv pip install -e .
```

Runtime dependencies: `llvmlite`, `pycparser`, `z3-solver`, `loguru`.
Building the native toolchain from source additionally needs `clang`.

## Quick Start

```bash
# Run a Silu program (interpretation)
silu hello.si

# Check if Python code is compatible with Silu
silu check program.py

# Interactive one-liner
silu interpret --source "print('Hello, World!')"
```

Hello world (`hello.si`):

```python
name = "Silu"
version = 1.0

print("Hello from", name, version)

def greet(person):
    return "Welcome to " + person + "!"

print(greet("Silu Programming"))
```

## Execution Modes

| Command | What it does |
|---|---|
| `silu program.si` | Interpret source directly |
| `silu check program.py` | Run a file under the reference interpreter and report why it is outside the subset; add `--build` to ask the compiler instead (exit status 1 when the file is rejected) |
| `silu ir program.si --output program.ir.json` | Generate IR (JSON or Python-literal format) |
| `silu exec program.ir.json` | Execute IR directly |
| `silu to-source program.ir.json` | Convert IR back to readable source |
| `silu symbolic program.si` | Symbolic execution analysis |
| `silu llvm program.ir.json --output program.ll` | Lower IR to LLVM IR |
| `silu build program.si -o program` | One-command native executable |
| `silu verify program.si` | Diff compiled output against the interpreter |
| `silu prove program.si` | Z3 panic-free proof: can any function abort (div/mod by zero, index, literal KeyError)? reachable aborts come with witness values |
| `silu bootstrap` | One-time build of the zero-Python toolchain (`siluc`, ~25s, incremental); prebuilt binaries also ship on GitHub Releases |

### The Self-Hosted Compiler (siluc)

The compiler itself is written in Silu and bootstraps: the pipeline
(`siluc1` = front end + converter compiled natively from Silu
source) rebuilds itself byte-identically — verified by a fixed-point
gate. A small C driver wraps it:

```bash
./siluc program.si -o program          # one command, zero Python (~0.13s,
                                       #  at parity with rustc on this hardware)
./siluc lib.si -o lib.o --object       # emit a linkable .o + a generated C header
```

`python tools/selfhost_build.py` builds/refreshes both binaries on
demand (source mtime). The driver manages a shared runtime-object
cache, so per-program compiles only pay for the user code.

### Symbolic Execution

```bash
silu symbolic symbolic_demo.si
```

For each function the executor reports every feasible path: its
conditions, return value, and concrete test inputs that reach it.
With Z3 installed, path constraints are solved exactly; without it,
the executor still runs with graceful degradation.

### Native Compilation

```bash
silu build program.si -o program   # one command: IR -> LLVM -> clang
./program
```

(the step-by-step pipeline - `silu ir`, `silu llvm`, `llc`, `clang` -
remains available for inspecting each stage)

Type annotations drive the native representation: annotated `int` /
`float` / `bool` scalars compile to unboxed machine values,
`list[int]` / `list[float]` to raw element arrays,
`dict[int, int]` / `dict[int, float]` to a machine-word hash dict
(open addressing with tombstones; `del d[k]` / `d.pop(k)` run
natively and a load-factor rehash compacts deleted entries) and
annotated `str` to Rust-String-style owned buffers (assignment
copies, append grows in place, overwrite frees the old buffer) — no
PyObject boxing on those paths. Unannotated scalars get the same
treatment when a conservative inference proves every assignment to a
name produces one same type, and a two-pass signature analysis
promotes whole functions: a parameter that is never rebound and
receives one raw type at every call site arrives unboxed, and a
return whose expressions all resolve to one raw type returns unboxed
(conflicts keep the dynamic ABI, so Python rebinding semantics are
preserved). Strings follow Python's code point semantics throughout —
`len`, `s[i]`, `s[a:b]` (stepped slices included), `sub in s` and
`for ch in s` all run natively and agree with CPython on multi-byte
text. `SILU_CHECKS=0` switches overflow and bounds panics to the
Rust release profile for the last few percent in indexed inner loops.

### Analyzing C Programs (experimental, untested)

`ir_generator_for_c.py` lowers C source to Silu-format IR through
pycparser, so that `silu symbolic` can walk its paths:

```bash
python ir_generator_for_c.py my_program.c     # writes my_program.c.ir.json
silu symbolic my_program.c.ir.json
```

This is research code from the embedded/automotive state-machine
experiments (the `car_*_core*.c` files in the repository root). It has
no tests and no gate, so expect gaps on real C.

## Language Features

- **Data types**: int, float, str (full code point semantics), bool, list, dict; `bytes` in the interpreters only (the compilers reject bytes literals)
- **Control flow**: if/elif/else, while, for (with `range()`), match/case (interpreters: full structural patterns; compiled: value/or/capture/wildcard/guard), enums (`class Color(Enum): RED = 1` - bare int discriminants, Rust-style)
- **Assignment**: simple, chained (`a = b = 1`), tuple unpacking (`for key, value in d.items()`), subscript delete (`del d[k]`)
- **Operators**: arithmetic/comparison/bitwise, membership `in` / `not in` (strings, lists, dicts), string indexing and slicing with steps
- **Functions**: user-defined functions, nested functions and lambdas that capture nothing (a nested function that reads a variable of its enclosing function, and a default parameter value, are refused by the compilers)
- **Classes**: every `class` is a record type with dataclass semantics (the Rust `struct` + `impl` analog) — annotated fields, positional/keyword construction with defaults, methods with `self`; compiles to a flat 8-byte-slot heap block with direct field-offset access (no vtable, no boxing)
- **Built-ins**: `print`, `type`, `isinstance`, type conversions, `len`, `ord`/`chr`, `input`, `read_file`/`read_stdin`, dict methods (`.keys()`, `.values()`, `.items()`, `.get()`, `.pop()`, `.setdefault()`, `.clear()`), list methods (`.append()`, `.pop()`, `.clear()`), string methods (`.split()`, `.strip()`, `.startswith()`, `.endswith()`, `.isdigit()`, `.isalpha()`, `.isspace()`)
- **Safety**: bounds/overflow/zero-division panics by default (Rust debug profile), optional release profile via `SILU_CHECKS=0`, plus memory protection against runaway sequence multiplication and oversized `range()`/`extend()` operations

See the [Language Features guide](docs/language_features.md) for the complete syntax reference.

## C Interop

Silu talks to C in both directions; static scalar signatures map
1:1 (`int`↔`int64_t`, `float`↔`double`, `bool`↔`bool`).

**Export Silu functions to C/Rust** — `@export` lifts a function to
external linkage; `--object` emits a linkable `.o` plus a generated
C header:

```python
@export
def fib(n: int) -> int:
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)
```

```bash
./siluc lib.si -o libfib.o --object   # produces libfib.o + libfib.o.h
clang -O2 host.c libfib.o -lm -o host   # C host: fib(24) -> 46368
```

A Rust host links the same object with `extern "C" { fn fib(...) }`.

**Call C from Silu** — declare libc/libm functions and call them;
argument kinds at each call site determine the C signature:

```python
from c import sqrt, floor, strlen

x: float = sqrt(2.0)      # 1.4142135623730951
print(strlen("hello"))    # 5
```

Dynamic values do not cross the boundary (compile-time rejection) —
extern is the static world's door. Full mapping table, PObj box
layout, and verified-matrix details: [docs/interop.md](docs/interop.md).

## Project Layout

```
silu/                    # The language implementation package
├── cli.py               # Unified command-line interface
├── interpreter.py       # AST interpreter (reference semantics)
├── ir_generator.py      # AST → Silu IR
├── ir_interpreter.py    # Direct IR execution
├── ir_to_source.py      # IR → source (round-trip)
├── symbolic_executor.py # Symbolic execution engine (+ silu/symbolic/)
├── typed_codegen.py     # Silu IR → LLVM IR (typed backend, main)
└── silu_ir_to_llvm.py   # Silu IR → LLVM IR (dynamic base runtime, opt-in)
selfhost/                # The compiler written in Silu: the front end, the C and
                         #   wasm backends, the flattened converter
reference/               # The Rust reference implementation (differential oracle)
                         #   and its reports
wasm/                    # The wasm backend's gates and the web playground build
tools/                   # Gates, probe battery, build and release scripts
tests/                   # 13,000+ tests plus self-hosting gates
benchmarks/              # 15-program suite vs CPython and Rust mirrors
docs/                    # Technical documentation
examples/                # Demo programs
ir_generator_for_c.py    # C → Silu IR (pycparser-based, experimental)
```

## Documentation

- [AI Development Plan](docs/plan.md) — long-term reasoning roadmap and benchmarks
- [CLI Usage Guide](docs/cli_usage.md) — complete command-line reference
- [Language Features](docs/language_features.md) — syntax and examples
- [Semantics Contract](docs/semantics.md) — where Silu matches Python and where it deliberately differs (i64, ownership, checks)
- [Python Differences](docs/python_differences.md) — every known divergence from CPython, with probe evidence and the interpreter-vs-compiler support matrix
- [IR Design](docs/simple_ir_design.md) — intermediate representation format
- [Symbolic Execution](docs/symbolic_execution.md) — program analysis capabilities
- [LLVM IR Generation](docs/llvm_ir_generation.md) — native compilation via LLVM
- [Interpreter Specification](docs/interpreter_spec.md) — core implementation details
- [Development Guide](docs/development.md) — setup, testing, and contributing
- [Repository & Release Topology](docs/distribution.md) — private source, public showcase, paused legacy remote, and binary promotion
- [C Interop & Self-Hosted Toolchain](docs/interop.md) — @export / from c import / siluc driver
- [Speed Benchmarks](docs/benchmarks.md) — the full 15-program table (run + compile), evolution timeline, methodology
- [Memory Management](docs/memory.md) — Rust-style ownership on typed paths, leak-by-design pyobj world, and why no borrow checker is needed

## Vision & AI Roadmap

Silu's long-term bet is that rigorous logical reasoning and learned
probabilistic reasoning belong in one language runtime. The concrete
foundation is already in place — a control-flow-graph IR, an SMT-backed
symbolic executor, and a native compiler whose output is trustworthy
enough to verify against the reference interpreter. On top of that the
roadmap layers probabilistic reasoning, self-correction, and
hypothesis-driven experimentation; see the
[AI Development Plan](docs/plan.md) for the staged milestones and how
each stage reuses the verification toolchain below it.

## Development

```bash
uv sync && uv pip install -e .  # Setup

make test    # Run all tests
make cov     # Tests with coverage
make fmt     # Format with ruff
```

Contributions are welcome! See the [Development Guide](docs/development.md).

## License

MIT License — see [LICENSE](LICENSE).
