// silu-irvm: an IR -> bytecode compiler + compact stack VM for the
// Silu int-only IR subset, following monty's bytecode conventions
// (stack-based execution, u8 opcode discriminants with operand
// suffixes, a const pool, named locals as frame slots, jump-based
// control flow).
//
// Pipeline: silu_fe emits the IR JSON on stdin -> this tool compiles it
// to a byte stream -> executes -> prints the program output. Outside
// the int subset it bails loudly (`irvm bail: ...`, exit 3, no output):
// a constant that is not an int, a node it has no opcode for, a call
// with the wrong number of arguments, a program with a main() (Silu
// would call it; this tool runs the module statements only -
// selfhost/ir_interp.si's whitelist), and at run time a name nothing
// bound, a division by zero, a negative exponent, a result past i64, a
// function that ends without a return or an empty value stack.
// The byte stream layout is fixed, so the Silu twin (selfhost/ir_vm.si)
// can produce byte-identical streams for the same IR - the two planes
// are cross-checked by tools/irvm/bytecode_diff.sh and tests/test_irvm.py.

use std::collections::HashMap;
use std::io::{self, Read, Write};

// ---------------- opcodes (monty-style: u8 discriminant + operands) ---
// operand suffixes: W = one u16 LE, K = one u8, none = pure stack op
const OP_LOAD_CONST: u8 = 0x01; // W: const pool index
const OP_LOAD_LOCAL: u8 = 0x02; // W: frame slot
const OP_STORE_LOCAL: u8 = 0x03; // W: frame slot
const OP_ADD: u8 = 0x04; // pop b, pop a -> push a+b
const OP_SUB: u8 = 0x05;
const OP_MUL: u8 = 0x06;
const OP_FLOORDIV: u8 = 0x07; // div-zero fails loudly
const OP_MOD: u8 = 0x08;
const OP_POW: u8 = 0x09; // exp by squaring; a negative exponent fails
const OP_CMP_EQ: u8 = 0x0a; // push 1/0
const OP_CMP_NE: u8 = 0x0b;
const OP_CMP_LT: u8 = 0x0c;
const OP_CMP_LE: u8 = 0x0d;
const OP_CMP_GT: u8 = 0x0e;
const OP_CMP_GE: u8 = 0x0f;
const OP_JUMP: u8 = 0x10; // W: absolute target
const OP_JUMP_IF_FALSE: u8 = 0x11; // W: target (pop cond)
const OP_CALL: u8 = 0x12; // K: argc, W: func idx (args pushed in order)
const OP_RETURN: u8 = 0x13; // pop -> frame return value
const OP_PRINT: u8 = 0x14; // K: argc - pop argc, space-join + newline
const OP_POP: u8 = 0x15; // discard
const OP_LOAD_INT0: u8 = 0x16; // push 0
const OP_LOAD_INT1: u8 = 0x17; // push 1
const OP_DUP: u8 = 0x18; // duplicate the top of the stack

// ---------------- IR JSON reader --------------------------------------
#[derive(Clone, Debug)]
enum J {
    Arr(Vec<J>),
    Str(String),
    Int(i64), // exact: an int const past 2**53 must not round
    Bool(bool),
    Null,
}

impl J {
    fn arr(&self) -> &[J] {
        match self {
            J::Arr(v) => v,
            _ => &[],
        }
    }
    fn s(&self) -> &str {
        match self {
            J::Str(s) => s,
            _ => "",
        }
    }
}

struct JsonReader<'a> {
    src: &'a [u8],
    pos: usize,
}

impl<'a> JsonReader<'a> {
    fn ws(&mut self) {
        while self.pos < self.src.len() {
            match self.src[self.pos] {
                b' ' | b'\n' | b'\t' | b'\r' => self.pos += 1,
                _ => break,
            }
        }
    }

    fn value(&mut self) -> Result<J, String> {
        self.ws();
        if self.pos >= self.src.len() {
            return Err("unexpected end of json".into());
        }
        match self.src[self.pos] {
            b'[' => self.array(),
            b'"' => Ok(J::Str(self.string()?)),
            b't' => {
                self.pos += 4;
                Ok(J::Bool(true))
            }
            b'f' => {
                self.pos += 5;
                Ok(J::Bool(false))
            }
            b'n' => {
                self.pos += 4;
                Ok(J::Null)
            }
            b'-' | b'0'..=b'9' => self.number(),
            c => Err(format!(
                "unexpected json char '{}' at {}",
                c as char, self.pos
            )),
        }
    }

    fn array(&mut self) -> Result<J, String> {
        self.pos += 1;
        let mut items = Vec::new();
        loop {
            self.ws();
            if self.pos >= self.src.len() {
                return Err("unterminated json array".into());
            }
            if self.src[self.pos] == b']' {
                self.pos += 1;
                return Ok(J::Arr(items));
            }
            items.push(self.value()?);
            self.ws();
            if self.pos < self.src.len() && self.src[self.pos] == b',' {
                self.pos += 1;
            }
        }
    }

