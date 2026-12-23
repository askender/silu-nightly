# Rust Reference Implementation (snapshot)

An INDEPENDENT implementation of the Silu compiler front end (and later
the typed converter) in Rust, pinned to a fixed version of the
language's behavior. It exists to answer three questions with data:

1. **Differential oracle** - a fully independent parse->IR->emit chain
   (the four existing planes share one frontend; this one shares
   nothing). Any output divergence on the corpus is a bug on at least
   one side.
2. **Expressiveness calibration** - per-component line counts and
   verbosity hotspots in both directions (where Rust's enums/match win,
   where its ownership/error plumbing costs).
3. **Implicit-spec recovery** - re-implementation under a strict type
   system surfaces everything the current code relies on "dynamic
   behavior that happens to hold".

## Contract

- **Pinned version**: silu 1.27.0. The release re-pin is a formality for
  this oracle: 1.27.0's fixes sit outside its planes (`silu prove`,
  ir2c, the int-only VMs, the docs). Its corpus IR and .ll agree with
  the typed planes file for file (37/37, 36/36). Its runtime prefix is
  regenerated from the Python emitter (`tools/regen_rust_prefix.py`),
  so it carries every later change to the runtime and to the refusals
  it mirrors - the None literal as an operand and the `%` operator's
  panic text (2026-12-23), the null-box entry guards and print's `end=`
  literal (2026-12-24; the prefix is 577,604 B). The behavior set it implements is the
  1.26.0 one: (the kept-copy scan follows the values
  the program builds around the copy - derived values, tuple targets, a
  keeper's own structural change told apart from a change through its
  elements; the C backend's answer is a view only when it may be a
  container somebody else reaches; tuple tag split + str find/startswith start/end arguments across all four planes + Python's int()/float() string grammar: rawstr_parse_int / rawstr_parse_float) (the semantics round: containers that
  change under their own loop, comprehension scope, the borrowed entries
  of a str-valued dict; plus the memory-safety round of the same day -
  code point offsets read one byte past the buffer, `s = s + s` read
  freed memory, `find`/`index` answered byte offsets; re-pins before it
  were 1.24.0 the oracle shape round, 1.18.0 strbuf, and the original
  1.16.2 at commit 87df40f - the calibration report CALIBRATION.md
  documents that first pin). The Rust code implements THIS behavior, not
  whatever main does later. No tracking obligation: divergences from
  future Silu are expected and fine.
- **Corpus**: the 33-file parity corpus (25 benchmarks + calc,
  strbuf_probe, utf8_probe, float_edge, comp_unpack, ir_interp, silu_fe
  and the flat converter under selfhost/) for IR comparison; the same
  minus the flat converter for .ll comparison (python plane too slow on
  it). Every shape in the corpus has a Rust mirror; shapes outside it
  bail loudly, never approximated - which ones is measured and held as
  data under "Alphabet gaps" below.
  One known byte divergence outside the corpus: `print(s[i])` prints
  through `printf` here and through a boxed `pyobj_print` on the python
  planes.
- **Prefix snapshots**: `const_prefix.ll` / `tagged_prefix.ll` are
  verbatim copies of the runtime part of the .ll. Regenerate with
  `python3 tools/regen_rust_prefix.py` after any runtime emitter change
  (`--check` is a gate).
- **Comparison discipline**: IR JSON must be BYTE-identical; .ll must
  be byte-identical on the corpus (the existing gates already hold the
  two current planes to this bar - the Rust plane joins the same bar).
  A divergence is triaged to exactly one of: Rust bug / Silu bug /
  corpus program outside the pinned subset.
- **Fixed runtime prefix**: the ~350KB pyobj runtime in every emitted
  .ll is a strict prefix constant (the siluc driver already caches it
  as such). The Rust converter embeds it verbatim from
  `rt.ll` - the 4.8k-line runtime emitters are NOT reimplemented.

## Non-goals (deliberate)

- NOT the product compiler; NOT a bootstrap dependency.
- NOT kept in sync with Silu evolution.
- NOT shipped in any release artifact.

## What it does not do

- **It implements the shapes of its corpus, not the language.** What
  Silu compiles and this oracle refuses is the next section.
- **It does not reimplement the runtime.** The pyobj runtime of every
  `.ll` is the embedded `rt.ll` (see Contract), so the oracle can never
  disagree with the Python plane about a runtime behaviour - overflow
  checks, `repr`, the string and container internals are the same bytes
  by construction - and it cannot find a bug in them.
