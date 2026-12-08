"""Regression & audit tests for ir2c value-kind preservation, container /
parameter dynamic promotion, tuple-vs-list strictness, and dynamic sequence
index checks (selfhost/ir2c.si).

Every accepted program runs against real CPython (sys.executable) first;
stdout, exit status, and (for raising programs) exception class must match.
Every refused program must be rejected loudly by ir2c itself (never emitting
bad C that clang rejects, crashing, or silently coercing a printed value).
Promoted dynamic shapes also run under real ASan via tools/asan_run.py.
"""

import os
import shutil
import subprocess
import sys
import textwrap

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IR2C = os.path.join(REPO, "selfhost", "ir2c.si")
if os.path.join(REPO, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "tools"))

import asan_run  # noqa: E402

SANITIZE = ("-fsanitize=address", "-fno-omit-frame-pointer")
CONTROL_C = (
    "#include <stdlib.h>\n"
    "int main(void) {\n"
    "    char* p = (char*)malloc(4);\n"
    "    volatile char c = p[4];\n"
    "    free(p);\n"
    "    return c == 123;\n"
    "}\n"
)


@pytest.fixture(scope="module")
def ir2c_bin(tmp_path_factory):
    if shutil.which("clang") is None:
        pytest.skip("clang not available")
    out = str(tmp_path_factory.mktemp("wave5_ir2c_kinds") / "ir2c")
    res = subprocess.run(
        [sys.executable, "-m", "silu", "build", IR2C, "-o", out],
        capture_output=True, text=True, cwd=REPO,
    )
    assert res.returncode == 0, res.stderr
    return out


def _error_class(stderr):
    lines = [line for line in stderr.splitlines() if line.strip()]
    return lines[-1].split(":")[0].strip() if lines else ""


def _to_c(ir2c_bin, program, tmp_path):
    si = tmp_path / "p.si"
    ir_json = tmp_path / "p.ir.json"
    si.write_text(program)
    gen = subprocess.run(
        [sys.executable, "-m", "silu", "ir", str(si), "--output", str(ir_json),
         "--format", "json"],
        capture_output=True, text=True, cwd=REPO,
    )
    assert gen.returncode == 0, gen.stderr
    return subprocess.run(
        [ir2c_bin], input=ir_json.read_text(),
        capture_output=True, text=True, timeout=120,
    )


def _through_ir2c(ir2c_bin, program, tmp_path, extra_clang=()):
    to_c = _to_c(ir2c_bin, program, tmp_path)
    assert to_c.returncode == 0, to_c.stderr
    c_file, binary = tmp_path / "p.c", tmp_path / "p"
    c_file.write_text(to_c.stdout)
    cc = subprocess.run(
        ["clang", "-O1", "-g", *extra_clang, str(c_file), "-lm", "-o", str(binary)],
        capture_output=True, text=True,
    )
    assert cc.returncode == 0, cc.stderr[:2000]
    if extra_clang:
        return str(binary)
    run = subprocess.run([str(binary)], capture_output=True, text=True, timeout=60)
    return run.returncode, run.stdout, run.stderr