    fn string(&mut self) -> Result<String, String> {
        self.pos += 1;
        let start = self.pos;
        while self.pos < self.src.len() {
            match self.src[self.pos] {
                b'"' => {
                    let out =
                        String::from_utf8_lossy(&self.src[start..self.pos]).into_owned();
                    self.pos += 1;
                    return Ok(out);
                }
                b'\\' => self.pos += 2,
                _ => self.pos += 1,
            }
        }
        Err("unterminated json string".into())
    }

    fn number(&mut self) -> Result<J, String> {
        let start = self.pos;
        let mut isf = false;
        if self.src[self.pos] == b'-' {
            self.pos += 1;
        }
        while self.pos < self.src.len() {
            match self.src[self.pos] {
                b'0'..=b'9' => self.pos += 1,
                b'.' | b'e' | b'E' => {
                    isf = true;
                    self.pos += 1;
                }
                b'+' | b'-' => {
                    let prev = self.src[self.pos - 1];
                    if prev == b'e' || prev == b'E' {
                        self.pos += 1;
                    } else {
                        break;
                    }
                }
                _ => break,
            }
        }
        if self.pos == start || (self.pos == start + 1 && self.src[start] == b'-') {
            return Err(format!("bad json number at {}", start));
        }
        let text = std::str::from_utf8(&self.src[start..self.pos]).unwrap();
        if isf {
            return Err(format!(
                "a float constant ({}) - this plane runs the int subset",
                text
            ));
        }
        text.parse::<i64>()
            .map(J::Int)
            .map_err(|_| format!("an integer constant out of range ({})", text))
    }
}

// ---------------- bytecode builder with label patching ----------------
struct CodeBuilder {
    bytes: Vec<u8>,
    patches: Vec<(usize, usize)>,
    labels: HashMap<usize, usize>,
}

impl CodeBuilder {
    fn here(&self) -> usize {
        self.bytes.len()
    }
    fn label(&mut self, id: usize) {
        self.labels.insert(id, self.bytes.len());
        self.patch();
    }
    fn op(&mut self, op: u8) {
        self.bytes.push(op);
    }
    fn op_w(&mut self, op: u8, w: u16) {
        self.bytes.push(op);
        self.bytes.extend_from_slice(&w.to_le_bytes());
    }
    fn op_kw(&mut self, op: u8, k: u8, w: u16) {
        self.bytes.push(op);
        self.bytes.push(k);
        self.bytes.extend_from_slice(&w.to_le_bytes());
    }
    fn op_k(&mut self, op: u8, k: u8) {
        self.bytes.push(op);
        self.bytes.push(k);
    }
    fn jump(&mut self, op: u8, label: usize) {
        self.bytes.push(op);
        self.patches.push((self.bytes.len(), label));
        self.bytes.extend_from_slice(&[0, 0]);
    }
    // raw jump: the operand position is returned for DIRECT patching
    // (break/continue know their exact targets at loop tail time)
    fn jump_raw(&mut self, op: u8) -> usize {
        self.bytes.push(op);
        let pos = self.bytes.len();
        self.bytes.extend_from_slice(&[0, 0]);
        pos
    }
    fn patch_at(&mut self, pos: usize, target: usize) {
        let t = target as u16;
        self.bytes[pos] = (t & 0xff) as u8;
        self.bytes[pos + 1] = (t >> 8) as u8;
    }
    fn patch(&mut self) {
        let pending = std::mem::take(&mut self.patches);
        for (pos, label) in pending {
            match self.labels.get(&label) {
                Some(&target) => self.patch_at(pos, target),
                None => self.patches.push((pos, label)),
            }
        }
    }
}

// CPython's words (the two division opcodes share it)
const ZERO_DIVISION: &str = "ZeroDivisionError: integer division or modulo by zero";

// ---------------- program model --------------------------------------
#[derive(Clone)]
struct FuncMeta {
    name: String,
    params: Vec<String>, // the parameter names, in order
    nslots: usize,
    start: usize,
    len: usize,
    slot_names: Vec<String>, // frame slot -> the name it holds
}

struct Program {
    consts: Vec<i64>,
    funcs: Vec<FuncMeta>,
    code: Vec<u8>,
    module_slots: usize,
    module_len: usize,
    module_names: Vec<String>,
}

// CPython's words for a call with the wrong number of arguments
fn arity_text(name: &str, params: &[String], got: usize) -> String {
    let want = params.len();
    if got > want {
        let noun = if want == 1 { "argument" } else { "arguments" };
        return format!(
            "{name}() takes {want} positional {noun} but {got} were given"
        );
    }
    let plural = if want - got == 1 { "" } else { "s" };
    let mut listed = String::new();
    for (i, param) in params[got..].iter().enumerate() {
        if i > 0 {
            listed.push_str(if i + 1 == params.len() - got {
                " and "
            } else {
                ", "
            });
        }
        listed.push_str(&format!("'{param}'"));
    }
    format!(
        "{name}() missing {} required positional argument{plural}: {listed}",
        want - got
    )
}

