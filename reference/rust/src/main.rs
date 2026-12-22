// silu-fe: an independent Rust implementation of the Silu front end,
// pinned to silu 1.16.2 (commit 87df40f) behavior. Reads a .si path,
// emits the tuple-IR as JSON on stdout - the differential harness
// compares it (canonically) against the self-hosted silu_fe.
//
// This is a deliberate TRANSLITERATION of selfhost/silu_fe.si: the
// shape mirrors the spec function-for-function so divergences are
// localized. Dynamic IR trees map onto a JSON-value enum.

use std::env;
use std::fs;
use std::io::Write;
use std::path::Path;
use std::rc::Rc;
use std::cell::RefCell;

// ---------- the IR value (Python dynamic tree mirror) ----------

#[derive(Clone, Debug, PartialEq)]
pub enum Val {
    Null,
    Bool(bool),
    Int(i64),
    Float(f64),
    Str(String),
    // a list shares its items: a clone copies the pointer. The passes
    // over the tree read children through copies (get, body_list); with
    // a Vec here each read copied the whole subtree below it - time and
    // memory quadratic in the nesting depth (20 GB, then killed by the
    // system, at 10,000 elif arms). Changing a list that is wrapped
    // already goes through Rc::make_mut (a copy when it is shared)
    List(Rc<Vec<Val>>),
}

impl Val {
    fn s(x: &str) -> Val { Val::Str(x.to_string()) }
    fn i(x: i64) -> Val { Val::Int(x) }
    fn f(x: f64) -> Val { Val::Float(x) }
    fn node(head: &str, rest: Vec<Val>) -> Val {
        let mut v = Vec::with_capacity(rest.len() + 1);
        v.push(Val::s(head));
        v.extend(rest);
        lst(v)
    }
    fn is_node(&self) -> bool {
        match self {
            Val::List(v) => !v.is_empty() && matches!(v[0], Val::Str(_)),
            _ => false,
        }
    }
    fn is_scalar(&self) -> bool { !matches!(self, Val::List(_)) }
    fn head(&self) -> &str {
        match self {
            Val::List(v) => match &v[0] { Val::Str(s) => s, _ => "" },
            _ => "",
        }
    }
    fn len(&self) -> usize {
        match self { Val::List(v) => v.len(), _ => 0 }
    }
    fn get(&self, k: usize) -> Val {
        match self { Val::List(v) => v.get(k).cloned().unwrap_or(Val::Null), _ => Val::Null }
    }
    fn as_str(&self) -> String {
        match self { Val::Str(s) => s.clone(), _ => String::new() }
    }
    fn str_or(&self) -> Option<String> {
        match self { Val::Str(s) => Some(s.clone()), _ => None }
    }
}

fn lst(v: Vec<Val>) -> Val { Val::List(Rc::new(v)) }
fn n0(head: &str) -> Val { Val::node(head, vec![]) }
fn ns2(a: &str, b: Val) -> Val { Val::node(a, vec![b]) }
fn ns3(a: &str, b: Val, c: Val) -> Val { Val::node(a, vec![b, c]) }

// ---------- lexer ----------

#[derive(Clone, Copy, PartialEq, Debug)]
enum TokKind { Name, Num, Str, Op, Kw, Nl, End, FStr, Bytes, RawStr, RawFStr, RawBytes }

#[derive(Clone, Debug)]
struct Token { kind: TokKind, text: String, line: i64, col: i64 }

const KW: &[&str] = &[
    "def", "class", "if", "elif", "else", "while", "for", "in",
    "not", "and", "or", "return", "break", "continue", "pass",
    "import", "from", "raise", "is", "None", "True", "False",
    "lambda", "del", "assert", "with", "as", "try", "except",
    "finally", "global", "nonlocal", "yield", "async", "await",
];

struct Lexer { src: Vec<char>, pos: usize, line: i64, col: i64, depth: i64 }

impl Lexer {
    fn new(src: &str) -> Lexer {
        // universal newlines, like CPython's source reader (and the
        // python front end's text-mode read): CRLF and a lone CR are one
        // LF. A CR left in place is no whitespace to this lexer: it
        // lexed as an operator, so every CRLF file died with "expected
        // end of line" and a CR-only file vanished into one unterminated
        // token (an empty module, exit 0).
        let raw: Vec<char> = src.chars().collect();
        let mut cps: Vec<char> = Vec::with_capacity(raw.len());
        let mut i = 0usize;
        while i < raw.len() {
            let c = raw[i];
            if c == '\r' {
                cps.push('\n');
                if i + 1 < raw.len() && raw[i + 1] == '\n' {
                    i += 1;
                }
            } else {
                cps.push(c);
            }
            i += 1;
        }
        Lexer { src: cps, pos: 0, line: 1, col: 0, depth: 0 }
    }
    fn peek_cp(&self) -> i64 {
        if self.pos >= self.src.len() { -1 } else { self.src[self.pos] as i64 }
    }
    fn peek2_cp(&self) -> i64 {
        if self.pos + 1 >= self.src.len() { -1 } else { self.src[self.pos + 1] as i64 }
    }
    fn peek3_cp(&self) -> i64 {
        if self.pos + 2 >= self.src.len() { -1 } else { self.src[self.pos + 2] as i64 }
    }
    fn advance(&mut self) -> i64 {
        let c = self.peek_cp();
        self.pos += 1;
        if c == 10 {
            self.line += 1;
            self.col = 0;
        } else if c == 12 {
            // a form feed is whitespace that restarts the column, as in
            // CPython's tokenizer (`if True:` + FF + indented body)
            self.col = 0;
        } else {
            self.col += 1;
        }
        c
    }
    fn skip_ws_and_comments(&mut self) {
        while self.pos < self.src.len() {
            let c = self.peek_cp();
            if c == 32 || c == 9 || c == 12 {
                self.advance();
            } else if c == 35 {
                while self.pos < self.src.len() && self.peek_cp() != 10 {
                    self.advance();
                }
            } else {
                return;
            }
        }
    }
    fn is_name_start_cp(&self, c: i64) -> bool {
        (97..=122).contains(&c) || (65..=90).contains(&c) || c == 95
    }
    fn is_name_char_cp(&self, c: i64) -> bool {
        self.is_name_start_cp(c) || (48..=57).contains(&c)
    }
    fn slice(&self, a: usize, b: usize) -> String {
        self.src[a..b].iter().collect()
    }
    fn next_token(&mut self) -> Token {
        self.skip_ws_and_comments();
        if self.pos >= self.src.len() {
            return Token { kind: TokKind::End, text: String::new(),
                           line: self.line, col: self.col };
        }
        let c = self.peek_cp();
        let line = self.line;
        let col = self.col;
        if c == 10 {
            self.advance();
            if self.depth > 0 {
                return self.next_token();
            }
            return Token { kind: TokKind::Nl, text: "\n".into(), line, col };
        }
        if c == 92 && self.peek2_cp() == 10 {
            // backslash-newline outside a string or a comment is a line
            // continuation: neither character remains (CPython). It used
            // to lex as an operator, so every continued line failed with
            // "unexpected token '\'" on this front end and the self-hosted
            // one, a legal program the python front end and the interpreter
            // run
            self.advance();
            self.advance();
            return self.next_token();
        }
        // a string literal: an optional prefix out of the letters
        // b / f / r / u (rb, fr, ... in any case) directly in front of a
        // quote. Only b'...' and f'...' used to be recognized: r"..." and
        // u"..." were a NAME followed by a string ("expected end of
        // line"), b"""...""" and f"""...""" broke on the second quote
        let mut pfx_end = self.pos;
        while pfx_end < self.src.len() && is_prefix_cp(self.src[pfx_end] as i64) {
            pfx_end += 1;
        }
        let after_pfx = if pfx_end < self.src.len() { self.src[pfx_end] as i64 } else { -1 };
        if after_pfx == 34 || after_pfx == 39 {
            return self.scan_literal(pfx_end, line, col);
        }
        if c > 127 {
            // identifiers are ASCII. CPython takes `é = 1`; the reference
            // front end's choke point refuses it in these words
            lex_error(line, "non-ASCII identifiers are not part of Silu");
        }
        if self.is_name_start_cp(c) {
            let start = self.pos;
            while self.pos < self.src.len() && self.is_name_char_cp(self.peek_cp()) {
                self.advance();
            }
            let text = self.slice(start, self.pos);
            let kind = if KW.contains(&text.as_str()) { TokKind::Kw } else { TokKind::Name };
            return Token { kind, text, line, col };
        }
        // a digit, or a '.' with a digit behind it (".5" is Python's
        // float literal; the dot alone is the attribute operator)
        let after_dot = c == 46 && (48..=57).contains(&self.peek2_cp());
        if (48..=57).contains(&c) || after_dot {
            let start = self.pos;
            let nxt = self.peek2_cp();
            if c == 48 && (nxt == 120 || nxt == 88) {
                self.advance();
                self.advance();
                while self.pos < self.src.len() {
                    let d = self.peek_cp();
                    // '_' between digits (int("0x_1F", 16) decides which
                    // placements are legal)
                    if (48..=57).contains(&d) || (97..=102).contains(&d) || (65..=70).contains(&d) || d == 95 {
                        self.advance();
                    } else { break; }
                }
                return Token { kind: TokKind::Num, text: self.slice(start, self.pos), line, col };
            }
            if c == 48 && (nxt == 98 || nxt == 66 || nxt == 111 || nxt == 79) {
                self.advance();
                self.advance();
                while self.pos < self.src.len() {
                    let d = self.peek_cp();
                    if (48..=57).contains(&d) || d == 95 {
                        self.advance();
                    } else { break; }
                }
                return Token { kind: TokKind::Num, text: self.slice(start, self.pos), line, col };
            }
            let mut seen_dot = false;
            let mut seen_exp = false;
            while self.pos < self.src.len() {
                let d = self.peek_cp();
                if (48..=57).contains(&d) || d == 95 {
                    self.advance();
                } else if d == 46 && !seen_dot && !seen_exp && self.peek2_cp() != 46 {
                    seen_dot = true;
                    self.advance();
                } else if (d == 101 || d == 69) && !seen_exp {
                    seen_exp = true;
                    self.advance();
                    let nxt2 = self.peek_cp();
                    if nxt2 == 43 || nxt2 == 45 {
                        self.advance();
                    }
                } else {
                    return Token { kind: TokKind::Num, text: self.slice(start, self.pos), line, col };
                }
            }
            return Token { kind: TokKind::Num, text: self.slice(start, self.pos), line, col };
        }
        // operators: longest match first
        let two = self.slice(self.pos, (self.pos + 2).min(self.src.len()));
        let three = if self.pos + 2 < self.src.len() {
            self.slice(self.pos, self.pos + 3)
        } else {
            two.clone()
        };
        if three == "//=" || three == "**=" || three == "<<=" || three == ">>=" {
            self.advance();
            self.advance();
            self.advance();
            return Token { kind: TokKind::Op, text: three, line, col };
        }
        const TWO_OPS: &[&str] = &[
            "//", "**", "<<", ">>", "<=", ">=", "==", "!=", "+=", "-=",
            "*=", "/=", "%=", "->", ":=", "|=", "&=", "^=",
        ];
        if TWO_OPS.contains(&two.as_str()) {
            self.advance();
            self.advance();
            return Token { kind: TokKind::Op, text: two, line, col };
        }
        self.advance();
        if c == 40 || c == 91 || c == 123 {
            self.depth += 1;
        } else if c == 41 || c == 93 || c == 125 {
            self.depth -= 1;
        }
        let text = self.slice(self.pos - 1, self.pos);
        Token { kind: TokKind::Op, text, line, col }
    }

    // [prefix] + a quoted body (single- or triple-quoted), the prefix
    // being the letters between pos and pfx_end. A raw prefix (r) keeps the
    // backslashes: the text is the value. The token kind carries the
    // three things the parser needs - str / bytes / f-string, and
    // whether escapes are decoded at all
    fn scan_literal(&mut self, pfx_end: usize, line: i64, col: i64) -> Token {
        let prefix: String = self.src[self.pos..pfx_end].iter().collect::<String>().to_lowercase();
        match prefix.as_str() {
            "" | "r" | "u" | "b" | "f" | "rb" | "br" | "fr" | "rf" => {}
            _ => lex_error(line, &format!("invalid string prefix '{}'", prefix)),
        }
        while self.pos < pfx_end {
            self.advance();
        }
        let q = self.advance();
        let text: String;
        if self.peek_cp() == q && self.peek2_cp() == q {
            // triple-quoted (multi-line) - module/function docstrings in
            // dual-valid sources
            self.advance();
            self.advance();
            let start = self.pos;
            let mut closed = false;
            while self.pos < self.src.len() {
                if self.peek_cp() == q && self.peek2_cp() == q && self.peek3_cp() == q {
                    closed = true;
                    break;
                }
                if self.peek_cp() == 92 { self.advance(); }
                self.advance();
            }
            // the closing triple quote is mandatory: without this check
            // the rest of the file became the constant
            if !closed {
                lex_error(line, "unterminated triple-quoted string literal");
            }
            text = self.slice(start, self.pos);
            self.advance();
            self.advance();
            self.advance();
        } else {
            let what = if prefix.contains('b') {
                "bytes"
            } else if prefix.contains('f') {
                "f-string"
            } else {
                "string"
            };
            text = self.scan_quoted(q, line, what);
        }
        let is_raw = prefix.contains('r');
        let kind = if prefix.contains('b') {
            if is_raw { TokKind::RawBytes } else { TokKind::Bytes }
        } else if prefix.contains('f') {
            if is_raw { TokKind::RawFStr } else { TokKind::FStr }
        } else if is_raw {
            TokKind::RawStr
        } else {
            TokKind::Str
        };
        Token { kind, text, line, col }
    }

    // body of a single-quoted literal (', ", b', f"): runs to the
    // closing quote, which has to come before the end of the line -
    // CPython's "unterminated string literal". Running on to EOF used to
    // swallow the rest of the file into one constant (`s = "abc` /
    // `print(1)` parsed as a string named s).
    fn scan_quoted(&mut self, q: i64, line: i64, what: &str) -> String {
        let start = self.pos;
        while self.pos < self.src.len() && self.peek_cp() != q {
            if self.peek_cp() == 10 {
                lex_error(line, &format!("unterminated {} literal", what));
            }
            if self.peek_cp() == 92 { self.advance(); }
            self.advance();
        }
        if self.pos >= self.src.len() {
            lex_error(line, &format!("unterminated {} literal", what));
        }
        let text = self.slice(start, self.pos);
        self.advance(); // closing quote
        text
    }
}

fn lex_error(line: i64, msg: &str) -> ! {
    // the lexer has no token to blame yet: the literal's first line is
    // the position; same exit path as fe_error
    eprintln!("silu-fe error line {}: {}", line, msg);
    std::process::exit(1);
}

fn is_prefix_cp(c: i64) -> bool {
    // the letters a string prefix is made of: b, f, r, u, either case
    matches!(c, 98 | 66 | 102 | 70 | 114 | 82 | 117 | 85)
}

fn is_literal_kind(k: TokKind) -> bool {
    // the token kinds one piece of an (implicitly concatenated) string is
    matches!(k, TokKind::Str | TokKind::FStr | TokKind::Bytes
                | TokKind::RawStr | TokKind::RawFStr | TokKind::RawBytes)
}

fn is_bytes_kind(k: TokKind) -> bool {
    matches!(k, TokKind::Bytes | TokKind::RawBytes)
}

fn is_fstr_kind(k: TokKind) -> bool {
    matches!(k, TokKind::FStr | TokKind::RawFStr)
}

fn tokenize(src: &str) -> Vec<Token> {
    let mut lexer = Lexer::new(src);
    let mut toks = Vec::new();
    loop {
        let t = lexer.next_token();
        let end = t.kind == TokKind::End;
        toks.push(t);
        if end { return toks; }
    }
}

// ---------- escapes and numeric literal conversion ----------

fn hex_val(ch: char) -> i64 {
    let o = ch as i64;
    if (48..=57).contains(&o) { return o - 48; }
    if (97..=102).contains(&o) { return o - 87; }
    if (65..=70).contains(&o) { return o - 55; }
    -1
}

fn hex_run(src: &[char], i: usize, count: usize) -> i64 {
    // value of `count` hex digits starting at src[i], -1 when any of them
    // is missing or not a hex digit
    let mut val: i64 = 0;
    for k in 0..count {
        if i + k >= src.len() {
            return -1;
        }
        let d = hex_val(src[i + k]);
        if d < 0 {
            return -1;
        }
        val = val * 16 + d;
    }
    val
}

fn cp_ok(val: i64) -> bool {
    // a code point a Silu string can hold: inside Unicode, and not a
    // surrogate - there is no UTF-8 for a lone one on any plane
    val <= 1114111 && !(55296..=57343).contains(&val)
}

fn unescape(s: &str, line: i64) -> String {
    // A malformed \x / \u / \U is CPython's own SyntaxError (each used
    // to keep the backslash here: a different string than the one
    // written), and so is \N{...}: no hand-written front end carries the
    // Unicode name table that escape needs.
    // Python-compatible escape decoding, mirroring silu_fe.unescape
    let src: Vec<char> = s.chars().collect();
    let mut out = String::new();
    let n = src.len();
    let mut i = 0usize;
    while i < n {
        let ch = src[i];
        if ch == '\\' && i + 1 < n {
            let nxt = src[i + 1];
            match nxt {
                // backslash-newline is a line continuation: nothing
                // remains of either character (CPython). Both used to be
                // kept, so "a\<newline>b" was the four characters
                // a \ newline b on this front end and silu_fe
                '\n' => { i += 2; }
                'n' => { out.push('\n'); i += 2; }
                't' => { out.push('\t'); i += 2; }
                'r' => { out.push('\r'); i += 2; }
                '"' => { out.push('"'); i += 2; }
                '\'' => { out.push('\''); i += 2; }
                '\\' => { out.push('\\'); i += 2; }
                'a' => { out.push('\x07'); i += 2; }
                'b' => { out.push('\x08'); i += 2; }
                'f' => { out.push('\x0c'); i += 2; }
                'v' => { out.push('\x0b'); i += 2; }
                'x' => {
                    let v = hex_run(&src, i + 2, 2);
                    if v < 0 {
                        lex_error(line, "truncated \\xXX escape");
                    }
                    out.push(char::from_u32(v as u32).unwrap_or('\u{fffd}'));
                    i += 4;
                }
                'u' => {
                    let v = hex_run(&src, i + 2, 4);
                    if v < 0 {
                        lex_error(line, "truncated \\uXXXX escape");
                    }
                    if !cp_ok(v) {
                        lex_error(line, "a lone surrogate character is not part of Silu");
                    }
                    out.push(char::from_u32(v as u32).unwrap_or('\u{fffd}'));
                    i += 6;
                }
                'U' => {
                    let v = hex_run(&src, i + 2, 8);
                    if v < 0 {
                        lex_error(line, "truncated \\UXXXXXXXX escape");
                    }
                    if !cp_ok(v) {
                        lex_error(line, "illegal Unicode character in \\U escape");
                    }
                    out.push(char::from_u32(v as u32).unwrap_or('\u{fffd}'));
                    i += 10;
                }
                'N' => {
                    if i + 2 < n && src[i + 2] == '{' {
                        lex_error(line, "'\\N{...}' escapes are not part of Silu");
                    }
                    out.push(ch);
                    i += 1;
                }
                _ => {
                    let o8 = nxt as i64;
                    if (48..=55).contains(&o8) {
                        let mut val8 = o8 - 48;
                        let mut cnt8 = 1usize;
                        while cnt8 < 3 && i + cnt8 + 1 < n {
                            let d8 = src[i + cnt8 + 1] as i64;
                            if (48..=55).contains(&d8) {
                                val8 = val8 * 8 + (d8 - 48);
                                cnt8 += 1;
                            } else { break; }
                        }
                        // up to three octal digits, as written: CPython
                        // reads "\400" as U+0100 (this kept the backslash)
                        out.push(char::from_u32(val8 as u32).unwrap_or('\u{fffd}'));
                        i += cnt8 + 1;
                    } else {
                        out.push(ch);
                        i += 1;
                    }
                }
            }
        } else {
            out.push(ch);
            i += 1;
        }
    }
    out
}

