# Changelog

All notable changes, organized by version tag.

## v1.x — Self-Hosting Campaign (2026-10-16 → present)

### v1.27.0 (2026-12-18)
The release that ships the night rounds 12-26 on top of v1.26.0: the
C backend gains tuple assignment, chained assignment, `del`,
comprehension tuple targets and `.items()`; unpacking follows CPython
across the typed planes; an imported module's name belongs only to the
files that import it; the int-only VMs and tree interpreter answer
CPython inside the int subset and refuse outside it; bytes literals
are refused at compile time instead of silently becoming strings;
method values of another instance are refused instead of segfaulting;
the IR interpreter stops guessing string literals, fails annotation
conversions loudly, and refuses a bad printf format. Support-boundary
docs now have one entry point (`docs/python_differences.md`), and
STATUS records the product position, dependency boundary, and plan.
The detailed nightly entries follow under the v1.26.0 heading, where
they were recorded while the tag was the latest release.

`silu prove` no longer treats an undecided contract call site as proved.
`_check_call_sites` reported a violation only when the solver answered
`sat`; an `unknown` result (timeout, incomplete theory) fell through and
left the whole verdict green, so a caller whose `require()` could not be
shown to hold looked verified. It now reports
`unknown (solver could not decide contract for <callee>() at line N)`
and fails the proof, matching the arithmetic/index obligations already
handled this way in the same file. A regression forces `z3.unknown` and
asserts the failure (25 proof tests pass). The support-boundary docs now
name one entry point (`docs/python_differences.md`), the obsolete
limitations list is gone, and `reference/STATUS.md` records the product
position, dependency boundary, and the P0/P1/P2 plan (including the
strict-static-mode evaluation).

### v1.26.0 (2026-12-12)
the IR interpreter's `printf` refuses a bad format instead of printing
its arguments. `_builtin_printf` caught the TypeError/ValueError from
`format_str % args` and printed the format string and the arguments
joined by spaces: a hand-written `printf("%d\n", "abc")` answered
`%d\n abc`, a different program that nothing could tell from the
requested output. The fallback is gone - the format decides, and an
incompatible argument is the loud TypeError it always was for `%`
(verified through `silu exec`: `%d format: a real number is required,
not str`). The legacy numeric-string coercion stays and is pinned (a
bare `"42"` feeds `%d`). `tests/test_ir_interpreter.py` has two new
tests (good format prints, bad format raises with no output); 64 tests
pass and the planes stay byte-identical (probe battery 477 probes x 6
planes, 0 findings).
the IR interpreter no longer guesses a string literal for an unbound
bare identifier. A leaf string in hand-written IR used to be read as a
variable and, when that read raised NameError, fall back to
`_looks_like_string_literal` - a single uppercase letter, a
capitalized word, or one of a hard-coded list (`key`, `value`, `name`,
...) - and answer the name itself. A typo'd variable was therefore
silently a string (`("assign", "x", "Value", None)` bound `"Value"`).
The generator always wraps literals as `("const", ...)`; the guess
existed for old hand-written IR. Instrumenting the hook showed the only
dependent test was `test_dictionary_operations` (4 hits), which now
writes `("const", "key")` pairs. The fallback is gone: an unbound bare
identifier is `NameError: Name 'Value' is not defined`. One pin covers
the loud failure; the batch of 17 IR-interpreter test files is 415
passed, and the planes stay byte-identical (probe battery 477 probes x
6 planes, 0 findings).
a lambda called immediately is refused with a message about the
program, not about its IR. `print((lambda x: x + 1)(2))` at module level
and `return (lambda x: x + 1)(2)` inside a function (where the hoist
pass names the lambda) used to fail with the whole IR node -
`call to unknown function '['lambda', ['x'], ['+', ...]]'` and
`'['funcref', 'g__L1']'` - a vocabulary the user never wrote. Both
compiled planes now name the shape: a module-level lambda, or an
immediate lambda call whose hoisted target has to be assigned to a name
first. The name-based refusal (`call to unknown function 'g'`) is
unchanged: a name node still falls through to `_call_named`. Nothing
moved across the accept/refuse boundary - the same programs were
refused before and after. Two pins in
`tests/test_semantics_vs_cpython.py`; 1,846 related tests pass and the
planes stay byte-identical (probe battery 477 probes x 6 planes, 0
findings).
the IR interpreter keeps the legacy bare-annotation conversion contract.
Round 21 made every annotated conversion strict, but hand-written IR
spells the annotation as a bare string and has an older contract:
numbers stringify (`x = 42` under `"str"` answers `"42"`) and a failed
conversion keeps the original value. Three tests in
`tests/test_type_annotations_ir.py` (and CI shard 2) caught the
regression. The conversion arms now split on the annotation shape:
generated name-node annotations get the strict failure behavior, while
a bare-string annotation keeps the legacy behavior. 91 related tests
and 472 ASan/structural tests pass, and the full per-file suite is
145 files / 0 red.
a bare annotated declaration no longer binds None in the IR
interpreter. `x: int` followed by `print(x)` used to print None there,
while CPython and the AST reference interpreter raise NameError. The
absent value node is now handled in `_execute_ann_assign`, before the
legacy C-style defaults can run; an explicit `x: int = None` still
binds None. Two pins cover the two forms. This is the declaration half
of the annotation fix: generated name-node annotations must not turn a
name with no value into a value.
the IR interpreter no longer keeps the original value when an annotated
assignment cannot convert it. Generated IR wraps an annotation in a
name node, but the assignment conversion arms compared bare strings;
`x: int = "abc"` therefore bound and printed `abc`, and a failed int,
float or str conversion could silently do the same. The assignment now
extracts the annotation's base name, preserves the existing bool
truthiness rule, and raises TypeError on a failed conversion (including
float -> int), matching the typed contract instead of leaving a value
of the wrong kind. Six pins cover the loud failure, the absence of a
partial binding, successful conversions and bool; 74 related tests and
472 ASan/structural tests pass, and the four compiled planes remain
byte-identical.
a method taken as a value of another instance is refused at compile
time instead of crashing. `f = c.twice; f(2)` segfaulted on both
compiled planes (the interpreter answers 4): the funcref box binds the
CURRENT `self`, so another instance's method rode a null self, and a
method whose signature is not all-boxed (an int answer, say) is not in
the funcref table at all - it was boxed as its address and the call
read that as a cell pointer. `self.<method>` with a dynamic signature
still works end to end (that is how the converter's own callbacks are
passed); everything else is now
`NotImplementedError("a method value of another instance is outside
the compiled Silu subset (only self.<method> can be taken as a
value)")` or the matching "signature is not all-boxed" refusal. Two
new MUST_REJECT pins on both planes (540 passed); the ASan reacher
program for the shape and its strict xfail are gone (a refusal never
builds).
a hygiene round: no silent gaps in the dynamic IR-to-LLVM converter,
and no dead code in either converter. `silu/silu_ir_to_llvm.py`'s
`_convert_node` now raises `NotImplementedError("unsupported IR node:
<op>")` for an op it does not translate (previously it returned None
and the statement disappeared: an unknown statement left a main that
was a bare `ret i32 0`). Its `subscript` and `subscript_assign` arms
no longer skip a store when an operand is not handled, and a
subscript assignment yields its stored value - a missing operand is a
named error, never an absent store. A `_fields` exception swallowed
into an empty answer in the IR interpreter is gone too. Two
unreachable or duplicated blocks in `typed_codegen.py` and
`nested_hoist.py` are deleted, and the converter's header no longer
says every annotated container is a PyObject. Three regression pins in
test_silu_ir_to_llvm.py (51 passed); the nested-def tests and the IR
interpreter checks pass; the full plane gates and ASan reachers follow.
bytes: the typed planes refuse bytes literals at compile time rather
than treating them as strings. On pybuild and siluc1 `b"hi"` printed
hi, `b"ab"[0] == 97` answered False (bytes landed in create_str). The
literal is now refused by name, `bytes literals are outside the
compiled Silu subset (the interpreters run them)`, matching the Rust
oracle's bail. The interpreter still runs bytes like CPython, and the
C backend prints a bytes literal's repr and rejects the operations it
does not implement by name. The compiler's one byte use
(_create_char_idxerr_global's `bytearray(b"...\0")`) is now the
existing _panic_string helper for the same C-string global, with no
change of the emitted declaration. Pins: three MUST_REJECT programs
against all compiled planes (a printed literal, a literal subscripted
and measured, a literal inside a set), and the semantic gate counts
536 passed.
unpacking: CPython's words when the counts do not match. The typed
planes said "ValueError: unpacking mismatch" and the C backend
"ValueError: not enough/too many values to unpack"; CPython says
"ValueError: not enough values to unpack (expected N, got M)" and
"ValueError: too many values to unpack (expected N)" - and the counts
are what makes the message useful. Both compilers, the C backend and
the interpreters now say CPython's, with both counts wherever the
lengths are known, from a new runtime helper, silu_unpack_mismatch
(prefix snapshot 569,833 -> 571,370 B). The Rust oracle mirrors the
two lowering sites that share its gate. The C backend's statically
known mismatched literal is refused in CPython's words too. Pins: six
programs with their exact messages in
tests/test_semantics_vs_cpython.py, a reacher for the new helper, and
the C backend's static needle reworded.
irvm planes: the operand for `and` / `or`, and no silent answer
outside the int subset. The three int-only planes - tools/irvm (the
Rust bytecode VM), selfhost/ir_vm.si (its Silu twin, the same bytes)
and selfhost/ir_interp.si (the tree interpreter) - answer what CPython
answers on the int subset and fail loudly outside it.

`and` / `or` answer the operand. Every plane answered 0/1 (`x = 1 and
2` gave 1), the two VMs popped the operand twice (`print(1, 0 or 2)`
bailed "stack underflow at print"), and the tree interpreter looked at
the first two operands of a chain in a condition: `if 1 and 1 and 0`
was true and `while 1 and 1 and 0` never ended. The VMs keep the
operand under its test with a new OP_DUP.

Where the Rust VM had no answer it gave one silently: a str const read
as 0 (`print("hi")` printed 0), a float const cut (`7.5` -> 7), an int
past 2**53 rounded through an f64, arithmetic past i64 wrapped,
`2 ** -1` gave 0, a program's main() was compiled and never called,
every pop of an empty stack gave 0, `-7 // 3` and `-7 % 3` were C's
(-2 and -1 where CPython says -3 and 2), too many arguments were
dropped and too few read as 0, and a variable read before its first
assignment was 0. All loud now, in CPython's words where it has them.

The tree interpreter read a name nothing bound as 0, took too many
arguments, crashed on too few, answered 0 for a function that ended
without a return, lost the output of a call in print's own argument
(`print(g(3))` with g printing dropped the 3), and could neither parse
nor print i64's minimum.

In the twin a print statement's extra OP_POP and OP_PRINT leaving its
values on the stack cancelled each other, an unknown function index
called function 0, and bad JSON crashed it. Both VMs kept every call's
frame slots until the program ended.

tests/test_irvm.py is the gate: CPython runs each program (a bool
prints as 0/1 on these planes - the one deviation), and the two VMs
must compile to one byte stream. Probes andor, int_edges and
print_order join the directory; pow.si loses `2 ** -1` (a loud failure
now); the two shell gates take every probe in the directory.
imports: a module's name belongs to the files that import it. The
inliner rewrites `a.X` to `X` where `a` is the module; the alias table
it rewrote with was the whole program's, so a module one file imported
was a name in every other file too. With `import d` inside a.si the
main file's `print(d.v)` printed the module's 1 where CPython raises
`NameError: name 'd' is not defined` - the same for `import d as n` and
`from d import v` of another file, which bind `n` and `v`, not the
module's name - and a file's statements were rewritten against an alias
of a file that imported it. Each file is now rewritten against the
names its own import statements bind (`import a` binds `a`, `import a
as f` binds `f` alone, a from-import binds no module name; an import
nested in a function hoists, so its name counts for the file it is
written in). Python, self-hosted and Rust front ends alike. In the
other files `d.X` is an attribute read on a name nothing binds: the
typed planes refuse the program, the interpreter raises, the Rust
oracle converter and the C backend refuse the read on their own terms.
Pins: three front ends, one IR, and the planes against CPython for
nine programs (four raised NameError that the python plane answered
before); a matrix of 420 import programs run through the old and the
new importer, cell by cell: 0 regressions, 138 cells that printed
where CPython raises.
tuple unpacking: a tuple assignment, a for-loop tuple target and a
comprehension's tuple target unpack what CPython unpacks on the typed
planes. The three lowered the value with `pyobj_len` / `pyobj_len_raw`
and subscripted it with ints: a scalar answered null (`a, b = 5` was a
segfault, `a, b = None` a trap; a loop element answered "object of type
'int' has no len()"), a dict answered `KeyError: key not found` where
CPython yields its keys, and "hé" counted 3 bytes for 2 characters. All
three now go through a new runtime entry, `pyobj_unpack_keys`: the
element list of the generic iteration behind a gate in CPython's words,
`TypeError: cannot unpack non-iterable int object` (the iteration entry
keeps "'int' object is not iterable"; a None met at run time is the same
TypeError with `NoneType`, the None literal is refused at compile
time). The Rust oracle lowers the two loop sites itself and mirrors the
call.
The kind walk let a float, int or str slot stand through a tuple or a
chained assignment: `p = 0.5; p, q = 3, 4` answered 7.0 where CPython
says 7, and an int or str slot refused the value a dynamic unpack
really held (a TypeError on a valid program). The element's kind now
merges with the name's other assignments - two kinds make it dynamic; a
name only the unpack binds stays as it was.
The reference interpreters (AST and IR) refused every str and dict
element of `for a, b in ...` ("Cannot unpack non-sequence str"), raised
ValueError where CPython raises TypeError, said "too many values" for
too few, and "cannot unpack non-sequence int" for `a, b = 5`. Each
element is now unpacked by the tuple-assignment routine of the same
interpreter, in CPython's words. `tests/test_tuple_unpacking.py` held
the interpreter's own words; its four expectations now hold CPython's.
ir2c reads a for-loop tuple target's element without a tag check, so a
None or a scalar element answered a ValueError where CPython raises
TypeError; the tuple assignment's tag check stands in front of the
count now.
Pins: 13 programs against CPython, 6 loud failures with CPython's
text, 1 compile-time refusal, 2 more for ir2c, and a reacher that runs
the new entry under ASan.
ir2c: tuple assignment, chained assignment and `del` are compiled (all
three were refused by name), and a comprehension's target may be a
tuple (`[a + b for a, b in pairs]`, `[k for k, v in d.items()]`).
`a, b = v` evaluates the right side once (a literal's elements left to
right), then binds the names; a list checks its length, a str its
codepoints, a dynamic value is tag-checked (a non-iterable is CPython's
TypeError, a str box unpacks by codepoint), and a statically known
mismatch is refused (the typed planes refuse it too). `a = b = v`
evaluates the value once, then the targets left to right (a target's
base and key at its turn; a tuple target in the chain unpacks the same
value); an attribute target is refused, as the typed planes do.
`del xs[i]` / `del d[k]` evaluate the container then the index; negative
list indices, IndexError/KeyError, dynamic lists through `p_del` (a
tuple or str is CPython's TypeError), a str element's payload dropped.
The flow analysis and `collect_assigned_names` know all three
statements, so a conditionally unpacked name still raises
UnboundLocalError (`cannot access local variable 'a' ...`), never
garbage. A comprehension tuple target binds each name to its own loop
variable (shadowed, typed per name): pairs from `.items()` (key then
value), a dynamic sequence of pairs/lists (a str element unpacks by
codepoint), dict values that are tuples; a tuple target over a typed
int list is refused. `selfhost/ir2c.si` +~330 lines;
`tests/test_ir2c_semantics.py` gains 21 programs and a refusal test
(143 in the file); the probe battery drops 19 now-accepted ir2c cells
(18 MATCH, 1 PANIC as the .ll planes).
ir2c: a typed list slice and a list/dict comprehension are compiled now
(both were refused by name). A slice of a `list[int]`/`list[str]`/... is
a new list with CPython's bounds (negative indices, out-of-range bounds,
a step; `list_slice_raw`/`list_slice_str`; a str element is copied into
the result, every other kind rides its 8-byte slot). The operands of a
slice are evaluated once, left to right: C fixes no order between a
call's arguments, so when more than one of base/lo/hi/step does work
they are named first in a statement expression. That fixed a
pre-existing bug - a str slice with the default hi bound read
`base->cp` a second time, so `s()[lo():]` printed `s()`'s work twice.
A comprehension - `[elt for t in iter if c...]`, `{k: v for t in
iter if c...}` - becomes one statement expression: the iterable is
evaluated once in the enclosing scope (before the target is bound), the
target is a loop variable that shadows any function local of the same
name (CPython scopes it to the comprehension; a str target owns its
copy), the conditions run in order, then the element (or the key and
then the value) exactly once. Iterables: `range` (the same
overflow-safe step as a range loop), typed lists, str (codepoint
snapshots), dynamic lists, dicts (plain / `.keys()` / `.values()`:
insertion order with the eventual-modification RuntimeError). The
result is a typed list of the element kind - or a dynamic list of boxes
for a nested container, a tuple or None; a dict comprehension picks the
key kind (int/str) and the value kind (a typed slot, or a box). Still
refused, consistently with the compiled `.ll` planes (which have no
lowering for them either): set comprehensions (ir2c has no set type at
all), tuple targets and `.items()` in a comprehension, `list.sort()` /
`sorted()`, `dict.update()` and slice assignment. `selfhost/ir2c.si`
+379 lines; `tests/test_ir2c_semantics.py` gains 19 programs and a
refusal test (119 in the file); the probe battery drops 11 now-accepted
ir2c cells (all MATCH) and regenerates its message texts.
Build metadata: the package version has one source. `silu/__init__.py`
spells `__version__`; `pyproject.toml` reads it through
`[tool.setuptools.dynamic]` and `setup.py` reads the same literal. The
`[project]` table had kept `version = "1.19.0"` four minor releases
behind the tag, and `pip install -e .` built a `pysilu-1.19.0` wheel
while the tag, `setup.py` and the docs said 1.26.0; the wheel now
builds `pysilu-1.26.0`. `tests/test_packaging_version.py` fails if a
second literal appears or the docs' pinned version drifts. The two
stale STATUS §四 entries (the six parallel sub-agents' coordination
record and the 2026-12-05 ir2c clues) are closed with probe evidence:
the ir2c clues answer `2`/`2` on the typed, ir2c and wasm planes now,
and the sub-agents' work was landed by the 12-06/12-07 entries.
ir2c: a function's answer is boxed as a VIEW only when every answer may
be a container somebody else reaches; a function that answers a
container it builds itself answers a COPY. The decision (`fn_reasons`)
read the whole body: a function that merely READ a list parameter and
answered a list of its own was one whose answer was boxed as a view -
and the view of a `list[int]` then could take no other element kind. A
caller appending a str to the answer (`def first(xs: list[int]) ->
list[int]: ys: list[int] = []; ys.append(xs[0]); return ys`, then
`b = first(a); b.append("x")`) answered `TypeError: an int is required,
got str` where CPython runs and prints the list. The analysis now reads
the RETURN statements: what each answers, through the names bound to a
parameter's object, a module container, a field, an element or another
call's answer (a flow-insensitive fixed point, `held_value` /
`held_bind` / `held_stmts`); an answer the function builds itself makes
the call's answer a copy. `find_unfresh_functions()` moved after
`summarize_params()` - the parameter kinds decide (`selfhost/ir2c.si`,
+201/−5; seven programs in `tests/test_ir2c_semantics.py`: the old
backend answers a wrong `TypeError` on each, the new one CPython's
output). A function whose answers MIX a container it builds itself with
one the caller may reach another way keeps the VIEW: the shared branch
keeps the caller's identity (`b = f(a, 1); b.append(3)` changes `a`),
and the fresh branch then takes no other element kind - appending a str
is a loud `TypeError`, never a silent wrong answer (a copy would leave
the shared list unchanged, which is silent). The self-hosted front end
(`fe_flush_text`) answers exactly so.

Oracle: the kept-copy scan follows the copy a call answered through the
values the program builds around it, and tells the keeper's own
structural change from a change through its elements. `x = [get()] + []`,
`x = [get()] * 2`, `x = y`, `x = y[0]`, `x = [y][0]`, `x = [v for v in
y][0]`, `x = [y][0:]` all keep the copy: the records of the names the
value reads become the new name's (`kept_follow`/`kept_follow_at` -
the name IS the copy when the value is the name the copy is bound to or
an element of a container that keeps it), a comprehension's result
keeps what its literal iterable or its iterable name keeps, and the
elements a name holds are followed into stores and mutator arguments.
`x.append(7)` beside a keeper adds an element and changes no copy;
`x[0].append(7)` - a change THROUGH an element path - does
(`kept_mutate(root, through)`).

