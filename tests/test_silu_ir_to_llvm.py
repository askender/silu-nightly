"""
Unit tests for the Silu IR to LLVM IR converter.

Regression focus: IR parsed by ir_utils arrives as tuple structures,
while the converter's node dispatch expects lists. Without normalization
the whole program body was silently skipped, producing an empty main.
"""

import ast
import json
import re
import shutil
import subprocess
import sys

import llvmlite.binding as llvm
import pytest

from silu.ir_generator import SiluIRGenerator
from silu.silu_ir_to_llvm import SiluToLLVMConverter


def _ir_json_from_source(source: str) -> str:
    """Generate Silu IR from source code and serialize it as JSON."""
    tree = ast.parse(source)
    ir_result = SiluIRGenerator().visit(tree)
    return json.dumps(ir_result)


def _convert(source: str) -> str:
    return SiluToLLVMConverter().convert(_ir_json_from_source(source))


def _verify_ir(llvm_ir: str) -> None:
    """Parse and run LLVM's IR verifier on a module."""
    try:
        llvm.initialize()
    except RuntimeError:
        pass  # llvmlite >= 0.44 initializes automatically
    llvm.parse_assembly(llvm_ir).verify()


def _non_entry_allocas(llvm_ir: str, func_names) -> list[str]:
    """Return `fn::block: line` for any alloca outside the entry block."""
    out = []
    for chunk in re.split(r"(?m)^(?=define )", llvm_ir):
        if not chunk.startswith("define "):
            continue
        m = re.match(r'define .*?@"([^"]+)"', chunk)
        if not m or m.group(1) not in func_names:
            continue
        fname = m.group(1)
        body = chunk[chunk.index("{\n") + 2 : chunk.rindex("\n}")]
        blocks = []
        cur_lbl = None
        cur_lines = []
        for line in body.splitlines():
            if line and not line.startswith(" ") and line.endswith(":"):
                if cur_lbl is not None:
                    blocks.append((cur_lbl, cur_lines))
                cur_lbl = line[:-1]
                cur_lines = []
            else:
                cur_lines.append(line)
        if cur_lbl is not None:
            blocks.append((cur_lbl, cur_lines))
        for lbl, lines in blocks[1:]:
            for ln in lines:
                if "= alloca " in ln:
                    out.append(f"{fname}::{lbl}: {ln.strip()}")
    return out