MATCH_PROGRAMS = [
    # --- Core bug 1 & add-on B: float / int / bool / str list promotions ---
    pytest.param(textwrap.dedent("""\
        xf = [0.0, 0.0]
        xf[0] = 2
        print(xf)
    """), id="bug1_flist_set_int2"),
    pytest.param(textwrap.dedent("""\
        xf = [0.0, 0.0]
        xf[0] = 1
        print(xf)
    """), id="bug1_flist_set_int1"),
    pytest.param(textwrap.dedent("""\
        xs = [1.0]
        xs[0] = 2
        print(xs)
    """), id="addonB_flist1_set_int"),
    pytest.param(textwrap.dedent("""\
        xs = [1]
        xs[0] = None
        print(xs)
    """), id="addonB_ilist_set_none"),
    pytest.param(textwrap.dedent("""\
        xf = [0.0]
        xf.append(2)
        print(xf)
    """), id="flist_append_int"),
    pytest.param(textwrap.dedent("""\
        xf = [0.0]
        xf.insert(0, 2)
        print(xf)
    """), id="flist_insert_int"),
    pytest.param(textwrap.dedent("""\
        xf = [0.0]
        xf += [2]
        print(xf)
    """), id="flist_iadd_ilist"),
    pytest.param(textwrap.dedent("""\
        xf = [0.0]
        yf = xf
        xf += [2]
        print(xf, yf)
    """), id="flist_iadd_ilist_alias"),
    pytest.param(textwrap.dedent("""\
        xf = [0.0]
        xf.extend([2])
        print(xf)
    """), id="flist_extend_ilist"),
    pytest.param(textwrap.dedent("""\
        xf = [0.0]
        xf[0] = True
        xf.append(False)
        print(xf)
    """), id="flist_set_and_append_bool"),
    pytest.param(textwrap.dedent("""\
        xf = [0.0]
        xf[0] = None
        print(xf)
    """), id="flist_set_none"),
    pytest.param(textwrap.dedent("""\
        xi = [0, 0]
        xi[0] = 1.5
        xi.append(2.5)
        xi.insert(0, 0.5)
        xi += [3.5]
        xi.extend([4.5])
        print(xi)
    """), id="ilist_promote_float_ops"),
    pytest.param(textwrap.dedent("""\
        xi = [0]
        xi[0] = True
        xi.append(False)
        xi.insert(0, True)
        xi += [False]
        xi.extend([True])
        print(xi)
    """), id="ilist_promote_bool_ops"),
    pytest.param(textwrap.dedent("""\
        xi = [1]
        xi.append(None)
        print(xi)
        xs = [1]
        xs[0] = "a"
        print(xs)
    """), id="ilist_promote_none_and_str"),
    pytest.param(textwrap.dedent("""\
        xs = ["a"]
        xs[0] = 1
        print(xs)
        ys = ["a"]
        ys.append(1)
        print(ys)
        zs = ["a"]
        zs[0] = None
        print(zs)
    """), id="slist_promote_int_and_none"),
    pytest.param(textwrap.dedent("""\
        xs = [True, False]
        print(xs, xs[0], xs == [1, 0], 1 in xs, xs.count(1), xs.index(False))
        ys = [True, False]
        ys[0] = 2
        print(ys)
        xb: list[bool] = [True, False]
        print(xb)
    """), id="bool_list_ops_and_promote"),
    pytest.param(textwrap.dedent("""\
        print([1, 2] == [1.0, 2.0], [1, 2] == [True, 2], [1.0, 2.0] == [1, 2])
        print([1.0] + [2], [1] + [True])
        print(1 in [1.0, 2.0], True in [1.0, 2.0], 1.0 in [1, 2], True in [1, 2])
    """), id="list_cross_numeric_eq_add_in"),
    pytest.param(textwrap.dedent("""\
        xf = [0.0, 0.0]
        yf = xf
        xf[0] = 2
        print(xf, yf)
        xf2 = [0.0, 0.0]
        yf2 = xf2
        yf2[0] = 2
        print(xf2, yf2)
    """), id="alias_flist_both_directions"),
    pytest.param(textwrap.dedent("""\
        xf = [0.0, 0.0]
        def g():
            xf[0] = 2
        g()
        print(xf)
        def make_mut():
            loc = [0.0, 0.0]
            loc[0] = 2
            return loc
        print(make_mut())
    """), id="flist_global_fn_mut_and_local_ret"),
    pytest.param(textwrap.dedent("""\
        def m_set(xs):
            xs[0] = 2
        def m_app(xs):
            xs.append(2)
        a = [0.0, 0.0]
        m_set(a)
        m_app(a)
        print(a)
    """), id="param_flist_mutated_to_int"),
    pytest.param(textwrap.dedent("""\
        xs = [1.0]
        xs[0] = 2
        xs += xs
        print(xs)
        ys = [1.0]
        ys[0] = 2
        ys.extend(ys)
        print(ys)
        zs = [1, 2]
        zs += zs
        print(zs)
    """), id="list_self_extend"),
    pytest.param(textwrap.dedent("""\
        xs = [1, 2]
        xs[0] += 0.5
        print(xs)
        ys = [1, 2]
        ys[0] /= 2
        print(ys)
    """), id="list_elem_aug_kind_change"),
    pytest.param(textwrap.dedent("""\
        xs = [0.0]
        xs[0] = "hello"
        s = xs[0]
        s += "!"
        print(xs, s)
    """), id="promoted_list_str_ownership"),

    # --- Core bug 2: unannotated parameters preserve bool & dynamic kinds ---
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
        p(True)
        p(1)
    """), id="bug2_param_bool_int"),
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
            return x
        print(p(True))
    """), id="bug2_param_bool_only"),
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
            return x
        print(p(1) if p(True) else p(2))
    """), id="bug2_param_bool_ifexpr"),
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
        p(True)
        p(False)
        b = True
        p(b)
        p(1 < 2)
    """), id="param_bool_var_and_expr"),
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
        p(1 < 2)
        p(5)
    """), id="param_expr_bool_and_int"),
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
        p(1)
        p(1.0)
        p("a")
        p(None)
    """), id="param_mixed_scalars_and_none"),
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
        p([1])
        p([1.0])
        p((1,))
    """), id="param_mixed_lists_and_tuple"),
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
        xs = [1, 2]
        p(xs)
        p(None)
    """), id="param_listvar_and_none"),
    pytest.param(textwrap.dedent("""\
        def f(x):
            return x
        print(f(True), f(1))
        def g(x):
            return x
        print(g(1), g(1.5))
    """), id="param_identity_bool_int_float"),
    pytest.param(textwrap.dedent("""\
        def f(a, b):
            print(a, b)
        f(b=True, a=1)
        f(a=False, b=2)
    """), id="param_kwargs_mixed"),
    pytest.param(textwrap.dedent("""\
        def add(xs):
            xs.append(9)
        xs = [1, 2]
        add(xs)
        print(xs)
    """), id="param_inferred_from_var"),
    pytest.param(textwrap.dedent("""\
        def f(x):
            x = "changed"
            print(x)
        f(1)
    """), id="param_rebound_different_kind"),

    # --- Add-on A: unannotated parameter holding None in membership ---
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
            return x
        print(p(None) in p([1]))
    """), id="addonA_param_none_in_list"),
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
            return x
        print(p(None) in p([None]))
    """), id="addonA_param_none_in_none"),
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
            return x
        print(p(None) in p([1]), p(1) in p([1]), p(1) in p([None]), p(None) in p([None]))
    """), id="addonA_param_none_in_combo"),
    pytest.param(textwrap.dedent("""\
        def f(x):
            return x in [1, 2]
        print(f(None))
    """), id="addonA_f_none_in_lit"),
    pytest.param(textwrap.dedent("""\
        def f(x):
            return x in [1, 2]
        print(f(1), f(None))
    """), id="addonA_f_int_none_in_lit"),
    pytest.param(textwrap.dedent("""\
        def f(x):
            return x in ["a", "b"]
        print(f("a"), f(None), f(1))
        def g(x):
            return x in [1.0, 2.0]
        print(g(1), g(1.0), g(True), g(None), g("a"))
        def h(x):
            return x in "abc"
        print(h("a"), h("z"))
    """), id="addonA_dynamic_in_typed_containers"),
    pytest.param(textwrap.dedent("""\
        def f(x):
            return x[0]
        print(f([10]))
        print(f(None))
    """), id="addonA_param_none_subscript_typeerror"),

    # --- Dict value kind promotions ---
    pytest.param(textwrap.dedent("""\
        d = {"a": 1.0}
        d["a"] = 2
        print(d)
        d["b"] = True
        print(d)
    """), id="dict_sf_promote_int_bool"),
    pytest.param(textwrap.dedent("""\
        d = {"a": 1.0}
        d.setdefault("b", 2)
        print(d)
        e = {"a": 1}
        e.setdefault("b", True)
        print(e)
    """), id="dict_setdefault_promote"),
    pytest.param(textwrap.dedent("""\
        d = {"a": 1}
        d["b"] = True
        d["c"] = 2.5
        d["d"] = "x"
        d["e"] = None
        print(d)
    """), id="dict_si_promote_all_kinds"),
    pytest.param(textwrap.dedent("""\
        d = {1: 1.0}
        d[1] = 2
        print(d)
        e = {1: 1}
        e[2] = True
        print(e)
    """), id="dict_int_key_promote_val"),
    pytest.param(textwrap.dedent("""\
        d = {"a": "x"}
        d["b"] = 1
        print(d)
    """), id="dict_ss_promote_int"),
    pytest.param(textwrap.dedent("""\
        d = {"a": 1.0}
        e = d
        d["a"] = 2
        print(d, e)
        d2 = {"a": 1.0}
        e2 = d2
        e2["a"] = 2
        print(d2, e2)
    """), id="alias_dict_both_directions"),
    pytest.param(textwrap.dedent("""\
        d = {"a": 1.0}
        def g():
            d["a"] = 2
        g()
        print(d)
        def make_d():
            m = {"a": 1.0}
            m["a"] = 2
            return m
        print(make_d())
    """), id="dict_global_fn_mut_and_local_ret"),
    pytest.param(textwrap.dedent("""\
        d = {"a": 1}
        d["a"] += 0.5
        print(d)
        e = {"a": 1}
        e["a"] /= 2
        print(e)
    """), id="dict_aug_kind_change"),
    pytest.param(textwrap.dedent("""\
        d = {"a": 1.0}
        d["a"] = "hi"
        s = d["a"]
        s += "!"
        print(d, s)
    """), id="promoted_dict_str_ownership"),

    # --- Tuple vs list (unannotated promotions & runtime errors) ---
    pytest.param(textwrap.dedent("""\
        q = [1]
        q = (1, 2)
        print(q)
        r = (1, 2)
        r = [1, 2]
        print(r)
    """), id="unann_list_tuple_both_ways"),
    pytest.param(textwrap.dedent("""\
        xs = [1]
        xs += (2, 3)
        print(xs)
        ys = [1]
        ys.extend((2, 3))
        print(ys)
    """), id="list_extend_and_iadd_tuple"),
    pytest.param(textwrap.dedent("""\
        t = (10, 20, 30)
        t[0] = 9
    """), id="tuple_item_assign_typeerror"),

    # --- Scalar slots, returns, unary +/- on bool ---
    pytest.param(textwrap.dedent("""\
        x = 1
        x = True
        print(x)
        y = True
        y = 2
        print(y)
        z = 1.0
        z = 2
        print(z)
        w = 1
        w = None
        print(w)
    """), id="scalar_unann_promotions"),
    pytest.param(textwrap.dedent("""\
        print(-True, +True, -False, +False)
        def f(x):
            print(-x, +x)
        f(True)
        f(5)
        f(1.5)
    """), id="unary_bool_and_obj"),
    pytest.param(textwrap.dedent("""\
        def f():
            return 1.0
        def g():
            return f()
        print(g())
        def h(c):
            if c:
                return 1
            return 1.0
        print(h(1), h(0))
        def k(c):
            if c:
                return 1
            return True
        print(k(1), k(0))
        def m(c):
            if c:
                return [1.0]
            return [1]
        print(m(1), m(0))
    """), id="return_kind_promotions"),

    # --- Add-ons C & D: valid bool index & dynamic bad index TypeError ---
    pytest.param(textwrap.dedent("""\
        t = (10, 20, 30)
        print(t[True])
        xs = [10, 20, 30]
        print(xs[True])
    """), id="addonCD_bool_index_matches"),
    pytest.param(textwrap.dedent("""\
        def f(i):
            xs = [10, 20]
            print(xs[i])
        f(0)
        f("ab")
    """), id="addonCD_dyn_list_str_idx_typeerror"),
    pytest.param(textwrap.dedent("""\
        def f(i):
            t = (10, 20)
            print(t[i])
        f(0)
        f("ab")
    """), id="addonCD_dyn_tuple_str_idx_typeerror"),
    pytest.param(textwrap.dedent("""\
        def f(i):
            xs = [1, "a"]
            xs[i] = 9
            print(xs)
        f(0)
        f("ab")
    """), id="addonCD_dyn_list_str_set_typeerror"),
]


REFUSE_PROGRAMS = [
    # --- Bug 3 & tuple-into-typed-list family ---
    pytest.param(
        "q: list[int] = [1]\nq = (1, 2)\nprint(q)\n",
        "cannot store a tuple value into a list:int slot",
        id="bug3_typed_ilist_tuple_assign",
    ),
    pytest.param(
        "q: list[float] = [1.0]\nq = (1.0, 2.0)\nprint(q)\n",
        "cannot store a tuple value into a list:float slot",
        id="bug3_typed_flist_tuple_assign",
    ),
    pytest.param(
        'q: list[str] = ["a"]\nq = ("a", "b")\nprint(q)\n',
        "cannot store a tuple value into a list:str slot",
        id="bug3_typed_slist_tuple_assign",
    ),
    pytest.param(
        "t = (1, 2)\nq: list[int] = t\nprint(q)\n",
        "cannot store a tuple value into a list:int slot",
        id="bug3_typed_list_init_from_tuple_var",
    ),
    pytest.param(
        "def f(x: list[int]):\n    print(x)\nf((1, 2))\n",
        "expected a list:int argument, got tuple",
        id="bug3_param_typed_ilist_tuple",
    ),
    pytest.param(
        "def f(x: list[float]):\n    print(x)\nf((1.0, 2.0))\n",
        "expected a list:float argument, got tuple",
        id="bug3_param_typed_flist_tuple",
    ),
    pytest.param(
        'def f(x: list[str]):\n    print(x)\nf(("a", "b"))\n',
        "expected a list:str argument, got tuple",
        id="bug3_param_typed_slist_tuple",
    ),
    pytest.param(
        "def f() -> list[int]:\n    return (1, 2)\nprint(f())\n",
        "cannot store a tuple value into the return value of 'f'",
        id="bug3_ret_typed_ilist_tuple",
    ),

    # --- Annotated container / slot / param / return strictness ---
    pytest.param(
        "xf: list[float] = [0.0, 0.0]\nxf[0] = 2\nprint(xf)\n",
        "cannot store a int value into list:float",
        id="ann_flist_set_int",
    ),
    pytest.param(
        "xf: list[float] = [0.0]\nxf.append(2)\nprint(xf)\n",
        "cannot store a int value into the argument of append()",
        id="ann_flist_append_int",
    ),
    pytest.param(
        "xf: list[float] = [1, 2]\nprint(xf)\n",
        "cannot store a list:int value into a list:float slot",
        id="ann_flist_init_ilist",
    ),
    pytest.param(
        "xi: list[int] = [0]\nxi[0] = True\nprint(xi)\n",
        "cannot store a bool value into list:int",
        id="ann_ilist_set_bool",
    ),
    pytest.param(
        "xi: list[int] = [True, False]\nprint(xi)\n",
        "cannot store a list:bool value into a list:int slot",
        id="ann_ilist_init_blist",
    ),
    pytest.param(
        "xi: list[int] = [1, 2.0]\nprint(xi)\n",
        "cannot store a float element into a list:int slot",
        id="ann_ilist_init_mixed_lit",
    ),
    pytest.param(
        "def f(xs: list[int]):\n    print(xs)\nf([1, 2.0])\n",
        "cannot store a float element into a list:int slot",
        id="ann_param_ilist_mixed_lit",
    ),
    pytest.param(
        "def f() -> list[int]:\n    return [1, 2.0]\nprint(f())\n",
        "cannot store a float element into a list:int slot",
        id="ann_ret_ilist_mixed_lit",
    ),
    pytest.param(
        'xs: list[str] = ["a"]\nxs[0] = None\nprint(xs)\n',
        "cannot store None into a list:str container",
        id="ann_slist_set_none",
    ),
    pytest.param(
        'd: dict[str, float] = {"a": 1.0}\nd["a"] = 2\nprint(d)\n',
        "cannot store a int value into dict:S:float",
        id="ann_dict_sf_set_int",
    ),
    pytest.param(
        'd = {True: "a"}\nprint(d)\n',
        "dict keys must be all int or all str (got bool)",
        id="dict_bool_key_lit",
    ),
    pytest.param(
        'd = {2: "a"}\nd[True] = "b"\nprint(d)\n',
        "bool dict keys are not supported",
        id="dict_int_key_set_bool",
    ),
    pytest.param(
        "x: float = 2\nprint(x)\n",
        "cannot store a int value into a float slot",
        id="ann_float_init_int",
    ),
    pytest.param(
        "x: int = True\nprint(x)\n",
        "cannot store a bool value into a int slot",
        id="ann_int_init_bool",
    ),
    pytest.param(
        "x: bool = 2\nprint(x)\n",
        "cannot store a int value into a bool slot",
        id="ann_bool_init_int",
    ),
    pytest.param(
        'a: int = 1\na: str = "x"\nprint(a)\n',
        "already int, cannot reannotate it as str",
        id="reann_int_str",
    ),
    pytest.param(
        "def f(x: int):\n    print(x)\nf(True)\n",
        "expected int argument, got bool",
        id="ann_param_int_bool",
    ),
    pytest.param(
        "def f(x: float):\n    print(x)\nf(2)\n",
        "expected float argument, got int",
        id="ann_param_float_int",
    ),
    pytest.param(
        "def f(x: bool):\n    print(x)\nf(2)\n",
        "expected bool argument, got int",
        id="ann_param_bool_int",
    ),
    pytest.param(
        "def f() -> float:\n    return 2\nprint(f())\n",
        "cannot store a int value into the return value of 'f'",
        id="ann_ret_float_int",
    ),
    pytest.param(
        "def f() -> int:\n    return True\nprint(f())\n",
        "cannot store a bool value into the return value of 'f'",
        id="ann_ret_int_bool",
    ),
    pytest.param(
        "def f() -> bool:\n    return 2\nprint(f())\n",
        "cannot store a int value into the return value of 'f'",
        id="ann_ret_bool_int",
    ),

    # --- Add-ons C & D: dynamic / tuple / str bad subscript & slice indices ---
    pytest.param(
        'xs = []\nprint(xs["ab"])\n',
        "sequence indices must be int, got str",
        id="addonC_empty_list_str_idx",
    ),
    pytest.param(
        't = (10, 20, 30)\nprint(t["ab"])\n',
        "sequence indices must be int, got str",
        id="addonD_tuple_str_idx",
    ),
    pytest.param(
        "xs = []\nprint(xs[1.5])\n",
        "sequence indices must be int, got float",
        id="addonC_empty_list_float_idx",
    ),
    pytest.param(
        "xs = []\nprint(xs[None])\n",
        "sequence indices must be int, got none",
        id="addonC_empty_list_none_idx",
    ),
    pytest.param(
        "t = (10, 20, 30)\nprint(t[1.5])\n",
        "sequence indices must be int, got float",
        id="addonD_tuple_float_idx",
    ),
    pytest.param(
        "t = (10, 20, 30)\nprint(t[None])\n",
        "sequence indices must be int, got none",
        id="addonD_tuple_none_idx",
    ),
    pytest.param(
        'xs = [1, "a"]\nxs["ab"] = 7\n',
        "sequence indices must be int, got str",
        id="addonC_mixed_list_str_set",
    ),
    pytest.param(
        'xs = [1, "a"]\nxs[1.5] = 7\n',
        "sequence indices must be int, got float",
        id="addonC_mixed_list_float_set",
    ),
    pytest.param(
        'xs = [1, "a"]\nxs[None] = 7\n',
        "sequence indices must be int, got none",
        id="addonC_mixed_list_none_set",
    ),
    pytest.param(
        'xs = [1, "a"]\nxs["ab"] += 5\n',
        "sequence indices must be int, got str",
        id="addonC_mixed_list_str_aug",
    ),
    pytest.param(
        't = (10, 20, 30)\nprint(t["a":])\n',
        "sequence indices must be int, got str",
        id="addonD_tuple_slice_str",
    ),
    pytest.param(
        's = "abc"\nprint(s["a":])\n',
        "sequence indices must be int, got str",
        id="addonD_str_slice_str",
    ),
]


ASAN_PROGRAMS = [
    pytest.param(textwrap.dedent("""\
        xf = [0.0, 0.0]
        yf = xf
        xf[0] = 2
        yf.append(3)
        yf.insert(0, True)
        yf += [4]
        yf.extend((5, 6))
        print(xf, yf)
    """), id="asan_flist_promoted_ops_alias"),
    pytest.param(textwrap.dedent("""\
        def p(x):
            print(x)
            return x
        print(p(None) in p([1]), p(1) in p([1]), p(None) in p([None]))
        print(p(1) if p(True) else p(2))
    """), id="asan_param_none_bool_int"),
    pytest.param(textwrap.dedent("""\
        d = {"a": 1.0}
        e = d
        d["a"] = "hi"
        s = d["a"]
        s += "!"
        e["b"] = True
        e.setdefault("c", 7)
        print(d, e, s)
    """), id="asan_dict_promoted_alias_str_own"),
    pytest.param(textwrap.dedent("""\
        xs = [1.0]
        xs[0] = "hello"
        s = xs[0]
        s += "!"
        xs += xs
        print(xs, s)
    """), id="asan_list_self_extend_str_own"),
    pytest.param(textwrap.dedent("""\
        xs = [1]
        xs[0] = None
        xs.append(True)
        xs.append(2.5)
        print(xs)
    """), id="asan_ilist_promoted_none_bool_float"),
]


@pytest.mark.parametrize("program", MATCH_PROGRAMS)
def test_ir2c_kinds_matches_cpython(ir2c_bin, program, tmp_path):
    py = tmp_path / "p.py"
    py.write_text(program)
    ref = subprocess.run([sys.executable, str(py)], capture_output=True,
                         text=True, timeout=60)
    rc, out, err = _through_ir2c(ir2c_bin, program, tmp_path)
    assert (rc, out) == (ref.returncode, ref.stdout), (rc, out, err[-400:])
    if ref.returncode != 0:
        assert _error_class(err) == _error_class(ref.stderr), (
            err[-400:], ref.stderr[-400:])


@pytest.mark.parametrize("program,reason", REFUSE_PROGRAMS)
def test_ir2c_kinds_refuses_loudly(ir2c_bin, program, reason, tmp_path):
    to_c = _to_c(ir2c_bin, program, tmp_path)
    assert to_c.returncode != 0, "expected loud refusal, got C:\n" + to_c.stdout[:400]
    combined = to_c.stdout + to_c.stderr
    assert "ir2c:" in combined, combined[-400:]
    assert reason in combined, (reason, combined[-400:])


def test_ir2c_runtime_tuple_into_typed_list_panics(ir2c_bin, tmp_path):
    """A tuple hidden inside a dynamic obj slot must never be silently
    reinterpreted as a list when stored into a typed list[int] slot."""
    program = textwrap.dedent("""\
        def f(c):
            v = [1, 2]
            if c:
                v = (1, 2)
            q: list[int] = v
            print(q)
        f(False)
        f(True)
    """)
    rc, out, err = _through_ir2c(ir2c_bin, program, tmp_path)
    assert out == "[1, 2]\n"
    assert rc == 1
    assert "TypeError: a list is required, got tuple" in err


def test_asan_control_catches_overread(tmp_path):
    c_file = tmp_path / "ctrl.c"
    binary = tmp_path / "ctrl"
    c_file.write_text(CONTROL_C)
    cc = subprocess.run(
        ["clang", "-O1", "-g", *SANITIZE, str(c_file), "-o", str(binary)],
        capture_output=True, text=True,
    )
    assert cc.returncode == 0, cc.stderr
    assert asan_run.run(str(binary)).kind == "heap-buffer-overflow"


@pytest.mark.parametrize("program", ASAN_PROGRAMS)
def test_ir2c_promoted_shapes_asan_clean(ir2c_bin, program, tmp_path):
    py = tmp_path / "p.py"
    py.write_text(program)
    ref = subprocess.run([sys.executable, str(py)], capture_output=True,
                         text=True, timeout=60)
    assert ref.returncode == 0, ref.stderr
    binary = _through_ir2c(ir2c_bin, program, tmp_path, extra_clang=SANITIZE)
    res = asan_run.run(binary)
    assert res.kind is None, res.summary
    assert (res.returncode, res.stdout.decode("utf-8")) == (ref.returncode, ref.stdout)