// the names of a body's slots, by slot number (a load of a slot nothing
// stored names the variable)
fn slot_names(locals: &HashMap<String, usize>) -> Vec<String> {
    let mut names = vec![String::new(); locals.len()];
    for (name, slot) in locals {
        names[*slot] = name.clone();
    }
    names
}

// Python's `//` and `%`: the quotient rounds toward negative infinity
// and the remainder takes the divisor's sign (Rust's cut toward zero:
// -7 / 3 was -2 and -7 % 3 was -1, where CPython says -3 and 2)
fn floor_div(a: i64, b: i64) -> Option<i64> {
    let quotient = a.checked_div(b)?;
    if a % b != 0 && (a < 0) != (b < 0) {
        return Some(quotient - 1);
    }
    Some(quotient)
}

fn floor_mod(a: i64, b: i64) -> Option<i64> {
    let remainder = a.checked_rem(b)?;
    if remainder != 0 && (remainder < 0) != (b < 0) {
        return Some(remainder + b);
    }
    Some(remainder)
}

// ---------------- IR -> bytecode compiler ----------------------------
struct Compiler {
    consts: Vec<i64>,
    const_map: HashMap<i64, u16>,
    func_idx: HashMap<String, usize>,
    funcs: Vec<FuncMeta>,
    code: CodeBuilder,
    locals: HashMap<String, usize>,
    nlocals: usize,
    breaks: Vec<Vec<usize>>,
    continues: Vec<Vec<usize>>,
    next_label: usize,
    error: Option<String>,
}

impl Compiler {
    fn new() -> Self {
        Compiler {
            consts: Vec::new(),
            const_map: HashMap::new(),
            func_idx: HashMap::new(),
            funcs: Vec::new(),
            code: CodeBuilder {
                bytes: Vec::new(),
                patches: Vec::new(),
                labels: HashMap::new(),
            },
            locals: HashMap::new(),
            nlocals: 0,
            breaks: Vec::new(),
            continues: Vec::new(),
            next_label: 0,
            error: None,
        }
    }

    fn bail(&mut self, msg: String) {
        if self.error.is_none() {
            self.error = Some(msg);
        }
    }

    fn label(&mut self) -> usize {
        self.next_label += 1;
        self.next_label
    }

    fn const_idx(&mut self, v: i64) -> u16 {
        if let Some(i) = self.const_map.get(&v) {
            return *i;
        }
        let idx = self.consts.len() as u16;
        self.consts.push(v);
        self.const_map.insert(v, idx);
        idx
    }

    fn slot(&mut self, name: &str) -> usize {
        if let Some(i) = self.locals.get(name) {
            return *i;
        }
        let i = self.nlocals;
        self.nlocals += 1;
        self.locals.insert(name.to_string(), i);
        i
    }

    // pass A: function names first (forward calls), program order
    fn collect_funcs(&mut self, stmts: &J) {
        for st in stmts.arr() {
            let items = st.arr();
            match items.first().map(|j| j.s()) {
                Some("func_def") => {
                    let name = items[1].s().to_string();
                    if !self.func_idx.contains_key(&name) {
                        self.func_idx.insert(name, self.funcs.len());
                        self.funcs.push(FuncMeta {
                            name: items[1].s().to_string(),
                            params: items[2]
                                .arr()
                                .iter()
                                .map(|p| p.s().to_string())
                                .collect(),
                            nslots: 0,
                            start: 0,
                            len: 0,
                            slot_names: Vec::new(),
                        });
                    }
                    self.collect_funcs(&items[3]);
                }
                Some("if") => {
                    self.collect_funcs(&items[2]);
                    self.collect_funcs(&items[3]);
                }
                Some("while") => self.collect_funcs(&items[2]),
                _ => {}
            }
        }
    }