def _assert_matches_cpython(source: str, tmp_path, opt_levels=("O0", "O2")) -> str:
    """Verify LLVM IR, compile with clang at each -O level, and match CPython."""
    llvm_ir = _convert(source)
    _verify_ir(llvm_ir)

    clang = shutil.which("clang")
    if clang is None:
        pytest.skip("clang not available")

    expected = subprocess.run(
        [sys.executable, "-c", source],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout

    ll_path = tmp_path / "prog.ll"
    ll_path.write_text(llvm_ir, encoding="utf-8")

    for opt in opt_levels:
        bin_path = tmp_path / f"prog_{opt}"
        comp = subprocess.run(
            [clang, f"-{opt}", str(ll_path), "-lm", "-o", str(bin_path)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert comp.returncode == 0, f"clang -{opt} failed:\n{comp.stderr}"
        run = subprocess.run(
            [str(bin_path)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert run.returncode == 0, f"-{opt} exited with {run.returncode}: {run.stderr}"
        assert run.stdout == expected, f"-{opt} output mismatch"

    return llvm_ir


class TestSiluToLLVMConverter:
    """Tests for the SiluToLLVMConverter class."""

    def test_module_level_statements_reach_main(self):
        """Top-level statements must generate code inside main.

        Regression: tuple IR nodes were skipped by list-only dispatch,
        leaving main as a bare `ret i32 0`.
        """
        llvm_ir = _convert('x = 5\ny = 3\nprint("Result:", x + y)\n')

        assert 'define i32 @"main"' in llvm_ir
        assert 'call void @"pyobj_print"' in llvm_ir

    def test_main_is_not_empty(self):
        """main must contain more than a return instruction."""
        llvm_ir = _convert("x = 5\nprint(x)\n")

        main_body = llvm_ir.split('define i32 @"main"')[1]
        assert "ret i32 0" in main_body
        assert "store" in main_body or "call" in main_body

    def test_generated_llvm_ir_parses(self):
        """Generated LLVM IR must be valid assembly."""
        llvm_ir = _convert('x = 5\nprint("Result:", x)\n')

        try:
            llvm.initialize()
        except RuntimeError:
            pass  # llvmlite >= 0.44 initializes automatically
        llvm.parse_assembly(llvm_ir)

    def test_user_function_generated_and_called(self):
        """User functions must be defined and calls emitted."""
        llvm_ir = _convert(
            "def add(a, b):\n    return a + b\n\nresult = add(2, 3)\nprint(result)\n"
        )

        assert 'define {i32, i8*}* @"add"' in llvm_ir
        assert 'call {i32, i8*}* @"add"' in llvm_ir

    def test_tuple_format_ir_string_also_converted(self):
        """Python-literal IR format (tuples) must convert too."""
        ir_literal = "('module', (('assign', 'x', ('const', 5), None), "
        ir_literal += "('call', ('name', 'print'), (('name', 'x'),), ())))"

        llvm_ir = SiluToLLVMConverter().convert(ir_literal)

        assert 'define i32 @"main"' in llvm_ir
        assert 'call void @"pyobj_print"' in llvm_ir

    def test_unknown_ir_node_cannot_silently_disappear(self):
        """An unknown statement must name the unsupported op, not
        disappear from main (probe on this file before the fix: main
        was a bare `ret i32 0`)."""
        ir = ["module", [["line", 1], ["bogus", 5]]]
        with pytest.raises(NotImplementedError, match="bogus"):
            SiluToLLVMConverter().convert(json.dumps(ir))

    def test_unknown_print_argument_cannot_be_skipped(self):
        """An unknown argument used to print a bare newline."""
        ir = ["module", [["line", 1],
                         ["call", ["name", "print"], [["bogus", 5]], []]]]
        with pytest.raises(NotImplementedError, match="bogus"):
            SiluToLLVMConverter().convert(json.dumps(ir))

    def test_subscript_assignment_cannot_lose_its_value(self):
        """A right side nobody lowered used to drop the whole store:
        main loaded xs and created the key, then ret."""
        ir = ["module", [
            ["line", 1], ["assign", "xs", ["list", [["const", 1]]], None],
            ["line", 2],
            ["subscript_assign", ["name", "xs"], ["const", 0], ["bogus", 5]],
        ]]
        with pytest.raises(NotImplementedError, match="bogus"):
            SiluToLLVMConverter().convert(json.dumps(ir))


    def test_for_loop_converted(self):
        """For loops over range must produce loop basic blocks."""
        llvm_ir = _convert(
            "total = 0\nfor i in range(3):\n    total = total + i\nprint(total)\n"
        )

        assert "loop_cond:" in llvm_ir or "loop_body:" in llvm_ir

    def test_while_loop_converted(self):
        """While loops must produce condition/body/end basic blocks."""
        llvm_ir = _convert("i = 0\nwhile i < 5:\n    i = i + 1\nprint(i)\n")

        assert "while_cond:" in llvm_ir
        assert "while_body:" in llvm_ir
        assert "while_end:" in llvm_ir

    def test_comparison_operations_converted(self):
        """All six comparison operators must emit runtime calls."""
        llvm_ir = _convert(
            "a = 3\nb = 4\n"
            "print(a == b)\nprint(a != b)\nprint(a < b)\n"
            "print(a <= b)\nprint(a > b)\nprint(a >= b)\n"
        )

        for name in ("eq", "ne", "lt", "le", "gt", "ge"):
            assert f'call {{i32, i8*}}* @"pyobj_{name}"' in llvm_ir

    def test_arithmetic_operations_converted(self):
        """Subtraction and multiplication must emit runtime calls."""
        llvm_ir = _convert("a = 7 - 2\nb = a * 3\nprint(b)\n")

        assert 'call {i32, i8*}* @"pyobj_sub"' in llvm_ir
        assert 'call {i32, i8*}* @"pyobj_mul"' in llvm_ir

    def test_string_concat_runtime_present(self):
        """pyobj_add must contain the string concatenation path."""
        llvm_ir = _convert('a = "Hello " + "Silu"\n')

        assert "str_concat:" in llvm_ir
        assert 'call void @"llvm.memcpy' in llvm_ir

    def test_print_separator_emitted(self):
        """Multi-argument print must emit a space separator."""
        llvm_ir = _convert('print("Result:", 8)\n')

        assert 'c" \\00"' in llvm_ir

    def test_float_constants_and_arithmetic(self):
        """Float constants must create float objects; ops use float paths."""
        llvm_ir = _convert("x = 1.5\ny = x + 2.5\nprint(y)\n")

        assert 'call {i32, i8*}* @"create_float"' in llvm_ir
        assert "float_add:" in llvm_ir

    def test_true_division_emits_truediv(self):
        """'/' must emit the always-float truediv runtime call."""
        llvm_ir = _convert("print(7 / 2)\n")

        assert 'call {i32, i8*}* @"pyobj_truediv"' in llvm_ir

    def test_float_repr_runtime_present(self):
        """The Python-style float repr helper must be generated."""
        llvm_ir = _convert("print(4.0)\n")

        assert 'define i8* @"float_repr"' in llvm_ir
        assert 'c"%.*e\\00"' in llvm_ir

    def test_float_comparison_uses_fcmp(self):
        """Comparisons with floats must take the fcmp path."""
        llvm_ir = _convert("x = 1.5\nprint(x < 2)\n")

        assert "float_op:" in llvm_ir
        assert "fcmp olt" in llvm_ir

    def test_float_floor_div_and_mod(self):
        """Float floor division must use llvm.floor.f64."""
        llvm_ir = _convert("print(-10.0 // 3)\nprint(10.5 % 3)\n")

        assert 'call double @"llvm.floor.f64"' in llvm_ir
        assert "frem" in llvm_ir

    def test_floordiv_and_mod_converted(self):
        """Floor division and modulo must emit runtime calls."""
        llvm_ir = _convert("a = 123 // 7\nb = 123 % 7\nprint(a + b)\n")

        assert 'call {i32, i8*}* @"pyobj_floordiv"' in llvm_ir
        assert 'call {i32, i8*}* @"pyobj_mod"' in llvm_ir

    def test_if_expr_converted(self):
        """Conditional expressions must produce a phi merge."""
        llvm_ir = _convert("x = 5\ny = 1 if x else 2\nprint(y)\n")

        assert "iexpr_merge:" in llvm_ir
        assert "phi" in llvm_ir

    def test_bool_constant_and_comparison_results(self):
        """Bool constants and comparison results must use create_bool."""
        llvm_ir = _convert("x = True\ny = 3 > 2\nprint(x, y)\n")

        assert 'call {i32, i8*}* @"create_bool"' in llvm_ir

    def test_none_printing_supported(self):
        """pyobj_print must handle null pointers as None."""
        llvm_ir = _convert("def f():\n    return\n\nprint(f())\n")

        assert "print_null:" in llvm_ir
        assert 'c"None\\00"' in llvm_ir

    def test_break_and_continue_in_loops(self):
        """break/continue must branch to loop exit and increment blocks."""
        llvm_ir = _convert(
            "for i in range(5):\n"
            "    if i == 2:\n"
            "        break\n"
            "    if i == 1:\n"
            "        continue\n"
            "    print(i)\n"
        )

        assert "loop_incr:" in llvm_ir
        assert "loop_end:" in llvm_ir

    def test_aug_assign_converted(self):
        """Augmented assignment must desugar to load-op-store."""
        llvm_ir = _convert("n = 10\nn += 3\nn -= 1\nn *= 2\nprint(n)\n")

        assert 'call {i32, i8*}* @"pyobj_add"' in llvm_ir
        assert 'call {i32, i8*}* @"pyobj_sub"' in llvm_ir
        assert 'call {i32, i8*}* @"pyobj_mul"' in llvm_ir

    def test_list_literal_and_subscript(self):
        """List literals, subscript read/write, and negative index."""
        llvm_ir = _convert(
            "l = [1, 2, 3]\nprint(l[0])\nprint(l[-1])\nl[1] = 9\nprint(l)\n"
        )

        assert 'define {i32, i8*}* @"create_list"' in llvm_ir
        assert 'call {i32, i8*}* @"list_get"' in llvm_ir
        assert 'call void @"list_set"' in llvm_ir

    def test_list_append_and_len(self):
        """append method and len() builtin must emit runtime calls."""
        llvm_ir = _convert("l = [1]\nl.append(2)\nprint(len(l))\n")

        assert 'call {i32, i8*}* @"list_append"' in llvm_ir
        assert 'call {i32, i8*}* @"pyobj_len"' in llvm_ir

    def test_for_loop_over_list(self):
        """Non-range for loops must iterate lists via iter blocks."""
        llvm_ir = _convert("for e in [10, 20]:\n    print(e)\n")

        assert "iter_cond:" in llvm_ir
        assert "iter_body:" in llvm_ir
        assert 'call {i32, i8*}* @"list_get"' in llvm_ir

    def test_list_print_runtime(self):
        """pyobj_print must handle list objects."""
        llvm_ir = _convert("print([1, 2])\n")

        assert "print_list:" in llvm_ir
        assert 'c"[\\00"' in llvm_ir

    def test_list_methods(self):
        """reverse/insert/count/copy/clear runtime calls must be emitted."""
        llvm_ir = _convert(
            "l = [3, 1, 2]\nl.append(5)\nl.insert(0, 9)\nl.reverse()\n"
            "n = l.count(1)\nm = l.copy()\nl.clear()\nprint(n, m)\n"
        )

        assert 'call {i32, i8*}* @"list_insert"' in llvm_ir
        assert 'call {i32, i8*}* @"list_reverse"' in llvm_ir
        assert 'call {i32, i8*}* @"list_count"' in llvm_ir
        assert 'call {i32, i8*}* @"list_copy"' in llvm_ir
        assert 'call void @"list_clear"' in llvm_ir

    def test_list_concatenation(self):
        """list + list must take the list_concat path in pyobj_add."""
        llvm_ir = _convert("c = [1, 2] + [3]\nprint(c)\n")

        assert "list_concat:" in llvm_ir

    def test_string_methods(self):
        """upper/lower/find/rfind runtime calls must be emitted."""
        llvm_ir = _convert(
            's = "Hello"\nprint(s.upper())\nprint(s.lower())\n'
            'print(s.find("l"))\nprint(s.rfind("l"))\n'
        )

        assert 'call {i32, i8*}* @"str_upper"' in llvm_ir
        assert 'call {i32, i8*}* @"str_lower"' in llvm_ir
        assert 'call {i32, i8*}* @"str_find"' in llvm_ir
        assert 'call {i32, i8*}* @"str_rfind"' in llvm_ir

    def test_string_multiplication_and_equality(self):
        """str*int repetition and str==str memcmp path must exist."""
        llvm_ir = _convert(
            'a = "ab" * 3\nb = "a" == "a"\nc = "a" != "b"\nprint(a, b, c)\n'
        )

        assert 'call {i32, i8*}* @"str_repeat"' in llvm_ir
        assert "str_op:" in llvm_ir
        assert 'call i32 @"memcmp"' in llvm_ir

    def test_deep_equality_runtime(self):
        """list_count must use structural deep equality."""
        llvm_ir = _convert("print([1, 2].count(1))\n")

        assert 'call i1 @"pyobj_deep_eq"' in llvm_ir

    def test_not_operator(self):
        """not must call pyobj_truthy and negate into a bool."""
        llvm_ir = _convert("print(not 0)\nprint(not 1)\n")

        assert 'call i1 @"pyobj_truthy"' in llvm_ir
        assert 'call {i32, i8*}* @"create_bool"' in llvm_ir

    def test_and_or_short_circuit_chain(self):
        """N-ary and/or must chain through sc blocks with truthiness."""
        llvm_ir = _convert("y = 0 or [] or 7\nprint(y)\n")

        assert "sc_finish:" in llvm_ir
        assert "sc_next:" in llvm_ir
        assert 'call i1 @"pyobj_truthy"' in llvm_ir

    def test_truthiness_runtime(self):
        """pyobj_truthy must dispatch on int/float/str/list tags."""
        llvm_ir = _convert("if 0:\n    print(1)\nif []:\n    print(2)\n")

        assert 'define i1 @"pyobj_truthy"' in llvm_ir
        assert "truthy_list:" in llvm_ir
        assert "truthy_str:" in llvm_ir

    def test_dict_literal_subscript_len(self):
        """Dict literals, key subscript read/write, and len()."""
        llvm_ir = _convert(
            'd = {"a": 1}\nprint(d["a"])\nd["b"] = 2\nprint(len(d))\nprint(d)\n'
        )

        assert 'define {i32, i8*}* @"create_dict"' in llvm_ir
        assert 'call {i32, i8*}* @"pyobj_subscript"' in llvm_ir
        assert 'call void @"pyobj_subscript_set"' in llvm_ir
        assert "print_dict:" in llvm_ir

    def test_dict_methods(self):
        """get/setdefault/pop/clear must map to dict runtimes."""
        llvm_ir = _convert(
            'd = {"a": 1}\nprint(d.get("a"))\nprint(d.get("z", 5))\n'
            'print(d.setdefault("b", 2))\nn = d.pop("a")\nd.clear()\n'
        )

        assert 'call {i32, i8*}* @"dict_get_or"' in llvm_ir
        assert 'call {i32, i8*}* @"dict_setdefault"' in llvm_ir
        assert 'call {i32, i8*}* @"dict_pop"' in llvm_ir
        assert 'call void @"pyobj_clear"' in llvm_ir

    def test_dict_builtin_constructor(self):
        """dict(), dict({...}) and dict(k=v) must build dicts."""
        llvm_ir = _convert('a = dict()\nb = dict({"k": 1})\nc = dict(m=5)\n')

        assert 'call {i32, i8*}* @"create_dict"' in llvm_ir
        assert 'call void @"dict_update"' in llvm_ir

    def test_dunder_item_methods(self):
        """__setitem__/__getitem__/__delitem__ map to dict runtimes."""
        llvm_ir = _convert(
            'd = {}\nd.__setitem__("2", "two")\n'
            'print(d.__getitem__("2"))\nd.__delitem__("2")\n'
        )

        assert 'call void @"dict_set"' in llvm_ir
        assert 'call {i32, i8*}* @"dict_get_or"' in llvm_ir
        assert 'call {i32, i8*}* @"dict_pop"' in llvm_ir

    def test_tuple_values_share_list_runtime(self):
        """Tuple literals build sequence objects usable with len/index/loop."""
        llvm_ir = _convert(
            "t = (1, 2, 3)\nprint(len(t))\nprint(t[0])\nfor x in t:\n    print(x)\n"
        )

        assert 'call {i32, i8*}* @"create_list"' in llvm_ir
        assert "iter_cond:" in llvm_ir

    def test_sub_mul_overflow_checks(self):
        """sub/mul int paths must use with.overflow intrinsics."""
        llvm_ir = _convert("a = 5 - 3\nb = a * 4\nprint(b)\n")

        assert 'call {i64, i1} @"llvm.ssub.with.overflow.i64"' in llvm_ir
        assert 'call {i64, i1} @"llvm.smul.with.overflow.i64"' in llvm_ir
        assert "int_overflow:" in llvm_ir

    def test_division_zero_checks(self):
        """//, % and / must abort on zero divisors."""
        llvm_ir = _convert("a = 7 // 2\nb = 7 % 3\nc = 7 / 2\nprint(a, b, c)\n")

        # P2 interning: one definition, one gep reference per division
        assert llvm_ir.count("ZeroDivisionError: division by zero") == 1
        assert llvm_ir.count('str.ZeroDivisionError') >= 4

    def test_dict_hash_runtime(self):
        """Dict uses hash index table with rehash, tombstones, KeyError."""
        llvm_ir = _convert(
            'd = {"a": 1}\nd["b"] = 2\nprint(d["a"])\nn = d.pop("b")\n'
            'print(d.get("b", 5))\n'
        )

        assert 'define i64 @"pyobj_hash"' in llvm_ir
        assert 'define i64 @"dict_find_probe"' in llvm_ir
        assert 'define void @"dict_rehash"' in llvm_ir
        assert "KeyError: key not found" in llvm_ir

    def test_ann_assign_static_types(self):
        """Annotated assignments run like plain assigns in compiled code."""
        llvm_ir = _convert(
            'x: int = 5\nname: str = "Silu"\nratio: float = 2.5\n'
            "flag: bool = True\nplain: int\nprint(x, name, ratio, flag)\n"
        )

        assert 'call {i32, i8*}* @"create_float"' in llvm_ir
        assert 'call {i32, i8*}* @"create_bool"' in llvm_ir

    def test_typed_function_signature(self):
        """Parameter/return annotations compile (ignored at runtime)."""
        llvm_ir = _convert(
            "def add(a: int, b: int) -> int:\n    return a + b\n\nprint(add(2, 3))\n"
        )

        assert 'define {i32, i8*}* @"add"' in llvm_ir

    def test_loop_allocas_hoisted_to_entry_and_run_cleanly(self, tmp_path):
        """Loops with and/or, assign, tuple_assign, for/range, and for/list
        must keep every alloca in entry and run cleanly at -O0 and -O2."""
        source = (
            "xs = [1, 2]\n"
            "total = 0\n"
            "for outer in range(300000):\n"
            "    t = (outer and 1) or 2\n"
            "    a, b = t, 1\n"
            "    total = total + a + b\n"
            "    if outer < 3:\n"
            "        for j in range(2):\n"
            "            total = total + j\n"
            "        for elem in xs:\n"
            "            total = total + elem\n"
            "print(total)\n"
        )
        llvm_ir = _assert_matches_cpython(source, tmp_path)
        assert _non_entry_allocas(llvm_ir, {"main"}) == []

    def test_first_assign_in_if_else_branches_dominates_merge(self, tmp_path):
        """Variables first assigned inside if/else branches must dominate
        uses in sibling branches and after the merge at -O0 and -O2."""
        source = (
            "def pick(flag):\n"
            "    if flag:\n"
            "        res = 10\n"
            "    else:\n"
            "        res = 20\n"
            "    return res\n"
            "\n"
            "c = 1\n"
            "if c:\n"
            "    x = 100\n"
            "else:\n"
            "    x = 200\n"
            "if c == 0:\n"
            "    y = 1\n"
            "else:\n"
            "    y = 2\n"
            "print(x, y, pick(1), pick(0))\n"
        )
        llvm_ir = _assert_matches_cpython(source, tmp_path)
        assert _non_entry_allocas(llvm_ir, {"main", "pick"}) == []

    def test_function_local_shadows_main_variable(self, tmp_path):
        """A function local sharing a name with a main variable must get its
        own stack alloca rather than referencing main's SSA value."""
        source = (
            "acc = 0\n"
            "i = 99\n"
            "def f(n):\n"
            "    acc = 0\n"
            "    for i in range(n):\n"
            "        acc = acc + i\n"
            "    return acc\n"
            "\n"
            "print(f(5), acc, i)\n"
        )
        llvm_ir = _assert_matches_cpython(source, tmp_path)
        assert _non_entry_allocas(llvm_ir, {"main", "f"}) == []

    def test_if_expr_with_block_splitting_branches(self, tmp_path):
        """if_expr PHI predecessors must track the final block of each branch
        when a branch splits blocks (unary minus, and/or, nested if_expr)."""
        source = (
            "x = 5\n"
            "a = -x if x else 2\n"
            "b = 2 if x else -x\n"
            "c = -x if x == 0 else -7\n"
            "d = (x and 7) if x else (0 or 9)\n"
            "e = (1 if x else 0) if (x if x else 0) else (-x if x else 3)\n"
            "s = 0\n"
            "for i in range(6):\n"
            "    s = s + (-i if i % 2 else i)\n"
            "print(a, b, c, d, e, s)\n"
        )
        llvm_ir = _assert_matches_cpython(source, tmp_path)
        assert _non_entry_allocas(llvm_ir, {"main"}) == []

