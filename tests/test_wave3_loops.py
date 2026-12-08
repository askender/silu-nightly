"""Wave 3 loop and comprehension semantics gate.

Covers:
1. Dict loop header arity, keyword refusal, user class method bypass,
   and static/runtime receiver type checks (no SIGSEGV on non-dict receivers
   or user classes defining keys()/values()/items()).
2. `for pair in d.items():` constructing tag-9 2-tuples across typed and
   dynamic dicts, plus mismatched tuple-unpack targets on items()/keys()/
   values() (empty dicts stay no-ops; non-empty raise ValueError/TypeError).
3. Non-name (`tuple_unpack`) targets on range, typed rawlist, and rawstr
   loops (never silently skipped; empty iterables stay no-ops; non-empty
   unpack strings cleanly or panic loudly).
4. Exact length checks on `tuple_unpack` in generic `for` loops and
   comprehensions (mirrored byte-for-byte in the Rust oracle), plus safe
   unpacking into pre-existing typed variables.
"""

import os
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILUC1 = os.path.join(REPO, "siluc1")
SILU_CONV = os.path.join(
    REPO, "reference", "rust", "target", "debug", "silu-conv"
)
sys.path.insert(0, REPO)


def _ensure_siluc1():
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build

    selfhost_build.ensure_siluc()


def _ensure_rust():
    if not os.path.exists(SILU_CONV):
        env = dict(os.environ)
        env["PATH"] = (
            os.path.expanduser("~/.cargo/bin")
            + os.pathsep
            + env.get("PATH", "")
        )
        subprocess.run(
            ["cargo", "build", "-q"],
            cwd=os.path.join(REPO, "reference", "rust"),
            env=env,
            check=True,
            capture_output=True,
        )


def _cpython(src: str):
    r = subprocess.run(
        [sys.executable, "-c", src],
        capture_output=True,
        text=True,
        timeout=30,
    )
    return r.returncode, r.stdout, r.stderr


def _interp(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, "-m", "silu", "interpret", path],
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=60,
        )
    return r.returncode, r.stdout, r.stderr


