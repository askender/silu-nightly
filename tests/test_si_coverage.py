"""tools/si_coverage.py - the .si line-coverage instrumenter.

The tool counts lines by rewriting a staged copy of the self-hosted
sources; these tests pin the rules the report is read by (what gets a
probe, what is derived, what a repeated definition does, when a panic
text counts as the same answer) and run the smallest tool end to end.
"""

import ast
import os
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(REPO, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "tools"))

import si_coverage as sc  # noqa: E402

PROGRAM = '''"""Module docstring: not a line."""

import json


class Kind(Enum):
    A = 0


class Box:
    size: int

    def grow(self) -> int:
        return self.size


def pick(n: int) -> str:
    if n > 10:
        return "big"
    elif n > 5:
        return "mid"
    elif n > 0:
        return "small"


def main() -> int:
    total = 0
    for k in range(3):
        total += k
    print(pick(total))
    return 0
'''
LINES = PROGRAM.split("\n")


def _line(text):
    """The 1-based line of a statement of PROGRAM."""
    return LINES.index(text) + 1


def _instrument(src, module):
    tool = sc.Instrumenter(module, src)
    tool.walk()
    return tool, tool.rewrite()


def _strip_probes(text, counters):
    """The instrumented text without what the instrumenter added."""
    lines = text.split("\n")
    out, skip_blank = [], False
    for line in lines:
        if line.startswith(f"{counters}: list[int]"):
            skip_blank = True
            continue
        if skip_blank and line == "":
            skip_blank = False
            continue
        if line.lstrip().startswith(f"{counters}["):
            continue
        out.append(line)
    return out


def test_every_original_line_survives_in_order_and_the_result_parses():
    _tool, (text, meta) = _instrument(PROGRAM, "probe")
    assert _strip_probes(text, "cov_hits_probe") == LINES
    ast.parse(text)                 # still a program the compilers read
    # one probe line per probed line, and one counter definition
    assert sum(1 for line in text.split("\n") if "cov_hits_probe[" in line) \
        == len(meta["probes"])
    assert text.count("cov_hits_probe: list[int] = ") == 1
    assert len({p["line"] for p in meta["probes"]}) == len(meta["probes"])


def test_what_gets_a_probe_and_what_is_derived():
    _tool, (_text, meta) = _instrument(PROGRAM, "probe")
    probed = {p["line"]: p["fn"] for p in meta["probes"]}
    # statements and compound headers, with the function they sit in
    assert probed[_line("class Kind(Enum):")] == "<module>"
    assert probed[_line("def pick(n: int) -> str:")] == "<module>"
    assert probed[_line("    if n > 10:")] == "pick"
    assert probed[_line('        return "big"')] == "pick"
    assert probed[_line("        return self.size")] == "Box.grow"
    assert probed[_line("    print(pick(total))")] == "main"
    # the docstring, the import, an enum member and a field: not lines
    for text in ('"""Module docstring: not a line."""', "import json",
                 "    A = 0", "    size: int", "    elif n > 5:"):
        assert _line(text) not in probed
    # each `elif` header is answered by lines that prove control got there
    assert {line: owner for line, owner, _proof in meta["elifs"]} == {
        _line("    elif n > 5:"): "pick", _line("    elif n > 0:"): "pick"}
    assert meta["undecided"] == []
    # a method's def line rides on its class statement
    box = next(i for i, p in enumerate(meta["probes"])
               if p["line"] == _line("class Box:"))
    assert meta["methods"] == [[_line("    def grow(self) -> int:"), "<module>", box]]


def test_an_elif_header_is_hit_when_control_reached_its_test():
    src = ("def f(a, b, c) -> int:\n    if a:\n        return 1\n"
           "    elif b:\n        return 2\n    elif c:\n        return 3\n"
           "    return 0\n")
    _tool, (_text, meta) = _instrument(src, "probe2")
    own = src.split("\n")
    by_line = {p["line"]: i for i, p in enumerate(meta["probes"])}
    first, second = (line for line, _owner, _proof in meta["elifs"])
    assert meta["undecided"] == []

    def hit_lines(statements):
        hits = {"cov_hits_probe2": [by_line[own.index(text) + 1] for text in statements]}
        table = sc.measure({"cov_hits_probe2": meta}, hits)["cov_hits_probe2"][0]
        return {line for line, (_owner, hit) in table.items() if hit}

    # only the first branch ran: neither elif test was reached
    assert not {first, second} & hit_lines(["        return 1"])
    # the last elif's body ran: control passed the first elif's test too
    assert {first, second} <= hit_lines(["        return 3"])