    // expressions: push exactly one value; Err means the error is
    // already recorded
    fn emit_expr(&mut self, node: &J) -> Result<(), ()> {
        let items = node.arr();
        let t = items.first().map(|j| j.s()).unwrap_or("");
        match t {
            "const" => {
                let v = match &items[1] {
                    J::Int(v) => *v,
                    J::Bool(b) => *b as i64,
                    other => {
                        self.bail(format!(
                            "a constant outside the int subset: {:?}",
                            other
                        ));
                        return Err(());
                    }
                };
                match v {
                    0 => self.code.op(OP_LOAD_INT0),
                    1 => self.code.op(OP_LOAD_INT1),
                    _ => {
                        let ci = self.const_idx(v);
                        self.code.op_w(OP_LOAD_CONST, ci);
                    }
                }
                Ok(())
            }
            "name" => {
                let name = items[1].s().to_string();
                match self.locals.get(&name) {
                    Some(&slot) => {
                        self.code.op_w(OP_LOAD_LOCAL, slot as u16);
                        Ok(())
                    }
                    None => {
                        self.bail(format!("unknown variable '{}'", name));
                        Err(())
                    }
                }
            }
            "-" if items.len() == 2 => {
                // unary minus: the FE emits ["-", x] for -x; emit 0 - x
                self.code.op(OP_LOAD_INT0);
                self.emit_expr(&items[1])?;
                self.code.op(OP_SUB);
                Ok(())
            }
            "+" | "-" | "*" | "//" | "%" | "**" | "<" | "<=" | ">" | ">="
            | "==" | "!=" => {
                self.emit_expr(&items[1])?;
                self.emit_expr(&items[2])?;
                let op = match t {
                    "+" => OP_ADD,
                    "-" => OP_SUB,
                    "*" => OP_MUL,
                    "//" => OP_FLOORDIV,
                    "%" => OP_MOD,
                    "**" => OP_POW,
                    "==" => OP_CMP_EQ,
                    "!=" => OP_CMP_NE,
                    "<" => OP_CMP_LT,
                    "<=" => OP_CMP_LE,
                    ">" => OP_CMP_GT,
                    _ => OP_CMP_GE,
                };
                self.code.op(op);
                Ok(())
            }
            "and" | "or" => {
                // flat operand lists. The chain answers the operand
                // CPython's does: the first false one of an `and`, the
                // first true one of an `or`, else the last. The operand
                // stays on the stack under its test - OP_DUP hands
                // OP_JUMP_IF_FALSE (which pops) the copy - and one that
                // lets the chain go on is popped. (The operand used to
                // be popped by the test and again after it: the pop
                // below the operand took the neighbour off the stack -
                // `print(1, 0 or 2)` bailed "stack underflow at print" -
                // and a statement of its own answered 0/1, not the
                // operand: `x = 1 and 2` gave 1.)
                let end = self.label();
                let n = items.len();
                if n < 2 {
                    self.bail(format!("'{}' without operands", t));
                    return Err(());
                }
                for operand in &items[1..n - 1] {
                    self.emit_expr(operand)?;
                    let next = self.label();
                    self.code.op(OP_DUP);
                    if t == "and" {
                        self.code.jump(OP_JUMP_IF_FALSE, end);
                    } else {
                        self.code.jump(OP_JUMP_IF_FALSE, next);
                        self.code.jump(OP_JUMP, end);
                        self.code.label(next);
                    }
                    self.code.op(OP_POP);
                }
                self.emit_expr(&items[n - 1])?;
                self.code.label(end);
                Ok(())
            }
            "not" => {
                self.emit_expr(&items[1])?;
                let zero = self.label();
                let end = self.label();
                self.code.op(OP_DUP);
                self.code.jump(OP_JUMP_IF_FALSE, zero);
                self.code.op(OP_POP);
                self.code.op(OP_LOAD_INT0);
                self.code.jump(OP_JUMP, end);
                self.code.label(zero);
                self.code.op(OP_POP);
                self.code.op(OP_LOAD_INT1);
                self.code.label(end);
                Ok(())
            }
            "call" => {
                let callee = &items[1];
                if callee.arr().first().map(|j| j.s()) != Some("name") {
                    self.bail("call with non-name callee".into());
                    return Err(());
                }
                let name = callee.arr()[1].s().to_string();
                // print is a builtin call in the IR: emit every arg,
                // then OP_PRINT with the arg count (the VM renders
                // space-joined values + newline). Checked BEFORE the
                // user function lookup - print is not in func_idx.
                if name == "print" {
                    let args = &items[2];
                    if args.arr().len() > 255 {
                        self.bail("print with more than 255 args".into());
                        return Err(());
                    }
                    for a in args.arr() {
                        self.emit_expr(a)?;
                    }
                    self.code.op_k(OP_PRINT, args.arr().len() as u8);
                    return Ok(());
                }
                let idx = match self.func_idx.get(&name) {
                    Some(i) => *i,
                    None => {
                        self.bail(format!(
                            "call to unsupported builtin '{}'",
                            name
                        ));
                        return Err(());
                    }
                };
                let args = &items[2];
                if args.arr().len() > 255 {
                    self.bail("call with more than 255 args".into());
                    return Err(());
                }
                // the count is known here: too many arguments used to be
                // dropped, too few read as 0
                let params = &self.funcs[idx].params;
                if args.arr().len() != params.len() {
                    self.bail(arity_text(&name, params, args.arr().len()));
                    return Err(());
                }
                for a in args.arr() {
                    self.emit_expr(a)?;
                }
                self.code
                    .op_kw(OP_CALL, args.arr().len() as u8, idx as u16);
                Ok(())
            }
            other => {
                self.bail(format!("unsupported expression '{}'", other));
                Err(())
            }
        }
    }