A 2,137-probe family set (s/g/e/l/h/o/p/q/p2/k/tt/t2/t3/t4/el/em/en,
CPython deciding) had 77 cells the old oracle answered off the stale
copy; every one is refused now, and each of the 92 cells it still
accepts was compiled and answers as CPython does. Five cells the saved
build accepted silently are refused too: `x = [[get()], []][0]` and
`x = [[get()] for _ in [1]][0]` - a constant index into a container
expression, decided element by element (`kept_follow_subscript`: the
holder of an ELEMENT is the copy itself, a store through it changes it,
while a slice's holder only keeps the elements) - and `k2.append([get()])`,
an answer a mutator stores inside a literal, which the call arm now
registers (`reference/rust/src/bin/silu-conv.rs`;
the oracle pins of `tests/test_wave11_answer_call.py`).

Converter: a copy a call answered is followed through the values the
program builds around it, and the change of a KEEPER is told apart from
a change of what it keeps.

The answer check followed the copy only by the name that held the
answer, or by the container literal that kept it. Every other value
built around it was outside the check - a concatenation
(`x = [get()] + []`), a repetition (`x = [get()] * 2`), an element
(`x = y[0]`, `x = [y][0]`), a slice (`x = y[0:]`), an alias (`x = y`),
a comprehension over a keeper (`x = [v for v in y]`), a tuple target
over a derived value (`r, z = get() if c else (None, 0)`) - and the
compiled program answered the stale object where CPython's two names
are one: on the probe families the round wrote for these shapes
(tt/el/em/en, 417 probes, CPython deciding) 185 cells answered the
stale value on main, e.g. `x = [get()];
x[0].append(7); print(len(a))` answers 1 where CPython answers 2 - and
all of them are refused or matching now (`silu/typed_codegen.py`;
tests in `tests/test_wave11_answer_call.py`, 234 -> 418 items).

The tracker walks the value of a binding in the program's order
(`_alias_derives` / `_alias_derived_parts`): a call's answer, a
concatenation's or repetition's operands (a call operand is CONSUMED -
its record retires, the operator copies its elements), an element, a
slice, the new container a builder makes (`list(xs)`, `sorted(xs)`,
`copy/keys/values/items`), a conditional value. A tuple target is
decided by its PLACES: `_alias_answer_places` says which elements of a
tuple the callee may keep a copy in, `_alias_unpack` adopts the record
of each place, and a nested container literal brackets its own walk. A
keeper now carries the elements the name itself holds (`H`): a
structural change of the keeper (`x.append(7)`, `x[0] = v`, `del x[1]`,
`d.update(...)`, an alias `y = x`) replaces or adds elements and is not
a change of the copy; a change THROUGH an element path
(`x[0].append(7)`, `x[0][0] = 9`) is. Stores and deletes beside a
keeper no longer refuse the read of the other side, and nine shapes
refused for a keeper's own mutation compile and answer as CPython does
(`x = [get()]; x.append(7); print(a2[0], x[0][0])`).

Two shapes the first pass of the rule left silent, caught by the wave-8
detached-alias pins before the commit: a loop or unpack target over a
literal that keeps a typed container or a copy is given the ELEMENT
itself, and the record now carries `holds` - without it a STORE through
the target (`for b in [a]: b[0] = 9`) read as replacing an element of a
container that merely keeps the copy, and the read of the source went
unrefused; and an element or a slice of an anonymous container
expression keeps what the container's elements are (`b = [a][0]` - a
store through `b` changes the copy; a slice keeps them beside its own
elements) - `b = [a][0]; b[0] = 9; print(a[0])` answered `1 2` on main
(and in the round's first pass) where CPython answers `9 2`, and is
refused now. The wave-8 pin whose refusal moved to the keeping
(`escape_store_li`) says so in the keeping's words. The answer branch
of the live-change refusal names the name the function changes
(`def f(n): y = x; y.append(7)` used to answer "it changes 'x' in
place"); the call passes that name on (`silu/typed_codegen.py`).
The families of the round, CPython deciding, on the Python planes
against main: s (552) - 79 accepted before now refused, 2 read-only
controls newly accepted, no silent cell; g (300) - 132 accepted before
now refused, none silent; e (645), l/h/o/p/q/p2/k (799) - none silent,
nine false refusals lifted; tt (280) - its 160 refusing cells refused
and its 92 read-only cells matching, 28 conservative refusals; el/em/en
(137) - none silent. The repo's programs: 96 compiled on three trees,
no new refusal, the .ll bytes identical to the base tree (the two
wasm/examples files the (d) commits changed stay the only difference
from main).

Oracle: a call in an expression changes what its callee's summary says,
as the statement of a bare call did. The kept-copy scan only read the
names of a statement's expressions, so a function that changes the
source of a kept copy went unnoticed unless it was called bare: in a
function that keeps a copy (`x = [get()]`), `y = g(n)` - or
`print(g(n))`, `g(n) + 1`, `h(n)` where `h` calls `g` - let the oracle
answer the stale copy (`3 5` where CPython answers `5 5`;
`reference/rust/src/bin/silu-conv.rs`, +107/−59; tests in
`tests/test_wave11_answer_call.py`, 224 → 234 items). The walk of an
expression now handles every call in it (`kept_scan_call`).

Two things that came with it. The summary's `fg` list held a
module-level name the callee merely gives out or stores (`return a`)
besides one it changes; with every call applying its summary that
refused every program that keeps such an answer and reads it, so the
summary gained `mchg`: the module-level names the function changes in
place, itself or through a function it calls. And a copy a
comprehension reads off a literal iterable (`x = [v for v in [get()]]`)
is kept by the result, as a literal keeps its elements - that shape was
silent at both scopes.

A 645-cell family (5 keepers × 21 positions of the call × 3 reads × 2
scopes), CPython deciding, on the oracle: 150 silent → refused, 75
"right by luck" (the stale copy's length) → refused, the 4 read-only
controls of the function scope still compile and answer as CPython
does; before, 150 cells were silent. The Python planes, the C backend
and wasm had no silent cell in it.

Converter: a value the program builds around the copy a call answered
KEEPS that copy - a container literal's element (`x = [get()]`), a
comprehension's (`x = [get() for _ in range(1)]`), an operand of an `if`
expression / `and` / `or` (`x = c and [a2]`), a tuple target
(`r, z = get()`), the argument of a nested call. Such a binding is now
walked in the program's order - the value first, then the names that
keep it (`silu/typed_codegen.py`, +248/−33; the self-hosted twin
regenerated; the oracle in `reference/rust/src/bin/silu-conv.rs`,
+89/−33; tests in `tests/test_wave11_answer_call.py`, 169 → 224 items).

The answer check registers the copy a call answered at the statement
that does something with it, and every binding of a value that keeps
elements bound the name FIRST and walked the value after: the copy's
record was made when the binding was over, found no holder and died as
"loose". So `a2: list[int] = [3]` + `def get(): return a2` followed by
`x = [get()]; a2[0] = 5; print(a2[0], x[0][0])` answered `5 3` where
CPython answers `5 5` - on main, as does the tuple target
(`r, z = get()` with `return a2, 5`, then `r[0] = 9;
print(a2[0], r[0], z)`: `3 9 5` against CPython's `9 9 5`). With the
not yet pushed (d)+(f) commits - which accept `def get(v): return v, 5`
called as `r, z = get(t)` - that shape answered `7 9 5` as well, where
main still refuses at the call.

The rule now (the keeper rule): the value is walked first, its reads in
the program's order; then the names that keep it are bound; then the
names take over every answer copy the walk made (a record another
statement already holds is suspect again from here, a loose one is
adopted). An unpack hands each copy to the target its element names.
A condition is not folded: `x = [a2] if c else 0` is refused as soon as
the program changes one side and reads the other, as an `if` block is.

84 probes of the family, CPython deciding, on the Python planes against
main: 26 silent wrong answers and 1 wrong error → refused, 17 match →
match, 37 refused → refused, 3 match → refused (the conditional shapes),
no new acceptance. The oracle against main: 4 match → match, 77 refused
→ refused, 2 refused → match (read-only keepers; the (d) commits), 1
raise → raise. The oracle bails in its Kept words on a copy it cannot
follow out of an element expression. The repo's programs: 96 compiled
on three trees, no new refusal, `.ll` bytes identical.

Converter: a typed container handed to a callee of the dynamic ABI that
gives its parameter back in its ANSWER (`def get(v): return v`) is no
longer refused at the call (`silu/typed_codegen.py`; the self-hosted
twin regenerated; the oracle in `reference/rust/src/bin/silu-conv.rs`;
tests in `tests/test_wave11_answer_call.py`, 169 items).

The round-7 copy-back check could only ask whether the callee gives the
copy out at all (`esc`); the ninth round's answer check follows that
copy from the call site, so the call is now decided by what the program
does with it: read-only answers compile (the copy is unchanged, and the
call site emits no copy-back at all) and a program that changes one side
and reads the other is refused naming the function and the name. The
summary gained `kpt`: a parameter the callee (or a function it calls)
KEEPS where it lives on past the call (`keep.append(v)`, `o.items = v`);
`esc` without `kpt` is the copy that leaves in the answer only, which
the answer check can follow. A callee that stores the copy and the other
direction (a dynamic container handed to a typed parameter) keep the
wave-7 refusal.

A tuple target (`r, z = get(t), 5`) now hands the answer copy to the
target like any other binding: it used to be stored with no holder, so
the record died and `r[0] = 9; print(a2[0])` answered 3 where CPython
answers 9 - a pre-existing silent wrong answer of the ninth round, now
refused. The read-only tuple target answers as CPython does.

A 325-cell matrix (5 arguments x 5 callees x 4 bindings x 4 uses) was
run before and after with CPython deciding every cell: 41 refused cells
compile, 54 are still refused in the answer check's words, 78 keep the
wave-7 refusal, 22 are programs whose element or key kind does not match
the container and panic loudly at run time (the typed answer wave 7
already pins for the same callees without `return`), and no cell CPython
answers right where a plane now answers wrong. The Rust oracle bails on
the newly accepted calls - it does not follow an answer out of a call -
and keeps the wave-7 words for the kept copies. No emission change: 97
repository programs are byte-identical.

Converter and oracle: the late-module-name analysis follows what each
callee reads, and the oracle accepts the read-only answer shapes
(`silu/typed_codegen.py`; the self-hosted twin regenerated; the oracle
in `reference/rust/src/bin/silu-conv.rs`; tests in
`tests/test_wave8_alias_assign.py`, 521 -> 536 items).

`_late_module_names` asked only whether a module statement *calls* a
function: the first such statement ended the scan and reported every
name a function reads that no assignment had reached yet. So `b = f()`
with an `f` that reads no `b` was "a module variable may be read before
any statement that assigns it has run": `def h(): return b[0]` after it
was refused by the oracle and lowered with a flag that could never fire
by both converter planes. The early stop was unsound the other way too:
a name first read unbound at a later call got no flag at all. Every
module function and class now carries the free names it reads and the
module functions it calls, closed over the call graph to a fixed point
(a constructor runs `__init__`); a statement's calls count only for the
names their callees read, a callee the walk cannot follow (a method, a
function value, a builtin name the module rebinds, a name with no body
here) still counts for all of them, and the whole body is scanned, so a
later call's late read is caught too. Two wasm examples lose a flag that
could never fire (`globals.si`, `late_globals.si`, both refused by the
oracle before and after); every other program's `.ll` is byte-identical,
and siluc1 and the Python plane still agree on all 95 programs swept.

The oracle's kept-copy records follow the same idea. A function may read
a module-level answer copy or what it is a copy of until one side was
changed in place — the blanket "a function may use one of them" refusal
is gone, and so is an order dependence that only ever showed the module
records to the first function converted. An in-function change is
refused for the related names only; the module's copies stay visible
through every function; and a bare call of a program function marks the
module names its summary changes and the arguments it changes. That
turned two pre-existing silent wrong answers of the oracle into
refusals: `def ch(): z["k"] = 9` and then reading the copy of `z` (it
answered 1 where CPython answers 9, with the rest of the program right),
and the same with a list's `z[0] = 9`. The read-only shapes both
converter planes already accepted — a module answer copy read by a
function, the copy's source read after it, a loop over an answer —
now compile on the oracle too, byte-identical to both converter planes.

A loop over a call's answer compiles when its body only reads
(`for k in get(): print(k, get()[k])`), and a subscript whose base is an
expression rather than a name is read through `pyobj_subscript`, base
before key (`get()[0]`, `xs[1][0]`, `f()[k]`); `f()[5]` raises
IndexError as CPython does. Three battery cells baselined as "subscript
base" now answer CPython (the baseline drops exactly those three); the
18 oracle probes of the ninth round compile 12 (7 before), the rest are
older alphabet gaps, loud. Corpus 36/36 both planes; battery
445 probes x 6 planes, 0 findings (parity 116 compared / 84 identical /
32 baselined, panicmsg 64 / 57 / 7).

Converter: an annotated dict takes a dynamic value - the last kind
with no unboxer (`silu/typed_codegen.py`; the self-hosted twin
regenerated; the Rust oracle in `reference/rust/src/bin/silu-conv.rs`;
tests in `tests/test_wave11_pydict_unbox.py`, 54 items).

`_unbox` - the one place every "dynamic value into a typed slot" goes
through - had checked unboxers for int, float, bool, str, instances and
the list family, and none for dicts: `def g() -> dict[str, int]: return
get({"k": 7})` was refused at compile time with `cannot unbox into
rawdict_si`, and so was every other path handing an annotated dict a
dynamic value (an `ann_assign`, a typed parameter, a field). The dict
now arrives as a fresh rawdict of the annotated kind, walked by the
alias calls' copy-back converter (`rawdict_replace_from_pydict_int` /
`_str`), so the unbox and a dynamic callee's copy poured back into a
typed dict read a box with one entry scan, one set of tag checks and
one set of panic words (`expected a dict`, `expected an int dict key`,
`expected an int value`, `expected str`, `expected a float value`).
`dict[str, Json]` has neither a boundary converter nor an unboxer and
stays that compile-time refusal. Values are CPython's byte for byte; an
element of another kind is a run-time TypeError (CPython checks no
annotations), and an annotated dict holds its kind: `dict[str, float]`
fed an int answers `2.0` (as `x: float = 2` does), `dict[str, int]` fed
True answers 1. Both reads are pinned.

The copy is a copy: the detached-copy analysis (wave 10) records the
unbox, so a program that changes it and then reads the source is
refused by name, never answered with a stale value.

The oracle gains the `dict:*` kind through answers, parameters,
arguments and the function-local `d: dict[...] = <dynamic>` bind (which
used to read the box as a str and panic at run time). It has no
detached-copy tracker, so it says so by name where the copy could be
seen apart from the original: a box that may be a name's container
(a name, a field, an element, an answer that is not built out of fresh
values) and a callee that may change the copy in place are loud
refusals, never bytes. Two pre-existing emission disagreements, first
compared once a dict parameter let the battery reach them, are fixed
with it: a list literal for a `list[int]` parameter boxes and unboxes
the way the Python plane does, and a list loop's target alloca goes
before the iterator's index.

Bytes: the runtime prefix grows by five functions, 567,684 -> 568,694 B,
a pure insertion; no corpus program used the shape, which did not
compile before. Cutting that 40-line block out of the branch's output
leaves the main tree's `.ll` byte for byte, all 36 corpus files. Battery
445 probes x 6 planes, 0 findings.

**the wasm backend's TypeError for a called non-function**. A call of a
name bound to an int, a str, a list, a dict, a parameter or a module
variable ended in a bare trap (`unreachable`): the right exit code and
CPython's output up to the call, but no word about what went wrong.
It now prints what the typed planes print at run time -
`TypeError: 'int' object is not callable (line 2)` - on stdout and
exits 1, after its arguments evaluated (CPython evaluates them before
the call raises; input()'s prompt is the call's output and no longer
comes out first, and a rebound class name is tested after its
constructor's arguments). The message is a data segment and an `exit`
import only such a program carries: every other program keeps the WAT
it had, and the wasm gates' three trap probes became a notcall group
that pins the typed planes' words (`wasm/test_backend.mjs`).

### v1.25.1 (2026-12-11)
Converter: a dynamic container bound into a typed slot is an unboxed copy
that the detached-alias check now follows (`silu/typed_codegen.py`; the
self-hosted twin regenerated; no emission changes - 94 hand-written
programs byte-identical). `ys: list[int] = v` unboxes
(`pylist_to_rawlist` copies) where CPython binds the one object, and
nothing followed the copy: a program that changed `ys` and then read `v`
(or the other way round) compiled and answered wrongly on both typed
planes (`def f(v): ys: list[int] = v; ys[0] = 9; print(v[0], ys[0])`
printed 7 9; CPython prints 9 9). The copy is a record of the same check,
carrying the identity of the dynamic object it is of - a parameter's, a
module-level name's, a fresh literal held by a dynamic name (its current
binding, retired on re-binding), an `object` field, an element of a
dynamic list, or what a callee KEEPS in a dynamic container
(`keep.append(v)`: the new `kp` summary fact; `fs` tells a change that
only grows a container from one that rewrites an element). It is refused
exactly where the program would see the two apart - one changed and the
other read, a function that changes it and gives the change to nobody
while the source lives, a typed-result function answering it while the
source lives - and a typed-result answer is followed from each call site
(`_detach_answer_copy`). The 136-cell regression matrix keeps every
verdict but the two wrong ones, now refused. Tests
`tests/test_wave10_unboxed_copy.py`.

builtins: a builtin that cannot eat the kind it is handed refuses
like CPython - never a segfault. `sum("ab")`, `sum(5)`,
`sum({"a": 1})` segfaulted on both compiled planes; `list_sum` now
folds whatever `pyobj_iter_keys` hands it (a dict folds its keys,
a str its characters, `sum({1: 2})` is 1), and the generic
iteration refuses the rest with the box's type named. A statically
known wrong kind is a compile-time refusal in CPython's own words
(`'int' object is not iterable`,
`sum() can't sum strings [use ''.join(seq) instead]` for any str
start, `ord() expected string of length 1, but int found`); a
dynamic value is tag-checked at the builtin's entry, the call site
emitting the test. The runtime panics that already fired now spell
like CPython: the numeric operators name both operand types,
`pyobj_len_raw` names the box, `rawstr_ord` names the length.
Runtime prefix changed (const 565157 -> 567684 B); user code bytes
are unchanged.

converter: the alias closure replays only the summaries whose callees
changed (a worklist over the static call edges) instead of every
summary in every pass; the self-host front end converts in 1.5 s of
CPU where the every-summary replay needed 2.4 s, a 10,000-line call
chain in 13.9 s where it needed 30.0 s, and a 25,000-line chain now
compiles where the old closure ballooned past 12 GB of resident
memory and died without output. The .ll is byte for byte what the
old closure produced (corpus, examples, benchmarks, self-host all
re-diffed clean).

Fixed: a module-level name that is one of the generated code's own
symbols (`printf`, `malloc`, `pow`, `rawstr_append`, `__silu_line`,
`silu_true`, ... or the private entry names `__silu_user_main`,
`__silu_main_var`, `silu_fn_table`) is refused at compile time on the
Python plane, the self-hosted twin and the Rust oracle with one shared
message. The reserved set is derived from the runtime text the
converter emits, never hand-maintained. These programs used to die
with SIGBUS/SIGSEGV on the self-hosted plane, print the runtime's
line counter, vanish a definition into the entry-point rename, or
stop at a clang fragment; the same names as a function local, a
parameter, a nested def or a class name still compile and run like
CPython.

A call resolves the called name the way a read of it does
(`silu/typed_call.py`, `silu/typed_codegen.py`, the self-hosted twin
regenerated, and the Rust oracle `reference/rust/src/bin/silu-conv.rs`;
the 36 corpus `.ll` files are byte-identical on every plane). A call
`name(args)` used to take the builtin of that name first, whatever the
program had bound under it: `def sum(n: int) -> int: return 42` and
`sum(7)` boxed the argument and called the builtin on it (SIGSEGV on
both typed planes); `def str(n: int) -> int` and `str(7)` printed 7,
the builtin's answer, where CPython prints 42 (`int` likewise; `print`
printed `7 None`); `sum = 5; print(sum("abc"))` died with SIGSEGV and
`len = 5; print(len("abc"))` printed 3 where CPython raises
`TypeError: 'int' object is not callable`; `def g(len): return
len([1, 2])` printed the builtin's answer for the parameter's value.
- The order is a read's: the enclosing function's own variable (a
  parameter, a local), then a module-level binding (a def, or a name
  the module's code binds anywhere), and only then the builtin. Every
  arm that answered a builtin by name asks first (`_callee_is_bound`):
  the call itself, `range` as a for head or a comprehension's iterable,
  `enumerate`, the `len(range(...))` / `list(range(...))` folds, the
  kind a call's answer gives a name, and the "this loop surely runs"
  proof of the definite-assignment analysis. `fmt` stays the builtin:
  every f-string is lowered to a call of it.
- A called name whose slot is of a kind that holds no function (an
  int, a float, a str, a list) is refused at compile time in CPython's
  words, saying what the name is: `'int' object is not callable: 'len'
  is a module variable, not the builtin`; a function's own variable:
  `'len' is a variable of the function 'g', not the builtin`. A
  dynamic slot is checked at run time by the function-value dispatch -
  `TypeError: 'int' object is not callable (line N)` - which a
  zero-argument call through a value reaches now too (`f()` used to be
  refused as a call of an unknown function).
- At module level the name is what the code bound by that statement:
  `print(sum([1, 2]))` written above the module's `sum = 5` is the
  builtin's, as in CPython. A function that calls, by a builtin's
  name, a name the module binds by an assignment below the call
  (`def g(): return len("ab")`; `print(g())`; `len = 5`) is refused:
  the call names the module variable, which is what a read of it
  resolves to (CPython runs the builtin there - the module variable is
  not bound yet).
- A user function under a builtin's name compiles to the module of the
  same function under any other name (16 names, byte for byte once the
  symbol is renamed).
The Rust oracle mirrors the resolution and the module-variable refusal
word for word; what it does not lower it refuses by its own reason (a
call through a function's own variable, a dynamic module variable, a
for head over a program-bound `range`).

Three facts about a module's own layout are refused by the three front
ends at parse time (`silu/importer.py::_front_end_refusal` for the
Python front end, `selfhost/silu_fe.si` and `reference/rust/src/main.rs`
for the hand-written ones; the interpreter runs each of these programs
like CPython and stays the reference plane):
- a def inside one of the module's compound statements (if / elif /
  else / while / for / a match case, at any depth, `@export` included):
  `a def inside a control-flow statement at module level is not
  compiled: define it on the module's top level`. `if c: def f: return
  1 / else: def f: return 2` bound both and answered the other
  branch's (2 where CPython prints 1).
- a second def or class of a name the module's top level defined, when
  the two definitions differ: `a function 'f' is defined twice at
  module level`. Two `def f` answered the second one at a call above
  it (2 where CPython prints 1). A definition repeated verbatim changes
  nothing any plane can answer and stays allowed - the flattened
  converter repeats its five `_builtin_` helpers; the oracle now
  converts the last def of a name only, as the Python plane's
  `function_defs` dict always did (it emitted both, and clang failed
  on the duplicate symbol). Four programs of
  `tests/test_wave9_ir2c.py` that define a function, a class, an
  enum or `main` twice at module level are refused here now, before
  the C backend sees them; the cases left there are the ones inside
  a class (170 -> 166 programs).
- a module-level read of a function the module defines further down -
  a call or a use as a value, in a top-level statement or in one of the
  module's compound statements, a comprehension's element and
  conditions included: `'g' is used at module level before its def
  statement: CPython raises NameError there`. `main()` written above
  `def main` ran the function where CPython raises NameError. A name
  bound by then (a lambda, an import, a loop or match binding, an
  earlier def), a comprehension's own target and an annotation are not
  such reads, and a function body is not module level.

The Rust oracle renames the `main()` calls the program writes to
`__silu_user_main` like the Python plane - inside functions too - and
generates the user main last like it. It used to refuse the program:
its `call @"main"` was a call of the C entry itself.
C backend (`selfhost/ir2c.si`): the shapes that still answered wrongly,
emitted a C file clang rejects, or crashed are fixed or refused by name
(`tests/test_wave9_ir2c.py`, 170 programs, every expected answer taken
from CPython or the reference interpreter at test time; 116 of them are
red on the backend before this round; the `.ll` planes are untouched).

- A code point outside the BMP is one character. The JSON reader of the
  backend took a `\uD83D\uDE00` pair as two characters and emitted its
  bytes with a shift: `len("😀")` was 6, `"😀"[0]` was a broken half,
  `ord` answered 65533, `chr(128512)` a three-byte fragment.
- Integer overflow is an `OverflowError` with the words of the `.ll`
  planes: `+`, `-`, `*`, unary `-`, `abs`, the augmented forms and the
  boxed operations of the dynamic layer (`9223372036854775807 + 1`
  printed `-9223372036854775808`). The last step of a `range` loop
  variable that overflows ends the loop (it wrapped negative and the
  loop never ended). `<<` / `>>` are refused by name as before.
- `chr()` and `ord()` check their argument (`chr(-1)` answered a byte).
  `abs(-0.0)` is `0.0` (it kept the sign).
- A list is one object. A typed scalar list (`list[int]`, `list[float]`,
  `list[bool]`, `list[str]`) handed to the dynamic layer is a view of
  the very list - `d: object = xs; d.append(3)` changes `xs` - whether
  it is read through a name, a field, an element, or a function's
  result; it used to be copied into boxes and the typed name saw
  nothing. A list literal's element, an `append` argument and a
  function's answer are never copied (the dynamic list was duplicated
  at those points). A function's result is a copy only when the
  function builds the list itself (nothing the caller reaches: a
  parameter, a field, a module container, an element) - a
  dynamic-from-the-start name then still takes other element kinds.
  Storing another kind into a view is a run-time `TypeError`; a typed
  list of records or of lists, and the element array of a JSON node,
  are wrapped read-only and refused loudly when read or changed through
  the dynamic value.
- A None that does work runs: `r = xs.append(2)` dropped the whole
  call, `r = f()` of a function without `return` was refused, `return
  None` in a function was refused. Every place that replaces such a
  value by a constant (the None box, a null pointer, `False`, the text
  `None`) evaluates the work first.
- A dict loop stops when a key is inserted or deleted under it, with
  the two messages of the `.ll` planes: the count moved is
  `RuntimeError: dictionary changed size during iteration`, the same
  count with other keys is `RuntimeError: dictionary modified
  during iteration` (the loop compared the size alone, and
  `for k in d: d.pop(k); d[k + k] = 1` ran on where CPython raises).
  And a value overwrite no longer rebuilds the table: `d[k] = k * 10`
  under a loop over a dict of 16, 32 or 64 keys rebuilt it (the load
  check ran before the probe), the loop's snapshot of slots then named
  other entries, and 9 of 16 keys were visited.
- `raise SystemExit(x)` is CPython's exit protocol: an int or bool `x`
  is the status; any other value is printed to stderr and the status
  is 1 (a str as it is, two arguments as a tuple); no argument, `None`
  or a bare `raise SystemExit` is status 0. Every value used to be cast
  to int: the status of `raise SystemExit("bye")` was the low byte of
  the string's pointer (37, 66, 73 ...), a list or an empty string was
  status 0. The `.ll` planes answer `TypeError: expected an int value`
  for a non-int argument and refuse the bare form at compile time;
  `raise X(msg)` stays `X: msg` on stdout with status 1 on every
  compiled plane (`tests/test_raise.py`).
- The entry follows the reference interpreter: a `main()` that returns
  `object` and answers an int or bool makes that the status
  (`-> object: return 7` was 0), `def main(): return None` compiles.
  `main()` with a parameter, and `main` bound both by a `def` and by a
  module variable, are refused by name (the call was emitted with a
  missing argument).
- A class, an enum, a function or a method defined twice is refused by
  name (C has one definition per name: clang rejected the file).
- A record class and an enum member get C names of their own behind
  `rec_` / `en_`. The source name was the C identifier too: `class
  Str:`, `class list:`, `class DictI:`, `class int64_t:`, `class
  main:`, `class index:` ... redefined a type or a function of the
  prelude or of the C library (21 of the 39 names tried were a C file
  clang rejects). A class or an enum whose name is a builtin type
  (`class str:`) is refused by name: an annotation of that name is the
  builtin, never the class. Two enum members that spell one C name
  (`A.B_C` and `A_B.C`) and an enum member defined twice are refused.
- The callee's NAME is looked up lexically, as Python does: a parameter
  or local of the enclosing function, then a module variable, and only
  then a function, a class or a builtin of that name. `len = 5;
  len([1, 2])`, a parameter called `len` or `Node`, a function name
  rebound to an int used to call the builtin, the function or the
  constructor of that name and answer 2 / 3 / 4; now it is CPython's
  `TypeError: '<type>' object is not callable` - refused at compile
  time when the kind is known and the enclosing function is called,
  raised at run time for a dynamic value, and a raise that never runs
  in a function nothing calls (the kind of its parameter is a guess).
  A function the program defines under a builtin's name is still
  called (`def str(n: int) -> int: return 42; print(str(7))`).
- `find` / `rfind` / `index` with a start past the end of the string,
  or past the end argument: nothing is found there. The start was
  clamped to the end like the end itself: `"hello".find("", 6)`
  answered 5, `"hello".rfind("", 10, 5)` answered 5. (CPython clamps
  the start below only.) A differential of about 76,000 calls over
  eight strings and eleven needles is in the test.
- `tuple.count(x)` / `tuple.index(x)` work; `t.pop()` on a tuple is
  `AttributeError: 'tuple' object has no attribute 'pop'` (it removed
  the element and exited 0). On a dynamic receiver `.count` / `.index`
  now dispatch too: str `count` / `index` used to be refused (`.count`)
  or to answer for lists only.
- Two shapes the probe battery caught while re-running it against the
  new runtime, both present in the pre-round backend's accepted cells:
  a dynamic `t[-1]` read one word BEFORE the element array (no bounds
  check, answered `None` - `pget` now normalises and checks the index),
  and `.count` / `.index` on a dynamic str (see above).
Converter: a function of the dynamic ABI answers a typed container
again; the copy it makes is refused only where the program can see it
apart from the original (`silu/typed_codegen.py`; the self-hosted twin
regenerated; the Rust oracle's answer analysis in
`reference/rust/src/bin/silu-conv.rs`; tests in
`tests/test_wave8_alias_assign.py`, 371 -> 521 tests).

2744198 refused every answer of a typed container by a function of the
dynamic ABI at its return, whatever the caller did with it - among them
the plain getter (`z: dict[str, int] = {"a": 1}` / `def f(): return z` /
`print(f())`), refused on both converter planes and on the oracle. Five
cases of `tests/test_rust_return_types.py` were red on main from that
commit on (CI runs 48469169154, 48541829827 and 48545261841).

The converter now works out per function what its answer may be a copy
of - a module-level container, a parameter's, a typed field of an
instance, what another function answers (through a dynamic-ABI function
answering a typed-ABI function's answer, and through a method answering
a field of its receiver) - and records at each call the copy the caller
got, the way every other detached copy is followed. A copy nothing can
tell from the original compiles and answers as CPython: printed,
indexed, `len`, a loop over it, passed to a function that only reads
it, bound to a name and only read, bound to a typed name. A copy the
program sees twice is refused at the call, and the refusal names the
names: changed in place and its source read after (`f()[0] = 9;
print(a[0])`), its source changed and the copy read after, changed by a
callee that forwards it, kept by another name, a field or a container,
changed and dropped while the source lives on (`f().append(3);
print(a)`). A function whose return annotation is the typed container
answers the container itself, as before; one answering such a copy
(`def g() -> list[int]: return f()`) is refused where its callers would
see it apart from what it is a copy of - what the copy is of lives on
after the answer (a module-level container, a parameter's, a container
somebody else keeps), or the copy is stale - and compiles when the
container is the function's own and given to nobody: `return f([7])`,
`t = [7]; return f(t)`, a comprehension, a slice, a concatenation. The
first form of that check refused every such answer. The full per-file
run found it (`function_returns_dynamic_instances` of
`tests/test_wave7_inst_elem.py`, 2 tests of 10,644), and a matrix of
136 programs against main - what the function answers, from what, bound
how - showed 44 cells main compiles and answers right; after the
correction the matrix is main's cell for cell.

The Rust oracle mirrors the analysis. It still refuses by name three
read-only shapes both converter planes accept - a module-level name
keeps the copy and a function reads the source, a loop over the answer,
the source read and a function reading it after - loud, never wrong
bytes; its other refusals on these shapes are older ones (a subscript
whose base is a call, `print(dict)`, `-> object` inference, a method
called on an answer).

Bytes: main and this commit both accept 84 of 95 programs (examples,
benchmarks, selfhost, wasm examples, irvm probes) - the 84 `.ll` files
are byte-identical and no program is newly refused; against the last
green commit (fe86f42), of 92 programs none is newly refused and none
newly accepted. Corpus 36/36 on both planes; battery 445 probes x 6
planes, 0 findings.

`tools/pytest_per_file.sh` is the full pytest layer with one pytest
process per test file. The corpus, the battery and the examples held
none of the getter shapes, and no plane gate saw the red file; that
layer did - and it saw the over-refusal above on the first form of this
commit (135 files, 10,642 passed, 2 failed, both that shape). On the
final tree the 14 test files that pin these words, audit the
converter's source or gate its semantics ran again, one process each:
2,459 passed / 0 failed in 14 files, one process each（含 `test_asan_compiler.py` 38 passed、`test_semantics_vs_cpython.py` 467、`test_wave8_alias_assign.py` 521）.

Open, found by the same probes and wrong on main the same way (not this
commit's): a typed name bound from a dynamic value is an unboxed copy
nobody follows (`def f(v):` / `ys: list[int] = v` / `ys[0] = 9` /
`print(v[0], ys[0])` prints `7 9` for CPython's `9 9`), and a callee
that keeps its parameter (`def getk(v): keep.append(v); return v`)
makes the copy it answers a second object beside what it keeps. Both
are the same root as the detached-copy tracker and are listed in
`reference/STATUS.md` as its next targets.
Runtime: three families of silent wrong answers in the shared runtime
(`silu/pyobj_runtime.py`; the string range helpers are emitted from
`silu/typed_codegen.py`, where the rest of the string runtime lives; the
self-hosted twin regenerated; the Rust oracle's find call site mirrored in
`reference/rust/src/bin/silu-conv.rs`; prefix snapshots 557,270 -> 565,157
B). Of the 36 corpus `.ll` files 35 are byte-identical; in
`selfhost_silu_fe.ll` 42 lines rename the builder a tuple is made with
(`list_append` -> `pyobj_push`) and nothing else changes.
- `find`, `rfind`, `index`, `startswith` and `endswith` with `start` and
  `end` follow CPython on both converter planes and on the oracle. Both
  converters clamped the two bounds inline, each in its own words, and
  handed the runtime BYTE offsets: the clamp lost `start > end` and an
  empty needle was answered with its byte offset - `"hello".find("", 6)`
  printed 5 and `"hello".find("", 3, 1)` printed 3 where CPython prints
  -1, `"".find("", 1)` printed 0, `"a\u00e9b".find("", 3)` printed 4 (a
  byte count), and `"hello".index("", 6)` did not raise; the oracle's copy
  of the clamp read past the end of the string (`"hello".rfind("", 0, 100)`
  printed 103). The call sites now pass the two bounds as written, in code
  points, and the rules live once in the runtime: `rawstr_adjust_range` is
  CPython's ADJUST_INDICES (a negative bound counts from the end, `end`
  clamps into `[0, len]`, `start` clamps at 0 only), `rawstr_cp_bounds`
  turns the window into bytes in one bounded walk that tests the buffer
  end before it reads. An empty needle is found at the start of the window
  (`find`) or its end (`rfind`), and every answer is an absolute code
  point index. `rawutf8_cp_offset`, the walk the call sites clamped into,
  has no caller left and is gone. An exhaustive program of 113,302 printed
  lines (eight strings from empty to four-byte characters, twelve needles,
  every window, typed and dynamic receivers) is CPython's on both planes;
  the constant-argument version the oracle can write (14,976 lines) gives
  a module byte-identical to the twin's.
- The methods of a list on a tuple fail like CPython, and the two a tuple
  has work. `list_append` was the `.append` method and the primitive
  tuples are built with - its receiver gate admitted lists, sets and
  tuples: `t = (1, 2); t.append(3)` printed `(1, 2, 3)` on both planes
  and on the oracle, `s = {1, 2}; s.append(3)` did the same to a set, and
  `t.count(1)` / `t.index(2)` did not compile. The builder is its own
  function now, `pyobj_push`, which trusts its caller; `list_append` is
  the method of a list; `count` and `index` admit a tuple
  (`ValueError: tuple.index(x): x not in tuple`); item assignment and
  deletion say what CPython says (`TypeError: 'tuple' object does not
  support item assignment`, `TypeError: 'tuple' object doesn't support
  item deletion` - the deletion was an AttributeError naming
  `__delitem__`). `t + (3,)`, `t * 2`, indexing, iteration, `tuple(...)`
  and the `items()` pairs are unchanged. `extend`, `remove`, `sort` and
  slice assignment remain a compile-time refusal on every dynamic
  receiver - loud, not a wrong answer.
- Equal numbers are one key of a dynamic dict, as in CPython. The hash
  of a float key was its bit pattern, so `{1: "a"} == {1.0: "a"}` was
  False, `d[1.0] = "b"` on `{1: "a"}` made a second entry, `{1.0: "a"}[1]`
  failed and `d.get(1.0)` answered None - and every small integral float
  hashed to one bucket. A float whose value is an integer inside i64 is
  now hashed as that integer (`pyobj_float_is_int` reads the IEEE-754
  bits: no allocation, no float instruction; `2 ** 63` and `-1e19` are
  outside, `-2 ** 63` is in), so `1`, `1.0` and `True` find one entry and
  the key inserted first is the one kept. And the comparison a container
  makes between a member and a probe is CPython's
  PyObject_RichCompareBool - equal for one and the same object before it
  compares values - where the dict probe, `count`/`index` of a list or a
  tuple, dict equality, the set operations and the `in` scan of a list, a
  tuple and a set used the plain `==`: `nan in [nan]` and `{nan: 1}[nan]`
  answer as in CPython while `nan == nan` stays False and another nan is
  another key. 3,884 of the 3,888 lines of an exhaustive program (27
  integers x 48 floats, both insertion orders, `in` / `==` / `get` /
  store) are CPython's on both planes; the other four are a typed `==`
  between an int and a float beyond 2 ** 53, older than this round.
- Timings of the default build (runtime object + user object,
  interleaved runs, medians of 7; load average 5.5-7.0 on 10 cores):
  `benchmarks/dict` 2.6 -> 2.5 ms, `benchmarks/str_methods` 2.5 -> 2.3
  ms (process start-up dominates both; two runs differ by +-7 % either
  way); a dynamic dict with int keys (600,000 operations) 34.5 -> 34.3
  ms; the same with float probes 209 -> 38 ms; `find`/`startswith` with a
  window (400,000 calls) 50.0 -> 38.6 ms; `in` over a dynamic list
  (300,000) 19.9 -> 19.4 ms.
- Found on the way, not changed: a typed `int` and `float` compare
  lossily beyond 2 ** 53 on both planes and on the oracle
  (`-4611686018427387904.0 == -4611686018427387903` is True;
  `silu/typed_expr.py::_typed_compare` promotes the int to a double); the
  oracle gives every read of a module-level float name a new box, so a
  nan is never found by identity there; a dict literal makes the Python
  plane create the value box before the key box where the oracle (and
  CPython) create the key box first.
  fails five cases on main itself (2744198: its oracle refuses `return z`
  of a typed container by name, and main's own binary refuses the five
  programs the same way; the tests were not told).
The wasm backend (`selfhost/wasm_backend.si`) looks a call's callee up
by the name's lexical scope, answers the str predicates, and traps or
refuses where it used to answer a few shapes wrongly.

- A plain-name callee is a parameter or local of the function the call
  is written in (never a function here, so the call is a TypeError once
  its arguments ran: `def g(len): return len([1, 2])` measured the
  list), then a function the module defines (`def str(n) -> int`
  answered the builtin's text, a `def range(n)` left the loop on the
  builtin), then the builtin - unless the module bound the name as a
  variable, which is read at run time (`print(len("ab")); len = 5`
  prints 2; `len("cd")` after it traps). Every builtin used to win by
  its name alone.
- Builtins and methods check their argument count: `len()`, `len(a, b)`,
  `"a".upper(1)`, `d.get()`, `xs.append(1, 2)`, a keyword argument or a
  missing one to a user function are TypeErrors - the arguments
  evaluate, in order, then the statement traps (they were dropped, or
  the call went through). print in an expression is the builtin and
  answers None, every other call statement is the expression's own
  lowering with its value dropped, `input(prompt)` writes the prompt
  before it reads, `str()` is `""` and `float()` is `0.0`; `not in`,
  `str(True)`, `str(False)` and `str(None)` are lowered (they trapped).
- A function is callable once its definition ran. A call written before
  it - in a module statement that precedes the definition, or in a
  function whose body can run from one - traps where the callee is
  looked up (NameError), before an argument evaluates; the `$fn.<name>`
  test and the global it reads exist only in a program with such a
  call. A call before the definition of a function named like a builtin
  is a compile-time refusal: until the definition runs, the name is the
  builtin.
- `s.isalpha()`, `s.isspace()` and `s.isdigit()` answer what the typed
  planes answer for a str slot: True when the str is non-empty and
  every byte qualifies - exact for ASCII; a non-ASCII code point is a
  letter, never a digit or whitespace (the documented boundary of
  `upper()` / `lower()`). They trapped. Their runtime piece `$str_is`
  follows the runtime only in a program that uses them.
- Wrong answers, each met by a probe: `x in xs` evaluated `xs` first
  (`f() in g()` ran g before f); `None in [0]` answered True and
  `1 in ["a"]` answered False by reading address 1 as a str - a needle
  of a kind that is no element of the container answers False now, once
  both operands ran; a float among ints (compared by value in CPython)
  and a needle of unknown kind trap; `"a\x00b" == "a"` answered True and
  `{"a\x00b": 1, "a": 2}` lost a key (the str compare, the str order
  and the dict hash walked to the first NUL byte; they walk by byte
  length now); a local `t1` was the same wasm local as the backend's
  first temporary (`for i in range(4): print(t1 + t2 + i)` printed 4
  where CPython prints 3, and four shapes were a module the assembler
  refused); a bool that takes int arithmetic inside a function answered
  True or trapped (`flag = True; flag += 1`); `print(-9223372036854775808)`
  crashed the backend while it read its own input; a for target that is
  a tuple and `range(1.5)` produced a module the assembler refused (a
  trap now, once the arguments ran).
- New compile-time refusals (`wasm_backend refuse: <reason> (line N)`,
  exit 3, no WAT): a function's name bound by a module assignment or a
  loop target - `a function name cannot be rebound by an assignment:
  'f'`, the typed planes' own refusal (the name used to reach the
  builtin or the function whatever the module had bound it to:
  `sum = 5; print(sum("abc"))` still called the builtin); a function
  defined twice at
  module level (both went out under one name: `redefinition of
  function`); a function, a builtin or a class read as a value (the
  module named a local nobody declared); a parameter or local named
  `rv` (every function's return slot). A function the program calls
  that is defined inside a control-flow statement at module level is
  refused for every name now, not only main (a call of it used to
  trap at run time); a definition nobody calls is skipped, as before.
- The runtime text is 1,279 bytes longer in every module (the three
  byte-length walks). Of the 33 examples and 25 benchmarks the program
  part is byte-identical in 55; the other three (`benchmarks/
  dict_str.si`, `list_ops.si`, `str_methods.si`) used to stop at a
  statement-level `d.get()`, `not in` and the predicates.
  `benchmarks/list_ops.si` runs to the end now, byte-identical to
  CPython, and joined the corpus gate (17/17).
- Gate examples `wasm/examples/str_predicates.si`,
  `callee_lexical.si` and `membership_order.si` (synced into
  `wasm/web/index.html`; `INTERP_LOUD` in `wasm/test_run.mjs`).
  `wasm/test_backend.mjs` gained 14 trap, 6 refusal and 3 loud-trap
  probes and a fifth table of 14 must-match probes (bare CPython: NUL
  bytes, the repr of strs in containers, membership kinds,
  `-9223372036854775808` - a backslash keeps the first two out of the
  playground's examples, and the int-only ir_interp and the self-hosted
  assembler have no form for the literal).

Found while probing and outside this change: on the typed planes
(pybuild) a function defined twice at module level answers the second
definition to calls written before it (`print(f(1))` between the two
defs prints 10 where CPython prints 2). The self-hosted assembler
`selfhost/wat2wasm.si` has no `i32.xor` in its table, which the backend
emits for `xs != []`: it assembles the instruction as a bare `00` and
answers a wrong binary in silence (`ws = ["a"]; print(ws != [])` is 9
bytes shorter than wabt's, the first difference at byte 329); it exits
1 on `i64.const -9223372036854775808`; and the int-only `ir_interp`
panics (`OverflowError`) on that literal instead of bailing by name.
Converter: a typed container bound to a name is one object, not a copy
(`silu/typed_codegen.py`, its self-hosted twin regenerated, and the
Rust oracle `reference/rust/src/bin/silu-conv.rs`; the 36 corpus `.ll`
files, the battery's programs and 92 programs of `examples/`,
`benchmarks/`, `selfhost/`, `wasm/examples/` and `tools/irvm/probes/`
are byte-identical). On the compiled planes `a: list[int] = [1, 2];
b = a; b[0] = 9; print(a)` printed `[1, 2]` where CPython, the
reference interpreter, ir2c and the wasm backend print `[9, 2]`: `b`
was of the dynamic representation and held a boxed copy. The same for
every typed list and dict, and wherever a typed container reached an
unannotated name - a function's answer (`b = make()` with
`-> list[int]`, a method's `b = box.get()`), the loop variable of a
literal, a tuple assignment.
- A name whose every assignment yields one and the same typed list or
  dict takes that kind: `b = a` is a load and a store of the pointer,
  and `b` is a global of the typed representation
  (`@"b" = global i8* null`). `list[str]` always was inferable; the
  tuple and the chained assignment (`b, c = a, a2`, `b = c = a`) are
  inferred the same way for typed containers only - a scalar target of
  such an assignment is left as it was.
- A name assigned a typed container and a value of another kind as well
  stays dynamic, so its first binding is a copy. The converter now
  follows every detached copy a scope makes - held by a dynamic name,
  kept by a dynamic container, by a loop variable of a literal, by a
  constructor argument, by an instance field - and compiles it only
  when the program cannot see it. It refuses, naming the names, when
  the copy or its source is changed in place and the other one is read
  afterwards (`b = a; b[0] = 9; print(a)` on a dynamic `b`), and when
  a copy the module's own code left behind lives on into a function
  that changes one of the two.
- A function must not keep a typed container that somebody else reaches
  as well - its parameter, a module-level name, a typed container field
  of an instance - in a dynamic container, a field or an instance it
  makes: `def keep(a: list[int]): xs.append(a)` used to leave a stale
  `xs[0]` behind after `a` changed (16 probe shapes printed the copy).
  Refused by name in the function, harmless or not.
- A typed container field of an instance stored directly in a dynamic
  place (`xs.append(c.v)`) is refused: the copy has no name to be
  followed by. A typed container goes into a typed container FIELD as
  it is, and a method of the typed ABI answers such a field itself
  (`b = box.get()`): one object.
- A function of the dynamic ABI answers a typed container only when the
  function made it; its parameter, a module-level name, a field, or a
  container a copy of which is kept somewhere is refused: the answer
  would be a copy.
The Rust oracle mirrors the alias and every refusal its walk reaches,
and refuses by name where its own analysis stops. Two shapes it used to
compile WRONG, older than this work (proven on the oracle built from
the previous commit) and met by these probes, are refused by name too:
a method called on a typed container field of an instance
(`self.v.append(x)`, `c.v.append(7)`) and a loop over one
(`for x in c.v:`) - its method dispatch read such a field as a str
field (`AttributeError: 'str' object has no attribute 'append'`, a loop
that ran zero times).
What changes and is not a wrong answer: a `list[str]` alias `b += [5]`
now raises `TypeError: expected str` at run time, as the annotated
`b: list[str]` does (the baseline printed `['x', 'y'] ['x', 'y', 5]`,
because `b` was a dynamic copy); a `list[float]` alias that is changed
in place before `+=` is refused (for `list[int]` and `list[str]` the
same shape is right).
Tests: `tests/test_wave8_alias_assign.py` (371: both typed planes,
values from CPython at test time / the interpreter for record classes,
real ASan, structural assertions, oracle bytes). Probe families of 470
programs: pybuild, siluc1 and the oracle 0 wrong answers.
Scope: a name a function rebinds is never the module's object - the
Rust oracle's root fix, and the three places of the Python planes with
the same root (`reference/rust/src/bin/silu-conv.rs`,
`silu/typed_codegen.py`, `silu/typed_call.py`, the self-hosted twin
regenerated; the 36 corpus `.ll` files are byte-identical on all three
planes).
- The oracle's container dispatches asked the module registries by NAME
  (`STR_SLOTS`, `LST_SLOTS`, `DCT_SLOTS`, `DCT_KEYS` ... and the module's
  tail of declared globals) before the function's own dynamic slot. At a
  function's entry every name the function rebinds - its parameters and
  every name its body binds, the Python plane's
  `_forget_module_bindings` - is now taken out of the ten module
  registries (restored at the function's end), before anything inspects
  a name (a for target over a dynamic iterable included); the two
  readers of the module's tail (`is_declared`, `declared_global_ty`) do
  not answer for such a name either. `def g(d): print(d["a"])` beside a
  module-level `d: dict[str, int]`, called as `g({"a": 5})`, prints `5`
  (was `1`); `def g(xs): xs[0] = 5` beside `xs: list[int]`, called as
  `g(e)`, stores into `e` (the store was lost).
- Cross-function inference (`_infer_function_signatures`) resolved the
  ARGUMENTS of every call in the MODULE's kinds - a call written inside
  a function too, since the scan of the module's statement list walks
  into every function body. `def f(x): return len(x)` / `s: str = "ab"`
  / `def g(s): return f(s)` / `print(g([1, 2]))` raised `TypeError:
  expected str` where CPython prints `2`, on `silu build` and on the
  twin alike (a float under the name made it `object of type 'float'
  has no len()`, a typed list `cannot coerce rawlist_str to rawstr`). A
  call site is resolved in the scope it is written in: a name the
  calling function rebinds never falls into the module's kind tables -
  it is answered as dynamic, which is what the same call resolves to
  when the module holds nothing under that name.
- A module-level function whose name a function rebinds got a thunk
  nobody calls (`silu_fnref_thunk_v` and a funcref-table entry):
  `_walk_value_refs` walks each function body under the function's own
  names (and a comprehension under its targets).
- A call THROUGH a function-valued parameter or local that has the name
  of a module-level function called the module's function: `v(2)` inside
  `def g(v): return v(2)` beside a module-level `def v(a)` printed `3`
  where CPython prints `6`, on both Python planes (`call i64 @"v"(i64 2)`
  for the parameter's dispatch). The named-call dispatch of
  `silu/typed_call.py` now leaves a callee that is a variable of the
  function being converted to the call through its value. The oracle
  refuses these programs for a reason of its own (a function as an
  argument: `unknown name`) and is not asked to mirror it.
Property, on every plane: a function that rebinds a name is compiled
exactly as if the module held nothing under it - the program and the
same program with the module's binding renamed emit the same module
(host lines aside) or refuse in the same words. On the probe family
(11,108 programs) the Python planes' output changed on 497 of them,
every one with a function rebinding a module-level name: 0 controls, 0
newly refused, 121 newly accepted; oracle vs twin 2,052 identical, 0
refused only for the shadowing, 0 different only for it. What the
oracle still refuses is the shape, identically for the renamed control:
`delete` on a dynamic container, `pop`/`get` on a dynamic dict or list
(`method base type`), a typed dict as a parameter (`call arg type`), a
tuple assignment, a field read on a dynamic value (`attribute base`),
a function as an argument or a value (`unknown name`), a comprehension
target over a typed name (refused by name on the Python planes too).
Tests: `tests/test_wave8_oracle_scope.py` (1219: a 7 x 3 x 15 matrix of
module kind x binder x use, the call sites, hand-written shapes, the
thunk, the call through a shadowing name; values from CPython / the
interpreter, real ASan) and the oracle section of
`tests/test_wave7_alias_call.py` (it used to pin the refusal). Not done
here: (a) resolving a rebound argument to the function's OWN kinds (it
pins callees the module-scope rule never pinned - 48 programs of the
family with no shadowing at all change bytes, and the oracle cannot
mirror it: it does not pin parameters from call sites at all); (b) the
same named-call dispatch still answers the BUILTINS for a parameter of
their name (`def g(len): return len([1, 2])` prints `2` on both compiled
planes; CPython: TypeError), and does not know a comprehension target
as the callee's name.
Entry & exit code: the program entry answers by the value `main()`
returns, and two module-level names no longer collide with a function
symbol (`silu/silu_ir_to_llvm.py`, a new runtime function
`pyobj_exit_code` in `silu/pyobj_runtime.py`, the Rust oracle
`reference/rust/src/bin/silu-conv.rs`; the 36 corpus `.ll` files are
byte-identical in user code; runtime snapshot 556,560 -> 557,270 B, the
new function). The rule is the reference interpreter's (CPython never
calls main): after the module's statements the entry calls `main()`
with no argument and its answer is the exit code - an int is the low 8
bits, `True` is 1, anything else is 0.
- A boxed answer was dropped. `def main(): return fib(7)` (an
  unannotated main; `return len(xs)` or `return x` likewise) exited 0
  where the reference interpreter exits 13, and `-> bool: return True`
  exited 0. The entry now reads the answer at run time: a bool is
  `zext`-ed to i32, a box goes through `pyobj_exit_code` (a null box is
  0, an int box is its value, a bool box is 0 or 1, any other box is
  0). An int answer keeps its `trunc`; a float, a str, a container or an
  instance keeps `ret i32 0`.
- `def main(n)`: the Python plane died in the call (`list index out of
  range`), siluc1 and the oracle emitted a call with a missing argument
  (siluc1's binary printed None). Every compile plane refuses the
  program by name: `main() takes N argument(s); the program entry calls
  it with none`.
- A module variable named `main` (no `def main`) took the entry point's
  own symbol: `main = 5` + `print(main)` was refused by pybuild with the
  bare text `main`, and siluc1's binary died with SIGBUS. The variable
  is renamed to `__silu_main_var` in the IR - every read and every
  binding of the identifier, inside functions too, the way a user
  `def main` takes `__silu_user_main` (a parameter of a function of
  that name is renamed with its keyword, so the function stays
  consistent; a field, a method and a record constructor's keyword of
  that name are untouched). It may be assigned a literal and augmented;
  any other binding (`main = g`, `main = x`, a for, a comprehension or
  a tuple target) is refused by name: the interpreter calls whatever
  `main` holds when the module ends, these planes only call a `def main`.
- A function name rebound by a module-level assignment (`def f() ...`
  then `f = 5`) made the function's definition vanish and `f()` jumped
  into the data: refused by name, `a function name cannot be rebound by
  an assignment: 'f'`.
The Rust oracle emits the entry slot by slot like siluc1 and runs the
same name pass. It refuses a program that calls `main()` itself (`a
call of main() written in the program: its call sites are not renamed
here, so it would call the program entry itself`): it does not rename
those call sites, and they were a call of the entry point itself - the
binary died with SIGSEGV on `main()` at module level as on `main()`
inside a function. The Python planes rename them and answer like the
interpreter (the entry calls main once more, so it runs twice).
New gate `tests/test_wave8_entry_exit_code.py`: 605 tests, expected
values from the reference interpreter at test time, both typed planes,
oracle bytes, real ASan for every box tag, structural assertions.
Still open: a module variable that takes the name of a runtime or libc
symbol (`printf = 5`) is the same collision - pybuild refuses with the
bare name, siluc1 builds a binary that dies when the symbol is used;
and the ir2c C backend answers 0 for `-> object: return 7` and
`return True`.
Runtime: the string predicates of an empty string on a boxed value
answer False (`silu/pyobj_runtime.py`, `_emit_str_pred`; runtime snapshot
556,554 -> 556,560 B, the corpus `.ll` files byte-identical in user
code). `"".isalpha()`, `"".isspace()` and `"".isdigit()` printed True on
both converter planes whenever the string was a dynamic value - a loop
variable over `object` slots, an element of a dynamic list, a dict
value: the emitter sent the empty case to the block that answers True,
under a docstring saying "empty -> False". A typed `str` slot was right
(it has its own emitters). The empty case now goes to the False block.
`docs/python_differences.md` records what stays of these three
predicates: they classify ASCII exactly and non-ASCII text by rule of
thumb, and the two paths of one compiler disagree - a letter to a typed
`str` slot, none of the three to a boxed value and to the C backend
(which also refuses `isspace`); the interpreter follows CPython. Found
by a 2,270-program construct sweep against CPython. New
`tests/test_wave8_pred_empty.py` (31 tests and 8 strict xfails for that
boundary; 18 of the tests are red on the previous runtime).
Reference interpreter: a star item in a sequence pattern matches as it
does in CPython (`silu/interpreter.py`). `case [a, *b]` never matched a
subject with another length than the pattern's item count - the star
item was counted as one item and `len(subject) == len(patterns)` was
required, so `match [1, 2, 3]` fell through to `case _` where CPython
binds `a = 1`, `b = [2, 3]` (found by a 2,270-program construct sweep
against CPython: 8 of 12 star variants wrong on the reference plane; the
compiled planes refuse a sequence pattern on a dynamic subject). The
items before the star now match from the left, the items after it from
the right, and the star takes what is left as a new list; a bare `*_`
discards it. `docs/python_differences.md` states what each plane accepts
of `match` and records a boundary that stays: on the interpreter
`__name__` is `__main__` in an imported file too (imports are inlined
into one global environment), so a main guard written in an imported
module runs there. New `tests/test_wave8_interp_match.py` (17 programs
against CPython at test time; the 11 star ones are red on the previous
interpreter).
Converter: statements below a `raise` at module level no longer make IR
clang refuses (`silu/typed_codegen.py`, `silu/silu_ir_to_llvm.py`). The
raise ends its block with `exit(1)` + `unreachable`, and the module's
loop converted the statements below into that same, terminated, block
(`expected instruction opcode`) - a print, an assignment or a `def`
below a `raise SystemExit(...)`, on both converter planes. They are now
converted in a block no edge reaches (`mod_dead`): the module stays
well formed and whatever they register is still registered (a class
defined below the raise is known to a function defined above it), and
nothing of it runs - the exit code and the output before the raise are
CPython's. A program whose last statement is the raise emits the IR it
always did. The Rust oracle keeps refusing any module-level `raise`
(`unsupported in R2 milestone: raise target`). Found by a
2,270-program construct sweep against CPython. New
`tests/test_wave8_raise_then_statement.py` (25 tests: 11 programs on
both converter planes, no instruction below a terminator in any block
of `main`; 16 of them are red on the previous converter).
Runtime: a string inside a printed container is printed as its repr
(`silu/pyobj_runtime.py`; runtime snapshot 550,730 -> 556,554 B, the
corpus `.ll` files byte-identical in user code). `print(["it's",
"a\nb"])` printed `['it's', 'a` + a real newline + `b']` on both
converter planes - the element went out between two single quotes as it
stood - where CPython prints `["it's", 'a\nb']`. Every container was
affected (a typed `list[str]`, a dynamic list, the keys and values of a
dict, a tuple, a set, nested ones), while `repr(xs)`, `str(xs)` and
`f"{xs}"` were right: they build the repr as a value through
`pyobj_repr_value`, whose string case picks the wrap quote and escapes
the body, and the printer of a container's elements (`pyobj_repr_print`)
had a string case of its own. The escape walk is now one emitter for
both sinks (`_emit_repr_body_walk`): appended to a rawstr accumulator
for `rawstr_repr_escape`, written to stdout by the new
`pyobj_repr_print_body`; `pyobj_repr_print` picks the wrap quote with
the same `pyobj_repr_dquote`. The plain bytes between two escapes go
out as one piece (they used to go one byte at a time). Found by a
2,270-program construct sweep against CPython; the reference interpreter
and the C backend were right. Still a boundary, the same on the repr()
path: a non-ASCII character CPython's repr escapes as not printable
(U+00A0) goes out as it stands - the runtime has no Unicode category
tables (pinned as a strict xfail). `tests/test_wave8_print_repr.py`
(48 tests: 24 strings in 17 container shapes on both converter planes,
the runtime's shape on both planes, real ASan; 36 of them are red on
the previous runtime).
C backend (`selfhost/ir2c.si`): a dynamic list handed to a typed list
parameter is the caller's list again. `def g(ys: list[int]): ys.append(1)`
called as `g(a)` with `a = []` printed `[]` where CPython prints `[1]`
(wave 7 fixed the typed planes and left this to ir2c's own analysis).
The call unboxed the list into a fresh typed copy - the C was
`fn_g(obj_as_list_int(v_a))` - so the callee changed the copy and nothing
went back: 74 silent wrong answers in a 94-probe family, on every element
kind and wherever the call stood (in a function, through an untyped
parameter, in a loop, by keyword, as an operand, through a forwarding or a
recursive callee).
- A callee that only reads the parameter keeps the code it always had.
- After a call of a callee that changes it, the copy is written back INTO
  the caller's box (`plist_writeback_int/bool/float/str`): the same List,
  so a second name for the list and a container holding it see the
  change. A slot keeps its element box while it holds that slot's value.
  What a function does to each of its typed container parameters is read
  from its body (reads it / changes it in place / lets the copy outlive
  the call or uses it in a form the walk cannot read), following the
  names bound to the parameter, closed to a fixed point over forwarded
  calls.
- Refused by name at compile time - correct Python, and each refusal is
  asserted: a callee that lets its copy outlive the call (returns it,
  stores it in a field, hands it to a function that keeps it), where
  Python has one list; and a callee that changes it although it may meet
  the caller's list a second time - through a module variable, an
  instance field, another dynamic parameter, or a function it calls that
  reads one. Between two views of one object the order of the changes
  could not be kept. Whether a function can meet one is found by
  converting every body once more in discovery mode and noting each
  dynamic value it evaluates.
- Checked at run time, because which lists are the same is not known at
  compile time: one dynamic list for two typed list parameters of a call
  that changes one of them stops before the call, and so does a box that
  only wraps a list owned elsewhere - a JSON node's element array
  (`pjv`) or the List of a typed value (`plist_wrap`; both mark the box).
  Without that stop the write-back stored boxes among typed slots (a
  SEGV under ASan).
The family goes from 74 wrong answers to 2, and from 14 matching to 71:
of the 74, 57 are right, 12 are refused by name and 4 stop at run time.
(One program that was answered right is refused as well: a callee that
rebinds its parameter in a branch and returns it.) The 25
benchmarks' C is byte-identical; converting them is about 5% slower
(one more discovery pass per function body). The battery's ir2c plane
keeps 0 silent wrong answers, and no battery baseline entry is gained or
lost.
`tests/test_ir2c_semantics.py` adds 8 programs, 2 record-class programs,
8 compile-time refusals and 2 run-time refusals (72 -> 92 tests).
Runtime: overwriting the value of an existing key of a dynamic dict no
longer rehashes the table (`silu/pyobj_runtime.py`, `dict_set`; the
runtime snapshot 551,968 -> 550,730 B, the corpus `.ll` files
byte-identical in user code). `for k in d: d[k] = d[k] * 10` died with
`RuntimeError: dictionary modified during iteration` on both converter
planes whenever the dict had 2, 5, 10, 21, 42, ... entries - the sizes
at which a hash table stands right after a growth. The load check
(`(used + 1) * 3 > cap * 2`) ran before the probe, so at the threshold
every store called `dict_rehash`, which builds a new entries array, and
the loop's watchdog reports a moved entries array as it should. The
check now runs on a miss of the probe alone: an insert still grows the
table before it places the new key, an overwrite leaves the entries
where they are, and the size guard is unchanged (a key inserted or
deleted under a loop over the dict still stops the loop). Found by a
2,270-program construct sweep against CPython; the reference interpreter
and the C backend were right all along. New
`tests/test_wave8_dict_overwrite.py` (111 tests: sizes 1..24 and past
the following growths on both converter planes, the guarded shapes, the
IR shape of `dict_set` on both planes, real ASan; 52 of them are red on
the previous converter).
Converter & runtime: five silent wrong answers at builtin and method
argument boundaries (`silu/typed_codegen.py`, `silu/typed_call.py`,
`silu/pyobj_runtime.py` and the Rust oracle
`reference/rust/src/bin/silu-conv.rs`; the 36 corpus `.ll` files are
byte-identical in user code; snapshot 540,946 -> 551,968 B):
- `print([1, 2] in {"a": 1})` printed False (and `not in` True): the
  dynamic dict probe hashed the box's payload word (a list's length).
  `pyobj_hash_key` raises CPython's `TypeError: unhashable type: 'list'`
  for a list, dict or set needle, recursively through a tuple's elements
  - the first instruction of `dict_find_probe`, of the set case of `in`
  and of `set.discard`. A typed dict checks a dynamic needle the same
  way; a statically known one is refused at compile time with the same
  text. A str-constant needle of a typed dict emits nothing extra.
- `xs.pop(None)` printed the last element (the None box is the null
  pointer the uniform ABI pads an omitted argument with) and
  `xs.insert(None, 9)` died reading it: `pyobj_int_arg` raises
  `TypeError: '<type>' object cannot be interpreted as an integer`.
  `dict.pop(None)` answers `KeyError: None`. The pop and update
  dispatches are told how many arguments the call supplied, so
  `d.update(None)` on a dict or a set is a TypeError instead of a silent
  no-op. The pop of a dynamic list names its IndexError as CPython does
  (`[1].pop(5)` said "pop from empty list").
- `dict(1)` printed `{}`: `dict_update` validates its source (a mapping,
  or an iterable of pairs) with CPython's texts; `dict(None)` is refused
  at compile time.
- None as a slice bound means an open end on typed and dynamic lists and
  strings, with and without a step, and a None step means step 1
  (`xs[::None]`, and `xs[::n]` with `n = None`: both used to raise
  `TypeError: expected an int value`); a float or str bound or step is
  refused at compile time with CPython's text (`xs[1.0:2]` used to answer
  `xs[1:2]`, and `d[s[0:2:1.0]]` used to read the `1.0` as `1`); a
  dynamic step of another kind raises CPython's TypeError at run time.
- `f = mk; g = f; print(f == g, f != g)` printed `False True` for a
  function held by dynamic names: `pyobj_fn_eq` answers the identity of
  the function the two boxes denote (and of the bound receiver).
The Rust oracle mirrors the step rule and no longer ignores a slice's
step in a dict-key view or a str-field slice (`d[dna[1:4:2]]` read the
key `dna[1:4]`; `self.src[1:4:2]` answered `self.src[1:4]`). New gate
`tests/test_wave7_args.py`: 454 tests over 281 programs, both typed
planes, expected values from CPython at test time, real ASan,
structural assertions. Found while probing and still open (none is
asserted as right): a dynamic dict stores a None key but prints itself
as `{}`; two function values compared through their direct names are a
compile-time refusal (`cannot coerce func:a to i64`); the arity messages
of `pop` / `dict` are worded differently from CPython's; in the Rust
oracle `k: object = {}` keeps the raw dict.

The wasm backend (`selfhost/wasm_backend.si`) runs the program's entry.
After the module's statements `$silu_main` calls `main()` with no
arguments, as the native planes do, and its int answer is the process
exit code - the low 8 bits the OS reports, so `return -1` exits 255
and `return 256` exits 0. A bool answer is 1 or 0 (`True` is 1, as on
the native planes and in the interpreter; the backend refused a bool
main while those planes disagreed on it). Anything else main answers
(no return statement, None, a float, a str, a container) exits 0, and
a module that calls `main()` itself runs it twice. The backend used to run the
module statements only: `def main(): print(1); return 3` printed
nothing and exited 0 where the interpreter and a native build print
`1` and exit 3, and no gate noticed - every `wasm/examples/*.si` was
a script without main. A module without main still emits byte-identical
WAT (the 30 examples and 25 benchmarks, compared before and after). A
main the backend cannot call exactly is a compile-time refusal
(`wasm_backend refuse: <reason> (line N)`, exit 3, no WAT): one that
takes parameters; one whose name the module binds again at module
level; one defined inside a control-flow statement at module level
(only a top-level definition becomes a function there); and, when the
program defines a class, one whose answer is not an int by
construction (an int literal, `len()`, arithmetic over them) - a
record is an opaque pointer in an i64 slot with the same kind as an
int, and a first version of this change answered a record's address
as the exit code. The tree interpreter `selfhost/ir_interp.si` runs
module statements only; it used to skip `main()` in silence and exit
0, and now refuses a program that defines `main()` before any output
(`ir_interp bail: the entry main() is outside this interpreter's
subset ...`). Three examples with a `.interp` sidecar joined
`wasm/examples/`: `main_entry.si` (module code first, an explicit and
the implicit call, no return statement), `main_exit_code.si` (an
annotated int answer, exits 3) and `main_str_answer.si` (a str answer,
exits 0). `wasm/test_backend.mjs` compares an example that has a
`.interp` sidecar with the silu reference interpreter on its exit code
as well as its output (every other example still has to exit 0), and
gained 7 refusal probes and 9 entry probes whose reference is the
interpreter (`return -1` is 255, `return 256` is 0, str / float / None
answers exit 0); the three examples are `INTERP_LOUD` in
`wasm/test_run.mjs`. Found while probing and still open: on the typed
planes (pybuild, siluc1) an unannotated main whose answer is a call, a
`len()` or a module global exits 0 whatever the value (`return
fib(7)`, `return len(xs)`, `return x`: the function's answer is boxed
and the entry reads only an i32 / i64 one), where the interpreter and
the C backend exit with the value.

Converter & runtime: a typed and a dynamic container that cross at a
call are one object again (`silu/typed_codegen.py`, its self-hosted twin
regenerated, `silu/typed_call.py` and the Rust oracle
`reference/rust/src/bin/silu-conv.rs`; the 36 corpus `.ll` files are
byte-identical in user code). On the compiled planes
`def g(xs): xs.append(1)` called as `g(a)` with `a: list[int] = []`
appended to a COPY (`pylist_to_rawlist` copies in, `rawlist_to_pylist`
copies out) and printed `[]` where CPython prints `[1]`:
- A callee that only reads the parameter keeps the code it always had.
- A callee that changes it gets its copy written back INTO the caller's
  object after the call, in place: `pylist_replace_from_rawlist[_str]`
  (dynamic -> typed), `rawlist_replace_from_pylist[_f64|_str]` and
  `rawdict_replace_from_pydict_int|_str` (typed -> dynamic), all in the
  runtime prefix before `pyobj_pow` (snapshot 516,322 -> 540,946 B).
- A `list[Class]` takes only instances of its class back: the list
  copy-back carries the elements' class id and the text of its refusal,
  and raises `TypeError: expected an instance of <class>` for anything
  else. An int a callee appended to a `list[C]` used to be stored as an
  element's word, and the next field read dereferenced it (SIGSEGV on
  both typed planes).
- Refused at compile time, naming function, parameter and argument: a
  callee that gives the copy out of the call, or that reaches the
  caller's object a second time - to change it, or to read it after the
  change - through another parameter, a module-level name, an instance
  field of the same kind or an object the walk cannot place.
- The second-time rules do not apply to an OWN argument, one nobody else
  can reach: an expression that built it (a literal, a comprehension, a
  slice, a concatenation, a builtin's new container), or a name whose
  every assignment is such an expression and which never gave its object
  away. So `g(a, b)` with two lists the module built itself compiles when
  the callee changes both, as does a callee that appends to its parameter
  and to a module-level typed container or an instance field of the same
  kind; `g(a, a)`, `g(acc)` when the callee changes `acc`,
  `b: list[int] = acc; g(b)` and `def h(a: list[int]): g(a)` stay refused.
- Of several applicable refusals the first is taken in a fixed order
  (a parameter by position, a module-level name by name, an instance-field
  kind by kind), so both Python planes and the oracle print the same
  message.
- Also fixed on the way: a callee that changed its copy and then read the
  caller's object through another parameter, a module-level name, a field
  or an unplaced object answered stale values (the walk logs its events
  in order and the closure replays them).
Tests: `tests/test_wave7_alias_call.py` (356).
The refusal of a function with a DYNAMIC parameter or local under the
name of a module-level typed list or dict that this work added to the
Rust oracle (`ee95000`) is gone again: its container dispatches now ask
the function's own value first for such a name - see "Scope: a name a
function rebinds is never the module's object" at the top of this
section.

Converter: the elements of a `list[Class]` are instances, and class
records are checked facts (`silu/typed_codegen.py`, `silu/typed_expr.py`,
`silu/typed_call.py`, `silu/typed_match.py`; 36 corpus `.ll` files
byte-identical in user code):
- An element of a `list[C]` (`xs[i]`, `xs.pop()`, a name bound from
  either, a comprehension target, a loop variable) is an instance of `C`
  to every consumer. An instance under a binary, shift, bitwise, power or
  augmented operator, or unary minus, is CPython's TypeError at compile
  time with the class named (`unsupported operand type(s) for +: 'C' and
  'int'`). Before, the element's i64 representation was computed with and
  printed as its heap address (`xl[0] + 1` printed `5047868593`).
- `print(xl[0])` prints `<unknown object>` instead of the address; an
  element used as an int (`xs.append(xl[0])` into a `list[int]`,
  `range(xl[0])`, `xs[xl[0]]`, `int(xl[0])`, `len(xl[0])`) is refused at
  compile time; `isinstance(xl[0], C)` is decided at compile time;
  `c == 1.5` is `False` and `c != 1.5` is `True`.
- The element class is enforced where a value enters a `list[C]`. A
  literal, `xs[i] = v`, `append` and `[x] * n` refuse a value that is
  statically not a `C` (`cannot coerce i64 to instance:C`); a dynamic
  value is checked at run time (`TypeError: expected an instance of C`,
  an instance of another class included); `xs += v` takes a list literal
  of `C` instances or another `list[C]`. A dynamic list passed to a
  `list[C]` parameter, bound to a `list[C]` name or returned from a
  `-> list[C]` function is converted element by element with the same
  check.
- A class record follows its binding exactly: `t = xl[0]; t = 7; t.x` and
  `xl = [8]; xl[0].x` are compile-time errors instead of SIGSEGV; a for
  target, a tuple assignment, a match capture and a comprehension target
  all replace or drop the record.
- A dynamic value enters a slot declared with a class (a name `c: C`, an
  instance field, a parameter `p: C`, a `-> C` return, a loop variable)
  only as an instance of that class. The tag-only unbox accepted an
  instance of another class, and the next field read went through the
  wrong record (ASan heap-buffer-overflow read on `c: C = pick(D(1));
  c.y`).
- A `list[C]` that crosses into the dynamic world (`print(xl)`,
  `ys = xl`, `f(xl)` for an object parameter, `xl + [C(3)]`) is a list of
  its instances.
- An attribute read on a name of a known scalar or str kind is CPython's
  text (`'int' object has no attribute 'nope'`).
- Still refused by name although CPython runs the program: slicing a
  `list[C]`, `insert` / `extend` on a typed list, a typed `list[int]`
  where a `list[C]` is expected, an instance word for a parameter the
  inference typed as int.
- The Rust oracle bails (exit 3) instead of emitting crashing code for
  every instance-operand shape: `c + s`, `int(c)`, `float(c)`, `str(c)`,
  dynamic operators, dict literal keys and values, str slot init and
  assignment, attribute assignment into a field of another type,
  typed-list append of an instance, dynamic subscript keys and values,
  membership items, an int for a class parameter.
- `selfhost/ir2c.si`, the one program outside the gates that unboxes
  into instance slots, changes by design. New gate
  `tests/test_wave7_inst_elem.py`: 361 programs, real ASan on 35 of them
  on both planes.

Runtime and CI, after the first Linux run of the wave-7 tests:
- The overflow message of a float `**` is formatted with the host C
  library's `strerror(34)` now (`float_pow_checked` in
  `silu/typed_codegen.py`, `f64_pow` in `selfhost/ir2c.si`). The text
  used to be spelled as macOS's ('Result too large'), so on a Linux host
  the planes said something else than the CPython next to them
  ('Numerical result out of range'). Same text on macOS; the prefix
  snapshot grew 516,155 -> 516,322 B.
- CI: the fast job's timeout went 45 -> 75 minutes. Waves 3-7 added
  about 2,300 dual-plane tests (2,369 -> 6,119); four runs had stopped
  at the cap, which GitHub reports as "cancelled" with no failing test
  in the log.
- CI: the fast layer runs in two shards on two runners at once (the
  test files alternate between them) instead of a third raise of the
  cap: `5b633ce` took 64 of the 75 minutes on one runner (6,568 tests),
  and every nightly wave adds a few hundred more.

Fixed three more wrong answers of the dynamic layer - the boxed `**`,
`&`/`|`/`^` of two bool boxes and unary minus of INT64_MIN - the same
on both converters (`silu build` and `siluc1`), in `silu/typed_expr.py`,
`silu/typed_codegen.py` and `silu/pyobj_runtime.py` (36 corpus `.ll`
files byte-identical in user code):
- The boxed `**` computed every pair through the double and kept the int
  box whenever the result "looked integral": `x: object = 3; x ** 37`
  printed 450283905890997376 for ...363, `2 ** 63` saturated to
  INT64_MAX, `2 ** 64` printed 1.8446744073709552e+19, and `1 ** -1`
  printed `1`. `pyobj_pow` now dispatches on the tags. Both boxes int or
  bool and the exponent not negative is the exact integer pow: the new
  runtime function `int_pow_checked` is the typed path's own loop
  (`_emit_int_pow_loop`, shared with `_int_pow_loop`: exponentiation by
  squaring on i64, every product through llvm.smul.with.overflow), so a
  result outside i64 (`2 ** 63`, `(-2) ** 64`, a run-time exponent too)
  is the typed planes' loud `OverflowError: integer overflow in mul`,
  never a made-up number. Everything else - a float box on either side,
  or a negative exponent - is the checked float pow in a float box, with
  the typed planes' three messages (`int ** negative int` is a float in
  CPython: `2 ** -1` is 0.5 and `1 ** -1` is 1.0).
- `&`/`|`/`^` of two bool BOXES answered an int on every dynamic path
  (`o: object = True; o & o` printed `1`, `a = True; a &= True` printed
  `1`, `xs[0] &= xs[1]` stored `0`): `pyobj_bitand` / `pyobj_bitor` /
  `pyobj_bitxor` boxed the i64 result with `create_int`. Two bool boxes
  now answer the bool singleton; with an int on either side the result
  is an int, like every shift and like `+ - * //` of two bools.
- Unary minus of INT64_MIN wrapped (`x: object = -9223372036854775808;
  print(-x)` printed -9223372036854775808; CPython prints
  9223372036854775808): the int arm of `_create_unary_minus` computed
  `sub i64 0, v`. It is now the typed arm's check: llvm.ssub.with.overflow
  and a loud `OverflowError: integer overflow in sub`. The emitter also
  serves the opt-in dynamic backend (`SiluToLLVMConverter`, which has no
  typed mixin), so the check is emitted with the runtime's own blocks and
  `_emit_panic`, not with the typed mixin's `_panic_if`.
Runtime functions changed: `int_pow_checked` added; `pyobj_pow`,
`pyobj_bitand`, `pyobj_bitor` and `pyobj_bitxor` modified; the prefix
snapshot grew 513,110 -> 516,155 B (tagged unchanged, 8,881 B). The new
function is emitted before `pyobj_pow`, which stays the last function of
the prefix. No Rust mirror: the oracle bails on every one of these
shapes. Tests: `tests/test_wave7_boxed_arith.py` (265 tests: both typed
planes, values from CPython at test time, real ASan on the new paths,
structural checks that are red on the old converter).
Still open, found while probing: a negative shift count on a dynamic
value is unchecked in the dynamic runtime (`o: object = True; o << -1`
answers -9223372036854775808 on `silu build` and 0 on `siluc1`; CPython
raises `ValueError: negative shift count`); `o & 1.5` says
`TypeError: unsupported operand types for bitand` where CPython names
the operator and both types.

Refused instance operands of the arithmetic / ordering operators and of
unary minus at compile time, with CPython's message, in
`silu/typed_expr.py` and the unary-minus arm of `silu/typed_codegen.py`
(36 corpus `.ll` files byte-identical; no corpus file has the shape, so
the Rust oracle needed no mirror):
- Silu classes are records without operator overloading, so `c + 1`,
  `c << 1`, `c < 1`, `-c` are TypeErrors in CPython. Both typed planes
  computed with the heap ADDRESS: an instance pointer coerces to i64
  (`list[Class]` stores its elements as words) and the integer promote
  took it. `c + 1` printed it, `c < 1` compared it, `-c` negated it,
  `while -c:` looped forever, and `c += 1` / `xl[0] += c` stored a
  corrupted pointer (SIGSEGV on pybuild for the latter). A statically
  known instance operand is now refused with
  `unsupported operand type(s) for +: 'C' and 'int'`,
  `'<' not supported between instances of 'C' and 'int'`,
  `bad operand type for unary -: 'C'` - the class named, one text on
  pybuild and siluc1. "Statically known" is the instance kind, or a node
  whose class is on record (an element of a `list[C]`, a call with a
  recorded return class: `-xl[0]`, `xl[0] < 1`, `-mk()`).
- Unchanged on purpose: `==` / `!=` / `is` / `is not` on instances,
  every operator on a field (`c.x + 1`, `c.x < 2`, `-c.x`), instances
  passed to functions; an operand that is only dynamic keeps the
  run-time path. The None literal next to an instance is named by its
  class now too (`'C' and 'NoneType'`, was `'object'`).
- Documented Silu wording: a dynamic operand is named `object`; an
  augmented assignment names the plain operator (`+` where CPython says
  `+=`); `**` and a string LITERAL under `+` are refused by the kind
  coercion with its own text.
- Known limitation: the class of an i64 word (a `list[Class]` element,
  a name bound from one) is a declaration, not a checked fact - an int
  stored there is still refused as the declared class under an ordering
  operator or unary minus.
- Still open (strict xfail pins): `xl[0] + 1` and a comprehension
  target over a `list[Class]` are i64 words where the BINARY operator
  has no node - still the address.
New gate `tests/test_wave6_inst_ops.py`: 568 tests over 229 programs
(CPython's text at run time, both typed planes, the reference
interpreter, real ASan on both planes); 289 of them are red on the
previous commit.

Fixed four wrong answers of the compiled planes around `**`, unary
minus and the bool bitwise operators, in `silu/typed_codegen.py`,
`silu/typed_expr.py` and `silu/pyobj_runtime.py` (36 corpus `.ll` files
byte-identical in user code on both converters):
- `pyobj_pow` read the tag words of its two boxes and then ignored them
  while it loaded the payload of any box as two doubles: `print([1, 2] **
  [1, 2])` printed `4.0`, `print("a" ** 2)` `1.0`, `print(2 ** "a")`
  `2.0` where CPython raises `TypeError: unsupported operand type(s) for
  ** or pow(): 'list' and 'list'`, and a None operand (a null box)
  crashed reading the tag word. `pyobj_pow_check`, the first instruction
  of `pyobj_pow`, validates both operands before any payload is loaded,
  in the shape of the unboxers: a null box or a tag that is not
  int/float/bool panics with CPython's message and the two type names
  (`pyobj_type_name` / `pyobj_panic_fmt`; `'NoneType'` for a null box).
  No other runtime function gained a null check.
- `bool **` answered a float (`True ** 1` printed `1.0`, `2 ** True`
  `2.0`, `False ** 0` `1.0`): a bool is an int in Python, so `**` takes
  the integer path for bool operands. A constant negative exponent keeps
  CPython's float answer (`True ** -1` is `1.0`); a negative run-time
  exponent stays the integer path's loud `int pow with negative
  exponent`, like `2 ** n`.
- unary minus on a non-number printed None (`print(-[1, 2])`) and a None
  operand crashed: the error block of `_create_unary_minus` branched to
  the merge with a null result. It now panics `TypeError: bad operand
  type for unary -: '<type>'`, and the null test comes before the tag
  word is read.
- `&`/`|`/`^` of two bools answered an int (`True & True` printed `1`):
  the integer path promoted the pair to i64 first. Two bools now answer
  a bool; with an int on either side the result is an int (`True & 3` is
  `1`) and so is every shift.
Runtime functions changed: `pyobj_pow` modified, `pyobj_pow_check`
added; the prefix snapshot grew 511,513 -> 513,110 B (tagged unchanged,
8,881 B). No Rust mirror: the oracle already bails on bool `**`,
non-constant unary minus and `&`/`|`/`^`. Tests:
`tests/test_wave6_pow_unary.py` (241 tests: both typed planes, real
ASan on the passing and panicking paths, structural checks).
Found while probing (all fixed the same day - wave 6 inst-ops and wave 7
above): the dynamic `pyobj_bitand` / `bitor` / `bitxor` answered an int
box for two bools (`a = True; a &= True` printed `1`); unary minus on a
record instance negated the pointer and printed an address-derived
number; the boxed pow computed through a double (`x: object = 3; x ** 37`
printed 450283905890997376 for ...363) and the dynamic unary minus
wrapped on INT64_MIN. `+x`, `~x` and `abs(x)` are compile-time refusals.

Fixed value-kind preservation, container/parameter dynamic promotion,
tuple-vs-list strictness, and dynamic sequence index checks in the C
backend (`selfhost/ir2c.si`):
- Removed silent `int`/`bool -> float` and `bool <-> int` coercions in
  `expect_ty`, `coerce_arg`, and runtime unboxers (`obj_as_i64`/
  `obj_as_bool`/`obj_as_f64`; sequence indices and `range` use
  `obj_as_idx`). Extended multi-pass discovery (`SLOT_OBJ`, `DICT_OBJ`,
  `SLOT_ANN`) so unannotated lists and dicts mutated with another
  element/value kind (including `None`, aliases, globals mutated in
  functions, `append`/`insert`/`+=`/`extend`, `setdefault`, and element
  augmented ops) promote to dynamic `PObj*` / `dict:obj` / `dict:I:obj`,
  while explicitly annotated slots refuse mismatches loudly (including
  `bool` dict keys and mixed list literals into typed `list[T]` slots).
- Fixed unannotated parameter inference (`literal_ty`, `common_type`, and
  call-site discovery in `discover_rets`) to preserve `bool`, `None`,
  `tuple`, and mixed call-site/expression/keyword argument kinds instead
  of folding them into `int` or passing `NULL` into raw `List*` (fixing
  the `p(None) in p([1])` SIGSEGV); fixed `membership_te` for dynamic
  needles against typed lists and `pget` on non-subscriptable boxes.
- Distinguished `"tuple"` from `"obj"` at compile time and tightened
  `obj_as_list_*` to tag 5 (list) only, refusing tuple-into-`list[T]`
  coercion loudly instead of reinterpreting `(1, 2)` as `[1, 2]`.
- Routed `obj`/`tuple`/`list`/`str` subscripting, stores, slice bounds,
  and `pop`/`insert` indices through `seq_idx_te` (fixing invalid C on
  `xs = []; xs['ab']` and `t = (10, 20, 30); t['ab']` and silent
  float/None truncation); fixed cross-numeric list equality
  (`[1, 2] == [1.0, 2.0]`), unary `+/-` on `bool`, self-extend loops
  (`xs += xs`), `eval_once` on `none`, and `list.count`/`index`/`remove`
  argument typing on `list:str`/`list:float`.
- Dropped 4 newly-`MATCH` `ir2c` entries from
  `tools/probe_battery_baseline.json` and added 110 tests (including real
  ASan checks) in `tests/test_wave5_ir2c_kinds.py`.

Refused two families of invalid programs at compile time with CPython's
message, in `silu/typed_codegen.py` / `silu/typed_expr.py` (36 corpus `.ll`
files byte-identical):
- The None LITERAL as a dynamic operand: `None + 1`, `1 + None`, the other
  binary operators and `**`, `-None`, `1 in None`, `for x in None`,
  `None[0]`, `None[0] = 1`, `None[0] += 1` (all SIGSEGV/SIGTRAP before) and
  `None < 1` (silently False before). The check is on the IR node
  (`_is_none_node`), so run-time attribute errors on None are unchanged.
  None as a value is legal everywhere. A None that is only a run-time
  value is unchanged (still the reserved null-pointer entry-check item).
- A float key on a typed str/list subscript (read, write, aug: `s[1.0]`
  answered 'b', `xs[1.0] += 5` answered [10, 25, 30]) and the None literal
  as a key of a str-keyed typed dict — mirrored in the Rust oracle
  (`d[None] = 2` on a `dict[str, int]` stored a key of no bytes).
Added a run-time key check, `pyobj_subscript_key` (`silu/pyobj_runtime.py`):
a non-int/non-bool key on a dynamic list, tuple or str now panics
`TypeError: ... indices must be integers ... not <type>` where it silently
indexed (`xs['ab']` answered 30) or crashed (`xs[None]`). The dict branch
is untouched. Runtime functions changed: `pyobj_subscript`,
`pyobj_subscript_set` modified, `pyobj_subscript_key` added; the prefix
snapshot grew 509,519 -> 511,513 B (tagged unchanged, 8,881 B).
Tests: `tests/test_wave5_none_literal.py`,
`tests/test_wave5_subscript_key.py` (293 tests, both typed planes, real
ASan on the key check); the `add_none` / `iterate_none` pins in
`tests/test_asan_open_reports.py` are ordinary tests now.
`docs/python_differences.md` describes the compile-time refusals.

Fixed `for`-loop target kind tracking, container element kind enforcement,
numeric slot boundaries, and LIVE kind-tracking holes in the WASM backend
(`selfhost/wasm_backend.si`):
- Added compile-time refusals (`wasm_backend refuse: <reason> (line N)`,
  exit 3, no WAT emitted) when a `for`-loop target reuses an explicitly
  annotated slot (module-level or function-local, including annotated
  parameters) with a different element kind, and when a module-level
  `ann_assign` re-annotates a module variable that already has a different
  registered kind (preventing `g.ttypes`/`GTYPES` desync).
- Re-typed unannotated `for` targets in every loop arm (`list[int]` and
  int-keyed dicts previously kept stale container kinds, printing `[]`),
  and wired possibly-zero-run `for`/`while` loops and open `match`
  fall-throughs into LIVE tracking; fixed `emit_rest_variants` live-set
  freezing and per-name kind tag indexing in `ktag_store`.
- Stopped silently coercing `int`/`bool` into `list[float]` and
  float-valued `dict` literals, stores, and appends (now traps loudly as
  an unsupported heterogeneous container rather than printing `2.0`),
  kept `int -> float` variable/parameter/return coercion by design, made
  `same_slot` exact for `int`/`bool`/`float`, guarded `.append` on
  non-list receivers and bool defaults on int-dict `.get`, mapped
  `list[bool]` annotations to `lb` in `ann_type`, and fixed a `SIGSEGV`
  in `walk_dirty` on declaration-only annotations inside functions.
- Added gate example `wasm/examples/for_reuse_kinds.si` (synced into
  `wasm/web/index.html` and `INTERP_LOUD` in `wasm/test_run.mjs`) plus
  `REFUSE_PROBES` (10) and `LOUD_TRAP_PROBES` (13) in
  `wasm/test_backend.mjs` (wasm layer 8/8 green).

Fixed comprehension target scope leakage across both implementations
(`silu/typed_codegen.py` + `reference/rust/src/bin/silu-conv.rs`),
eliminated double evaluation of `Json` container literals and missing
lazy tagged-runtime initialization, and hardened the Rust oracle across
B1–B10 + a 1,663-program combinatorial matrix (keeping all 36 corpus
`.ll` files byte-identical across Python, self-hosted `siluc1`, and Rust
`silu-conv` while shrinking `tools/probe_battery_baseline.json` by 3
entries and cutting parity divergences from 37 to 35):
- **Dual-impl comprehension target scoping** (`silu/typed_codegen.py`,
  `reference/rust/src/bin/silu-conv.rs`): retire comprehension-only
  target names on exit so post-comprehension reads fail at compile time
  with `NameError` / `unknown name` (module/function scope, nested/tuple
  targets, `dict_comp`/`set_comp`), while later real bindings reuse the
  existing slot without duplicate symbols (and retired module targets
  receiving their first scalar annotation box cleanly into the slot).
- **Single evaluation for `Json` container literals & lazy tagged
  runtime** (`silu/typed_codegen.py`, `silu/typed_call.py`): add
  `_eval_to_kind` / `_build_json_container` / `_is_container_literal`
  across all 12 eager `_convert_node_to_kind` sites (8 `json_*` builtins
  plus container construction loops) plus direct `Json` assignment and
  statically typed `list[Json]`/`dict[str, Json]` subscript stores; call
  `_ensure_tagged_runtime()` on first `JSON` coercion or container build
  so `json_*` builtins work without a `Json` annotation.
- **Rust oracle IR validity & semantic hardening (B1–B10 + matrix
  sweep)** (`reference/rust/src/bin/silu-conv.rs`): mirror `siluc1`
  byte-for-byte on function-local dynamic `for`-target scalar promotion +
  `pyobj` aug-assign (`list/concat_repeat_extend/rust` REJECT -> MATCH),
  scoped `emit_slice_view` / local `dict[int, int]` stores, single-eval
  `str.join` (closing 2 `join` parity divergences), scoped `enumerate`
  counters + `list[str]` elements, same-kind re-annotations, container
  alias boxing, `dict[str, float]`/`dict[str, int]` coercions, and valid
  function-local class-pattern captures; bail loudly (exit 3) on invalid
  class patterns/guards, bare slice keys on dicts, non-`Json`/mismatched
  typed-dict stores, kind-changing re-annotations, typed loop-target
  collisions, statically-known non-int keys on dynamic sequences, and
  matrix-discovered crash shapes (matrix: `INVALID 44 -> 0`, `CRASH 16 -> 0`).
- Added 130 tests (with real ASan) in `tests/test_wave5_comp_scope.py`
  and 92 tests (including zero-exclusion `llvmlite.binding` IR
  verification over all 445 probe-battery programs) in
  `tests/test_rust_oracle_ir_validity.py`. Removed 3 stale entries and
  updated the `typed_list_index_miss_panics` note in
  `tools/probe_battery_baseline.json`.

Hardened typed-slot bindings, runtime list/instance unboxers, and
module-level re-annotations in `silu/typed_codegen.py` and
`silu/typed_call.py` (regenerating `reference/rust/const_prefix.ll` to
509,519 B; all 36 corpus `.ll` files unchanged outside the 3 list
unboxer runtime functions and 0 user-function bytes changed):
- `pylist_to_rawlist`, `pylist_to_rawlist_f64`, and
  `pylist_to_rawlist_str`: mirror `_emit_unbox_int` by checking for null
  and `tag == 4` on the outer box (`TypeError: expected a list`), and
  validate element tags (`int`/`bool`/`instance` for `rawlist_i64`,
  `float` or widened `int`/`bool` for `rawlist_f64`, panicking
  `TypeError: expected an int value` / `expected a float value`),
  eliminating SIGSEGVs on dicts/strings/None and silent corruption of
  tuples and mixed lists.
- `pyobj_unwrap_instance` (lazy helper in `_unbox`): keep `None`
  passing through as a null instance pointer while validating `tag == 6`
  on non-null boxes (`TypeError: expected an instance`).
- `_coerce`, `_unbox`, `_literal_shape` / `_refuse_known_kind`, and
  `_is_instance_word` / `_refuse_int_word`: unify refusal exceptions to
  `TypeError`; refuse statically known incompatible literals/names
  (`dict`, `tuple`, `set`, `str`, scalars) into typed container slots
  and non-word `i64` expressions into instance slots (including call
  arguments in `silu/typed_call.py`) at compile time.
- `_bind_loop_var`: refuse dynamic (`obj`) loop elements bound into
  explicitly annotated `rawlist_*` / `rawdict_*` slots at compile time
  with `TypeError: for-loop target '<name>' has type <kind>; cannot assign obj`.
- `_declare_var` and `_conv_assign`: refuse module-level kind-changing
  re-annotations cleanly on both `pybuild` and `siluc1`
  (`TypeError: name '<name>' already holds a value of kind <old> and
  cannot be redeclared as <new>`), while preserving same-kind
  re-annotations, instance-class refinements, and function-level
  re-annotations; guard the `ch = s[i]` fast arm at module scope when
  `ch` already holds another kind.
- Added 184 tests (including real ASan across both `pybuild` and
  `siluc1`) in `tests/test_wave5_typed_slots.py`.

Fixed membership evaluation order, cross-type membership soundness,
counting-idiom fusion guards, and subscript-assignment evaluation order
across `silu/typed_codegen.py` and `reference/rust/src/bin/silu-conv.rs`
(keeping all 36 corpus `.ll` files byte-identical across Python,
self-hosted `siluc1`, and Rust `silu-conv`, with `wordcount.si` and
`knucleotide.si` 0 bytes changed):
- `_typed_contains` and Rust `emit_membership`: evaluate item before
  container (preserving bounded str-slice views on str-keyed rawdict
  names); handle cross-type membership soundly across `list[int]`,
  `list[float]`, `list[str]`, `dict[int, ...]`, `dict[str, ...]`, and
  dynamic `object` items (`F64` into int domains checks finite +
  `[-2^63, 2^63)` + `sitofp(fptosi(x)) == x`, `OBJ` checks null +
  PyObject tag, mismatched static kinds emit `const i1 0`, `RAWSTR`
  containers keep CPython `TypeError`).
- Counting-idiom fusion (`_is_counting_idiom`, `_pure_assign_operand`
  and Rust mirror): restrict `rawdict_*_entry` fusion to `I64`/`F64`
  value kinds, valid arithmetic ops, no kwargs, plain-name targets, and
  pure operands (preserving `dna[i:i+k]` slice keys).
- Subscript assignment (`_conv_subscript_assign` and Rust
  `conv_subscript_assign`): evaluate `val -> obj -> idx` across all
  typed and dynamic arms, eagerly copying `RAWSTR` values before key
  evaluation so mid-assignment mutations cannot cause use-after-free.
- Added 208 tests (including real ASan and `siluc1` vs `silu-conv`
  byte parity) in `tests/test_wave4_eval_order.py`.

Fixed chained assignment (`multi_assign`) semantics in `silu/typed_codegen.py`
and `silu/ir_interpreter.py` (keeping all 36 corpus `.ll` files
byte-identical):
- Evaluate the shared RHS once before any target expression (subscript
  index, attribute receiver), then bind targets left-to-right while
  preserving `_bind_checks`-inserted `mark_bound` entries in place.
- Alias mutable containers (`list`, `dict`, typed raw containers) and
  class instances (including `i64`-word instance-list elements) across
  all targets, while preserving owned value semantics for `RAWSTR` and
  char-pool views (`rawstr_free` + null-store on the temporary slot after
  all targets bind, zero leaks in loops and zero double-frees under ASan).
- Preserve direct pass-through for compile-time `funcref` and `None`
  literals, box module-level `func:` values once, and remove the dead
  duplicate `if op in ("import", "from_import"):` handler in
  `silu/typed_codegen.py`.
- Updated `IRInterpreter._execute_multi_assign` and
  `tests/test_ir_interpreter.py::test_multiple_assignment_with_list` to
  match CPython aliasing, and added 69 tests (including real ASan and
  zero in-loop `alloca` checks) in `tests/test_multi_assign.py`.

Hoisted all non-entry `alloca`s and fixed two invalid-IR bugs in the
dynamic backend (`silu/silu_ir_to_llvm.py`), keeping typed-plane and
self-hosted corpus `.ll` output 36/36 byte-identical:
- Added `SiluToLLVMConverter._entry_alloca` and hoisted all 7 mid-block
  `alloca` sites (`_convert_list_for_loop`, `assign`, `and`/`or`,
  `for`/`range`, `tuple_assign`) to the entry block, eliminating `-O0`
  in-loop stack overflow and `-O2` `if`/`else` first-assign dominance
  errors.
- Fixed `if_expr` PHI predecessors to record `current_builder.block`
  after converting each branch (handling block-splitting expressions such
  as unary minus and nested `and`/`or`/`if_expr`).
- Fixed `_generate_function_body` to start with a fresh local
  `self.variables = {}` rather than inheriting `main`'s stack `alloca`s.
- Extended `ENTRY_BLOCK_SITES` in `tests/test_ir_invariants.py` to guard
  `silu/silu_ir_to_llvm.py`, and added 4 end-to-end `-O0`/`-O2` CPython
  regression tests in `tests/test_silu_ir_to_llvm.py`.

Fixed 7 verified soundness and evaluation-order bugs across
`silu/typed_expr.py`, `silu/typed_call.py`, and `silu/typed_codegen.py`
while keeping all 36 corpus `.ll` files byte-identical:
- `_typed_shift`: check `ashr(shl(l, r), r) == l` for constant `<<`
  counts in `1..63` and remove the buggy `is_min` exception on runtime
  `<<` so `1 << 63` raises `OverflowError` while `(-1) << 63` stays valid.
- Typed list repetition `[f()] * count`: evaluate and coerce each element
  once before `count`, supporting `list[int]` / `list[float]` / `list[str]`
  / `list[Json]` / `list[Inst]` with single cleanup of owned `rawstr`
  temporaries.
- Dynamic attribute assignment `get_obj().x = get_val()`: evaluate RHS
  before receiver; augmented attribute assignment `get_box().x += delta`
  / `boxes[idx()].x += delta` / `b.x += call()`: evaluate receiver once
  via `_emit_field_read_tv` / `_emit_field_write_tv`.
- Typed dict slice-key view (`_rawstr_key_view_node`): gate the
  `rawstr_slice_parts` fast path on a bare `RAWSTR` variable name so
  compound bases (`d[mk(True)[0:2]]`) evaluate once without leaking temps.
- Keyword argument evaluation order in static calls, dynamic calls, and
  class constructors: evaluate positionals then keyword arguments in
  call-site source order before coercing into parameter/field slots.
- `for` loop target collisions: register `tuple_unpack` targets in
  `_walk_assign_kinds`, box into existing `OBJ` slots across `range` /
  `rawlist` / `rawstr` / `rawdict` / `_bind_loop_var`, and raise
  compile-time `TypeError` for incompatible annotated typed slots.
- Added 37 tests (including real ASan) in `tests/test_wave4_groupA.py`.

Fixed `** 0.5` negative-base semantics and typed dict key-before-value
evaluation order across `silu/typed_expr.py`, `silu/typed_call.py`,
`silu/typed_codegen.py`, and `reference/rust/src/bin/silu-conv.rs`
(keeping all 36 corpus `.ll` files byte-identical across Python,
self-hosted, and Rust):
- `_typed_pow` (`** 0.5` fast path) now guards `llvm.sqrt.f64` with
  `fcmp olt double lf, 0.0` when `checks` is enabled, routing negative
  bases to `float_pow_checked` so finite negative bases raise
  `ValueError` while `(-inf) ** 0.5` returns `+inf` like CPython (and
  `SILU_CHECKS=0` retains direct `llvm.sqrt.f64`). Mirrored byte-for-byte
  in `silu-conv.rs` (`benchmarks/nbody.si` and `benchmarks/spectral.si`
  remain identical across all three converters).
- Typed dict literals (`{k(): v()}` in assignments, class fields, and
  `dict[str, Json]`) and `d.setdefault(k(), v())` now evaluate the key
  expression before the value expression, matching CPython and mirrored
  in `silu-conv.rs` (`benchmarks/dict_ops.si`, `dict_local.si`, and
  `dict_str.si` remain identical). Added 43 tests (including real ASan)
  in `tests/test_wave4_dual_small.py`.

Hardened representation-independence testing in `tests/test_repr_equivalence.py`:
- `_run_siluc1()` now calls `tools.selfhost_build.ensure_siluc()` before
  running so the self-hosted compiler binary is never stale or silently
  skipped when absent.
- Expanded `PAIRS` from 7 to 15 typed-vs-untyped pairs verified against
  CPython on both `pybuild` and `siluc1`, covering `list[float]`/`list[str]`,
  `dict[int, int]`/`dict[str, float]` with `for pair in d.items():`,
  container/`NaN` truthiness, multi-type `isinstance` tuples, mixed
  `if_expr` + `INT64_MAX`/`INT64_MIN`, `str` `*=`/char-pool CoW, `for`/comp
  tuple unpacking, and conditional binding + `match` guards.

Fixed loop and comprehension semantics across `silu/typed_helpers.py`,
`silu/typed_codegen.py`, and `reference/rust/src/bin/silu-conv.rs`:
- Dict loop headers skip the dict fast path when the receiver is a user
  class defining its own `keys`/`values`/`items` method, refuse keyword
  arguments and wrong arity (`d.keys(123)`), refuse non-dict static
  kinds at compile time, check `pyobj_require_tag` for dynamic
  receivers (`[1, 2].keys()`), and avoid double-evaluating direct
  `for k in mk():` rawdict iterables.
- `for pair in d.items():` now builds a tag-9 2-tuple instead of
  dropping the value; mismatched `tuple_unpack` targets on dict,
  `range`, `rawlist`, and `rawstr` loops raise loudly inside the loop
  body (keeping empty iterables as no-ops) instead of silently skipping
  binding.
- Generic `for` loops and comprehensions now emit `pyobj_len_raw(item)`
  length checks (`ValueError: unpacking mismatch`) before tuple
  unpacking, mirrored byte-for-byte in `reference/rust/src/bin/silu-conv.rs`
  (`selfhost/comp_unpack.si` and all 36 corpus modules stay 36/36
  identical). Added 110 tests in `tests/test_wave3_loops.py`.

Fixed five verified soundness and crash bugs in `silu/typed_codegen.py`
(with unknown-type refusal mirrored in `reference/rust/src/bin/silu-conv.rs`)
while keeping all 36 corpus `.ll` files byte-identical:
- `_convert_obj_number`: branch on `tag == 1` (`num_float` vs `num_int`)
  for `int(obj)`, eliminating spurious `OverflowError` on `INT64_MAX` /
  `INT64_MIN`.
- `_to_i1_cond`: use `fcmp une` for typed `F64` truthiness (`float("nan")`
  is truthy), handle `BUF`, `RAWCHAR_VIEW`, `func:`, null-checked
  `RAWLIST_KINDS` / `RAWDICT_KINDS`, and `_is_inst != null` (eliminating
  `if xs:` / `if d:` / `if p:` crashes on `siluc`).
- `_emit_isinstance`: fix multi-type tuple static checks (`in tags`
  instead of `==`/`<=`) and refuse non-name / unknown type names in
  tuples (mirrored in `silu-conv.rs`).
- `if_expr`: use `OBJ` when branch kinds differ instead of coercing
  mixed arms with `F64` to `F64`.
- `_conv_aug_assign` on `RAWSTR`: gate `stream_literal` and append to
  `bin_op == "+"`, support owned `s *= n` via `_store_rawstr`, and raise
  `TypeError` on unsupported operators (`s -= "b"`).
- `tests/test_ir_invariants.py` adds `fcmp une` typed float truthiness
  invariant; `tests/test_wave3_typed.py` adds 52 tests (including real
  ASan on `s *= n`).

The runtime prefix now validates `PyObject` tags and fails loudly instead
of reinterpreting memory: `unbox_int` / `unbox_float` / `unbox_bool`
(rewritten as flat `_emit_unbox_*` runtime emitters in
`silu/typed_codegen.py`) check the `tag` field before loading payload
data (`int` accepts tags 0/3, `float` accepts 1/0/3, `bool` accepts only
3; anything else panics `TypeError`), `pyobj_iter_keys` panics
`TypeError: object is not iterable` on non-iterables instead of
returning an empty list, `pyobj_truthy` uses `fcmp une` so boxed `NaN`
is truthy, and `dict_items_rt` builds tag-9 tuples so `list(d.items())`
matches CPython. `reference/rust/const_prefix.ll` regenerated
(506,376 B). `tests/test_ir_invariants.py` adds 3 runtime IR invariants
and `tests/test_wave3_runtime.py` adds 36 CPython-compared regression
tests.

Fixed eight verified soundness, double-evaluation, and invalid-IR bugs
in `silu/typed_expr.py`, `silu/typed_call.py`, and `silu/typed_match.py`
while keeping all 36 corpus `.ll` files byte-identical:
- `_rawstr_at_eq_fusion`: skip re-evaluation on impure index expressions
  (`_is_pure_index_expr`) so `s[idx()] == "a"` and chained comparisons
  evaluate `idx()` once.
- `_typed_binop`: reject float bitwise/shift operators (`|`, `&`, `^`,
  `<<`, `>>`) with compile-time `TypeError` instead of coercing to int.
- `int()` / `float()`: raise compile-time `TypeError` on typed
  containers and instances instead of silently returning `0` / `0.0`.
- `list[float].pop()` / `list[Json].pop()`: emit `bitcast` / `inttoptr`
  on `rawlist_pop`'s `i64` result.
- Dynamic `__getitem__`: replace wrong `dict_get_or` mapping (returning
  `None` on missing keys) with tag-checked `pyobj_subscript`.
- Dynamic-ABI `RAWLIST_*` parameters: require `arg_tv[0] == expected`
  (eliminating bit-punning and SIGSEGV across `list[T]` kinds).
- `bool`/`all`/`sorted`/`zip`: raise clean `NotImplementedError` unless
  a selfhost `_builtin_*` shim exists; evaluate compound instance
  receivers (`make().get()`) and `",".join(mk())` arguments once.
- `match_singleton` `True`/`False`: compare by boolean identity instead
  of numeric equality (`case True:` no longer matches `1`).
- Added 110 regression tests in `tests/test_typed_soundness.py`.

Fixed five verified discrepancies between the reference interpreter
(`silu interpret`) and CPython: lazy `assert` message evaluation
(`SiluInterpreter.visit_Assert`), exact-length comprehension tuple
unpacking (`_bind_pattern`), propagating `TypeError` for non-type
`isinstance` arg 2 (`Environment._isinstance`), and migrating enums to a
dedicated `SiluEnum` class while removing legacy dict-key `.attr` lookup
(which shadowed `d.get`) and the dead `._fields` fallback. Added 46
CPython-compared regression tests in `tests/test_interpreter_soundness.py`.

Closed six definite-assignment edge cases and four statement-walker
consistency gaps in `silu/typed_codegen.py` (mirrored in
`reference/rust/src/bin/silu-conv.rs`) and pinned them with AST
structural invariants:
- `_flow_stmt` / `_read_nodes` / `_literal_bound_names`: scan
  `aug_assign` RHS for name targets; disqualify mutable non-empty
  literal containers (`list`/`dict`) that mutate or escape (`.clear()`,
  `.pop()`, `del`, calls other than `len`, aliasing) from guaranteeing
  `for` execution; stop propagating `for`-body bindings past loops
  containing `break`/`continue`; scan `match` value patterns
  (`case c.v:`) without treating captures as reads; shadow targets in
  `dict_comp` and `set_comp` as well as `list_comp`.
- Shared `self._check_name_read(name_node)` wired into `_conv_assign`'s
  `ch = s[i]` and `s = s + rhs` fast paths, `_conv_aug_assign`, and
  `silu/typed_call.py`'s `_funcref_var` / `_call_obj_var` (also
  covering late-bound module funcref calls).
- Statement walkers `_locals_of`, `_collect_rebound_names`,
  `rebound_names`, and `find_returns` aligned to cover `tuple_assign`,
  `multi_assign`, and `match` (fixing silent wrong answers and type
  errors when shadowing or returning through those forms); Rust oracle
  `match` wildcard fallback tightened to bail loudly on guarded /
  non-wildcard patterns.
- `tests/test_ir_invariants.py`: +4 AST invariants locking
  comprehension tags, binding-walker coverage, `find_returns` match
  coverage, and `_load_var` fast-path guards; `tests/test_bind_edges.py`
  adds 38 regression tests; `ll conv vs rustconv` and `pyll` remain
  36/36 identical.

The Rust oracle (`reference/rust/src/bin/silu-conv.rs`) no longer emits
invalid `ret i64` inside `{i32, i8*}*`-returning functions (`rty ==
"none"`) and aligns return-type resolution and boxing with the Python
converter:
- `conv_stmt` `"return"` now handles `rty == "none"` alongside `"pyobj"`
  (boxing via `to_pyobj_expr` and deferring local rawstr cleanup until
  after boxing, also fixing a double-free on `rty == "none"` returning a
  boxed value with a local `str`) and guards `ret i64` to `rty == "int"`
  with an explicit `bail(...)` otherwise.
- Unified `sig_of` and `convert_func` via `resolve_fn_rty` / `rty_to_ll`
  / `emit_default_ret` backed by `ANNOTATED_RETS`, fixing caller/callee
  ABI mismatches (`bool`, `strbuf`, `Json`, record instances), trailing
  `match` blocks emitting `ret i64 0`, `walk_module` invoking `def
  main():` with `call i64`, and `to_pyobj_expr` falling through to
  `rawstr_to_pystr` on raw dicts/instances/`Json`.
- Aligned `infer_ret_of` / `infer_ret` (`const` local binds, `bool`,
  unary `-`, comparisons, `/`, `none` propagation on unknown globals,
  `for` bodies) and top-level `and`/`or`.
- `ll conv vs rustconv` stays 36/36 identical; added 33 tests in
  `tests/test_rust_return_types.py` and 6 probes in `tools/probe_battery.py`;
  probe battery (445x6) reaches 0 findings while shrinking baseline by 4
  entries (3 rust `REJECT` -> `MATCH` byte-identical to `siluc1`; parity
  divergences 38 -> 37, identical 64 -> 74).

The wasm backend (`selfhost/wasm_backend.si`) now tracks module global
definedness across user functions using companion wasm globals
`(global $def.<name> (mut i64) (i64.const 0))`, closing the 3 remaining
late-bound module global silent-exit-0 cases from the second wasm audit
(`p750`, `p760`, `p761`: `NO-RAISE` 10 -> 7 across all 1,498 probes, 0
regressions; remaining 7 are only the 6 Silu record-class probes and
2000-deep recursion). Also tightened three adjacent guard sites:
`bound_add` moved after RHS/iterable emission (`z = z + 1`, `for x in
x:` trap), and `BOUND` + `df_check` added before target reads in
`is_str_window` (`s = s + e`) and list `aug_assign` (`xs += ys`,
`xs *= n`). Added `wasm/examples/late_globals.si` and 13 `TRAP_PROBES`
in `wasm/test_backend.mjs`; all `tools/wasm_gates.sh` steps green.

The C backend (`selfhost/ir2c.si`) no longer discards operands when
returning statically-known boolean constants, fixes `aug_assign`
evaluation order on unbound locals, and supports `match_as` captures and
`if` guards:
- Five sites (`none_compare`, `is`/`is not`, `equals_te`,
  `membership_te`, `isinstance_text`) previously returned `"0"` / `"1"`
  and dropped `TE.text`, silently skipping unbound-variable checks
  (`x is None`, `x == "a"`, `x in ["a"]`, `isinstance(x, int)`) and
  operand side effects (`f() is None`). All five now route through
  `eval_const_bool` (evaluating side-effecting / checked operands left
  to right before returning the constant); `box_te`, `empty_both_text`,
  and `none_equals_te` similarly preserve evaluation order and void
  calls, and `gen_aug_assign` evaluates `cur` before the RHS whenever
  `cur` carries a check (`x += f()` raises `UnboundLocalError` before
  `f()` runs).
- `gen_match`, `flow_stmt`, `collect_assigned_names`, and
  `definitely_returns` now handle `match_as` captures and `if` guards
  (with unique `ms`/`md` temporaries for nested matches and CPython's
  bind-before-guard fallthrough semantics; `match_as` with sub-patterns
  is refused loudly).
- Unbound probe suites on ir2c reach **0 silent wrong answers** across
  all 93 shapes (61/68 function-level MATCH, remaining 7 loud refusals;
  21/25 module-level MATCH); `probe_battery_baseline.json` shrinks by 1
  (`pin/interp/match_binds_its_captures_before_the_guard/ir2c` -> MATCH);
  `tests/test_ir2c_semantics.py` adds 15 regression tests.

`silu/ir_to_source.py` now handles all active Silu IR tags cleanly and
refuses unknown tags loudly (`ValueError`) instead of falling through
to broken unindented syntax. Added handlers for `"delete"`, `"assert"`,
`"c_extern"`, `"funcref"`, bitwise ops (`|`, `&`, `^`, `<<`, `>>`,
unary `~`), and `is`/`is not`/`in`/`not in` with proper Python
precedence and parenthesization; fixed `@export`, tuple comprehension
targets, `multi_assign` targets, relative `from_import`, general
annotations, 1-element unpack trailing commas, empty hoisted blocks
(`pass`), bare expression statement indentation, `for/else` rendering,
and match patterns (`match_singleton`/`sequence`/`mapping`/`star`).
45/46 selfhost & benchmark `.si` files now round-trip to byte-identical
IR on the first pass (and `nested_scope.si` reaches fixed point on the
second pass after inserting `pass` in an empty hoisted loop body);
`tests/test_ir_to_source.py` adds 11 regression tests.

The C backend (`selfhost/ir2c.si`) now checks reads of module variables
that a function reads before the module is guaranteed to have bound them
(NameError in CPython; ir2c previously read the zero the file-scope
static starts as). `begin_module_flow` records into `MOD_LATE` every
module variable read free by a function or method that is not certainly
bound before the module's first statement calling a function, method or
module-level callable, declares its file-scope `v___set_<name>` flag,
sets the flag on every module-level binding via `flag_set`, and checks
it in functions whenever the read name is neither a local nor a
parameter (`not self.var_declared(nm)`). Attribute access on a named
record instance now evaluates its base through `self.expr` instead of
raw `v_<base>->field`, so late module instances and conditionally bound
local instances (`a09_instance`) check their flag instead of
dereferencing null. Module-level probe battery on ir2c: 21/25 match
CPython with 0 silent wrong answers (remaining 4: Silu's static hoisting
of `def`/`class` and two loud compile-time refusals); the two
`MUST_PANIC_TYPED` pins in `tests/test_semantics_vs_cpython.py` move
into `MUST_PANIC` (now covered by the 6-plane probe battery: 439x6,
panicmsg 57/64), and `tests/test_ir2c_semantics.py` adds 3 tests
(including a parameter shadowing a late module variable).

A local that may be read before any statement assigning it ran raises
UnboundLocalError on the typed planes, and a module variable the module
has not bound yet - or that a function reads while the module binds it
only after its first call - raises NameError. The planes read the slot:
`def f(n): if n: x = 1` / `return x` printed a stray number for `x`
(`8661696536` after an empty `for i in range(n)`), a str local was a null
dereference (SIGSEGV), and `def f(): return z` / `print(f())` / `z = 5`
printed 0 where CPython raises NameError.

A definite-assignment analysis over the IR statement tree (`_bind_checks`)
finds every read that no assignment is guaranteed to have reached - a
branch that may be skipped, a loop that may run zero times, a match case
that need not match. A `for` target is bound after its loop only when
the loop provably runs (a range of literal bounds, a non-empty literal, a
name bound once to one); the bindings its body makes are bound after it
then. Each such name gets an i1 flag that starts as "unbound" and that
every statement binding it lowers; the read checks the flag first and
panics with CPython's own message. A function whose locals are definitely
assigned keeps its bytes: the 36 corpus modules and 51 of the 53
benchmarks and examples are byte-identical (the other two have a
function reading a variable the module binds after an earlier call, and
carry the check now). The same walk over the module's statements finds
the module-level reads, and the variables a function reads that no
assignment is guaranteed to have reached before the module's first
statement that calls a function.

The Rust oracle carries the analysis without the lowering: a program
with such a read is refused by name (it printed the slot's content
too). 93 shapes - 68 in functions, 25 at module level - agree with
CPython on both typed planes in exit code, error class and text; what
differs is CPython's "Did you mean" hint, Silu's static hoisting of
`def` / `class` (a function called before its definition runs), and a
module-level `x += 1` before `x` is bound (refused at compile time).
The C backend covers function locals and module-level reads with its own
flags; a function reading a module variable the module binds late still
answers 0 there (tests/test_semantics_vs_cpython.py keeps those two
pins in MUST_PANIC_TYPED, out of the probe battery until it does).

Two shapes the analysis must leave alone are pinned with the rest: a
match binds its captures before its guard runs, and a comprehension's
target shadows an enclosing local inside it (both raised falsely at
first). tests/test_semantics_vs_cpython.py: 13 pins (11 in the probe
battery); tests/test_ir_invariants.py: the flag's shape and the no-flag
rule.

A name annotated again as another kind takes a slot of that kind.
`def f(r): r: str = r + "b"; return r` crashed the product planes: the
in-place append of `s = s + rhs` keyed on the NEW annotation's kind and
read the old slot as a str - the pyobj box went to rawstr_append, the
result was stored back into the pyobj slot, and `return r` read the new
str slot, still null. SIGSEGV on `print(f("a"))` with the self-hosted
compiler (siluc, siluc1); the same IR from the Python plane, which its
verifier rejects. CPython prints `ab`. The arm asks what the target
holds before it appends in place; a name that changes kind takes the
general road (the value converted, a new slot). The 36 corpus modules
are byte-identical - the inferred str local `s = s + "b"` of a loop
still appends in place. The Rust oracle declared the same local twice
on this shape and on every other kind-changing annotation (C clang
rejects the module): it has no name for a second slot and refuses by
name now. tests/test_semantics_vs_cpython.py: `reannotate_a_parameter`
(str, int, list[int] on a parameter, then a second concat) on both
planes; the battery carries it (the oracle's refusal is baselined).

The Rust oracle unboxes a dynamic list passed to a typed list
parameter. A name holding a dynamic (pyobj) list was loaded as a raw
list and handed to the callee as it was - a box where a {len, cap,
items} header belongs: `ys = [1, 2]; print(f(ys))` for
`def f(xs: list[int]) -> int: return len(xs)` answered 4 where CPython
and the Python plane say 2. Wrong bytes from the oracle, in both call
arms (the user call and the method call). list_arg loads the slot as
what it is and converts it (pylist_to_rawlist, pylist_to_rawlist_str
for a list[str] parameter); the .ll is byte-identical to the Python
plane's. Four probes join the battery (425 programs now); the shape
was met by probe while checking the open leads for the hand-off note.

The wasm backend answers as CPython does on the second audit's probe
set. 1,498 programs against CPython (the reference interpreter for a
record class) went from 93 silent wrong answers, 66 programs that
should raise and did not, and one that never ended to 988 that match,
483 refused loudly (a trap where they run, or a construct the backend
does not lower), 17 documented answers of the typed planes (an int in a
float slot prints 2.0, the i64 model, ASCII-only case mapping) and 10
where CPython raises and the backend exits 0: six are record programs
the interpreter answers the same way, one is a 2,000-deep recursion the
native planes run too, and three read a module global before the
module assigns it - the typed planes answer 0 there as well (STATUS).
The first audit's set (581 programs) stays at 422 / 148 / 9 / 2.

What it took, each on a probe of that set:

- a "defined" flag for a name bound only where control may not have
  come (a loop body that ran zero times, one arm of an if, one match
  case): a read where that place did not run traps - it answered the
  zero local where CPython raises NameError / UnboundLocalError;
- a local that may hold two kinds once the arms of an if / match join
  is live: every binding writes the kind it holds and what follows is
  emitted once per combination of the live names' kinds. One path read
  the other path's value under its own kind (a str pointer printed
  for a number); the arms of a branch start from the kinds, bindings
  and open containers the branch started with;
- operand kinds are checked where a value is used: `xs[None]` read
  address 0 and printed the first element, `len(None)` and `len(1024)`
  answered 0, `"a" < 1` compared bytes and `None < 1` the null word,
  `"a" == 1` read the int as a pointer, `xs == 5` printed nothing and
  trapped, `f() == None` lost f()'s side effects, a list[float] passed
  to a list[int] parameter came back as int slots (its floats printed
  as bit patterns);
- an int coerces into a float slot (`[1.5, 2]` was a trap), a bool
  dict key is kept (`{True: 5}` printed `{1: 5}`), `[] + ["a"]` and
  `words == []` work, `"abc"[1:None]` was cut to the empty string;
- a float power refuses what CPython refuses (it printed inf / nan),
  `x /= 0.0` traps (it printed inf), `input()` at EOF traps, `x += 1`
  on a module variable nothing bound yet traps (it came out as 1);
- `for k in d: d[k + "x"] = 1` ran forever: a dict iterated while it
  changes size traps; a for target's kind follows its iterable on
  every pass; the shape of an empty container literal is settled by
  the first store that can decide it (a branch under a constant-false
  condition decides nothing, `xs = []; xs = ["a"]` is a list[str], an
  empty literal bound through a tuple assignment is open too,
  `recv().append(x)` names the container the call answers);
- `top_kind` had arms of its own and had drifted from the one type
  function: it is a call into `expr_type` now.

Also in the file: the header states the verified behaviour and what is
still loud; four top-level definitions that existed twice (`list_kind`,
`bound_reset`, `bound_add`, `loop_kinds_reset` - the effective copy of
the last one rebound the module tables inside a function, which is a
local assignment and a no-op) are one each now; 53 probe programs
answer the same before and after.

The three front ends refuse the same programs, and the interpreter is
the reference plane for everything it can run. The python front end
rides CPython's parser, so every legal Python program passed it and
what it could not translate it dropped or mis-lowered; the hand-written
front ends (silu_fe, silu-fe) refused some of the same programs and
some legal ones. Two rule tables decide now, both run on the entry
file and on every imported module by `_parse_file` (silu/importer.py):
the interpreter's own - what no plane can run - and the front end's -
what the interpreter runs like CPython and no compiler translated
correctly. The compilers refuse both, in their own words; the
interpreter keeps running the second kind. Each defect the tables
found is a test in tests/test_frontend_agreement.py (127 tests):

- `for xs[0] in range(3)` bound nothing (pybuild and the C backend
  printed `[9, 9]` for CPython's `[2, 9]`); `x **= 3` was a plain
  assignment on the C backend (5 for 8); `[q for row in rows for q in
  row]` compiled to a wrong answer on pybuild (`[3, 3, 3, 4]` for
  `[1, 2, 3, 4]`);
- `if __name__ == "__main__":` compiled to `pass` on the python plane
  and the C backend - the guarded body ran nowhere;
- an imported file skipped the choke point: a default parameter, a
  `for ... else` or a `;` in it reached the IR unchecked (pybuild
  printed 3 where CPython prints 103);
- two files binding one module-level name were inlined into one module
  silently (`5 5` for `100 5`) - now "import collision"; an imported
  module's name bound again at module level - "import alias reused";
- a parameter, a local or a loop target named like an imported module
  read the module's global: `import leafx` and `def h(leafx: Q)` gave
  `7 7 7` for CPython's `3 3 7`. `a.X` becomes `X` only where `a` is
  not bound by the function;
- `5 < f(2) < f(3)` called f(3): every plane evaluated all operands of
  a comparison chain up front. A chain stops at the first false link
  and evaluates each operand once (interpret, pybuild, siluc, siluc1,
  the C backend); the Rust oracle converter has no lowering and
  refuses it by name; a chain through `in` / `is` is refused by the
  compilers and run by the interpreter;
- `import os, a`: the self-hosted and Rust front ends dropped the
  statement's line marker - their IR differed from the python front
  end's.

The interpreter, which used to refuse the front end's table too, now
runs `for/else`, `x **= n`, a comprehension with several `for` clauses,
a one-line suite, a comparison chain through `in`/`is`, `...`, a
complex literal, `def f[T]` and an integer beyond i64 as CPython does;
`while/else`, semicolons, default parameters, `try`, `with` and the
other constructs no plane can run are still refused before the first
statement. A sweep of programs through the three front ends: 144
disagreements and 9 IR differences on the 750 programs of the first
list, none on the 1,130 of the last (671 agree, 459 refused by all
three). In the probe battery (421 programs x 6 planes) no plane has a silent
answer, bad code or a crash: the six fe2/chain_* cells on the Rust
oracle converter are refused by name (no chained-compare lowering there)
and enter the baseline with that reason, as does one panic-message
divergence of the known zero-division family met inside a chain;
flow/for_else leaves the baseline - the interpreter runs it now.


The C backend evaluates each operand of a comparison chain once, in
order. `5 < f(2) < f(3)` printed `f 2` twice and `f(1) < f(2) < f(3) <
f(4) < f(5)` began with `f 2`: the comparison of a pair read its right
operand's text, which the declaration of that operand had evaluated
already, and the first operand was named only inside its comparison -
after the second operand's declaration. A chain through == with the
None constant emitted `void _cc0 = 0`, which clang rejects. Every
operand is named now, in order, and declared where the chain needs it
(all but the first two behind &&); a value that may be None is named
unchecked and read through its variable's check. Four programs join
tests/test_ir2c_semantics.py; the battery probes of the front-ends
work found it (four cells answered differently).

The C backend (selfhost/ir2c.si) is rewritten around one value model:
every operand is evaluated once, left to right, into a temporary whose
kind the emitter knows; a name assigned values of more than one kind is
dynamic from its first assignment; a construct without a lowering is
refused by name. The backend covers a subset of the language and says
so - and what it accepted, it got wrong. The 50 programs of the new
tests/test_ir2c_semantics.py are the evidence: each is answered first
by CPython (or, for a record class, by the reference interpreter). The
backend on main agrees with none of them - 22 refused, 9 turned into C
clang rejects, 1 crashed, 18 ran and printed something else - the
rewritten one with all 50:

- evaluation order: `xs[idx[0]] += f()` printed `[15, 20] [0]` where
  CPython prints `[15, 20] [1]`; the index of `xs[key(log)] +=
  val(log)` was evaluated twice (`key` on the log twice);
  `print(a(), b())` printed `a`, then `1 b`, then `2` - the first
  argument's value before the second argument was evaluated;
- a str read out of a list was not a str the reader owns: `u: str =
  t[0]; u += "!"` printed the garbage bytes of a box, `words[1] +=
  "c"` on a list[str] printed an empty line, a function-local first
  assigned a list[str] element answered an empty string;
- loops: the loop variable of `for i in range(n)` was left one past
  the last element (with a step, `break` and `continue` too), a dict
  loop ran in another order (`c, b, a` for insertion order `b, a, c`),
  `enumerate(gen())` evaluated `gen()` once per element and ignored
  its `start` argument;
- a local read before its assignment answered 0 where CPython raises
  NameError / UnboundLocalError (four of the nine clang rejects are
  this shape: `void function 'fn_f' should not return a value`);
- an unannotated parameter did not hold what its call sites pass (a
  list literal, a forwarded list, a str, an int): `expected str
  argument, got int` for a correct program;
- `xs[0] is None` on a list holding a record answered True; a
  function returning a str on one path and None on the other crashed
  on the None path;
- refused outright: printing a dict of any family, `repr`, `min` /
  `max`, `bool()`, list `+` and `*`, `str.count` / `rfind`, keyword
  arguments of a record constructor, rebinding a name to another kind,
  `d.get(k)` without a default.

Also: `INT64_MIN // -1` raises OverflowError instead of wrapping
(`% -1` is 0), None passed as a str argument is refused at compile time
(`ir2c: None cannot be used as str`, as the typed planes do) instead of
reaching a str function as a null handle, and the bridge from the
JSON-tree class into the dynamic layer is emitted only for the class
the self-hosted sources declare (a JValue with kind/n/s/arr/key and the
JKind enum) - a record merely named JValue is a record (it got the
bridge and C referencing fields it does not have). In the probe
battery the C backend plane goes from 127 match / 244 reject / 2
different / 3 bad code / 3 crash to 165 / 213 / 1 (the documented one)
/ 0 / 0, with no silent answer on either side: 39 baseline entries
leave (32 refusals of correct programs, 7 temporary ones) and one
panic-message divergence enters, visible now that the cell compiles:
on a list.index miss the C backend names the value as CPython 3.12
does (`9 is not in list`), the .ll planes print a fixed text
(`list.index(x): x not in list`).
tests/test_asan_ir2c.py pins the four C-backend leads that were open
under the sanitizer; all pass now, the pin list is empty.

The build lock of tools/selfhost_build.py serializes the threads of a
process. It was reentrant through two module globals - a depth and the
file object - which holds for one thread only; the ASan gates compile
their cells on a thread pool and each thread now enters it through
`ensure_siluc()` (the test binaries rebuild from every source they are
made from, converter sources included): eight threads held the "lock"
at once (two of them rebuilding the same binary is the race it exists
for) and one released a file object another had closed - 256 errors in
tests/test_asan_battery.py. A reentrant `threading.RLock` around the
depth and the file object; tests/test_build_lock.py states it.

A typed function is `alwaysinline` only up to 200 IR nodes. The
converter force-inlined every typed function. For a body made of many
small helpers that call each other that is exponential - the always-
inliner copies each callee into every caller, including into the
copies - so the C backend's rewrite (9,000 lines of IR) became 115,000
lines after always-inline and `clang -O2` took 137 s instead of 6;
every ir2c build in the test suite would have grown from 4 s to 170 s.

`ir_size` (silu/typed_helpers.py) counts the IR nodes of a function
body; past ALWAYSINLINE_MAX_IR_NODES (200) the function stays
`internal` and LLVM's regular inliner decides. The Rust oracle carries
the same number and the self-hosted converter is generated from the
same source. Calibrated on the compiler's own programs: no benchmark
function crosses the line (all 25 benchmarks' `.ll` byte-identical),
the C backend compiles 24x faster (clang 124 s -> 9 s), wasm_backend
20 %, wat2wasm 12 %, ir_interp 16 %; the front end and the self-hosted
compiler run at the same speed. New corpus pin `selfhost/int_chain.si`
(a 304-node chain of if/elif, a 84-node and an 8-node function): the
ir gates 37/37 and the ll gates 36/36 hold the three converters to the
same line; tests/test_inline_policy.py states the rule on each plane.

One gate for argument counts and a receiver gate on every method-map
shim. Each emitter read its own slice of the argument list - padding a
missing argument with None, dropping extras - and the method map
dispatched by name only:

- `d.get()` printed None, `xs.append(2, 3)` dropped the 3,
  `"-".join(["x"], ["y"])`, `d.setdefault()`, `xs.insert(0)` (which
  printed `[None, 1, 2]`) and `set.add(3, 4)` are compile-time errors
  in CPython's wording (`list.append() takes exactly one argument (2
  given)`); `len()` / `len(1, 2)` are refused. `d.update()` with no
  argument segfaulted; it is a no-op, as in CPython 3.12.
- A method on a receiver of the wrong kind - `xs.startswith(1)` on a
  list, `d.lower()` on a dict, `x.upper()` on None - segfaulted. A
  static receiver of the wrong kind is refused at compile time; a
  dynamic one panics `AttributeError: 'list' object has no attribute
  'startswith'`. Every type-assuming shim opens with pyobj_require_tag.
- `len(5)` printed 0 and `len(None)` segfaulted: `object of type 'int'
  has no len()`.
- str-method arguments: `s.find(1)` segfaulted and is
  `TypeError: must be str, not int`; `"-".join([1, 2])` panics;
  start/end must be an int or None (`s.find("a", "b")` printed -1);
  `"abc".startswith(None)` printed True and is refused.
- A user method with the raw ABI called on a dynamic receiver was a
  compile error, None, or pointer bits (`c.get(1)` printed
  5618294176); it answers the method. The result boxing of the dynamic
  dispatch read its types with str() - the twin trap - and differs
  between the two converter planes.
- `print("a", sep="-", sep="+")` took the last one silently:
  `SyntaxError: keyword argument repeated: sep`.
- Rust oracle: the method-arity mirror, the str family needs a str
  receiver, `li.index(3)` on a dynamic list, the dynamic index
  dispatch, and a None literal as a str operand bails.

tests/test_call_arity.py (347 tests, 206 red before); five pins in
tests/test_semantics_vs_cpython.py, `count_on_a_non_container` moving
to the compile-time refusals; 28 `call/*` probes in the battery. The
ASan pin `method_on_none` is dropped (a compile-time refusal now) and
`update_without_argument` leaves the open list. Open: `x: object =
"b"; "abc"[x]` prints b; `strip` on a dynamic receiver is refused; the
seven `call/*` cells the C backend still gets wrong are baselined
until its rewrite lands.

A miscompile in the dynamic-to-typed list hand-off, found while
compiling the wasm backend: a list literal of records passed to a
`list[Rec]` parameter segfaulted on pybuild, siluc1 and siluc (the
self-hosted wasm backend died at address 0x21 on its first
`emit_stmt(g, jarr([...]))`). pylist_to_rawlist loaded the first word
of every element's payload; an instance box's payload is a
`{class_id, instance}` cell, so the callee received the class id and
dereferenced 1 as a record. An instance box now yields the instance
pointer, with the address chosen before the load (no over-read of an
8-byte int cell). The Rust oracle already refused instance literals
and picks the right converter; its prefix snapshot is regenerated.

In the same arm: a list[str] literal passed to a dynamic-ABI callee
went through the int unbox as well (the callee read each str box's
payload for a rawstr: segfault). The dynamic-call arm now picks the
unbox by kind, as the Rust oracle did. Pins:
`instance_list_argument` (interpreter-referenced) and
`str_list_literal_to_dynamic_callee` in
tests/test_semantics_vs_cpython.py; both red on the previous code.

The wasm backend after a second audit of 1,498 programs aimed at the
new capabilities: 93 more wrong answers with exit 0 and 66 programs
that should have raised, in 22 root causes. Three follow-ups take the
wrong answers to 40 and the missing errors to 45 (the rest are being
worked on); the remaining 40 include the documented Silu-wide
coercions.

- A float local or parameter keeps its kind (an int bound to it is
  coerced, as on the native planes). A local read inside a loop before
  anything in that loop assigns it sees, on the next turn, the kind the
  previous turn left: re-typing such a name in the loop now traps at
  the loop's end (`v = 1; while ...: print(v + 1); v = "ab"` printed an
  address where CPython raises TypeError).
- An augmented assignment checks both operands (`x = 1; x *= "ab"`,
  `x += [1]`, `s += 1`, `d += 1`, `None += 1` were pointer arithmetic);
  `xs += ys` and `xs *= n` are the lists of `xs = xs + ys` and
  `xs = xs * n`.
- The shape a function gives an empty module containers is settled
  inside every inference round (a parameter receiving it was typed from
  the empty list and read a str pointer as an int). Every name the top
  level binds is a wasm global wherever the binding sits (a loop
  target, an assignment or a match capture inside an if / loop / match
  body); a loop target keeps one shape. None equals None alone and is
  not stored into a container or an int/bool slot (it printed 0 or a
  pointer); an int is not passed to an annotated str parameter; None as
  a slice bound is the default. print evaluates like CPython: the
  positional arguments first, then sep / end / flush in source order.

The first audit set stands at 417 match, 154 loud, 8 silent (all
documented differences), 2 missing errors (language-wide: a function
reading a module global before the module binds it).

The siluc driver's runtime cache has one slot per compiler. One slot
(~/.cache/silu-runtime/driver) served every worktree and every compiler
on the machine; a build from a worktree with another runtime rebuilt it
under the first one's feet, and the probe battery then reported
`siluc: link failed` on a compiler that was fine. The --serve daemon
had the same shape - its socket sat in the shared slot, so a client of
another worktree reached whatever daemon was listening. The slot is
now named by what holds it, a hash of the siluc1 binary's bytes and the
clang version line; rt.ll, rt.o, builds.log and the daemon socket live
in it. Two pins in tests/test_siluc_driver_memory.py (both red on the
old driver) hold the contracts.

The fast CI job was red from 8b1b94e on, for a reason the gates
could not see: a fresh checkout has no `siluc1`, and the ASan gates'
self-hosted plane ran it straight away. Until then the six strict pins
of test_asan_open_reports.py turned that FileNotFoundError into six
"still failing" results - on CI the programs had never run. The plane
now builds the binary when it is missing or older than its sources,
and every strict pin (open reports, reachers, ir2c) counts only an
AssertionError as "still open": a missing binary or a failed build is
an error. Checked by deleting `siluc1` locally and running the module.

On the self-hosted plane a str argument to an extern C function was
passed as the rawstr handle instead of a NUL-terminated copy
(strlen("hello") answered 1): _emit_c_extern_call compared str(pt)
with "i8*", which is always "None" in the flat twin. _type_text, the
twin-safe form, is used; the ASan pin is an ordinary test now.

The wasm backend answers CPython where it used to answer numbers. An
audit of 581 small programs (silu_fe -> wasm_backend -> wat2wasm ->
node) against CPython found 152 that printed something else with exit
code 0 - `["a", "b"][1]` a pointer, `[1.5][0]` the float's bits,
`xs + ys` the sum of two pointers, `""` and `[]` true, tuple
assignment / del / print(end=) dropped - and 175 more that were
refused loudly; the gates covered 18 examples and 16 benchmarks. Root
cause: two parallel type inferencers (top_type for module level,
expr_type inside functions) that defaulted to "int", with every
consumer dispatching on that tag.

selfhost/wasm_backend.si now has one type function and these rules.
List and dict literals take their shape from their first element
(li/ls/lf/lb; ds/dsi/dss/dsis/dsf/dsif) and an empty literal from the
first value stored into it. Unannotated parameters and returns are
inferred from the call sites to a fixpoint (conflicting evidence traps
at the function's entry; a function without a value return answers
None). Every consumer handles its kinds or traps: str/float/bool list
elements as owned copies, print of each shape, membership by text,
concat and repeat into a fresh list, equality by content, one shape
per variable, no arithmetic on a str or container operand, no int into
a str slot, no x / 0. `for i in range(...)` lowers to a counted loop
(it had no callee and trapped), `continue` in a for loop runs the step
(it never ended), `for` iterates a str, the for-target may be a module
variable. Truthiness is by kind; and/or answer the operand that
decided them when the operands share one kind. Evaluation order is
CPython's (`c[k] = v` evaluates v first, `c[k] op= v` reads the
current value before v). Tuple assignment, print(sep=, end=, flush=),
slices with any step (four bugs in $str_slice4, one of them emitting
invalid UTF-8), bare `return`, `x: int` without a value. Nothing is
dropped silently any more: what the backend does not implement traps
where it runs, as does a local read before anything bound it or a
path that falls off the end of a function that returns a value.

After, on the same 581 programs: 419 match, 153 are refused loudly, 6
print another answer - the documented Silu-wide coercions and the i64
model, as on the native planes. Ten new gate examples (range_loops,
str_lists, empty_containers, inferred_params, truth_chains,
str_slices, tuple_print, for_str, dict_shapes, none_values): backend
gate 28/28, wat2wasm 53/53, corpus 16/16, compile 31/31, run 4 + 24
loud; the playground lists them. The three gate scripts take
WASM_BACKEND=<path>, so a second build can be tested without
clobbering the shared binary.

Six holes where a compiled program answered something other than
CPython, moved together on the Python plane, the self-hosted twin, the
Rust mirror and the interpreter (tests/test_dynamic_semantics.py, 334
cells, 207 red before; 40 new source-level guards in
tests/test_ir_invariants.py):

`{**a}`, `dict(**a)`, `f(**d)`, `[*a]` and `f(*xs)` are refused by every
front end (pybuild printed `{}` for the first two). `x /= 4` is
`x = x / 4`: an augmented assignment takes the kind of its result, so
an int name becomes a float (it panicked `float cannot be used as
int`; an annotated `x: int` still does). None is never a str: a None
visible in the source (`x: str = None`, `return None` from a `-> str`
function, a str parameter, a str field, a list or dict literal, a
store) is a compile-time error, and one that appears at run time is
`TypeError: None cannot be used as str` on all four compiled planes
(it crashed, or printed the empty string). `x.attr` and `x.attr = v`
on None are `AttributeError: 'NoneType' object has no attribute
'attr'` (signal 11). A function whose return annotation is not
`object` must return on every path; one that can fall off the end is
refused at compile time (`-> str` printed the empty string, containers
answered a null pointer). `INT64_MIN // -1` panics `OverflowError:
integer overflow in floordiv` and `INT64_MIN % -1` is 0 (the first
wrapped, the second crashed).

Found on the way: a field read on the answer of a function called from
both typed and dynamic sites read the box as the instance (6 where
CPython says 5; a str field segfaulted); the Rust front end printed 0
for an integer literal outside i64 and now refuses it; the Rust oracle
stored the string "v" for `s: str = v`; parallel builds shared one
driver temp file name (ENOENT).

The sanitizer gates cover what they had never run. Under a real
AddressSanitizer there were two gates - the runtime's semantic cells
and the compiler binary itself - and nothing ran the paths that fail,
the probe battery's programs, the C backend's output, or 77 of the 237
functions of the runtime prefix (every read_* builtin, the boxed bit
operations, the Json unwrappers, the typed-list clear, ...). A gate
vouches only for the code its programs reach. Five modules join;
tests/asan_programs.py is the one definition of "the program text of
plane P" and of the plain build each is compared with.
test_asan_panics: the MUST_PANIC programs die by their own panic, same
bytes as the plain build. test_asan_battery: every probe the compiled
plane accepts. test_asan_reachers: small programs for the functions
nothing else reached. test_asan_ir2c: the C backend's output, the
benchmarks and the leads. test_runtime_reachability: the invariant
that every runtime function is reachable from a program the gates run
(`python3 tools/runtime_reach.py` prints the table; a patch that adds
a runtime function turns it red until a reacher runs it). On 55c0f4f:
615 passed, 115 skipped (all "this plane refuses the probe"), 13
xfailed over the seven ASan/reachability modules and the three
invariant modules, no report. Four of the new modules are the slow
layer (CI `gates` job); the fast job keeps test_asan_runtime and
test_asan_open_reports.

test_asan_open_reports pins the reports that are OPEN on today's
compiler - six programs of two lines or fewer, each minimised by hand.
Five share one cause: None is a NULL pyobj*, and the boxed runtime
reads the tag word of its receiver or argument before it checks for
one (SEGV on address 0x0); `x: str = None` is the same family one
layer up - the converter stores None into a typed str slot. The sixth
is `d.update()`: the boxed method map pads the missing argument with
null and the runtime reads it. A compile-time refusal counts as fixed.
The pins are strict, so the fix turns them red until the pin is
dropped.

CI: the fast job's timeout goes from 30 to 45 minutes (it stood at
26.5 on 2026-12-05), the gates job's from 60 to 90 for the ASan slow
layer.

The probe battery compares the planes of one probe with each other,
not only each with CPython. PARITY: on every probe both converters
accept, the .ll of siluc1 and of the Rust converter is compared with
the ll gate's own masking (the host's target lines) and nothing else
- slot numbers, block labels and names are compared as written, since
the probes the two agree on are identical down to those. Of 341
probes, 83 are accepted by both: 52 identical, 31 divergent (twelve
miss the int()/float() tag dispatch in the Rust converter, five differ
in parameter inference, five in how a str-valued box is printed, ...).
PANICMSG: when a probe fails at run time on two or more compiled
planes they must say the same thing (line numbers, paths and addresses
masked); 4 of 41 differ - the .ll runtimes say `division by zero` for
every `//`/`%` by zero where CPython and ir2c name the operation,
`KeyError: key not found` against `KeyError`, two pow-overflow texts,
and the Rust converter's list.index landing in the str family. Both
lists live in the baseline (sections `parity` and `panicmsg`), each
entry with its reason; a new divergence is a finding, a fixed one goes
stale until --update-baseline drops it. The battery's last line is its
summary. tests/test_probe_battery.py covers the tool (47 tests; there
was no battery coverage before).

Nested functions get a name per enclosing function, and a capture is
a capture even under a module global of the same name. The hoist pass
(silu/nested_hoist.py and its twins in selfhost/silu_fe.si and
reference/rust/src/main.rs) lifted every nested def of one outer
function to `<outer>__<name>`: two siblings each declaring an inner
`b` collided on `outer__b` - the second definition won, so `a() + c()`
answered 4 instead of 3 on pybuild and siluc1 (clang refused the Rust
plane's duplicate), and a nested function named like its enclosing one
called itself forever. A sibling called ahead of its def was not
renamed and fell through to a module-level function of the same name
(108 instead of 8). The capture check also excused every free name a
module global carried: under `n = 1`, a nested function reading the
enclosing function's local `n` read the global (2 instead of 6, all
three planes; the interpreter was right). The pass now walks a chain
of lexical scopes: each function registers the nested defs it declares
before its body is rewritten, names are mangled per enclosing function
(`outer__a__b`), and a free name bound anywhere up the chain is a
capture, whatever else it is at module level. A nested def declared
twice in one function and a lifted name colliding with a module-level
name are refused; a class defined inside a function names the reason
instead of failing later with "call to unknown function". Comprehension
and loop targets are bindings, never rewritten to a funcref. Corpus IR
is byte-identical (no corpus file nests deeper than one level). New
pin selfhost/nested_scope.si: ir 36/36, ll 35/35.

A nested def referenced as a value compiles. The three funcref
lookups consulted the dynamic-ABI function table only, so every
annotated nested def was refused with "funcref to unknown function"
- an unannotated lambda happened to pass. They resolve like a module
function named as a value (static targets ride as their PObj-ABI
thunk). The self-hosted and Rust front ends parse a zero-parameter
lambda (`f = lambda: 7`), which used to be a parse error there while
the python front end accepted it.

The Rust converter no longer lets a function-local registration leak
into the module registries. A list, dict or object local (or an object
parameter) named like a module global of another kind was registered in
the module-level name tables while its function was converted, and
every later reader of the global took the local's kind: under `g = 1`,
a function with a local `g = [1, 2]` made the next function's `g + 1`
load a list header where the int is (the generated program
segfaulted; the python and self-hosted planes were right). The module
registries are saved at function entry and restored at its exit.

Every name the module binds is a global for the hoist's capture check.
The module's global names were collected from plain assignments and
def/class statements only, so a loop target, a tuple assignment, an
assignment inside a module-level if or while, or a match capture was
not one: a nested function reading such a name was refused as a
capture in all three front ends (a valid program rejected). The
module's bindings are collected with the same collector the function
scopes use. wasm/test_compile.mjs compiles selfhost/nested_scope.si
in its default list (31/31 byte-identical).

The self-hosted and Rust front ends know the same builtins as the
python front end when they check a nested function for captures: their
tables lacked getattr, setattr, hasattr, bytes, bytearray and id, so a
nested function referencing one of those was a "capture" there and
plain IR here. The three tables are identical now (36 names); the
converters refuse those calls alike.

tests/test_scope_audit.py follows the shared scope-entry helper again:
eb4ea95 moved the drop of rebound names into
_forget_module_bindings and left the source-level audit looking for it
inside the generators (red from eb4ea95 to 19b9d16).

reference/diff_harness.py names the function for a differing .ll file:
the enclosing function, its line, how many lines differ, and whether
the texts are the same once anonymous slot numbers are ignored (one
slot added or dropped renumbers everything after it). The old report
gave the first differing byte of a shifted slot number and 80 bytes
around it.

tools/gates.sh runs the wasm layer now (tools/wasm_gates.sh: the shim,
run, backend, corpus, wat2wasm and compile gates of the CI wasm job).
A push to main only triggers CI's fast job - the wasm job runs on the
weekly schedule, on demand and at tags - so "all gates green" had
twice hidden a red wasm layer. A full local run includes it; --wasm
adds it to --no-pytest; without node, wabt or ~/wasi-sdk the line says
SKIP (FAIL under --wasm). The gate puts the playground's committed
size stamp back, so it never dirties the tree. On aa3a9e2: shim
252/252, run 4/18 + 14 loud, backend 18/18, corpus 16/16, wat2wasm
43/43, compile 30/30.

A function-local binding no longer inherits the kind of the module
global it shadows. Assignment inside a function makes the name local, as
in Python, but the typed converter kept the module global's kind for it:
under a module-level `n = 1` a function-local `n = "x"` made `len(n)`
answer 0 (pybuild, siluc and siluc1 alike - a silent wrong answer),
`n = 2.5` raised "float cannot be used as int" at run time, and under
`ws = ["a"]` a local `ws = [1, 2]` was refused at compile time. The
interpreter was right. A rebound name now drops the inherited kind and
slot when the function body is entered and takes its kind from the
function's own assignments; a read before the first assignment is still
reported as Python's UnboundLocalError. A local str shadowing a
module-level str global is freed at function exit (it leaked: the exit
drop excluded every name the module scope knew). No corpus program
changes its bytes.
- The Rust oracle stored a function-local `xs = [2, 3]` straight into
  the module-level xs (2 2 where CPython prints 2 1) and read a local
  through a module registry of another kind. A name the function
  assigns that has no slot of its own takes the local auto-declaration
  arms; the Json-element and `w = vocab[k]` arms, which only knew how to
  make a global, learned the function-local shape; name reads consult
  the function registries before the module ones; a comprehension target
  shadowing a module-level typed name inside a function bails (it wrote
  the target into the module slot).
- tools/flatten_codegen.py pads only the calls of receivers known to
  be llvmlite builders. It padded every receiver but a blacklist of
  container names, so a set under a new name had its `.add(x)` turned
  into `.add(x, "", "")` (four sites in the self-hosted converter, three
  of them long-standing): compiled set.add ignores extra arguments, and
  only the interpreted twin raised. A builder local under an
  unregistered name now fails to build the twin instead.
  tests/test_flatten_codegen.py holds the rule.
- selfhost/scope_shadow.si joins the ir and ll corpora (35/35, 34/34):
  25 shapes of a local shadowing a global, same kind and cross-kind.
- tests/test_ir_invariants.py: no function other than main stores into
  a module global (true for the whole corpus), plus a detector
  self-check. tests/test_semantics_vs_cpython.py pins nine more shapes;
  the three cross-kind ones are red on the old converter.
Still outside the Rust oracle's alphabet (it bails): bool locals and
bool returns, `if <int name>:`, printing a list[str] global, `pass`.
The C backend (ir2c) scopes correctly; two unrelated ir2c defects found
while probing it are listed in reference/STATUS.md.

An augmented assignment reads its target before its right-hand side now,
as CPython does. `xs op= v` evaluates the object, the index and the
current value first - an out-of-range index or a missing key raises at
once - then the right-hand side, and stores last. The compiled planes
converted the right-hand side first: `xs[idx[0]] += f()` gave [10, 25]
where CPython gives [15, 20] (an f that reassigned idx wrote through the
new index), `xs[5] += f()` ran f before the IndexError, and
`o()[k()] += v()` printed v before o and k. The five subscript arms of
`_conv_aug_assign` (loop cursor, list[str], typed list, typed dict,
boxed) convert the right-hand side after the current value; the Rust
oracle mirrors the order on its attribute, dict and list arms. In the
corpus only dict_str and nbody change (`d["k2"] += "!"`,
`vx[j] += dx * ...`), by reordering alone.
The new corpus file selfhost/aug_order.si pins the order on the three
converter planes (ir 34/34, ll 33/33); tests/test_ir_invariants.py holds
it on the IR and tests/test_typed_codegen.py against the interpreter on
six shapes. The C backend (ir2c) still evaluates the right-hand side
first. Found while probing the oracle and fixed with it: an augmented
assignment on a dynamic list (`xs = [10, 20]; xs[k()] += v()`) read the
pyobj box as a raw list header and segfaulted - the boxed arm is mirrored
now - and an `-> int` function returning a boxed value (`return xs[n-1]`)
returned a pointer from an i64 function, which clang rejects; it unboxes.

The siluc C driver under a real AddressSanitizer: six defects in
`tools/siluc_main.c`, each reproduced under ASan before the fix
(`tests/test_siluc_driver_memory.py`: 12 tests, 10 red on the old code).
- try_forward read the daemon's reply into a buffer of exactly `cap`
  bytes and wrote the terminator at resp[got] with got == cap when the
  loop stopped at its 8 MB cut-off or a failed realloc: one byte past
  the allocation, and the verdict of a build that had succeeded was cut
  off with the diagnostics. There is no cut-off now; a full buffer is
  grown before the next read can report EOF, and a reply without a
  verdict says so instead of failing silently.
- The two declaration lists were 64 KB and 256 KB stack arrays appended
  to with strcat and no bound. They are growable buffers (the real
  compiler stays far below the old limits; a stand-in compiler reached
  past them).
- read_all took ftell()'s -1 for a pipe as a length: malloc(0) followed
  by fread(buf, 1, (size_t)-1, f). An unseekable or unreadable cache
  file is "no cached copy" now and the runtime is rebuilt.
- The daemon's select() failing with EINTR was taken for the idle
  timeout: a caught signal tore the daemon down, socket unlinked. EINTR
  retries; only a zero return is the timeout.
- A socket path longer than sockaddr_un was cut to fit: the daemon
  bound and never unlinked another name, and two cache homes sharing
  the first 103 characters shared one daemon. Both sides refuse and say
  why (the client compiles directly).
- The build cache keyed on the main source alone, so a changed imported
  module - or a replaced siluc1 under a live daemon - kept answering
  CACHED with a binary the direct path no longer made. The key is the
  main source, every `*.si` beside it (names and contents: a superset
  of the import closure) and siluc1's (mtime, size); the stamp file is
  gone.
For the programs today's compiler emits the driver hands clang the same
`.ll` and produces the same binaries as before (48 programs compared,
byte for byte).

The interpreter refuses what the compiled planes refuse, before the
program runs. It had no visitor for try / with / async / yield / `*xs` /
`**d`, and the base class's answer to a node without a visitor is to run
its children: `x = 1; try: pass / except ValueError: x = 99 / print(x)`
printed 99, `print(*xs)` printed `None`, `async def f(): ...` ran the
body at the definition, `print([1, *xs])` printed `[1, None]`. Constructs
it refused at run time (`del x`, `[a, b] = ...`) did so only after the
statements before them had printed. `visit_Module` runs one table-driven
pass over the expanded tree (imported modules included) and raises on the
first offender in source order; a node without a visitor is refused
instead of run. Three more differences against CPython are closed:
- `"abc".upper` without a call crashed (`'Environment' object has no
  attribute 'variables'`: a dead branch from b3854ad).
- A suspended generator expression kept its scope swap in effect, so
  `for v in g: n += v` bound `v` and `n` in the generator's scope and
  lost both after the loop. The generator runs in an interpreter of its
  own.
- An augmented assignment evaluated the right-hand side before the
  target, so in `xs[idx[0]] += f()` an `f` that reassigned `idx` wrote
  through the new index. The compiled planes still evaluate the
  right-hand side first (docs/python_differences.md §6).
`tests/test_interpreter_correctness.py`: 89 tests, 77 red on the old code;
CPython produces the expected output when the test runs. The differences
document now lists try / with / async / yield / unpacking as refused on
every plane; what stays wider in the interpreter is builtins and
expressions (lambda, generator expressions, `sorted`, every str method).

A single code point read out of a string (`c = s[0]`) is a block of a
shared pool, and the compiled planes wrote into that block on two paths.
Both gave wrong bytes on `siluc`, `pybuild`, `siluc1` and the Rust oracle
and are fixed at the root (runtime prefix 487,785 B):
- `c += "x"` and `c = c + "x"` appended in place: the pool entry was
  reallocated and rewritten, so every later `"x"` printed as `"cx"`
  (`print(c, "x", s[0])` gave `ax x ax`; CPython gives `ax x a`).
  `rawstr_append` never writes an immortal block (cap < 0) now: it builds
  a fresh one and returns the buffer that holds the result - the slot's
  own in every other case - and both narrow-window sites store that answer
  back into the slot. The strbuf `push` sites keep a private buffer.
- `w = words[i]` into a slot that held a pooled character went through the
  buffer-reuse path and reallocated a static buffer (`hello a hello x`
  where CPython prints `hello a a x`). `rawlist_str_copy_into` treats an
  immortal destination like a null one and allocates.
Found on the way: the same buffer-reuse copy overwrote a block that had a
code-point-offset cache entry. The entry validates on (pointer, byte
length, code-point count), so after `words = ["aé", "éa"]; w: str =
words[0]; w[1]; w = words[1]` the stale entry still matched, `w[1]` sliced
at the old boundary, and the program printed bytes that are not UTF-8. The
reuse path purges the entry before the first byte changes.
`tests/test_semantics_vs_cpython.py` pins the four shapes on both compiled
planes and the interpreter (376 tests); `tests/test_ir_invariants.py`
holds the copy-on-write fork, the fresh destination and the store-back on
the IR (83 tests; the three new rules are red on the old code). The probe
battery decoded a plane's output as strict UTF-8, so a plane printing such
bytes crashed the gate instead of getting a DIFF cell; undecodable bytes
are escaped now.

The three front ends (`selfhost/silu_fe.si`, `silu/importer.py`, the Rust
`silu-fe`) now agree on malformed source, and the two hand-written ones
stopped accepting some of it. Every item was reproduced on all three before
the change (`tests/test_frontend_malformed.py`, 132 tests, 61 red on the
old code); the 75 `.si` files in the repository give the same IR and the
same output as before.
- Delimiters were matched by token text alone, so a literal whose text is
  `]`, `)`, `}` or `:` closed the bracket: `xs = [1, "]"]` failed with
  `expected ']', got ']'`. One `Parser.at()` with a kind check replaces
  the thirteen bare comparisons.
- The self-hosted front end mutated the caller's import stack and undid
  it by rebinding a local name, so a diamond import died with a bogus
  "import cycle". Children now expand against a copy.
- `from m import x as y` dropped the alias `y` in all three front ends and
  the program failed downstream on an unknown name. Inlining cannot bind
  a rename, so the three reject it; the C-ABI form `from c import fn as f`
  keeps its alias in the Python front end (the interpreter and the
  compiled planes bound `fn` and failed on `f`).
- An unterminated single-quoted literal ran to the end of the file and
  swallowed the rest of the program into the constant; an unterminated
  triple quote, and an f-string with a lone `}` or an unclosed `{`, were
  accepted too. All are errors now.
- A CRLF file failed with `expected end of line`; a CR-only file silently
  became an empty module. Both front ends apply universal newlines.
- Indentation was not checked: a method indented two columns too little
  silently left its class and became a top-level function with a `self`
  parameter. Blocks follow CPython's rules.
- Rust only: `-2 ** 2` parsed as `(-2) ** 2`; f-string format specs and
  conversions were dropped; `"a\<newline>b"` kept both characters.
Left as loud differences: single-line blocks (`if x: print(1)`) are
accepted by the Python front end and the interpreter and rejected by the
self-hosted and Rust front ends; an empty file is an error for the Python
front end and an empty module for the other two; a tab is one column in
the hand-written front ends and eight in CPython.

Fixed eight more wrong answers in the typed codegen, each reproduced
against CPython before the change:
- `for c in s: ... continue` never advanced: the string loop had no
  increment block and `continue` jumped straight back to the condition.
  It now has `siter_incr`, like every other loop kind.
- `[q for q in range(2, 10)]` started at 0 and `range(0, 10, 2)` stopped
  after 0 and 1. The comprehension kept a second copy of the range walk
  that read only the last argument; both walkers now share `_range_args`,
  `_range_runtime_step`, `_range_has_more` and `_range_advance`, and a
  run-time zero step in a comprehension panics like the statement does.
- `[x for x in xs if a if b]` did not compile (the second condition was
  emitted after the first one's terminator); conditions are now chained
  through `lc_test` blocks.
- `isinstance(p, P)` on a typed instance was always False.
- `sum(xs, start)` accepted `start` and dropped it.
- `tuple(xs)` built a list box and printed as one.
- `x: str = None; x is None` segfaulted: typed pointer slots (str, typed
  list, typed dict) now test the pointer itself instead of boxing it.
- `rawstr_to_pystr(null)` read through the null pointer. It returns the
  None box now (the mirror of `pystr_to_rawstr`'s null arm), so `str(x)`
  and f-strings on such a slot print `None`.
The Rust oracle mirrors the comprehension changes, boxes non-string typed
lists through the list converters (they were read as strings), and bails
on `isinstance` over a typed instance or raw container instead of emitting
a wrong answer. Runtime prefix 485,853 B. `tests/test_semantics_vs_
cpython.py` pins the string-loop `continue`, four range comprehensions,
two multi-condition comprehensions, `sum` with a start and `tuple(xs)`
(364 tests); `tools/probe_battery.py` writes a deterministic baseline now
(run temporary paths masked, refusal reasons prefixed per plane), so
regenerating it changed 194 lines here against 4,110 before.
Known and unchanged after this round: a typed str slot that holds `None`
still crashes when used as a str (`len(x)`, `x + "a"`, `x.upper()`); set
iteration order is insertion order on the compiled planes and hash-table
order on CPython and the interpreter; `isinstance(x, bytes)` is True for
every str value (the bootstrap relies on it).

Typed lists now check both index bounds, on every access path. In
`silu/typed_codegen.py` eight list-index checks were hand-written; three
tested both sides and five only `adj < len` (`rawlist_get`, `rawlist_set`,
`rawlist_str_set`, and the inline element read and write). A negative index
is adjusted by adding the length first, so `xs: list[int] = [1, 2, 3]` with
`print(xs[-100])` turned into `-97 < 3` and read a word in front of the
array on `pybuild`, `siluc1`, and the Rust oracle, and `xs[-100] = 7` stored
outside the list. A ninth path, `l[i] += v`, had no check and no
normalisation at all: `l[-1] += 10` on valid code wrote in front of the
array and left the list unchanged, on `siluc`, `pybuild`, `siluc1`, and the
Rust oracle. The eight checks share one helper,
`PyobjRuntimeMixin._index_in_range` (`0 <= adj < len`), and the three inline
accesses (read, write, read-modify-write) share one guarded slot,
`TypedCodegen._inline_list_slot`; both are mirrored in
`reference/rust/src/bin/silu-conv.rs` (`FnB::index_in_range`,
`FnB::list_slot`; runtime prefix 485,733 B). `tests/test_ir_invariants.py`
reads the corpus `.ll` and requires a lower and an upper bound on every
branch into a list-index panic block, checks that `l[i] += v` adds exactly
the checks of a read plus a write, and holds at the source level that user
codegen touches a list's items only through the shared slot (80 tests; each
new rule was mutation-tested red). `tests/test_semantics_vs_cpython.py`
pins in-range negative reads, writes, and augmented assignments plus five
out-of-range panics against CPython, accepted on all six planes.

Closed all 96 open bug cells on the C backend (`selfhost/ir2c.si`): 67 now
behave like CPython, 28 became loud compile-time rejections, and 1 remains
the documented ASCII-only `upper()`/`lower()` boundary shared by all planes.
`ir2c` went from 1 TIMEOUT / 12 CRASH / 11 SILENT / 13 DIFF / 59 BADCODE to
0 / 0 / 0 / 1 / 0 across the 302-probe battery. That makes it safe on the
battery, not complete: it still refuses 134 of the 245 valid battery
programs, and the battery is the only evidence, so a construct no probe
covers is not guaranteed to be rejected.

Root-cause fixes on the C backend: `pstr_of` dereferenced a null `s` for
list boxes and `box_te` wrapped raw `list[int]`/`list[float]` words as `PObj*` pointers
(SIGSEGV); the runtime prelude stripper deleted the `PObj` family whenever a
program only used `plist(` (`call to undeclared function 'plist'`);
`DDICT`/`DLIT` helper names were minted before recursing into nested literals
(`redefinition of 'DDICT0'`); `list_get`/`list_set`/`dict_get`/`dicti_get`/
`silu_fdiv`/`ipow_i` had no bounds, missing-key, divide-by-zero, or pow
overflow/negative-exponent checks; `str_slice` ignored the step and
`str_add(a, a)` appended from its own buffer; `for ch in s` did not snapshot
the iterated string (infinite loop when the body rebinds it); `range()` had no
arity or step handling; dicts were mutated under their own loop unchecked;
`dict[K, float]` read back raw `i64` bits; `and`/`or` always produced `bool`
instead of the deciding operand; `if_expr` with unlike branch types produced
invalid C; `isinstance(x, (T1, T2))` only tested the second tuple element;
tuples shared the list tag; `match` or-patterns were silently treated as
wildcards; unannotated functions that fell off the end returned garbage
instead of `None`. The paths behind the 28 rejections now fail at compile
time with `ValueError("ir2c: ...")` (kwargs binding with
duplicate/missing/unexpected checks, call arity, undeclared names,
read-before-assignment, type-changing rebinds, loop-variable type conflicts,
method receiver types, nested dict literals, wrong-typed arguments) instead
of emitting `te("0", "int")` or C that fails to compile.
`tools/probe_battery_baseline.json` records those 134 ir2c rejects with
their reasons; no plane has an open bug cell in the battery.

Hoisted all 17 user-codegen mid-block `alloca` sites across
`silu/typed_codegen.py`, `silu/typed_expr.py`, and `silu/typed_call.py`
(`ival`, `fval`, `sc_result`, `iter_idx`, `riter_idx`, `siter_off`,
`siter_seq`, `range_counter`, `range_step`, `lc_i`, `fill_list`, `fill_i`,
`dict_iter_idx`, `pow_base`/`pow_exp`/`pow_res`, `ctor_i`) to `_entry_alloca`
and mirrored the hoist in `reference/rust/src/bin/silu-conv.rs` via a shared
`entry_alloca(b, base, ty)` helper (generalizing `MAIN_ALLOCAS` to
`Vec<(String, String)>` and registering `bool` locals after RHS evaluation to
match the Python twin's entry order). Previously, `int(s)` inside a
two-million-iteration loop overflowed the stack and segfaulted at every `-O`
level on both `pybuild` and `siluc1` because its `ival` out-parameter escaped
into `rawstr_parse_int`. Corpus user-function non-entry allocas dropped from
123+ to 0 (32/32 `ll` byte-identical on both pairs); extended
`tests/test_ir_invariants.py` with corpus-wide, 17-slot nested-shape, and
AST source-level gates, and added `long_loop_int_parse_stack` to
`tests/test_semantics_vs_cpython.py` (302 probes / 1,812 battery cells, 0
findings).

Structural root-cause hardening and permanent invariant gates: hoisted
`dict_rehash::reh_s` out of the `reh_scan_live` loop into the entry block
(eliminating per-entry stack growth on large dynamic dict rehashes);
stopped emitting dead `float_op` basic blocks in the five bitwise `pyobj_*`
runtime functions (runtime prefix 485,532 B, zero unreachable blocks);
turned two remaining silent `null_obj` fallbacks in `silu/typed_codegen.py`
(unknown attribute reads on typed values and `aug_assign` on undefined
names) into loud errors; and added two permanent test gates:
`tests/test_ir_invariants.py` (zero dead blocks, zero loop-body allocas,
zero one-sided signed `i8` upper bounds, loud predicate tables) and
`tests/test_repr_equivalence.py` (typed vs untyped equivalence against
CPython across both `pybuild` and `siluc1`).

Expanded `tools/probe_battery.py` from 290 to 301 probes (1,806 cells across
six planes) with receiver-type string-method matrices, separated builtin
matrices, and typed container matrices, catching and fixing `_coerce(I1, F64)`
so `float(True)` / `float(False)` work natively instead of failing with
"cannot coerce i1 to f64".

Closed all 17 open bugs on the Rust oracle (`reference/rust/src/bin/silu-conv.rs`)
across the 290-probe battery (`0 BADCODE`, `0 SILENT`, `0 CRASH`, `0 TIMEOUT`):
unknown function calls and undeclared names now bail loudly instead of emitting
calls/loads to undefined `@symbols`; `conv_dyn_for` uses `py_slot` instead of
hardcoding `%var` (and `conv_str_for` bails on module-level targets);
`eval_list_comp` checks `is_declared` before shadowing a typed global;
one-argument `d.get()` allocates `uniq_label("get_merge")` before branching;
function bodies track `FN_ASSIGNED` to bail on reads before local assignment;
and `str.split()` auto-declares as `list:str` instead of `STR_SLOTS` (fixing
`io/input_split`). All five planes (`interpret`, `siluc`, `pybuild`, `siluc1`,
`rust`) now have zero open bugs across all 290 probes.

Rebinding an existing class-instance local from a `list[Class]` element now
reuses the same `i8*` slot via `inttoptr` on both converters. Previously
`silu/typed_codegen.py` re-declared the name as a raw `i64` (minting a
second alloca `st.1`), while `reference/rust/src/bin/silu-conv.rs` reused
the `i8*` slot but lacked the `(Typed::I64, "i8*")` `inttoptr` arm (emitting
an invalid `store i64` into an `i8**` slot). Both planes now emit valid
byte-identical IR; `selfhost/silu_fe.si` restores the natural `st` name
(removing the `scan_tok` workaround) and `instance_slot_rebound_from_list_element`
pins the shape.

Unannotated functions that return on one path and fall off the end on
another now return `None` instead of `0` / `""`, closing the last open bug
on all product planes (`interpret`, `siluc`, `pybuild`, `siluc1`) across the
289-probe battery. Both `silu/typed_codegen.py` (`_infer_function_signatures`)
and `reference/rust/src/bin/silu-conv.rs` (`infer_ret`) now require
`definitely_returns(body)` before promoting an unannotated return type to an
unboxed scalar/str, keeping fall-through functions on the dynamic
`PyObject*` return ABI where falling off the end returns `None`.

One-argument `d.get(k)` on `dict[str, str]` is now loudly rejected at
compile time on all compiled planes (`dict[str, str].get() requires an
explicit default argument (e.g. d.get(k, ''))`) instead of silently
coalescing a missing key from `None` to `""`. Two-argument `d.get(k, default)`
and one-argument `d.get(k)` on dynamic / int / float dicts are unchanged.

ir2c expression and call fallbacks now fail loudly instead of silently
degrading to `0`, and `silu-conv.rs` supports `len(repr(x))` / `len(str(x))`.
All five `te("0", "int")` fallback returns in `selfhost/ir2c.si` (unknown
attributes, expressions, calls, methods, and call targets) now raise
`ValueError("ir2c: unsupported ...")`, upgrading 83 probe battery cells from
silent DIFF/BADCODE/SILENT/CRASH to loud REJECT. Running the m3/m4/m5
self-hosting toolchain caught two real latent bugs: `silu_fe.si:1123` used
a list comprehension for tuple unpacking that ir2c had been silently compiling
to `names = 0` (rewritten as an explicit `for` loop), and `ir2c.si`'s
`gen_for` called `self.expr(iter_node)` before checking `range`/`enumerate`
(moved after those checks, also eliminating double evaluation). In
`reference/rust/src/bin/silu-conv.rs`, `len()` of non-name `PStr`/`Pyo`
expressions now emits `pyobj_len_raw` byte-identically to `siluc1`.

Non-`@export` decorators are now rejected at the shared parse gate
(`silu/importer.py:_reject_unsupported_subset`), matching `silu_fe.si` and
the Rust front end (`only @export is supported` / `@export must decorate a
def`). Previously `visit_FunctionDef` only checked for `@export` and
silently dropped all other decorators on both the interpreter and
`pybuild`.

`del` of a non-subscript target is loudly rejected on every plane, and
typed `str * int` / `int * str` now works natively. Previously the
self-hosted and Rust front ends emitted a 2-element `["delete", name]` node
that the converters silently dropped; both front ends now reject
non-subscript `del` with `Delete of Name not supported` (matching the
Python front end), and both converters raise `NotImplementedError` on short
delete nodes as defense in depth. Typed string repetition (`s: str`, `s * n`
and `n * s`, including char views, bool counts, non-positive counts, and
UTF-8) now runs through `rawstr_repeat` (and `str_repeat` in ir2c) with P9
temporary ownership tracking instead of failing with "cannot coerce rawstr
to i64".

Sets print and repr as `{a, b}` / `set()`, `str()` and f-strings work on
containers, and three bugs in `rawstr_repr_escape` are fixed. `pyobj_print`
and `pyobj_repr_append` previously rendered sets with `[...]` brackets;
empty sets now render as `set()` and non-empty sets as `{...}`.
`pyobj_str_conv` now routes list/dict/set/tuple tags (4/5/8/9) to
`pyobj_repr_value` on the typed backend (gated by `_has_repr_value()` so
the pure-dynamic converter remains self-contained), so `str(xs)` and
`f"{xs}"` work on both dynamic and typed containers. Pinning
`repr_values_and_escapes` in the semantic gate uncovered three latent bugs
in `rawstr_repr_escape`: the quote-escape condition was inverted
(`esc_dbl` instead of `not(esc_dbl)`), `is_cntrl` used signed `< 0x20`
(treating all UTF-8 bytes >= 0x80 as control characters), and `esc_hex` was
unreachable dead code (sending control and UTF-8 bytes to `esc_named` as
`\'`). All three are fixed and pinned across control bytes, quotes, and
multi-byte UTF-8.

float repr and float `**` match CPython's boundaries on every plane.
`float_repr` previously ran `%.15g`/`%.16g`/`%.17g`, which switched to
scientific notation a decade early (`1e15` printed `1e+15` instead of
`1000000000000000.0`) and failed to print subnormals shortest (`1e-320`
printed `9.99988867182683e-321`). It now searches `p = 1..17` with
`%.*e` for the shortest `strtod` round-trip digits and formats with
CPython's thresholds (`decpt <= -4` or `decpt > 16`, unsigned `nan`,
signed `-0.0`), verified against CPython on 87,058 doubles (0 diffs),
synced to the self-hosted twin, Rust prefix snapshot (481,353 B), and
ir2c (`py_float_repr`, deduplicating `str_from_f64` and `silu_print_f64`).
Building it uncovered a latent bug in `llvmlite_text.py`/`llvmlite.si`:
`_fcmp_pred` silently fell back to `ge` for unknown predicates, turning
`fcmp_unordered("uno", v, v)` into `fcmp uge` (always true); all three
predicate tables now handle `uno`/`ord`/`>=` explicitly and raise
`ValueError` loudly on unknown predicates. General `float ** float` now
calls `float_pow_checked` (and `f64_pow` in ir2c), panicking loudly on
finite-operand overflow (`2.0 ** 1024` -> `OverflowError`), `0.0 ** -1.0`
(`ZeroDivisionError`), and negative-base fractional exponents (`ValueError`)
instead of returning silent `inf`/`nan`.

int() and float() of a string follow Python's literal grammar on every
plane. The compiled planes handed the text to libc: strtol stops at the
first underscore (int("1_000") answered 1), knows no 0b/0o prefix
(int("0o17", 8) answered 0), accepts trailing garbage (int("12abc")
answered 12) and saturates past i64; strtod accepts "0x1p3" and drops
"1.5x". The self-hosted front end reads its own literals through these
builtins, so under siluc/siluc1 the source text `0o17` compiled to 0
and `1_000.5` to 1.0. New runtime functions rawstr_parse_int and
rawstr_parse_float scan with Python's rules and answer a status; an
invalid literal is a ValueError panic, a base outside 0 and 2..36 is a
ValueError, and a value past i64 is an OverflowError. The Rust converter
calls the same functions and the C backend carries C twins. Two front
end bugs surfaced with it: the self-hosted and Rust lexers refused
`0x_1F` and `.5` (and the Rust one turned `.5` into 0.0), and
`to_int` tested "has an e" before the radix prefix, so `0xFE` went
through float() - it only worked because strtod takes hex floats.
Tuples became their own runtime type. They used to ride the tag-4 list
box, so the tag was the only place "this is a tuple" survived to
runtime and it did not: `print((1, 2))` came out as `[1, 2]`, nested
tuples inside lists and dicts lost their parens, `(1, 2) == [1, 2]`
answered True, and `isinstance(t, tuple)` could not mean anything.
A tag-9 box (same list struct) fixes all four - repr prints `(1, 2)`
with the one-element trailing comma `(1,)`, cross-type equality answers
False for == and raises on ordering like CPython, slices/concat/repeat
keep the tuple identity, and `isinstance` reads the real tag
(`_ISINSTANCE_TAGS["tuple"]` moved with the arm; the self-hosted twin's
own internal pairs are tuple literals compiled by this converter, so a
stale table there silently disabled the twin's statement-level rawstr
free - the ll gate caught it as conv-vs-pyll diffs on pop_clear and
dict_str). Pinned by four new semantic-gate cases (expected values from
real CPython).

Also in this round, from the four-plane differential battery
(CPython / interpret / siluc / pybuild / siluc1->clang, 130+ probes):
the self-hosted FE now parses Python's pow precedence (`-2 ** 2` is -4)
and loudly refuses f-string format specs/conversions and the debug form
(the reference FE already did); the interpreter refuses `global`,
`nonlocal` and the walrus operator at the shared parse gate instead of
silently dropping them (its `sorted` is Python's sorted - the old
"silently ignored" claim was wrong); the C backend copies str values on
dict and list element stores (`d[k] = s; s += "!"` once corrupted the
dict's entry through the shared pointer, str_add's in-place branch);
and the wasm backend traps loudly instead of declaring nameless globals
and evaluating unknown expressions to 0.

`str.find/rfind/index/startswith/endswith` gained CPython's start/end
arguments on all four planes: the boxed method map used to truncate
extra arguments silently (`"abcabc".find("c", 3)` answered 2 where
CPython answers 5, `str.index` with two arguments refused outright).
New range runtime (`rawstr_find_range`/`rawstr_rfind_range`/
`rawstr_starts_range`/`rawstr_ends_range`, plus `rawutf8_cp_count`
reuse): negatives count from the end then clamp at 0, beyond-length
clamps at the length, matches start only at code point boundaries, and
the answers stay in the absolute code point coordinate system
`len(s)`/`s[i]` use. ir2c grows the same helpers in C (typed str
receivers only; a dynamic receiver refuses loudly rather than emitting
wrong-type C). Two multibyte and clamping pins in the semantic gate.
`str.replace` with an empty pattern now interleave.new at every code
point boundary - the runtime returned the receiver, which the caller
frees after the call, so the answer dangled (len 0); ir2c's C version
returned s the same way, and its no-match path too.

### Unreleased (1.25.0)
A semantics round: compiled Silu agrees with CPython on a class of
programs that used to answer wrongly or crash while every byte gate was
green. `tests/test_semantics_vs_cpython.py` pins each case on both the
Python and the self-hosted plane (231 checks),
`tests/test_asan_runtime.py` runs the same programs under a real
AddressSanitizer, and `tests/test_asan_compiler.py` runs the compiler
itself under one.

- **iterating a container that changes under its own loop**. A typed
  dict loop hoisted its table/keys/vals pointers once, so a store in the
  body that reindexed the table left it walking freed arrays (values
  silently skipped, then a segfault), and it walked the hash table
  instead of the insertion order. Typed dicts now iterate, print and box
  in insertion order (reindex compacts in entry order; a value store
  never reindexes). Any insert, delete or reindex in the body is a
  `RuntimeError` at the next loop step - CPython's own rule, stricter for
  a delete paired with an insert. Dynamic dicts and sets are watched the
  same way; list loops read the live length (a worklist `for x in xs:
  xs.append(...)` now sees its own additions); a str loop whose body
  rebinds the iterated name walks a snapshot.
- **comprehensions**: a tuple target (`[n for n, s in rows]`) binds its
  names - it was skipped silently, and after a `for n, s in rows` loop
  the answer was `[2, 2]`. Targets are scoped to the comprehension: a
  shadowed name is restored, and a typed slot takes elements unboxed when
  the iterable states their kind. All three front ends parse tuple
  targets (two used to reject them).
- **`dict[str, str]` ownership**: an entry is the dict's buffer, so
  readers borrow it. `x = d[k]` copies (it aliased, and `x += "!"`
  wrote into the dict), and a `get`/`setdefault` left as a statement is
  no longer freed (that freed the dict's own value). `dict[str, str]`
  works as a parameter and return kind.
- **`del xs[i]`** on a typed or dynamic list shifts the tail and checks
  the bound (it boxed the list and popped the copy: SIGSEGV).
- **dict `==`** compares contents (boxes were compared: always False).
- **strbuf**: the non-constant constructor resolved `llvmlite` names
  through an unbound global (NameError regression).
- **IEEE-754 edge literals** (subnormals, -0.0, DBL_MAX, run-time
  infinity) no longer hang or mis-compile the self-hosted planes; an out
  of range float literal is rejected by all three front ends.
- **integer pow** is exact for runtime exponents; **`range` step** is
  honoured and `range` as a value is rejected loudly; **`count` /
  `index`** dispatch on the receiver's kind; **`print([None])`** prints
  None; **keyword arguments** bind by name; **`s += f()`** evaluates
  `f` once; shift counts and `int(float)` are range-checked.
- **rejected loudly** where the Python plane used to compile something
  else: default parameter values, `*args`, loop `else`, wrong arity,
  a comprehension target shadowing a slot with elements of another kind,
  a loop variable reused across two key kinds, and a name read before its
  first assignment in a function (Python's UnboundLocalError; the
  converter died with a bare `KeyError`).
- **front ends**: the self-hosted one crashed on a module-level
  attribute store (`h.n = 5`) and now gives the Python plane's messages
  for defaults and loop `else`.
- **gates**: the .ll parity harness verifies each corpus module with
  llvmlite (a non-dominating phi sat in the runtime prefix for a whole
  session - every plane emitted it, clang assembled it); `tools/gates.sh`
  keeps the full pytest log on failure; lint runs under pytest; the
  Rust oracle mirrors every converter change and its prefix snapshot is
  regenerated by `tools/regen_rust_prefix.py`.
- **C backend (ir2c)**: a str `+=` on a module-level name, concat into a
  borrowed buffer, and `dict[str, str]` reads hand out copies.
- **memory safety, under a real AddressSanitizer** (new gate
  `tests/test_asan_runtime.py`, 124 checks). Two runtime walkers read one
  byte past every exact-size string buffer (`pystr_cp_entry` and
  `rawstr_cp_off_at` came round once more for their sentinel offset), and
  `s = s + s` appended a buffer to itself through a realloc that could
  release the source under the copy (use-after-free, a corrupted tail).
  The first one crashed the compiler binary itself - five crash reports
  in one session, none of them on demand. Every earlier "asan clean"
  verdict in this repo was vacuous: clang instruments only the functions
  that carry `sanitize_address`, and a `.ll` input has none, so
  `clang -fsanitize=address x.ll` linked the runtime and checked nothing.
  `tools/asan_run.py` attributes the module first and proves the
  toolchain with a known over-read before any program counts as clean.
- **`str.find` / `rfind` / `index` answer code point positions** on
  multi-byte text too. They returned the BYTE offset, so `s[s.find(x)]`
  read the wrong character whenever a multi-byte character preceded the
  match. Pinned on four implementations: both converter planes, the
  Rust oracle and the C backend.
- **the self-hosted converter segfaulted on every attribute store to an
  instance read out of a typed list** (`it: Rec = items[i]` then
  `it.ret = v`) since 2026-10-25. `_field_slot` asked
  `str(inst_ptr.type) == "i64"`, which is never true in the native twin
  (its type records have no `__str__`), so the bare i64 word was used as
  a pointer. No corpus file had the shape; `selfhost/ir2c.si` does, and
  `siluc1` could not compile it at all. The check is the cached-type
  compare now, and the text renderer names a null operand instead of
  dereferencing it.
- **mutating methods answer None**: `r = d.clear()` stored the void
  call's result (invalid IR that clang rejected with an internal
  message), and `xs.append(x)` evaluated to the list itself. The boxed
  method table's `has_result` column had never been read - both branches
  of its return statement were identical - and it is False for
  `startswith`/`endswith` too (a raw i1 that gets boxed afterwards), so
  the decision is made by name (`_NONE_RESULT_METHODS`).
- **the compiler binary itself is under the sanitizer too**
  (`tests/test_asan_compiler.py`, slow layer): the instrumented
  compiler must bring every corpus file, `selfhost/ir2c.si` and its own
  converter through with no report, exit 0 and the same bytes as the
  normal binary.
- **documented boundaries**: `upper()` and `lower()` map ASCII letters
  only; `print(a, b)` evaluates and writes its arguments one at a time,
  so a later argument that mutates an earlier one prints differently
  from CPython (docs/semantics.md §2 and §3.6).

### v1.24.0
The oracle shape round: the Rust reference gains the 2-arg `get`/`pop`/
`setdefault` family on str-valued dicts, augmented subscript on both
dict families, non-empty dict literals, and dynamic `pop` semantics
(1-arg miss panics, 2-arg miss returns the default, None included). The
round caught invalid IR shared by every plane (a str value passed as a
bare pointer) and fixed the strbuf constructor's double-pop side effect.
The dead `cp_offset` walk retires from the runtime prefix.

### v1.23.0
The str method family across all four planes: `strip`, `split`,
`replace`, `lower`, `upper`, `find`, `index`, `startswith`, `endswith`
and the predicates, byte-identical with CPython (`index` on a miss
raises instead of answering -1). Local dict slots and the inter-function
blank-line rule are fixed.

### v1.22.0
The dict/list/instance-global capability expansion: membership, `pop`/
`clear`, local dicts, module-level record instances with method calls,
str-key stores and boxed joins. Six capability pins join the corpus.

### v1.21.0
P9 concat ownership: the converter tracks temporaries across concat
chains so a 300k-link `+=` holds constant memory (6.1MB -> 1.15MB).

### v1.20.0
Match dispatches, an optional compile daemon, and a faster twin VM.

- **match int-literal cases dispatch (P8)**: an all-int-literal match
  lowers to an LLVM switch (byte-identical across the three
  converters) and a wasm br_table; the wildcard body lives outside the
  match block and the assembler emits the index bytes before 0x0E.
  Non-eligible matches keep the icmp chain. New corpus
  benchmarks/match_int.si: ir 22/22, ll 21/21, wat2wasm 34/34,
  wasm corpus 16/16, compile 21/21.
- **siluc daemon (optional)**: `siluc --serve` + `SILUC_DAEMON=1`
  forwards transparently; content-keyed build cache makes repeat
  compiles ~0ms (vs ~160ms); fork-isolated requests, direct path
  unchanged. Protocol: diagnostics stream before an EOF-delimited
  verdict line; request children reset SIGCHLD.
- **irvm twin speedup**: inline hot dispatch arms, frequency-ordered
  opcode chain, pc/end/sbase in locals with frame lists touched only
  at switches - fib(28) 115ms -> 60ms, beating monty (~88ms exec) and
  within 1.2x of the hand-written Rust VM.
- **ir_interp loud depth caps**: 300k-deep JSON nesting and
  f(200000)-deep user recursion used to SIGSEGV; both bail with
  "ir_interp bail: ..." + exit 3 now.

### v1.19.0
The self-hosted compiler ships to the browser (the WASM workflow).

- **wasm_backend.si**: IR JSON -> WAT. The corpus (15/15) runs
  byte-identical to CPython through the browser pipeline: int/float/
  bool arithmetic, lists, str-keyed and int-keyed dicts, list[float],
  str ABI v2 (16-byte [blen][clen] prefix, O(1) len, value semantics,
  in-place narrow-window extend), flat record classes with match
  narrowing, and the Json tagged-union layer ($jbox).
- **wat2wasm.si**: a pure-Silu WAT -> wasm64 binary assembler -
  tokenizer, structure pass, canonical LEB128, type dedup, folded-WAT
  post-order emission, exact decimal->binary64 (dec_bits, 13k-vector
  differential vs CPython). 33/33 corpus files byte-identical to the
  wabt CLI; 19ms per fib. The playground drops the 0.66MB wabt.js.
- **str temp lifetime**: one-expression subscripts no longer leak the
  whole-source element copy - rawlist_str_get/slice results register
  as owned (keyed by the SSA value's NAME string) and the char view's
  RAWSTR coercion frees the parent; function boundaries clear the
  tracking (llvmlite names restart per function). Both codegen planes
  aligned: one field-store copy, after the base load.
- **ir_interp loud-fail**: a two-pass pre-check bails with
  "ir_interp bail: <reason>" + exit 3 outside the int-only subset
  (the float-const parse hang root cause fixed); the interpret plane
  maps main()'s return to the process exit code.
- **playground live** at https://silu.askender.xyz/playground/ - 18
  inline examples, real .wasm compilation through the self-hosted
  wat2wasm (no wabt dependency), morphing WASM run button; deployment
  is one command (tools/deploy_playground.py).
- **CI**: a wasm gate job (shim/run/backend/corpus/wat2wasm/compile)
  with pinned wasi-sdk 34.0 + wabt 1.0.42.

### v1.18.1
Runtime: code point offsets get a side cache; the dynamic layer goes
code-point correct.

- `rawstr_cp_off_at`: a 1024-slot hint table caches each non-ASCII
  string's full codepoint->byte offset array (keyed by struct pointer,
  validated by len+cp, purged on free; ASCII keeps the O(1) fast
  path). Per-char loops over non-ASCII strings drop from O(n^2) to
  O(n) - a 50K-code-point loop went from minutes to 0.3s.
- Dynamic-layer str semantics fixed to code points (CPython parity):
  `len()` counts code points (was byte length), `s[i]` indexes and
  bounds-checks by code point and copies the whole UTF-8 sequence
  (was a single byte), `s[a:b:c]` clamps and steps in code points.
  Evidence: `len(chr(0xa7))` compiled to 2, now 1; `ord(s[0])`
  compiled to 128, now 167.
- Self-contained walkers (pyobj_utf8_cp_count/offset) for the early
  runtime creators; oracle user-part char-view rewired to the cached
  accessor. const/tagged prefixes re-pinned; oracle ll 19/19.

### v1.18.0
strbuf: an explicit, reference-semantics growable buffer (P1 / 1b-lite)

- str semantics and emission untouched; the acceptance for the
  landing commit was the ll gate staying byte-identical on all
  pre-existing corpora. The new type fills the measured hole: the
  same-concatenation spelling through an instance field or a
  function boundary degraded ~1100x (34.9s vs 0.03s for 3M pushes,
  reference/P1_STRING_RESEARCH.md); with a buffer it is 0.07s in
  ANY context.
- API: b: strbuf = strbuf() / strbuf(x) (ctor always copies; alias
  is b = a); b.push(s) appends in place O(1) amortized anywhere;
  b.to_str() snapshots as an immutable str; len(b) reads code
  points; assignment/passing/returns share the i8* pointer like
  list/dict (a buf parameter selects the dynamic function ABI).
  v1 relaxation: b[0] / b == s / for ch in b / print(b) read the
  content snapshot instead of failing (documented in the RFC).
- front ends needed ZERO changes (annotations pass through as
  strings); the Rust oracle is fully synced: selfhost/strbuf_probe.si
  is the 19th ll corpus file, conv vs rustconv 19/19 byte-identical.
- self-host sources deliberately NOT migrated: a census of
  silu_fe.si shows every concatenation is the local `x = x + t`
  shape already inside the in-place window (18 unescape table sites
  + 3 lexer sites) - no field/cross-function hot loop exists to fix
  (the batch-2 premise; recorded in the research note).

### v1.17.0
string globals are content-addressed and interned, booleans are singletons (proposals P6+P2+P5) - .ll output changes, semantics unchanged

- global names for string constants switch from
  `str_{len(module.globals)}` (a running counter over ALL module
  globals, so any declaration reorder shifted every later string name)
  to an escaped form of the content: `str.<safe bytes>` with every
  other UTF-8 byte as `_xx` hex, e.g. `@"str.OverflowError_3a_20integer_20overflow_20in_20add"`
- `_` is escaped too, so distinct contents always map to distinct
  names; duplicate contents keep deterministic `~N` suffixes until
  constant interning lands (P2)
- benefits: output diffs and incremental compilation no longer
  renumber unrelated strings; third implementations stop needing the
  "global slot model" (STR_BASE/TAGGED_SLOTS/function-method-capture
  counting) - the Rust twin deleted that entire accounting
- all planes re-verified byte-identical: ll 18/18, IR 19/19,
  full pytest suite, and the self-hosting fixed point
- constant interning (P2): a hit on the bare content name reuses the
  existing global instead of emitting a second definition - the '~N'
  duplicate suffixes vanish and constants collapse to one definition
  per content. silu_fe's output drops 1,137 constants (263 unique,
  71% redundant bytes) to 262 unique / 0 redundant; total .ll shrinks
  ~51.5KB on that corpus file. The explicitly named runtime panic
  globals (str_keyerr/str_idxerr/json_typeerr) are ABI-shaped single
  instances and stay named as-is (recorded residue, not interned).
- interning exposed a latent bug in BOTH runtime/user split
  synthesizers (python runtime_cache.py and the C driver siluc_main.c):
  their prefix-symbol scans only matched `= global`, never
  `= constant` - unreachable before because the two halves never
  shared a constant name. Both now synthesize `external constant`
  declarations; the C scanner also gained within-line keyword bounds
  and bracket-type termination (an initializer could leak into the
  external declaration). Regression tests added on both sides.
- boolean singletons (P5): @silu_true/@silu_false are two immortal
  constant boxes (tag 3, private payload); create_bool became a bare
  select (zero allocations) and `x is True/False` a single pointer
  compare replacing the old 11-opcode
  and(non_null, and(tag==3, payload==want)) walk - null covered for
  free, semantics aligned with CPython's bool identity. Runtime
  contract: any future recursive pyobj release must exempt tag-3 from
  free; audited that nothing but create_bool constructs a tag-3 box.
  This work also fixed a text-layer llvmlite bug (struct constant
  initializers double-wrapped pre-adopted Constant elements and
  printed object reprs - the singletons are the first non-zero struct
  initializer), taught the self-hosted llvmlite.si the gv_const_bitcast
  twin the Python layers already had, and hardened BOTH split
  synthesizers once more: struct-typed constants ({i32, i8*}) contain
  a comma, and a comma-terminated type capture truncated the external
  declaration (`external constant {i32`) - bracket pairing now takes
  precedence over the comma cut on both sides.

### v1.16.2
large-file frontend memory regression fixed - full self-hosting CI restored

- root cause: v1.15.0's copy-into assign wiring converted the subscript
  BASE eagerly for any `x = <subscript>` with a str target and used it
  only for list[str] bases - every other shape (the lexer's
  self.src[a:b] lookahead slices) leaked a whole-source rawstr_copy per
  iteration: the self-hosted front end needed >15GB (OOM-killed) on its
  own ~12k-line converter; the matcher now requires a statically-known
  list[str] name before emitting anything
- measured: full flat.si through the self-hosted front end 20GB/OOM ->
  1.0GB, rc=0, IR byte-identical to the python plane
- companion fixes for the restored full-corpus parity: nested functions
  in the flattened converter no longer capture the ir module (Rust
  no-capture semantics) - rawdict value boxing and is-None constants
  route through self; three module-capture lambdas removed
- typed_codegen_flat.si returns to the frontend parity corpus (19
  files) and test_pipeline_fixed_point returns to the release gates;
  regression guards added (no dead base copy in the .ll, AST scan for
  module captures in nested functions, end-to-end flat.si parse)

### v1.16.1
release readiness: reproducible CI and a relocatable binary toolchain

- pin the lint contract and use project dependencies in CI; manual
  self-hosting gates are now actually dispatchable
- installed-wheel bootstrap generates sources and native tools in a
  per-user cache, never in the package installation directory
- portable native linking and target triples for Linux and x86_64;
  cold driver cache creation and artifact packaging fixed
- funcref tables now emit constant-expression bitcasts for their i8*
  elements: newer clang silently accepted the raw signatured function
  reference, Apple Clang 16 rejected it as an array element type
  mismatch (dual-valid FormattedConstant + fn_const_bitcast on both
  planes, plus a .ll-shape regression test)
- split-module runtime declarations now carry real signatures (balanced
  -paren extraction) instead of vararg `(...)` placeholders, which Apple
  Clang 16 rejected against the runtime's fixed-signature definitions
- public binary archives, examples and bilingual release documentation;
  all four platforms (macOS ARM64/x86_64, Linux ARM64/x86_64) are
  published on silu-lang Releases - Intel-Mac pins llvmlite 0.45.1
  (newest Intel-Mac wheel) and builds on macos-15-intel
- known follow-up: a large-file front-end memory regression (the
  self-hosted front end needs >15GB to parse the ~12k-line flattened
  converter directly) is documented in docs/distribution.md; the
  oversized single-file case is excluded from frontend_parity_corpus
  and the pipeline fixed point runs on the dev machine until it is fixed

### v1.16.0
interprocedural contracts: require() - modular proof composition

- require(cond): a no-op in every runtime plane, proof-time only;
  the typed backend compiles it to constant true
- a function's proof stands ALONE under its declared domain - no
  caller narrowing, removing a caller never invalidates anything;
  call sites are separately verified against the contract
  (fresh-name instantiation, caller path conditions)
- spectral with require goes green end to end: a() proves safe
  under i>=0,j>=0; the loop-bound call sites satisfy the contract;
  safe_div(10, x-x) is a CONTRACT VIOLATION with witness
- and/or in the Z3 expression converter; empty domains are
  vacuously safe (pinned); prove suite 7 -> 24

### v1.15.2
distribution + prove v2 + transform equivalence: the roadmap closes

- silu bootstrap: one command builds the zero-Python toolchain from
  the package's own sources (mtime-incremental); prebuilt binaries
  ship on GitHub Releases (4 platforms), NOT pip'd; tools/ +
  selfhost/ join the wheel - clean-venv end-to-end verified
- prove v2 path sensitivity: obligations carry direction-applied
  path conditions + live env bindings; gcd's guarded a%b went
  false-positive -> PROVED SAFE; over-suppression checked both ways
- transform-equivalence proofs (roadmap Phase 3): borrowed-str
  callee contract + rawlist writeback guard discharged over Z3,
  mutation-verified - the three-phase symbolic roadmap is fully
  delivered
- legacy bare-word CLI layer now knows all subcommands (bootstrap
  was being eaten as a filename)

### v1.15.1
prove v1.1: real-code ready + release smoke

- assignment visibility: Silu assign/ann_assign fell through the
  executor's C-style AssignmentHandler - checked operations inside
  assignments were invisible; now evaluated and recorded everywhere
- loop-condition crash fixed: tuple-tree conditions converted back
  to infix before ast.parse; unparseable conditions skipped
  (conservative direction)
- two new abort families: subscript bounds (statically-known
  lengths, witness i=-1 / proved-safe i%3) and literal KeyError
- parse_number (the real jsonparse scanner) analyzes cleanly and
  proves ok - roadmap Phase 2 exit criterion material; prove suite
  7 -> 16
- release: clean-venv pip smoke (interpret/ir/prove/build), version
  drift fixed (1.15.0 everywhere), README gains the prove row

### v1.15.0
performance parity + panic-free proofs: copy-into endgame, silu prove

- P1 copy-semantics endgame: rawlist_str_copy_into (dst.cap >=
  src.byte_len verdict, geometric grow, null-dst allocate); wordcount
  24.8 -> 8.8ms = 1.74x vs Rust; suite geomean 1.0x vs Rust.
  Negative-index underflow bug in rawlist_str_get fixed en route
- P2 silu prove (Phase 2 v1): Z3 panic-free proofs for division/
  modulo; reachable aborts carry witness parameter values;
  a/(b*b+1) proved safe by algebraic reasoning; sound-in-safety-
  direction with the guard limitation pinned by test
- P3: exec plane json_* builtins (last plane gap closed); CI gates
  weekly; runtime slimming closed by LTO+dead_strip evidence

### v1.14.0
S4: sum-type ownership settled - reference model, explicit frees, Z3 pairing proofs

- ownership audit (RFC 8b): construction = owned, y = x = shared
  reference, container reads = borrowed; per-slot compiler drops
  formally rejected as unsound; json_free ships as move discipline
- static census pins every tagged_free to json_free or the
  recursive trio; probes cover pool-sentinel sharing, deep-tree
  teardown, borrowed-read survival
- Z3 pairing proofs: list walk frees exactly the pushed slots,
  dict walk exactly the live entries (tombstones never fire),
  dispatch routes each tag to exactly its own teardown -
  mutation-verified (the S1 dispatch-bug shape goes red)
- json_* argument paths and _build_raw_list route through the
  single-evaluation helper (str-constant elements were boxing);
  m4/ir2c plane skips the Json twin - closing the S3 round's
  'phantom' full-suite failure (it was this, not a race)
- full suite 1268 passed, zero failures

### v1.13.1
S3: jsonparse over the Json sum type, four planes agree

- the id/name WIP bug solved: tagged_dict_free read field 4 (the
  open-addressing table - small entry indices) as the value array;
  vals is field 6; freeing table entries as pointers segfaults on
  two-live-key dicts
- benchmarks/jsonparse_json.si: full parser on tagged blocks, all
  four planes (incl. the Rust twin) byte-agree on the 87KB doc
- measured honestly: Json twin 10.1ms vs class twin 8.9ms - net
  1.2ms SLOWER; per-read tag dispatch + checked unwrap outweigh
  the construction saving (RFC 7c); inline tag checks are the
  optional follow-up

### v1.13.0
S2: the built-in Json sum type lands on every plane

- `x: Json` / `list[Json]` / `dict[str, Json]` annotations: tagged
  blocks ride the raw container slots as pointer bits (no new
  container runtime); literal build, subscript read/write, append,
  for-iteration all channel through
- json_tag/int/float/bool/str/free builtins with checked unwrappers
  (loud TypeError on wrong member, the abort policy), fully
  open-coded emission (.si Rust nested-item semantics)
- interpreter + CPython planes agree byte-for-byte with the typed
  binary; S1 benefit measurement had revised the jsonparse
  projection to ~0.3-0.4ms (construction only 1.20x mixed) - this
  lands for expressive completeness
- two cross-plane bugs fixed en route: value re-evaluation in the
  coercion helper (read_stdin called twice -> silent empty output)
  and a nested-function capture violation

### v1.12.0
sum-type runtime, stage S1: the tagged emitters land (lazy, byte-identical)

- _emit_tagged_core/_emit_tagged_frees: 8 functions over the
  16-byte {tag, payload} block; three-tag dispatch frees; recursive
  list/dict teardowns modeled on rawdict_str_clear
- storage reuses rawlist/rawdict slots element-wise (8-byte
  patterns) - the RFC's rawlist_tagged family collapses to two
  free-walks
- lazy _ensure_tagged_runtime with a base-__init__ sentinel
  (getattr is not dual-valid); corpus 16/16 unchanged
- probe tests build/read/tear-down int+str+list trees and a dict
  tree; the probe caught a dispatch-chain bug (missing dict check
  segfaulted scalar frees) before any gate could

### v1.11.5
view materialization pooled: s[i] at parity with hand-written ord()

- v1.11.4 correction: the char pool sat on rawstr_char_at, a dead
  emitter (zero call sites; the dead-code scan's .si-text exclusion
  had masked it) - its 0.8ms was noise. Real hot path: the
  view->RAWSTR materialization (2 mallocs + memcpy + SIMD cp count
  per char)
- rawstr_char1(data, seq): one-byte code points from the shared
  pool, longer ones copy, one call at the expression site;
  rawstr_char_at deleted; phi dominance bug caught by llvm verify
  and fixed
- inline strategy measured and rejected: clang -O2 already inlines
  the small runtime fns; alwaysinline on char1 is negative
- jsonparse 9.8 -> 8.0-8.5ms (0.6x); scan probe at parity with the
  ord() idiom (~5ns/char). Residual gap == construction cost:
  sum-type RFC promoted to the closing move (share 12% -> ~24%)

### v1.11.4
single-code-point cache: s[i] stops mallocing (CPython latin-1 model)

- 256-entry lazy pool + cap=-1 immortal sentinel (rawstr_free
  skips), rebinding-safe; multi-byte code points keep the copy path
- llvmlite_text: aggregate None constant now spells
  zeroinitializer (was invalid IR); si twin synced
- jsonparse attribution revised by measurement: construction is
  only 12% of runtime, the per-char 1-byte str allocation was the
  real 5.4ms - pool removes it (9.8 -> 9.0ms official); residual
  is three non-inlined runtime calls per char, recorded as the
  next layer
- S0 probe (sum-type RFC): tagged construction 1.96x vs pyobj
  (tools/probes/), meets the go bar on construction; RFC outcome
  section revised with the 12% finding

### v1.11.3
subscript type inference + sum-type RFC + symbolic phase 1

- type inference: element/value kinds for subscript reads of
  annotated containers (list[int][i] is an int, xs[1:] is a
  container, s[i] a 1-byte str); int/dict paths lose the pyobj box;
  honest negative: the str-element path got slower (0.66x -> 0.61x
  on wordcount) because it exposed rawlist_str_get's copy semantics
  - two heap ops vs one; root fix is borrowed reads / buffer reuse,
  folded into the RFC
- rfc: docs/rfc_sum_types.md - tagged unions for heterogeneous
  containers (16-byte single-block values, rawlist/rawdict tagged
  element families, v1.7.1 borrow discipline generalized), staged
  S0-S4 with a >=2x go/no-go probe
- symbolic phase 1 (roadmap): invariant proofs for the raw families
  - rawstr_append capacity (incl. cap0==0 bootstrap), rawdict slot
  discipline (in-table first probe at every width, 3:2 load trigger
  with doubling, sentinel-safe encoding), utf8 cp bounds; mutation-
  checked

### v1.11.2
quality pass: dead code, docs archive, symbolic roadmap, subprocess coverage, _convert_call split

- dead code: 24 verified-unreferenced functions removed (AST-precise
  scan; visit_*/_execute_* protocol families and llvmlite_text's
  .si-plane references correctly exempted)