- **It does not run anything.** It answers with IR JSON and with `.ll`.
  Whether an accepted program's answer is right is the probe battery's
  question: its rust plane compiles the oracle's `.ll` with clang and
  holds the answer to CPython's (`tools/probe_battery.py -p rust`).
- **Its refusals are in its own words.** The front end prints
  `silu-fe error line N: ...` and exits 1; the converter prints
  `silu-conv: unsupported in R2 milestone: ...` and exits 3. Many
  converter messages name the construct only by its IR node in Rust's
  notation (`eval expr: List([Str("&"), ...`).
- **It has CPython's nesting limits (2026-12-23).** Brackets open at
  once stop at 200 (`too many nested parentheses`) and indentation at
  99 levels (`too many levels of indentation`) - CPython's words, on
  CPython's line. What nests with neither a bracket nor an indent
  (unary operators, `not`, conditional expressions, `elif` arms,
  lambda bodies) is counted in parser frames and stops at 12,000
  (`too deeply nested: ...`; a lambda body counts 24, so 500 nested
  lambdas). Before that it took anything and died with SIGABRT on a
  stack overflow (measured 2026-12-22 on macOS arm64: 3,000 nested
  parentheses, 5,000 nested `if`s, 12,000 terms of a chain killed
  it), and its passes copied the whole subtree below every node they
  read: a 10,000-arm `elif` chain reached 20 GB and was killed by the
  system. The parser now runs on a thread with a large stack and
  lists share their items, so it takes the same nesting as the
  self-hosted front end, in linear time (a 10,000-term chain in
  0.01 s). `tests/test_deep_nesting.py` requires each limit to hold
  exactly and nothing to die past them.
- **Known difference inside what it accepts:** `print(s[i])` (Contract).

## Alphabet gaps (measured 2026-12-22)

Both Silu compilers take each construct below and the oracle's
converter refuses it. The table is data: `tests/test_rust_oracle_gaps.py`
holds one program per row, requires it to compile with the shipped
compiler (`siluc1`) and to be refused by the oracle's converter in the
words of its row, and renders this table from its rows - the two cannot
drift apart. When the oracle learns a construct its row goes red there:
delete the row here and in the test.

| Silu compiles | the oracle's converter stops with |
|---|---|
| `pass` | `pass` |
| a keyword argument on a call | `keyword arguments on a call to 'g'` |
| `print(sep=...)` | `keyword arguments on a call to 'print'` |
| a tuple assignment | `tuple_assign` |
| a chained assignment `a = b = 1` | `multi_assign` |
| `raise` | `raise target` |
| `del xs[i]` | `delete` |
| a `for` over a `range` at module level | `range for target` |
| a `for` over a str at module level | `module-level str for target` |
| a conditional expression at module level | `main if_expr` |
| `range` with more than one argument | `range arity` |
| adding up the elements of an untyped list | `expr_i64 type` |
| a `match` capture pattern | `enum variant` |
| a local that may be read before it is bound | `a local of 'f' may be read before any statement that assigns it has run (x)` |
| a module variable read before its assignment | `a module variable may be read before any statement that assigns it has run (z)` |
| `**` | `pow exponent` |
| `-x` on an int name (a negative literal is taken) | `unary minus int` |
| float `//` and `%` | `float op` |
| the bitwise operators `&` `|` `^` | `eval expr: List([Str("&"), ...` |
| the shift operators `<<` `>>` | `eval expr: List([Str("<<"), ...` |
| a chained comparison | `eval expr: List([Str("chained_compare"), ...` |
| `is not` | `eval expr: List([Str("is not"), ...` |
| `is` between two names (`is None` is taken) | `eval expr: List([Str("is"), ...` |
| `<` on str | `cond types: List([Str("<"), ...` |
| `==` on dict | `cond types: List([Str("=="), ...` |
| a list slice | `eval expr: List([Str("slice"), ...` |
| a set literal | `eval expr: List([Str("set"), ...` |
| a dict comprehension | `eval expr: List([Str("dict_comp"), ...` |
| an f-string | `unknown function: fmt` |
| an int name as a condition | `i1 expr: List([Str("name"), Str("n")])` |
| a bool local | `auto decl type` |
| `s += t` on a str | `expr_i64 type` |
| `sum(...)` | `unknown function: sum` |
| `list(...)` | `unknown function: list` |
| `dict(...)` | `unknown function: dict` |
| a function bound to a name | `unknown name: sq` |
| printing a typed list | `print instance` |
| a typed list that is a local of a function | `local list literal elem` |
| a `for` over a typed dict | `for iter type in : ...` |
| a field read on an element of a typed list of records | `local list literal elem` |
| `xs.pop()` `insert` `clear` `reverse` | `method base type` |
| `xs.count(x)` | `method base in : List([Str("call"), ...` |
| the dict methods `get` `keys` `items` `values` `pop` `setdefault` `update` `clear` | `method base type` |
| `s.count(x)` `rfind` | `method base type` |
| `print(s.split())` | `print instance` |
| `s.split()[i]` | `subscript base` |
| a record passed to a function without an annotation | `attribute base p in f: ...` |
| a field store through a list element | `attribute assign class` |
| a record constructor with keyword arguments | `class default ctor: non-strbuf field` |