    // statements: Err means the error is already recorded
    fn emit_stmt(&mut self, stmt: &J) -> Result<(), ()> {
        let items = stmt.arr();
        let t = items.first().map(|j| j.s()).unwrap_or("");
        match t {
            "line" => Ok(()),
            "assign" | "ann_assign" => {
                self.emit_expr(&items[2])?;
                let slot = self.slot(items[1].s());
                self.code.op_w(OP_STORE_LOCAL, slot as u16);
                Ok(())
            }
            "aug_assign" => {
                let name = items[1].arr()[1].s().to_string();
                let op_str = items[2].s().to_string();
                match self.locals.get(&name) {
                    Some(&slot) => {
                        self.code.op_w(OP_LOAD_LOCAL, slot as u16);
                        self.emit_expr(&items[3])?;
                        let op = match op_str.as_str() {
                            "+=" => OP_ADD,
                            "-=" => OP_SUB,
                            "*=" => OP_MUL,
                            "//=" => OP_FLOORDIV,
                            "%=" => OP_MOD,
                            "**=" => OP_POW,
                            other => {
                                self.bail(format!(
                                    "unsupported aug op '{}'",
                                    other
                                ));
                                return Err(());
                            }
                        };
                        self.code.op(op);
                        self.code.op_w(OP_STORE_LOCAL, slot as u16);
                        Ok(())
                    }
                    None => {
                        self.bail(format!(
                            "aug_assign on unknown variable '{}'",
                            name
                        ));
                        Err(())
                    }
                }
            }
            "print" => {
                self.emit_expr(&items[1])?;
                self.code.op_k(OP_PRINT, 1);
                Ok(())
            }
            "call" => {
                self.emit_expr(stmt)?;
                // a user function's answer is dropped; print leaves
                // nothing (OP_PRINT takes its args). The pop used to
                // follow a print too and took one value off an empty
                // stack - swallowed by the silent pop
                if !is_print_call(items) {
                    self.code.op(OP_POP);
                }
                Ok(())
            }
            "func_def" => Ok(()), // compiled separately in pass B
            "return" => {
                self.emit_expr(&items[1])?;
                self.code.op(OP_RETURN);
                Ok(())
            }
            "break" => {
                match self.breaks.last_mut() {
                    Some(list) => {
                        let pos = self.code.jump_raw(OP_JUMP);
                        list.push(pos);
                        Ok(())
                    }
                    None => {
                        self.bail("break outside a loop".into());
                        Err(())
                    }
                }
            }
            "continue" => {
                match self.continues.last_mut() {
                    Some(list) => {
                        let pos = self.code.jump_raw(OP_JUMP);
                        list.push(pos);
                        Ok(())
                    }
                    None => {
                        self.bail("continue outside a loop".into());
                        Err(())
                    }
                }
            }
            "if" => {
                self.emit_expr(&items[1])?;
                let else_l = self.label();
                let end_l = self.label();
                self.code.jump(OP_JUMP_IF_FALSE, else_l);
                self.emit_block(&items[2])?;
                self.code.jump(OP_JUMP, end_l);
                self.code.label(else_l);
                self.emit_block(&items[3])?;
                self.code.label(end_l);
                Ok(())
            }
            "while" => {
                let top = self.label();
                let end = self.label();
                self.code.label(top);
                self.emit_expr(&items[1])?;
                self.code.jump(OP_JUMP_IF_FALSE, end);
                self.breaks.push(Vec::new());
                self.continues.push(Vec::new());
                self.emit_block(&items[2])?;
                // continue sites jump back to the condition
                let top_off = self.code.labels[&top];
                let conts = self.continues.pop().unwrap();
                for pos in conts {
                    self.code.patch_at(pos, top_off);
                }
                self.code.jump(OP_JUMP, top);
                self.code.label(end);
                // break sites jump past the whole loop
                let end_off = self.code.labels[&end];
                let brs = self.breaks.pop().unwrap();
                for pos in brs {
                    self.code.patch_at(pos, end_off);
                }
                Ok(())
            }
            other => {
                self.bail(format!("unsupported statement '{}'", other));
                Err(())
            }
        }
    }

    fn emit_block(&mut self, stmts: &J) -> Result<(), ()> {
        for st in stmts.arr() {
            self.emit_stmt(st)?;
        }
        Ok(())
    }
}

// [call, [name, print], args]: print is the builtin, not a user
// function of that name
fn is_print_call(items: &[J]) -> bool {
    let callee = items[1].arr();
    callee.len() == 2 && callee[0].s() == "name" && callee[1].s() == "print"
}

// ---------------- VM --------------------------------------------------
struct Frame {
    pc: usize,
    end: usize,
    base: usize,  // value-stack depth at entry
    sbase: usize, // this frame's base in the shared slot area
    func: usize,  // index into prog.funcs; usize::MAX for the module
}

struct Vm<'p> {
    prog: &'p Program,
    stack: Vec<i64>,
    // flat slot area shared by all frames (the Silu twin's SLOTAREA):
    // a call appends its zeroed slots instead of heap-allocating a
    // per-frame Vec - fib(28) went from 630k allocations to amortized
    // appends, ~6x on the recursive benchmark
    slotarea: Vec<i64>,
    // per slot: did a store put it there? A load of a slot nothing
    // stored is a name nothing bound (it used to read the zero the
    // area was filled with)
    slotbound: Vec<bool>,
    frames: Vec<Frame>,
    out: String,
}

