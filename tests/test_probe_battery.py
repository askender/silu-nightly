"""tools/probe_battery.py: verdicts, the cross-plane checks, the baseline.

The probe battery runs from tools/gates.sh on every commit (minutes over
six planes) and nothing in pytest wrapped it. These tests pin what a
wrong answer there would silently unpin, without running the planes: how
a run is classified, what the ll parity comparison masks - and that it
masks nothing else: a changed constant, a swapped argument order or a
missing instruction is a divergence, never a renamed slot - how the
planes' failure texts are compared, and that --update-baseline rewrites
the baseline without losing an entry it was not shown. Two tests at the
end run the real tool when the converter binaries are built.
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
from collections import Counter

import pytest

from tests import REPO

_spec = importlib.util.spec_from_file_location(
    "probe_battery",
    os.path.join(REPO, "tools", "probe_battery.py"))
pb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pb)

SILUC1 = os.path.join(REPO, "siluc1")
SILU_CONV = os.path.join(pb.DEBUG, "silu-conv")

# the shape of the converters' output, shortened: host lines, named
# globals, a function with numbered slots, block labels, a named local
SAMPLE = r'''; ModuleID = "silu_module"
target triple = "arm64-apple-darwin24.6.0"
target datalayout = "e-m:o-i64:64-i128:128-n32:64-S128"

@"__silu_line" = internal global i64 0
@"str._25s" = constant [3 x i8] c"%s\00"
@"str._25lld" = constant [5 x i8] c"%lld\00"

define void @"silu_panic"(i8* %".1")
{
entry:
  %".3" = getelementptr [3 x i8], [3 x i8]* @"str._25s", i32 0, i32 0
  %".4" = call i32 (i8*, ...) @"printf"(i8* %".3", i8* %".1")
  %".5" = load i64, i64* @"__silu_line"
  %".6" = icmp sgt i64 %".5", 0
  br i1 %".6", label %"with_line", label %"no_line"
with_line:
  call void @"exit"(i32 1)
  unreachable
no_line:
  call void @"exit"(i32 1)
  unreachable
}

define i32 @"main"()
{
entry:
  store i64 3, i64* @"__silu_line"
  %"sum" = alloca i64
  store i64 0, i64* %"sum"
  br label %"loop"
loop:
  %".2" = load i64, i64* %"sum"
  %".3" = add i64 %".2", 7
  store i64 %".3", i64* %"sum"
  %".4" = icmp slt i64 %".3", 21
  br i1 %".4", label %"loop", label %"done"
done:
  %".6" = getelementptr [5 x i8], [5 x i8]* @"str._25lld", i32 0, i32 0
  %".7" = call i32 (i8*, ...) @"printf"(i8* %".6", i64 %".3")
  ret i32 0
}
'''


def _run(rc, out="", err=""):
    """What _executed sees of a finished run."""
    return subprocess.CompletedProcess([], rc, out, err)


def _cells(**verdicts):
    return {plane: pb.Cell(verdict, "") for plane, verdict in verdicts.items()}


def _ll_cells(a, b):
    return {"siluc1": pb.Cell("MATCH", "", ll=a), "rust": pb.Cell("MATCH", "", ll=b)}


def _panic_cells(**msgs):
    """Every compiled plane; the ones without a failure text ran the probe."""
    return {plane: pb.Cell("PANIC", msg, msg=msg) if msg else pb.Cell("MATCH", "")
            for plane, msg in msgs.items()}


def _probe(key="p/x", kind="match"):
    return pb.Probe(key, kind, "", None)


def _baseline():
    return {"cells": {}, "parity": {}, "panicmsg": {}}


def _findings(results, baseline, full=True):
    return pb.judge(results, baseline, full)[2]


def _edited(old, new):
    assert old in SAMPLE, old
    return SAMPLE.replace(old, new)


# ------------------------------------------------------------ verdicts

def test_same_exit_code_and_stdout_is_a_match():
    assert pb._executed(_run(0, "a\n"), 0, "a\n") == pb.Cell("MATCH", "")
    # a plane that failed exactly like the reference matched it; what it
    # said is still kept for the cross-plane comparison
    cell = pb._executed(_run(1, "a\n", err="KeyError\n"), 1, "a\n")
    assert (cell.verdict, cell.msg) == ("MATCH", "KeyError")


def test_reference_raised_and_the_plane_exited_zero_is_silent():
    cell = pb._executed(_run(0, "a\n"), 1, "a\n")
    assert (cell.verdict, cell.msg) == ("SILENT", None)


def test_loud_failure_after_the_reference_output_is_a_panic():
    cell = pb._executed(_run(1, "a\nValueError: boom (line 3)\n"), 1, "a\n")
    assert cell.verdict == "PANIC"
    assert cell.msg == "ValueError: boom (line 3)"
    # the C backend explains itself on stderr instead
    cell = pb._executed(_run(1, "a\n", "KeyError\n"), 0, "a\n")
    assert (cell.verdict, cell.msg) == ("PANIC", "KeyError")
    assert cell.detail == "stderr: KeyError"


def test_crash_timeout_and_diff():
    assert pb._executed(_run(-11, "a\n"), 0, "a\n").verdict == "CRASH"
    assert pb._executed(None, 0, "").verdict == "TIMEOUT"
    cell = pb._executed(_run(1, "x\ny\n"), 0, "a\n")
    assert cell.verdict == "DIFF"
    assert "line 1: got 'x' want 'a'" in cell.detail and "exit 1" in cell.detail


# --------------------------------------------- ll parity: what is masked

def test_the_same_module_is_not_a_divergence():
    assert pb.ll_divergence(SAMPLE, SAMPLE) is None


def test_host_lines_and_the_tail_newline_are_masked():
    other_host = SAMPLE.replace("arm64-apple-darwin24.6.0", "x86_64-unknown-linux-gnu") \
                       .replace("e-m:o-i64:64", "e-m:e-p270:32:32-i64:64") + "\n\n"
    assert pb.ll_divergence(SAMPLE, other_host) is None
    # and nothing else is: a module without the two host lines is its
    # own normal form (the ll gate's masking, not a private one)
    body = "\n".join(ln for ln in SAMPLE.splitlines() if not ln.startswith("target "))
    assert pb._CANONICAL_LL(body.encode()) == body.encode()


@pytest.mark.parametrize("old,new", [
    # a changed constant, wherever it sits
    (r'store i64 0, i64* %"sum"', r'store i64 1, i64* %"sum"'),
    (r'%".3" = add i64 %".2", 7', r'%".3" = add i64 %".2", 8'),
    (r'store i64 3, i64* @"__silu_line"', r'store i64 4, i64* @"__silu_line"'),
    (r'c"%s\00"', r'c"%x\00"'),
    # a swapped argument order
    (r'@"printf"(i8* %".6", i64 %".3")', r'@"printf"(i64 %".3", i8* %".6")'),
    # a missing instruction
    ('  %".3" = add i64 %".2", 7\n', ''),
    ('  store i64 %".3", i64* %"sum"\n', ''),
    # an extra instruction
    ('  %"sum" = alloca i64\n',
     '  %"sum" = alloca i64\n  call void @"free"(i8* null)\n'),
    # a different instruction, a different predicate, a different slot
    (r'%".3" = add i64 %".2", 7', r'%".3" = mul i64 %".2", 7'),
    (r'icmp slt i64 %".3", 21', r'icmp sle i64 %".3", 21'),
    (r'%".3" = add i64 %".2", 7', r'%".9" = add i64 %".2", 7'),
    (r'store i64 %".3", i64* %"sum"', r'store i64 %".2", i64* %"sum"'),
    # names are compared as written
    (r'label %"loop", label %"done"', r'label %"loop", label %"fin"'),
    (r'define i32 @"main"()', r'define i32 @"mainx"()'),
    (r'store i64 0, i64* %"sum"', r'store i64 0, i64* %"acc"'),
    (r'store i64 3, i64* @"__silu_line"', r'store i64 3, i64* @"__silu_linex"'),
    (r'[5 x i8]* @"str._25lld"', r'[5 x i8]* @"str._25llx"'),
])
def test_a_real_change_is_always_reported(old, new):
    detail = pb.ll_divergence(SAMPLE, _edited(old, new))
    assert detail is not None, new
    # it names where, and shows both sides' first line there
    assert re.match(r"@\S+: ", detail) and "  |  " in detail


def test_the_detail_shows_the_first_line_that_differs_on_each_side():
    detail = pb.ll_divergence(SAMPLE, _edited(r'%".3" = add i64 %".2", 7',
                                              r'%".3" = mul i64 %".2", 7'))
    assert detail == (r'@main:   %".3" = add i64 %".2", 7  |'
                      r'    %".3" = mul i64 %".2", 7')


def test_a_missing_instruction_is_the_line_that_differs():
    detail = pb.ll_divergence(SAMPLE, _edited('  %".3" = add i64 %".2", 7\n', ''))
    assert detail == (r'@main:   %".3" = add i64 %".2", 7  |'
                      r'    store i64 %".3", i64* %"sum"')


def test_where_a_difference_sits():
    assert pb.ll_divergence(SAMPLE, _edited("i32 1)", "i32 2)")) \
        .startswith("@silu_panic: ")
    assert pb.ll_divergence(SAMPLE, _edited(r'c"%s\00"', r'c"%x\00"')) \
        .startswith("@str._25s: ")
    assert pb.ll_divergence(SAMPLE, _edited("silu_module", "other")) \
        .startswith("@module header: ")
    # a module that ends early
    cut = SAMPLE[:SAMPLE.index('define i32 @"main"()')].rstrip("\n")
    assert pb.ll_divergence(SAMPLE, cut).endswith("<end of module>")


# ------------------------------------------------- the checks themselves

def test_parity_is_judged_only_when_both_converters_compiled_the_probe():
    other = _edited("add i64", "mul i64")
    compared, detail = pb.cross_plane(_ll_cells(SAMPLE, other), ["siluc1", "rust"])["parity"]
    assert compared and detail is not None
    one_plane = pb.cross_plane({"siluc1": pb.Cell("MATCH", "", ll=other)}, ["siluc1"])
    refused = _ll_cells(other, other)
    refused["rust"] = pb.Cell("REJECT", "silu-conv: unsupported in R2 milestone")
    assert "parity" not in one_plane
    assert "parity" not in pb.cross_plane(refused, list(refused))


def test_panic_text_is_compared_across_the_compiled_planes():
    text = "KeyError: key not found (line 3)"
    same = _panic_cells(siluc=text, pybuild=text, siluc1=text, rust=text,
                        ir2c="KeyError: key not found")
    assert pb.cross_plane(same, list(same)) == {"panicmsg": (True, None)}
    split = _panic_cells(siluc=text, pybuild=text, siluc1=text, rust=text,
                         ir2c="KeyError")
    assert pb.cross_plane(split, list(split)) == {"panicmsg": (
        True, f"[siluc pybuild siluc1 rust] {text} | [ir2c] KeyError")}
    # one plane failed it: nothing to compare
    one = _panic_cells(siluc=text, pybuild=None, siluc1=None, rust=None, ir2c=None)
    assert pb.cross_plane(one, list(one)) == {"panicmsg": (False, None)}
    # a subset of the planes would compare a set the baseline does not know
    four = {plane: cell for plane, cell in split.items() if plane != "ir2c"}
    assert "panicmsg" not in pb.cross_plane(four, list(four))


@pytest.mark.parametrize("msg,expected", [
    ("ValueError: boom (line 3)", "ValueError: boom"),
    ("KeyError: key not found(line 3)", "KeyError: key not found"),
    ("IndexError at 0x1042f3a40", "IndexError at <addr>"),
    ("cannot open <tmp>/p.si", "cannot open <file>"),
    ('File "<tmp>/p.py", line 4', 'File "<file>", line N'),
    # the message itself is not noise: its numbers stay
    ("ValueError: range() arg 3 must not be zero (line 2)",
     "ValueError: range() arg 3 must not be zero"),
    ("OverflowError: (34, 'Result too large')",
     "OverflowError: (34, 'Result too large')"),
])
def test_what_is_masked_in_a_panic_text(msg, expected):
    assert pb._norm_panic(msg) == expected


# ------------------------------------------------------- judge / findings

def test_cells_outside_the_contract_are_findings_unless_listed():
    probe = _probe()
    ok = (probe, (0, ""), _cells(siluc="MATCH"))
    bad = (probe, (0, ""), {"siluc": pb.Cell("DIFF", "line 1")})
    base = _baseline()
    assert _findings([ok], base) == []
    assert _findings([bad], base) == [
        ("NEW", "p/x/siluc", "DIFF", "not in baseline", "line 1")]
    base["cells"]["p/x/siluc"] = {"verdict": "DIFF", "why": "documented divergence"}
    assert _findings([bad], base) == []
    base["cells"]["p/x/siluc"] = {"verdict": "DIFF", "why": ""}
    assert _findings([bad], base) == [
        ("UNANNOTATED", "p/x/siluc", "DIFF", "baseline entry has no reason", "line 1")]
    base["cells"]["p/x/siluc"] = {"verdict": "SILENT", "why": "was silent"}
    assert _findings([bad], base) == [
        ("CHANGED", "p/x/siluc", "DIFF", "baseline says SILENT", "line 1")]
    base["cells"]["p/x/siluc"] = {"verdict": "DIFF", "why": "documented divergence"}
    assert _findings([ok], base) == [
        ("STALE", "p/x/siluc", "MATCH", "now acceptable, drop the entry", "")]


def test_a_parity_divergence_is_a_finding_until_listed_with_a_reason():
    probe = _probe()
    other = _edited("add i64", "mul i64")
    diverged = (probe, (0, ""), _ll_cells(SAMPLE, other))
    agreed = (probe, (0, ""), _ll_cells(SAMPLE, SAMPLE))
    base = _baseline()
    where = pb.ll_divergence(SAMPLE, other)
    assert _findings([diverged], base) == [
        ("NEW", "p/x/parity", "PARITY", "not in baseline", where)]
    base["parity"]["p/x/parity"] = {"why": ""}
    assert _findings([diverged], base) == [
        ("UNANNOTATED", "p/x/parity", "PARITY", "baseline entry has no reason", where)]
    base["parity"]["p/x/parity"] = {"why": "rs calls pystr_to_rawstr directly"}
    assert _findings([diverged], base) == []
    assert pb.judge([diverged, agreed], base, True)[1]["parity"] == \
        Counter(compared=2, agree=1, diverge=1)
    # the converters learned to agree: the entry is stale
    assert _findings([agreed], base) == [
        ("STALE", "p/x/parity", "", "the planes now agree, drop the entry", "")]
    # a listed probe that did not run is only presumed gone by a full run
    assert _findings([], base) == [
        ("STALE", "p/x/parity", "", "probe or plane no longer reports it", "")]
    assert _findings([], base, full=False) == []


def test_a_panic_text_divergence_is_a_finding_until_listed_with_a_reason():
    probe = _probe(kind="panic")
    text = "KeyError: key not found (line 3)"
    failed = (probe, (1, ""), _panic_cells(siluc=text, pybuild=None, siluc1=None,
                                           rust=None, ir2c="KeyError"))
    base = _baseline()
    detail = f"[siluc] {text} | [ir2c] KeyError"
    assert _findings([failed], base) == [
        ("NEW", "p/x/panicmsg", "PANICMSG", "not in baseline", detail)]
    base["panicmsg"]["p/x/panicmsg"] = {"why": ""}
    assert _findings([failed], base) == [
        ("UNANNOTATED", "p/x/panicmsg", "PANICMSG", "baseline entry has no reason", detail)]
    base["panicmsg"]["p/x/panicmsg"] = {"why": "the C backend prints the class only"}
    assert _findings([failed], base) == []
    same = (probe, (1, ""), _panic_cells(siluc="KeyError (line 3)", pybuild=None,
                                         siluc1=None, rust=None, ir2c="KeyError"))
    assert _findings([same], base) == [
        ("STALE", "p/x/panicmsg", "", "the planes now agree, drop the entry", "")]


def test_the_summary_counts_what_is_baselined(capsys):
    probe = _probe()
    diverged = (probe, (0, ""), _ll_cells(SAMPLE, _edited("add i64", "mul i64")))
    base = _baseline()
    base["parity"]["p/x/parity"] = {"why": "listed"}
    counters, cross, findings = pb.judge([diverged], base, False)
    pb.report([diverged], counters, cross, findings, ["siluc1", "rust"], True)
    assert capsys.readouterr().out.splitlines()[-1] == (
        "1 probes x 2 planes; 2 cells; 0 findings; "
        "parity: 1 compared, 0 identical, 1 parity divergences (baselined)")
    counters, cross, findings = pb.judge([diverged], _baseline(), False)
    pb.report([diverged], counters, cross, findings, ["siluc1", "rust"], True)
    assert capsys.readouterr().out.splitlines()[-1].endswith(
        "1 findings; parity: 1 compared, 0 identical, "
        "1 parity divergences (0 baselined, 1 not)")


# --------------------------------------------------------------- baseline

def test_the_committed_baseline_is_well_formed():
    doc = pb.load_baseline()
    probes = {p.key for p in pb._pinned() + pb.EXPLORATORY}
    for key, entry in doc["cells"].items():
        probe, plane = key.rsplit("/", 1)
        assert plane in pb.PLANES and probe in probes, key
        assert entry["verdict"] != "MATCH" and entry["why"].strip(), key
    for what in pb.CROSS:
        for key, entry in doc[what].items():
            assert key.endswith(f"/{what}") and key[:-len(what) - 1] in probes, key
            assert entry["why"].strip(), key


def test_baseline_round_trip(tmp_path, monkeypatch):
    path = str(tmp_path / "baseline.json")
    monkeypatch.setattr(pb, "BASELINE", path)
    pb.write_baseline({
        "cells": {"k/siluc": {"verdict": "REJECT", "why": "loud: nope"}},
        "parity": {"k/parity": {"why": "rs mirrors the old path"}},
        "panicmsg": {"k/panicmsg": {"why": "the C backend says less"}}})
    with open(path) as h:
        raw = json.load(h)
    assert list(raw) == ["cells", "parity", "panicmsg", "note"]
    assert raw["note"] == pb.BASELINE_NOTE
    doc = pb.load_baseline()
    assert doc["cells"] == {"k/siluc": {"verdict": "REJECT", "why": "loud: nope"}}
    assert doc["parity"] == {"k/parity": {"why": "rs mirrors the old path"}}
    assert doc["panicmsg"] == {"k/panicmsg": {"why": "the C backend says less"}}


def test_a_baseline_from_before_the_sections_existed_still_loads(tmp_path, monkeypatch):
    path = tmp_path / "baseline.json"
    path.write_text(json.dumps({"cells": {"k/siluc": {"verdict": "REJECT", "why": "w"}},
                                "note": "old"}))
    monkeypatch.setattr(pb, "BASELINE", str(path))
    doc = pb.load_baseline()
    assert doc["cells"] == {"k/siluc": {"verdict": "REJECT", "why": "w"}}
    assert doc["parity"] == {} and doc["panicmsg"] == {}
    monkeypatch.setattr(pb, "BASELINE", str(tmp_path / "missing.json"))
    assert pb.load_baseline() == {"cells": {}, "parity": {}, "panicmsg": {}}


def test_update_keeps_reasons_and_what_a_subset_run_could_not_see():
    probe, gone = _probe("p/x"), _probe("p/gone")
    other = _edited("add i64", "mul i64")
    results = [
        (probe, (0, ""), {"siluc": pb.Cell("REJECT", "unsupported: foo"),
                          "ir2c": pb.Cell("REJECT", "unsupported: bar"),
                          "siluc1": pb.Cell("MATCH", "", ll=SAMPLE),
                          "rust": pb.Cell("MATCH", "", ll=other)}),
        (gone, (0, ""), {"siluc": pb.Cell("DIFF", "line 1")}),
    ]
    base = _baseline()
    base["cells"].update({
        "p/x/siluc": {"verdict": "REJECT", "why": "loud: unsupported: old"},
        "p/x/pybuild": {"verdict": "REJECT", "why": "loud: not in this run"},
        "p/gone/siluc": {"verdict": "DIFF", "why": "listed, and still a DIFF"},
        "p/never/siluc": {"verdict": "SILENT", "why": "probe not run"},
    })
    base["parity"] = {"p/x/parity": {"why": "was listed"}, "p/never/parity": {"why": "kept"}}
    base["panicmsg"] = {"p/never/panicmsg": {"why": "kept"}}
    new = pb.updated(results, base)
    cells = new["cells"]
    # a refusal explains itself, per plane as before
    assert cells["p/x/siluc"] == {"verdict": "REJECT", "why": "loud: unsupported: foo"}
    assert cells["p/x/ir2c"] == {
        "verdict": "REJECT",
        "why": "ir2c subset boundary (loud reject): unsupported: bar"}
    # a DIFF that is still a DIFF keeps its reason
    assert cells["p/gone/siluc"] == {"verdict": "DIFF", "why": "listed, and still a DIFF"}
    # entries this run did not show are kept as they are
    assert cells["p/x/pybuild"] == base["cells"]["p/x/pybuild"]
    assert cells["p/never/siluc"] == base["cells"]["p/never/siluc"]
    # a divergence that is still one keeps its reason; a probe that did
    # not run keeps its entry
    assert new["parity"] == {"p/x/parity": {"why": "was listed"},
                             "p/never/parity": {"why": "kept"}}
    assert new["panicmsg"] == {"p/never/panicmsg": {"why": "kept"}}


def test_update_loses_the_reason_of_an_entry_that_changed():
    probe = _probe()
    base = _baseline()
    base["cells"]["p/x/siluc"] = {"verdict": "SILENT", "why": "was silent"}
    base["parity"]["p/x/parity"] = {"why": "was divergent"}
    results = [(probe, (1, ""), {"siluc": pb.Cell("DIFF", "line 1")})]
    assert pb.updated(results, base)["cells"] == {
        "p/x/siluc": {"verdict": "DIFF", "why": ""}}


def test_update_loses_a_divergence_the_planes_dropped():
    probe = _probe()
    base = _baseline()
    base["parity"]["p/x/parity"] = {"why": "was divergent"}
    base["panicmsg"]["p/x/panicmsg"] = {"why": "kept: ir2c did not run"}
    results = [(probe, (0, ""), _ll_cells(SAMPLE, SAMPLE))]
    new = pb.updated(results, base)
    assert new["parity"] == {}
    # only the two converters ran: the panic-text set is not the compared one
    assert new["panicmsg"] == {"p/x/panicmsg": {"why": "kept: ir2c did not run"}}


# ------------------------------------------ the real tool, real binaries

def _rehost(text):
    """The same module as a converter built on another host prints it."""
    for triple in ("x86_64-unknown-linux-gnu", "arm64-apple-macosx15.0"):
        other = re.sub(r'^target triple = ".*"$', f'target triple = "{triple}"',
                       text, count=1, flags=re.M)
        if other != text:
            break
    return re.sub(r'^target datalayout = ".*"$',
                  r'target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64'
                  r'-i64:64-i128:128-n8:16:32:64-S128"', other, count=1, flags=re.M)


@pytest.mark.skipif(not os.path.exists(SILUC1), reason="siluc1 is not built")
def test_a_real_module_on_another_host_is_the_same_and_a_perturbed_one_is_not():
    """The comparison on a real converter output (12,000 lines, the runtime
    prefix in front of the user's code): another host's two lines are the
    same module; one call of the user's main() with a changed operand,
    with its arguments in another order, or missing is not."""
    src = next(p for p in pb.EXPLORATORY if p.key == "misc/index_error").src
    real = subprocess.run([SILUC1], input=src, capture_output=True, text=True,
                          cwd=REPO, timeout=600)
    assert real.returncode == 0, real.stderr
    module = real.stdout
    assert module.startswith('; ModuleID = "silu_module"')
    other_host = _rehost(module)
    assert other_host != module
    assert pb.ll_divergence(module, other_host + "\n") is None
    assert pb.ll_divergence(module, module) is None

    body = module[module.index('define i32 @"main"()'):]
    calls = [ln for ln in body.splitlines()
             if re.search(r'@"\w+"\((?:[^()]+, )+[^()]+\)$', ln)]
    # a call with a literal operand if there is one: the operand changes
    call = next((ln for ln in calls if re.search(r"\bi64 \d+, ", ln)), calls[0])
    opened, args = re.search(r'^(.*@"\w+"\()(.*)\)$', call).groups()
    args = args.split(", ")
    turned = opened + ", ".join(args[1:] + args[:1]) + ")"
    for changed_line in (call.replace(args[1], args[1] + "0", 1), turned):
        assert changed_line != call
        changed = module.replace(call, changed_line, 1)
        detail = pb.ll_divergence(module, changed)
        assert detail is not None and detail.startswith("@main: "), detail
    # the call is missing altogether
    detail = pb.ll_divergence(module, module.replace(call + "\n", "", 1))
    assert detail is not None and detail.startswith("@main: "), detail


@pytest.mark.skipif(not (os.path.exists(SILUC1) and os.path.exists(SILU_CONV)),
                    reason="siluc1 and silu-conv are not both built")
def test_the_tool_runs_one_probe_through_both_converters():
    """End to end: the .ll of the probe is compared, the summary says so,
    and a divergence the baseline lists is not a finding."""
    diverges = "misc/index_error/parity" in pb.load_baseline()["parity"]
    cmd = [sys.executable, os.path.join(REPO, "tools", "probe_battery.py"),
           "--no-ensure", "-q", "-k", "misc/index_error", "-p", "siluc1,rust"]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    summary = r.stdout.splitlines()[-1]
    assert summary.startswith("1 probes x 2 planes; 2 cells; 0 findings; parity: 1 compared, ")
    assert summary.endswith("1 parity divergences (baselined)" if diverges
                            else "1 identical, 0 parity divergences"), summary
