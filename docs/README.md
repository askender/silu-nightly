# Silu Documentation

The documentation of the Silu programming language, by what you want
to know. Several files are dated snapshots (a plan, an RFC, a report);
the date in each title says when it was written. The file kept current
for what the language accepts is the
[Python differences](python_differences.md) list.

## Using Silu

- **[Python differences](python_differences.md)** — the user-facing
  source of truth: what each execution plane (reference interpreter,
  the two LLVM compilers, the C backend, wasm) accepts, refuses or
  answers differently from CPython. Start here when a program does not
  compile.
- **[Language Features](language_features.md)** — syntax and examples.
- **[CLI Usage Guide](cli_usage.md)** — every command of `silu`.
- **[Semantics Contract](semantics.md)** — where Silu matches Python
  and where it deliberately differs (i64, ownership, checks).
- **[Memory Management](memory.md)** — ownership on the typed paths and
  the leak-by-design dynamic world (2026-10-25).
- **[C Interop & the Self-Hosted Toolchain](interop.md)** — `@export`,
  `from c import`, the `siluc` driver.
- **[Repository and Release Topology](distribution.md)** — which
  repository is canonical, how a release is promoted.

Examples live in [`examples/`](../examples/) (`hello.si`,
`multiple_assignment.si`, `condition_simplification_demo.si`) and
[`benchmarks/`](../benchmarks/); larger programs written in Silu are in
[`selfhost/`](../selfhost/).

## Inside the compiler

- **[Simple IR Design](simple_ir_design.md)** — the tuple-based IR.
- **[IR to Source Conversion](ir_to_source.md)** — round-tripping IR.
- **[LLVM IR Generation](llvm_ir_generation.md)** — IR to native code.
- **[Interpreter Specification](interpreter_spec.md)** — the reference
  interpreter.
- **[Interpreter vs Compiled](interp_vs_comp.md)** — the execution
  planes side by side.
- **[Class Design](class_design.md)** — classes as record types.
- **[Self-hosting](selfhosting.md)** — the milestones that brought the
  compiler into Silu; the generated converter and the dialect it is
  lowered from are described in `reference/CONVENTIONS.md` (C02, P16).

## Verification

- **[Symbolic Execution](symbolic_execution.md)** — paths, conditions
  and test inputs.
- **[Symbolic Execution Roadmap](symbolic_roadmap.md)** — what
  `silu prove` checks and how it reports.

## Plans, proposals and reports

- **[Speed Benchmarks](benchmarks.md)** — the measured table against
  CPython and Rust (2026-10-25, with later notes).
- **[WASM Plan](wasm_plan.md)** and **[WASM TODO](wasm_todo.md)** — the
  wasm backend's design and a progress snapshot of 2026-11-14.
- **[strbuf RFC](strbuf_rfc.md)** and **[Sum Types RFC](rfc_sum_types.md)**
  — two language decisions.
- **[Feature Acceptance Checklist](feature_coverage.md)** — a focused
  historical checklist, not a support matrix.
- **[AI Development Plan](plan.md)** — the long-term vision, written
  at v0.7.0.
- **[Development Guide](development.md)** — setup, testing and the
  gates a change has to pass.
- **[History](history/)** — snapshots kept for the record.

## Getting help

- `silu --help`, or `silu <command> --help` for one command.
- `silu check file.py` says why the interpreter refuses a file;
  `silu check --build file.py` says why the compiler does.
- The tests under `../tests/` double as usage examples.