// an empty value stack is a compiler bug or a corrupt stream: loud,
// never a silent 0 (the VM used to answer 0 on every pop)
fn pop(stack: &mut Vec<i64>, at: &str) -> Result<i64, String> {
    stack
        .pop()
        .ok_or_else(|| format!("stack underflow at {}", at))
}

impl<'p> Vm<'p> {
    fn run(&mut self) -> Result<(), String> {
        let mslots = self.prog.module_slots.max(1);
        self.slotarea.resize(mslots, 0);
        self.slotbound.resize(mslots, false);
        self.frames.push(Frame {
            pc: 0,
            end: self.prog.module_len,
            base: 0,
            sbase: 0,
            func: usize::MAX,
        });
        // env lookups are expensive; hoist the trace flag out of the
        // dispatch loop (checking per instruction cost ~as much as the
        // VM itself)
        let trace = std::env::var("IRVM_TRACE").is_ok();
        loop {
            if self.frames.is_empty() {
                return Ok(());
            }
            let frame = self.frames.last().unwrap();
            if frame.pc >= frame.end {
                if frame.func != usize::MAX {
                    // a function that reaches its end answered nothing
                    // (CPython's None) - loud, never the old implicit 0
                    return Err(format!(
                        "function '{}' ended without a return",
                        self.prog.funcs[frame.func].name
                    ));
                }
                // the module's last statement ran
                return Ok(());
            }
            let code = &self.prog.code;
            let (fpc, fbase, fend, fsb, fdepth, op, stack_dbg) = if trace {
                let f = self.frames.last().unwrap();
                (
                    f.pc,
                    f.base,
                    f.end,
                    f.sbase,
                    self.frames.len(),
                    code[f.pc],
                    Some(self.stack.clone()),
                )
            } else {
                let f = self.frames.last().unwrap();
                (f.pc, f.base, f.end, f.sbase, self.frames.len(), code[f.pc], None)
            };
            if let Some(st) = stack_dbg {
                eprintln!(
                    "pc={} base={} end={} stack={:?} slots={:?} frames={}",
                    fpc,
                    fbase,
                    fend,
                    st,
                    &self.slotarea[fsb..],
                    fdepth
                );
            }
            let frame = self.frames.last_mut().unwrap();
            frame.pc = fpc + 1;
            match op {
                OP_LOAD_CONST => {
                    let idx = read_w(code, &mut frame.pc) as usize;
                    let v = *self.prog.consts.get(idx).ok_or_else(|| {
                        format!("const {} is outside the const pool", idx)
                    })?;
                    self.stack.push(v);
                }
                OP_LOAD_LOCAL => {
                    let slot = read_w(code, &mut frame.pc) as usize;
                    let si = frame.sbase + slot;
                    if !*self
                        .slotbound
                        .get(si)
                        .ok_or_else(|| format!("slot {} is outside the frame", slot))?
                    {
                        let names = if frame.func == usize::MAX {
                            &self.prog.module_names
                        } else {
                            &self.prog.funcs[frame.func].slot_names
                        };
                        return Err(format!(
                            "NameError: name '{}' is not defined",
                            names.get(slot).map(String::as_str).unwrap_or("?")
                        ));
                    }
                    let v = self.slotarea[si];
                    self.stack.push(v);
                }
                OP_STORE_LOCAL => {
                    let slot = read_w(code, &mut frame.pc) as usize;
                    let v = pop(&mut self.stack, "store")?;
                    let si = frame.sbase + slot;
                    if si < self.slotarea.len() {
                        self.slotarea[si] = v;
                        self.slotbound[si] = true;
                    }
                }
                OP_ADD | OP_SUB | OP_MUL | OP_FLOORDIV | OP_MOD | OP_POW => {
                    let b = pop(&mut self.stack, "arithmetic")?;
                    let a = pop(&mut self.stack, "arithmetic")?;
                    // the words of the native planes' runtimes; a result
                    // past i64 used to wrap silently
                    let overflow = match op {
                        OP_ADD => "integer overflow in add",
                        OP_SUB => "integer overflow in sub",
                        OP_MUL => "integer overflow in mul",
                        OP_FLOORDIV => "integer overflow in floordiv",
                        OP_POW => "integer exponentiation overflow",
                        _ => "modulo by zero",
                    };
                    let v = match op {
                        OP_ADD => a.checked_add(b),
                        OP_SUB => a.checked_sub(b),
                        OP_MUL => a.checked_mul(b),
                        OP_FLOORDIV => {
                            if b == 0 {
                                return Err(ZERO_DIVISION.into());
                            }
                            floor_div(a, b)
                        }
                        OP_MOD => {
                            if b == 0 {
                                return Err(ZERO_DIVISION.into());
                            }
                            floor_mod(a, b)
                        }
                        _ => {
                            // a negative exponent leaves the int subset
                            // (CPython answers a float; the native planes
                            // raise) - loud, never the old silent 0
                            if b < 0 {
                                return Err(
                                    "TypeError: int pow with negative exponent".into()
                                );
                            }
                            ipow(a, b)
                        }
                    }
                    .ok_or_else(|| format!("OverflowError: {}", overflow))?;
                    self.stack.push(v);
                }
                OP_CMP_EQ | OP_CMP_NE | OP_CMP_LT | OP_CMP_LE | OP_CMP_GT
                | OP_CMP_GE => {
                    let b = pop(&mut self.stack, "compare")?;
                    let a = pop(&mut self.stack, "compare")?;
                    let v = match op {
                        OP_CMP_EQ => a == b,
                        OP_CMP_NE => a != b,
                        OP_CMP_LT => a < b,
                        OP_CMP_LE => a <= b,
                        OP_CMP_GT => a > b,
                        _ => a >= b,
                    };
                    self.stack.push(if v { 1 } else { 0 });
                }
                OP_JUMP => {
                    let target = read_w(code, &mut frame.pc) as usize;
                    frame.pc = target;
                }
                OP_JUMP_IF_FALSE => {
                    let target = read_w(code, &mut frame.pc) as usize;
                    let v = pop(&mut self.stack, "jump")?;
                    if v == 0 {
                        frame.pc = target;
                    }
                }
                OP_CALL => {
                    let argc = code[frame.pc] as usize;
                    frame.pc += 1;
                    let fidx = read_w(code, &mut frame.pc) as usize;
                    let (start, end, nslots) = match self.prog.funcs.get(fidx) {
                        Some(m) => (m.start, m.start + m.len, m.nslots),
                        None => return Err("call to unknown function".into()),
                    };
                    if self.stack.len() < argc {
                        return Err("stack underflow at call".into());
                    }
                    let arg_start = self.stack.len() - argc;
                    let sb = self.slotarea.len();
                    let nslots = nslots.max(argc);
                    self.slotarea.resize(sb + nslots, 0);
                    self.slotbound.resize(sb + nslots, false);
                    for (i, a) in self.stack[arg_start..].iter().enumerate() {
                        self.slotarea[sb + i] = *a;
                        self.slotbound[sb + i] = true;
                    }
                    self.stack.truncate(arg_start);
                    self.frames.push(Frame {
                        pc: start,
                        end,
                        base: self.stack.len(),
                        sbase: sb,
                        func: fidx,
                    });
                }
                OP_RETURN => {
                    let ret = pop(&mut self.stack, "return")?;
                    // restore the stack to the depth AT THE CALL: the
                    // returning frame's own base (= the caller's depth
                    // after the args were moved into the frame slots).
                    // Using the CALLER's base here (frames.last() after
                    // the pop) wipes the caller's pending values - e.g.
                    // fib(n-1)'s result waiting for the ADD in
                    // fib(n-1) + fib(n-2) - and every fib(n) silently
                    // became fib(n-2).
                    let base = frame.base;
                    // and give the frame's slots back (they used to stay:
                    // the area grew by one frame per call)
                    let sbase = frame.sbase;
                    self.slotarea.truncate(sbase);
                    self.slotbound.truncate(sbase);
                    self.frames.pop();
                    if self.frames.is_empty() {
                        return Ok(());
                    }
                    self.stack.truncate(base);
                    self.stack.push(ret);
                }
                OP_PRINT => {
                    let argc = code[frame.pc] as usize;
                    frame.pc += 1;
                    if self.stack.len() < argc {
                        return Err("stack underflow at print".into());
                    }
                    let start = self.stack.len() - argc;
                    for (i, v) in self.stack[start..].iter().enumerate() {
                        if i > 0 {
                            self.out.push(' ');
                        }
                        self.out.push_str(&v.to_string());
                    }
                    self.out.push('\n');
                    self.stack.truncate(start);
                }
                OP_POP => {
                    pop(&mut self.stack, "pop")?;
                }
                OP_LOAD_INT0 => self.stack.push(0),
                OP_LOAD_INT1 => self.stack.push(1),
                OP_DUP => {
                    let v = *self
                        .stack
                        .last()
                        .ok_or_else(|| "stack underflow at dup".to_string())?;
                    self.stack.push(v);
                }
                _ => return Err(format!("unknown opcode {:#x}", op)),
            }
        }
    }
}