fn strip_uscores(t: &str) -> String {
    t.chars().filter(|c| *c != '_').collect()
}

fn to_float(text: &str) -> f64 {
    let t = strip_uscores(text);
    if let Ok(v) = t.parse::<f64>() { return v; }
    // python accepts "1." / "1.e5" / ".5" / ".5e3"; rust's parser does
    // not always - and answering 0.0 for a literal would be a wrong
    // constant, silently
    if let Some(stripped) = t.strip_suffix('.') {
        if let Ok(v) = format!("{}0", stripped).parse::<f64>() { return v; }
    }
    if let Some(fixed) = t.strip_prefix('.') {
        if let Ok(v) = format!("0{}", fixed).parse::<f64>() { return v; }
    }
    if let Some(pos) = t.rfind('.') {
        // "1.e5" -> "1.0e5"
        let fixed = format!("{}.0{}", &t[..pos + 1], &t[pos + 1..]);
        if let Ok(v) = fixed.parse::<f64>() { return v; }
    }
    0.0
}

fn has_nonzero_digit(text: &str) -> bool {
    text.chars().any(|ch| ch != '0' && ch != '_')
}

fn num_error(line: i64, msg: &str, text: &str) -> ! {
    eprintln!("silu-fe error line {}: {}: {}", line, msg, text);
    std::process::exit(1);
}

fn int_value(text: &str, line: i64) -> i64 {
    // the value of an integer literal: digits of its base with single
    // underscores between them (one more may follow a base prefix), and
    // no leading zeros in decimal. Everything else is what CPython
    // refuses - as is a value beyond i64. This front end used to put 0
    // in the IR for an overflow AND for a malformed literal (0o18,
    // 1__2): from_str_radix(..).unwrap_or(0) on a wrong number is a
    // wrong constant, silently
    if text == "-9223372036854775808" {
        // the one folded negative literal (parse_unary): -2**63
        return i64::MIN;
    }
    let mut base: i64 = 10;
    let mut digits = text;
    if text.len() > 1 && text.starts_with('0') {
        let c = text.as_bytes()[1] as char;
        if c == 'x' || c == 'X' {
            base = 16;
        } else if c == 'o' || c == 'O' {
            base = 8;
        } else if c == 'b' || c == 'B' {
            base = 2;
        }
        if base != 10 {
            digits = &text[2..];
            if digits.starts_with('_') {
                digits = &digits[1..];
            }
        } else if has_nonzero_digit(text) {
            // 00 and 0_0 are zeros; 0777 is CPython's error
            num_error(line, "leading zeros in decimal integer literals are not permitted", text);
        }
    }
    if digits.is_empty() || digits.starts_with('_') || digits.ends_with('_')
        || digits.contains("__") {
        num_error(line, "invalid underscore placement in integer literal", text);
    }
    let limit: i64 = i64::MAX;
    let mut value: i64 = 0;
    for ch in digits.chars() {
        if ch == '_' {
            continue;
        }
        let d = hex_val(ch);
        if d < 0 || d >= base {
            num_error(line, "invalid digit in integer literal", text);
        }
        // the guard keeps every intermediate inside i64
        if value > (limit - d) / base {
            num_error(line, "integer literal out of i64 range", text);
        }
        value = value * base + d;
    }
    value
}

fn float_value(text: &str, line: i64) -> f64 {
    // a float literal: underscores sit between digits only and the
    // exponent has digits. The fallbacks in to_float accepted "1.0_e1"
    // and "1e" - another number than the program says, or none
    let chars: Vec<char> = text.chars().collect();
    for i in 0..chars.len() {
        if chars[i] == '_' {
            let prev_digit = i > 0 && chars[i - 1].is_ascii_digit();
            let next_digit = i + 1 < chars.len() && chars[i + 1].is_ascii_digit();
            if !prev_digit || !next_digit {
                num_error(line, "invalid underscore placement in float literal", text);
            }
        }
    }
    let mut k = 0usize;
    while k < chars.len() {
        if chars[k] == 'e' || chars[k] == 'E' {
            k += 1;
            if k < chars.len() && (chars[k] == '+' || chars[k] == '-') {
                k += 1;
            }
            if k >= chars.len() || !chars[k].is_ascii_digit() {
                num_error(line, "invalid float literal", text);
            }
        }
        k += 1;
    }
    let v = to_float(text);
    // 1e400 overflows to infinity. No plane can carry a non-finite
    // literal: the IR JSON token is undefined across front ends and
    // the converters' own parsers spin on it. Same rejection as
    // silu_fe.si and the python ast_processor.
    if !v.is_finite() {
        num_error(line, "float literal out of range", text);
    }
    v
}

fn const_num(tok: &Token) -> Val {
    let t = &tok.text;
    let b = t.as_bytes();
    // 0x/0b/0o literals are always ints - their digits include e/E
    if b.len() >= 2 && b[0] == b'0' {
        let c = b[1] as char;
        if c == 'x' || c == 'X' || c == 'b' || c == 'B' || c == 'o' || c == 'O' {
            return ns2("const", Val::i(int_value(t, tok.line)));
        }
    }
    if t.contains('.') || t.contains('e') || t.contains('E') {
        return ns2("const", Val::f(float_value(t, tok.line)));
    }
    ns2("const", Val::i(int_value(t, tok.line)))
}

fn str_value(tok: &Token) -> String {
    // the value of one string piece: a raw prefix keeps every backslash
    if tok.kind == TokKind::RawStr {
        return tok.text.clone();
    }
    unescape(&tok.text, tok.line)
}

fn bytes_value(tok: &Token) -> String {
    if tok.kind == TokKind::RawBytes {
        return tok.text.clone();
    }
    unescape(&tok.text, tok.line)
}

fn flush_text(out: &mut Vec<Val>, lit: &mut Vec<Val>, tag: &str, line: i64, is_raw: bool) {
    // the pending literal pieces become one [tag, text] in front of the
    // next expression (CPython merges neighbouring literal pieces into
    // one constant); the text is unescaped here unless already decoded
    if !lit.is_empty() {
        let mut text = String::new();
        for piece in lit.iter() {
            text.push_str(&piece.as_str());
        }
        if !is_raw {
            text = unescape(&text, line);
        }
        out.push(lst(vec![Val::s(tag), Val::s(&text)]));
        lit.clear();
    }
}

// ---------- the name `fmt` ----------
// `fmt` is the name f-strings are compiled to (items_node makes one call
// of it per f-string), and nothing after the parser tells that call from
// a call of a function or a variable of the program that happens to be
// called `fmt` - the converter answers the builtin for both. The rules
// that keep the two apart are decided here, where the difference is
// still visible (importer._flag_fmt_functions; silu_fe.si has the same
// in its FE_FMT_* lists):
//  - the module binds the name and the program calls it somewhere in
//    the file: fe_layout_walk refuses it (fe_layout_no_fmt);
//  - a function calls the name and has a parameter or a variable of
//    it: refused once the function is complete (fmt_check_function);
//  - a nested function of that name sits in a function with an f-string
//    anywhere in it: likewise. In the IR that call and the program's
//    are one node, so only the parser can tell.
// Every Parser of a file and of an f-string's braces calls these;
// parse_module resets the file's part.

#[derive(Default)]
struct FmtState {
    /// the line of every call of the name the program wrote, and the
    /// function depth it was written at (0 at module level)
    call_lines: Vec<i64>,
    call_depths: Vec<i64>,
    /// where the current file's records start
    base: usize,
    /// the first line of the file on which the program calls the name
    /// (0 when none)
    module_call: i64,
    /// one entry per function being parsed, innermost last: 1 once an
    /// f-string is lowered anywhere inside it
    open_f: Vec<i64>,
    /// likewise: the line of the nested function `fmt` it declares
    open_n: Vec<i64>,
    /// the line of the f-string whose braces a sub-parser is reading
    /// (0 outside one); its tokens count lines from 1
    fstring_line: i64,
}

thread_local! {
    static FMT: RefCell<FmtState> = RefCell::new(FmtState::default());
}

fn fmt_reset() {
    // a file of its own (the open-function vectors are empty by then:
    // every parse_func_def closes what it opened)
    FMT.with(|s| {
        let mut s = s.borrow_mut();
        s.base = s.call_lines.len();
        s.module_call = 0;
        s.fstring_line = 0;
    });
}

fn fmt_note_call(line: i64) {
    // a call of the name `fmt` the program wrote (never the one an
    // f-string is lowered to: items_node builds that itself)
    FMT.with(|s| {
        let mut s = s.borrow_mut();
        let line = if s.fstring_line != 0 { s.fstring_line } else { line };
        let depth = s.open_f.len() as i64;
        s.call_depths.push(depth);
        s.call_lines.push(line);
        if s.module_call == 0 { s.module_call = line; }
    });
}

fn fmt_saw_fstring() {
    // an f-string is lowered to a call: it sits inside every function
    // being parsed
    FMT.with(|s| for f in s.borrow_mut().open_f.iter_mut() { *f = 1; });
}

fn fmt_is_bound(params: &Val, body: &Val) -> bool {
    // has the function a parameter or a variable of the name? A
    // comprehension target counts, wherever in the body it stands
    let mut bound = hoist_bound_names(params, body);
    hoist_comprehension_names(body, &mut bound);
    hg_in_list(&bound, "fmt")
}

fn fmt_check_function(params: &Val, body: &Val) {
    // the function is complete (importer._flag_fmt_functions)
    let (depth, fstring, nested, first) = FMT.with(|s| {
        let mut s = s.borrow_mut();
        let depth = s.open_f.len() as i64;
        let fstring = s.open_f.pop().unwrap_or(0);
        let nested = s.open_n.pop().unwrap_or(0);
        // the first call of the name written in this function's own body
        let mut first = 0;
        for i in s.base..s.call_lines.len() {
            if s.call_depths[i] == depth && first == 0 {
                first = s.call_lines[i];
            }
        }
        (depth, fstring, nested, first)
    });
    if first != 0 && fmt_is_bound(params, body) {
        fe_layout_error(first, "'fmt' is called in a function that has a parameter or a variable of that name: the call reaches the function f-strings are compiled to, never that parameter or variable - rename it".into());
    }
    if nested != 0 && fstring == 1 {
        fe_layout_error(nested, "the nested function 'fmt' is declared in a function with an f-string: every f-string there is compiled to a call of the name 'fmt' and would reach the nested function - rename it".into());
    }
    if depth > 1 && fstring == 1 {
        // what is inside this function is inside the functions around it
        FMT.with(|s| s.borrow_mut().open_f[(depth - 2) as usize] = 1);
    }
}

fn fe_layout_no_fmt(binds: &[String], line: i64) {
    // the module binds the name f-strings are compiled to and the
    // program calls it somewhere in the file: the call would reach that
    // function (importer._flag_fmt_functions). A binding nobody calls
    // stays legal
    if FMT.with(|s| s.borrow().module_call) != 0 && hg_in_list(binds, "fmt") {
        fe_layout_error(line, "'fmt' is bound at module level and called: the call reaches the function f-strings are compiled to, never what the module bound - rename it".into());
    }
}

fn items_node(items: &[Val]) -> Val {
    // one fmt(...) call over the pieces of an f-string: exactly the IR of
    // ir_generator.visit_JoinedStr. Text pieces next to each other are
    // one constant; nothing to format at all is the empty string (f"")
    let mut parts: Vec<Val> = Vec::new();
    let mut lit: Vec<Val> = Vec::new();
    for it in items {
        if it.get(0).as_str() == "text" {
            lit.push(it.get(1));
        } else {
            flush_text(&mut parts, &mut lit, "const", 0, true);
            parts.push(it.get(1));
        }
    }
    flush_text(&mut parts, &mut lit, "const", 0, true);
    if parts.is_empty() {
        return ns2("const", Val::s(""));
    }
    fmt_saw_fstring();
    Val::node("call", vec![ns2("name", Val::s("fmt")), lst(parts), lst(vec![])])
}

fn fe_const_str(tok: &Token) -> Val {
    ns2("const", Val::s(&str_value(tok)))
}

fn const_bytes(tok: &Token) -> Val {
    ns2("const_b", Val::s(&bytes_value(tok)))
}

fn is_names(node: &Val) -> bool {
    // a plain assignment target: a name, or a tuple whose every element
    // is a name (the chain `a = b, c = v` continues only over these)
    if !node.is_node() {
        return false;
    }
    if node.head() == "name" {
        return true;
    }
    node.head() == "tuple"
        && body_list(&node.get(1)).iter().all(|item| item.is_node() && item.head() == "name")
}

fn fe_error(msg: &str, tok: &Token) -> ! {
    eprintln!("silu-fe error line {}: {}", tok.line, msg);
    std::process::exit(1);
}

// ---------- nesting limits ----------
// CPython's tokenizer stops at 200 brackets open at once and at 100
// levels of indentation (the module's own level counted), and the Python
// front end parses with it. This parser used to take anything and to
// die on a stack overflow at some thousands of levels - a crash where
// every other plane refuses. The same two limits, in CPython's words, at
// the same token: a bracket is counted as it is consumed (fe_token_taken,
// as CPython's tokenizer counts), a block as its first statement is seen.
// And one of its own for what nests with neither a bracket nor an
// indent - unary operators, `not`, conditional expressions, `elif` arms,
// lambda bodies (fe_expr_enter) - counted in parser frames, the same
// numbers as silu_fe.si (FE_MAX_*): that parser overflows near 50,000 of
// them; this one runs on a thread with a large stack (main), and stops
// at the same limit so the two front ends refuse the same programs
// whatever build this is.

#[derive(Default)]
struct Limits {
    brackets: i64,
    blocks: i64,
    frames: i64,
}

const FE_MAX_BRACKETS: i64 = 200;
const FE_MAX_BLOCKS: i64 = 99;
const FE_MAX_FRAMES: i64 = 12000;
const FE_LAMBDA_FRAMES: i64 = 24;

thread_local! {
    static LIMITS: RefCell<Limits> = RefCell::new(Limits::default());
}

fn fe_token_taken(tok: &Token) {
    // every token passes here as it is consumed
    if tok.kind != TokKind::Op { return; }
    if tok.text == "(" || tok.text == "[" || tok.text == "{" {
        let depth = LIMITS.with(|s| {
            let mut s = s.borrow_mut();
            s.brackets += 1;
            s.brackets
        });
        if depth > FE_MAX_BRACKETS {
            fe_error("too many nested parentheses", tok);
        }
    } else if tok.text == ")" || tok.text == "]" || tok.text == "}" {
        LIMITS.with(|s| s.borrow_mut().brackets -= 1);
    }
}

fn fe_expr_enter(tok: &Token, frames: i64) {
    // nesting the token count and the block count miss, in parser frames.
    // The leave is on the way out; an error exits the process
    let depth = LIMITS.with(|s| {
        let mut s = s.borrow_mut();
        s.frames += frames;
        s.frames
    });
    if depth > FE_MAX_FRAMES {
        fe_error("too deeply nested: more than 12000 levels of unary operators, 'not', conditional expressions, 'elif' arms and lambda bodies (a lambda body counts 24: it restarts the whole chain of precedence); CPython's own parser stops near 6000 levels", tok);
    }
}

fn fe_expr_leave(frames: i64) {
    LIMITS.with(|s| s.borrow_mut().frames -= frames);
}

// ---------- parser ----------

struct Parser { toks: Vec<Token>, pos: usize }

impl Parser {
    fn cur(&self) -> Token { self.toks[self.pos].clone() }
    fn nxt(&mut self) -> Token {
        let t = self.toks[self.pos].clone();
        self.pos += 1;
        fe_token_taken(&t);
        t
    }
    fn accept(&mut self, text: &str) -> bool {
        let t = self.cur();
        if (t.kind == TokKind::Op || t.kind == TokKind::Kw) && t.text == text {
            self.nxt();
            return true;
        }
        false
    }
    fn expect(&mut self, text: &str) -> Token {
        let t = self.cur();
        if (t.kind != TokKind::Op && t.kind != TokKind::Kw) || t.text != text {
            fe_error(&format!("expected '{}', got '{}'", text, t.text), &t);
        }
        self.nxt()
    }
    fn expect_kind(&mut self, kind: TokKind) -> Token {
        let t = self.cur();
        if t.kind != kind {
            fe_error("expected token kind", &t);
        }
        self.nxt()
    }
    // a delimiter test: only an Op token matches. A literal whose TEXT
    // equals a delimiter is a value - `xs = ["]"]` is a one-element
    // list and `t = (1, ")")` a two-element tuple. Comparing the text
    // alone read the literal as the closing bracket ("expected ']', got
    // ']'" on a legal program).
    fn at(&self, text: &str) -> bool {
        let t = self.cur();
        t.kind == TokKind::Op && t.text == text
    }
    fn at_end(&self) -> bool { self.cur().kind == TokKind::End }

    fn parse_module(&mut self) -> Val {
        fmt_reset();
        LIMITS.with(|s| *s.borrow_mut() = Limits::default());
        let mut stmts: Vec<Val> = Vec::new();
        while !self.at_end() {
            let t = self.cur();
            if t.kind == TokKind::Nl {
                self.nxt();
                continue;
            }
            if t.col != 0 {
                // every block has ended by the time the module level sees
                // a statement again, so anything but column 0 is a dedent
                // to a column no open block owns (CPython: "unindent does
                // not match any outer indentation level" / "unexpected
                // indent"). It used to parse as a module-level statement
                // - a method that left its class this way became a free
                // function with a `self` parameter, silently.
                fe_error("unexpected indent", &t);
            }
            let st = self.parse_stmt();
            if st.is_node() && st.head() == "export_stmt" {
                stmts.push(ns2("line", st.get(1)));
                stmts.push(st.get(2));
            } else {
                stmts.push(ns2("line", Val::i(t.line)));
                stmts.push(st);
            }
        }
        let stmts = lst(stmts);
        fe_check_layout(&stmts);
        ns2("module", stmts)
    }