- docs: 8 superseded snapshots -> docs/history/; symbolic execution
  kept by decision with docs/symbolic_roadmap.md (Phase 1 raw-family
  invariant proofs, Phase 2 'silu verify', Phase 3 transform
  equivalence)
- coverage: subprocess measurement wired through gates (conftest sets
  COVERAGE_PROCESS_START, repo-root sitecustomize.py) -
  static_gate 0->100%, llvmlite_text 0->84%, runtime_cache 0->72%
- modularization: _convert_call 961 -> 61 lines + 4 _call_* methods
  (byte-identical; fall-through branches via None sentinel)

### v1.11.1
quality pass six-pack: emitters split, metadata, CI layers

- modularization: both runtime emitters split byte-identical
  (_create_raw_list_runtime 3480 -> 30 + 12 _emit_* families,
  _create_dict_runtime 1536 -> 8; panic-string globals promoted to
  self attributes, pure-type constants reconstructed per emitter)
- metadata: pyproject 0.10.0 -> 1.11.0, silu.__version__, silu
  --version, dead mlir dependency dropped
- negative finding: llvmlite_text.py is byte-locked to
  selfhost/llvmlite.si WITHOUT flattening - return annotations enter
  the IR there (func_def slot 6) and the typed backend gives them
  real semantics; the fixed point caught a 3.6KB numbering drift.
  Converter sources are safe (flatten strips annotations). Locked
  copies must stay unannotated.