What the same probes found it taking (inside a function as well as at
module level unless said). This is what a few hundred probes met, not
a specification - the corpus is; where a program of yours is more
specific than a line here, expect the row above:

- int and float arithmetic and comparisons; `==` and `!=` on str and
  list; `in` and `not in`; a negative literal; `not`; conditional
  expressions inside a function; `is None`.
- builtins `len`, `str`, `int`, `float`, `repr`, `chr`, `ord`,
  `isinstance`, `file_exists`, `read_file`, `input`, and `enumerate`
  in a `for` with a pair of targets.
- str: literals, concatenation, repetition, indexing and slicing,
  `upper`, `lower`, `strip`, `join`, `replace`, `find`, `index`,
  `startswith`, `endswith`, `isdigit`, `isalpha`, `isspace`; `split`
  as long as its list is only asked for its length.
- list: literals, `append`, `index`, repetition, negative index,
  comprehensions with a filter; dict: literals with int or str keys,
  subscripting, `len`; loops over a list, a str or a dict.
- `for i in range(n)` inside a function, with one argument, `break`,
  `continue`, `while`,
  `if` / `elif` / `else`, `match` with literal patterns, nested calls,
  a nested `def` that captures nothing, `print(end=...)`, early
  `return`, recursion, `import`.
- parameters with or without annotations (`int`, `float`, `str`,
  `list[...]`, `dict[...]`, a record), a typed list or dict declared at
  module level, local annotations of a scalar, and record
  classes: annotated fields, the positional constructor, methods, an
  instance at module level, a field store on a name.

The battery records more than the table: every probe its rust plane
refuses is listed with the oracle's answer in
`tools/probe_battery_baseline.json` (the keys ending in `/rust` - 223
on 2026-12-22).

Not gaps of this oracle, so not in the table - Silu refuses them as
well, and the self-hosted front end refuses them where the oracle's
does, in the same words (the eighteen of them are held to that in
`tests/test_rust_oracle_gaps.py`; `tests/test_frontend_agreement.py`
holds the three front ends to one verdict on its own list): default
parameter values, `del`
of a name, `else` on a loop, inheritance, decorators other than
`@export`, a `def` inside a control-flow statement at module level, a
class inside a function, a nested function that captures, `try`,
`async`, `yield`, `global`, `with`, generator expressions, f-string
format specs, a program that calls a `fmt` of its own (the name
f-strings are compiled to). Neither are the constructs no Silu compiler takes, which
the oracle refuses as well - as `unknown function: ...` for calls of
`bool`, `any`, `all`, `zip`, `sorted`, `min`, `max`, `abs`, `type`,
`round`, `hex`, and as a method it has no arm for: `sort`, `extend`,
`remove`, `zfill`, `expandtabs`, `removeprefix`, `removesuffix`;
`assert` and the dynamic layer (`json_*`) too.

## Layout

- `diff_harness.py` - plane-vs-plane differential runner. Planes are
  commands; the harness predates the Rust code and self-validates by
  comparing the two existing planes (which must be byte-identical -
  the same bar the CI gates enforce).
- `rust/` - the Rust implementation (from R1 onward).

## Stages

- R0 (this): contract + harness, self-validated on existing planes.
- R1: Rust front end; IR byte-parity on the 19-file corpus.
- R2: Rust typed converter + embedded runtime prefix; .ll byte-parity.
- R3: calibration report (line counts per component, verbosity
  hotspots, found-bug list, language-design recommendations).

## R2 groundwork (verified anatomy of the pinned build)

The full .ll layout, confirmed constant-across-corpus by cross-file
common-prefix extraction:

    [ const 368,822 bytes: module header + 27 extern declares +
      __silu_line + ALL runtime functions and runtime string globals ]
    [ variable: user function defines, main, user string globals ]

- `rust/const_prefix.ll` is the constant (regenerate for a new pin by
  compiling two different corpus files and taking the common prefix).