    fn parse_stmt(&mut self) -> Val {
        let t = self.cur();
        if t.kind == TokKind::Name && t.text == "match" && self.stmt_ends_with_colon() {
            return self.parse_match();
        }
        if t.kind == TokKind::Op && t.text == "@" {
            // stacked `@export` lines count once (the reference front end
            // takes any number of them)
            while self.cur().kind == TokKind::Op && self.cur().text == "@" {
                let dt = self.cur();
                self.nxt();
                let dn = self.expect_kind(TokKind::Name).text;
                if dn != "export" {
                    fe_error("only @export is supported", &dt);
                }
                self.expect_nl();
            }
            let nd = self.cur();
            if !(nd.kind == TokKind::Kw && nd.text == "def") {
                fe_error("@export must decorate a def", &nd);
            }
            let fdef = self.parse_func_def(true);
            return Val::node("export_stmt", vec![Val::i(nd.line), fdef]);
        }
        if t.kind == TokKind::Kw {
            match t.text.as_str() {
                "def" => return self.parse_func_def(false),
                "class" => return self.parse_class_def(),
                "if" => return self.parse_if(),
                "while" => return self.parse_while(),
                "for" => return self.parse_for(),
                "return" => return self.parse_return(),
                "break" => {
                    self.nxt();
                    self.expect_nl();
                    return n0("break");
                }
                "continue" => {
                    self.nxt();
                    self.expect_nl();
                    return n0("continue");
                }
                "pass" => {
                    self.nxt();
                    self.expect_nl();
                    return n0("pass");
                }
                "import" | "from" => return self.parse_import(),
                "raise" => return self.parse_raise(),
                "del" => return self.parse_del(),
                "assert" => return self.parse_assert(),
                _ => {}
            }
        }
        self.parse_simple_stmt()
    }

    fn expect_nl(&mut self) {
        let t = self.cur();
        if t.kind == TokKind::Nl {
            self.nxt();
        } else if t.kind != TokKind::End {
            fe_error("expected end of line", &t);
        }
    }

    fn parse_import(&mut self) -> Val {
        if self.cur().text == "from" {
            self.nxt();
            let mut level = 0;
            while self.accept(".") {
                level += 1;
            }
            let mut mod_text = String::new();
            let mut has_module = false;
            if self.cur().kind == TokKind::Name {
                mod_text = self.expect_kind(TokKind::Name).text;
                while self.accept(".") {
                    mod_text = format!("{}.{}", mod_text, self.expect_kind(TokKind::Name).text);
                }
                has_module = true;
            }
            if has_module && mod_text == "c" && level == 0 {
                self.expect("import");
                let c_paren = self.at("(");
                if c_paren {
                    self.nxt();
                }
                let mut pairs_c: Vec<Val> = Vec::new();
                loop {
                    let cn = self.expect_kind(TokKind::Name).text;
                    let mut ca = cn.clone();
                    if self.accept("as") {
                        ca = self.expect_kind(TokKind::Name).text;
                    }
                    pairs_c.push(lst(vec![Val::s(&cn), Val::s(&ca)]));
                    if !self.accept(",") { break; }
                    if c_paren && self.at(")") { break; }
                }
                if c_paren {
                    self.expect(")");
                }
                self.expect_nl();
                return ns2("c_extern", lst(pairs_c));
            }
            self.expect("import");
            // the names may sit in parentheses (with a trailing comma,
            // over several lines): from os import (path, sep) used to be
            // "expected token kind" - a legal program only the python
            // front end accepted
            let names_paren = self.at("(");
            if names_paren {
                self.nxt();
            }
            let mut pairs: Vec<Val> = Vec::new();
            loop {
                // `from m import *`: kept as the name `*` (as the reference
                // front end keeps it); expansion inlines m or refuses
                // (the reference front end keeps the star as a name)
                let nm = if self.at("*") {
                    self.nxt();
                    "*".to_string()
                } else {
                    self.expect_kind(TokKind::Name).text
                };
                // `from m import x as y`: expansion inlines the module and
                // leaves x under its own name, so the alias y is never
                // bound. It used to parse and vanish - the IR called an
                // unknown `y`. Silu has no renaming from-import; the one
                // that honors an alias is the C-ABI form above.
                if self.accept("as") {
                    let t = self.cur();
                    fe_error("'from ... import ... as ...' is not part of Silu", &t);
                }
                pairs.push(lst(vec![Val::s(&nm), Val::Null]));
                if !self.accept(",") { break; }
                if names_paren && self.at(")") { break; }
            }
            if names_paren {
                self.expect(")");
            }
            self.expect_nl();
            if has_module {
                return Val::node("from_import",
                                 vec![Val::s(&mod_text), lst(pairs), Val::i(level)]);
            }
            return Val::node("from_import",
                             vec![Val::Null, lst(pairs), Val::i(level)]);
        }
        self.expect("import");
        let mut pairs: Vec<Val> = Vec::new();
        loop {
            let mut nm = self.expect_kind(TokKind::Name).text;
            while self.accept(".") {
                nm = format!("{}.{}", nm, self.expect_kind(TokKind::Name).text);
            }
            let asn = if self.accept("as") {
                Val::s(&self.expect_kind(TokKind::Name).text)
            } else {
                Val::Null
            };
            pairs.push(lst(vec![Val::s(&nm), asn]));
            if !self.accept(",") { break; }
        }
        self.expect_nl();
        ns2("import", lst(pairs))
    }

    fn parse_func_def(&mut self, exported: bool) -> Val {
        let head = self.cur();
        self.expect("def");
        let name = self.expect_kind(TokKind::Name).text;
        self.expect("(");
        let mut params: Vec<Val> = Vec::new();
        let mut annos: Vec<Val> = Vec::new();
        while !(self.cur().kind == TokKind::Op && self.cur().text == ")") {
            self.reject_param_default();
            let pname = self.expect_kind(TokKind::Name).text;
            params.push(Val::s(&pname));
            annos.push(Val::Null);
            if self.accept(":") {
                let a = self.parse_annotation();
                annos.pop();
                annos.push(a);
            }
            self.reject_param_default();
            if !self.accept(",") { break; }
        }
        self.expect(")");
        let mut ret_anno = Val::Null;
        if self.accept("->") {
            ret_anno = self.parse_annotation();
        }
        self.expect(":");
        FMT.with(|s| {
            let mut s = s.borrow_mut();
            s.open_f.push(0);
            s.open_n.push(0);
        });
        if name == "fmt" && FMT.with(|s| s.borrow().open_f.len()) > 1 {
            // a nested function of the name f-strings are compiled to:
            // the function being parsed below it on the stack declares it
            FMT.with(|s| {
                let mut s = s.borrow_mut();
                let n = s.open_n.len();
                s.open_n[n - 2] = head.line;
            });
        }
        let body = self.parse_block(head.col);
        fmt_check_function(&lst(params.clone()), &body);
        if exported {
            return Val::node("func_def", vec![Val::s(&name), lst(params), body,
                                              lst(annos), ret_anno, Val::s("export")]);
        }
        Val::node("func_def", vec![Val::s(&name), lst(params), body,
                                   lst(annos), ret_anno])
    }

    fn reject_param_default(&mut self) {
        // `= value`, `*args`, `**kwargs`: every parameter is required.
        // Silu has no defaults; the self-hosted front end names it the
        // same way (this parser used to answer "expected ')', got '='")
        let t = self.cur();
        if t.kind == TokKind::Op && (t.text == "=" || t.text == "*" || t.text == "**") {
            fe_error("default parameter values are not part of Silu (every parameter is required)", &t);
        }
    }

    fn parse_annotation(&mut self) -> Val {
        // Name / Name[...] / None - and anything else as the plain
        // expression CPython makes of it (`int | None`, `"Node"`, `a.b`).
        // The reference front end takes every annotation as an expression
        let t = self.cur();
        if t.kind == TokKind::Kw && t.text == "None" {
            self.nxt();
            return ns2("const", Val::Null);
        }
        let after = &self.toks[self.pos + 1];
        let subscripted = t.kind == TokKind::Name
            && after.kind == TokKind::Op && after.text == "[";
        if !subscripted {
            return self.parse_expr_nt();
        }
        let name = self.expect_kind(TokKind::Name).text;
        if self.accept("[") {
            let mut inner = vec![self.parse_annotation()];
            while self.accept(",") {
                inner.push(self.parse_annotation());
            }
            self.expect("]");
            let inner_val = if inner.len() == 1 {
                inner.pop().unwrap()
            } else {
                ns2("tuple", lst(inner))
            };
            return Val::node("subscript", vec![ns2("name", Val::s(&name)), inner_val]);
        }
        ns2("name", Val::s(&name))
    }

    fn parse_class_def(&mut self) -> Val {
        let head = self.cur();
        self.expect("class");
        let name = self.expect_kind(TokKind::Name).text;
        let mut bases: Vec<String> = Vec::new();
        if self.accept("(") {
            while !(self.cur().kind == TokKind::Op && self.cur().text == ")") {
                if self.cur().kind == TokKind::Name
                    && self.toks[self.pos + 1].kind == TokKind::Op
                    && self.toks[self.pos + 1].text == "="
                {
                    // a class keyword (`metaclass=type`): no semantics
                    // here, as in the reference front end, which keeps
                    // the positional bases only
                    self.nxt();
                    self.nxt();
                    self.parse_expr_nt();
                    if !self.accept(",") { break; }
                    continue;
                }
                bases.push(self.expect_kind(TokKind::Name).text);
                if !self.accept(",") { break; }
            }
            self.expect(")");
        }
        self.expect(":");
        let body = self.parse_block(head.col);
        if bases.len() == 1 && bases[0] == "Enum" {
            let mut members: Vec<Val> = Vec::new();
            for stmt in body_list(&body) {
                if stmt.head() == "line" {
                    continue;
                }
                if stmt.head() == "assign" && stmt.get(1).str_or().is_some() {
                    members.push(lst(vec![stmt.get(1), stmt.get(2)]));
                } else if stmt.head() == "name" {
                    members.push(lst(vec![stmt.get(1), Val::Null]));
                }
            }
            return Val::node("enum_def", vec![Val::s(&name), lst(members)]);
        }
        if !bases.is_empty() {
            let t = self.cur();
            fe_error("inheritance not supported", &t);
        }
        Val::node("class_def", vec![Val::s(&name), lst(vec![]), body])
    }

    // the statements of a block, up to the dedent. This lexer has no
    // INDENT/DEDENT tokens: the column of each statement's first token
    // stands in for them, by CPython's rules:
    //  - the first statement sits right of the header's column (else
    //    "expected an indented block") and fixes the block's column;
    //  - every further statement sits exactly there (further right is
    //    "unexpected indent"), or further left, which ends the block -
    //    the enclosing block (or the module level, column 0) then checks
    //    that column against its own. Accepting any column >= the first
    //    used to merge mis-indented lines into the block, or let a
    //    dedent to no open block's column start a new statement one
    //    level out.
    fn parse_block(&mut self, head_col: i64) -> Val {
        LIMITS.with(|s| s.borrow_mut().blocks += 1);
        let ot = self.cur();
        if ot.kind != TokKind::Nl && ot.kind != TokKind::End {
            // `if x: pass`, `def f(): return 1`, `else: ...`: CPython
            // takes them; the reference front end's choke point refuses
            // them ("expected end of line" here before)
            fe_error("one-line suites are not part of Silu", &ot);
        }
        self.expect_nl();
        let mut stmts: Vec<Val> = Vec::new();
        let mut base_col: Option<i64> = None;
        while !self.at_end() {
            let t = self.cur();
            if t.kind == TokKind::Nl {
                self.nxt();
                continue;
            }
            if base_col.is_none() {
                if t.col <= head_col {
                    fe_error("expected an indented block", &t);
                }
                // the indentation level CPython's tokenizer refuses
                if LIMITS.with(|s| s.borrow().blocks) > FE_MAX_BLOCKS {
                    fe_error("too many levels of indentation", &t);
                }
                base_col = Some(t.col);
            }
            if t.col < base_col.unwrap() {
                break;
            }
            if t.col > base_col.unwrap() {
                fe_error("unexpected indent", &t);
            }
            let st = self.parse_stmt();
            if st.is_node() && st.head() == "export_stmt" {
                stmts.push(ns2("line", st.get(1)));
                stmts.push(st.get(2));
            } else {
                stmts.push(ns2("line", Val::i(t.line)));
                stmts.push(st);
            }
        }
        if base_col.is_none() {
            // the source ends right after the header: no statement at all
            let t = self.cur();
            fe_error("expected an indented block", &t);
        }
        LIMITS.with(|s| s.borrow_mut().blocks -= 1);
        lst(stmts)
    }

    fn parse_if(&mut self) -> Val {
        let if_col = self.cur().col;
        self.expect("if");
        let test = self.parse_expr_nt();
        self.expect(":");
        let body = self.parse_block(if_col);
        let mut orelse = lst(vec![]);
        let t = self.cur();
        if t.kind == TokKind::Kw && t.text == "elif" && t.col == if_col {
            let arm_line = t.line;
            self.nxt();
            fe_expr_enter(&t, 1);
            let inner = self.parse_if_tail(if_col);
            fe_expr_leave(1);
            orelse = lst(vec![ns2("line", Val::i(arm_line)), inner]);
        } else if t.kind == TokKind::Kw && t.text == "else" && t.col == if_col {
            self.nxt();
            self.expect(":");
            orelse = self.parse_block(if_col);
        }
        Val::node("if", vec![test, body, orelse])
    }

    fn parse_if_tail(&mut self, if_col: i64) -> Val {
        let test = self.parse_expr_nt();
        self.expect(":");
        let body = self.parse_block(if_col);
        let mut orelse = lst(vec![]);
        let t = self.cur();
        if t.kind == TokKind::Kw && t.text == "elif" && t.col == if_col {
            let arm_line = t.line;
            self.nxt();
            fe_expr_enter(&t, 1);
            let inner = self.parse_if_tail(if_col);
            fe_expr_leave(1);
            orelse = lst(vec![ns2("line", Val::i(arm_line)), inner]);
        } else if t.kind == TokKind::Kw && t.text == "else" && t.col == if_col {
            self.nxt();
            self.expect(":");
            orelse = self.parse_block(if_col);
        }
        Val::node("if", vec![test, body, orelse])
    }

    fn reject_loop_else(&mut self, head: &Token, what: &str) {
        // `else` at the loop's own column belongs to the loop. Silu has
        // no loop else; the self-hosted front end names it the same way
        // (this parser fell through to "unexpected token 'else'")
        let t = self.cur();
        if t.kind == TokKind::Kw && t.text == "else" && t.col == head.col {
            fe_error(&format!("'else' on a {} loop is not part of Silu", what), &t);
        }
    }

    fn parse_while(&mut self) -> Val {
        let head_w = self.cur();
        self.expect("while");
        let test = self.parse_expr_nt();
        self.expect(":");
        let body = self.parse_block(head_w.col);
        self.reject_loop_else(&head_w, "while");
        Val::node("while", vec![test, body])
    }

    fn parse_for_target(&mut self) -> Val {
        // a for-loop target: one name, or several separated by commas -
        // in parentheses and with a trailing comma as in CPython, so
        // `for (a, b) in` and `for a, b, in` are the `for a, b in` this
        // parser already accepted (they used to be "expected token
        // kind"). A subscript or attribute target (CPython assigns each
        // element to it) has no IR form, and neither has a nested tuple:
        // both are refused, in the words of the python front end's choke
        // point and the interpreter's
        let paren = self.at("(");
        if paren {
            self.nxt();
        }
        let t = self.cur();
        if t.kind != TokKind::Name {
            fe_error("Only simple names are supported in for-loop targets", &t);
        }
        let mut names: Vec<Val> = Vec::new();
        let mut single = false;
        loop {
            let nt = self.cur();
            if nt.kind != TokKind::Name {
                fe_error("Only simple names are supported in for-loop targets", &nt);
            }
            names.push(Val::s(&nt.text));
            self.nxt();
            if !self.accept(",") {
                single = true;
                break;
            }
            let it = self.cur();
            if (paren && self.at(")")) || (it.kind == TokKind::Kw && it.text == "in") {
                // a trailing comma: `for (a, b,) in` / `for a, in`
                break;
            }
        }
        if paren {
            self.expect(")");
        }
        if single && names.len() == 1 {
            return ns2("name", names.remove(0));
        }
        ns2("tuple_unpack", lst(names))
    }

    fn parse_for(&mut self) -> Val {
        let head_f = self.cur();
        self.expect("for");
        let target = self.parse_for_target();
        if self.at("[") || self.at(".") {
            // `for xs[0] in` / `for p.n in`: a subscript or attribute
            // target has no IR form (it used to fail on "expected 'in'")
            let t = self.cur();
            fe_error("Only simple names are supported in for-loop targets", &t);
        }
        if self.at(",") {
            // `for (a, b), c in`: a nested tuple target has no IR form
            let t = self.cur();
            fe_error("Only simple names are supported in tuple unpacking", &t);
        }
        self.expect("in");
        let iter_expr = self.parse_expr();
        self.expect(":");
        let body = self.parse_block(head_f.col);
        self.reject_loop_else(&head_f, "for");
        Val::node("for", vec![target, iter_expr, body, lst(vec![])])
    }

    // comprehension target: one name, or `a, b` / `(a, b)` - the two-name
    // forms emit ["tuple", [names]], like the Python frontend (this
    // parser used to reject them with "expected 'in', got ','")
    fn parse_comp_target(&mut self) -> Val {
        let paren = self.cur().kind == TokKind::Op && self.cur().text == "(";
        if paren { self.nxt(); }
        let mut names = vec![ns2("name", Val::s(&self.expect_kind(TokKind::Name).text))];
        while self.cur().kind == TokKind::Op && self.cur().text == "," {
            self.nxt();
            if paren && self.at(")") { break; }
            names.push(ns2("name", Val::s(&self.expect_kind(TokKind::Name).text)));
        }
        if paren { self.expect(")"); }
        if names.len() == 1 { names.remove(0) } else { ns2("tuple", lst(names)) }
    }

    fn stmt_ends_with_colon(&self) -> bool {
        let mut i = self.pos;
        let mut last = self.toks[self.pos].clone();
        while i < self.toks.len() {
            let tk = &self.toks[i];
            if tk.kind == TokKind::Nl || tk.kind == TokKind::End {
                break;
            }
            last = tk.clone();
            i += 1;
        }
        last.kind == TokKind::Op && last.text == ":"
    }

    fn parse_match(&mut self) -> Val {
        let t0 = self.cur();
        if !(t0.kind == TokKind::Name && t0.text == "match") {
            fe_error("expected 'match'", &t0);
        }
        self.nxt();
        let subject = self.parse_expr_nt();
        self.expect(":");
        self.expect_nl();
        let mut cases: Vec<Val> = Vec::new();
        let mut base_col: Option<i64> = None;
        while !self.at_end() {
            let t = self.cur();
            if t.kind == TokKind::Nl {
                self.nxt();
                continue;
            }
            if t.kind != TokKind::Name || t.text != "case" {
                break;
            }
            // the case clauses are one block of their own (parse_block's
            // rules): right of the `match`, all in one column
            if base_col.is_none() {
                if t.col <= t0.col {
                    fe_error("expected an indented block", &t);
                }
                base_col = Some(t.col);
            }
            if t.col < base_col.unwrap() {
                break;
            }
            if t.col > base_col.unwrap() {
                fe_error("unexpected indent", &t);
            }
            self.nxt();
            let pattern = self.parse_pattern();
            let mut guard = Val::Null;
            if self.accept("if") {
                guard = self.parse_expr_nt();
            }
            self.expect(":");
            let body = self.parse_block(t.col);
            cases.push(Val::node("match_case", vec![pattern, guard, body]));
        }
        if base_col.is_none() {
            let t = self.cur();
            fe_error("expected at least one 'case' block", &t);
        }
        Val::node("match", vec![subject, lst(cases)])
    }