- negative finding: typed_call <-> typed_codegen clone windows are
  emission idioms, not logic duplication - deliberately not harvested
- interpreter.process_control_flow complexity 52 -> 23 (class/enum
  definition and the for-loop variants extracted)
- repo hygiene: 115 untracked scratch files -> .attic/, build
  artifacts gitignored; working tree clean
- ci: two-layer workflow (fast 1133 tests / gates on dispatch), ruff
  baseline F403/F405 pinned in pyproject - 'ruff check' genuinely
  green

### v1.0.0
COMPLETE SELF-HOSTING: fixed point byte-identical


### v1.1.0
root-cause hardening: loud panics, flatten guards, scoped funcref table, boundary suite


### v1.2.0
modularization step A: runtime-emission methods -> silu/pyobj_runtime.py

- docs: post-self-hosting roadmap - P1 quality depth (scope audit CI, symbolic-execution invariants), P2 modularization plan (four byte-identical steps), P3 language gaps; trap list consolidated
- scope-discipline CI audit: static AST checks, mutation-tested

### v1.3.0
symbolic invariant proofs for the pyobj container runtime


### v1.4.0
runtime .o cache: silu build 0.72s -> 0.32s (2.2x), opt-in via SILU_RUNTIME_CACHE=1

- bench harness: three-toolchain timing (interp / silu build / rustc), converter stage isolated both planes

