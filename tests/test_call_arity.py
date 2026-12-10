"""Call arity and receiver-kind checks on every plane that decides them.

One gate validates the argument count of every builtin / method call
(`_check_arity` over `_BUILTIN_ARITY` / `_METHOD_ARITY` in
silu/typed_helpers.py), and one runtime gate (`pyobj_require_tag`) stops a
method-map shim whose receiver is not of the type it assumes. Before
them, each emitter read whatever it happened to use: `d.get()` printed
None, `xs.append(2, 3)` dropped the 3, `"-".join(["x"], ["y"])` dropped
its second list, `d.update()` segfaulted on the None it was padded with,
`xs.startswith(1)` on a list and `d.lower()` on a dict handed a non-str
box to the str shims (SIGSEGV on both compiled planes), and `len(5)`
printed 0.

The same two rules cover the arguments of a str search: a static value
of the wrong kind is refused at compile time, a dynamic one at run time
(`pyobj_str_arg` for the needle, `pyobj_index_arg` for start/end). Before:
`"abc".find(1)` segfaulted, `"abc".find("a", "b")` printed -1, and
`"a".startswith(None)` printed True.

The Rust oracle (reference/rust/src/bin/silu-conv.rs) mirrors the tables
and the gates: it refuses the same programs or bails, never bytes that
answer differently.

Every program here runs as a subprocess (a panic inside pytest's own
process would take pytest down silently). CPython decides what a program
must do; these pins only state how Silu refuses it.
"""

import json
import os
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILUC1 = os.path.join(REPO, "siluc1")
SILU_CONV = os.path.join(REPO, "reference", "rust", "target", "debug",
                         "silu-conv")
sys.path.insert(0, REPO)


def _ensure_siluc1():
    # every source the binaries are made from, the converter's .py
    # included - see tests/test_semantics_vs_cpython.py::_ensure_siluc1
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import selfhost_build
    selfhost_build.ensure_siluc()


def _ensure_rust():
    if not os.path.exists(SILU_CONV):
        env = dict(os.environ)
        env["PATH"] = os.path.expanduser("~/.cargo/bin") + os.pathsep + \
            env.get("PATH", "")
        subprocess.run(["cargo", "build", "-q"],
                       cwd=os.path.join(REPO, "reference", "rust"),
                       env=env, check=True, capture_output=True)


def _run_ll(ll_text: str, stdin=None):
    """(rc, stdout, stderr) of a .ll through clang, then run."""
    with tempfile.TemporaryDirectory() as td:
        ll = os.path.join(td, "p.ll")
        bin_ = os.path.join(td, "p")
        with open(ll, "w") as h:
            h.write(ll_text)
        c = subprocess.run(["clang", "-O1", ll, "-lm", "-o", bin_],
                           capture_output=True, text=True, timeout=300)
        if c.returncode != 0:
            return None, "clang: " + c.stderr.strip().split("\n")[-1], ""
        r = subprocess.run([bin_], input=stdin, capture_output=True,
                           text=True, timeout=60)
        return r.returncode, r.stdout, r.stdout + r.stderr


def _python(src: str, stdin=None):
    """The Python plane: `silu build` (typed_codegen.py), then run."""
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        bin_ = os.path.join(td, "p")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([sys.executable, "-m", "silu", "build", path,
                            "-o", bin_], capture_output=True, text=True,
                           cwd=REPO, timeout=300)
        if r.returncode != 0:
            return None, (r.stderr + r.stdout).strip().split("\n")[-1], ""
        r = subprocess.run([bin_], input=stdin, capture_output=True,
                           text=True, timeout=60)
        return r.returncode, r.stdout, r.stdout + r.stderr


def _selfhosted(src: str, stdin=None):
    """The self-hosted plane: siluc1's .ll through clang, then run."""
    _ensure_siluc1()
    r = subprocess.run([SILUC1], input=src, capture_output=True, text=True,
                       cwd=REPO, timeout=600)
    if r.returncode != 0:
        return None, (r.stdout + r.stderr).strip().split("\n")[-1], ""
    return _run_ll(r.stdout, stdin)


def _rust(src: str, stdin=None):
    """The Rust oracle: silu-conv's .ll through clang, then run."""
    _ensure_rust()
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([SILU_CONV, path], capture_output=True, text=True,
                           cwd=REPO, timeout=600)
    if r.returncode != 0:
        return None, (r.stdout + r.stderr).strip().split("\n")[-1], ""
    return _run_ll(r.stdout, stdin)


def _interp(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.si")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([sys.executable, "-m", "silu", "interpret", path],
                           stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, cwd=REPO, timeout=120)
        return r.returncode, r.stdout + r.stderr