    fn fstring_items(&mut self, raw: &str, tok: &Token, is_raw: bool) -> Vec<Val> {
        // the pieces of f".." in source order: ["text", value] for
        // literal text ({{ and }} unescaped, escapes decoded unless the
        // literal is raw) and ["expr", node] for every {expr}, which is
        // re-lexed and parsed as an expression
        let raw_chars: Vec<char> = raw.chars().collect();
        let mut items: Vec<Val> = Vec::new();
        let mut lit: Vec<Val> = Vec::new();
        let n = raw_chars.len();
        let mut i = 0usize;
        while i < n {
            let ch = raw_chars[i];
            if ch == '{' && i + 1 < n && raw_chars[i + 1] == '{' {
                lit.push(Val::s("{"));
                i += 2;
            } else if ch == '}' && i + 1 < n && raw_chars[i + 1] == '}' {
                lit.push(Val::s("}"));
                i += 2;
            } else if ch == '}' {
                // CPython 3.12: "f-string: single '}' is not allowed". It
                // used to become literal text
                fe_error("f-string: single '}' is not allowed", tok);
            } else if ch == '{' {
                flush_text(&mut items, &mut lit, "text", tok.line, is_raw);
                let mut j = i + 1;
                while j < n && raw_chars[j] != '}' {
                    j += 1;
                }
                // CPython 3.12: "f-string: '{' was never closed". The
                // expression used to run to the end of the literal
                if j >= n {
                    fe_error("f-string: '{' was never closed", tok);
                }
                let expr_src: String = raw_chars[i + 1..j].iter().collect();
                let sub_toks = tokenize(&expr_src);
                // mirror silu_fe.fstring_items / the python front end:
                // format specs and conversions are unsupported - LOUD,
                // never silently dropped. A depth-0 ":" is a spec, a
                // depth-0 "!" a conversion; ":" inside [] () {} is a
                // slice/call/lambda and stays legal. This front end used
                // to parse just the leading expression: f"{x:.2f}" and
                // f"{x!r}" came out as fmt(x).
                let mut depth: i64 = 0;
                for st in &sub_toks {
                    if st.kind == TokKind::Op {
                        if st.text == "(" || st.text == "[" || st.text == "{" {
                            depth += 1;
                        } else if st.text == ")" || st.text == "]" || st.text == "}" {
                            depth -= 1;
                        } else if depth == 0 && (st.text == ":" || st.text == "!") {
                            fe_error("f-string format specs/conversions are not supported", tok);
                        }
                    }
                }
                let mut sub_parser = Parser::new(sub_toks);
                FMT.with(|s| s.borrow_mut().fstring_line = tok.line);
                items.push(lst(vec![Val::s("expr"), sub_parser.parse_expr()]));
                FMT.with(|s| s.borrow_mut().fstring_line = 0);
                if sub_parser.cur().kind != TokKind::End {
                    // f"{x=}" lexes as Name '=' - silently dropped once
                    fe_error("f-string expression has trailing tokens (the {x=} debug form is not supported)", tok);
                }
                i = j + 1;
            } else {
                lit.push(Val::s(&ch.to_string()));
                i += 1;
            }
        }
        flush_text(&mut items, &mut lit, "text", tok.line, is_raw);
        items
    }

    fn string_literal(&mut self, toks: &[Token]) -> Val {
        // adjacent string literals are ONE string, as in CPython: plain
        // pieces concatenate, and as soon as one piece is an f-string the
        // whole thing is what CPython's ast (and with it the python front
        // end) makes of it - one fmt(...) call whose neighbouring literal
        // pieces are merged into single constants. Bytes concatenate
        // among themselves only. Every second literal used to fail here
        // with "expected end of line": a legal program this front end and
        // the self-hosted one refused.
        let mut has_bytes = false;
        let mut has_f = false;
        let mut has_str = false;
        for tk in toks {
            if is_bytes_kind(tk.kind) {
                has_bytes = true;
            } else if is_fstr_kind(tk.kind) {
                has_f = true;
            } else {
                has_str = true;
            }
        }
        if has_bytes && (has_str || has_f) {
            fe_error("cannot mix bytes and nonbytes literals", &toks[0]);
        }
        if !has_f {
            let mut out = String::new();
            for tk in toks {
                out.push_str(&if has_bytes { bytes_value(tk) } else { str_value(tk) });
            }
            if has_bytes {
                return ns2("const_b", Val::s(&out));
            }
            return ns2("const", Val::s(&out));
        }
        let mut items: Vec<Val> = Vec::new();
        for tk in toks {
            if is_fstr_kind(tk.kind) {
                let sub = self.fstring_items(&tk.text, tk, tk.kind == TokKind::RawFStr);
                items.extend(sub);
            } else {
                items.push(lst(vec![Val::s("text"), Val::s(&str_value(tk))]));
            }
        }
        items_node(&items)
    }

    fn parse_pattern(&mut self) -> Val {
        let t = self.cur();
        if t.kind == TokKind::Name && t.text == "_" {
            self.nxt();
            return Val::node("match_as", vec![Val::Null, Val::Null]);
        }
        if t.kind == TokKind::Num {
            self.nxt();
            return ns2("match_value", const_num(&t));
        }
        if t.kind == TokKind::Str {
            self.nxt();
            return ns2("match_value", fe_const_str(&t));
        }
        if t.kind == TokKind::Name {
            self.nxt();
            if self.cur().kind == TokKind::Op && self.cur().text == "." {
                self.nxt();
                let member = self.expect_kind(TokKind::Name).text;
                return ns2("match_value",
                           Val::node("attribute", vec![ns2("name", Val::s(&t.text)),
                                                        Val::s(&member)]));
            }
            if self.cur().kind == TokKind::Op && self.cur().text == "(" {
                self.nxt();
                let mut pats: Vec<Val> = Vec::new();
                let mut kattrs: Vec<Val> = Vec::new();
                let mut kpats: Vec<Val> = Vec::new();
                while !(self.cur().kind == TokKind::Op && self.cur().text == ")") {
                    if self.cur().kind == TokKind::Name
                        && self.toks[self.pos + 1].kind == TokKind::Op
                        && self.toks[self.pos + 1].text == "="
                    {
                        let kn = self.nxt().text;
                        self.nxt();
                        kattrs.push(Val::s(&kn));
                        kpats.push(self.parse_pattern());
                    } else {
                        pats.push(self.parse_pattern());
                    }
                    if !self.accept(",") { break; }
                }
                self.expect(")");
                return Val::node("match_class",
                                 vec![ns2("name", Val::s(&t.text)), lst(pats),
                                      lst(kattrs), lst(kpats)]);
            }
            return Val::node("match_as", vec![Val::Null, Val::s(&t.text)]);
        }
        fe_error("unsupported pattern", &t)
    }

    fn parse_return(&mut self) -> Val {
        self.expect("return");
        if self.cur().kind == TokKind::Nl {
            self.expect_nl();
            return ns2("return", Val::Null);
        }
        let value = self.parse_expr();
        self.expect_nl();
        ns2("return", value)
    }

    fn parse_raise(&mut self) -> Val {
        self.expect("raise");
        let t = self.cur();
        if t.kind == TokKind::Nl || t.kind == TokKind::End {
            fe_error("bare 'raise' is not part of Silu", &t);
        }
        let value = self.parse_expr();
        if self.cur().text == "from" {
            let t2 = self.cur();
            fe_error("'raise ... from ...' is not part of Silu", &t2);
        }
        self.expect_nl();
        ns2("raise", value)
    }

    fn parse_del(&mut self) -> Val {
        let tok = self.expect("del");
        let target = self.parse_expr();
        self.expect_nl();
        if target.is_node() && target.head() == "subscript" {
            return Val::node("delete", vec![target.get(1), target.get(2)]);
        }
        fe_error("Delete of Name not supported", &tok);
    }

    fn parse_assert(&mut self) -> Val {
        self.expect("assert");
        let test = self.parse_expr_nt();
        let mut msg = Val::Null;
        if self.accept(",") {
            msg = self.parse_expr_nt();
        }
        self.expect_nl();
        Val::node("assert", vec![test, msg])
    }

    fn parse_simple_stmt(&mut self) -> Val {
        let t = self.cur();
        if t.kind == TokKind::Name
            && self.toks[self.pos + 1].kind == TokKind::Op
            && self.toks[self.pos + 1].text == ":"
            && t.text != "match"
            && t.text != "case"
        {
            let name = self.nxt().text;
            self.nxt(); // ':'
            let anno = self.parse_annotation();
            let mut value = Val::Null;
            if self.accept("=") {
                value = self.parse_expr();
            }
            self.expect_nl();
            return Val::node("ann_assign", vec![Val::s(&name), value, anno]);
        }
        let expr = self.parse_expr();
        let t = self.cur();
        let assign_ops = ["=", "+=", "-=", "*=", "/=", "//=", "%=",
                          "|=", "&=", "^=", "<<=", ">>="];
        if t.kind == TokKind::Op && assign_ops.contains(&t.text.as_str()) {
            // `**=` is left out on purpose: no backend has it (the python
            // front end's choke point refuses it), so the next token ends
            // the statement - "expected end of line"
            self.nxt();
            let mut value = self.parse_expr();
            // a = b = ... = v rolls into one multi_assign like the
            // reference front end (one assign per target, same value). A
            // tuple of names is a target like any other (c = a, b = 1, 2):
            // it used to end the chain here, and `a, b = c = 1, 2` bound
            // the tuple to a bogus assign of its name list
            let mut chain_targets = vec![expr.clone()];
            while self.cur().kind == TokKind::Op && self.cur().text == "="
                && is_names(&value) {
                chain_targets.push(value.clone());
                self.nxt();
                value = self.parse_expr();
            }
            if chain_targets.len() > 1 {
                let stmts: Vec<Val> = chain_targets.iter()
                    .map(|ct| self.assign_to(ct, &value, &t))
                    .collect();
                self.expect_nl();
                return ns2("multi_assign", lst(stmts));
            }
            self.expect_nl();
            if t.text == "=" {
                return self.assign_to(&expr, &value, &t);
            }
            let target = expr;
            let head = target.head().to_string();
            if head == "name" {
                return Val::node("aug_assign", vec![target, Val::s(&t.text), value]);
            }
            if head == "subscript" {
                return Val::node("aug_assign", vec![target, Val::s(&t.text), value]);
            }
            if head == "attribute" {
                return Val::node("attribute_aug_assign",
                                 vec![target.get(1), target.get(2), Val::s(&t.text), value]);
            }
            fe_error("unsupported assignment target", &t);
        }
        if t.kind == TokKind::Op
            && (t.text == "**="
                || (t.text == "@" && self.toks[self.pos + 1].text == "="))
        {
            // `**=` is the one augmented assignment no backend lowers
            // (the C backend compiled it to a plain assignment)
            let optxt = if t.text == "@" { "@=" } else { t.text.as_str() };
            fe_error(&format!("the operator '{}' is not part of Silu", optxt), &t);
        }
        self.expect_nl();
        expr
    }

    fn assign_to(&self, target: &Val, value: &Val, t: &Token) -> Val {
        // the assignment of value to ONE target: a name, obj[key],
        // obj.attr, or a tuple of names. A tuple holding a subscript, an
        // attribute or a nested tuple used to lose that element on this
        // front end and the self-hosted one: `xs[0], xs[1] = 1, 2` became
        // a tuple_assign of no names at all, the compiled program kept
        // the old list where CPython prints the new one
        if target.is_node() {
            let head = target.head();
            if head == "name" {
                return Val::node("assign", vec![target.get(1), value.clone(), Val::Null]);
            }
            if head == "subscript" {
                return Val::node("subscript_assign",
                                 vec![target.get(1), target.get(2), value.clone()]);
            }
            if head == "attribute" {
                return Val::node("assign", vec![target.clone(), value.clone(), Val::Null]);
            }
            if head == "tuple" {
                let mut names: Vec<Val> = Vec::new();
                for item in body_list(&target.get(1)) {
                    if item.is_node() && item.head() == "name" {
                        names.push(item.get(1));
                    } else {
                        fe_error("Only simple names are supported in tuple unpacking", t);
                    }
                }
                return Val::node("tuple_assign", vec![lst(names), value.clone()]);
            }
            if head == "list" {
                fe_error("Assignment to List not supported", t);
            }
        }
        fe_error("unsupported assignment target", t);
    }

    fn parse_expr(&mut self) -> Val {
        let value = self.parse_expr_nt();
        let t = self.cur();
        if t.kind == TokKind::Op && t.text == "," {
            let mut items = vec![value];
            while self.accept(",") {
                let t2 = self.cur();
                if t2.kind == TokKind::Nl || t2.kind == TokKind::End {
                    break;
                }
                if t2.kind == TokKind::Op && t2.text == "=" {
                    break;
                }
                items.push(self.parse_expr_nt());
            }
            return ns2("tuple", lst(items));
        }
        value
    }

    fn parse_expr_nt(&mut self) -> Val {
        let value = self.parse_or();
        let t = self.cur();
        if t.kind == TokKind::Kw && t.text == "if" {
            self.nxt();
            let cond = self.parse_or();
            let t2 = self.cur();
            if !(t2.kind == TokKind::Kw && t2.text == "else") {
                fe_error("expected 'else' in conditional expression", &t2);
            }
            self.nxt();
            fe_expr_enter(&t2, 1);
            let else_val = self.parse_expr_nt();
            fe_expr_leave(1);
            return Val::node("if_expr", vec![cond, value, else_val]);
        }
        value
    }

    fn parse_or(&mut self) -> Val {
        let left = self.parse_and();
        let mut parts = vec![left.clone()];
        while self.accept("or") {
            parts.push(self.parse_and());
        }
        if parts.len() == 1 {
            return left;
        }
        Val::node("or", parts)
    }

    fn parse_and(&mut self) -> Val {
        let left = self.parse_not();
        let mut parts = vec![left.clone()];
        while self.accept("and") {
            parts.push(self.parse_not());
        }
        if parts.len() == 1 {
            return left;
        }
        Val::node("and", parts)
    }

    fn parse_not(&mut self) -> Val {
        if self.accept("not") {
            fe_expr_enter(&self.cur(), 1);
            let operand = self.parse_not();
            fe_expr_leave(1);
            return ns2("not", operand);
        }
        self.parse_compare()
    }

    fn parse_compare(&mut self) -> Val {
        let left = self.parse_bitor();
        let t = self.cur();
        let cmp_ops = ["==", "!=", "<", "<=", ">", ">="];
        if t.kind == TokKind::Op && cmp_ops.contains(&t.text.as_str()) {
            self.nxt();
            let mut right = self.parse_bitor();
            let t2 = self.cur();
            if t2.kind == TokKind::Op && cmp_ops.contains(&t2.text.as_str()) {
                let mut pairs = vec![lst(vec![Val::s(&t.text), left.clone(), right.clone()])];
                loop {
                    let t3 = self.cur();
                    if t3.kind == TokKind::Op && cmp_ops.contains(&t3.text.as_str()) {
                        self.nxt();
                        let nxt2 = self.parse_bitor();
                        pairs.push(lst(vec![Val::s(&t3.text), right.clone(), nxt2.clone()]));
                        right = nxt2;
                    } else {
                        break;
                    }
                }
                return ns2("chained_compare", lst(pairs));
            }
            return Val::node(&t.text, vec![left, right]);
        }
        if t.kind == TokKind::Kw && t.text == "is" {
            self.nxt();
            if self.accept("not") {
                return Val::node("is not", vec![left, self.parse_bitor()]);
            }
            return Val::node("is", vec![left, self.parse_bitor()]);
        }
        if t.kind == TokKind::Kw && t.text == "in" {
            self.nxt();
            let right = self.parse_bitor();
            return Val::node("in", vec![left, right]);
        }
        if t.kind == TokKind::Kw && t.text == "not" {
            self.nxt();
            self.expect("in");
            return Val::node("not in", vec![left, self.parse_bitor()]);
        }
        left
    }

    fn parse_bitor(&mut self) -> Val {
        let mut left = self.parse_bitxor();
        while self.accept("|") {
            left = Val::node("|", vec![left, self.parse_bitxor()]);
        }
        left
    }

    fn parse_bitxor(&mut self) -> Val {
        let mut left = self.parse_bitand();
        while self.accept("^") {
            left = Val::node("^", vec![left, self.parse_bitand()]);
        }
        left
    }

    fn parse_bitand(&mut self) -> Val {
        let mut left = self.parse_shift();
        while self.accept("&") {
            left = Val::node("&", vec![left, self.parse_shift()]);
        }
        left
    }

    fn parse_shift(&mut self) -> Val {
        let mut left = self.parse_add();
        while self.cur().kind == TokKind::Op
            && (self.cur().text == "<<" || self.cur().text == ">>")
        {
            let op = self.nxt().text;
            left = Val::node(&op, vec![left, self.parse_add()]);
        }
        left
    }

    fn parse_add(&mut self) -> Val {
        let mut left = self.parse_mul();
        while self.cur().kind == TokKind::Op
            && (self.cur().text == "+" || self.cur().text == "-")
        {
            let op = self.nxt().text;
            left = Val::node(&op, vec![left, self.parse_mul()]);
        }
        left
    }

    fn parse_mul(&mut self) -> Val {
        let mut left = self.parse_unary();
        while self.cur().kind == TokKind::Op
            && ["*", "/", "//", "%"].contains(&self.cur().text.as_str())
        {
            let op = self.nxt().text;
            left = Val::node(&op, vec![left, self.parse_unary()]);
        }
        left
    }

    // Python grammar: power ::= postfix ["**" unary] and u_expr ::=
    // power | "-" u_expr. Unary binds LOOSER than ** on the left
    // (-2 ** 2 is -(2 ** 2), CPython agrees) and the ** right operand
    // goes through unary (2 ** -2 reaches the pow with a ["-", 2]
    // exponent). The old chain fed parse_unary into the pow BASE: -2 **
    // 2 parsed as (-2) ** 2, a different program than silu_fe and the
    // python front end compile.
    fn parse_pow(&mut self) -> Val {
        let base = self.parse_postfix();
        if self.accept("**") {
            fe_expr_enter(&self.cur(), 1);
            let exponent = self.parse_unary();
            fe_expr_leave(1);
            return Val::node("**", vec![base, exponent]);
        }
        base
    }