### v1.5.0
docs: post-self-hosting engineering summary - v1.1.0 through v1.5.0 (hardening, modularization step A, symbolic proofs, 2.2x compile cache, pyobj-free static print); three-plane speed table; pyobj consumption census

- print specialisation: static scalars/strings print without pyobj boxes
- docs: RFC on compiler staticisation - measured 1% raw-param potential today, three-tier value ranking, sum-type path deferred

### v1.5.1
lazy CLI imports + Silu in-body import syntax (v1.5.1)

- bench: four-pipeline compile comparison + rustc cache verdict

### v1.6.0
full-pipeline self-hosting: front-end completion + pipeline fixed point (v1.6.0)

- silu_fe: fold subscript aug-assign into aug_assign with subscript target
- silu_fe: parse 'import x as y' and register the alias (fe_register_alias)

### v1.6.1
siluc: the monolithic self-hosted compiler - one process, source to LLVM IR (v1.6.1)

- benchmarks: C twins for fib/mandelbrot (clang plane for language comparisons)

### v1.6.2
link-time dead_strip: binaries keep only referenced runtime functions


### v1.6.3
static gate: --static turns silent pyobj fallback into a loud error


### v1.7.0
match class patterns with narrowing: the cheap sum-type route (v1.7.0)


### v1.7.1
borrowed str parameters: jsonparse 78.7ms -> 8.3ms (9.5x, rust 1.9x)