def _cpython(src: str):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "p.py")
        with open(path, "w") as h:
            h.write(src)
        r = subprocess.run([sys.executable, path], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout + r.stderr


# every plane the checks were ported to; the interpreter is real CPython
# semantics and serves as the fourth compiled opinion through its own
# TypeError / AttributeError
PLANES = ["python", "selfhosted", "rust"]


def _plane(plane):
    return {"python": _python, "selfhosted": _selfhosted,
            "rust": _rust}[plane]


# (id, source, text[, {plane: text}]): CPython refuses the program;
# every plane must refuse it too - at compile time, with the text given
# (the dict overrides it for a plane whose wording differs)
MUST_REJECT = [
    # --- the audit list: argument counts silently truncated or padded
    ("method_get_no_args", 'd = {"a": 1}\nprint(d.get())\n',
     "get() takes at least 1 argument (0 given)"),
    ("method_append_two_args", "xs = [1, 2]\nxs.append(2, 3)\n",
     "list.append() takes exactly one argument (2 given)"),
    ("method_join_two_args", 'print("-".join(["x"], ["y"]))\n',
     "str.join() takes exactly one argument (2 given)"),
    ("method_setdefault_no_args", 'd = {"a": 1}\nprint(d.setdefault())\n',
     "setdefault() takes at least 1 argument (0 given)"),
    ("method_insert_one_arg", "xs = [1, 2]\nprint(xs.insert(0))\n",
     "insert() takes exactly 2 arguments (1 given)"),
    ("method_update_two_args", 'd = {"a": 1}\nd.update({"b": 2}, 3)\n',
     "update() takes at most 1 argument (2 given)"),
    ("method_reverse_one_arg", "xs = [1, 2]\nxs.reverse(1)\n",
     "list.reverse() takes no arguments (1 given)"),
    ("method_keys_one_arg", 'd = {"a": 1}\nprint(d.keys(1))\n',
     "dict.keys() takes no arguments (1 given)"),
    ("method_get_three_args", 'd = {"a": 1}\nprint(d.get("a", 0, 1))\n',
     "get() takes at most 2 arguments (3 given)"),
    ("method_replace_one_arg", 'print("abc".replace("a"))\n',
     "replace() takes exactly 2 arguments (1 given)"),
    ("str_literal_find_no_args", 'print("abc".find())\n',
     "find() takes at least 1 argument (0 given)"),
    # --- set methods, on a set literal and on a set() receiver alike
    ("set_add_two_args", "t = {1, 2}\nt.add(3, 4)\n",
     "set.add() takes exactly one argument (2 given)"),
    ("set_add_no_args", "t = set([1, 2])\nt.add()\n",
     "set.add() takes exactly one argument (0 given)"),
    ("set_discard_two_args", 't = {"a"}\nt.discard("a", "b")\n',
     "set.discard() takes exactly one argument (2 given)"),
    ("set_remove_two_args", "t = {1, 2}\nt.remove(1, 2)\n",
     "set.remove() takes exactly one argument (2 given)"),
    ("set_clear_one_arg", "t = {1, 2}\nt.clear(1)\n",
     "clear() takes no arguments (1 given)"),
    # --- builtins
    ("builtin_len_two_args", "print(len(1, 2))\n",
     "len() takes exactly one argument (2 given)"),
    ("builtin_len_no_args", "print(len())\n",
     "len() takes exactly one argument (0 given)"),
    ("builtin_len_int_literal", "print(len(5))\n",
     "object of type 'int' has no len()", {"rust": "len arg"}),
    ("builtin_len_static_int", "n = 7\nprint(len(n))\n",
     "object of type 'int' has no len()", {"rust": "len target in"}),
    ("builtin_int_base_on_int", "print(int(1, 2))\n",
     "int() can't convert non-string with explicit base",
     {"rust": "to_raw on non-str"}),
    ("builtin_isinstance_one_arg", "print(isinstance(1))\n",
     "isinstance() takes exactly 2 arguments (1 given)"),
    ("builtin_sorted_two_args", "print(sorted([2, 1], 3))\n",
     "sorted() takes exactly one argument (2 given)"),
    # --- a keyword passed twice is a SyntaxError in CPython; the three
    # front ends name it the same way (the Rust one said "keyword
    # arguments" before the front ends agreed)
    ("keyword_repeated_user_function",
     "def f(a: int) -> int:\n    return a\n\nprint(f(a=1, a=2))\n",
     "keyword argument repeated: a"),
    ("keyword_repeated_print", 'print("a", sep="-", sep="+")\n',
     "keyword argument repeated: sep"),
    # --- a receiver whose static kind can never carry the method: refused
    # at compile time in CPython's words (it used to reach the shims,
    # which read the int box as a container: SIGSEGV)
    ("receiver_static_int_upper",
     "def g():\n    r = 3\n    return r.upper()\n\nprint(g())\n",
     "'int' object has no attribute 'upper'",
     {"rust": "str method 'upper' on a non-str receiver"}),
    ("receiver_static_float_lower", "r = 1.5\nprint(r.lower())\n",
     "'float' object has no attribute 'lower'",
     {"rust": "str method 'lower' on a non-str receiver"}),
    ("receiver_module_int_append", "r = 5\nprint(r.append(9))\n",
     "'int' object has no attribute 'append'", {"rust": "method base type"}),
    ("receiver_none_constant", "print(None.upper())\n",
     "'NoneType' object has no attribute 'upper'",
     {"rust": "str method 'upper' on a non-str receiver"}),
    ("receiver_static_int_isdigit",
     "def g():\n    r = 3\n    return r.isdigit()\n\nprint(g())\n",
     "'int' object has no attribute 'isdigit'",
     {"rust": "str method 'isdigit' on a non-str receiver"}),
    ("list_method_on_a_str_receiver",
     'def f(s):\n    return s.reverse()\n\nprint(f("ab"))\n',
     "is not supported on str", {"rust": "method base type"}),
    # (`g = inc; g()` - a function value called with no argument - is a
    # run-time TypeError since wave 9: the call goes through the
    # function-value dispatch; see MUST_PANIC)
    # --- the start/end arguments of a str search must be integers
    # ("abc".find("a", "b") answered -1: the str box's payload was read
    # as an int). The Rust oracle bails on every start/end form.
    ("find_start_is_a_str_literal", 's = "abc"\nprint(s.find("a", "b"))\n',
     "slice indices must be integers or None or have an __index__ method",
     {"rust": "find start type"}),
    ("find_start_is_a_float", 's = "abc"\nprint(s.find("a", 1.5))\n',
     "slice indices must be integers or None or have an __index__ method",
     {"rust": "find start type"}),
    ("find_end_is_a_str_literal", 's = "abc"\nprint(s.find("c", 0, "b"))\n',
     "slice indices must be integers or None or have an __index__ method",
     {"rust": "find end type"}),
    ("find_start_is_a_slot_str", 's = "abc"\nr = "b"\nprint(s.find("a", r))\n',
     "slice indices must be integers or None or have an __index__ method",
     {"rust": "find start type"}),
    ("find_start_through_a_parameter",
     'def f(s: str, x: object) -> int:\n    return s.find("a", x)\n\n'
     'print(f("abc", "b"))\n',
     "slice indices must be integers or None or have an __index__ method",
     {"rust": "find start type"}),
    # --- a str method's argument must be a str. The None literal used
    # to cross the rawstr boundary as "" ("a".startswith(None) was True;
    # the Rust oracle dereferenced the null: SIGSEGV)
    ("str_operand_is_the_none_literal", 'print("abc".startswith(None))\n',
     "must be str, not NoneType", {"rust": "None cannot be used as str"}),
    ("str_operand_is_an_int", 's = "abc"\nprint(s.replace("a", 1))\n',
     "must be str, not int", {"rust": "to_raw on non-str"}),
    ("str_operand_is_a_float", 's = "abc"\nprint(s.split(1.5))\n',
     "must be str, not float", {"rust": "to_raw on non-str"}),
    ("str_operand_through_a_parameter",
     'def f(s: str, x: object) -> int:\n    return s.count(x)\n\n'
     'print(f("abc", 1))\n',
     "must be str, not int", {"rust": "method base type"}),
]

# (id, source, before, text[, interpreter text]): the receiver is
# dynamic, so the refusal can only come at run time - a panic carrying
# the text, after printing `before`. Never a crash, never an answer. The
# interpreter raises CPython's own error; its wording is given when it
# differs from the text without the exception class.
MUST_PANIC = [
    ("str_method_on_dynamic_list",
     'def f(xs):\n    return xs.startswith("a")\n\nprint(f([1, 2]))\n',
     "", "AttributeError: 'list' object has no attribute 'startswith'"),
    ("str_method_on_dynamic_dict",
     'def f(d):\n    return d.lower()\n\nprint(f({"a": 1}))\n',
     "", "AttributeError: 'dict' object has no attribute 'lower'"),
    ("str_method_on_dynamic_none",
     "def f() -> object:\n    return None\n\nr = f()\nprint(r.upper())\n",
     "", "AttributeError: 'NoneType' object has no attribute 'upper'"),
    ("list_method_on_dynamic_dict",
     'def f(d):\n    d.append(1)\n\nprint(f({"a": 1}))\n',
     "", "AttributeError: 'dict' object has no attribute 'append'"),
    ("dict_method_on_dynamic_list",
     "def f(xs):\n    return xs.get(1)\n\nprint(f([1, 2]))\n",
     "", "AttributeError: 'list' object has no attribute 'get'"),
    ("set_method_on_dynamic_list",
     "def f(xs):\n    xs.add(9)\n\nprint(f([1, 2]))\n",
     "", "AttributeError: 'list' object has no attribute 'add'"),
    ("list_pop_two_args", "xs = [1, 2]\nprint(xs.pop(0, 9))\n",
     "", "TypeError: pop() takes at most 1 argument (2 given)",
     "pop expected at most 1 argument, got 2"),
    # a function value called with no argument for a function that
    # takes one. The callee is a module variable of the program, so the
    # call goes through the function-value dispatch (wave 9 - it used
    # to be a compile-time `call to unknown function 'g'`, and a call
    # with an argument reached the builtin of that name)
    ("funcref_called_with_no_args",
     "def inc(x):\n    return x + 1\n\ng = inc\nprint(g())\n",
     "", "TypeError: inc() takes exactly one argument (0 given)",
     "inc() missing 1 required argument(s): x"),
    ("dict_pop_no_args",
     'def f(d):\n    return d.pop()\n\nprint(f({"a": 1}))\n',
     "", "TypeError: pop() takes at least 1 argument (0 given)",
     "pop expected at least 1 argument, got 0"),
    ("len_of_dynamic_none",
     "def f() -> object:\n    return None\n\nprint(len(f()))\n",
     "", "TypeError: object of type 'NoneType' has no len()"),
    ("funcref_called_with_two_args",
     "def inc(x):\n    return x + 1\n\ng = inc\nprint(g(1, 2))\n",
     "", "TypeError: inc() takes exactly one argument (2 given)",
     "takes 1 arguments but 2 were given"),
    # a class defines a method of the name, so the compile-time gate
    # stepped aside; the receiver is a plain dict at run time
    ("fallback_arm_checks_the_count",
     "class C:\n    x: int\n    def get(self, k) -> int:\n"
     "        return self.x + k\n\n"
     "def f(p):\n    return p.get()\n\nprint(f({\"k\": 1}))\n",
     "", "TypeError: get() takes at least 1 argument (0 given)",
     "get expected at least 1 argument, got 0"),
    # a user class's method / attribute on a None receiver: the class
    # dispatch read the receiver's tag through the null pointer (the
    # self-hosted compiler itself segfaulted on the first of these)
    ("none_receiver_user_method",
     "class C:\n    x: int\n    def get(self, k) -> int:\n"
     "        return self.x + k\n\ndef f(p):\n    return p.get(1)\n\n"
     "print(f(None))\n",
     "", "AttributeError: 'NoneType' object has no attribute 'get'"),
    ("none_receiver_user_attribute",
     "class C:\n    x: int\n\ndef f(p):\n    return p.x\n\n"
     "print(f(None))\n",
     "", "AttributeError: 'NoneType' object has no attribute 'x'"),
    ("none_receiver_attribute_store",
     "class C:\n    x: int\n\ndef f(p):\n    p.x = 5\n    return p.x\n\n"
     "print(f(None))\n",
     "", "AttributeError: 'NoneType' object has no attribute 'x'"),
    # a None receiver used to read its tag through the null pointer
    # (SIGSEGV), or came through the rawstr boundary as "" (silent -1)
    ("none_receiver_count",
     "def f() -> object:\n    return None\n\nr = f()\nprint(r.count(\"a\"))\n",
     "", "AttributeError: 'NoneType' object has no attribute 'count'"),
    ("none_receiver_pop",
     "def f() -> object:\n    return None\n\nr = f()\nprint(r.pop(\"a\"))\n",
     "", "AttributeError: 'NoneType' object has no attribute 'pop'"),
    ("none_receiver_find_with_start",
     "def f() -> object:\n    return None\n\nr = f()\nprint(r.find(\"a\", 1))\n",
     "", "AttributeError: 'NoneType' object has no attribute 'find'"),
    # str.join()'s argument must be a list: any other box was read as
    # one (SIGSEGV)
    ("join_of_a_dynamic_int",
     'def f(p: object) -> str:\n    return "-".join(p)\n\nprint(f(3))\n',
     "", "TypeError: can only join an iterable of str, not 'int'",
     "can only join an iterable"),
    # .index() on a dynamic receiver dispatches by tag; a miss is the
    # ValueError CPython raises (it used to answer -1 for a list)
    ("dynamic_list_index_miss",
     "def f(xs):\n    return xs.index(9)\n\nprint(f([1, 2]))\n",
     "", "ValueError: list.index(x): x not in list", "is not in list"),
    ("dynamic_str_index_miss",
     'def f(s):\n    return s.index("z")\n\nprint(f("abc"))\n',
     "", "ValueError: substring not found"),
    # .index() on a dynamic list used to answer -1; on the Rust oracle
    # it took the str path ("TypeError: expected str")
    ("dynamic_index_miss_on_a_module_list",
     "li = [1, 2, 3]\nprint(li.index(9))\n",
     "", "ValueError: list.index(x): x not in list", "9 is not in list"),
    # a None receiver through a dynamic parameter; the Rust oracle
    # printed an empty line (None crossed the rawstr boundary as "")
    ("none_receiver_through_a_parameter",
     "def f(s: object) -> str:\n    return s.upper()\n\nprint(f(None))\n",
     "", "AttributeError: 'NoneType' object has no attribute 'upper'"),
    ("none_receiver_index",
     "def f() -> object:\n    return None\n\nr = f()\nprint(r.index(\"a\"))\n",
     "", "AttributeError: 'NoneType' object has no attribute 'index'"),
    # a str method's argument that is not a str reached the str shims
    # (the int box's payload read as a string struct: SIGSEGV)
    ("str_find_argument_is_an_int", 's = "abc"\nprint(s.find(1))\n',
     "", "TypeError: must be str, not int"),
    ("str_index_argument_is_an_int", 's = "abc"\nprint(s.index(1))\n',
     "", "TypeError: must be str, not int"),
    ("str_find_argument_is_a_dynamic_int",
     'def f(s: str, x: object) -> int:\n    return s.find(x)\n\n'
     'print(f("abc", 1))\n',
     "", "TypeError: must be str, not int"),
    ("str_count_argument_is_a_list", 's = "abc"\nprint(s.count(["a"]))\n',
     "", "TypeError: expected str", "must be str, not list"),
    # str.join()'s items must be str boxes (read as string structs)
    ("join_items_must_be_str", 'print("-".join([1, 2]))\n',
     "", "TypeError: must be str, not int",
     "sequence item 0: expected str instance, int found"),
    ("join_items_must_not_be_none", 'print("-".join(["a", None]))\n',
     "", "TypeError: must be str, not NoneType",
     "sequence item 1: expected str instance, NoneType found"),
    # the start/end argument is dynamic: checked at run time. None is
    # accepted (see MATCH_CPYTHON), the rest is CPython's TypeError -
    # its text exactly (a ", not 'str'" used to be appended)
    ("find_start_is_a_dynamic_str", 'x: object = "b"\nprint("abc".find("a", x))\n',
     "", "TypeError: slice indices must be integers or None or have an "
     "__index__ method",
     "slice indices must be integers or None or have an __index__ method"),
    ("find_start_is_a_dynamic_float",
     'x: object = 1.5\nprint("abc".find("c", x))\n',
     "", "TypeError: slice indices must be integers or None or have an "
     "__index__ method",
     "slice indices must be integers or None or have an __index__ method"),
]

# (id, source): valid programs that must keep matching CPython byte for
# byte - the calls sit right at the boundary of what was refused before
MATCH_CPYTHON = [
    ("optional_argument_forms",
     'd = {"a": 1}\nxs = [1, 2]\nt = {1, 2}\n'
     'print(d.get("a", 0), d.get("b"), d.setdefault("c", 3), d.pop("a", 7), '
     'd.pop("zz", 0))\n'
     "print(xs.pop(), xs.pop(0), str(), xs.reverse(), xs.insert(0, 9), xs)\n"
     "t.add(3)\nt.discard(1)\n"
     'print(t, "-".join(["a", "b"]), "abc".find("b", 1), '
     '"abc".startswith("a", 0, 2), "abc".rfind("c", 0, 2))\n'),
    ("str_no_args_is_empty", "print(str(), len(str()), repr(str(5)))\n"),
    ("set_built_from_constructor", "t = set([1, 2])\nt.add(3)\nprint(t)\n"),
    ("set_built_from_empty_constructor", "t = set()\nt.add(3)\nprint(t)\n"),
    ("update_no_args_is_a_no_op",
     'd = {"a": 1}\nd.update()\nt = {1, 2}\nt.update()\nprint(d, t)\n'
     'r = d.update({"b": 2})\nprint(d, r)\n'),
    ("str_methods_on_a_dynamic_str",
     'def f(s: object) -> int:\n    return s.index("b")\n\nprint(f("abc"))\n'),
    ("list_methods_on_a_dynamic_list",
     "def f(xs: object) -> int:\n    return xs.index(2)\n\nprint(f([1, 2]))\n"),
    ("dynamic_receiver_chosen_at_run_time",
     "def pick(n: int) -> object:\n    if n > 0:\n        return \"abc\"\n"
     "    return [1, 2]\n"
     's = pick(1)\nprint(s.index("b"), s.upper())\n'
     "xs = pick(0)\nxs.append(3)\nprint(xs.index(2))\n"),
    ("dynamic_str_method_family",
     "def get() -> object:\n    return \"abc\"\n\ns = get()\n"
     'print(s.index("b"), s.find("b"), s.rfind("b"), s.startswith("a"), '
     's.endswith("c"), s.upper(), s.count("a"), "-".join(["a", "b"]))\n'
     'print(s.lower(), s.isdigit(), s.replace("a", "z"), s.find("b", 1))\n'),
    ("dynamic_list_method_family",
     "def get() -> object:\n    return [1, 2]\n\nxs = get()\n"
     "xs.append(3)\nxs.insert(0, 9)\nprint(xs.index(2), xs.count(9), xs)\n"
     "xs.reverse()\nprint(xs)\nv = xs.pop()\nprint(v, xs.copy())\n"
     "xs.clear()\nprint(xs)\n"),
    ("dynamic_dict_method_family",
     'def get() -> object:\n    return {"a": 1}\n\nd = get()\nd["b"] = 2\n'
     'print(d.get("a"), d.get("zz", 0), d.setdefault("c", 3))\n'
     'd.update({"d": 4})\nprint(d.pop("a"), d.pop("zz", 0))\nd.clear()\nprint(d)\n'),
    ("dynamic_set_method_family",
     "def get() -> object:\n    return {1, 2}\n\nt = get()\nt.add(3)\n"
     "t.discard(1)\nprint(t)\n"),
    ("funcref_called_right",
     "def inc(x):\n    return x + 1\n\ng = inc\nprint(g(1))\n"),
    ("keyword_arguments_still_bind",
     "def f(a: int, b: int) -> int:\n    return a + b\n\nprint(f(1, b=2), f(b=3, a=4))\n"),
    ("len_of_every_container",
     'xs = [1, 2]\nd = {"a": 1}\nprint(len(xs), len(d), len("abc"), len({1, 2}))\n'),
    # a None bound is CPython's "no bound" (it used to be refused at run
    # time: "expected an int value"); bool is an int
    ("find_with_none_and_bool_bounds",
     's = "abc"\nprint(s.find("a", None), s.find("c", None, None), '
     's.startswith("b", None, None), s.find("a", True))\n'),
    ("find_start_from_a_dynamic_int",
     'def f(s: str, x: object) -> int:\n    return s.find("c", x)\n\n'
     'print(f("abcd", 2), f("abcd", True))\n'),
    # .index() picks the search by the receiver's tag at run time
    ("dynamic_index_by_tag",
     "def f(v: object) -> int:\n    return v.index(1)\n\n"
     "def g(v: object) -> int:\n    return v.index(\"1\")\n\n"
     'print(f([1, 2]), g("a1b"), f([2, 1]))\n'),
]


def _expected(text, name, plane):
    for case in MUST_REJECT:
        if case[0] == name:
            return case[3].get(plane, text) if len(case) > 3 else text
    return text


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("name,src,text",
                         [(c[0], c[1], c[2]) for c in MUST_REJECT],
                         ids=[c[0] for c in MUST_REJECT])
def test_wrong_call_is_refused_at_compile_time(plane, name, src, text):
    crc, cerr = _cpython(src)
    assert crc != 0, "case must be refused by CPython too"
    rc, message, _ = _plane(plane)(src)
    assert rc is None, "compiled instead of being rejected"
    assert _expected(text, name, plane) in message, message


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("name,src,before,text",
                         [c[:4] for c in MUST_PANIC], ids=[c[0] for c in MUST_PANIC])
def test_dynamic_receiver_is_stopped_at_run_time(plane, name, src, before, text):
    crc, cerr = _cpython(src)
    assert crc != 0, "case must be refused by CPython too"
    rc, out, full = _plane(plane)(src)
    if plane == "rust" and rc is None:
        # the oracle bails on shapes outside its alphabet - never wrong
        # bytes; when it does compile one the run must fail like the rest
        return
    assert rc is not None, full  # build error
    assert rc != 0 and out.startswith(before), full
    assert text in full[len(before):], full


@pytest.mark.parametrize("name,src,before,text",
                         [c[:4] for c in MUST_PANIC], ids=[c[0] for c in MUST_PANIC])
def test_interpreter_refuses_the_same_programs(name, src, before, text):
    rc, out = _interp(src)
    assert rc != 0, out
    interp_text = text.split(": ", 1)[1] if ": " in text else text
    for case in MUST_PANIC:
        if case[0] == name and len(case) > 4:
            interp_text = case[4]
    assert interp_text in out, out


@pytest.mark.parametrize("plane", PLANES)
@pytest.mark.parametrize("name,src", MATCH_CPYTHON,
                         ids=[c[0] for c in MATCH_CPYTHON])
def test_valid_calls_keep_matching_cpython(plane, name, src):
    rc, out, full = _plane(plane)(src)
    crc, cout = _cpython(src)
    assert crc == 0, "case must be valid, succeeding CPython"
    if plane == "rust" and rc is None:
        # the oracle bails on shapes outside its alphabet (never wrong
        # bytes); when it does compile them the bytes must be right,
        # and the two product planes carry the pin regardless
        return
    assert rc is not None, full
    assert (rc, out) == (crc, cout), full


@pytest.mark.parametrize("plane", ["python", "selfhosted"])
def test_join_of_a_str_never_crashes(plane):
    """CPython joins the characters of a str ("a-b-c"); the compiled
    planes do not support that form. They used to read the str box as a
    list (SIGSEGV on a valid program) - now they refuse it, at compile
    time for a str in a slot and at run time otherwise."""
    for src in ('print("-".join("abc"))\n', 's = "abc"\nprint("-".join(s))\n'):
        rc, out, full = _plane(plane)(src)
        text = full if rc is not None else out  # (None, message, "")
        assert rc is None or rc != 0, full
        assert "join" in text and "signal" not in text, text


@pytest.mark.parametrize("name,src", MATCH_CPYTHON, ids=[c[0] for c in MATCH_CPYTHON])
def test_interpreter_agrees_with_cpython(name, src):
    crc, cout = _cpython(src)
    assert crc == 0
    assert _interp(src)[1] == cout


# (id, source, output): a method with a raw or mixed ABI called on a
# DYNAMIC receiver of a user class. Record classes are Silu's own, so
# CPython is no reference here: the interpreter is, and the outputs
# below are its answers. Before the fix the compiled planes answered a
# compile error ("Type of #2 arg mismatch"), <unknown object>, or the
# pointer bits of a result box (5618294176 for 2); the self-hosted
# compiler crashed on the first five.
MATCH_INTERPRETER = [
    ("dynamic_receiver_int_method",
     "class P:\n    n: int\n    def get(self) -> int:\n        return self.n\n"
     "def mk(v) -> object:\n    return P(v)\n\na = mk(5)\nprint(a.get())\n",
     "5\n"),
    ("dynamic_receiver_str_method",
     "class P:\n    s: str\n    def get(self) -> str:\n        return self.s\n"
     "def mk(v) -> object:\n    return P(v)\n\na = mk(\"hi\")\nprint(a.get())\n",
     "hi\n"),
    ("dynamic_receiver_int_parameter",
     "class P:\n    n: int\n    def plus(self, k: int) -> int:\n"
     "        return self.n + k\n"
     "def mk(v) -> object:\n    return P(v)\n\na = mk(5)\nprint(a.plus(3))\n",
     "8\n"),
    ("dynamic_receiver_str_parameter",
     "class P:\n    s: str\n    def plus(self, k: str) -> str:\n"
     "        return self.s + k\n"
     "def mk(v) -> object:\n    return P(v)\n\na = mk(\"hi\")\n"
     "print(a.plus(\"!\"))\n",
     "hi!\n"),
    ("dynamic_receiver_bool_float_methods",
     "class P:\n    n: int\n    def is_big(self) -> bool:\n"
     "        return self.n > 3\n    def half(self) -> float:\n"
     "        return self.n / 2\n"
     "def mk(v) -> object:\n    return P(v)\n\na = mk(5)\n"
     "print(a.is_big(), a.half())\n",
     "True 2.5\n"),
    ("dynamic_receiver_from_a_list",
     "class P:\n    n: int\n    def get(self) -> int:\n        return self.n\n"
     "ps = [P(5)]\na = ps[0]\nprint(a.get())\n",
     "5\n"),
    # the same mix on a static receiver: the box the method returned
    # rode on labelled i64 and printed its pointer bits
    ("static_receiver_mixed_abi_method",
     "class C:\n    x: int\n    def get(self, k) -> int:\n"
     "        return self.x + k\n\nc: C = C(1)\nprint(c.get(1))\n",
     "2\n"),
    ("static_receiver_mixed_abi_str_method",
     "class C:\n    s: str\n    def cat(self, k: str) -> str:\n"
     "        return self.s + k\n\nc: C = C(\"a\")\nprint(c.cat(\"b\"))\n",
     "ab\n"),
    # a method that returns an INSTANCE through a dynamic receiver. The
    # result boxing of the class arm read the callee's return type with
    # str(): in the flat twin a type has no __str__, so the "i8*" arm
    # was dead on the self-hosted plane and the raw instance pointer
    # rode on as a box
    ("dynamic_receiver_instance_return",
     "class P:\n    n: int\n    def again(self) -> P:\n        return self\n"
     "def mk(v) -> object:\n    return P(v)\n\na = mk(5)\nb = a.again()\n"
     "print(b.n)\n",
     "5\n"),
    ("dynamic_receiver_instance_return_dynamic_abi",
     "class P:\n    n: int\n    def add(self, k) -> P:\n"
     "        return P(self.n + k)\n"
     "def mk(v) -> object:\n    return P(v)\n\na = mk(5)\nb = a.add(3)\n"
     "print(b.n)\n",
     "8\n"),
    ("dynamic_receiver_instance_return_unannotated",
     "class P:\n    n: int\n    def add(self, k):\n"
     "        return P(self.n + k)\n"
     "def mk(v) -> object:\n    return P(v)\n\na = mk(5)\nb = a.add(3)\n"
     "print(b.n)\n",
     "8\n"),
    ("dynamic_receiver_instance_of_another_class",
     "class Q:\n    m: int\n\nclass P:\n    n: int\n"
     "    def wrap(self) -> Q:\n        return Q(self.n * 2)\n"
     "def mk(v) -> object:\n    return P(v)\n\na = mk(5)\n"
     "print(a.wrap().m)\n",
     "10\n"),
]


@pytest.mark.parametrize("plane", ["python", "selfhosted"])
@pytest.mark.parametrize("name,src,out", MATCH_INTERPRETER,
                         ids=[c[0] for c in MATCH_INTERPRETER])
def test_user_method_abis_on_dynamic_receivers(plane, name, src, out):
    rc, got, full = _plane(plane)(src)
    assert rc is not None, full
    assert (rc, got) == (0, out), full
    assert _interp(src) == (0, out)


# ---------------------------------------------------------------- structure
# Every shim behind the method map opens with its receiver gate, or is
# one of the dispatchers that read the tag themselves first. A new shim
# without either reads whatever box a wrong receiver hands it.
SELF_DISPATCHING = {
    "pyobj_pop_dispatch", "pyobj_pop_def_dispatch", "pyobj_count_dispatch",
    "pyobj_clear", "pyobj_index_dispatch", "pyobj_update_dispatch",
}


def _method_map():
    import ast
    import llvmlite.ir as ir
    from llvmlite.ir.instructions import CallInstr, GEPInstr, LoadInstr
    from silu.ir_generator import SiluIRGenerator
    from silu.typed_codegen import TypedCodegen

    src = 'xs = [1, 2]\nxs.append(3)\nprint(xs.index(2), xs.count(1))\n'
    cg = TypedCodegen()
    cg.convert(json.dumps(SiluIRGenerator().visit(ast.parse(src))))
    assert cg._method_map_cache, "the program must reach the method map"
    return (ir, CallInstr, GEPInstr, LoadInstr), cg._method_map_cache


def test_method_map_entries_have_their_arity():
    """Every name the map dispatches is in the arity table, and the map
    serves at least the table's shortest form (a longer form of a name -
    find/startswith with start/end - is the typed rawstr arms')."""
    from silu.typed_helpers import _METHOD_ARITY
    for name, (_, arg_count) in _method_map()[1].items():
        least, most = _METHOD_ARITY[name][:2]
        assert least <= arg_count, (name, least, arg_count)


def test_every_method_map_shim_checks_its_receiver():
    """Before its first load off the receiver, a shim calls the gate (the
    gep of the method-name constant may come first); a dispatcher reads
    the receiver's tag first instead."""
    ir, CallInstr, GEPInstr, LoadInstr = _method_map()[0]
    for name, (shim, _) in _method_map()[1].items():
        entry = list(shim.entry_basic_block.instructions)
        if shim.name in SELF_DISPATCHING:
            # blocks in text order; the tag load may sit in the block
            # after the null-box test
            loads = [i for blk in shim.blocks for i in blk.instructions
                     if isinstance(i, LoadInstr)]
            assert loads, shim.name
            pointer = loads[0].operands[-1]
            assert isinstance(pointer, GEPInstr), shim.name
            assert str(pointer.operands[-1]).endswith(" 0"), \
                (shim.name, str(pointer))
            continue
        gate = next(i for i in entry if isinstance(i, CallInstr))
        callee = getattr(gate.callee, "function", gate.callee)
        assert callee.name == "pyobj_require_tag", (name, shim.name, str(gate))
        before = entry[:entry.index(gate)]
        assert not any(isinstance(i, LoadInstr) for i in before), \
            (name, shim.name)