    fn parse_unary(&mut self) -> Val {
        let t = self.cur();
        if t.kind == TokKind::Op && t.text == "-" {
            if self.toks[self.pos + 1].kind == TokKind::Num
                && self.toks[self.pos + 1].text == "9223372036854775808"
            {
                self.nxt();
                self.nxt();
                return ns2("const", Val::i(i64::MIN));
            }
            self.nxt();
            fe_expr_enter(&self.cur(), 1);
            let operand = self.parse_unary();
            fe_expr_leave(1);
            return ns2("-", operand);
        }
        if t.kind == TokKind::Op && t.text == "+" {
            self.nxt();
            fe_expr_enter(&self.cur(), 1);
            let operand = self.parse_unary();
            fe_expr_leave(1);
            return ns2("+", operand);
        }
        if t.kind == TokKind::Op && t.text == "~" {
            // no backend has `~`: the IR node used to parse and die in
            // the converter; the reference front end's choke point names
            // it here
            fe_error("the operator '~' is not part of Silu", &t);
        }
        self.parse_pow()
    }

    fn parse_postfix(&mut self) -> Val {
        let mut node = self.parse_atom();
        loop {
            if self.at("(") {
                // the line of a call is its `(` (fmt_note_call)
                let open_tok = self.cur();
                self.nxt();
                let mut args: Vec<Val> = Vec::new();
                let mut kwargs: Vec<Val> = Vec::new();
                while !(self.cur().kind == TokKind::Op && self.cur().text == ")") {
                    if self.cur().kind == TokKind::Name
                        && self.toks[self.pos + 1].kind == TokKind::Op
                        && self.toks[self.pos + 1].text == "="
                    {
                        let k = self.nxt().text;
                        // CPython refuses both of these at compile time;
                        // they used to build a call whose keyword list had
                        // the name twice, or a positional after a keyword
                        for kw in &kwargs {
                            if kw.get(0).as_str() == k {
                                let t = self.cur();
                                fe_error(&format!("keyword argument repeated: {}", k), &t);
                            }
                        }
                        self.expect("=");
                        kwargs.push(lst(vec![Val::s(&k), self.parse_expr_nt()]));
                    } else {
                        if !kwargs.is_empty() {
                            let t = self.cur();
                            fe_error("positional argument follows keyword argument", &t);
                        }
                        args.push(self.parse_expr_nt());
                    }
                    if !self.accept(",") { break; }
                }
                self.expect(")");
                if node.is_node() && node.head() == "name" && node.get(1).as_str() == "fmt" {
                    fmt_note_call(open_tok.line);
                }
                node = Val::node("call", vec![node, lst(args), lst(kwargs)]);
            } else if self.accept("[") {
                if self.accept(":") {
                    let lo = Val::Null;
                    let mut hi = Val::Null;
                    let mut step = Val::Null;
                    if !self.at(":") && !self.at("]") {
                        hi = self.parse_expr_nt();
                    }
                    if self.accept(":") && !self.at("]") {
                        step = self.parse_expr_nt();
                    }
                    let sl = Val::node("slice", vec![lo, hi, step]);
                    node = ns3("subscript", node, self.slice_key(sl));
                } else {
                    let mut index = self.parse_expr_nt();
                    if self.cur().kind == TokKind::Op && self.cur().text == "," {
                        let mut kitems = vec![index];
                        while self.accept(",") {
                            if self.at("]") { break; }
                            kitems.push(self.parse_expr_nt());
                        }
                        index = ns2("tuple", lst(kitems));
                    }
                    if self.accept(":") {
                        let lo2 = index;
                        let mut hi2 = Val::Null;
                        let mut step2 = Val::Null;
                        if !self.at(":") && !self.at("]") {
                            hi2 = self.parse_expr_nt();
                        }
                        if self.accept(":") && !self.at("]") {
                            step2 = self.parse_expr_nt();
                        }
                        let sl2 = Val::node("slice", vec![lo2, hi2, step2]);
                        node = ns3("subscript", node, self.slice_key(sl2));
                    } else {
                        self.expect("]");
                        node = ns3("subscript", node, index);
                    }
                }
            } else if self.accept(".") {
                let attr = self.expect_kind(TokKind::Name).text;
                node = ns3("attribute", node, Val::s(&attr));
            } else {
                return node;
            }
        }
    }

    fn slice_key(&mut self, sl: Val) -> Val {
        // the subscript key of a slice, through the closing ']'. `xs[a:b, c]`
        // - and the trailing comma of `xs[a:b,]` - make the key a tuple
        // holding the slice, as in CPython, where xs[0:2,] is a TypeError
        // on a list, not a slice (the IR of the python front end says so)
        if !self.at(",") {
            self.expect("]");
            return sl;
        }
        let mut kitems = vec![sl];
        while self.accept(",") {
            if self.at("]") {
                break;
            }
            kitems.push(self.parse_expr_nt());
        }
        self.expect("]");
        ns2("tuple", lst(kitems))
    }

    fn parse_atom(&mut self) -> Val {
        let t = self.cur();
        if t.kind == TokKind::Num {
            self.nxt();
            return const_num(&t);
        }
        if is_literal_kind(t.kind) {
            self.nxt();
            if is_literal_kind(self.cur().kind) {
                // the next token is a literal too: implicit concatenation
                let mut toks = vec![t.clone()];
                while is_literal_kind(self.cur().kind) {
                    toks.push(self.nxt());
                }
                return self.string_literal(&toks);
            }
            if is_fstr_kind(t.kind) {
                let items = self.fstring_items(&t.text, &t, t.kind == TokKind::RawFStr);
                return items_node(&items);
            }
            if is_bytes_kind(t.kind) {
                return const_bytes(&t);
            }
            return fe_const_str(&t);
        }
        if t.kind == TokKind::Name {
            self.nxt();
            return ns2("name", Val::s(&t.text));
        }
        if t.kind == TokKind::Kw {
            match t.text.as_str() {
                "lambda" => {
                    self.nxt();
                    // `lambda: expr` has no parameters
                    let mut lparams: Vec<Val> = Vec::new();
                    if !self.at(":") {
                        self.reject_param_default();
                        lparams.push(Val::s(&self.expect_kind(TokKind::Name).text));
                        while self.cur().kind == TokKind::Op && self.cur().text == "," {
                            self.nxt();
                            self.reject_param_default();
                            lparams.push(Val::s(&self.expect_kind(TokKind::Name).text));
                        }
                    }
                    self.reject_param_default();
                    self.expect(":");
                    fe_expr_enter(&t, FE_LAMBDA_FRAMES);
                    let lbody = self.parse_expr_nt();
                    fe_expr_leave(FE_LAMBDA_FRAMES);
                    return Val::node("lambda", vec![lst(lparams), lbody]);
                }
                "None" => {
                    self.nxt();
                    return ns2("const", Val::Null);
                }
                "True" => {
                    self.nxt();
                    return ns2("const", Val::Bool(true));
                }
                "False" => {
                    self.nxt();
                    return ns2("const", Val::Bool(false));
                }
                _ => {}
            }
        }
        if self.accept("(") {
            if self.accept(")") {
                return ns2("tuple", lst(vec![]));
            }
            let first = self.parse_expr_nt();
            if self.accept(",") {
                let mut items = vec![first];
                loop {
                    if self.at(")") { break; }
                    items.push(self.parse_expr_nt());
                    if !self.accept(",") { break; }
                }
                self.expect(")");
                return ns2("tuple", lst(items));
            }
            self.expect(")");
            return first;
        }
        if self.accept("[") {
            let mut items: Vec<Val> = Vec::new();
            if !self.at("]") {
                items.push(self.parse_expr_nt());
                let t = self.cur();
                if t.kind == TokKind::Kw && t.text == "for" {
                    self.nxt();
                    let target = self.parse_comp_target();
                    self.expect("in");
                    let iter_expr = self.parse_or();
                    let mut conds: Vec<Val> = Vec::new();
                    loop {
                        let t2 = self.cur();
                        if t2.kind == TokKind::Kw && t2.text == "if" {
                            self.nxt();
                            conds.push(self.parse_or());
                        } else { break; }
                    }
                    self.expect("]");
                    return Val::node("list_comp", vec![
                        items[0].clone(),
                        lst(vec![lst(vec![
                            target, iter_expr, lst(conds),
                        ])]),
                    ]);
                }
                while self.accept(",") {
                    if self.at("]") { break; }
                    items.push(self.parse_expr_nt());
                }
            }
            self.expect("]");
            return ns2("list", lst(items));
        }
        if self.accept("{") {
            if self.at("}") {
                self.nxt();
                return ns2("dict", lst(vec![]));
            }
            let k = self.parse_expr_nt();
            if self.cur().kind == TokKind::Op && self.cur().text == ":" {
                self.nxt();
                let v = self.parse_expr_nt();
                if self.cur().kind == TokKind::Kw && self.cur().text == "for" {
                    self.nxt();
                    let target = self.parse_comp_target();
                    self.expect("in");
                    let iter_expr = self.parse_or();
                    let mut conds: Vec<Val> = Vec::new();
                    loop {
                        let t3 = self.cur();
                        if t3.kind == TokKind::Kw && t3.text == "if" {
                            self.nxt();
                            conds.push(self.parse_or());
                        } else { break; }
                    }
                    self.expect("}");
                    return Val::node("dict_comp", vec![
                        lst(vec![k, v]),
                        lst(vec![lst(vec![
                            target, iter_expr, lst(conds),
                        ])]),
                    ]);
                }
                let mut items = vec![lst(vec![k, v])];
                while self.accept(",") {
                    if self.at("}") { break; }
                    let k2 = self.parse_expr_nt();
                    self.expect(":");
                    let v2 = self.parse_expr_nt();
                    items.push(lst(vec![k2, v2]));
                }
                self.expect("}");
                return ns2("dict", lst(items));
            }
            if self.cur().kind == TokKind::Kw && self.cur().text == "for" {
                self.nxt();
                let target = self.parse_comp_target();
                self.expect("in");
                let iter_expr = self.parse_or();
                let mut conds: Vec<Val> = Vec::new();
                loop {
                    let t4 = self.cur();
                    if t4.kind == TokKind::Kw && t4.text == "if" {
                        self.nxt();
                        conds.push(self.parse_or());
                    } else { break; }
                }
                self.expect("}");
                return Val::node("set_comp", vec![
                    k,
                    lst(vec![lst(vec![
                        target, iter_expr, lst(conds),
                    ])]),
                ]);
            }
            let mut items = vec![k];
            while self.accept(",") {
                if self.at("}") { break; }
                items.push(self.parse_expr_nt());
            }
            self.expect("}");
            return ns2("set", lst(items));
        }
        fe_error(&format!("unexpected token '{}'", t.text), &t)
    }
}

impl Parser {
    fn new(toks: Vec<Token>) -> Parser { Parser { toks, pos: 0 } }
}

// helper: children of a plain list value
fn body_list(v: &Val) -> Vec<Val> {
    match v { Val::List(items) => items.as_ref().clone(), _ => vec![] }
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        eprintln!("usage: silu-fe <file.si>");
        std::process::exit(2);
    }
    let path = &args[1];
    let src = fs::read_to_string(path).unwrap_or_else(|e| {
        eprintln!("silu-fe: cannot read {}: {}", path, e);
        std::process::exit(1);
    });
    // imports resolve next to the source, like the self-hosted fe's cwd
    if let Some(parent) = Path::new(path).parent() {
        let _ = env::set_current_dir(parent);
    }
    // The parser and the passes over its tree recurse once per level of
    // nesting, and this is a debug build with frames to match: its stack
    // ran out at 1,300 nested lambdas (a crash where every other plane
    // refuses; silu_fe.si has the same shape and 2,300). A thread of its
    // own with a large stack; fe_expr_enter still refuses what nests
    // past FE_MAX_FRAMES, so the two front ends refuse the same programs
    // whatever build this is.
    let src = std::sync::Arc::new(src);
    let json = match std::thread::Builder::new()
        .stack_size(512 * 1024 * 1024)
        .spawn({
            let src = std::sync::Arc::clone(&src);
            move || compile(&src)
        }) {
        // no thread to be had: the main thread's stack, as before
        Err(_) => compile(&src),
        Ok(handle) => match handle.join() {
            Ok(json) => json,
            Err(_) => {
                eprintln!("silu-fe: the parser panicked");
                std::process::exit(1);
            }
        },
    };
    let stdout = std::io::stdout();
    let mut lock = stdout.lock();
    let _ = lock.write_all(json.as_bytes());
    let _ = lock.write_all(b"\n");
}

fn compile(src: &str) -> String {
    // A source with nothing in it is refused, as the python front end
    // refuses it ("Source code is empty"): this front end and the
    // self-hosted one used to answer an empty module, which the
    // self-hosted compiler cannot build (siluc1 emits an empty .ll for
    // it). A file holding only comments is a program - an empty module
    // that builds.
    if src.trim().is_empty() {
        eprintln!("silu-fe error line 1: source code is empty");
        std::process::exit(1);
    }
    let mut parser = Parser::new(tokenize(src));
    let module = parser.parse_module();
    let mut alias_names: Vec<String> = Vec::new();
    let mut alias_exports: Vec<Rc<RefCell<Vec<String>>>> = Vec::new();
    // [names, owners] of every module-level name so far; the entry file
    // registers first, under <main>
    let mut bound = Bound { names: Vec::new(), owners: Vec::new() };
    fe_claim_names(&mut bound, &fe_scope_names(&body_list(&module.get(1))), "<main>");
    let module = fe_expand_imports(module, &mut Vec::new(), &mut Vec::new(),
                                   &mut alias_names, &mut alias_exports, &mut bound);
    // every file rewrote its own statements inside fe_expand_imports
    let module = hoist_module(&module);
    json_dumps(&module)
}

// ---------- cross-file import expansion + nested-import hoisting ----------
// `m.X` rewrites to the plain name `X` per FILE, with the module names
// that file's own import statements bind (import m binds m, import m as
// f binds f alone, a from-import binds no module name). The rewrite used
// to run once over the inlined program with every alias of every file,
// so a module one file imported was a name in every other file too.

type Exports = Vec<Rc<RefCell<Vec<String>>>>;

fn fe_drop_tail(xs: &[Val]) -> Vec<Val> {
    let n = xs.len();
    xs.iter().take(n.saturating_sub(1)).cloned().collect()
}

fn fe_collect_exports(stmts: &[Val]) -> Vec<String> {
    // the module names `import m` rewrites `m.X` for. The python front
    // end collects them from the ast (every def/class and every Name
    // assign target); this IR-level twin has to agree with it:
    // `class C(Enum)` is an enum_def node here, and `A = B = 3` one
    // multi_assign holding two assigns.
    let mut out = Vec::new();
    for st in stmts {
        if st.is_node() {
            let op = st.head();
            if op == "func_def" || op == "class_def" || op == "enum_def" {
                out.push(st.get(1).as_str());
            } else if op == "assign" || op == "ann_assign" {
                if let Some(name) = st.get(1).str_or() {
                    out.push(name);
                }
            } else if op == "multi_assign" {
                for sub in body_list(&st.get(1)) {
                    if sub.is_node() {
                        if let Some(name) = sub.get(1).str_or() {
                            out.push(name);
                        }
                    }
                }
            }
        }
    }
    out
}

fn hg_in_list(names: &[String], name: &str) -> bool {
    names.iter().any(|n| n == name)
}

fn export_list_contains(exp: &Rc<RefCell<Vec<String>>>, name: &str) -> bool {
    exp.borrow().iter().any(|e| e == name)
}

fn fe_alias_index(names: &[String], name: &str) -> i64 {
    for (i, n) in names.iter().enumerate() {
        if n == name {
            return i as i64;
        }
    }
    -1
}

fn fe_register_alias(aname: &str, src_name: &str,
                     alias_names: &mut Vec<String>, alias_exports: &mut Exports) {
    let si = fe_alias_index(alias_names, src_name);
    if si < 0 { return; }
    let ti = fe_alias_index(alias_names, aname);
    if ti < 0 {
        alias_names.push(aname.to_string());
        alias_exports.push(alias_exports[si as usize].clone());
    } else {
        let additions: Vec<String> = alias_exports[si as usize].borrow()
            .iter().cloned().collect();
        for en in additions {
            if !export_list_contains(&alias_exports[ti as usize], &en) {
                alias_exports[ti as usize].borrow_mut().push(en);
            }
        }
    }
}

fn parse_file_module(path: &str) -> Val {
    let src = fs::read_to_string(path).unwrap_or_default();
    let mut parser = Parser::new(tokenize(&src));
    parser.parse_module()
}

/// [names, owners] of every module-level name registered so far, for
/// the import collision check (fe_claim_names)
struct Bound {
    names: Vec<String>,
    owners: Vec<String>,
}

/// mirrors importer._missing_module: the same words on the three front
/// ends, so a test can ask for them by one needle
fn fe_missing_module(name: &str) -> String {
    let mut text = format!(
        "import of '{}': there is no {}.si next to the importing file, and Silu has no module of that name (CPython: ModuleNotFoundError: No module named '{}')",
        name, name, name);
    if name == "c" {
        text.push_str("; the C functions are declared with 'from c import ...'");
    }
    text
}

/// an import that resolves to no .si file is refused where it stands
/// (2026-12-23; mirrors importer._refuse_import). It used to be left in
/// place as a "foreign module", the program ran on without the module,
/// and the first use of its name failed as a NameError. Known without a
/// file: `from c import ...` (a c_extern node by now) and `from
/// __future__ import ...`
fn fe_tail_line(out: &[Val]) -> i64 {
    // the line of the statement about to be handled: its own marker (0
    // when there is none). A refusal reports this line - the parser's
    // own prefix, so the front ends' words compare after the prefix goes
    if let Some(last) = out.last() {
        if last.is_node() && last.head() == "line" {
            if let Val::Int(n) = last.get(1) { return n; }
        }
    }
    0
}

fn fe_refuse_import(line: i64, text: &str) -> ! {
    eprintln!("silu-fe error line {}: {}", line, text);
    std::process::exit(1)
}

/// one name of a plain `import a, b`
fn fe_refuse_plain_import(line: i64, name: &str) -> ! {
    if name.contains('.') {
        fe_refuse_import(line, &format!(
            "import of '{}': a Silu module is a single name - a .si file next to the importing file; dotted names are not part of Silu",
            name))
    } else {
        fe_refuse_import(line, &fe_missing_module(name))
    }
}

/// a `from x import ...` whose module is no .si file: refused unless it
/// is `from __future__ import ...` (then the caller keeps the node)
fn fe_refuse_from_import(line: i64, fmod: &Val, level: &Val) {
    let name = match fmod { Val::Str(s) => s.clone(), _ => String::new() };
    if matches!(fmod, Val::Null) || !matches!(level, Val::Int(0)) {
        fe_refuse_import(line, "relative imports are not part of Silu: a module is a .si file next to the importing file");
    } else if name.contains('.') {
        fe_refuse_import(line, &format!(
            "import of '{}': a Silu module is a single name - a .si file next to the importing file; dotted names are not part of Silu",
            name));
    } else if name != "__future__" {
        fe_refuse_import(line, &fe_missing_module(&name));
    }
}