fn read_w(code: &[u8], pc: &mut usize) -> u16 {
    let lo = code[*pc] as u16;
    let hi = code[*pc + 1] as u16;
    *pc += 2;
    lo | (hi << 8)
}

// exponentiation by squaring; None when a product passes i64
fn ipow(mut base: i64, mut e: i64) -> Option<i64> {
    let mut r: i64 = 1;
    while e > 0 {
        if e % 2 == 1 {
            r = r.checked_mul(base)?;
        }
        e /= 2;
        if e > 0 {
            base = base.checked_mul(base)?;
        }
    }
    Some(r)
}

// ---------------- program assembly ------------------------------------
// layout: [module code][function bodies in program order]. The module
// frame's slots hold module-level names; each function body gets a
// fresh locals map with params at slots 0..argc (the Call op fills
// them from the value stack).
fn assemble(comp: &mut Compiler, module_stmts: &J) -> Result<Program, String> {
    // Silu calls main() after the module code and makes its answer the
    // exit code; this tool runs the module statements only. A main()
    // here would be compiled and never called - its output silently
    // missing (selfhost/ir_interp.si refuses the same program)
    if find_func_defs(module_stmts).iter().any(|d| d.0 == "main") {
        return Err(
            "the entry main() is outside this plane's subset: it runs the module statements only, never main()"
                .into(),
        );
    }
    comp.collect_funcs(module_stmts);
    let module_len;
    let module_slots;
    if comp.emit_block(module_stmts).is_err() {
        return Err(comp.error.clone().unwrap_or_else(|| "compile error".into()));
    }
    comp.code.patch();
    module_len = comp.code.here();
    module_slots = comp.nlocals.max(1);
    let module_names = slot_names(&comp.locals);

    // function bodies: fresh locals per body, params at slots 0..argc
    // (comp.funcs stays in place: a body's calls look their callees up
    // there - with the list taken out, a recursive call indexed an
    // empty one)
    let defs = find_func_defs(module_stmts);
    for idx in 0..comp.funcs.len() {
        comp.locals.clear();
        comp.nlocals = 0;
        let def = match defs.iter().find(|d| d.0 == comp.funcs[idx].name) {
            Some(d) => d,
            None => continue,
        };
        for p in def.1.arr() {
            comp.slot(p.s());
        }
        comp.funcs[idx].start = comp.code.here();
        if comp.emit_block(&def.2).is_err() {
            return Err(comp.error.clone().unwrap_or_else(|| "compile error".into()));
        }
        comp.code.patch();
        let here = comp.code.here();
        let f = &mut comp.funcs[idx];
        f.len = here - f.start;
        f.nslots = comp.nlocals.max(f.params.len());
        f.slot_names = slot_names(&comp.locals);
    }
    Ok(Program {
        consts: comp.consts.clone(),
        funcs: comp.funcs.clone(),
        code: comp.code.bytes.clone(),
        module_slots,
        module_len,
        module_names,
    })
}

