"""How much real Python the compiler takes (tools/acceptance.py): the
funnel, the ranking, the census and the baseline, on a corpus of a few
files whose verdict is known - and once on the real corpora, so that the
tool itself cannot quietly stop working.

A file's verdict is how many of the four gates it passed: the
interpreter's parse-time table, the compiler's tables, IR, the
converter. The baseline keeps one number per file; a file that passes
fewer gates than recorded is a regression, more gates means the
baseline is stale (2026-12-26: nothing measured how much ordinary Python
the compiler takes - the probe battery is made of boundary shapes)."""

import json
import os
import sys

import pytest

from tests import REPO

sys.path.insert(0, os.path.join(REPO, "tools"))
import acceptance  # noqa: E402

# (source, gates passed)
FILES = {
    "takes.py": ("def f(n: int) -> int:\n    return n + 1\nprint(f(1))\n", 4),
    "bytes.py": ("b = b'hi'\nprint(b)\n", 3),
    "inherits.py": ("class A:\n    pass\n\n\nclass B(A):\n    x: int\n", 2),
    "imports.py": ("import os\nprint(1)\n", 1),
    "empty.py": ("", 1),
    "defarg.py": ("def f(n, m=2):\n    return n * m\n", 0),
    "try.py": ("try:\n    pass\nexcept:\n    pass\n", 0),
    "syntax.py": ("def f(:\n", 0),
}
UNREADABLE = b"\xff\xfe x = 1\n"


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    root = tmp_path_factory.mktemp("acceptance")
    for name, (source, _) in FILES.items():
        (root / name).write_text(source)
    (root / "unreadable.py").write_bytes(UNREADABLE)
    return str(root)


def test_each_file_stops_at_the_gate_that_refuses_it(corpus):
    root, names = acceptance.root_files(corpus)
    result = acceptance.measure_corpus(root, names)
    got = {name: passed for name, (passed, _) in result["verdicts"].items()}
    assert got == {name: gates for name, (_, gates) in FILES.items()}
    assert result["unreadable"] == ["unreadable.py"]


def test_the_funnel_counts_the_files_past_each_gate(corpus):
    root, names = acceptance.root_files(corpus)
    result = acceptance.measure_corpus(root, names)
    # 5 pass the interpreter's table (takes, bytes, inherits, imports,
    # empty), 3 the compiler's tables, 2 reach the converter, 1 is a .ll
    assert acceptance.funnel(result) == (len(FILES), [5, 3, 2, 1])


def test_one_refusal_ranks_once_and_names_an_example(tmp_path):
    for name, source in (("imports.py", "import os\n"), ("imports2.py", "import json\n"),
                         ("imports3.py", "import sys\n"), ("empty.py", "")):
        (tmp_path / name).write_text(source)
    root, names = acceptance.root_files(str(tmp_path))
    result = acceptance.measure_corpus(root, names)
    rows = acceptance.first_refusals(result, gate=1, top=10, masked=False)
    text = {r[2]: r[1] for r in rows}
    assert text["empty.py"] == "empty file"
    # three files refused for the same reason share one row
    top = next(r for r in rows if r[1].startswith("import of a module"))
    assert top[0] == 3 and top[2] in ("imports.py", "imports2.py", "imports3.py")
    assert top[1] == (
        "import of a module that is neither a .si file beside the "
        "importer nor a Silu module")


def test_names_are_masked_where_they_would_split_a_ranking():
    assert acceptance._normalize("call to unknown function 'foo' (line 3)",
                                 masked=True) == "call to unknown function '…'"
    assert acceptance._normalize("call to unknown function 'foo' (line 3)",
                                 masked=False) == "call to unknown function 'foo'"
    assert acceptance._normalize(
        "import of 'webbrowser': there is no webbrowser.si next to the "
        "importing file, and Silu has no module of that name (CPython: "
        "ModuleNotFoundError: No module named 'webbrowser') (line 2)",
        masked=False) == (
        "import of a module that is neither a .si file beside the "
        "importer nor a Silu module")


def test_the_census_counts_a_file_once_per_construct(tmp_path):
    (tmp_path / "a.py").write_text(
        "import os\n\n\ndef f(a=1, b=2):\n    try:\n        return a\n"
        "    except ValueError:\n        return b\n")
    (tmp_path / "b.py").write_text("x = 1\n")
    root, names = acceptance.root_files(str(tmp_path))
    assert acceptance.census(root, names) == {
        "import": 1, "default parameter values": 1, "try/except": 1}


def test_compare_tells_a_regression_from_a_stale_baseline():
    def result(**verdicts):
        return {"verdicts": {k: (v, "") for k, v in verdicts.items()},
                "unreadable": [], "seconds": 0.0}

    recorded = {"a.py": 4, "b.py": 1, "gone.py": 0}
    now = result(**{"a.py": 4, "b.py": 0, "new.py": 2})
    regressed, improved, added, removed = acceptance.compare(now, recorded)
    assert (regressed, improved, added, removed) == (["b.py"], [], ["new.py"], ["gone.py"])
    now = result(**{"a.py": 4, "b.py": 3})
    assert acceptance.compare(now, recorded) == ([], ["b.py"], [], ["gone.py"])
    now = result(**{"a.py": 4, "b.py": 1, "gone.py": 0})
    assert acceptance.compare(now, recorded) == ([], [], [], [])


def test_the_command_line_measures_a_directory(corpus, capsys):
    code = acceptance.main(["--root", corpus, "--quiet", "--no-census"])
    out = capsys.readouterr().out
    assert code == 0
    assert out.startswith("acceptance: MEASURED - root 8 files: "
                          "interpreter's table 5, compiler's tables 3, "
                          "IR 2, .ll 1")


def test_the_baseline_in_the_tree_is_the_repository_as_it_is(capsys):
    """The repository's own Python, measured and compared: no file may
    pass fewer gates than recorded (a regression), and none may pass
    more without the baseline being refreshed."""
    code = acceptance.main(["--corpus", "repo", "--quiet", "--no-census"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "repo: no file moved" in out
    with open(acceptance.BASELINE, encoding="utf-8") as handle:
        baseline = json.load(handle)
    assert set(baseline["corpora"]) >= {"stdlib", "repo"}


def test_the_standard_library_is_measured_end_to_end(capsys):
    """The real corpus through the whole tool. Its baseline belongs to
    the CPython it was taken on (3.12.11): on another 3.12 the tool says
    so (exit 2) instead of comparing; what it must never do is fail
    (exit 1) or crash."""
    code = acceptance.main(["--corpus", "stdlib", "--quiet"])
    out = capsys.readouterr().out
    assert code in (0, 2), out
    assert "acceptance: " in out and "stdlib " in out
    if code == 2:
        assert "not compared" in out
    else:
        assert "stdlib: no file moved" in out