def _run_ll(ll_text: str):
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "p.ll")
        bin_ = os.path.join(td, "p")
        with open(ll, "w") as h:
            h.write(ll_text)
        c = subprocess.run(
            ["clang", "-O1", ll, "-lm", "-o", bin_],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if c.returncode != 0:
            return None, "clang: " + c.stderr.strip().split("\n")[-1], ""
        r = subprocess.run(
            [bin_], capture_output=True, text=True, timeout=60
        )
        return r.returncode, r.stdout, r.stdout + r.stderr


def _python(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        bin_ = os.path.join(td, "p")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run(
            [sys.executable, "-m", "silu", "build", path, "-o", bin_],
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=300,
        )
        if r.returncode != 0:
            msg = (r.stderr + r.stdout).strip().split("\n")[-1]
            return None, msg, r.stderr + r.stdout
        r = subprocess.run(
            [bin_], capture_output=True, text=True, timeout=60
        )
        return r.returncode, r.stdout, r.stdout + r.stderr


def _selfhosted(src: str):
    _ensure_siluc1()
    r = subprocess.run(
        [SILUC1],
        input=src,
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=600,
    )
    if r.returncode != 0:
        msg = (r.stdout + r.stderr).strip().split("\n")[-1]
        return None, msg, r.stdout + r.stderr
    return _run_ll(r.stdout)


def _rust(src: str):
    _ensure_rust()
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run(
            [SILU_CONV, path],
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=600,
        )
    if r.returncode != 0:
        msg = (r.stdout + r.stderr).strip().split("\n")[-1]
        return None, msg, r.stdout + r.stderr
    return _run_ll(r.stdout)


# -----------------------------------------------------------------------
# 1. Programs that MUST succeed and match CPython output exactly
# -----------------------------------------------------------------------

MATCH_CPYTHON = [
    (
        "dict_items_pair_dynamic",
        """
d = {"a": 1, "b": 2}
for pair in d.items():
    print(pair, pair[0], pair[1], isinstance(pair, tuple), pair == (pair[0], pair[1]))
""",
    ),
    (
        "dict_items_pair_typed_si",
        """
d: dict[str, int] = {"a": 1, "b": 2}
for pair in d.items():
    print(pair, pair[0], pair[1], isinstance(pair, tuple))
""",
    ),
    (
        "dict_items_pair_typed_ii",
        """
d: dict[int, int] = {10: 100, 20: 200}
for pair in d.items():
    print(pair, pair[0], pair[1], isinstance(pair, tuple))
""",
    ),
    (
        "dict_items_pair_typed_ss",
        """
d: dict[str, str] = {"k1": "v1", "k2": "v2"}
for pair in d.items():
    print(pair, pair[0], pair[1], isinstance(pair, tuple))
""",
    ),
    (
        "dict_items_pair_typed_sf",
        """
d: dict[str, float] = {"x": 1.5, "y": 2.5}
for pair in d.items():
    print(pair, pair[0], pair[1], isinstance(pair, tuple))
""",
    ),
    (
        "dict_items_pair_in_function",
        """
def show():
    d: dict[str, str] = {"hi": "there", "yo": "world"}
    for pair in d.items():
        print(pair)
show()
""",
    ),
    (
        "dict_items_pair_after_delete",
        """
d: dict[str, int] = {"a": 1, "b": 2, "c": 3}
del d["b"]
for pair in d.items():
    print(pair)
""",
    ),
    (
        "dict_items_mismatch_empty_dynamic",
        """
d = {}
for a, b, c in d.items():
    print(a, b, c)
print("empty_ok")
""",
    ),
    (
        "dict_items_mismatch_empty_typed",
        """
d: dict[str, int] = {}
for a, b, c in d.items():
    print(a, b, c)
print("empty_ok")
""",
    ),
    (
        "dict_keys_unpack_str_dynamic",
        """
d = {"ab": 1, "cd": 2}
for a, b in d.keys():
    print(a, b)
""",
    ),
    (
        "dict_keys_unpack_str_typed",
        """
d: dict[str, int] = {"ab": 1, "cd": 2}
for a, b in d.keys():
    print(a, b)
""",
    ),
    (
        "dict_values_unpack_dynamic",
        """
d = {"x": [10, 20], "y": [30, 40]}
for a, b in d.values():
    print(a, b)
""",
    ),
    (
        "dict_values_unpack_typed_ss",
        """
d: dict[str, str] = {"x": "ab", "y": "cd"}
for a, b in d.values():
    print(a, b)
""",
    ),
    (
        "dict_keys_unpack_empty_typed_int",
        """
d: dict[int, int] = {}
for a, b in d.keys():
    print(a, b)
print("empty_ok")
""",
    ),
    (
        "range_unpack_empty_noop",
        """
for a, b in range(0):
    print("ran")
print("empty_ok")
""",
    ),
    (
        "rawlist_int_unpack_empty_noop",
        """
xs: list[int] = []
for a, b in xs:
    print("ran")
print("empty_ok")
""",
    ),
    (
        "rawlist_str_unpack_valid",
        """
xs: list[str] = ["ab", "cd"]
for a, b in xs:
    print(a, b)
""",
    ),
    (
        "rawlist_str_unpack_single",
        """
xs: list[str] = ["x", "y"]
for (ch,) in xs:
    print(ch)
""",
    ),
    (
        "rawstr_unpack_empty_noop",
        """
s = ""
for a, b in s:
    print("ran")
for a, b in "":
    print("ran")
print("empty_ok")
""",
    ),
    (
        "rawstr_unpack_single_target",
        """
s = "abc"
for (ch,) in s:
    print(ch)
""",
    ),
    (
        "for_unpack_into_existing_typed_vars",
        """
a = 0
s = "init"
for a, s in [(10, "hi"), (20, "bye")]:
    print(a, s)
print(a, s)
""",
    ),
    (
        "comp_unpack_exact_match",
        """
xs = [(1, 2), (3, 4)]
print([a + b for a, b in xs])
print([a + b + c for a, b, c in [(1, 2, 3), (4, 5, 6)]])
""",
    ),
]


@pytest.mark.parametrize(
    "name,src", MATCH_CPYTHON, ids=[n for n, _ in MATCH_CPYTHON]
)
@pytest.mark.parametrize("plane", ["python", "selfhosted"])
def test_match_cpython(name, src, plane):
    py_rc, py_out, py_err = _cpython(src)
    assert py_rc == 0, f"CPython failed on {name}: {py_err}"
    fn = _python if plane == "python" else _selfhosted
    rc, out, full = fn(src)
    assert rc == 0, f"{plane} failed on {name}: {full}"
    assert out == py_out, f"{plane} mismatch on {name}: {out!r} != {py_out!r}"


# -----------------------------------------------------------------------
# 2. User class with keys() / values() / items() matches silu interpret
# -----------------------------------------------------------------------

USER_CLASS_PROGS = [
    (
        "user_class_keys",
        """
class Bag:
    xs: list[int]
    def keys(self) -> list[int]:
        return self.xs

b = Bag([10, 20, 30])
for k in b.keys():
    print(k)
""",
    ),
    (
        "user_class_values_and_items",
        """
class Store:
    xs: list[int]
    def values(self) -> list[int]:
        return self.xs
    def items(self, mult: int) -> list[int]:
        out: list[int] = []
        for x in self.xs:
            out.append(x * mult)
        return out

s = Store([2, 4])
for v in s.values():
    print(v)
for it in s.items(10):
    print(it)
""",
    ),
]


@pytest.mark.parametrize(
    "name,src", USER_CLASS_PROGS, ids=[n for n, _ in USER_CLASS_PROGS]
)
@pytest.mark.parametrize("plane", ["python", "selfhosted"])
def test_user_class_dict_method_names(name, src, plane):
    i_rc, i_out, i_err = _interp(src)
    assert i_rc == 0, f"interpret failed on {name}: {i_err}"
    fn = _python if plane == "python" else _selfhosted
    rc, out, full = fn(src)
    assert rc == 0, f"{plane} failed on {name}: {full}"
    assert out == i_out, f"{plane} mismatch on {name}: {out!r} != {i_out!r}"


# -----------------------------------------------------------------------
# 3. Compile-time refusals (bad arity, kwargs, known non-dict static kinds)
# -----------------------------------------------------------------------

COMPILE_REFUSALS = [
    ("dict_keys_extra_arg", 'for k in {"a": 1}.keys(123):\n    print(k)\n'),
    ("dict_values_extra_arg", 'for v in {"a": 1}.values(1):\n    print(v)\n'),
    ("dict_items_extra_arg", 'for k, v in {"a": 1}.items(1):\n    print(k)\n'),
    ("dict_keys_kwarg", 'for k in {"a": 1}.keys(x=1):\n    print(k)\n'),
    ("typed_dict_keys_arg", 'd: dict[str, int] = {"a": 1}\nfor k in d.keys(1):\n    print(k)\n'),
    ("int_keys_loop", "n = 5\nfor k in n.keys():\n    print(k)\n"),
    ("str_keys_loop", 's = "ab"\nfor k in s.keys():\n    print(k)\n'),
    ("typed_list_keys_loop", "xs: list[int] = [1, 2]\nfor k in xs.keys():\n    print(k)\n"),
    ("none_literal_keys_loop", "for k in None.keys():\n    print(k)\n"),
    (
        "class_without_keys_loop",
        "class Plain:\n    x: int\np = Plain(1)\nfor k in p.keys():\n    print(k)\n",
    ),
]


@pytest.mark.parametrize(
    "name,src", COMPILE_REFUSALS, ids=[n for n, _ in COMPILE_REFUSALS]
)
@pytest.mark.parametrize("plane", ["python", "selfhosted"])
def test_compile_refusals(name, src, plane):
    fn = _python if plane == "python" else _selfhosted
    rc, msg, full = fn(src)
    assert rc is None, f"{plane} accepted {name} (rc={rc}, out={full!r})"
    assert not msg.startswith("clang:"), f"{plane} emitted bad IR on {name}: {msg}"


# -----------------------------------------------------------------------
# 4. Runtime panics (matching CPython exceptions, never SIGSEGV or silent)
# -----------------------------------------------------------------------

RUNTIME_PANICS = [
    (
        "dynamic_list_keys_no_segfault",
        "xs = [1, 2]\nfor k in xs.keys():\n    print(k)\n",
        "AttributeError",
    ),
    (
        "dynamic_none_keys_no_segfault",
        "x = None\nfor k in x.keys():\n    print(k)\n",
        "AttributeError",
    ),
    (
        "dict_items_unpack_3_dynamic",
        'for a, b, c in {"a": 1}.items():\n    print(a, b, c)\n',
        "ValueError",
    ),
    (
        "dict_items_unpack_1_dynamic",
        'for (a,) in {"a": 1}.items():\n    print(a)\n',
        "ValueError",
    ),
    (
        "dict_items_unpack_3_typed",
        'd: dict[str, int] = {"a": 1}\nfor a, b, c in d.items():\n    print(a, b, c)\n',
        "ValueError",
    ),
    (
        "dict_keys_unpack_mismatch_typed",
        'd: dict[str, int] = {"abc": 1}\nfor a, b in d.keys():\n    print(a, b)\n',
        "ValueError",
    ),
    (
        "dict_keys_unpack_scalar_typed",
        "d: dict[int, int] = {1: 2}\nfor a, b in d.keys():\n    print(a, b)\n",
        "TypeError",
    ),
    (
        "dict_values_unpack_scalar_typed",
        'd: dict[str, int] = {"a": 1}\nfor a, b in d.values():\n    print(a, b)\n',
        "TypeError",
    ),
    (
        "dict_values_unpack_mismatch_typed_ss",
        'd: dict[str, str] = {"a": "xyz"}\nfor a, b in d.values():\n    print(a, b)\n',
        "ValueError",
    ),
    (
        "range_tuple_unpack",
        'for a, b in range(2):\n    print("ran")\n',
        "TypeError",
    ),
    (
        "rawlist_int_tuple_unpack",
        'xs: list[int] = [1, 2]\nfor a, b in xs:\n    print("ran")\n',
        "TypeError",
    ),
    (
        "rawlist_float_tuple_unpack",
        'xs: list[float] = [1.5]\nfor a, b in xs:\n    print("ran")\n',
        "TypeError",
    ),
    (
        "rawlist_str_unpack_mismatch",
        'xs: list[str] = ["abc"]\nfor a, b in xs:\n    print(a, b)\n',
        "ValueError",
    ),
    (
        "rawstr_literal_unpack_2",
        'for a, b in "ab":\n    print("ran")\n',
        "ValueError",
    ),
    (
        "rawstr_var_unpack_2",
        's = "ab"\nfor a, b in s:\n    print("ran")\n',
        "ValueError",
    ),
    (
        "for_unpack_too_many",
        "for a, b in [(1, 2, 3)]:\n    print(a, b)\n",
        "ValueError",
    ),
    (
        "for_unpack_too_few",
        "for a, b in [(1,)]:\n    print(a, b)\n",
        "ValueError",
    ),
    (
        "comp_unpack_too_many",
        "print([a for a, b in [(1, 2, 3)]])\n",
        "ValueError",
    ),
    (
        "comp_unpack_too_few",
        "print([a for a, b in [(1,)]])\n",
        "ValueError",
    ),
    (
        "comp_unpack_non_iterable",
        "print([a for a, b in range(2)])\n",
        "TypeError",
    ),
]


@pytest.mark.parametrize(
    "name,src,exc", RUNTIME_PANICS, ids=[n for n, _, _ in RUNTIME_PANICS]
)
@pytest.mark.parametrize("plane", ["python", "selfhosted"])
def test_runtime_panics(name, src, exc, plane):
    py_rc, _, py_err = _cpython(src)
    assert py_rc != 0 and exc in py_err, (
        f"CPython did not raise {exc} on {name}: rc={py_rc} err={py_err!r}"
    )
    fn = _python if plane == "python" else _selfhosted
    rc, out, full = fn(src)
    assert rc is not None, f"{plane} refused at compile time on {name}: {out}"
    assert rc > 0, (
        f"{plane} crashed/succeeded on {name}: rc={rc} out={full!r}"
    )
    assert exc in full, f"{plane} missing {exc} on {name}: {full!r}"
    assert "ran" not in out, f"{plane} executed body before panic on {name}"


# -----------------------------------------------------------------------
# 5. Rust oracle parity on generic for/comp unpack length checks
# -----------------------------------------------------------------------

RUST_UNPACK_PANICS = [
    ("rust_for_unpack_too_many", "for a, b in [[1, 2, 3]]:\n    print(a, b)\n"),
    ("rust_for_unpack_too_few", "for a, b in [[1]]:\n    print(a, b)\n"),
    ("rust_comp_unpack_too_many", "print([a for a, b in [[1, 2, 3]]])\n"),
    ("rust_comp_unpack_too_few", "print([a for a, b in [[1]]])\n"),
]


@pytest.mark.parametrize(
    "name,src", RUST_UNPACK_PANICS, ids=[n for n, _ in RUST_UNPACK_PANICS]
)
def test_rust_unpack_panics(name, src):
    rc, out, full = _rust(src)
    assert rc is not None, f"rust failed to compile {name}: {out}"
    assert rc > 0 and "ValueError" in full, (
        f"rust did not panic ValueError on {name}: rc={rc} full={full!r}"
    )