- Since silu 1.17.0 (proposal P6) string globals are CONTENT-NAMED:
  `str.<escaped bytes>` (safe set letters/digits/dot; every other
  UTF-8 byte as `_xx` lowercase hex) and INTERNED (P2): one
  definition per content, reuse on every later mention. The old `str_N` sequential numbering and the whole
  "global slot model" (STR_BASE=297, TAGGED_SLOTS=15, function/method/
  capture counting) are RETIRED - the prefix must be regenerated on
  the text-layer plane (`SILU_LLVM_IR=text`), which is what the
  self-hosted converter matches.
- Also 1.17.0 (P5): `True`/`False` are two immortal singleton boxes
  `@silu_true`/`@silu_false` (constant globals, tag 3, private
  payload); `create_bool` is a bare `select` over them (no malloc) and
  `x is True/False` compiles to ONE pointer compare. RUNTIME
  CONTRACT: any future recursive pyobj release MUST exempt tag-3
  boxes from free - they are shared immortals. Nothing else may
  construct a tag-3 box (audited at P5 landing).
- Naming rules that byte-parity depends on (llvmlite_text layer):
  per-function NameScope; unnamed values dedupe as ".N"; block names
  dedupe with ".N" suffix on repeat within the function; empty-name
  registrations still consume a ".N" slot (a function with no args
  still burns 3 slots before its first visible value); instruction
  formatting keeps llvmlite's trailing separator spaces, rstripped
  only at line end.
- Promoted static functions compile `internal ... alwaysinline` with
  raw-ABI params (fib: `define internal i64 @"fib"(i64 %".1")`).

## R2 spec extraction: function prologue rules (empirically pinned)

Probed with minimal programs (f/g/h/k, 0-3 params), byte-exact rules
for the promoted-static function prologue:

- scope prelude consumes exactly `2N + 2` unnamed slots for N params
  (N arg names + 1 return slot + N+1 phantom registrations with no
  printed value); the first body value is therefore `.{2N+3}`.
  - 0 params -> first value %".3"; 1 -> %".5"; 2 -> %".7"; 3 -> %".8"+
- param allocas are emitted in REVERSE declaration order (k(a,b,c)
  declares %"c", %"b", %"a"), param stores in FORWARD order.
- promoted static signature: `define internal <ret> @"name"(<ty>
  %".k", ...) alwaysinline`; raw-ABI params by annotation.
- line-marker stores (`store i64 L, i64* @"__silu_line"`) precede
  each statement group; panic pairs append `.N` suffixes on repeat
  within the function (panic_bad, panic_bad.1, ...).

## R2 spec: THE slot mechanism (authoritative, supersedes the formula)

llvmlite_text._mk_instr registers a scope name for EVERY instruction,
including void/terminator ones (store, br, cbr, ret, void call,
unreachable): they consume a ".N" slot but never print it. Block
appends register their (named) label and consume nothing unnamed.

This decomposes every observed gap exactly (fib trace): cbr=.17,
call-void-silu_panic=.19, unreachable=.20; and the prologue formula
2N+2 = N arg names + 1 return slot + N param stores + 1 first
line-marker store. main's two leading line stores explain its
first value .4. Implementation rule for the Rust text layer: give
every instruction an anonymous registration, print only non-void
results; the .N allocation then matches by construction.

## R2 spec: arith-grade constructs (differential findings, code pending)

Probed against siluc1 on benchmarks/arith.si; the Rust converter
reached 508 bytes byte-identical before the block-model refactor:

- MODULE BINDINGS CONSUME STRING SLOTS: every module-level func_def /
  ann_assign consumes exactly one str-counter slot before user strings
  start (base 297 + count: bare print=297, fib(+1 def)=298,
  arith(+2 ann_assign)=299). Mechanism undocumented; rule empirical.
- PANIC-OK CONTINUATION: inside a while body, the FIRST checked op's
  cbr ends the while_body block; while_end is emitted IMMEDIATELY
  after it (block list = creation order), and ALL subsequent body
  statements plus the back edge live in the deferred panic_ok.<n>
  blocks at the end of the function. A line-vector model cannot express
  this - the converter needs a real block list with builder positioning.
- MODULE GLOBALS: emitted at the START of the tail globals block
  (`@"total" = global i64 0`) before all str_N entries.
- PYTHON % AND //: srem/sdiv + sign fixup (icmp ne/xor/and/select/add,
  constants inlined); each division carries an icmp-eq-zero check
  against the (possibly constant) divisor BEFORE the panic pair.
- aug_assign on a module global: load, checked op, store - the checked
  pair is the generic one; the % fixup result feeds it as rhs.