def test_a_repeated_definition_shares_the_first_copy_probes():
    body = "def twice(x: int) -> int:\n    if x:\n        return 2\n    return x * 2\n\n\n"
    _tool, (text, meta) = _instrument(body + body, "probe4")
    first, again = [node for node in ast.parse(text).body
                    if isinstance(node, ast.FunctionDef)]
    # the Python front end lets a second definition through only while it
    # is still the same tree (importer._flag_layout_in): same probe indices
    assert ast.dump(first) == ast.dump(again)
    assert len(meta["probes"]) == 4          # def, if, two returns - counted once
    assert len(meta["repeated"]) == 4        # the second copy's four probes
    assert text.count("cov_hits_probe4[") == 8


def test_the_counter_definition_precedes_the_first_probe():
    _tool, (text, meta) = _instrument(PROGRAM, "probe")
    lines = text.split("\n")
    definition = next(i for i, line in enumerate(lines)
                      if line.startswith("cov_hits_probe: list[int]"))
    first_probe = next(i for i, line in enumerate(lines) if " += 1" in line)
    assert lines[definition] == f"cov_hits_probe: list[int] = [0] * {len(meta['probes'])}"
    assert definition < first_probe
    assert lines[definition + 1] == ""       # one blank line, then the probe


def test_panic_line_numbers_are_compared_through_the_probe_map():
    maps = [{10: 3, 11: 4}]                  # instrumented line -> original line
    assert sc._same_answer(1, b"boom (line 10)\n", 1, b"boom (line 3)\n", maps) is None
    assert sc._same_answer(0, b"ok\n", 0, b"ok\n", maps) is None
    assert sc._same_answer(1, b"boom (line 11)\n", 1, b"boom (line 3)\n", maps) \
        == "panic at instrumented line 11, plain line 3"
    assert sc._same_answer(1, b"boom (line 7)\n", 1, b"boom (line 3)\n", maps) \
        == "panic at instrumented line 7, plain line 3"
    # a refusal that names the INPUT program's line: the same number on
    # both sides (wasm_backend refuse: ... (line 7074) of the user's source)
    assert sc._same_answer(3, b"refuse: name 'rv' (line 7074)\n", 3,
                           b"refuse: name 'rv' (line 7074)\n", maps) is None
    assert sc._same_answer(1, b"boom\n", 0, b"boom\n", maps) == "exit 1 against 0"
    assert sc._same_answer(1, b"boom\n", 1, b"bang\n", maps) == "output"


@pytest.mark.skipif(
    subprocess.run(["clang", "--version"], capture_output=True).returncode
    or subprocess.run([sys.executable, "-c", "import llvmlite"],
                      capture_output=True).returncode,
    reason="clang and llvmlite build the tools")
def test_the_instrumented_front_end_answers_like_the_plain_one(tmp_path):
    """The whole mechanism on the smallest tool: probes in the source,
    the atexit dumper in the .ll, rows in the coverage file - and the
    same answer as the build without probes."""
    workdir = str(tmp_path)
    plain = sc.build_one("fe", True, workdir)
    probed = sc.build_one("fe", False, workdir)
    with open(os.path.join(REPO, "benchmarks", "fib.si"), "rb") as h:
        source = h.read()
    ref = subprocess.run([plain], input=source, capture_output=True, check=True)
    cov = os.path.join(workdir, "fib.cov")
    env = dict(os.environ, **{sc.COV_ENV: cov})
    got = subprocess.run([probed], input=source, capture_output=True, check=True,
                         env=env)
    assert got.stdout == ref.stdout
    hits = {}
    sc._absorb(cov, hits)
    meta = sc._load_metas(workdir)["cov_hits_silu_fe"]
    assert hits["cov_hits_silu_fe"]
    assert max(hits["cov_hits_silu_fe"]) < len(meta["probes"])
    table, undecided = sc.measure({"cov_hits_silu_fe": meta}, hits)["cov_hits_silu_fe"]
    assert undecided == [] and any(hit for _owner, hit in table.values())