// (name, params J, body J) for every func_def in program order
fn find_func_defs(stmts: &J) -> Vec<(String, J, J)> {
    let mut out = Vec::new();
    for st in stmts.arr() {
        let items = st.arr();
        match items.first().map(|j| j.s()) {
            Some("func_def") => {
                out.push((
                    items[1].s().to_string(),
                    items[2].clone(),
                    items[3].clone(),
                ));
                out.extend(find_func_defs(&items[3]));
            }
            Some("if") => {
                out.extend(find_func_defs(&items[2]));
                out.extend(find_func_defs(&items[3]));
            }
            Some("while") => out.extend(find_func_defs(&items[2])),
            _ => {}
        }
    }
    out
}

// ---------------- main ------------------------------------------------
fn main() {
    let mut input = Vec::new();
    if io::stdin().read_to_end(&mut input).is_err() {
        eprintln!("irvm bail: cannot read stdin");
        std::process::exit(3);
    }
    let mut reader = JsonReader { src: &input, pos: 0 };
    let root = match reader.value() {
        Ok(r) => r,
        Err(e) => {
            eprintln!("irvm bail: {}", e);
            std::process::exit(3);
        }
    };
    if root.arr().first().map(|j| j.s()) != Some("module") {
        eprintln!("irvm bail: not an IR module");
        std::process::exit(3);
    }
    let body = root.arr()[1].clone();
    let mut comp = Compiler::new();
    let prog = match assemble(&mut comp, &body) {
        Ok(p) => p,
        Err(e) => {
            eprintln!("irvm bail: {}", e);
            std::process::exit(3);
        }
    };
    // --dump-bytecode: emit the compiled byte stream as hex (one line)
    // and exit - the cross-plane check (tools/irvm/bytecode_diff.sh)
    // diffs this against the Silu twin's stream for the same IR
    if std::env::var("IRVM_DUMP").is_ok() {
        for b in &prog.code {
            print!("{:02x}", b);
        }
        println!();
        return;
    }
    let mut vm = Vm {
        prog: &prog,
        stack: Vec::new(),
        slotarea: Vec::new(),
        slotbound: Vec::new(),
        frames: Vec::new(),
        out: String::new(),
    };
    match vm.run() {
        Ok(()) => {
            io::stdout().write_all(vm.out.as_bytes()).ok();
        }
        Err(e) => {
            // partial output is discarded - loud failure only
            eprintln!("irvm bail: {}", e);
            std::process::exit(3);
        }
    }
}