fn fe_expand_imports(modv: Val, seen: &mut Vec<String>, stack: &mut Vec<String>,
                     alias_names: &mut Vec<String>, alias_exports: &mut Exports,
                     bound: &mut Bound) -> Val {
    let stmts = body_list(&modv.get(1));
    // this file's own module-level names, taken before anything is
    // spliced into it: the alias-reuse check is about this file alone
    let own = fe_scope_names(&stmts);
    let mut out: Vec<Val> = Vec::new();
    // out[i] is this file's own statement iff is_own[i]: the others are
    // spliced in, already rewritten against the file they came from
    let mut is_own: Vec<bool> = Vec::new();
    // the module names this file's own statements may write `name.X` for
    let mut visible: Vec<String> = Vec::new();
    for st in &stmts {
        if st.is_node() && st.head() == "import" {
            let pairs = body_list(&st.get(1));
            let st_line = fe_tail_line(&out);
            // the statement's own line marker goes with the statement:
            // every name inlines (one without a .si file is refused,
            // and fe_refuse_plain_import never returns), so nothing of
            // the node stays
            if !out.is_empty() {
                let last = out.last().unwrap();
                if last.is_node() && last.head() == "line" {
                    out = fe_drop_tail(&out);
                    is_own.pop();
                }
            }
            for pr in &pairs {
                let nm = pr.get(0).as_str();
                let path = format!("{}.si", nm);
                if !Path::new(&path).exists() {
                    fe_refuse_plain_import(st_line, &nm);
                }
                fe_check_alias_reuse(&fe_bound_alias(pr), &own);
                if stack.iter().any(|s| s == &path) {
                    eprintln!("M4 import error: import cycle through '{}'", path);
                    std::process::exit(1);
                }
                if !seen.iter().any(|s| s == &path) {
                    seen.push(path.clone());
                    stack.push(path.clone());
                    let sub_mod = parse_file_module(&path);
                    // the file's OWN names, taken before its imports
                    // splice into it (a diamond: b and c both inline
                    // a; a's names are a's, not b's and c's)
                    let sub_own = fe_scope_names(&body_list(&sub_mod.get(1)));
                    let sub_mod = fe_expand_imports(sub_mod, seen, stack,
                                                    alias_names, alias_exports, bound);
                    stack.pop();
                    fe_claim_names(bound, &sub_own, &path);
                    for sst in body_list(&sub_mod.get(1)) {
                        out.push(sst);
                        is_own.push(false);
                    }
                    let sub_exports = fe_collect_exports(&body_list(&sub_mod.get(1)));
                    let ai = fe_alias_index(alias_names, &nm);
                    if ai < 0 {
                        alias_names.push(nm.clone());
                        alias_exports.push(Rc::new(RefCell::new(sub_exports)));
                    } else {
                        for en in sub_exports {
                            if !export_list_contains(&alias_exports[ai as usize], &en) {
                                alias_exports[ai as usize].borrow_mut().push(en);
                            }
                        }
                    }
                }
                let asn = pr.get(1);
                let bound_name = if !matches!(asn, Val::Null) && asn.as_str() != nm {
                    fe_register_alias(&asn.as_str(), &nm, alias_names, alias_exports);
                    asn.as_str().to_string()
                } else {
                    nm.clone()
                };
                if !hg_in_list(&visible, &bound_name) {
                    visible.push(bound_name);
                }
            }
        } else if st.is_node() && st.head() == "from_import" {
            let fmod = st.get(1);
            let flevel = st.get(3);
            let fmod_str = match &fmod { Val::Str(s) => s.clone(), _ => String::new() };
            // relative or dotted: refused (fe_refuse_from_import never
            // returns when it refuses)
            if matches!(fmod, Val::Null) || !matches!(flevel, Val::Int(0))
                || fmod_str.contains('.') {
                fe_refuse_from_import(fe_tail_line(&out), &fmod, &flevel);
            }
            let fpath = format!("{}.si", fmod_str);
            if Path::new(&fpath).exists() {
                fe_check_alias_reuse(&fmod_str, &own);
                if !out.is_empty() {
                    let last = out.last().unwrap().clone();
                    if last.is_node() && last.head() == "line" {
                        out = fe_drop_tail(&out);
                        is_own.pop();
                    }
                }
                if stack.iter().any(|s| s == &fpath) {
                    eprintln!("M4 import error: import cycle through '{}'", fpath);
                    std::process::exit(1);
                }
                if !seen.iter().any(|s| s == &fpath) {
                    seen.push(fpath.clone());
                    stack.push(fpath.clone());
                    let fmod_ir = parse_file_module(&fpath);
                    let fmod_own = fe_scope_names(&body_list(&fmod_ir.get(1)));
                    let fmod_ir = fe_expand_imports(fmod_ir, seen, stack,
                                                    alias_names, alias_exports, bound);
                    stack.pop();
                    fe_claim_names(bound, &fmod_own, &fpath);
                    for fst in body_list(&fmod_ir.get(1)) {
                        out.push(fst);
                        is_own.push(false);
                    }
                    let fexports = fe_collect_exports(&body_list(&fmod_ir.get(1)));
                    let fai = fe_alias_index(alias_names, &fmod_str);
                    if fai < 0 {
                        alias_names.push(fmod_str.clone());
                        alias_exports.push(Rc::new(RefCell::new(fexports)));
                    } else {
                        for en2 in fexports {
                            if !export_list_contains(&alias_exports[fai as usize], &en2) {
                                alias_exports[fai as usize].borrow_mut().push(en2);
                            }
                        }
                    }
                }
            } else {
                // `from __future__ import ...` is the one import that
                // reaches the two lines below: it stays in the tree
                // without a file. Any other is refused here
                fe_refuse_from_import(fe_tail_line(&out), &fmod, &flevel);
                out.push(st.clone());
                is_own.push(true);
            }
        } else {
            out.push(st.clone());
            is_own.push(true);
        }
    }
    let (mod2, own_flags) = fe_hoist_nested(ns2("module", lst(out)), seen, stack,
                                            alias_names, alias_exports, bound, &own,
                                            &mut visible, &is_own);
    if visible.is_empty() {
        return mod2;
    }
    // this file's own statements, against this file's own imports
    let mut vis_names: Vec<String> = Vec::new();
    let mut vis_exports: Exports = Vec::new();
    for vn in &visible {
        vis_names.push(vn.clone());
        vis_exports.push(alias_exports[fe_alias_index(alias_names, vn) as usize].clone());
    }
    let mut body2: Vec<Val> = Vec::new();
    for (b, st2) in body_list(&mod2.get(1)).iter().enumerate() {
        if own_flags[b] {
            body2.push(fe_rewrite_aliases(st2, &vis_names, &vis_exports));
        } else {
            body2.push(st2.clone());
        }
    }
    ns2("module", lst(body2))
}

fn fe_load_splice(path: &str, nm: &str, seen: &mut Vec<String>, stack: &mut [String],
                  alias_names: &mut Vec<String>, alias_exports: &mut Exports,
                  bound: &mut Bound) -> Vec<Val> {
    let mut stmts: Vec<Val> = Vec::new();
    if stack.iter().any(|s| s == path) {
        eprintln!("M4 import error: import cycle through '{}'", path);
        std::process::exit(1);
    }
    if !seen.iter().any(|s| s == path) {
        seen.push(path.to_string());
        let mut nstack = stack.to_vec();
        nstack.push(path.to_string());
        let mut sub = parse_file_module(path);
        let sub_own = fe_scope_names(&body_list(&sub.get(1)));
        sub = fe_expand_imports(sub, seen, &mut nstack, alias_names, alias_exports, bound);
        fe_claim_names(bound, &sub_own, path);
        for s in body_list(&sub.get(1)) {
            stmts.push(s);
        }
        let exports = fe_collect_exports(&body_list(&sub.get(1)));
        let ai = fe_alias_index(alias_names, nm);
        if ai < 0 {
            alias_names.push(nm.to_string());
            alias_exports.push(Rc::new(RefCell::new(exports)));
        } else {
            for en in exports {
                if !export_list_contains(&alias_exports[ai as usize], &en) {
                    alias_exports[ai as usize].borrow_mut().push(en);
                }
            }
        }
    }
    stmts
}

fn fe_collect_imports_list(stmts: &[Val], found: &mut Vec<Val>) {
    // found takes [node, line]: an import inside a body is refused on
    // the line its own body's marker gives it
    let mut line: i64 = 0;
    for st in stmts {
        if st.is_node() {
            let op = st.head();
            if op == "line" {
                if let Val::Int(n) = st.get(1) { line = n; }
            } else if op == "import" || op == "from_import" {
                found.push(lst(vec![st.clone(), Val::Int(line)]));
            } else {
                fe_collect_imports_into(st, found);
            }
        }
    }
}

fn fe_collect_imports_into(st: &Val, found: &mut Vec<Val>) {
    if !st.is_node() { return; }
    let op = st.head();
    if op == "func_def" || op == "class_def" {
        fe_collect_imports_list(&body_list(&st.get(3)), found);
    } else if op == "if" {
        fe_collect_imports_list(&body_list(&st.get(2)), found);
        fe_collect_imports_list(&body_list(&st.get(3)), found);
    } else if op == "while" {
        fe_collect_imports_list(&body_list(&st.get(2)), found);
    } else if op == "for" {
        fe_collect_imports_list(&body_list(&st.get(3)), found);
    } else if op == "match" {
        for cs in body_list(&st.get(2)) {
            fe_collect_imports_list(&body_list(&cs.get(3)), found);
        }
    }
}

fn fe_node_in_list(xs: &[Val], node: &Val) -> bool {
    xs.iter().any(|x| x == node)
}

fn fe_target_names(target: &Val, out: &mut Vec<String>) {
    if let Some(name) = target.str_or() {
        out.push(name);
        return;
    }
    if !target.is_node() { return; }
    if target.head() == "name" {
        if let Some(name) = target.get(1).str_or() {
            out.push(name);
        }
    } else if target.head() == "tuple_unpack" {
        for nm in body_list(&target.get(1)) {
            if let Some(name) = nm.str_or() {
                out.push(name);
            }
        }
    }
}

fn fe_scope_names_list(stmts: &[Val], out: &mut Vec<String>) {
    for st in stmts {
        if !st.is_node() { continue; }
        let op = st.head();
        if op == "func_def" || op == "class_def" || op == "enum_def" {
            out.push(st.get(1).as_str());
        } else if op == "export_stmt" {
            out.push(st.get(2).get(1).as_str());
        } else if op == "assign" || op == "ann_assign" {
            if let Some(name) = st.get(1).str_or() {
                out.push(name);
            }
        } else if op == "multi_assign" {
            for sub in body_list(&st.get(1)) {
                fe_scope_names_list(&[sub.clone()], out);
            }
        } else if op == "aug_assign" || op == "for" {
            fe_target_names(&st.get(1), out);
        } else if op == "tuple_assign" {
            for nm in body_list(&st.get(1)) {
                if let Some(name) = nm.str_or() {
                    out.push(name);
                }
            }
        } else if op == "if" {
            fe_scope_names_list(&body_list(&st.get(2)), out);
            fe_scope_names_list(&body_list(&st.get(3)), out);
        } else if op == "while" {
            fe_scope_names_list(&body_list(&st.get(2)), out);
        } else if op == "match" {
            for cs in body_list(&st.get(2)) {
                fe_scope_names_list(&body_list(&cs.get(3)), out);
            }
        }
    }
}

fn fe_scope_names(stmts: &[Val]) -> Vec<String> {
    // the names a file binds in its own module scope, for the import
    // collision check (importer._file_scope_names): every statement
    // directly at module level and inside top-level if/while/for/match
    // bodies - not inside a def or class body, which is another scope.
    // Import nodes bind nothing the IR names (`from m import x` of an
    // inlined module binds m's own name; one kept in the tree binds
    // none of the inlined program's).
    let mut out = Vec::new();
    fe_scope_names_list(stmts, &mut out);
    out
}

fn fe_claim_names(bound: &mut Bound, names: &[String], label: &str) {
    // register one file's module-level names. Imported files are
    // inlined into ONE module, so a name two files bind would silently
    // replace one other (m1.total, m2.total are distinct in Python);
    // refuse it, in the reference front end's words
    let mut sorted: Vec<String> = names.to_vec();
    sorted.sort();
    for nm in &sorted {
        if let Some(k) = bound.names.iter().position(|bn| bn == nm) {
            let owner = bound.owners[k].clone();
            if owner == label {
                // the same file binds it twice (`i = 0` and a later
                // `i += 1`): one name, as in the reference front end's set
                continue;
            }
            eprintln!(
                "M4 import error: import collision: the name '{}' is bound at module level in both {} and {}; imported files are inlined into one module, so their module-level names must differ",
                nm, owner, label);
            std::process::exit(1);
        }
        bound.names.push(nm.clone());
        bound.owners.push(label.to_string());
    }
}

fn fe_subst_pass_list(stmts: &[Val], consumed: &[Val]) -> Vec<Val> {
    stmts.iter().map(|st| fe_subst_pass_stmt(st, consumed)).collect()
}

fn fe_subst_pass_stmt(st: &Val, consumed: &[Val]) -> Val {
    if !st.is_node() { return st.clone(); }
    let op = st.head();
    if op == "import" || op == "from_import" {
        if fe_node_in_list(consumed, st) {
            return n0("pass");
        }
        return st.clone();
    }
    if op == "func_def" {
        let new_body = lst(fe_subst_pass_list(&body_list(&st.get(3)), consumed));
        if st.len() > 6 {
            return Val::node("func_def", vec![st.get(1), st.get(2), new_body,
                                              st.get(4), st.get(5), st.get(6)]);
        }
        return Val::node("func_def", vec![st.get(1), st.get(2), new_body,
                                          st.get(4), st.get(5)]);
    }
    if op == "class_def" {
        return Val::node("class_def", vec![st.get(1), st.get(2),
                                           lst(fe_subst_pass_list(&body_list(&st.get(3)), consumed))]);
    }
    if op == "if" {
        return Val::node("if", vec![st.get(1),
                                    lst(fe_subst_pass_list(&body_list(&st.get(2)), consumed)),
                                    lst(fe_subst_pass_list(&body_list(&st.get(3)), consumed))]);
    }
    if op == "while" {
        return Val::node("while", vec![st.get(1),
                                       lst(fe_subst_pass_list(&body_list(&st.get(2)), consumed))]);
    }
    if op == "for" {
        return Val::node("for", vec![st.get(1), st.get(2),
                                     lst(fe_subst_pass_list(&body_list(&st.get(3)), consumed)),
                                     st.get(4)]);
    }
    if op == "match" {
        let mut ncases: Vec<Val> = Vec::new();
        for cs in body_list(&st.get(2)) {
            ncases.push(Val::node("match_case", vec![cs.get(1), cs.get(2),
                                                     lst(fe_subst_pass_list(&body_list(&cs.get(3)), consumed))]));
        }
        return Val::node("match", vec![st.get(1), lst(ncases)]);
    }
    st.clone()
}

// [module, own-flags]: own-flags[i] says whether the module's statement
// i is the expanding file's own (fe_expand_imports)
fn fe_hoist_nested(modv: Val, seen: &mut Vec<String>, stack: &mut [String],
                   alias_names: &mut Vec<String>, alias_exports: &mut Exports,
                   bound: &mut Bound, own: &[String], visible: &mut Vec<String>,
                   is_own: &[bool]) -> (Val, Vec<bool>) {
    let stmts = body_list(&modv.get(1));
    let mut inserts: Vec<Vec<Val>> = Vec::new();
    let mut consumed: Vec<Val> = Vec::new();
    let mut any_consumed = false;
    for st in &stmts {
        let mut found: Vec<Val> = Vec::new();
        fe_collect_imports_into(st, &mut found);
        let mut spliced: Vec<Val> = Vec::new();
        for pair in &found {
            let nd = pair.get(0);
            let nd_line = match pair.get(1) { Val::Int(n) => n, _ => 0 };
            let op = nd.head();
            if op == "from_import" {
                let fmod = nd.get(1);
                let fnlevel = nd.get(3);
                let fmod_str = match &fmod { Val::Str(s) => s.clone(), _ => String::new() };
                // relative or dotted: refused (fe_refuse_from_import
                // never returns when it refuses)
                if matches!(fmod, Val::Null) || !matches!(fnlevel, Val::Int(0))
                    || fmod_str.contains('.') {
                    fe_refuse_from_import(nd_line, &fmod, &fnlevel);
                }
                let fpath = format!("{}.si", fmod_str);
                if Path::new(&fpath).exists() {
                    fe_check_alias_reuse(&fmod_str, own);
                    let more = fe_load_splice(&fpath, &fmod_str, seen, stack,
                                              alias_names, alias_exports, bound);
                    for s in more { spliced.push(s); }
                    consumed.push(nd.clone());
                    any_consumed = true;
                } else {
                    // `from __future__ import ...` is the one import that
                    // is neither inlined nor refused (nothing of it is
                    // hoisted; the node stays where it is)
                    fe_refuse_from_import(nd_line, &fmod, &fnlevel);
                }
            } else {
                // every name inlines or the import is refused where it
                // stands: the node becomes a pass
                let pairs = body_list(&nd.get(1));
                for pr in &pairs {
                    let nm = pr.get(0).as_str();
                    let path = format!("{}.si", nm);
                    if !Path::new(&path).exists() {
                        fe_refuse_plain_import(nd_line, &nm);
                    }
                    let asn2 = pr.get(1);
                    if !matches!(asn2, Val::Null) && asn2.as_str() != nm {
                        fe_check_alias_reuse(&asn2.as_str(), own);
                    } else {
                        fe_check_alias_reuse(&nm, own);
                    }
                    let more2 = fe_load_splice(&path, &nm, seen, stack,
                                               alias_names, alias_exports, bound);
                    for s2 in more2 { spliced.push(s2); }
                    let bound_name = if !matches!(asn2, Val::Null) && asn2.as_str() != nm {
                        asn2.as_str().to_string()
                    } else {
                        nm.clone()
                    };
                    if !hg_in_list(&visible, &bound_name) {
                        visible.push(bound_name);
                    }
                    // after the splice: fe_load_splice is what registers
                    // the module's own name the alias refers to
                    if !matches!(asn2, Val::Null) && asn2.as_str() != nm {
                        fe_register_alias(&asn2.as_str(), &nm, alias_names, alias_exports);
                    }
                }
                consumed.push(nd.clone());
                any_consumed = true;
            }
        }
        inserts.push(spliced);
    }
    let mut out: Vec<Val> = Vec::new();
    let mut out_own: Vec<bool> = Vec::new();
    for (i, st) in stmts.iter().enumerate() {
        let sp = inserts[i].clone();
        if !sp.is_empty() && !out.is_empty() {
            let last = out.last().unwrap().clone();
            if last.is_node() && last.head() == "line" {
                let marker = out.pop().unwrap();
                let marker_own = out_own.pop().unwrap();
                for s3 in sp { out.push(s3); out_own.push(false); }
                out.push(marker);
                out_own.push(marker_own);
            } else {
                for s3 in sp { out.push(s3); out_own.push(false); }
            }
        } else {
            for s3 in sp { out.push(s3); out_own.push(false); }
        }
        if any_consumed {
            out.push(fe_subst_pass_stmt(st, &consumed));
        } else {
            out.push(st.clone());
        }
        out_own.push(is_own[i]);
    }
    (ns2("module", lst(out)), out_own)
}