### v1.8.0
siluc: a C driver - one command, zero Python, rustc-shaped (v1.8.0)

- benchmarks: fresh four-plane report - silu native 0.9x vs rust (geomean)
- ir interpreter: subscript/attribute aug-assign targets, n-ary and/or
- subset completion: set.discard + dict/set comprehensions on all planes
- typed backend: rawlist call aliasing writeback + instance-word locals
- daemon: measured a wash, removed; negative result recorded
- benchmarks: post-P0..P3 four-plane report

### v1.9.0
C ABI: @export + from c import - Silu calls C, C/Rust call Silu (v1.9.0)


### v1.9.1
quality: ruff-clean (F401/F841), tools/attic split

- docs: C interop + siluc usage in README (en/zh) and docs/interop.md
- docs: speed benchmarks page - run + compile tables, evolution, methodology
- docs: memory management - two disciplines, measured, and why no borrow checker
- docs: Rust vs Silu memory-safety comparison table in memory.md
- modularization step B: typed_expr.py mixin split (byte-identical)

### v1.10.0
quality: ruff tail + return-type annotations on the mixin families

- modularization step C: typed_match.py + typed_call.py (byte-identical)

### v1.11.0
modularization step D: _convert_node_scoped dispatch extraction (byte-identical)

- _convert_node_scoped 1891 -> 762 lines: the five largest branches
  (assign/ann_assign 386, subscript 309, aug_assign 170,
  subscript_assign 170, comprehension 98) extracted to _conv_* methods
  with one-line delegations; dynamic-getattr dispatch rejected (typed
  backend does not lower getattr calls; sequential delegation is fully
  inside the verified .si subset)
- acceptance: 16-program corpus .ll byte-identical across the refactor,
  converter + pipeline fixed points re-established, native parity green

## v0.x — Pre-Self-Hosting Foundation

Early development: interpreter, IR generator, symbolic executor,
typed backend construction, C analysis frontend. 53 tags from initial commit to v0.25.0.