/// the name an `import` pair binds: its alias, else the module's own
fn fe_bound_alias(pr: &Val) -> String {
    let asn = pr.get(1);
    if !matches!(asn, Val::Null) && asn.as_str() != pr.get(0).as_str() {
        asn.as_str()
    } else {
        pr.get(0).as_str()
    }
}

fn fe_check_alias_reuse(name: &str, own: &[String]) {
    // the name of a module this file imports is one the same file binds
    // at module level (`import leafx` and a later `leafx = Q(3)`). After
    // the inlining there is one module-level `leafx`; as the alias it is
    // never read (every `leafx.X` became `X`), as the variable it would
    // be read where Python still reads the module. Refuse, in the
    // reference front end's words.
    if hg_in_list(own, name) {
        eprintln!("M4 import error: import alias reused: the name '{}' names an imported module and is bound again at module level; imported files are inlined into one module, so that name cannot also be a variable", name);
        std::process::exit(1);
    }
}

fn fe_alias_shadowed(alias_names: &[String], bound: &[String]) -> Vec<String> {
    // the imported modules' names that `bound` (what one function binds)
    // holds as plain variables
    let mut out: Vec<String> = Vec::new();
    for a in alias_names {
        if hg_in_list(bound, a) {
            out.push(a.clone());
        }
    }
    out
}

fn fe_alias_scope(shadowed: &[String], more: &[String]) -> Vec<String> {
    // shadowed + more in a fresh list: the aliases a nested scope cannot
    // use as modules
    let mut out: Vec<String> = shadowed.to_vec();
    for nm in more {
        if !hg_in_list(&out, nm) {
            out.push(nm.clone());
        }
    }
    out
}

fn fe_param_names(params: &Val) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    for p in body_list(params) {
        if let Some(name) = p.str_or() {
            out.push(name);
        }
    }
    out
}

fn fe_comp_target_names(node: &Val) -> Vec<String> {
    // the targets of a comprehension's own `for` clause
    let mut out: Vec<String> = Vec::new();
    for gen in body_list(&node.get(2)) {
        hoist_target_names(&gen.get(0), &mut out);
    }
    out
}

fn fe_rewrite_scope(node: &Val, alias_names: &[String], alias_exports: &Exports,
                    shadowed: &[String]) -> Val {
    // fe_rewrite_aliases over one scope. `shadowed` names the aliases
    // that this scope, or a function enclosing it, binds as a variable:
    // there `a.X` is an attribute of that variable and stays what it is
    // (a parameter named like an imported module used to read the
    // module's global instead of its own field).
    if node.is_scalar() {
        return node.clone();
    }
    if node.is_node() {
        let op = node.head();
        if op == "attribute" && node.len() >= 3 {
            let base = node.get(1);
            if base.is_node() && base.head() == "name" {
                let an = base.get(1).as_str();
                let ai = fe_alias_index(alias_names, &an);
                if ai >= 0 && !hg_in_list(shadowed, &an)
                    && export_list_contains(&alias_exports[ai as usize],
                                            &node.get(2).as_str()) {
                    return ns2("name", node.get(2));
                }
            }
        }
        if op == "func_def" && node.len() >= 4 {
            let inner = fe_alias_scope(shadowed, &fe_alias_shadowed(
                alias_names, &hoist_bound_names(&node.get(2), &node.get(3))));
            let mut out = vec![Val::s(op)];
            for (i, c) in body_list(node).into_iter().enumerate().skip(1) {
                if i == 3 {
                    out.push(fe_rewrite_scope(&c, alias_names, alias_exports, &inner));
                } else {
                    out.push(fe_rewrite_scope(&c, alias_names, alias_exports, shadowed));
                }
            }
            return lst(out);
        }
        if op == "lambda" && node.len() >= 3 {
            let inner = fe_alias_scope(shadowed,
                &fe_alias_shadowed(alias_names, &fe_param_names(&node.get(1))));
            return lst(vec![
                Val::s("lambda"),
                fe_rewrite_scope(&node.get(1), alias_names, alias_exports, shadowed),
                fe_rewrite_scope(&node.get(2), alias_names, alias_exports, &inner),
            ]);
        }
        if op == "list_comp" || op == "set_comp" || op == "dict_comp" {
            let inner = fe_alias_scope(shadowed, &fe_alias_shadowed(
                alias_names, &fe_comp_target_names(node)));
            let mut ngens: Vec<Val> = Vec::new();
            for g in body_list(&node.get(2)) {
                // the iterable is evaluated where the comprehension
                // stands; the conditions and the element inside it
                let mut nconds: Vec<Val> = Vec::new();
                for c in body_list(&g.get(2)) {
                    nconds.push(fe_rewrite_scope(&c, alias_names, alias_exports, &inner));
                }
                ngens.push(lst(vec![
                    g.get(0),
                    fe_rewrite_scope(&g.get(1), alias_names, alias_exports, shadowed),
                    lst(nconds),
                ]));
            }
            return lst(vec![
                Val::s(op),
                fe_rewrite_scope(&node.get(1), alias_names, alias_exports, &inner),
                lst(ngens),
            ]);
        }
        let mut out = vec![Val::s(op)];
        for c in body_list(node).into_iter().skip(1) {
            out.push(fe_rewrite_scope(&c, alias_names, alias_exports, shadowed));
        }
        return lst(out);
    }
    // plain list
    let mut out2: Vec<Val> = Vec::new();
    for c in body_list(node) {
        out2.push(fe_rewrite_scope(&c, alias_names, alias_exports, shadowed));
    }
    lst(out2)
}

fn fe_rewrite_aliases(node: &Val, alias_names: &[String], alias_exports: &Exports) -> Val {
    fe_rewrite_scope(node, alias_names, alias_exports, &[])
}

// ---------- nested def / lambda hoisting ----------

// ---------- nested def / lambda hoisting ----------

/// One function's view while its body is rewritten: `mangled` prefixes
/// the nested defs it declares and ren_src / ren_dst map their source
/// names to it (all of them, before the body is walked - a sibling may
/// be called ahead of its def). `bound` is what the function itself
/// binds, `outer` the same for every enclosing function: a free name of
/// a nested function that is in `outer` is a capture, whatever else it
/// is at module level.
#[derive(Clone, Default)]
struct HScope {
    mangled: String,
    bound: Vec<String>,
    outer: Vec<String>,
    ren_src: Vec<String>,
    ren_dst: Vec<String>,
}

fn hoist_error(msg: &str) -> ! {
    eprintln!("{}", msg);
    std::process::exit(1);
}

// ---------- the module's own layout ----------
// Three facts hold between statements, which one statement cannot see
// (the reference front end's importer._flag_module_layout walks the
// same statements): a def inside one of the module's compound
// statements, a second def or class of a name the module's top level
// already defined, and a module-level read of a function the module
// defines further down. Each compiled to another answer than CPython's
// (`if c: def f` answered the other branch's f, two `def f` the second
// one, a call above its def ran where CPython raises NameError).

fn fe_layout_error(line: i64, msg: String) -> ! {
    // a statement's line marker is the position; same exit path as
    // fe_error
    eprintln!("silu-fe error line {}: {}", line, msg);
    std::process::exit(1)
}

fn fe_layout_reads_into(node: &Val, shadow: &[String], reads: &mut Vec<String>) {
    // every name under node that the scope containing it evaluates: a
    // ("name", n) not under a lambda (its body is a function's) and, in
    // a comprehension, not one its own targets bind. A list without a
    // head (call arguments, tuple elements) is walked through
    if node.is_scalar() { return; }
    if !node.is_node() {
        for child in body_list(node) {
            fe_layout_reads_into(&child, shadow, reads);
        }
        return;
    }
    let op = node.head();
    if op == "lambda" { return; }
    if op == "name" {
        if let Some(nm) = node.get(1).str_or() {
            if !shadow.contains(&nm) { reads.push(nm); }
        }
        return;
    }
    if matches!(op, "list_comp" | "set_comp" | "dict_comp") {
        let mut inner: Vec<String> = shadow.to_vec();
        for gen in body_list(&node.get(2)) {
            fe_layout_reads_into(&gen.get(1), &inner, reads);
            hoist_target_names(&gen.get(0), &mut inner);
            for cond in body_list(&gen.get(2)) {
                fe_layout_reads_into(&cond, &inner, reads);
            }
        }
        fe_layout_reads_into(&node.get(1), &inner, reads);
        return;
    }
    for child in body_list(node) {
        fe_layout_reads_into(&child, shadow, reads);
    }
}

fn fe_layout_flag_uses(expr: &Val, line: i64, bound: &[String], defs: &[String]) {
    // a read of a function the module defines, where no statement of
    // the module's own scope bound that name yet
    let mut reads: Vec<String> = Vec::new();
    fe_layout_reads_into(expr, &[], &mut reads);
    for nm in reads {
        if defs.contains(&nm) && !bound.contains(&nm) {
            fe_layout_error(line, format!(
                "'{}' is used at module level before its def statement: CPython raises NameError there",
                nm));
        }
    }
}

fn fe_layout_same(a: &Val, b: &Val) -> bool {
    // two definition nodes with the same shape, node for node, the
    // line markers aside (the reference front end compares the two
    // ASTs without positions)
    if a.is_scalar() || b.is_scalar() { return a.is_scalar() == b.is_scalar() && a == b; }
    let a_line = a.is_node() && a.head() == "line";
    let b_line = b.is_node() && b.head() == "line";
    if a_line || b_line { return a_line && b_line; }
    let (xa, xb) = (body_list(a), body_list(b));
    xa.len() == xb.len()
        && xa.iter().zip(xb.iter()).all(|(x, y)| fe_layout_same(x, y))
}

fn fe_layout_walk(stmts: &[Val], bound: &[String], defs: &[String],
                  defined: &mut Vec<(String, String, Val)>, nested: bool) -> Vec<String> {
    // one block of the module's own scope, in source order, with the
    // names the statements before it bound; nested says the block is
    // the body of a compound statement. Returns every name these
    // statements bind.
    let mut all_binds: Vec<String> = Vec::new();
    let mut known: Vec<String> = bound.to_vec();
    let mut line: i64 = 0;
    for st in stmts {
        if !st.is_node() { continue; }
        let op = st.head();
        let mut binds: Vec<String> = Vec::new();
        if op == "line" {
            if let Val::Int(n) = st.get(1) { line = n; }
            continue;
        }
        if matches!(op, "func_def" | "class_def" | "enum_def") {
            let kind = if op == "func_def" { "function" } else { "class" };
            let nm = st.get(1).as_str();
            if nested {
                fe_layout_error(line, "a def inside a control-flow statement at module level is not compiled: define it on the module's top level".into());
            }
            // a definition the same as the first changes nothing any
            // plane can answer (the flattened converter repeats its five
            // _builtin_ helpers); two different ones do
            let same = |n: &str| defined.iter().any(|(n0, _, node)|
                n0 == n && fe_layout_same(node, st));
            if defined.iter().any(|(n, _, _)| *n == nm) && !same(&nm) {
                fe_layout_error(line, format!("a {} '{}' is defined twice at module level", kind, nm));
            }
            if !same(&nm) {
                defined.push((nm.clone(), kind.to_string(), st.clone()));
            }
            binds.push(nm);
            fe_layout_no_fmt(&binds, line);
        } else if op == "if" || op == "while" {
            fe_layout_flag_uses(&st.get(1), line, &known, defs);
            binds.extend(fe_layout_walk(&body_list(&st.get(2)), &known, defs, defined, true));
            if st.len() > 3 {
                binds.extend(fe_layout_walk(&body_list(&st.get(3)), &known, defs, defined, true));
            }
        } else if op == "for" {
            fe_layout_flag_uses(&st.get(2), line, &known, defs);
            let mut target: Vec<String> = Vec::new();
            hoist_target_names(&st.get(1), &mut target);
            binds.extend(target.iter().cloned());
            fe_layout_no_fmt(&target, line);
            let mut inner = known.clone();
            inner.extend(target.iter().cloned());
            if st.len() > 3 {
                binds.extend(fe_layout_walk(&body_list(&st.get(3)), &inner, defs, defined, true));
            }
            if st.len() > 4 {
                binds.extend(fe_layout_walk(&body_list(&st.get(4)), &inner, defs, defined, true));
            }
        } else if op == "match" {
            fe_layout_flag_uses(&st.get(1), line, &known, defs);
            for cs in body_list(&st.get(2)) {
                if !cs.is_node() { continue; }
                let mut captured: Vec<String> = Vec::new();
                hoist_pattern_names(&cs.get(1), &mut captured);
                binds.extend(captured.iter().cloned());
                fe_layout_no_fmt(&captured, line);
                let mut inner = known.clone();
                inner.extend(captured.iter().cloned());
                let guard = cs.get(2);
                if guard.is_node() {
                    fe_layout_flag_uses(&guard, line, &inner, defs);
                }
                if cs.len() > 3 {
                    binds.extend(fe_layout_walk(&body_list(&cs.get(3)), &inner, defs, defined, true));
                }
            }
        } else {
            // a simple statement reads its names before it binds (an
            // annotation is metadata, not a read; an import reads none)
            if matches!(op, "import" | "from_import" | "c_extern") {
                let pairs = if op == "from_import" { st.get(2) } else { st.get(1) };
                for pair in body_list(&pairs) {
                    let alias = match pair.get(1).str_or() {
                        Some(a) if !a.is_empty() => a,
                        _ => pair.get(0).as_str(),
                    };
                    if !alias.is_empty() && alias != "*" { binds.push(alias); }
                }
            } else {
                let value = if op == "ann_assign" { st.get(2) } else { st.clone() };
                fe_layout_flag_uses(&value, line, &known, defs);
                if op == "multi_assign" {
                    for sub in body_list(&st.get(1)) {
                        hoist_collect_bound(&lst(vec![sub]), &mut binds);
                    }
                } else {
                    hoist_collect_bound(&lst(vec![st.clone()]), &mut binds);
                }
            }
            fe_layout_no_fmt(&binds, line);
        }
        known.extend(binds.iter().cloned());
        all_binds.extend(binds);
    }
    all_binds
}

fn fe_check_layout(stmts: &Val) {
    // every parsed module (the entry file and each imported one) is
    // checked before anything is expanded or hoisted
    let mut defs: Vec<String> = Vec::new();
    for st in body_list(stmts) {
        if st.is_node() && st.head() == "func_def" { defs.push(st.get(1).as_str()); }
    }
    fe_layout_walk(&body_list(stmts), &[], &defs, &mut Vec::new(), false);
}

fn hs_rename(scope: &HScope, name: &str) -> String {
    // the mangled name this scope declared for its nested def `name`
    // ("" when it declares none)
    scope.ren_src.iter().position(|s| s == name)
        .map(|i| scope.ren_dst[i].clone()).unwrap_or_default()
}

fn hoist_lookup(scopes: &[HScope], name: &str) -> String {
    // the mangled name of the nested def `name`, innermost function
    // first: `b` inside `a` is a's `b`, never a sibling's. A function in
    // between that binds the name decides the other way: there the name is
    // its variable, and a use further in is that local or a capture of it
    // - never the nested def declared further out
    for scope in scopes.iter().rev() {
        let m = hs_rename(scope, name);
        if !m.is_empty() {
            return m;
        }
        if hg_in_list(&scope.bound, name) {
            return String::new();
        }
    }
    String::new()
}

fn hs_enclosing(cur: &HScope, comp: &[String]) -> Vec<String> {
    // what encloses a nested function declared in scope `cur`: everything
    // `cur` encloses, everything `cur` binds, and the comprehension
    // targets in lexical effect (`comp`)
    let mut out = cur.outer.clone();
    out.extend(cur.bound.iter().cloned());
    out.extend(comp.iter().cloned());
    out
}

fn hoist_stmt_lists(st: &Val) -> Vec<Val> {
    // the statement lists directly inside one statement: the bodies of
    // if/while/for/with and of every match case - never those of a
    // nested def, which belong to the function it declares
    let mut out = Vec::new();
    if !st.is_node() { return out; }
    let n = st.len();
    match st.head() {
        "if" if n >= 4 => { out.push(st.get(2)); out.push(st.get(3)); }
        "while" if n >= 3 => {
            out.push(st.get(2));
            if n > 3 { out.push(st.get(3)); }
        }
        "for" if n >= 4 => {
            out.push(st.get(3));
            if n > 4 { out.push(st.get(4)); }
        }
        "with" if n >= 3 => out.push(st.get(2)),
        "match" if n >= 3 => {
            for cs in body_list(&st.get(2)) {
                if cs.is_node() && cs.len() > 3 { out.push(cs.get(3)); }
            }
        }
        _ => {}
    }
    out.retain(|v| matches!(v, Val::List(_)) && !v.is_node());
    out
}

fn hoist_target_names(target: &Val, out: &mut Vec<String>) {
    // names an assignment, loop or `with ... as` target binds
    if let Some(t) = target.str_or() { out.push(t); return; }
    if !target.is_node() { return; }
    let op = target.head();
    if op == "name" && target.len() >= 2 {
        if let Some(nm) = target.get(1).str_or() { out.push(nm); }
    } else if op == "tuple" || op == "tuple_unpack" {
        for part in body_list(&target.get(1)) { hoist_target_names(&part, out); }
    }
}

fn hoist_pattern_names(pattern: &Val, out: &mut Vec<String>) {
    // names a match pattern captures (`case [p, q]`, `case Pt(x=dx)`):
    // every ("match_as", _, name) in it
    if pattern.is_scalar() { return; }
    if pattern.is_node() && pattern.head() == "match_as" && pattern.len() >= 3 {
        if let Some(nm) = pattern.get(2).str_or() { out.push(nm); }
    }
    for child in body_list(pattern) {
        if matches!(child, Val::List(_)) { hoist_pattern_names(&child, out); }
    }
}

fn hoist_collect_bound(stmts: &Val, sink: &mut Vec<String>) {
    // names the function binds anywhere in its own (function-wide)
    // scope: assignment, loop and `with ... as` targets, match captures.
    // Comprehension targets are not among them - they are scoped to the
    // comprehension, which hoist_rec tracks lexically
    for st in body_list(stmts) {
        if !st.is_node() { continue; }
        let op = st.head();
        if op == "assign" || op == "ann_assign" || op == "aug_assign" {
            hoist_target_names(&st.get(1), sink);
        } else if op == "tuple_assign" {
            for t in body_list(&st.get(1)) { hoist_target_names(&t, sink); }
        } else if op == "for" || op == "c_for" {
            hoist_target_names(&st.get(1), sink);
        } else if op == "with" {
            for item in body_list(&st.get(1)) {
                if item.len() >= 2 { hoist_target_names(&item.get(1), sink); }
            }
        } else if op == "match" {
            for cs in body_list(&st.get(2)) {
                if cs.is_node() && cs.len() >= 2 {
                    hoist_pattern_names(&cs.get(1), sink);
                }
            }
        }
        for lst in hoist_stmt_lists(&st) { hoist_collect_bound(&lst, sink); }
    }
}

fn hoist_comprehension_names(node: &Val, out: &mut Vec<String>) {
    // comprehension targets in a function body: bound where they stand,
    // so never a free name of the function owning the comprehension
    if node.is_scalar() { return; }
    if node.is_node() && matches!(node.head(), "list_comp" | "set_comp" | "dict_comp") {
        for gen in body_list(&node.get(2)) {
            if gen.len() > 0 { hoist_target_names(&gen.get(0), out); }
        }
    }
    for child in body_list(node) {
        if matches!(child, Val::List(_)) { hoist_comprehension_names(&child, out); }
    }
}

fn hoist_bound_names(params: &Val, body: &Val) -> Vec<String> {
    // everything a function binds: its parameters and every name its
    // body assigns, loops over, opens with or captures in a match
    let mut bound = Vec::new();
    for p in body_list(params) {
        if let Some(nm) = p.str_or() { bound.push(nm); }
    }
    hoist_collect_bound(body, &mut bound);
    bound
}

fn hoist_unique(taken: &mut Vec<String>, global_names: &[String], mangled: &str) {
    // a hoisted function shares the module's name space: a name a
    // module-level def, class or global already uses would be defined twice
    if hg_in_list(global_names, mangled) || hg_in_list(taken, mangled) {
        hoist_error(&format!(
            "M4 hoist error: nested function name '{}' collides with a module-level name after mangling; rename the function or its enclosing function",
            mangled));
    }
    taken.push(mangled.to_string());
}

fn hoist_declare(stmts: &Val, scope: &mut HScope, taken: &mut Vec<String>,
                 global_names: &[String]) {
    // register the nested defs a function declares, before its body is
    // walked: a sibling may be called ahead of its def. A name declared
    // twice in one function is refused - a call between the two defs
    // means the first function, one after them the second, and no
    // single module-level name stands for both
    for st in body_list(stmts) {
        if !st.is_node() { continue; }
        let op = st.head();
        if op == "class_def" {
            // its methods would be nested defs of this function; no
            // backend has a local class
            hoist_error(&format!(
                "M4 hoist error: class '{}' is defined inside a function, which is not supported; define it at module level",
                st.get(1).as_str()));
        }
        if op == "func_def" {
            let name = st.get(1).as_str();
            if hg_in_list(&scope.ren_src, &name) {
                hoist_error(&format!(
                    "M4 hoist error: nested function '{}' is defined twice in the same function; give each definition its own name",
                    name));
            }
            if hg_in_list(&scope.bound, &name) {
                // the function's own parameter or variable: a call of the
                // name reached the nested function and a read of it the
                // variable - two meanings for one name
                hoist_error(&format!(
                    "M4 hoist error: nested function '{}' shares its name with a parameter or a variable of the function that declares it; a call of the name would reach the function and a read of it the variable - rename one of them",
                    name));
            }
            let mangled = format!("{}__{}", scope.mangled, name);
            hoist_unique(taken, global_names, &mangled);
            scope.ren_src.push(name);
            scope.ren_dst.push(mangled);
        }
        for lst in hoist_stmt_lists(&st) {
            hoist_declare(&lst, scope, taken, global_names);
        }
    }
}

// returns None where the spec returns None (nested func_def consumed).
// `scopes` is the chain of enclosing function scopes (innermost last),
// `comp` the comprehension targets in lexical effect.
#[allow(clippy::too_many_arguments)]
fn hoist_rec(node: &Val, scopes: &Vec<HScope>, comp: &[String], hoisted: &mut Vec<Val>,
             outers: &mut Vec<Vec<String>>, taken: &mut Vec<String>,
             global_names: &[String], counter: &mut i64) -> Option<Val> {
    if node.is_scalar() {
        return Some(node.clone());
    }
    let mut op = "";
    if node.is_node() {
        op = node.head();
    }
    let cur = scopes.last().cloned().unwrap_or_default();
    if op == "func_def" {
        // nested def: hoist under the name its scope declared for it
        let mangled = hs_rename(&cur, &node.get(1).as_str());
        let mut inner = HScope {
            mangled: mangled.clone(),
            bound: hoist_bound_names(&node.get(2), &node.get(3)),
            outer: hs_enclosing(&cur, comp),
            ren_src: Vec::new(),
            ren_dst: Vec::new(),
        };
        hoist_declare(&node.get(3), &mut inner, taken, global_names);
        let mut chain = scopes.clone();
        chain.push(inner.clone());
        let body = hoist_rec(&node.get(3), &chain, &[], hoisted, outers, taken,
                             global_names, counter).unwrap_or(lst(vec![]));
        let exp_flag = if node.len() > 6 { node.get(6) } else { Val::Null };
        if !matches!(exp_flag, Val::Null) {
            hoisted.push(Val::node("func_def", vec![Val::s(&mangled), node.get(2),
                                                    body, node.get(4), node.get(5), exp_flag]));
        } else {
            hoisted.push(Val::node("func_def", vec![Val::s(&mangled), node.get(2),
                                                    body, node.get(4), node.get(5)]));
        }
        outers.push(inner.outer);
        return None;
    }
    if op == "lambda" {
        *counter += 1;
        let mangled2 = format!("{}__L{}", cur.mangled, counter);
        hoist_unique(taken, global_names, &mangled2);
        if hoist_mentions(&node.get(2), "self") {
            hoist_error("M4 hoist error: lambda capturing 'self' is not supported; use a nested def");
        }
        let inner = HScope {
            mangled: mangled2.clone(),
            bound: hoist_bound_names(&node.get(1), &lst(vec![])),
            outer: hs_enclosing(&cur, comp),
            ren_src: Vec::new(),
            ren_dst: Vec::new(),
        };
        let mut chain = scopes.clone();
        chain.push(inner.clone());
        let lbody = hoist_rec(&node.get(2), &chain, &[], hoisted, outers, taken,
                              global_names, counter).unwrap_or(Val::Null);
        let params = node.get(1);
        let annos: Vec<Val> = body_list(&params).iter().map(|_| Val::Null).collect();
        hoisted.push(Val::node("func_def", vec![Val::s(&mangled2), params,
                                                lst(vec![ns2("return", lbody)]),
                                                lst(annos), Val::Null]));
        outers.push(inner.outer);
        return Some(ns2("funcref", Val::s(&mangled2)));
    }
    if op == "list_comp" || op == "set_comp" || op == "dict_comp" {
        // a target is bound, not read: it stays as written and joins the
        // names in lexical effect for what follows it (the iterable of a
        // later generator sees the earlier targets, the ifs their own)
        let mut seen: Vec<String> = comp.to_vec();
        let mut gens: Vec<Val> = Vec::new();
        for gen in body_list(&node.get(2)) {
            let iterv = hoist_rec(&gen.get(1), scopes, &seen, hoisted, outers, taken,
                                  global_names, counter).unwrap_or(Val::Null);
            let mut names = seen.clone();
            hoist_target_names(&gen.get(0), &mut names);
            let mut ifs: Vec<Val> = Vec::new();
            for c in body_list(&gen.get(2)) {
                ifs.push(hoist_rec(&c, scopes, &names, hoisted, outers, taken,
                                   global_names, counter).unwrap_or(Val::Null));
            }
            gens.push(lst(vec![gen.get(0), iterv, lst(ifs)]));
            seen = names;
        }
        let elt = hoist_rec(&node.get(1), scopes, &seen, hoisted, outers, taken,
                            global_names, counter).unwrap_or(Val::Null);
        return Some(Val::node(op, vec![elt, lst(gens)]));
    }
    if op == "call" {
        let callee = node.get(1);
        if callee.is_node() && callee.head() == "name" {
            // a comprehension target in effect shadows a nested def like a
            // variable does
            let cname = callee.get(1).as_str();
            let m2 = if hg_in_list(comp, &cname) {
                String::new()
            } else {
                hoist_lookup(scopes, &cname)
            };
            if !m2.is_empty() {
                let mut new_args2: Vec<Val> = Vec::new();
                for a in body_list(&node.get(2)) {
                    new_args2.push(hoist_rec(&a, scopes, comp, hoisted, outers, taken,
                                             global_names, counter).unwrap_or(Val::Null));
                }
                return Some(Val::node("call", vec![ns2("name", Val::s(&m2)),
                                                   lst(new_args2), node.get(3)]));
            }
        }
    }
    if op == "name" {
        let nm3 = node.get(1).as_str();
        // a hoisted function referenced as a VALUE (passed as an
        // argument): the mangled funcref node. A name a nearer function
        // binds (or a comprehension target in effect) is a variable that
        // shadows the nested def - uses read the variable, never the
        // funcref (hoist_lookup answers "" for those)
        let m4 = if hg_in_list(comp, &nm3) {
            String::new()
        } else {
            hoist_lookup(scopes, &nm3)
        };
        if !m4.is_empty() {
            return Some(ns2("funcref", Val::s(&m4)));
        }
    }
    if node.is_node() {
        let mut out3 = vec![Val::s(op)];
        for c in body_list(node).into_iter().skip(1) {
            out3.push(hoist_rec(&c, scopes, comp, hoisted, outers, taken,
                                global_names, counter).unwrap_or(Val::Null));
        }
        return Some(lst(out3));
    }
    let mut out4: Vec<Val> = Vec::new();
    for c in body_list(node) {
        if let Some(r2) = hoist_rec(&c, scopes, comp, hoisted, outers, taken,
                                    global_names, counter) {
            out4.push(r2);
        }
    }
    Some(lst(out4))
}

fn hoist_def(func_def: &Val, cls_name: &str, is_method: bool,
             global_names: &[String], taken: &mut Vec<String>, extra: &mut Vec<Val>) -> Val {
    let mut prefix = func_def.get(1).as_str();
    if !cls_name.is_empty() {
        prefix = format!("{}__{}", cls_name, func_def.get(1).as_str());
    }
    let mut top = HScope {
        mangled: prefix.clone(),
        bound: hoist_bound_names(&func_def.get(2), &func_def.get(3)),
        outer: Vec::new(),
        ren_src: Vec::new(),
        ren_dst: Vec::new(),
    };
    hoist_declare(&func_def.get(3), &mut top, taken, global_names);
    let mut hoisted: Vec<Val> = Vec::new();
    let mut outers: Vec<Vec<String>> = Vec::new();
    let scopes = vec![top];
    let mut counter = 0i64;
    let new_body = hoist_rec(&func_def.get(3), &scopes, &[], &mut hoisted, &mut outers,
                             taken, global_names, &mut counter)
        .unwrap_or(lst(vec![]));

    let mut needing: Vec<String> = Vec::new();
    for h in &hoisted {
        if hoist_mentions(&h.get(3), "self") {
            needing.push(h.get(1).as_str());
        }
    }
    let mut changed = true;
    while changed {
        changed = false;
        for h2 in &hoisted {
            let mangled = h2.get(1).as_str();
            if !hg_in_list(&needing, &mangled)
                && hoist_calls_one_of(&h2.get(3), &needing) {
                    needing.push(mangled);
                    changed = true;
                }
        }
    }

    let mut final_defs: Vec<Val> = Vec::new();
    for (h3, outer) in hoisted.iter().zip(outers.iter()) {
        let mut h3v = h3.clone();
        let mangled2 = h3.get(1).as_str();
        let mut body2 = h3.get(3);
        let params = h3.get(2);
        let annos2 = h3.get(4);
        if hg_in_list(&needing, &mangled2) {
            body2 = hoist_insert_self(&body2, &needing);
            let cls_anno = if !cls_name.is_empty() {
                ns2("name", Val::s(cls_name))
            } else {
                Val::Null
            };
            let mut new_params = vec![Val::s("self")];
            for pv in body_list(&params) {
                new_params.push(pv);
            }
            let mut new_annos = vec![cls_anno];
            for av in body_list(&annos2) {
                new_annos.push(av);
            }
            h3v = Val::node("func_def", vec![Val::s(&mangled2), lst(new_params),
                                             body2, lst(new_annos), h3.get(5)]);
        }
        let mut free: Vec<String> = Vec::new();
        hoist_free_names(&h3v.get(3), &mut free);
        // the function's own names: parameters, everything it binds, its
        // comprehension targets, self, and any sibling hoisted name
        // (calls carry mangled names)
        let mut own = hoist_bound_names(&h3v.get(2), &h3v.get(3));
        hoist_comprehension_names(&h3v.get(3), &mut own);
        own.push("self".to_string());
        for hn in &hoisted {
            own.push(hn.get(1).as_str());
        }
        // a name of an enclosing function is a capture even when a module
        // global shares it: in the source it means the enclosing local
        let mut bad = free.iter().find(|f| !hg_in_list(&own, f) && hg_in_list(outer, f))
            .cloned();
        if bad.is_none() {
            bad = free.iter()
                .find(|f| !hg_in_list(&own, f) && !hg_in_list(global_names, f)).cloned();
        }
        if let Some(fname) = bad {
            hoist_error(&format!(
                "M4 hoist error: nested function '{}' captures '{}'; pass it as a parameter",
                mangled2, fname));
        }
        final_defs.push(h3v);
    }

    let mut new_body = new_body;
    if is_method && !needing.is_empty() {
        new_body = hoist_insert_self(&new_body, &needing);
    }
    for f2 in final_defs {
        extra.push(f2);
    }
    if func_def.len() > 6 {
        return Val::node("func_def", vec![func_def.get(1), func_def.get(2), new_body,
                                          func_def.get(4), func_def.get(5), func_def.get(6)]);
    }
    Val::node("func_def", vec![func_def.get(1), func_def.get(2), new_body,
                               func_def.get(4), func_def.get(5)])
}

fn hoist_mentions(node: &Val, name: &str) -> bool {
    if node.is_scalar() { return false; }
    if node.is_node()
        && node.head() == "name" && node.len() == 2 && node.get(1).as_str() == name {
            return true;
        }
    body_list(node).iter().any(|c| hoist_mentions(c, name))
}

fn hoist_calls_one_of(node: &Val, names: &[String]) -> bool {
    if node.is_scalar() { return false; }
    if node.is_node() && node.head() == "call" {
        let callee = node.get(1);
        if callee.is_node() && callee.head() == "name"
            && hg_in_list(names, &callee.get(1).as_str()) {
                return true;
            }
    }
    body_list(node).iter().any(|c| hoist_calls_one_of(c, names))
}

fn hoist_free_names(node: &Val, out: &mut Vec<String>) {
    if node.is_scalar() { return; }
    if node.is_node()
        && node.head() == "name" && node.len() == 2 {
            let nm = node.get(1).as_str();
            if !hg_in_list(out, &nm) {
                out.push(nm);
            }
            return;
        }
    for c in body_list(node) {
        hoist_free_names(&c, out);
    }
}

fn hoist_insert_self(body: &Val, needing: &[String]) -> Val {
    if body.is_scalar() { return body.clone(); }
    if body.is_node() && body.head() == "call" {
        let callee = body.get(1);
        if callee.is_node() && callee.head() == "name"
            && hg_in_list(needing, &callee.get(1).as_str()) {
                let mut new_args = vec![ns2("name", Val::s("self"))];
                for a in body_list(&body.get(2)) {
                    new_args.push(hoist_insert_self(&a, needing));
                }
                return Val::node("call", vec![callee, lst(new_args), body.get(3)]);
            }
    }
    if body.is_node() {
        let mut out2 = vec![Val::s(body.head())];
        for c in body_list(body).into_iter().skip(1) {
            out2.push(hoist_insert_self(&c, needing));
        }
        return lst(out2);
    }
    let mut out: Vec<Val> = Vec::new();
    for c in body_list(body) {
        out.push(hoist_insert_self(&c, needing));
    }
    lst(out)
}

const BUILTIN_GLOBALS: &[&str] = &[
    "len", "range", "str", "int", "float", "bool", "print", "fmt", "min",
    "max", "abs", "input", "enumerate", "isinstance", "read_stdin",
    "read_file", "ord", "chr", "repr", "tuple", "list", "dict", "set",
    "type", "sorted", "zip", "map", "sum", "any", "all",
    // the python front end's _BUILTIN_NAMES, complete: a nested function
    // referencing one of these is no capture
    "getattr", "setattr", "hasattr", "bytes", "bytearray", "id",
];

fn hoist_module(modv: &Val) -> Val {
    let stmts = body_list(&modv.get(1));
    let mut global_names: Vec<String> = BUILTIN_GLOBALS.iter()
        .map(|s| s.to_string()).collect();

    for st in &stmts {
        if st.is_node() {
            let h = st.head();
            if h == "func_def" || h == "class_def" {
                global_names.push(st.get(1).as_str());
            }
        }
    }
    // every name the module binds is a global, whatever statement binds
    // it - a loop target or a match capture read by a nested function is
    // no capture
    hoist_collect_bound(&modv.get(1), &mut global_names);

    // mangled names used anywhere in the module: hoisted functions
    // share the module's name space
    let mut taken: Vec<String> = Vec::new();
    let mut out: Vec<Val> = Vec::new();
    for st in &stmts {
        if st.is_node() && st.head() == "func_def" {
            let mut extra: Vec<Val> = Vec::new();
            out.push(hoist_def(st, "", false, &global_names, &mut taken, &mut extra));
            for e in extra {
                out.push(e);
            }
        } else if st.is_node() && st.head() == "class_def" {
            let cls_name = st.get(1).as_str();
            let mut new_members: Vec<Val> = Vec::new();
            let mut extra2: Vec<Val> = Vec::new();
            for mm in body_list(&st.get(3)) {
                if mm.is_node() && mm.head() == "func_def" {
                    let mparams = body_list(&mm.get(2));
                    let is_m = !mparams.is_empty() && mparams[0].as_str() == "self";
                    new_members.push(hoist_def(&mm, &cls_name, is_m, &global_names, &mut taken, &mut extra2));
                } else {
                    new_members.push(mm);
                }
            }
            out.push(Val::node("class_def", vec![st.get(1), st.get(2),
                                                 lst(new_members)]));
            for e2 in extra2 {
                out.push(e2);
            }
        } else {
            out.push(st.clone());
        }
    }
    ns2("module", lst(out))
}

// ---------- JSON emission ----------

fn json_quote(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\t' => out.push_str("\\t"),
            '\r' => out.push_str("\\r"),
            c if (c as u32) < 0x20 => {
                let digits = "0123456789abcdef";
                let c4 = c as u32;
                out.push_str("\\u");
                out.push(digits.chars().nth((c4 / 4096) as usize).unwrap());
                out.push(digits.chars().nth(((c4 / 256) % 16) as usize).unwrap());
                out.push(digits.chars().nth(((c4 / 16) % 16) as usize).unwrap());
                out.push(digits.chars().nth((c4 % 16) as usize).unwrap());
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn json_emit(node: &Val, out: &mut String) {
    match node {
        Val::Null => out.push_str("null"),
        Val::Bool(true) => out.push_str("true"),
        Val::Bool(false) => out.push_str("false"),
        Val::Int(i) => out.push_str(&i.to_string()),
        // Rust {:?} always round-trips and keeps the float type
        // distinguishable (1.0, not 1) - python json re-parses both to
        // the same f64, the harness compares canonical values
        Val::Float(f) => out.push_str(&format!("{:?}", f)),
        Val::Str(s) => out.push_str(&json_quote(s)),
        Val::List(items) => {
            out.push('[');
            for (i, child) in items.iter().enumerate() {
                if i > 0 { out.push(','); }
                json_emit(child, out);
            }
            out.push(']');
        }
    }
}

fn json_dumps(node: &Val) -> String {
    let mut out = String::new();
    json_emit(node, &mut out);
    out
}
