// silu-conv: R2 - typed converter for the pinned snapshot (silu 1.16.2
// / 87df40f). Reads a .si path, gets IR JSON from the verified silu-fe
// sibling, emits const_prefix.ll + user functions + main + tail
// globals. Constructs outside the implemented subset exit 3 (harness
// reports ERROR, never wrong bytes).
//
// Architecture: FnBuilder holds a block LIST in creation order (the
// output order) with a current-block cursor; every instruction
// consumes one anon slot (void ones silently); panic pairs create
// panic_bad/panic_ok blocks and the continuation flows inside
// panic_ok - the arith discovery.

use std::cell::RefCell;
use std::env;
use std::io::Write;
use std::process::Command;

const CONST_PREFIX: &str = include_str!("../../const_prefix.ll");
const TAGGED_PREFIX: &str = include_str!("../../tagged_prefix.ll");
#[derive(Clone, Debug, PartialEq)]
enum Val { Null, Bool(bool), Int(i64), Float(f64), Str(String), List(Vec<Val>) }

impl Val {
    fn head(&self) -> &str {
        match self {
            Val::List(v) => match v.first() {
                Some(Val::Str(s)) => s, _ => "" },
            _ => "" }
    }
    fn get(&self, k: usize) -> Val {
        match self { Val::List(v) => v.get(k).cloned().unwrap_or(Val::Null), _ => Val::Null }
    }
    fn items(&self) -> Vec<Val> { match self { Val::List(v) => v.clone(), _ => vec![] } }
    fn str_of(&self) -> String { match self { Val::Str(s) => s.clone(), _ => String::new() }
    }
    fn int_of(&self) -> i64 { match self { Val::Int(i) => *i, _ => 0 } }
}

fn parse_json(s: &str) -> Val {
    let b: Vec<char> = s.chars().collect();
    let mut i = 0usize;
    pj(&b, &mut i)
}

fn pj(b: &[char], i: &mut usize) -> Val {
    while *i < b.len() && b[*i].is_whitespace() { *i += 1; }
    match b[*i] {
        'n' => { *i += 4; Val::Null }
        't' => { *i += 4; Val::Bool(true) }
        'f' => { *i += 5; Val::Bool(false) }
        '"' => {
            *i += 1;
            let mut out = String::new();
            while b[*i] != '"' {
                if b[*i] == '\\' {
                    *i += 1;
                    match b[*i] {
                        'n' => out.push('\n'), 't' => out.push('\t'),
                        'r' => out.push('\r'),
                        'u' => {
                            let h: String = b[*i + 1..*i + 5].iter().collect();
                            let cp = u32::from_str_radix(&h, 16).unwrap_or(0);
                            out.push(char::from_u32(cp).unwrap_or('\u{fffd}'));
                            *i += 4;
                        }
                        c => out.push(c),
                    }
                } else { out.push(b[*i]); }
                *i += 1;
            }
            *i += 1;
            Val::Str(out)
        }
        '[' => {
            *i += 1;
            let mut items = Vec::new();
            loop {
                while *i < b.len() && b[*i].is_whitespace() { *i += 1; }
                if b[*i] == ']' { *i += 1; break; }
                items.push(pj(b, i));
                while *i < b.len() && b[*i].is_whitespace() { *i += 1; }
                if b[*i] == ',' { *i += 1; }
            }
            Val::List(items)
        }
        _ => {
            let start = *i;
            while *i < b.len() && (b[*i].is_ascii_digit() || "+-.eE".contains(b[*i])) {
                *i += 1;
            }
            let t: String = b[start..*i].iter().collect();
            if t.contains('.') || t.contains('e') || t.contains('E') {
                Val::Float(t.parse().unwrap_or(0.0))
            } else {
                Val::Int(t.parse().unwrap_or(0))
            }
        }
    }
}

fn bail(what: &str) -> ! {
    eprintln!("silu-conv: unsupported in R2 milestone: {}", what);
    std::process::exit(3);
}

fn escape_bytes(data: &[u8]) -> String {
    const PUNCT: &str = " !#$%&'()*+,-./:;<=>?@[]^_`{|}~";
    let mut out = String::new();
    for &b in data {
        if b.is_ascii_alphanumeric() || PUNCT.as_bytes().contains(&b) {
            out.push(b as char);
        } else {
            out.push('\\');
            out.push_str(&format!("{:02x}", b));
        }
    }
    out
}

thread_local! {
    // function-body context: local typed names, hoisted allocas
    // (first-appearance order, params first), return type, signatures
    static FN_I: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static FN_F: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static FN_ALLOCAS: RefCell<Vec<(String, String)>> = const { RefCell::new(Vec::new()) };
    static FN_PARAMS: RefCell<Vec<(String, String)>> = const { RefCell::new(Vec::new()) };
    static FN_L: RefCell<Vec<(String, String)>> = const { RefCell::new(Vec::new()) };
    static FN_PY: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static FN_D: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static JSON_SLOTS: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    // Json names that are function LOCALS (an alloca), as opposed to
    // the module-level ones JSON_SLOTS lists on their own
    static FN_JSON: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static IN_FN: RefCell<bool> = const { RefCell::new(false) };
    static CUR_FN: RefCell<String> = const { RefCell::new(String::new()) };
    static FN_RET: RefCell<String> = const { RefCell::new(String::new()) };
    static LST_ELEM: RefCell<Vec<(String, String)>> = const { RefCell::new(Vec::new()) };
    static FN_SIGS: RefCell<Vec<(String, Vec<String>, String)>> =
        const { RefCell::new(Vec::new()) }; // (name, arg types, ret type)
    // explicit (non-object) return annotations collected before sig_of so
    // infer_ret_of is independent of function declaration order and never
    // reads another function's inferred return (mirrors py's annotated_ret)
    static ANNOTATED_RETS: RefCell<Vec<(String, String)>> =
        const { RefCell::new(Vec::new()) };
}

fn rty_to_ll(rty: &str) -> &'static str {
    match rty {
        "pyobj" | "none" => "{i32, i8*}*",
        "float" => "double",
        "bool" => "i1",
        "int" => "i64",
        t if t.starts_with("inst:") || t == "str" || t == "json"
            || t == "buf" || t.starts_with("list:")
            || t.starts_with("dict:") => "i8*",
        other => bail(&format!("unknown LLVM return type '{}'", other)),
    }
}

fn emit_default_ret(b: &mut FnB, rty: &str) {
    match rty {
        "float" => b.line(format!("  ret double {}", double_bits(0.0))),
        "bool" => b.line("  ret i1 false".into()),
        t if t.starts_with("inst:") || t == "str" || t == "json"
            || t == "buf" || t.starts_with("list:")
            || t.starts_with("dict:") =>
            b.line("  ret i8* null".into()),
        "none" | "pyobj" => b.line("  ret {i32, i8*}* null".into()),
        "int" => b.line("  ret i64 0".into()),
        other => bail(&format!("default ret for type '{}'", other)),
    }
}

// a dict[...] annotation as the internal kind text "dict:si" (key letter
// then value letter: i int, f float, s str). None for the kinds with no
// boundary converter (dict[str, Json]) - callers refuse them by name.
fn dict_rty(tp: &Val) -> Option<String> {
    if tp.head() != "subscript" || tp.get(1).head() != "name"
        || tp.get(1).get(1).str_of() != "dict" {
        return None;
    }
    // dict[str, int]: the two arguments ride in one tuple node
    let args = tp.get(2);
    let parts: Vec<Val> = if args.head() == "tuple" {
        args.get(1).items()
    } else {
        vec![args]
    };
    if parts.len() != 2 { return None; }
    let k = match parts[0].get(1).str_of().as_str() {
        "int" => "i", "str" => "s", _ => return None };
    let v = match parts[1].get(1).str_of().as_str() {
        "int" => "i", "float" => "f", "str" => "s", _ => return None };
    Some(format!("dict:{}{}", k, v))
}

// the typed dict a dynamic value is unboxed into (the Python plane's
// _unbox -> pydict_to_rawdict_*; one runtime function per kind)
fn dict_unbox_fn(rty: &str) -> Option<&'static str> {
    match rty {
        "dict:ii" => Some("pydict_to_rawdict_ii"),
        "dict:if" => Some("pydict_to_rawdict_if"),
        "dict:si" => Some("pydict_to_rawdict_si"),
        "dict:sf" => Some("pydict_to_rawdict_sf"),
        "dict:ss" => Some("pydict_to_rawdict_ss"),
        _ => None,
    }
}

// the key and value types of a "dict:si" kind
fn dict_rty_parts(rty: &str) -> (String, String) {
    let letters = rty.strip_prefix("dict:").unwrap_or("");
    let one = |c: Option<char>| match c {
        Some('i') => "int".to_string(),
        Some('f') => "float".to_string(),
        Some('s') => "str".to_string(),
        _ => "Json".to_string(),
    };
    let mut it = letters.chars();
    (one(it.next()), one(it.next()))
}


fn explicit_ret_anno(ret_anno: &Val) -> Option<String> {
    if matches!(ret_anno, Val::Null) { return None; }
    if ret_anno.head() == "const" && matches!(ret_anno.get(1), Val::Null) {
        return None;
    }
    if ret_anno.head() == "subscript" && ret_anno.get(1).get(1).str_of() == "list" {
        let el = ret_anno.get(2).get(1).str_of();
        return Some(format!("list:{}", if el == "Json" { "json".into() } else { el }));
    }
    if ret_anno.head() == "name" {
        let t = ret_anno.get(1).str_of();
        if is_obj_annotation(&t) { return None; }
        if t == "strbuf" { return Some("buf".into()); }
        if t == "Json" { return Some("json".into()); }
        if is_class(&t) { return Some(format!("inst:{}", t)); }
        if is_enum(&t) { return Some("int".into()); }
        if matches!(t.as_str(), "int" | "float" | "bool" | "str") {
            return Some(t);
        }
    }
    None
}

// single source of truth for a function's ABI return type (used by both
// sig_of and convert_func so caller and callee can never disagree)
fn resolve_fn_rty(name: &str, body: &[Val], params: &[Val],
                  annos: &[Val], ret_anno: &Val, atys: &[String]) -> String {
    let rty = if matches!(ret_anno, Val::Null) {
        let inferred = infer_ret(body, params, annos);
        match inferred.as_str() {
            "list:str" => "list:str".to_string(),
            "str" => "str".to_string(),
            "int" => "int".to_string(),
            "float" => "float".to_string(),
            "bool" => "bool".to_string(),
            "json" => "json".to_string(),
            "buf" => "buf".to_string(),
            "pyobj" => "pyobj".to_string(),
            _ => "none".to_string(),
        }
    } else if ret_anno.head() == "const"
        && matches!(ret_anno.get(1), Val::Null) {
        "none".to_string()
    } else if ret_anno.head() == "subscript"
        && ret_anno.get(1).get(1).str_of() == "list" {
        let el = ret_anno.get(2).get(1).str_of();
        format!("list:{}", if el == "Json" { "json".into() } else { el })
    } else if ret_anno.head() == "subscript"
        && ret_anno.get(1).get(1).str_of() == "dict" {
        // -> dict[str, int] and the other kinds with a boundary
        // converter: the answer is a rawdict pointer (the Python twin's
        // RAWDICT kinds)
        match dict_rty(ret_anno) {
            Some(r) => r,
            None => bail(&format!(
                "ret type {} in {}", annotation_text(ret_anno), name)),
        }
    } else {
        let t = ret_anno.get(1).str_of();
        if t == "strbuf" { "buf".to_string() }
        else if t == "Json" { "json".to_string() }
        else if is_obj_annotation(&t) {
            let inferred = infer_ret(body, params, annos);
            match inferred.as_str() {
                "list:str" => "list:str".to_string(),
                "str" => "str".to_string(),
                "int" => "int".to_string(),
                "float" => "float".to_string(),
                "bool" => "bool".to_string(),
                "json" => "json".to_string(),
                "buf" => "buf".to_string(),
                "pyobj" => "pyobj".to_string(),
                _ => "none".to_string(),
            }
        } else {
            if t != "int" && t != "float" && t != "bool"
                && !is_class(&t) && t != "str" && t != "strbuf"
                && !is_enum(&t) {
                bail(&format!("ret type {} in {}", t, name));
            }
            if is_class(&t) { format!("inst:{}", t) }
            else if is_enum(&t) { "int".to_string() }
            else { t }
        }
    };
    // any object or strbuf parameter selects the dynamic function ABI
    if atys.iter().any(|t| t == "pyobj" || t == "buf") {
        "pyobj".to_string()
    } else {
        rty
    }
}

fn enum_val(enum_: &str, variant: &str) -> Option<i64> {
    ENUMS.with(|m| m.borrow().iter().find(|(k, _)| k == enum_).and_then(
        |(_, vs)| vs.iter().position(|v| v == variant).map(|i| i as i64)))
}

fn class_fields(cls: &str) -> Option<Vec<(String, String)>> {
    CLASSES.with(|c| c.borrow().iter().find(|(k, _)| k == cls)
        .map(|(_, fs)| fs.clone()))
}

// field byte offset in the instance block (8 bytes per field)
fn off_of(fields: &[(String, String)], fld: &str) -> i64 {
    fields.iter().position(|(f, _)| f == fld)
        .map(|i| (i * 8) as i64).unwrap_or(0)
}

fn is_local_s(n: &str) -> bool {
    FN_S.with(|t| t.borrow().iter().any(|x| x == n))
}

fn is_local_buf(n: &str) -> bool {
    FN_SBUF.with(|t| t.borrow().iter().any(|x| x == n))
}


fn fn_ty_of(n: &str) -> Option<String> {
    FN_TY.with(|t| t.borrow().iter().find(|(k, _)| k == n)
        .map(|(_, v)| v.clone()))
}

fn global_ty_of(n: &str) -> Option<String> {
    GLOBAL_TY.with(|t| t.borrow().iter().find(|(k, _)| k == n)
        .map(|(_, v)| v.clone()))
}

fn is_class(n: &str) -> bool {
    CLASSES.with(|c| c.borrow().iter().any(|(k, _)| k == n))
}

/// str() with no argument: the empty string as a pystr box - a gep of
/// the empty global, then create_str(ptr, 0); the Python plane's
/// `_create_global_string("")` + create_str shape
fn empty_pystr(b: &mut FnB) -> String {
    let gname = add_str("");
    let g = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr [1 x i8], [1 x i8]* @\"{}\", i32 0, i32 0",
        g, gname));
    let c = b.nx();
    b.line(format!(
        "  %\"{}\" = call {{i32, i8*}}* @\"create_str\"(i8* %\"{}\", i32 0)",
        c, g));
    format!("%\"{}\"", c)
}

fn is_enum(n: &str) -> bool {
    ENUMS.with(|m| m.borrow().iter().any(|(k, _)| k == n))
}

fn tv_valtype(tv: &Val) -> String {
    match tv { Val::List(vs) =>
        vs.first().map(|v| v.get(1).str_of()).unwrap_or_else(|| "int".into()),
        _ => "int".into() }
}

fn dct_key_ty(n: &str) -> String {
    DCT_KEYS.with(|m| m.borrow().iter()
        .find(|(k, _)| k == n).map(|(_, v)| v.clone())
        .unwrap_or_else(|| "int".into()))
}

fn lst_elem_ty(n: &str) -> String {
    if let Some(t) = FN_L.with(|m| m.borrow().iter()
            .find(|(k, _)| k == n).map(|(_, v)| v.clone())) { return t; }
    LST_ELEM.with(|m| m.borrow().iter()
        .find(|(k, _)| k == n).map(|(_, v)| v.clone())
        .unwrap_or_else(|| "int".into()))
}

// dict value annotation is Json? (dict[str,Json] evidence)
fn dct_val_ty(n: &str) -> String {
    DCT_VALS.with(|m| m.borrow().iter()
        .find(|(k, _)| k == n).map(|(_, v)| v.clone())
        .unwrap_or_else(|| "int".into()))
}

fn dct_val_is_json(n: &str) -> bool {
    DCT_VALS.with(|m| m.borrow().iter()
        .any(|(k, v)| k == n && v == "Json"))
}

// container slot: local alloca %x vs module global @x
fn lst_slot(n: &str) -> String {
    if FN_L.with(|m| m.borrow().iter().any(|(k, _)| k == n)) {
        format!("%\"{}\"", n)
    } else { format!("@\"{}\"", n) }
}

// pyobj locals ({i32,i8*}* alloca) vs module pyobj globals
// a fresh pyobj name: a function-local alloca, or - at module level,
// where names are true globals - a null-initialized module global
fn reg_py(name: &str) {
    if IN_FN.with(|v| *v.borrow()) {
        FN_ALLOCAS.with(|f| f.borrow_mut().push((name.to_string(), "pyobj".into())));
        FN_PY.with(|f| f.borrow_mut().push(name.to_string()));
    } else {
        tail_push(format!("@\"{}\" = global {{i32, i8*}}* null", name));
    }
    PY_SLOTS.with(|t| t.borrow_mut().push(name.to_string()));
}

fn py_slot(n: &str) -> String {
    if FN_PY.with(|m| m.borrow().iter().any(|k| k == n)) {
        format!("%\"{}\"", n)
    } else { format!("@\"{}\"", n) }
}

// dict local alloca %x vs module global @x (function-local dict[str,Json])
fn dct_slot(n: &str) -> String {
    if FN_D.with(|m| m.borrow().iter().any(|k| k == n)) {
        format!("%\"{}\"", n)
    } else { format!("@\"{}\"", n) }
}

/// The typed container KIND of an expression: a list or dict NAME, or a
/// list / dict field of a typed instance. None for everything else (a
/// str, an instance, Json, a call).
#[derive(Clone, PartialEq)]
enum ContKind { List(String), Dict(String, String) }

fn container_kind(rhs: &Val) -> Option<ContKind> {
    if rhs.head() == "name" {
        let bn = rhs.get(1).str_of();
        let local = has_fn_slot(&bn);
        if FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == &bn))
            || (!local && LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &bn))) {
            return Some(ContKind::List(lst_elem_ty(&bn)));
        }
        if FN_D.with(|t| t.borrow().iter().any(|k| k == &bn))
            || (!local && DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &bn))) {
            return Some(ContKind::Dict(dct_key_ty(&bn), dct_val_ty(&bn)));
        }
        return None;
    }
    if rhs.head() == "attribute" && rhs.get(1).head() == "name" {
        let cls = fn_ty_of(&rhs.get(1).get(1).str_of())?;
        return field_kind(&cls, &rhs.get(2).str_of());
    }
    None
}

/// the typed container kind of a list / dict FIELD `cls.fld` of an
/// instance class (its annotation is `list:<elem>` / `dict:<key>:<val>`)
fn field_kind(cls: &str, fld: &str) -> Option<ContKind> {
    let fty = class_fields(cls)?
        .into_iter().find(|(f, _)| f == fld).map(|(_, t)| t)?;
    if let Some(el) = fty.strip_prefix("list:") {
        return Some(ContKind::List(
            if el == "Json" { "json".to_string() } else { el.to_string() }));
    }
    if let Some(kv) = fty.strip_prefix("dict:") {
        let mut parts = kv.splitn(2, ':');
        return Some(ContKind::Dict(parts.next().unwrap_or("").to_string(),
                                   parts.next().unwrap_or("").to_string()));
    }
    None
}

/// `container_kind`, and for a FIELD also of an instance that is not a
/// function local: a base name that is a module-level instance
/// (GLOBAL_TY) - `b = h.items` at module level
fn field_container_kind(rhs: &Val) -> Option<ContKind> {
    if let Some(k) = container_kind(rhs) { return Some(k); }
    if rhs.head() == "attribute" && rhs.get(1).head() == "name" {
        let cls = global_ty_of(&rhs.get(1).get(1).str_of())?;
        return field_kind(&cls, &rhs.get(2).str_of());
    }
    None
}

/// A typed container VALUE bound to a plain name boxes into a pyobj, the
/// Python plane's `_box`: a list through rawlist_to_pylist_f64 /
/// rawlist_to_pylist (each takes the raw length first), a dict through
/// rawdict_to_pydict_{ii,if,si,sf,ss}. `rhs` is the expression, `r` its
/// evaluated i8* reference. A list[str] is not boxed (the caller binds
/// it as a raw list[str] alias - the Python plane keeps RAWLIST_S raw);
/// a family with no boundary converter (dict[int, str], a Json-valued
/// dict, a list of instances) is refused, as the Python plane refuses
/// it (`cannot box a rawdict_sj ...`).
fn box_container_expr(b: &mut FnB, rhs: &Val, r: &str) -> Option<String> {
    // the length is numbered first, then the conversion (the py twin
    // numbers the converter's arguments in order)
    match container_kind(rhs)? {
        ContKind::List(a) => {
            let conv = match a.as_str() {
                "float" => "rawlist_to_pylist_f64",
                "int" => "rawlist_to_pylist",
                _ => bail(&format!(
                    "cannot box a list[{}] into a dynamic value", a)),
            };
            let ln = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"rawlist_len\"(i8* {})", ln, r));
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"{}\"(i8* {}, i64 %\"{}\")",
                c, conv, r, ln));
            Some(format!("%\"{}\"", c))
        }
        ContKind::Dict(kt, vty) => {
            let tag = match (kt.as_str(), vty.as_str()) {
                ("int", "int") => "ii", ("int", "float") => "if",
                ("str", "int") => "si", ("str", "float") => "sf",
                ("str", "str") => "ss",
                _ => bail(&format!(
                    "cannot box a dict[{}, {}] into a dynamic value", kt, vty)),
            };
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"rawdict_to_pydict_{}\"(i8* {})",
                c, tag, r));
            Some(format!("%\"{}\"", c))
        }
    }
}

/// The refusal of a detached copy, the head both of its forms share. A
/// typed container bound to a name of the dynamic representation is a
/// COPY there (the Python planes: `_box`): the two names are not one
/// object. The Python planes compile the copy when nothing can see it -
/// it is only read, or re-bound before anything changes - and refuse
/// otherwise; this oracle has no such analysis, so it refuses every
/// one, in the Python planes' own words and naming the names.
fn detach_head(rhs: &Val, kind: &ContKind, name: &str) -> String {
    let noun = match kind {
        ContKind::List(_) => "list",
        ContKind::Dict(..) => "dict",
    };
    let what = if rhs.head() == "attribute" {
        format!("the field '{}' of an instance", rhs.get(2).str_of())
    } else {
        format!("'{}'", rhs.get(1).str_of())
    };
    format!(
        "cannot compile the assignment of {} (a typed {}) to the name '{}': ",
        what, noun, name)
}

const DETACH_UNSEEN: &str =
    " - this oracle has no analysis that proves the copy unseen";

/// ... into a name of the dynamic representation
fn detach_bail(rhs: &Val, kind: &ContKind, name: &str) -> String {
    let noun = match kind {
        ContKind::List(_) => "list",
        ContKind::Dict(..) => "dict",
    };
    format!("{}it is of the dynamic representation and would hold a detached COPY of the {}{}",
            detach_head(rhs, kind, name), noun, DETACH_UNSEEN)
}

/// ... the alias name is then assigned a value of another kind, so it
/// is of the dynamic representation and its first binding was a copy
fn detach_rebind_bail(source: &str, kind: &ContKind, name: &str) -> String {
    let noun = match kind {
        ContKind::List(_) => "list",
        ContKind::Dict(..) => "dict",
    };
    let head = format!(
        "cannot compile the assignment of '{}' (a typed {}) to the name '{}': ",
        source, noun, name);
    format!("{}'{}' is assigned a value of another kind as well, so it is of the \
             dynamic representation and would hold a detached COPY of the {}{}",
            head, name, noun, DETACH_UNSEEN)
}

/// A typed container NAME kept by the dynamic world is a detached COPY
/// there: as an element of a container literal (`for b in [a]`,
/// `xs = [a]`), as a value stored into a dynamic container (`xs[0] = a`,
/// `xs.append(a)`). The Python planes follow such a copy (`_detach_*`)
/// and refuse when the program can see it. This oracle follows it the
/// crude way - by names, over the statements that follow in the same
/// scope: once anything of the dynamic side may have changed in place,
/// the source must not be read; once the source is changed in place,
/// the name that keeps the copy must not be read. A copy the module's
/// own code keeps lives on into every call: a function that reaches it
/// is refused.
#[derive(Clone)]
struct Kept {
    holder: String,
    source: String,
    copy_changed: bool,
    source_changed: bool,
    module: bool,
    // the name IS the copy (a loop target over a literal), not a
    // container keeping it: a change through it is a change of the copy
    is_copy: bool,
    // the copy is the answer of a function of the dynamic ABI
    // (answer_check follows it)
    answer: bool,
}

thread_local! {
    static KEPT: RefCell<Vec<Kept>> = const { RefCell::new(Vec::new()) };
}

const KEPT_MUTATORS: &[&str] = &[
    "append", "extend", "insert", "pop", "remove", "clear", "add", "discard",
    "update", "setdefault", "push", "sort", "reverse", "__setitem__",
    "__delitem__",
];

fn kept_noun(source: &str) -> &'static str {
    if let Some(ContKind::Dict(..)) = container_kind(&Val::List(vec![
        Val::Str("name".into()), Val::Str(source.into())])) { "dict" } else { "list" }
}

/// builtins that only read their arguments (every other callee may
/// change what it reaches through them)
const KEPT_READ_CALLEES: &[&str] = &[
    "print", "len", "str", "repr", "isinstance", "sorted", "list", "tuple",
    "set", "dict", "zip", "enumerate", "sum", "min", "max", "any", "all",
    "bool", "int", "float", "input", "range", "chr", "ord", "fmt",
    "json_tag", "json_int", "json_float", "json_bool", "json_str", "json_free",
];

/// in a function: a typed container somebody else reaches as well - the
/// function's parameter, or a module-level name - kept by a dynamic
/// container, a field or an instance. The Python planes refuse it by name
/// (`_detach_shared_keep`): what keeps it holds a detached COPY, and it
/// lives on after the call beside the one the caller holds. This oracle
/// has no analysis that follows the copy there, so it refuses too.
fn shared_keep_bail(holder: &str, source: &str) {
    if !IN_FN.with(|v| *v.borrow()) { return; }
    let param = FN_PARAM_NAMES.with(|p| p.borrow().iter().any(|x| x == source));
    let module_level = !has_fn_slot(source)
        && (LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == source))
            || DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == source)));
    if !(param || module_level) { return; }
    let fname = CUR_FN.with(|f| f.borrow().clone());
    let noun = kept_noun(source);
    let whose = if param { format!("its parameter '{}'", source) }
        else { format!("the module-level name '{}'", source) };
    bail(&format!(
        "cannot convert the function '{}': it keeps {} (a typed {}) in the dynamic \
         name '{}' - what keeps it would hold a detached COPY of the {}, which lives \
         on after the call beside the {} the caller holds. This oracle has no \
         analysis that follows the copy there", fname, whose, noun, holder, noun, noun));
}

/// note a copy: the dynamic name `holder` keeps the typed container `source`
/// (it IS the copy for a loop target over a literal)
fn kept_add(holder: &str, source: &str, is_copy: bool) {
    typed_answer_used(source, &format!(
        "the keeping of the typed container '{}' (it holds a detached COPY - the answer \
         of a function of the dynamic ABI) through '{}'", source, holder));
    let module = !IN_FN.with(|v| *v.borrow());
    if !module { shared_keep_bail(holder, source); }
    KEPT.with(|k| {
        let mut k = k.borrow_mut();
        if k.iter().any(|r| r.holder == holder && r.source == source) { return; }
        k.push(Kept {
            holder: holder.to_string(), source: source.to_string(),
            copy_changed: false, source_changed: false, module, is_copy,
            answer: false,
        });
    });
}

/// every name an expression tree reads
fn kept_names(node: &Val, out: &mut Vec<String>) {
    if let Val::List(v) = node {
        if node.head() == "name" {
            if let Some(Val::Str(n)) = v.get(1) { out.push(n.clone()); }
        }
        for c in v { kept_names(c, out); }
    }
}

/// the name at the bottom of a subscript / attribute chain
fn kept_root(node: &Val) -> Option<String> {
    match node.head() {
        "name" => Some(node.get(1).str_of()),
        "subscript" | "attribute" => kept_root(&node.get(1)),
        _ => None,
    }
}

/// the element expressions whose value a container KEEPS: a literal's
/// elements (a dict literal's values), a comprehension's element
/// expression (a dict comprehension's key and value); of an `if`
/// expression, `and`, `or` - the operands the value may be
fn kept_elements(node: &Val) -> Vec<Val> {
    let mut elems: Vec<Val> = Vec::new();
    match node.head() {
        "dict" => {
            for pair in node.get(1).items() {
                if pair.items().len() >= 2 { elems.push(pair.items()[1].clone()); }
            }
        }
        "dict_comp" => {
            elems.push(node.get(1).get(0));
            elems.push(node.get(1).get(1));
        }
        "list_comp" | "set_comp" => elems.push(node.get(1)),
        "and" | "or" => elems = node.items().iter().skip(1).cloned().collect(),
        "if_expr" => elems = node.items().iter().skip(2).cloned().collect(),
        "+" | "*" => elems = node.items().iter().skip(1).cloned().collect(),
        _ => elems = node.get(1).items(),
    }
    elems
}

/// does a container expression KEEP its elements (so what they are - a
/// typed container a name holds - is kept by whoever holds the container)
fn keeps_elements(head: &str) -> bool {
    matches!(head, "list" | "tuple" | "set" | "dict" | "list_comp" | "set_comp" | "dict_comp"
        | "+" | "*")
}

/// the typed container NAMES a container literal keeps (those of the
/// literals nested in it included)
fn literal_kept_names(lit: &Val, out: &mut Vec<String>) {
    for el in kept_elements(lit) {
        if el.head() == "name" && container_kind(&el).is_some() {
            let name = el.get(1).str_of();
            if !out.contains(&name) { out.push(name); }
        } else if keeps_elements(el.head()) {
            literal_kept_names(&el, out);
        }
    }
}

/// something is read through `name`
fn kept_read(name: &str) {
    let hit = KEPT.with(|k| {
        let mut out = String::new();
        for rec in k.borrow().iter() {
            if rec.copy_changed && name == rec.source {
                out = format!(
                    "cannot compile the read of '{}': the dynamic name '{}' holds a \
                     detached COPY of the typed {} '{}' - something of the dynamic \
                     side was changed in place before, and the two would not be \
                     one object. This oracle cannot follow the copy closer",
                    rec.source, rec.holder, kept_noun(&rec.source), rec.source);
                break;
            }
            if rec.source_changed && name == rec.holder {
                out = format!(
                    "cannot compile the read of '{}': it holds a detached COPY of \
                     the typed {} '{}', which was changed in place before, and \
                     the two would not be one object. This oracle cannot follow \
                     the copy closer",
                    rec.holder, kept_noun(&rec.source), rec.source);
                break;
            }
        }
        out
    });
    if !hit.is_empty() { bail(&hit); }
}

/// something is changed in place through the name `root` - at the name
/// itself, or (through) at one of its elements
fn kept_mutate(root: &str, through: bool) {
    let in_fn = IN_FN.with(|v| *v.borrow());
    let typed = container_kind(&Val::List(vec![
        Val::Str("name".into()), Val::Str(root.into())])).is_some();
    let hit = KEPT.with(|k| {
        let mut out = String::new();
        for rec in k.borrow_mut().iter_mut() {
            if rec.module && in_fn && (root == rec.holder || root == rec.source) {
                out = format!(
                    "cannot compile the change of '{}' in a function: the \
                     module-level name '{}' holds a detached COPY of the typed {} \
                     '{}' - a change made to one of them would not reach the other. \
                     This oracle cannot follow the copy closer",
                    root, rec.holder, kept_noun(&rec.source), rec.source);
                break;
            }
            if through {
                // the change reaches an element of the name: what the
                // name keeps, the element may be it
                if root == rec.holder { rec.copy_changed = true; }
                continue;
            }
            if root == rec.source {
                rec.source_changed = true;
            } else if rec.is_copy && root == rec.holder {
                rec.copy_changed = true;
            } else if root != rec.holder && !typed {
                // (a structural change of the keeper replaces elements, it
                // changes none; a typed container's elements are scalars)
                rec.copy_changed = true;
            }
        }
        out
    });
    if !hit.is_empty() { bail(&hit); }
}

/// the callee may change the elements of the name it is handed
fn kept_handled(node: &Val) {
    let mut names = Vec::new();
    kept_names(node, &mut names);
    KEPT.with(|k| {
        for rec in k.borrow_mut().iter_mut() {
            if names.contains(&rec.holder) { rec.copy_changed = true; }
        }
    });
}

/// a call of a function of the program, wherever it stands: what its
/// summary says it changes in place (a module-level name it writes, an
/// argument it changes) - a copy recorded under one of those names is
/// suspect from here on. A function that only answers a container
/// changes none (`return z` puts z in its summary as given out; a body
/// that only reads leaves it alone - read_only_block)
fn kept_call_changes(callee: &str, args: &[Val]) {
    let rec = match alias_fn(callee) {
        Some((_, _, rec)) => rec,
        None => return,
    };
    let mut changed: Vec<String> = Vec::new();
    for (i, arg) in args.iter().enumerate() {
        if arg.head() == "name" && !alias_reads_only(callee, i) {
            changed.push(arg.get(1).str_of());
        }
    }
    for n in &rec.mchg { changed.push(n.clone()); }
    if changed.is_empty() { return; }
    KEPT.with(|k| {
        for rec in k.borrow_mut().iter_mut() {
            if changed.contains(&rec.source) { rec.source_changed = true; }
            if changed.contains(&rec.holder) { rec.copy_changed = true; }
        }
    });
}

/// an expression: the names it reads, and every call in it - `y = g()`,
/// `return g()`, `if g():`, `f(g())` - scanned as the statement of a
/// bare call is: the callee, then the arguments (read first, in any
/// call), then what the callee may change in place. A call in an
/// expression used to change nothing here, so a function that changes
/// the source of a kept copy went unnoticed unless it was called bare
fn kept_scan_expr(node: &Val) {
    if let Val::List(v) = node {
        if node.head() == "call" {
            let args = node.get(2).items();
            kept_scan_expr(&node.get(1));
            for arg in &args { kept_scan_expr(arg); }
            kept_scan_call(&node.get(1), &args);
            return;
        }
        if node.head() == "name" {
            if let Some(Val::Str(n)) = v.get(1) { kept_read(n); }
        }
        for c in v { kept_scan_expr(c); }
    }
}

/// what a call may change in place: a mutating method of the name at
/// the bottom of its receiver chain; a builtin method of a dynamic
/// receiver, and any other callee that is not known to only read - what
/// it reaches through its receiver and its arguments
fn kept_scan_call(func: &Val, args: &[Val]) {
    if func.head() == "attribute" {
        let mname = func.get(2).str_of();
        match kept_root(&func.get(1)) {
            Some(root) => {
                if KEPT_MUTATORS.contains(&mname.as_str()) {
                    kept_mutate(&root, func.get(1).head() != "name");
                } else if !alias_is_function(&mname) {
                    // a builtin method of a dynamic receiver may
                    // change what it reaches
                    kept_handled(&func.get(1));
                }
            }
            None => kept_handled(&func.get(1)),
        }
        for arg in args { kept_handled(arg); }
    } else if func.head() == "name"
        && !KEPT_READ_CALLEES.contains(&func.get(1).str_of().as_str()) {
        // a function of the program, or a callee this oracle cannot
        // look into: it may change what it reaches through its
        // arguments
        kept_call_changes(&func.get(1).str_of(), args);
        for arg in args { kept_handled(arg); }
    }
}

/// one statement's own expressions, in the program's order (the
/// statement lists nested in it are scanned where they are converted)
fn kept_scan(st: &Val) {
    let head = st.head();
    let kids = st.items();
    match head {
        "assign" | "ann_assign" => kept_scan_expr(&st.get(2)),
        "aug_assign" => {
            if kids.len() >= 4 { kept_scan_expr(&st.get(3)); }
            if let Some(root) = kept_root(&st.get(1)) {
                if st.get(1).head() == "subscript" {
                    kept_mutate(&root, st.get(1).get(1).head() != "name");
                }
            }
        }
        "subscript_assign" | "subscript_aug_assign" => {
            if head == "subscript_assign" { kept_scan_expr(&st.get(3)); }
            if let Some(root) = kept_root(&st.get(1)) {
                kept_mutate(&root, st.get(1).head() == "subscript"
                    && st.get(1).get(1).head() != "name");
            }
            kept_scan_expr(&st.get(2));
            if head == "subscript_aug_assign" && kids.len() >= 5 {
                kept_scan_expr(&st.get(4));
            }
        }
        "delete" => {
            if let Some(root) = kept_root(&st.get(1)) {
                kept_mutate(&root, st.get(1).head() == "subscript"
                    && st.get(1).get(1).head() != "name");
            }
            if kids.len() >= 3 { kept_scan_expr(&st.get(2)); }
        }
        "attribute_aug_assign" | "attribute_assign" => {
            for c in kids.iter().skip(1) { kept_scan_expr(c); }
        }
        "if" | "while" => kept_scan_expr(&st.get(1)),
        "for" => kept_scan_expr(&st.get(2)),
        "match" => kept_scan_expr(&st.get(1)),
        "return" | "raise" => {
            if kids.len() > 1 { kept_scan_expr(&st.get(1)); }
        }
        // the statement of a call is the call expression
        "call" => kept_scan_expr(&st),
        _ => { for c in kids.iter().skip(1) { kept_scan_expr(c); } }
    }
}

/// `name.field` where the name is an instance of a class this oracle can
/// name (a function's parameter or local, a module-level instance) and
/// the field is a typed container's: (name, field)
fn typed_field_of(e: &Val) -> Option<(String, String)> {
    if e.head() != "attribute" || e.get(1).head() != "name" { return None; }
    let base = e.get(1).get(1).str_of();
    let cls = fn_ty_of(&base).or_else(|| {
        if has_fn_slot(&base) { None } else { global_ty_of(&base) } })?;
    let fld = e.get(2).str_of();
    field_kind(&cls, &fld).map(|_| (base, fld))
}

/// A method called on a typed container FIELD of an instance
/// (`self.v.push(x)`, `c.v.append(7)`): this oracle's method dispatch
/// reads such a field as a str field and emits code that fails at run
/// time (`AttributeError: 'str' object has no attribute 'append'`).
/// Older than the detached-alias work, found by its probes; refused by
/// name until the dispatch is fixed.
fn typed_field_call_scan(node: &Val) {
    if let Val::List(v) = node {
        if node.head() == "call" && v.len() >= 2 && v[1].head() == "attribute" {
            if let Some((base, fld)) = typed_field_of(&v[1].get(1)) {
                bail(&format!(
                    "cannot compile the call of the method '{}' on the field '{}' of '{}' \
                     (a typed container): this oracle reads such a field as a str field, and \
                     would emit code that fails at run time", v[1].get(2).str_of(), fld, base));
            }
        }
        for c in v { typed_field_call_scan(c); }
    }
}

/// `C(a)` with `a` a typed container NAME landing in a field that is not
/// a typed container's: the field would hold a detached COPY of the
/// container, and the caller keeps the container itself under its own
/// name (the Python planes' detached-alias check follows or refuses it).
/// This oracle cannot follow a copy into an instance: refused by name.
fn ctor_keep_scan(node: &Val) {
    if let Val::List(v) = node {
        if node.head() == "call" && v.len() >= 2 && v[1].head() == "name" {
            let cls = v[1].get(1).str_of();
            if let Some(fields) = class_fields(&cls) {
                let mut pairs: Vec<(usize, Val)> = Vec::new();
                for (i, arg) in node.get(2).items().into_iter().enumerate() {
                    pairs.push((i, arg));
                }
                for pair in node.get(3).items() {
                    let kids = pair.items();
                    if kids.len() >= 2 {
                        let key = kids[0].str_of();
                        if let Some(i) = fields.iter().position(|(f, _)| *f == key) {
                            pairs.push((i, kids[1].clone()));
                        }
                    }
                }
                for (i, arg) in pairs {
                    if container_kind(&arg).is_some()
                        && fields.get(i).and_then(|(f, _)| field_kind(&cls, f)).is_none() {
                        bail(&format!(
                            "cannot compile the constructor call of '{}': its argument '{}' (a \
                             typed {}) would land in the field '{}' - not a typed container's - \
                             as a detached COPY, beside the {} the caller holds. This oracle \
                             cannot follow the copy into the instance",
                            cls, arg.get(1).str_of(), kept_noun(&arg.get(1).str_of()),
                            fields[i].0, kept_noun(&arg.get(1).str_of())));
                    }
                }
            }
        }
        for c in v { ctor_keep_scan(c); }
    }
}

/// A typed container FIELD of an instance (`c.v`, `self.items`) stored
/// in a dynamic container or field: a detached copy of what whoever
/// holds the instance reaches too. The Python planes refuse it by name
/// (`_detach_field_store`: the field has no name of its own to follow
/// the copy by); this oracle cannot follow it either.
fn field_stored_bail(v: &Val) {
    // (a NAME of a typed container is the name-based follow's: kept_add)
    if v.head() != "attribute" { return; }
    if let Some(kind) = field_container_kind(v) {
        let noun = match kind {
            ContKind::List(_) => "list",
            ContKind::Dict(..) => "dict",
        };
        bail(&format!(
            "cannot compile the storing of the field '{}' of '{}' (a typed {}): it \
             would land in the dynamic side as a detached COPY, beside the one the \
             instance holds. This oracle has no name to follow the copy by",
            v.get(2).str_of(), v.get(1).get(1).str_of(), noun));
    }
}

/// the typed container fields a container literal keeps
fn field_stored_lit(lit: &Val) {
    let elems: Vec<Val> = kept_elements(lit);
    for el in &elems {
        if el.head() == "attribute" { field_stored_bail(el); }
        else if matches!(el.head(), "list" | "tuple" | "set" | "dict") { field_stored_lit(el); }
    }
}

/// The statement shapes a copy is kept by. (The copy a function's
/// answer is, is `answer_check`'s.)
fn detach_keep_check(st: &Val) {
    let head = st.head();
    if head == "func_def" || head == "class_def" || head == "enum_def" {
        // converted with the function's own registries (convert_func)
        return;
    }
    typed_field_call_scan(st);
    ctor_keep_scan(st);
    if head == "subscript_assign" { field_stored_bail(&st.get(3)); }
    if head == "subscript_assign" || head == "for" {
        let v = if head == "for" { st.get(2) } else { st.get(3) };
        if matches!(v.head(), "list" | "tuple" | "set" | "dict") { field_stored_lit(&v); }
    }
    if head == "assign" || head == "ann_assign" {
        let target = st.get(1);
        let value = st.get(2);
        if let Val::Str(name) = target {
            let mut kept = Vec::new();
            if matches!(value.head(),
                "list" | "tuple" | "set" | "dict" | "+" | "*") {
                field_stored_lit(&value);
                literal_kept_names(&value, &mut kept);
            } else if matches!(value.head(), "list_comp" | "set_comp" | "dict_comp") {
                for gen in value.get(2).items() {
                    let iterable = gen.items().get(1).cloned().unwrap_or(Val::Null);
                    if matches!(iterable.head(), "list" | "tuple" | "set" | "+" | "*") {
                        field_stored_lit(&iterable);
                        literal_kept_names(&iterable, &mut kept);
                    }
                }
                // ... and the typed containers its element expression
                // names: the result keeps them, as a literal keeps its
                // elements
                literal_kept_names(&value, &mut kept);
            } else if matches!(value.head(), "if_expr" | "and" | "or") {
                // the value is one of the operands: a typed container one
                // of them names is kept by the name, as a literal's
                // element is
                literal_kept_names(&value, &mut kept);
            }
            for source in kept { kept_add(&name, &source, false); }
            return;
        }
        if target.head() == "attribute" && container_kind(&value).is_some() {
            // the typed container field of a class this oracle can name
            // keeps the container itself; any other field is of the
            // dynamic representation and keeps a copy
            let base = target.get(1);
            let cls = expr_class(&base).or_else(|| {
                if base.head() == "name" { global_ty_of(&base.get(1).str_of()) } else { None }
            });
            let typed = cls.and_then(|c| field_kind(&c, &target.get(2).str_of())).is_some();
            if !typed {
                field_stored_bail(&value);
                let field = base.get(1).str_of();
                let source = value.get(1).str_of();
                if base.head() == "name" && !source.is_empty() {
                    kept_add(&base.get(1).str_of(), &source, false);
                } else {
                    bail(&format!(
                        "cannot compile the store of a typed container in the field \
                         '{}' of an instance this oracle cannot name: the dynamic \
                         side would hold a detached COPY", field));
                }
            }
        }
        return;
    }
    if head == "subscript_assign" {
        let value = st.get(3);
        if container_kind(&value).is_some() {
            match kept_root(&st.get(1)) {
                Some(holder) => kept_add(&holder, &value.get(1).str_of(), false),
                None => bail(&format!(
                    "cannot compile the store of a typed container in something this \
                     oracle cannot name: the dynamic side would hold a detached COPY")),
            }
        }
        return;
    }
    if head == "for" {
        let iterable = st.get(2);
        if let Some((base, fld)) = typed_field_of(&iterable) {
            // the same misread as a method receiver (typed_field_call_scan):
            // the loop ran zero times
            bail(&format!(
                "cannot compile the loop over the field '{}' of '{}' (a typed container): \
                 this oracle reads such a field as a str field, and the loop would run zero \
                 times", fld, base));
        }
        if matches!(iterable.head(), "list" | "tuple" | "set") {
            let mut kept = Vec::new();
            literal_kept_names(&iterable, &mut kept);
            if !kept.is_empty() {
                let mut names = Vec::new();
                bound_names(&st.get(1), &mut names);
                for holder in names {
                    for source in &kept { kept_add(&holder, source, true); }
                }
            }
        }
        return;
    }
    // `return` of a typed container that lives on: the answer of a
    // function of the dynamic ABI is a detached copy of it, followed at
    // each call site (answer_check) - nothing to refuse here
    if head == "return" { return; }
    if head == "call" && st.get(1).head() == "attribute" && st.items().len() >= 3 {
        // xs.append(a) / d.setdefault(k, a) / xs.extend([a]): a receiver
        // that is not a typed container keeps the argument
        let func = st.get(1);
        let mname = func.get(2).str_of();
        if KEPT_MUTATORS.contains(&mname.as_str())
            && container_kind(&func.get(1)).is_none() {
            for arg in st.get(2).items() {
                let mut kept = Vec::new();
                if container_kind(&arg).is_some() {
                    kept.push(arg.get(1).str_of());
                } else if matches!(arg.head(), "list" | "tuple" | "set" | "dict") {
                    field_stored_lit(&arg);
                    literal_kept_names(&arg, &mut kept);
                }
                field_stored_bail(&arg);
                if kept.is_empty() { continue; }
                match kept_root(&func.get(1)) {
                    Some(holder) => {
                        for source in kept { kept_add(&holder, &source, false); }
                    },
                    None => bail(&format!(
                        "cannot compile the store of a typed container through {}() \
                         on a receiver this oracle cannot name: the dynamic side \
                         would hold a detached COPY", mname)),
                }
            }
        }
    }
}

// ------------------------------------------------- what a call of the program answers
//
// A function of the dynamic ABI boxes a typed container it answers: the
// caller gets a detached COPY of it (the Python planes' `_detach_answer`
// / `_detach_call`). What it is a copy of is read from the callee's own
// return statements (`answer_sources`), and followed at each call site
// the way this oracle follows every detached copy - by names (`Kept`):
// a copy bound to a name is that name's, and what the program does to
// one of the two from there on is `kept_read` / `kept_mutate`'s to
// refuse. A copy that is only read is fine; one this oracle cannot
// name is refused where it is bound, kept or changed.

/// what the answer of a call may be a detached copy of, in the callee's
/// own names
#[derive(Clone, PartialEq, Debug)]
enum ASrc {
    /// a module-level typed container
    Global(String),
    /// the object of the callee's parameter number `usize`: a copy of
    /// a typed one, the very object of a dynamic one
    Param(usize),
    /// the typed container field `String` of the instance of the
    /// callee's parameter number `usize`
    Field(usize, String),
    /// something this oracle cannot place
    Unknown,
}

thread_local! {
    /// (function, what its answer may be a copy of - and whether a new
    /// container keeps such copies): read once per function while the
    /// functions are converted (the module's own names are all known
    /// then; a call site of the module's own code reads it again)
    static ANSWER_SRCS: RefCell<Vec<(String, Option<(Vec<ASrc>, bool)>)>> =
        RefCell::new(Vec::new());
    /// the functions whose answer is being read
    static ANSWER_ASKING: RefCell<Vec<String>> = RefCell::new(Vec::new());
    /// the functions of a call cycle an answer was asked for inside: their
    /// answers are computed again until nothing changes (the Python planes'
    /// `_detach_ans_cycle`)
    static ANSWER_CYCLE: RefCell<Vec<String>> = RefCell::new(Vec::new());
    /// the names of the scope that hold the copy a call answered
    static ANSWER_NAMES: RefCell<Vec<String>> = RefCell::new(Vec::new());
    /// (a typed container name, the typed container name it was bound
    /// to): typed aliases share one object - so a copy one of them holds
    /// is the other's too, and this oracle, which follows a copy by its
    /// one name, refuses it (typed_alias)
    static TYPED_ALIAS: RefCell<Vec<(String, String)>> = RefCell::new(Vec::new());
    /// the typed container names of the scope that hold the copy a call
    /// answered of ANOTHER name's object: followed by that name only -
    /// an alias, a copy or a keeper of the name is refused
    static TYPED_ANSWERS: RefCell<Vec<String>> = RefCell::new(Vec::new());
    /// the function being converted answers a container itself (the
    /// typed ABI: its callers take its answer for the container)
    static FN_RAW_RET: RefCell<bool> = const { RefCell::new(false) };
}

/// what the analysis of a function's return statements reads it by
struct ACtx {
    params: Vec<String>,
    annos: Vec<Val>,
    cls: Option<String>,
    bound: Vec<String>,
    lists: Vec<Vec<Val>>,
    /// every binding of a name of the function: (the name, how, the
    /// value) - answer_binds
    bind: Vec<(String, u8, Val)>,
}

/// a statement list and every one nested in it
fn answer_lists(stmts: &[Val], out: &mut Vec<Vec<Val>>) {
    out.push(stmts.to_vec());
    for st in stmts {
        match st.head() {
            "if" => {
                answer_lists(&st.get(2).items(), out);
                answer_lists(&st.get(3).items(), out);
            }
            "while" => answer_lists(&st.get(2).items(), out),
            "for" => {
                answer_lists(&st.get(3).items(), out);
                if st.items().len() > 4 { answer_lists(&st.get(4).items(), out); }
            }
            "match" => {
                for case in st.get(2).items() {
                    if case.head() == "match_case" && case.items().len() >= 4 {
                        answer_lists(&case.get(3).items(), out);
                    }
                }
            }
            _ => {}
        }
    }
}

/// is `name` a module-level typed container (the module's registries as
/// they stand between functions)?
fn module_typed(name: &str) -> bool {
    let m = alias_modules();
    m.lists.iter().any(|x| x == name) || m.dicts.iter().any(|x| x == name)
}

/// does a class of the module have a typed container field of that name?
fn typed_field_name(fld: &str) -> bool {
    ALIAS_CLASSES.with(|c| c.borrow().iter().any(|(_, fields, _)| {
        fields.iter().any(|(f, t)| f == fld
            && (t.starts_with("list[") || t.starts_with("dict[")))
    }))
}

/// the class of the callee's parameter `index` (the method's own for
/// self, else one written in the annotation)
fn param_class(ctx: &ACtx, index: usize) -> Option<String> {
    if index == 0 {
        if let Some(c) = &ctx.cls { return Some(c.clone()); }
    }
    let a = ctx.annos.get(index)?;
    if a.head() != "name" { return None; }
    let t = a.get(1).str_of();
    if is_class(&t) { Some(t) } else { None }
}

/// one binding target of the answer analysis (the Python planes'
/// `_detach_answer_bind`): every name it makes is the value (how 1)
fn answer_bind_one(target: &Val, value: &Val, out: &mut Vec<(String, u8, Val)>) {
    let names: Vec<String> = if let Val::Str(n) = target {
        vec![n.clone()]
    } else {
        let mut names = Vec::new();
        bound_names(target, &mut names);
        names
    };
    for n in names { out.push((n, 1, value.clone())); }
}

/// every binding of a statement list of the function whose answer is
/// analysed (the Python planes' `_detach_answer_bindings`): how 1 - the
/// name is the value; 2, 3, 4 - an element of an iterable, a part of a
/// matched subject, the new object of an augmented assignment: no term
/// either way. A field of one of the function's own instances is not a
/// name's binding
fn answer_binds(stmts: &[Val], out: &mut Vec<(String, u8, Val)>) {
    for st in stmts {
        let items = st.items();
        let has = |k: usize| !matches!(items.get(k), None | Some(Val::Null));
        match st.head() {
            "assign" => {
                let target = st.get(1);
                if target.head() == "attribute" && target.get(1).head() == "name" {
                    continue;
                }
                if has(2) { answer_bind_one(&target, &st.get(2), out); }
            }
            "ann_assign" => {
                if let Some(Val::Str(n)) = items.get(1) {
                    let value = st.get(2);
                    if !matches!(value, Val::Null) { out.push((n.clone(), 1, value)); }
                }
            }
            "tuple_assign" => {
                let targets = st.get(1);
                let value = st.get(2);
                let parts = value.get(1).items();
                let items = targets.items();
                if value.head() == "tuple" && !parts.is_empty() && parts.len() == items.len() {
                    for i in 0..items.len() {
                        answer_bind_one(&items[i], &parts[i], out);
                    }
                } else {
                    // what the value unpacks into: elements
                    let mut names = Vec::new();
                    bound_names(&targets, &mut names);
                    for n in names { out.push((n, 2, Val::Null)); }
                }
            }
            "multi_assign" => {
                for sub in st.get(1).items() {
                    if sub.head() != "assign" { continue; }
                    let sub_items = sub.items();
                    if matches!(sub_items.get(2), None | Some(Val::Null)) { continue; }
                    answer_bind_one(&sub.get(1), &sub.get(2), out);
                }
            }
            "for" => {
                let mut names = Vec::new();
                bound_names(&st.get(1), &mut names);
                for n in names { out.push((n, 2, Val::Null)); }
            }
            "aug_assign" => {
                let mut names = Vec::new();
                bound_names(&st.get(1), &mut names);
                for n in names { out.push((n, 4, Val::Null)); }
            }
            "match" => {
                for case in st.get(2).items() {
                    if case.head() != "match_case" || case.items().len() < 4 { continue; }
                    let pattern = case.get(1);
                    // `case name:` binds the whole subject; a capture
                    // inside a larger pattern a part of it
                    let whole = pattern.head() == "match_as"
                        && matches!(pattern.items().get(1), None | Some(Val::Null));
                    let mut captures = Vec::new();
                    pattern_captures(&pattern, &mut captures);
                    for n in captures {
                        out.push((n, if whole { 1 } else { 3 }, st.get(1)));
                    }
                }
            }
            _ => {}
        }
    }
}

/// what the VALUE of a returned expression may be: (what it may be a
/// detached copy of, whether it is a new container keeping such copies).
/// `stack`: the local names whose bindings are being read on the way (a
/// cycle through locals adds nothing - the Python planes' provisional
/// answer)
fn answer_value(value: &Val, ctx: &ACtx, stack: &mut Vec<String>) -> (Vec<ASrc>, bool) {
    let mut out: Vec<ASrc> = Vec::new();
    let mut kept = false;
    let add = |out: &mut Vec<ASrc>, s: ASrc| {
        if !out.contains(&s) { out.push(s); }
    };
    let head = value.head();
    if head == "name" {
        let n = value.get(1).str_of();
        if let Some(i) = ctx.params.iter().position(|p| *p == n) {
            // a parameter that may hold a container (no annotation,
            // object, list[...] / dict[...]): the callee's parameter is a
            // copy of the argument, or its very object. A scalar's, a
            // str's, an instance's parameter is nothing
            let a = ctx.annos.get(i).cloned().unwrap_or(Val::Null);
            if matches!(a, Val::Null) || a.head() == "subscript"
                || (a.head() == "name" && is_obj_annotation(&a.get(1).str_of())) {
                add(&mut out, ASrc::Param(i));
            }
            return (out, false);
        }
        if !ctx.bound.contains(&n) {
            if module_typed(&n) { add(&mut out, ASrc::Global(n)); }
            return (out, false);
        }
        // a local of the function: what its bindings bound it to
        if stack.iter().any(|x| *x == n) { return (out, false); }
        stack.push(n.clone());
        let mut bound_how = false;
        for (bn, how, bv) in &ctx.bind {
            if bn != &n { continue; }
            bound_how = true;
            if *how == 1 {
                let (more, k) = answer_value(bv, ctx, stack);
                kept = kept || k;
                for s in more { add(&mut out, s); }
            }
        }
        stack.pop();
        if !bound_how {
            // bound in a way this analysis does not read
            add(&mut out, ASrc::Unknown);
        }
        return (out, kept);
    }
    if head == "attribute" {
        let fld = value.get(2).str_of();
        let base = value.get(1);
        if base.head() == "name" {
            let b = base.get(1).str_of();
            if let Some(i) = ctx.params.iter().position(|p| *p == b) {
                if let Some(c) = param_class(ctx, i) {
                    if field_kind(&c, &fld).is_some() {
                        add(&mut out, ASrc::Field(i, fld));
                    }
                    // else: a scalar or instance field of a known class
                    return (out, false);
                }
                // the class is not written: so is the field's kind
                if typed_field_name(&fld) { add(&mut out, ASrc::Unknown); }
                return (out, false);
            }
        }
        // an instance the function made or the module holds
        if typed_field_name(&fld) { add(&mut out, ASrc::Unknown); }
        return (out, false);
    }
    if head == "call" {
        let func = value.get(1);
        let mut callee = answer_callee(value);
        if func.head() == "attribute" && func.get(1).head() == "name" {
            // a method of the class of a parameter (a method's own self):
            // that class names the callee
            let b = func.get(1).get(1).str_of();
            if let Some(i) = ctx.params.iter().position(|p| *p == b) {
                if let Some(c) = param_class(ctx, i) {
                    if let Some(m) = alias_method_of(&c, &func.get(2).str_of()) {
                        callee = Some(m);
                    }
                }
            }
        }
        if let Some(callee) = callee {
            let got = if callee.is_empty() {
                method_sources(&value.get(1).get(2).str_of())
            } else {
                answer_sources(&callee)
            };
            if let Some((srcs, k)) = got {
                kept = k;
                let args = value.get(2).items();
                let is_method = value.get(1).head() == "attribute";
                for s in srcs {
                    match s {
                        ASrc::Global(g) => add(&mut out, ASrc::Global(g)),
                        ASrc::Param(i) => {
                            let index = if is_method {
                                if i == 0 { continue; }
                                i - 1
                            } else { i };
                            let arg = args.get(index).cloned().unwrap_or(Val::Null);
                            // what the argument is in this function: a
                            // parameter's own (that parameter), a typed
                            // container of the module, what a local's
                            // bindings bound it to, a nested call's answer
                            if arg.head() == "name" {
                                let an = arg.get(1).str_of();
                                if let Some(j) = ctx.params.iter().position(|p| *p == an) {
                                    add(&mut out, ASrc::Param(j));
                                    continue;
                                }
                            }
                            let (more, _) = answer_value(&arg, ctx, stack);
                            for s in more { add(&mut out, s); }
                        }
                        other => add(&mut out, other),
                    }
                }
            }
        }
        return (out, kept);
    }
    if matches!(head, "list" | "tuple" | "set" | "dict") {
        // a new container keeping what its elements are
        let mut elements: Vec<Val> = Vec::new();
        if head == "dict" {
            for pair in value.get(1).items() {
                if pair.items().len() >= 2 { elements.push(pair.get(1)); }
            }
        } else {
            elements = value.get(1).items();
        }
        for el in &elements {
            let (more, _) = answer_value(el, ctx, stack);
            for s in more { add(&mut out, s); }
        }
        if out.is_empty() { return (out, false); }
        return (out, true);
    }
    if head == "if_expr" {
        for branch in [value.get(2), value.get(3)] {
            let (more, k) = answer_value(&branch, ctx, stack);
            kept = kept || k;
            for s in more { add(&mut out, s); }
        }
        return (out, kept);
    }
    if head == "and" || head == "or" {
        // the value is one of the operands
        for branch in value.items().into_iter().skip(1) {
            let (more, k) = answer_value(&branch, ctx, stack);
            kept = kept || k;
            for s in more { add(&mut out, s); }
        }
        return (out, kept);
    }
    (out, kept)
}

/// _detach_answer: what the answer of a call of the function `fname`
/// may be a detached copy of. None when it is nobody's copy (a scalar,
/// an instance, a container the function made itself). Read for every
/// function: of one of the typed ABI it says what its answer IS (only a
/// call site drops it - the typed ABI answers the container itself - but
/// a dynamic-ABI function returning it boxes it: a copy of that).
///
/// A function asked for while its own answer is computed (a call cycle)
/// has its answer so far - nothing yet; the functions of the cycle are
/// then computed again until nothing changes (the Python planes'
/// `_detach_ans_cycle`). Inside a function the answers are read once per
/// function (the module's own names are all known then); a call site of
/// the module's own code reads them again
fn answer_sources(fname: &str) -> Option<(Vec<ASrc>, bool)> {
    let memoed = |f: &str| ANSWER_SRCS.with(|s| s.borrow().iter()
        .find(|(k, _)| k == f).map(|(_, v)| v.clone()));
    if IN_FN.with(|v| *v.borrow()) {
        if let Some(got) = memoed(fname) { return got; }
    }
    if ANSWER_ASKING.with(|a| a.borrow().iter().any(|k| k == fname)) {
        let depth = ANSWER_ASKING.with(|a| a.borrow().len());
        if depth > 1 {
            let asking: Vec<String> = ANSWER_ASKING.with(|a| a.borrow().clone());
            ANSWER_CYCLE.with(|c| {
                let mut c = c.borrow_mut();
                for k in &asking {
                    if !c.iter().any(|x| x == k) { c.push(k.clone()); }
                }
            });
        }
        return memoed(fname).flatten();
    }
    ANSWER_ASKING.with(|a| a.borrow_mut().push(fname.to_string()));
    let out = answer_sources_now(fname);
    ANSWER_ASKING.with(|a| a.borrow_mut().pop());
    ANSWER_SRCS.with(|s| s.borrow_mut().push((fname.to_string(), out.clone())));
    if ANSWER_ASKING.with(|a| a.borrow().is_empty()) {
        let mut rounds = 0;
        while !ANSWER_CYCLE.with(|c| c.borrow().is_empty()) && rounds < 60 {
            rounds += 1;
            let cycle = ANSWER_CYCLE.with(|c| std::mem::take(&mut *c.borrow_mut()));
            let mut again = false;
            for one in &cycle {
                let old = memoed(one).unwrap_or(None);
                ANSWER_ASKING.with(|a| a.borrow_mut().push(one.clone()));
                let mut now = answer_sources_now(one);
                ANSWER_ASKING.with(|a| a.borrow_mut().pop());
                if rounds >= 60 {
                    // no fixpoint found: what this oracle cannot place
                    now = match now {
                        Some((mut srcs, k)) => {
                            if !srcs.contains(&ASrc::Unknown) { srcs.push(ASrc::Unknown); }
                            Some((srcs, k))
                        }
                        None => Some((vec![ASrc::Unknown], false)),
                    };
                }
                ANSWER_SRCS.with(|s| {
                    let mut s = s.borrow_mut();
                    match s.iter_mut().find(|(k, _)| k == one) {
                        Some(slot) => slot.1 = now.clone(),
                        None => s.push((one.clone(), now.clone())),
                    }
                });
                if now != old { again = true; }
            }
            if !again { break; }
        }
    }
    if IN_FN.with(|v| *v.borrow()) {
        if let Some(got) = memoed(fname) { return got; }
    }
    out
}

/// does the function have a parameter of the dynamic representation (no
/// annotation, or object / list / dict...)? Then a typed container it
/// answers is boxed at the return - a detached COPY. (A method's self is
/// no such parameter.)
fn has_pyobj_param(fd: &Val, method: bool) -> bool {
    let params = fd.get(2).items();
    let annos = fd.get(4).items();
    for i in 0..params.len() {
        if i == 0 && method { continue; }
        match annos.get(i) {
            None | Some(Val::Null) => return true,
            Some(a) => {
                if a.head() == "name" && is_obj_annotation(&a.get(1).str_of()) {
                    return true;
                }
            }
        }
    }
    false
}

/// is the function of the typed ABI - a raw answer (a container, a
/// scalar, a str, an instance) and no parameter of the dynamic
/// representation (a method's self is no such parameter)? Then a typed
/// container it answers is answered as it is: nobody's copy (the Python
/// planes' `static_funcs`). A function without a return annotation, or
/// with `-> object`, boxes what it answers
fn answer_typed_abi(fd: &Val, method: bool) -> bool {
    if has_pyobj_param(fd, method) { return false; }
    let ret = fd.get(5);
    match ret.head() {
        "subscript" => true,
        "name" => !is_obj_annotation(&ret.get(1).str_of()),
        _ => false,
    }
}

fn answer_typed_abi_of(fname: &str) -> bool {
    match ALIAS_DEFS.with(|d| d.borrow().iter()
        .find(|(k, _, _)| k == fname).map(|(_, c, v)| (c.clone(), v.clone()))) {
        Some((cls, fd)) => answer_typed_abi(&fd, cls.is_some()),
        None => false,
    }
}

/// is the callee's parameter `index` a typed container (its annotation
/// is list[...] / dict[...])? Then the argument is boxed at the call: the
/// callee's parameter is a copy of it. False when the callee is not one
/// function of the program this oracle can name
fn typed_param(callee: &str, index: usize) -> bool {
    if callee.is_empty() { return false; }
    let fd = ALIAS_DEFS.with(|d| d.borrow().iter()
        .find(|(k, _, _)| k == callee).map(|(_, _, v)| v.clone()));
    let fd = match fd { Some(f) => f, None => return false };
    match fd.get(4).items().get(index) {
        Some(a) => a.head() == "subscript",
        None => false,
    }
}

/// what a copy of the ARGUMENT of a typed parameter is a copy of, when
/// the argument is no name and no call: nothing for a value nobody else
/// holds (a literal, an operator's answer, a number), "" for a value this
/// oracle cannot place (a typed container field of an instance, an
/// element), and either branch of a conditional
fn arg_copy_names(arg: &Val, out: &mut Vec<String>) {
    let head = arg.head();
    if head == "if_expr" {
        arg_copy_names(&arg.get(2), out);
        arg_copy_names(&arg.get(3), out);
    } else if head == "and" || head == "or" {
        for b in arg.items().iter().skip(1) { arg_copy_names(b, out); }
    } else if !matches!(head, "list" | "tuple" | "set" | "dict" | "const" | "const_b") {
        if !out.iter().any(|s| s.is_empty()) { out.push(String::new()); }
    }
}

/// a typed container name bound to a typed container name: one object.
/// One of them holding the copy a call answered makes every alias of it
/// a second name of a copy this oracle follows by one name only
fn typed_alias(a: &str, b: &str) {
    let held = TYPED_ANSWERS.with(|t| t.borrow().iter().any(|x| x == a || x == b));
    if held {
        bail(&format!(
            "cannot compile the binding of the typed container name '{}' to the typed \
             container name '{}': one of them holds the answer of a function of the \
             dynamic ABI - a detached COPY of a typed container - so both would reach \
             the copy, and a change made to one of them would not reach what it is a \
             copy of. Give the function a typed return annotation (a function \
             answering a typed container shares the container)",
            a, b));
    }
    TYPED_ALIAS.with(|t| {
        let mut t = t.borrow_mut();
        if !t.iter().any(|(x, y)| x == a && y == b) { t.push((a.to_string(), b.to_string())); }
    });
}

fn answer_sources_now(fname: &str) -> Option<(Vec<ASrc>, bool)> {
    let found = ALIAS_DEFS.with(|d| d.borrow().iter()
        .find(|(k, _, _)| k == fname)
        .map(|(_, c, v)| (c.clone(), v.clone())));
    let (cls, fd) = found?;
    let params: Vec<String> = fd.get(2).items().iter().map(|p| p.str_of()).collect();
    let annos = fd.get(4).items();
    let body = fd.get(3).items();
    let mut lists: Vec<Vec<Val>> = Vec::new();
    answer_lists(&body, &mut lists);
    let mut bound: Vec<String> = Vec::new();
    for one in &lists {
        for st in one { locals_of(st, &mut bound); }
    }
    let mut bind: Vec<(String, u8, Val)> = Vec::new();
    for one in &lists { answer_binds(one, &mut bind); }
    let ctx = ACtx { params, annos, cls, bound, lists, bind };
    let returns: Vec<Val> = ctx.lists.iter().flatten()
        .filter(|st| st.head() == "return").map(|st| st.get(1)).collect();
    let mut srcs: Vec<ASrc> = Vec::new();
    let mut kept = false;
    for value in returns {
        let (more, k) = answer_value(&value, &ctx, &mut Vec::new());
        kept = kept || k;
        for s in more {
            if !srcs.contains(&s) { srcs.push(s); }
        }
    }
    if srcs.is_empty() { None } else { Some((srcs, kept)) }
}

/// what a call of the method `mname` on a receiver whose class is not
/// written may answer: over every method of that name
fn method_sources(mname: &str) -> Option<(Vec<ASrc>, bool)> {
    let targets: Vec<String> = ALIAS_CLASSES.with(|c| c.borrow().iter()
        .flat_map(|(_, _, ms)| ms.iter())
        .filter(|(n, _)| n == mname).map(|(_, f)| f.clone()).collect());
    let mut srcs: Vec<ASrc> = Vec::new();
    let mut kept = false;
    for t in targets {
        if answer_typed_abi_of(&t) { continue; }
        if let Some((more, k)) = answer_sources(&t) {
            kept = kept || k;
            for s in more {
                if !srcs.contains(&s) { srcs.push(s); }
            }
        }
    }
    if srcs.is_empty() { None } else { Some((srcs, kept)) }
}

/// the function of the program whose answer `value` is: a module
/// function, or the method of a receiver whose class this oracle can
/// name; "" for a method of the program on a receiver whose class it
/// cannot; None for every other call (a builtin's, a constructor's, an
/// unknown callee's answer is not followed, as nowhere in this oracle)
fn answer_callee(value: &Val) -> Option<String> {
    if value.head() != "call" { return None; }
    let func = value.get(1);
    if func.head() == "name" {
        let f = func.get(1).str_of();
        if alias_is_function(&f) && !has_fn_slot(&f) { return Some(f); }
        return None;
    }
    if func.head() == "attribute" && func.get(1).head() == "name" {
        let base = func.get(1).get(1).str_of();
        let cls = fn_ty_of(&base).or_else(|| {
            if has_fn_slot(&base) { None } else { global_ty_of(&base) } });
        if let Some(c) = cls {
            if let Some(m) = alias_method_of(&c, &func.get(2).str_of()) {
                return Some(m);
            }
        }
        if alias_user_method(&func.get(2).str_of()) { return Some(String::new()); }
    }
    None
}

/// how a refusal names the call
fn answer_text(value: &Val) -> String {
    let func = value.get(1);
    if func.head() == "name" { return format!("'{}'", func.get(1).str_of()); }
    if func.head() == "attribute" {
        return format!("the method '{}' of the program", func.get(2).str_of());
    }
    "a function of the program".to_string()
}

/// the names, in this scope, of the typed containers the value - the
/// answer of a call of the program - may be a detached copy of ("":
/// one this oracle cannot place), and whether it is a new container
/// keeping such copies; None when it is nobody's copy
fn call_copy_names(value: &Val) -> Option<(Vec<String>, bool)> {
    let callee = answer_callee(value)?;
    let is_method = value.get(1).head() == "attribute";
    let (srcs, kept) = if callee.is_empty() {
        method_sources(&value.get(1).get(2).str_of())?
    } else if answer_typed_abi_of(&callee) {
        // a function of the typed ABI answers the container itself
        return None;
    } else {
        answer_sources(&callee)?
    };
    let args = value.get(2).items();
    let mut out: Vec<String> = Vec::new();
    let push = |out: &mut Vec<String>, s: String| {
        if !out.contains(&s) { out.push(s); }
    };
    for src in &srcs {
        match src {
            ASrc::Global(n) => push(&mut out, n.clone()),
            ASrc::Param(i) => {
                let index = if is_method {
                    if *i == 0 { continue; }
                    i - 1
                } else { *i };
                let arg = args.get(index).cloned().unwrap_or(Val::Null);
                if arg.head() == "name" {
                    // a typed container of this scope is boxed at the call
                    if container_kind(&arg).is_some() {
                        push(&mut out, arg.get(1).str_of());
                    }
                } else if let Some((more, _)) = call_copy_names(&arg) {
                    for m in more { push(&mut out, m); }
                } else if typed_param(&callee, *i) {
                    // the callee's typed parameter is a copy of the argument
                    let mut more: Vec<String> = Vec::new();
                    arg_copy_names(&arg, &mut more);
                    for m in more { push(&mut out, m); }
                }
            }
            ASrc::Field(..) | ASrc::Unknown => push(&mut out, String::new()),
        }
    }
    if out.is_empty() { None } else { Some((out, kept)) }
}

/// does the callee only READ the object of its parameter `index`? Then
/// a copy handed to it is as good as the original
fn alias_reads_only(callee: &str, index: usize) -> bool {
    match alias_fn(callee) {
        Some((_, _, rec)) => {
            !rec.mutp.contains(&index) && !rec.escp.contains(&index)
                && !rec.fu && !rec.unk
        }
        None => false,
    }
}

/// a typed container name that holds the copy a call answered (of
/// another name's object) is aliased, copied, kept or handed on: this
/// oracle follows that copy by the one name - refuse
fn typed_answer_used(name: &str, what: &str) {
    if !TYPED_ANSWERS.with(|t| t.borrow().iter().any(|x| x == name)) { return; }
    bail(&format!(
        "cannot compile {}: a copy or an alias of it would be a second name of the \
         copy, and a change made to one of them would not reach what it is a copy \
         of. Give the function a typed return annotation (a function answering a \
         typed container shares the container), or keep the answer in one name",
        what));
}

/// does the function change or keep anything? Then a copy handed to it
/// is not what it reads
fn function_body_reads_only(callee: &str, depth: usize) -> bool {
    if depth > 6 { return false; }
    let fd = ALIAS_DEFS.with(|d| d.borrow().iter()
        .find(|(k, _, _)| k == callee).map(|(_, _, v)| v.clone()));
    match fd {
        Some(body) => read_only_block(&body.get(3).items(), depth + 1),
        None => false,
    }
}

/// does this expression only read? (no method of KEPT_MUTATORS, no
/// method of the program, no call to a callee that may change or keep
/// what it reaches)
fn read_only_expr(node: &Val, depth: usize) -> bool {
    let items = node.items();
    if items.is_empty() { return true; }
    if !matches!(items[0], Val::Str(_)) {
        return items.iter().all(|c| read_only_expr(c, depth));
    }
    match node.head() {
        "call" => {
            let callee = node.get(1);
            if callee.head() == "attribute" {
                let mname = callee.get(2).str_of();
                if KEPT_MUTATORS.contains(&mname.as_str()) { return false; }
                if alias_user_method(&mname) { return false; }
                if !read_only_expr(&callee.get(1), depth) { return false; }
            } else if callee.head() == "name" {
                let f = callee.get(1).str_of();
                if !KEPT_READ_CALLEES.contains(&f.as_str())
                    && !function_body_reads_only(&f, depth) {
                    return false;
                }
            } else {
                return false;
            }
            for arg in node.get(2).items() {
                if !read_only_expr(&arg, depth) { return false; }
            }
            for pair in node.get(3).items() {
                let p = pair.items();
                if p.len() >= 2 && !read_only_expr(&p[1], depth) { return false; }
            }
            true
        }
        "func_def" | "class_def" | "enum_def" | "lambda" => false,
        _ => items.iter().all(|c| read_only_expr(c, depth)),
    }
}

/// does this block only read? (no statement changes a container in
/// place: no subscript or attribute target, no `del`, no mutator
/// method, no call that may change what it reaches) - a loop over the
/// answer of a call only reads the copy then
fn read_only_block(stmts: &[Val], depth: usize) -> bool {
    if depth > 6 { return false; }
    stmts.iter().all(|st| read_only_stmt(st, depth))
}

fn read_only_stmt(st: &Val, depth: usize) -> bool {
    let head = st.head();
    if head.is_empty() { return true; }
    match head {
        "line" | "pass" | "break" | "continue" => true,
        "assign" | "ann_assign" => {
            if !matches!(st.get(1), Val::Str(_)) { return false; }
            read_only_expr(&st.get(2), depth)
        }
        "aug_assign" => match st.get(1) {
            Val::Str(_) => true,
            _ => false,
        },
        "call" => read_only_expr(st, depth),
        "return" | "raise" => {
            if st.items().len() < 2 { return true; }
            read_only_expr(&st.get(1), depth)
        }
        "if" | "while" => {
            read_only_expr(&st.get(1), depth)
                && read_only_block(&st.get(2).items(), depth)
                && read_only_block(&st.get(3).items(), depth)
        }
        "for" => {
            read_only_expr(&st.get(2), depth)
                && read_only_block(&st.get(3).items(), depth)
                && read_only_block(&st.get(4).items(), depth)
        }
        "match" => st.get(2).items().iter().all(|case| {
            read_only_block(&case.get(3).items(), depth)
        }),
        _ => false,
    }
}

/// note the copy a call answered: the name `holder` keeps it (it IS
/// the copy, or a new container keeping it). Followed by name inside
/// the scope, as every copy this oracle follows
fn kept_add_answer(holder: &str, source: &str, kept: bool) {
    let module = !IN_FN.with(|v| *v.borrow());
    if source == holder && !kept {
        // the copy is of the name's own object (`lit = flush(out, lit)`:
        // the callee hands the list back): the old object is nobody's
        // from here - unless a typed alias, a dynamic copy or a keeper
        // of the name still reaches it: then a change made to the name
        // would not reach what they hold (or the other way round)
        let shared = TYPED_ALIAS.with(|t| t.borrow().iter()
            .any(|(a, b)| a == holder || b == holder));
        let copied = KEPT.with(|k| k.borrow().iter()
            .any(|r| !r.answer && r.source == holder));
        if shared || copied {
            bail(&format!(
                "cannot compile the binding of the answer of a function of the dynamic \
                 ABI to the typed container name '{}': the answer is a detached COPY of \
                 the {} '{}' itself hands on, and {} still reaches the {} it was - a \
                 change made to one would not reach the other. Give the function a \
                 typed return annotation (a function answering a typed container \
                 shares the container)",
                holder, kept_noun(holder), holder,
                if shared { "a typed alias of the name" } else { "a copy of the name" },
                kept_noun(holder)));
        }
        return;
    }
    KEPT.with(|k| {
        let mut k = k.borrow_mut();
        if k.iter().any(|r| r.holder == holder && r.source == source
            && r.is_copy == !kept) { return; }
        k.push(Kept {
            holder: holder.to_string(), source: source.to_string(),
            copy_changed: false, source_changed: false, module, is_copy: !kept,
            answer: true,
        });
    });
    if container_kind(&Val::List(vec![
        Val::Str("name".into()), Val::Str(holder.into())])).is_some() {
        TYPED_ANSWERS.with(|t| {
            let mut t = t.borrow_mut();
            if !t.iter().any(|x| x == holder) { t.push(holder.to_string()); }
        });
    }
}

/// a copy this oracle cannot place would be bound, kept or changed
/// where this scope follows copies by name
fn answer_unnamed(what: &str, value: &Val, where_: &str) -> ! {
    bail(&format!(
        "cannot compile {}: the answer of {} is a detached COPY of a typed \
         container this oracle cannot place{}, and it has no name to follow the \
         copy by. Give the function a typed return annotation (a function \
         answering a typed container shares the container)",
        what, answer_text(value), where_))
}

/// the typed container NAMES a container keeps, and the copies a call
/// answered in its elements ((holder-or-"", source))
fn literal_answer_sources(lit: &Val, out: &mut Vec<(String, String)>) {
    for el in kept_elements(lit) {
        element_answer_sources(&el, out);
    }
}

/// what the VALUE of one element expression a container keeps may be: a
/// typed container a name holds, the copy a call answered, what a
/// container nested in it keeps, one of the operands of an `if`
/// expression / `and` / `or` - or, in any other expression, a call this
/// oracle cannot follow the answer of out of: refused there
fn element_answer_sources(el: &Val, out: &mut Vec<(String, String)>) {
    let push = |out: &mut Vec<(String, String)>, s: String| {
        if !out.iter().any(|(h, s2)| h.is_empty() && *s2 == s) {
            out.push((String::new(), s));
        }
    };
    if el.head() == "name" && container_kind(el).is_some() {
        let name = el.get(1).str_of();
        push(out, name);
    } else if let Some(srcs) = kept_held_sources(el) {
        // a name that holds a copy, or an element of one: the container
        // that keeps the element keeps the copy the same way
        for s in srcs { push(out, s); }
    } else if let Some((more, _)) = call_copy_names(el) {
        for s in more { push(out, s); }
    } else if keeps_elements(el.head()) {
        literal_answer_sources(el, out);
    } else if matches!(el.head(), "if_expr" | "and" | "or") {
        for operand in el.items().iter().skip(1) {
            element_answer_sources(operand, out);
        }
    } else {
        let got = copy_answer_in(el, 0);
        if !got.is_empty() {
            bail(&format!(
                "cannot compile the binding of a container: its element expression holds \
                 the answer of {} - a detached COPY of a typed container, kept where this \
                 oracle does not follow the copy. Bind the answer to a name first, or \
                 give the function a typed return annotation (a function answering a \
                 typed container shares the container)", got));
        }
    }
}

/// a name bound to ONE element of a container expression (`x =
/// [[get()], []][0]`, `x = [[get()] for _ in [1]][0]`): what that
/// element keeps, the name keeps. A constant index picks the element of
/// a literal; any other index (a name, a slice, a negative or out of
/// range one) may be any element, so every element stays suspect
fn kept_follow_subscript(holder: &str, value: &Val) {
    let base = value.get(1);
    if !matches!(base.head(),
        "list" | "tuple" | "set" | "dict" | "list_comp" | "set_comp" | "dict_comp")
    {
        kept_follow(holder, value);
        return;
    }
    let elems = kept_elements(&base);
    let index = match value.get(2) {
        Val::List(_) if value.get(2).head() == "const" => match value.get(2).get(1) {
            Val::Int(i) => Some(i),
            _ => None,
        },
        _ => None,
    };
    let mut chosen: Vec<Val> = Vec::new();
    let is_element = value.get(2).head() != "slice";
    if matches!(base.head(), "list_comp" | "set_comp") {
        // any iteration of the comprehension may be the one the index
        // lands on: its element expression keeps what it keeps
        if let Some(el) = elems.first() { chosen.push(el.clone()); }
    } else if let Some(i) = index {
        if i >= 0 && (i as usize) < elems.len() {
            chosen.push(elems[i as usize].clone());
        } else {
            chosen = elems;
        }
    } else {
        chosen = elems;
    }
    let mut kept: Vec<(String, String)> = Vec::new();
    for el in &chosen {
        element_answer_sources(el, &mut kept);
    }
    if matches!(base.head(), "list_comp" | "set_comp" | "dict_comp") {
        for gen in base.get(2).items() {
            let iterable = gen.items().get(1).cloned().unwrap_or(Val::Null);
            if keeps_elements(iterable.head()) {
                literal_answer_sources(&iterable, &mut kept);
            } else if let Some(srcs) = kept_held_sources(&iterable) {
                for s in srcs {
                    if !kept.iter().any(|(h, s2)| h.is_empty() && *s2 == s) {
                        kept.push((String::new(), s));
                    }
                }
            }
        }
    }
    for (_, src) in kept {
        // an element of a container expression IS what it keeps (a
        // slice is a new container keeping its elements)
        kept_add_answer(holder, &src, !is_element);
    }
}

/// what the KEPT records say a VALUE expression of this scope keeps:
/// the sources of the copies a name holds, or those of the elements of
/// a name's container (a subscript/attribute chain's root)
fn kept_held_sources(value: &Val) -> Option<Vec<String>> {
    let root = match value.head() {
        "name" => Some(value.get(1).str_of()),
        "subscript" | "attribute" => kept_root(value),
        _ => None,
    }?;
    let mut out: Vec<String> = Vec::new();
    KEPT.with(|k| {
        for rec in k.borrow().iter() {
            if rec.holder == root && !out.contains(&rec.source) {
                out.push(rec.source.clone());
            }
        }
    });
    if out.is_empty() { None } else { Some(out) }
}

/// does this value keep what its parts hold? a name, a container
/// literal / comprehension / concat / repeat (its elements), an `if`
/// expression / `and` / `or` (its operands), an element of a container,
/// a field read, a builder's result (the arguments' elements) - but not
/// a call of the program (its answer is call_copy_names' to follow, or
/// is refused where it is bound)
fn kept_keeps(value: &Val) -> bool {
    match value.head() {
        "name" | "list" | "tuple" | "set" | "dict" | "list_comp" | "set_comp"
        | "dict_comp" | "if_expr" | "and" | "or" | "+" | "*" | "subscript"
        | "attribute" => true,
        "call" => {
            let func = value.get(1);
            if func.head() == "name" {
                let f = func.get(1).str_of();
                !alias_is_function(&f)
                    && matches!(f.as_str(),
                        "list" | "tuple" | "set" | "dict" | "sorted" | "zip")
            } else if func.head() == "attribute" {
                matches!(func.get(2).str_of().as_str(),
                    "copy" | "keys" | "values" | "items")
            } else {
                false
            }
        }
        _ => false,
    }
}

/// a name of this scope bound to a value that keeps a copy (a name, an
/// element, a builder's result): the records of what it keeps are the
/// name's own from here on - the name IS the copy when the value is the
/// name the copy is bound to, or an element of a container that keeps it
fn kept_follow(holder: &str, value: &Val) {
    if keeps_elements(value.head()) {
        // the value is a container literal / comprehension / concat: what
        // its elements are, the holder keeps - as the name of a container
        // literal bound by an assignment keeps them
        let mut kept: Vec<(String, String)> = Vec::new();
        literal_answer_sources(value, &mut kept);
        if matches!(value.head(), "list_comp" | "set_comp" | "dict_comp") {
            for gen in value.get(2).items() {
                let iterable = gen.items().get(1).cloned().unwrap_or(Val::Null);
                if keeps_elements(iterable.head()) {
                    literal_answer_sources(&iterable, &mut kept);
                } else if let Some(srcs) = kept_held_sources(&iterable) {
                    for s in srcs {
                        if !kept.iter().any(|(h, s2)| h.is_empty() && *s2 == s) {
                            kept.push((String::new(), s));
                        }
                    }
                }
            }
        }
        for (_, src) in kept { kept_add_answer(holder, &src, true); }
        return;
    }
    let is_name = value.head() == "name";
    let is_element = value.head() == "subscript" && value.get(2).head() != "slice";
    let mut roots: Vec<String> = Vec::new();
    match kept_root(value) {
        Some(root) => roots.push(root),
        None => kept_names(value, &mut roots),
    }
    for root in roots {
        kept_follow_at(holder, &root, is_name, is_element);
    }
}

/// the records a binding at the root's value makes: (source, the new
/// name IS the copy, the copy is an answer)
fn kept_follow_at(holder: &str, root: &str, is_name: bool, is_element: bool) {
    let mut found: Vec<(String, bool, bool)> = Vec::new();
    KEPT.with(|k| {
        for rec in k.borrow().iter() {
            if rec.holder != root { continue; }
            let the_copy = (rec.is_copy && is_name) || (!rec.is_copy && is_element);
            found.push((rec.source.clone(), the_copy, rec.answer));
        }
    });
    for (source, the_copy, answer) in found {
        kept_push(holder, &source, the_copy, answer);
    }
}

/// record a copy the analysis follows into a name the keeping value
/// makes - without the refusals of a direct keeping (kept_add): the
/// value keeps the copy exactly as the root's records say
fn kept_push(holder: &str, source: &str, the_copy: bool, answer: bool) {
    let module = !IN_FN.with(|v| *v.borrow());
    KEPT.with(|k| {
        let mut k = k.borrow_mut();
        if k.iter().any(|r| r.holder == holder && r.source == source
            && r.is_copy == the_copy) { return; }
        k.push(Kept {
            holder: holder.to_string(), source: source.to_string(),
            copy_changed: false, source_changed: false, module, is_copy: the_copy,
            answer,
        });
    });
}

/// the copy a call answered, at the statement that does something with
/// it (the Python planes' notes K / M / b of `_detach_check`). A copy
/// that is only read - `print(f())`, `len(f())`, `f()[0]` - meets no
/// statement of its own here, and is fine
fn answer_check(st: &Val) {
    let head = st.head();
    if head == "func_def" || head == "class_def" || head == "enum_def" { return; }
    if head == "assign" || head == "ann_assign" {
        let target = st.get(1);
        let value = st.get(2);
        if let Val::Str(name) = target {
            if value.head() == "name" && container_kind(&value).is_some() {
                typed_alias(&name, &value.get(1).str_of());
            }
            // the name holds something else from this statement on
            TYPED_ANSWERS.with(|t| t.borrow_mut().retain(|x| *x != name));
            if let Some((sources, kept)) = call_copy_names(&value) {
                for src in &sources {
                    if src.is_empty() {
                        answer_unnamed(&format!(
                            "the binding of the answer of {} to the name '{}'",
                            answer_text(&value), name), &value, "");
                    }
                    kept_add_answer(&name, src, kept);
                }
                ANSWER_NAMES.with(|a| a.borrow_mut().push(name.clone()));
                return;
            }
            if keeps_elements(value.head()) {
                // the container the name keeps holds what its elements
                // are: the copies calls answered in them (a literal's, a
                // comprehension's element expression's) - and what a
                // comprehension reads off its iterables: a copy a call
                // answered in a literal iterable may be an element of the
                // result, as an element of a literal is
                let mut kept: Vec<(String, String)> = Vec::new();
                literal_answer_sources(&value, &mut kept);
                if matches!(value.head(), "list_comp" | "set_comp" | "dict_comp") {
                    for gen in value.get(2).items() {
                        let iterable = gen.items().get(1).cloned().unwrap_or(Val::Null);
                        if keeps_elements(iterable.head()) {
                            literal_answer_sources(&iterable, &mut kept);
                        } else if let Some(srcs) = kept_held_sources(&iterable) {
                            // the comprehension reads its elements off a
                            // container that keeps copies: the result
                            // keeps them too
                            for s in srcs {
                                if !kept.iter().any(|(h, s2)| h.is_empty() && *s2 == s) {
                                    kept.push((String::new(), s));
                                }
                            }
                        }
                    }
                }
                for (_, src) in kept { kept_add_answer(&name, &src, true); }
            } else if matches!(value.head(), "if_expr" | "and" | "or") {
                // the value is one of the operands: what a call answered
                // in one is kept by the name, as the value of a call is
                let mut kept: Vec<(String, String)> = Vec::new();
                for operand in value.items().iter().skip(1) {
                    element_answer_sources(operand, &mut kept);
                }
                for (_, src) in kept { kept_add_answer(&name, &src, true); }
            } else if value.head() == "subscript" {
                // a name bound to one element of a container expression:
                // what that element keeps, the name keeps
                kept_follow_subscript(&name, &value);
            } else if kept_keeps(&value) {
                // a name, an element, a builder's result: the copies the
                // value keeps (by the records of the names it reads) are
                // this name's from here on
                kept_follow(&name, &value);
            }
            return;
        }
        if target.head() == "attribute" && target.get(1).head() == "name" {
            // the field of an instance keeps the answer
            let base = target.get(1).get(1).str_of();
            let typed = expr_class(&target.get(1))
                .and_then(|c| field_kind(&c, &target.get(2).str_of())).is_some();
            if let Some((sources, kept)) = call_copy_names(&value) {
                for src in &sources {
                    if src.is_empty() {
                        answer_unnamed(&format!(
                            "the store of the answer of {} in the field '{}'",
                            answer_text(&value), target.get(2).str_of()), &value, "");
                    }
                    if typed {
                        // the typed container field of the instance keeps the
                        // copy itself: whoever reaches the instance reaches
                        // it, and this oracle has no name to follow it by
                        bail(&format!(
                            "cannot compile the store of the answer of {} in the typed \
                             container field '{}' of an instance: the answer is a \
                             detached COPY of a typed container, and whoever reaches the \
                             instance would reach the copy - a change made to one of \
                             them would not reach the other. Give the function a typed \
                             return annotation (a function answering a typed container \
                             shares the container)",
                            answer_text(&value), target.get(2).str_of()));
                    }
                    kept_add_answer(&base, src, kept);
                }
            }
        }
        answer_shape_sweep(st);
        return;
    }
    if matches!(head, "tuple_assign" | "tuple_unpack" | "aug_assign" | "multi_assign"
        | "match") {
        answer_shape_sweep(st);
        return;
    }
    if head == "subscript_assign" {
        let where_ = st.get(1);
        let value = st.get(3);
        // the copy is changed at the call site: f()["k"] = 2
        if call_copy_names(&where_).is_some() {
            bail(&format!(
                "cannot compile the store through the answer of {}: that answer is \
                 a detached COPY of a typed container, and the change would not \
                 reach the container. Bind the answer to a name first",
                answer_text(&where_)));
        }
        if let Some((sources, kept)) = call_copy_names(&value) {
            match kept_root(&where_) {
                Some(holder) => {
                    for src in &sources {
                        if src.is_empty() {
                            answer_unnamed(&format!(
                                "the store of the answer of {}", answer_text(&value)),
                                &value, "");
                        }
                        kept_add_answer(&holder, src, kept);
                    }
                }
                None => answer_unnamed(&format!(
                    "the store of the answer of {}", answer_text(&value)), &value, ""),
            }
        } else if kept_keeps(&value) {
            if let Some(holder) = kept_root(&where_) {
                kept_follow(&holder, &value);
            }
        }
        return;
    }
    if head == "call" && st.items().len() >= 3 {
        let func = st.get(1);
        let args = st.get(2).items();
        if func.head() == "attribute" {
            let mname = func.get(2).str_of();
            let recv = func.get(1);
            // a method called on the copy a call answered, or on an
            // element of one: f().update(...), f()[0].append(x)
            let mut on_copy = call_copy_names(&recv).is_some();
            if recv.head() == "subscript" { on_copy = on_copy || call_copy_names(&recv.get(1)).is_some(); }
            if on_copy && !KEPT_READ_CALLEES.contains(&mname.as_str())
                && !ALIAS_READ_METHODS.contains(&mname.as_str()) {
                bail(&format!(
                    "cannot compile the call of the method '{}' on the answer of {}: \
                     that answer is a detached COPY of a typed container, and what \
                     the method does to it would not reach the container. Bind the \
                     answer to a name first", mname, answer_text(&recv)));
            }
            let user_named = alias_user_method(&mname);
            if (KEPT_MUTATORS.contains(&mname.as_str()) || user_named)
                && container_kind(&recv).is_none() {
                let mut read_only = false;
                if user_named && !KEPT_MUTATORS.contains(&mname.as_str()) {
                    // a method of the program: does every method of
                    // that name only read its arguments?
                    read_only = ALIAS_CLASSES.with(|c| c.borrow().iter()
                        .all(|(_, _, ms)| ms.iter().filter(|(n, _)| n == &mname)
                            .all(|(_, f)| alias_reads_only(f, 1))));
                }
                for (i, arg) in args.iter().enumerate() {
                    if let Some((sources, kept)) = call_copy_names(arg) {
                        if read_only { continue; }
                        if user_named && !KEPT_MUTATORS.contains(&mname.as_str()) {
                            bail(&format!(
                                "cannot compile the call of the method '{}' with the \
                                 answer of {} as its argument: that answer is a \
                                 detached COPY of a typed container, and what the \
                                 method does to it would not reach the container",
                                mname, answer_text(arg)));
                        }
                        let _ = i;
                        match kept_root(&recv) {
                            Some(holder) => {
                                for src in &sources {
                                    if src.is_empty() {
                                        answer_unnamed(&format!(
                                            "the store of the answer of {} through {}()",
                                            answer_text(arg), mname), arg, "");
                                    }
                                    kept_add_answer(&holder, src, kept);
                                }
                            }
                            None => answer_unnamed(&format!(
                                "the store of the answer of {} through {}()",
                                answer_text(arg), mname), arg, ""),
                        }
                    } else if kept_keeps(arg) {
                        // an argument that keeps a copy by its name: the
                        // receiver keeps it as the argument does
                        if read_only { continue; }
                        if let Some(holder) = kept_root(&recv) {
                            kept_follow(&holder, arg);
                        }
                    }
                }
            }
        } else if func.head() == "name" {
            let f = func.get(1).str_of();
            if alias_is_function(&f) && !has_fn_slot(&f) {
                for (i, arg) in args.iter().enumerate() {
                    if arg.head() == "name" && !alias_reads_only(&f, i) {
                        typed_answer_used(&arg.get(1).str_of(), &format!(
                            "the call of '{}' with the typed container '{}' as its \
                             argument", f, arg.get(1).str_of()));
                    }
                    if let Some((sources, kept)) = call_copy_names(arg) {
                        if alias_reads_only(&f, i) { continue; }
                        // the callee may change the copy, or keep it
                        let _ = (sources, kept);
                        bail(&format!(
                            "cannot compile the call of '{}' with the answer of {} as \
                             its argument: that answer is a detached COPY of a typed \
                             container, and what '{}' does to it would not reach the \
                             container. Bind the answer to a name first",
                            f, answer_text(arg), f));
                    }
                }
            }
        }
        return;
    }
    if head == "aug_assign" && st.get(1).head() == "name" {
        // `x += v`: every plane re-binds the name to a new list (a
        // language decision, the Python planes' `_detach_aug_copy`): the
        // copy x held is changed by nobody. A copy changed BEFORE the aug
        // stays recorded: its source must not be read as it was
        let n = st.get(1).get(1).str_of();
        KEPT.with(|k| k.borrow_mut().retain(
            |r| !(r.answer && r.holder == n && !r.copy_changed && !r.source_changed)));
        TYPED_ANSWERS.with(|t| t.borrow_mut().retain(|x| *x != n));
        return;
    }
    if head == "for" {
        let iterable = st.get(2);
        if call_copy_names(&iterable).is_some() {
            // the loop reads the copy, one element at a time: a body
            // that only reads the element reaches the copy nowhere
            if read_only_block(&st.get(3).items(), 0)
                && read_only_block(&st.get(4).items(), 0) {
                return;
            }
            bail(&format!(
                "cannot compile the loop over the answer of {}: that answer is a \
                 detached COPY of a typed container, and what the loop's body does \
                 would not reach the container. Bind the answer to a name first",
                answer_text(&iterable)));
        }
        answer_shape_sweep(st);
        return;
    }
    if head == "return" && IN_FN.with(|v| *v.borrow()) {
        let value = st.get(1);
        if call_copy_names(&value).is_some() {
            if FN_RAW_RET.with(|r| *r.borrow()) {
                bail(&format!(
                    "cannot compile the return of the answer of {} from the function \
                     '{}': that answer is a detached COPY of a typed container, and \
                     this function answers the container itself (it is of the typed \
                     ABI), so its callers would take the copy for the container. \
                     Give {} a typed return annotation (a function answering a typed \
                     container shares the container)",
                    answer_text(&value), CUR_FN.with(|f| f.borrow().clone()),
                    answer_text(&value)));
            }
            return;
        }
        if value.head() == "name" {
            let n = value.get(1).str_of();
            let named = ANSWER_NAMES.with(|a| a.borrow().iter().any(|x| *x == n));
            if named {
                let fname = CUR_FN.with(|f| f.borrow().clone());
                if FN_RAW_RET.with(|r| *r.borrow()) {
                    bail(&format!(
                        "cannot compile the return of '{}' from the function '{}': '{}' \
                         holds a detached COPY of a typed container - the answer of a \
                         function of the dynamic ABI - and '{}' answers the container \
                         itself (it is of the typed ABI), so its callers would take \
                         the copy for the container",
                        n, fname, n, fname));
                }
                // a copy the function changed, or whose source it
                // changed: the caller would not get what the program says
                let hit = KEPT.with(|k| {
                    let mut out = String::new();
                    for rec in k.borrow().iter() {
                        if !rec.module && rec.is_copy && rec.holder == n
                            && (rec.copy_changed || rec.source_changed) {
                            let noun = kept_noun(&rec.source);
                            let deed = if rec.copy_changed {
                                "that the function changed in place - the caller would \
                                 get the changed copy while the source stays as it was"
                            } else {
                                "that was taken before its source changed in place - \
                                 the caller would get the content of before"
                            };
                            out = format!(
                                "cannot compile the return of '{}' from the function \
                                 '{}': '{}' holds a detached COPY of the typed {} '{}' {}",
                                n, fname, n, noun, rec.source, deed);
                            break;
                        }
                    }
                    out
                });
                if !hit.is_empty() { bail(&hit); }
            }
        }
    }
}

/// does the expression hold a call whose answer is a detached copy a
/// statement of a shape this oracle does not follow binds somewhere?
/// (how it would name the call; "" for none. Nested statements are
/// statements of their own)
fn copy_answer_in(node: &Val, depth: usize) -> String {
    if depth > 12 { return String::new(); }
    if node.head() == "call" && call_copy_names(node).is_some() {
        return answer_text(node);
    }
    if let Val::List(v) = node {
        for c in v {
            let got = copy_answer_in(c, depth + 1);
            if !got.is_empty() { return got; }
        }
    }
    String::new()
}

/// a statement of a shape `answer_check` has no arm for: a copy a call
/// answered in it would be bound (an unpacking, an augmented assignment,
/// a match subject a capture binds) where nothing follows it
fn answer_shape_sweep(st: &Val) {
    let head = st.head();
    let value = match head {
        "tuple_assign" | "tuple_unpack" | "multi_assign" => st.get(2),
        "aug_assign" => st.get(3),
        "match" => st.get(1),
        "for" => st.get(2),
        _ => Val::Null,
    };
    if matches!(value, Val::Null) { return; }
    let got = copy_answer_in(&value, 0);
    if got.is_empty() { return; }
    bail(&format!(
        "cannot compile the {} statement: the answer of {} is a detached COPY of a \
         typed container, bound where this oracle does not follow the copy. Bind the \
         answer to a name first, or give the function a typed return annotation (a \
         function answering a typed container shares the container)",
        match head { "match" => "match", _ => "assignment" }, got));
}

/// the typed container KIND a NAME is registered as: its function-local
/// registration first, then the module's
fn bound_container_kind(name: &str) -> Option<ContKind> {
    if FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == name)) {
        return Some(ContKind::List(lst_elem_ty(name)));
    }
    if FN_D.with(|t| t.borrow().iter().any(|k| k == name)) {
        return Some(ContKind::Dict(dct_key_ty(name), dct_val_ty(name)));
    }
    if LST_SLOTS.with(|t| t.borrow().iter().any(|x| x == name)) {
        return Some(ContKind::List(lst_elem_ty(name)));
    }
    if DCT_SLOTS.with(|t| t.borrow().iter().any(|x| x == name)) {
        return Some(ContKind::Dict(dct_key_ty(name), dct_val_ty(name)));
    }
    None
}

/// is `v` a typed container (a value of the typed representation)?
fn is_typed_container(v: &Typed) -> bool {
    matches!(v, Typed::Inst(_))
}

// name resolution: function locals shadow module globals
fn is_local_f(n: &str) -> bool {
    FN_F.with(|f| f.borrow().iter().any(|x| x == n))
}
fn is_local_i(n: &str) -> bool {
    FN_I.with(|f| f.borrow().iter().any(|x| x == n))
}

fn is_dyn_class(c: &str) -> bool {
    DYN_CLASSES.with(|d| d.borrow().iter().any(|x| x == c))
}

fn class_cid(c: &str) -> i64 {
    CLASSES.with(|c2| c2.borrow().iter().position(|(k, _)| k == c)
        .map(|i| (i + 1) as i64).unwrap_or(0))
}

fn is_obj_annotation(t: &str) -> bool {
    matches!(t, "object" | "list" | "dict" | "tuple" | "set")
}

fn is_py(n: &str) -> bool {
    if IN_FN.with(|v| *v.borrow()) {
        let other = FN_L.with(|f| f.borrow().iter().any(|(k, _)| k == n))
            || FN_D.with(|f| f.borrow().iter().any(|k| k == n))
            || is_local_i(n) || is_local_f(n) || is_local_s(n) || is_local_b(n)
            || fn_ty_of(n).is_some();
        if other { return false; }
    }
    PY_SLOTS.with(|t| t.borrow().iter().any(|x| x == n))
}

fn is_local_b(n: &str) -> bool {
    FN_B.with(|t| t.borrow().iter().any(|x| x == n))
}

fn inst_stor(n: &str) -> Option<String> {
    FN_STOR.with(|t| t.borrow().iter().find(|(k, _)| k == n)
        .map(|(_, v)| v.clone()))
}

thread_local! {
    // tail globals in strict CREATION order: strings and module var
    // declarations interleave as they are first emitted (list.si find)
    static TAIL: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static STR_SLOTS: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static LST_SLOTS: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) }; // list-typed globals
    static DCT_SLOTS: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) }; // dict-typed globals
    static DCT_KEYS: RefCell<Vec<(String, String)>> = const { RefCell::new(Vec::new()) }; // dict key types
    static DCT_VALS: RefCell<Vec<(String, String)>> = const { RefCell::new(Vec::new()) }; // dict value types
}

fn tail_push(line: String) {
    TAIL.with(|t| t.borrow_mut().push(line));
}

// names already used for string globals this module (mirrors the
// Python side's `while name in self.module.globals` lookup; only
// `str.`-prefixed names ever land here, and no function/variable
// global can collide with that prefix)
thread_local! {
    static STR_NAMES: RefCell<std::collections::HashSet<String>> =
        RefCell::new(std::collections::HashSet::new());
}

const STR_HEX: &[u8; 16] = b"0123456789abcdef";

fn add_str(text: &str) -> String {
    // P6: content-addressed names replace the old `str_{counter}`
    // numbering (which mirrored Python's len(module.globals) and made
    // every name depend on global declaration order). The counter
    // parameter is retired - kept purely for signature stability;
    // callers still advance it but nothing consumes it any more.
    // P2 interning: a hit on the bare content name means an identical
    // constant already exists (in this module or embedded in the
    // runtime prefixes) - reuse it and emit no second definition.
    // The P6-era '~N' duplicate suffixes disappear entirely.
    let mut base = String::from("str.");
    for &b in text.as_bytes() {
        let c = b as char;
        if c.is_ascii_alphanumeric() || c == '.' {
            base.push(c);
        } else {
            base.push('_');
            base.push(STR_HEX[(b >> 4) as usize] as char);
            base.push(STR_HEX[(b & 15) as usize] as char);
        }
    }
    if STR_NAMES.with(|s| s.borrow().contains(&base)) {
        return base;
    }
    STR_NAMES.with(|s| s.borrow_mut().insert(base.clone()));
    let bytes = format!("{}\x00", text);
    tail_push(format!(
        "@\"{}\" = constant [{} x i8] c\"{}\"",
        base, bytes.len(), escape_bytes(bytes.as_bytes())));
    base
}


// ---------- float support ----------

// llvmlite's double hex: right-aligned to width 16 with SPACES
fn double_bits(v: f64) -> String {
    if v == 0.0 {
        return if v.is_sign_negative() {
            format!("{:>16}", "0x8000000000000000")
        } else {
            format!("{:>16}", "0x0")
        };
    }
    let bits = v.to_bits();
    format!("{:>16}", format!("0x{:x}", bits))
}

// ---------- block-list function builder ----------

struct FnB {
    blocks: Vec<(String, Vec<String>)>,
    cur: usize,
    anon: usize,
    reg_names: Vec<String>, // named (non-block) registrations, e.g. allocas
}

impl FnB {
    fn new(anon_start: usize) -> FnB {
        FnB { blocks: vec![("entry".into(), Vec::new())], cur: 0,
              anon: anon_start, reg_names: Vec::new() }
    }
    fn add_block(&mut self, label: &str) -> usize {
        self.blocks.push((label.to_string(), Vec::new()));
        self.blocks.len() - 1
    }
    fn pos(&mut self, i: usize) { self.cur = i; }
    // llvmlite duplicate-name rule across the function's shared
    // namespace: same-base blocks AND named values get .1, .2, ...
    fn uniq_label(&mut self, base: &str) -> String {
        let same = |l: &str| l == base || l.starts_with(&format!("{}.", base));
        let n = self.blocks.iter().filter(|(l, _)| same(l)).count()
            + self.reg_names.iter().filter(|l| same(l)).count();
        if n == 0 { base.to_string() } else { format!("{}.{}", base, n) }
    }
    fn line(&mut self, l: String) { self.blocks[self.cur].1.push(l); }
    fn nx(&mut self) -> String {
        self.anon += 1;
        if std::env::var("P9_SLOT_TRACE").is_ok() {
            eprintln!("SLOT nx {} anon={}", self.cur_tag(), self.anon);
        }
        format!(".{}", self.anon)
    }
    fn silent(&mut self) {
        self.anon += 1;
        if std::env::var("P9_SLOT_TRACE").is_ok() {
            eprintln!("SLOT silent {} anon={}", self.cur_tag(), self.anon);
        }
    }
    // both list bounds, `0 <= idx < len` (the py twin's _index_in_range):
    // idx is already adjusted for negatives, so one below -len arrives
    // negative here and must fail. Returns the `and` register.
    fn index_in_range(&mut self, idx: &str, len: &str) -> String {
        let ge = self.nx();
        self.line(format!("  %\"{}\" = icmp sge i64 {}, 0", ge, idx));
        let lt = self.nx();
        self.line(format!("  %\"{}\" = icmp slt i64 {}, {}", lt, idx, len));
        let both = self.nx();
        self.line(format!("  %\"{}\" = and i1 %\"{}\", %\"{}\"", both, ge, lt));
        format!("%\"{}\"", both)
    }
    fn cur_tag(&self) -> String {
        let f = CUR_FN.with(|f| f.borrow().clone());
        format!("{}#{}", f, self.anon)
    }
    fn panic_defs(&self) -> usize {
        self.blocks.iter().filter(|(l, _)| l.starts_with("panic_bad")).count()
    }
    // zero-division check: cbr in CURRENT block, creates the panic
    // pair, positions into panic_ok. Returns nothing (caller is in ok).
    fn zero_check(&mut self, divisor: &str) {
        let zc = self.nx();
        self.line(format!("  %\"{}\" = icmp eq i64 {}, 0", zc, divisor));
        self.silent(); // cbr
        let suffix = self.panic_suffix();
        self.line(format!(
            "  br i1 %\"{}\", label %\"panic_bad{}\", label %\"panic_ok{}\"", zc, suffix, suffix));
        let bad = self.add_block(&format!("panic_bad{}", suffix));
        self.emit_panic_body(bad, "ZeroDivisionError: division by zero");
        let ok = self.add_block(&format!("panic_ok{}", suffix));
        self.pos(ok);
    }
    // overflow check on the extracted i1: same shape, custom message
    fn overflow_check(&mut self, flag: &str, msg: &str) {
        self.silent(); // cbr
        let suffix = self.panic_suffix();
        self.line(format!(
            "  br i1 {}, label %\"panic_bad{}\", label %\"panic_ok{}\"", flag, suffix, suffix));
        let bad = self.add_block(&format!("panic_bad{}", suffix));
        self.emit_panic_body(bad, msg);
        let ok = self.add_block(&format!("panic_ok{}", suffix));
        self.pos(ok);
    }
    fn panic_suffix(&self) -> String {
        let n = self.panic_defs();
        if n == 0 { String::new() } else { format!(".{}", n) }
    }
    // the unpack length check: CPython's words, with both counts -
    // the same block layout as overflow_check, the runtime doing the
    // formatting (silu_unpack_mismatch)
    fn unpack_check(&mut self, flag: &str, expected: &str, actual: &str) {
        self.silent(); // cbr
        let suffix = self.panic_suffix();
        self.line(format!(
            "  br i1 {}, label %\"panic_bad{}\", label %\"panic_ok{}\"", flag, suffix, suffix));
        let bad = self.add_block(&format!("panic_bad{}", suffix));
        self.silent(); // void call
        self.blocks[bad].1.push(format!(
            "  call void @\"silu_unpack_mismatch\"(i64 {}, i64 {})", expected, actual));
        self.silent(); // unreachable
        self.blocks[bad].1.push("  unreachable".into());
        let ok = self.add_block(&format!("panic_ok{}", suffix));
        self.pos(ok);
    }

    fn emit_panic_body(&mut self, bad: usize, msg: &str) {
        let name = add_str(msg);
        let g = self.nx();
        let len = msg.len() + 1;
        self.blocks[bad].1.push(format!(
            "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
            g, len, len, name));
        self.silent(); // void call
        self.blocks[bad].1.push(format!("  call void @\"silu_panic\"(i8* %\"{}\")", g));
        self.silent(); // unreachable
        self.blocks[bad].1.push("  unreachable".into());
    }
    // checked add/sub: returns the value ref
    fn checked_addsub(&mut self, lhs: &str, rhs: &str, which: &str) -> String {
        let (intrinsic, msg) = if which == "+" {
            ("llvm.sadd.with.overflow.i64", "OverflowError: integer overflow in add")
        } else {
            ("llvm.ssub.with.overflow.i64", "OverflowError: integer overflow in sub")
        };
        let c = self.nx();
        self.line(format!(
            "  %\"{}\" = call {{i64, i1}} @\"{}\"(i64 {}, i64 {})", c, intrinsic, lhs, rhs));
        let v0 = self.nx();
        self.line(format!("  %\"{}\" = extractvalue {{i64, i1}} %\"{}\", 0", v0, c));
        let v1 = self.nx();
        self.line(format!("  %\"{}\" = extractvalue {{i64, i1}} %\"{}\", 1", v1, c));
        self.overflow_check(&format!("%\"{}\"", v1), msg);
        format!("%\"{}\"", v0)
    }
    fn checked_mul(&mut self, lhs: &str, rhs: &str) -> String {
        let c = self.nx();
        self.line(format!(
            "  %\"{}\" = call {{i64, i1}} @\"llvm.smul.with.overflow.i64\"(i64 {}, i64 {})",
            c, lhs, rhs));
        let v0 = self.nx();
        self.line(format!("  %\"{}\" = extractvalue {{i64, i1}} %\"{}\", 0", v0, c));
        let v1 = self.nx();
        self.line(format!("  %\"{}\" = extractvalue {{i64, i1}} %\"{}\", 1", v1, c));
        self.overflow_check(&format!("%\"{}\"", v1),
            "OverflowError: integer overflow in mul");
        format!("%\"{}\"", v0)
    }

    // mirror of the Python _float_to_int_checked: fptosi is POISON for
    // NaN, infinity and out-of-range operands (int(1e30) printed
    // whatever was in the register). NaN first, then the i64 range.
    fn float_to_int_checks(&mut self, v: &str) {
        let same = self.nx();
        self.line(format!("  %\"{}\" = fcmp oeq double {}, {}", same, v, v));
        let is_nan = self.nx();
        self.line(format!("  %\"{}\" = xor i1 %\"{}\", -1", is_nan, same));
        self.overflow_check(&format!("%\"{}\"", is_nan),
            "ValueError: cannot convert float NaN to integer");
        let lo = self.nx();
        self.line(format!(
            "  %\"{}\" = fcmp oge double {}, 0xc3e0000000000000", lo, v));
        let hi = self.nx();
        self.line(format!(
            "  %\"{}\" = fcmp olt double {}, 0x43e0000000000000", hi, v));
        let both = self.nx();
        self.line(format!("  %\"{}\" = and i1 %\"{}\", %\"{}\"", both, lo, hi));
        let outside = self.nx();
        self.line(format!("  %\"{}\" = xor i1 %\"{}\", -1", outside, both));
        self.overflow_check(&format!("%\"{}\"", outside),
            "OverflowError: cannot convert float to int (out of i64 range)");
    }

    // float zero check: fcmp oeq against +0.0 (llvmlite pads hex)
    fn fzero_check(&mut self, divisor: &str) {
        let zc = self.nx();
        let zero_padded = format!("{:>16}", "0x0");
        self.line(format!("  %\"{}\" = fcmp oeq double {}, {}",
                          zc, divisor, zero_padded));
        self.silent();
        let suffix = self.panic_suffix();
        self.line(format!(
            "  br i1 %\"{}\", label %\"panic_bad{}\", label %\"panic_ok{}\"",
            zc, suffix, suffix));
        let bad = self.add_block(&format!("panic_bad{}", suffix));
        self.emit_panic_body(bad, "ZeroDivisionError: division by zero");
        let ok = self.add_block(&format!("panic_ok{}", suffix));
        self.pos(ok);
    }

    // Python %: srem + sign fixup. Divisor as bare text (const or %ref).
    // INT64_MIN % -1 is 0 in Python, but executing the srem is undefined;
    // the remainder by -1 is 0 for every left operand, and so is the
    // remainder by 1 - -1 never reaches the srem (a select AFTER it
    // would leave the srem executing; the Python twin's _py_mod_inline).
    fn py_mod(&mut self, a: &str, b: &str) -> String {
        self.zero_check(b);
        let m1 = self.nx();
        self.line(format!("  %\"{}\" = icmp eq i64 {}, -1", m1, b));
        let safe = self.nx();
        self.line(format!("  %\"{}\" = select  i1 %\"{}\", i64 1, i64 {}",
                          safe, m1, b));
        let r = self.nx();
        self.line(format!("  %\"{}\" = srem i64 {}, %\"{}\"", r, a, safe));
        self.sign_fixup(&format!("%\"{}\"", r), b, b)
    }
    // Python //: sdiv + remainder-sign adjustment (-1). INT64_MIN // -1
    // is 2**63: outside i64, a loud overflow (the bare sdiv is POISON).
    fn py_floordiv(&mut self, a: &str, b: &str) -> String {
        self.zero_check(b);
        let m1 = self.nx();
        self.line(format!("  %\"{}\" = icmp eq i64 {}, -1", m1, b));
        let m2 = self.nx();
        self.line(format!(
            "  %\"{}\" = icmp eq i64 {}, -9223372036854775808", m2, a));
        let ovf = self.nx();
        self.line(format!("  %\"{}\" = and i1 %\"{}\", %\"{}\"", ovf, m1, m2));
        self.overflow_check(&format!("%\"{}\"", ovf),
            "OverflowError: integer overflow in floordiv");
        let q = self.nx();
        self.line(format!("  %\"{}\" = sdiv i64 {}, {}", q, a, b));
        let r = self.nx();
        self.line(format!("  %\"{}\" = srem i64 {}, {}", r, a, b));
        // select adjust (shared shape with py_mod, no internal add)
        let n1 = self.nx();
        self.line(format!("  %\"{}\" = icmp ne i64 %\"{}\", 0", n1, r));
        let n2 = self.nx();
        self.line(format!("  %\"{}\" = icmp slt i64 %\"{}\", 0", n2, r));
        let n3 = self.nx();
        self.line(format!("  %\"{}\" = icmp slt i64 {}, 0", n3, b));
        let n4 = self.nx();
        self.line(format!("  %\"{}\" = xor i1 %\"{}\", %\"{}\"", n4, n2, n3));
        let n5 = self.nx();
        self.line(format!("  %\"{}\" = and i1 %\"{}\", %\"{}\"", n5, n1, n4));
        let n6 = self.nx();
        self.line(format!("  %\"{}\" = select  i1 %\"{}\", i64 -1, i64 0", n6, n5));
        let n7 = self.nx();
        self.line(format!("  %\"{}\" = add i64 %\"{}\", %\"{}\"", n7, q, n6));
        format!("%\"{}\"", n7)
    }
    // r != 0 && sign(r) != sign(b) ? adjust : 0 ; returns r+adjust ref
    fn sign_fixup(&mut self, r: &str, b: &str, adjust: &str) -> String {
        let n1 = self.nx();
        self.line(format!("  %\"{}\" = icmp ne i64 {}, 0", n1, r));
        let n2 = self.nx();
        self.line(format!("  %\"{}\" = icmp slt i64 {}, 0", n2, r));
        let n3 = self.nx();
        self.line(format!("  %\"{}\" = icmp slt i64 {}, 0", n3, b));
        let n4 = self.nx();
        self.line(format!("  %\"{}\" = xor i1 %\"{}\", %\"{}\"", n4, n2, n3));
        let n5 = self.nx();
        self.line(format!("  %\"{}\" = and i1 %\"{}\", %\"{}\"", n5, n1, n4));
        let n6 = self.nx();
        self.line(format!("  %\"{}\" = select  i1 %\"{}\", i64 {}, i64 0", n6, n5, adjust));
        let n7 = self.nx();
        self.line(format!("  %\"{}\" = add i64 {}, %\"{}\"", n7, r, n6));
        format!("%\"{}\"", n7)
    }
    // inline element access shared by the read, the write and the
    // read-modify-write: length, items, Python negative-index
    // normalisation, BOTH bounds. objref/idx are ready refs; the cursor
    // continues in `{tag}_ok`. Returns (items as i64*, effective index).
    // Every access creates its own IndexError string.
    fn list_slot(&mut self, objref: &str, idx: &str, tag: &str,
                 msg: &str) -> (String, String) {
        let bc = self.nx();
        self.line(format!(
            "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*}}*", bc, objref));
        let gl = self.nx();
        self.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*}}, {{i64, i64, i8*}}* %\"{}\", i32 0, i32 0",
            gl, bc));
        let len = self.nx();
        self.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", len, gl));
        let gd = self.nx();
        self.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*}}, {{i64, i64, i8*}}* %\"{}\", i32 0, i32 2",
            gd, bc));
        let data = self.nx();
        self.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", data, gd));
        let neg = self.nx();
        self.line(format!("  %\"{}\" = icmp slt i64 {}, 0", neg, idx));
        let sum = self.nx();
        self.line(format!("  %\"{}\" = add i64 {}, %\"{}\"", sum, idx, len));
        let sel = self.nx();
        self.line(format!(
            "  %\"{}\" = select  i1 %\"{}\", i64 %\"{}\", i64 {}",
            sel, neg, sum, idx));
        let inr = self.index_in_range(
            &format!("%\"{}\"", sel), &format!("%\"{}\"", len));
        let ok_lbl = self.uniq_label(&format!("{}_ok", tag));
        let err_lbl = self.uniq_label(&format!("{}_err", tag));
        self.silent();
        self.line(format!(
            "  br i1 {}, label %\"{}\", label %\"{}\"", inr, ok_lbl, err_lbl));
        let ob = self.add_block(&ok_lbl);
        self.pos(ob);
        let eb = self.add_block(&err_lbl);
        self.emit_panic_body(eb, msg);
        let dbc = self.nx();
        self.line(format!(
            "  %\"{}\" = bitcast i8* %\"{}\" to i64*", dbc, data));
        (format!("%\"{}\"", dbc), format!("%\"{}\"", sel))
    }

    // list element READ: the shared checked slot, then the load. Returns
    // the loaded i64 ref.
    fn list_get(&mut self, objref: &str, idx: &str,
                elem: &str) -> String {
        let (dbc, sel) = self.list_slot(objref, idx, "get",
            "IndexError: list index out of range");
        let gep = self.nx();
        self.line(format!(
            "  %\"{}\" = getelementptr i64, i64* {}, i64 {}", gep, dbc, sel));
        let ld = self.nx();
        self.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", ld, gep));
        if elem == "float" {
            let fb = self.nx();
            self.line(format!(
                "  %\"{}\" = bitcast i64 %\"{}\" to double", fb, ld));
            return format!("%\"{}\"", fb);
        }
        format!("%\"{}\"", ld)
    }

    // complete a paused view conversion: extract x2 + str_view stores
    // + unused bitcast (jsonparse compare interleave, second half)
    fn finish_view_split(&mut self, pair: &str) -> String {
        let ev1 = self.nx();
        self.line(format!(
            "  %\"{}\" = extractvalue {{i8*, i64}} {}, 0", ev1, pair));
        let ev2 = self.nx();
        self.line(format!(
            "  %\"{}\" = extractvalue {{i8*, i64}} {}, 1", ev2, pair));
        let vn = entry_alloca(self, "str_view", "view");
        for fld in [0u32, 1, 3] {
            let g = self.nx();
            self.line(format!(
                "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 {}",
                g, vn, fld));
            self.silent();
            self.line(format!(
                "  store i64 %\"{}\", i64* %\"{}\"", ev2, g));
        }
        let g2 = self.nx();
        self.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
            g2, vn));
        self.silent();
        self.line(format!(
            "  store i8* %\"{}\", i8** %\"{}\"", ev1, g2));
        let vbc = self.nx();
        self.line(format!(
            "  %\"{}\" = bitcast {{i64, i64, i8*, i64}}* %\"{}\" to i8*",
            vbc, vn));
        format!("%\"{}\"", vbc)
    }

    // list element WRITE: the shared checked slot, then the store.
    // objref/keyref/valref are ready (caller ordered: obj, key, value).
    fn list_set(&mut self, objref: &str, key: &str, val: &str,
                elem: &str) {
        let (dbc, sel) = self.list_slot(objref, key, "set",
            "IndexError: list assignment index out of range");
        // float values bitcast BEFORE the gep (nbody set_ok evidence)
        let vref = if elem == "float" {
            let fb = self.nx();
            self.line(format!(
                "  %\"{}\" = bitcast double {} to i64", fb, val));
            format!("%\"{}\"", fb)
        } else { val.to_string() };
        let gep = self.nx();
        self.line(format!(
            "  %\"{}\" = getelementptr i64, i64* {}, i64 {}", gep, dbc, sel));
        self.silent();
        self.line(format!("  store i64 {}, i64* %\"{}\"", vref, gep));
    }

    // str char index s[i]: cv machinery (bounds pair + ascii/walk + phi
    // + utf8 width selects + rawstr_char1) -> 1-char str (calc blueprint 5)
    fn str_char_at(&mut self, objref: &str, idx: &str) -> String {
        let v = COMPARE_VIEW.with(|c| *c.borrow());
        self.str_char_at_mode(objref, idx, v)
    }
    // view=true: compare-context char reads store the pair into a hoisted
    // str_view (dead chain) instead of calling rawstr_char1 (jsonparse)
    fn str_char_at_mode(&mut self, objref: &str, idx: &str,
                        view: bool) -> String {
        let bc = self.nx();
        self.line(format!(
            "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*",
            bc, objref));
        let g3 = self.nx();
        self.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 3",
            g3, bc));
        let len = self.nx();
        self.line(format!(
            "  %\"{}\" = load i64, i64* %\"{}\"", len, g3));
        let g0 = self.nx();
        self.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 0",
            g0, bc));
        let cap = self.nx();
        self.line(format!(
            "  %\"{}\" = load i64, i64* %\"{}\"", cap, g0));
        let g2 = self.nx();
        self.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
            g2, bc));
        let chars = self.nx();
        self.line(format!(
            "  %\"{}\" = load i8*, i8** %\"{}\"", chars, g2));
        let neg = self.nx();
        self.line(format!(
            "  %\"{}\" = icmp slt i64 {}, 0", neg, idx));
        let sum = self.nx();
        self.line(format!(
            "  %\"{}\" = add i64 {}, %\"{}\"", sum, idx, len));
        let adj = self.nx();
        self.line(format!(
            "  %\"{}\" = select  i1 %\"{}\", i64 %\"{}\", i64 {}",
            adj, neg, sum, idx));
        let ge = self.nx();
        self.line(format!(
            "  %\"{}\" = icmp sge i64 %\"{}\", 0", ge, adj));
        let lt = self.nx();
        self.line(format!(
            "  %\"{}\" = icmp slt i64 %\"{}\", %\"{}\"", lt, adj, len));
        let both = self.nx();
        self.line(format!(
            "  %\"{}\" = and i1 %\"{}\", %\"{}\"", both, ge, lt));
        let ok_lbl = self.uniq_label("cv_ok");
        let err_lbl = self.uniq_label("cv_err");
        self.silent();
        self.line(format!(
            "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
            both, ok_lbl, err_lbl));
        let ob = self.add_block(&ok_lbl);
        self.pos(ob);
        let eb = self.add_block(&err_lbl);
        // cv_err SHARES its panic string across all char-index sites
        let cached = CV_ERR_NAME.with(|c| c.borrow().clone());
        let name = match cached {
            Some(n) => n,
            None => {
                let n = add_str("IndexError: string index out of range");
                CV_ERR_NAME.with(|c| *c.borrow_mut() = Some(n.clone()));
                n
            }
        };
        let g = self.nx();
        self.blocks[eb].1.push(format!(
            "  %\"{}\" = getelementptr [38 x i8], [38 x i8]* @\"{}\", i32 0, i32 0",
            g, name));
        self.silent();
        self.blocks[eb].1.push(format!(
            "  call void @\"silu_panic\"(i8* %\"{}\")", g));
        self.silent();
        self.blocks[eb].1.push("  unreachable".into());
        // in cv_ok: ascii? check
        let eqc = self.nx();
        self.line(format!(
            "  %\"{}\" = icmp eq i64 %\"{}\", %\"{}\"", eqc, cap, len));
        let a_lbl = self.uniq_label("cv_ascii");
        let w_lbl = self.uniq_label("cv_walk");
        self.silent();
        self.line(format!(
            "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
            eqc, a_lbl, w_lbl));
        let ab = self.add_block(&a_lbl);
        let wb = self.add_block(&w_lbl);
        let j_lbl = self.uniq_label("cv_join");
        self.pos(ab);
        self.silent();
        self.line(format!("  br label %\"{}\"", j_lbl));
        self.pos(wb);
        let off = self.nx();
        // 1.18.1: the walk goes through the cp-offset side cache
        // (rawstr_cp_off_at takes the STRUCT pointer, not the data)
        self.line(format!(
            "  %\"{}\" = call i64 @\"rawstr_cp_off_at\"(i8* {}, i64 %\"{}\")",
            off, objref, adj));
        self.silent();
        self.line(format!("  br label %\"{}\"", j_lbl));
        let jb = self.add_block(&j_lbl);
        self.pos(jb);
        let ph = self.nx();
        self.line(format!(
            "  %\"{}\" = phi  i64 [%\"{}\", %\"{}\"], [%\"{}\", %\"{}\"]",
            ph, adj, a_lbl, off, w_lbl));
        let cp = self.nx();
        self.line(format!(
            "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 %\"{}\"", cp, chars, ph));
        let ld = self.nx();
        self.line(format!(
            "  %\"{}\" = load i8, i8* %\"{}\"", ld, cp));
        let a1 = self.nx();
        self.line(format!(
            "  %\"{}\" = and i8 %\"{}\", 224", a1, ld));
        let c1 = self.nx();
        self.line(format!(
            "  %\"{}\" = icmp eq i8 %\"{}\", 192", c1, a1));
        let a2 = self.nx();
        self.line(format!(
            "  %\"{}\" = and i8 %\"{}\", 240", a2, ld));
        let c2 = self.nx();
        self.line(format!(
            "  %\"{}\" = icmp eq i8 %\"{}\", 224", c2, a2));
        let a3 = self.nx();
        self.line(format!(
            "  %\"{}\" = and i8 %\"{}\", 248", a3, ld));
        let c3 = self.nx();
        self.line(format!(
            "  %\"{}\" = icmp eq i8 %\"{}\", 240", c3, a3));
        let s1 = self.nx();
        self.line(format!(
            "  %\"{}\" = select  i1 %\"{}\", i64 4, i64 1", s1, c3));
        let s2 = self.nx();
        self.line(format!(
            "  %\"{}\" = select  i1 %\"{}\", i64 3, i64 %\"{}\"", s2, c2, s1));
        let s3 = self.nx();
        self.line(format!(
            "  %\"{}\" = select  i1 %\"{}\", i64 2, i64 %\"{}\"", s3, c1, s2));
        let s4 = self.nx();
        self.line(format!(
            "  %\"{}\" = select  i1 %\"{}\", i64 1, i64 %\"{}\"", s4, eqc, s3));
        let gp = self.nx();
        self.line(format!(
            "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 %\"{}\"", gp, chars, ph));
        let iv1 = self.nx();
        self.line(format!(
            "  %\"{}\" = insertvalue {{i8*, i64}} undef, i8* %\"{}\", 0", iv1, gp));
        let iv2 = self.nx();
        self.line(format!(
            "  %\"{}\" = insertvalue {{i8*, i64}} %\"{}\", i64 %\"{}\", 1", iv2, iv1, s4));
        // interleaved order: the rhs const's gep+create_str sits
        // BETWEEN insertvalue and extractvalue (jsonparse .100-.103).
        // Pause right after the pair when a pending marker is requested.
        if view && PENDING_PAIR.with(|c| c.borrow().is_some()) {
            PENDING_PAIR.with(|c| *c.borrow_mut() =
                Some(format!("%\"{}\"", iv2)));
            return format!("%\"{}\"", iv2);
        }
        let ev1 = self.nx();
        self.line(format!(
            "  %\"{}\" = extractvalue {{i8*, i64}} %\"{}\", 0", ev1, iv2));
        let ev2 = self.nx();
        self.line(format!(
            "  %\"{}\" = extractvalue {{i8*, i64}} %\"{}\", 1", ev2, iv2));
        if view {
            // dead chain: pair -> str_view field stores (+ unused bitcast)
            let vn = entry_alloca(self, "str_view", "view");
            for fld in [0u32, 1, 3] {
                let g = self.nx();
                self.line(format!(
                    "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 {}",
                    g, vn, fld));
                self.silent();
                self.line(format!(
                    "  store i64 %\"{}\", i64* %\"{}\"", ev2, g));
            }
            let g2 = self.nx();
            self.line(format!(
                "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
                g2, vn));
            self.silent();
            self.line(format!(
                "  store i8* %\"{}\", i8** %\"{}\"", ev1, g2));
            let vbc = self.nx();
            self.line(format!(
                "  %\"{}\" = bitcast {{i64, i64, i8*, i64}}* %\"{}\" to i8*",
                vbc, vn));
            return format!("%\"{}\"", vbc);
        }
        let ch = self.nx();
        self.line(format!(
            "  %\"{}\" = call i8* @\"rawstr_char1\"(i8* %\"{}\", i64 %\"{}\")",
            ch, ev1, ev2));
        TEMP_STRS.with(|t| t.borrow_mut().push(format!("%\"{}\"", ch)));
        format!("%\"{}\"", ch)
    }

    // i64 value expression in the CURRENT block against a variable slot
    // kind (global @"x" or local %"x"); full arith via eval_expr
    fn expr_i64(&mut self, e: &Val, slot_ref: &dyn Fn(&str) -> String) -> String {
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_expr(self, e, slot_ref, slot_ref, &fs);
        match v {
            Typed::I64(r) => r,
            _ => bail("expr_i64 type"),
        }
    }
    fn line_store(&mut self, n: i64) {
        self.silent();
        self.line(format!("  store i64 {}, i64* @\"__silu_line\"", n));
    }
    fn render(&self, header: &str) -> String {
        let mut out = String::new();
        out.push_str(header);
        out.push_str("{\n");
        for (label, lines) in &self.blocks {
            out.push_str(label);
            out.push_str(":\n");
            for l in lines {
                out.push_str(l);
                out.push('\n');
            }
        }
        out.push_str("}\n\n");
        out
    }
}

fn global_slot(n: &str) -> String { format!("@\"{}\"", n) }

// ---------- statement converters ----------

// aug_assign: name targets (int checked / float unchecked) and
// subscript targets (typed lists go through the checked inline slot)
fn conv_aug_assign(b: &mut FnB, st: &Val,
                   slot_ref: &dyn Fn(&str) -> String) {
    let op = st.get(2).str_of();
    let rhs_e = st.get(3);

    if st.get(1).head() == "attribute" {
        // self.pos op= v: field read, checked op, reload + store in ok
        let base = st.get(1).get(1);
        let fld = st.get(1).get(2).str_of();
        if base.head() != "name" { bail("attr aug base"); }
        let bn = base.get(1).str_of();
        let cls = fn_ty_of(&bn)
            .unwrap_or_else(|| bail("attr aug type"));
        let fields = class_fields(&cls)
            .unwrap_or_else(|| bail("class fields"));
        let (off, fty) = fields.iter().position(|(f, _)| f == &fld)
            .map(|i| ((i * 8) as i64, fields[i].1.clone()))
            .unwrap_or_else(|| bail("field"));
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        // CPython reads the target first (the object, the current
        // value), evaluates the right-hand side after it, and stores
        // last - on every target kind below
        let lv = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", lv, bn));
        let gp = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 {}", gp, lv, off));
        let bc = b.nx();
        let lty = if fty == "float" { "double" } else { "i64" };
        let cast_ty = if fty == "float" { "double*" } else { "i64*" };
        b.line(format!(
            "  %\"{}\" = bitcast i8* %\"{}\" to {}", bc, gp, cast_ty));
        let ld = b.nx();
        b.line(format!(
            "  %\"{}\" = load {}, {}* %\"{}\"", ld, lty, lty, bc));
        let rhs = eval_expr(b, &rhs_e, slot_ref, slot_ref, &fs);
        if fty == "float" {
            let r = to_f64(b, rhs);
            let instr = match op.as_str() {
                "+=" => "fadd", "-=" => "fsub", "*=" => "fmul",
                _ => bail("attr aug float op"),
            };
            let res = b.nx();
            b.line(format!(
                "  %\"{}\" = {} double %\"{}\", {}", res, instr, ld, r));
            b.silent();
            b.line(format!(
                "  store double %\"{}\", double* %\"{}\"", res, bc));
        } else {
            let Typed::I64(r) = rhs else { bail("attr aug rhs") };
            let which = match op.as_str() {
                "+=" => "+", "-=" => "-", _ => bail("attr aug op"),
            };
            let res = b.checked_raw(&format!("%\"{}\"", ld), &r, which);
            // panic_ok continuation: reload self + gep + bitcast + store
            let lv2 = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"",
                lv2, bn));
            let gp2 = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 {}",
                gp2, lv2, off));
            let bc2 = b.nx();
            b.line(format!(
                "  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc2, gp2));
            b.silent();
            b.line(format!(
                "  store i64 {}, i64* %\"{}\"", res, bc2));
        }
        return;
    }
    if st.get(1).head() == "subscript" {
        // l[k] op= v: obj, key, the current value (checked), THEN the
        // right-hand side, the op, the store - CPython's order
        let base = st.get(1).get(1);
        if base.head() != "name" { bail("aug subscript base"); }
        let n = base.get(1).str_of();
        if is_py(&n) {
            check_comp_dead(&n);
            // a boxed container (the py twin's generic arm): obj, key,
            // the current value, the rhs, the op, the set. The typed
            // arms below read a raw {len, cap, items} header - through
            // a {tag, data} box that is a wild pointer (SIGSEGV on
            // `xs = [10, 20]; xs[k()] += v()`)
            let key_node = st.get(1).get(2);
            let seq_recv = is_py_seq(&n);
            if seq_recv { check_seq_key_ast(&key_node, "sequence"); }
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let ov = eval_expr(b, &base, slot_ref, slot_ref, &fs);
            let obj = to_pyobj(b, ov);
            let kv = eval_expr(b, &key_node, slot_ref, slot_ref, &fs);
            refuse_instance_operand(&key_node, "dynamic subscript key");
            if seq_recv { check_seq_key_typed(&kv, "sequence"); }
            let key = to_pyobj(b, kv);
            let cur = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_subscript\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
                cur, obj, key));
            refuse_none_operand(&rhs_e, "an augmented assignment");
            let rv = eval_expr(b, &rhs_e, slot_ref, slot_ref, &fs);
            let rhs = to_pyobj(b, rv);
            let opfn = match op.as_str() {
                "+=" => "pyobj_add", "-=" => "pyobj_sub",
                "*=" => "pyobj_mul", _ => bail("aug pyobj op"),
            };
            let res = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"{}\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {})",
                res, opfn, cur, rhs));
            b.silent();
            b.line(format!(
                "  call void @\"pyobj_subscript_set\"({{i32, i8*}}* {}, {{i32, i8*}}* {}, {{i32, i8*}}* %\"{}\")",
                obj, key, res));
            return;
        }
        if DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n)) {
            // d[k] op= v on a raw dict: obj/key (key converted ONCE),
            // get (KeyError on miss - before the rhs runs), rhs, checked
            // op, set; the checked
            // view materializes for the get and again for the set. str
            // values concat (rhs coerced per domain, temp freed after the
            // concat) and the copy stores as a POINTER; int values ride
            // the checked overflow machinery and store as i64 bits
            // (u5/u6/u18-u21 probes)
            let val_ty = dct_val_ty(&n);
            let key_str = dct_key_ty(&n) == "str";
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let l = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** {}", l, dct_slot(&n)));
            let kv = dict_key_convert(b, &st.get(1).get(2), key_str,
                false, slot_ref, slot_ref, &fs);
            // a None key is CPython's KeyError (d[n] += 1 with n = None
            // trapped on the null box)
            none_key_guard(b, &kv, "KeyError: None");
            let karg1 = dict_key_view(b, &kv, key_str);
            let g = b.nx();
            if key_str {
                b.line(format!(
                    "  %\"{}\" = call i64 @\"rawdict_str_get\"(i8* %\"{}\", i8* {})",
                    g, l, karg1));
            } else {
                b.line(format!(
                    "  %\"{}\" = call i64 @\"rawdict_get\"(i8* %\"{}\", i64 {})",
                    g, l, karg1));
            }
            // the rhs is evaluated once the current value is in hand:
            // str and float values are converted (inttoptr / bitcast)
            // first, an int value is the get's bits themselves
            let stored: String;
            if val_ty == "str" {
                if op.as_str() == "+=" {
                // the get returns i64 slot bits - inttoptr before the
                // concat (llvmlite's verifier rejects the
                // bits-as-pointer call; clang's leniency hid it)
                let cur = b.nx();
                b.line(format!(
                    "  %\"{}\" = inttoptr i64 %\"{}\" to i8*", cur, g));
                let rhs_tv = eval_expr(b, &rhs_e, slot_ref, slot_ref, &fs);
                let rr: String;
                let temp: Option<String>;
                match &rhs_tv {
                    Typed::Str(r) => {
                        rr = r.clone();
                        temp = None;
                    }
                    Typed::PStr(r) | Typed::Pyo(r) => {
                        let t = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* {})",
                            t, r));
                        rr = format!("%\"{}\"", t);
                        temp = Some(format!("%\"{}\"", t));
                    }
                    _ => bail("dict aug str rhs"),
                }
                let cc = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawstr_concat\"(i8* %\"{}\", i8* {})",
                    cc, cur, rr));
                if let Some(t) = &temp {
                    b.silent();
                    b.line(format!(
                        "  call void @\"rawstr_free\"(i8* {})", t));
                }
                let cp = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* %\"{}\")", cp, cc));
                // the set takes i64 slot bits - ptrtoint the buffer
                // (plain-store convention)
                let pi = b.nx();
                b.line(format!(
                    "  %\"{}\" = ptrtoint i8* %\"{}\" to i64", pi, cp));
                stored = format!("%\"{}\"", pi);
                } else if op.as_str() == "-=" {
                    // py emits bytes ONLY for the pyobj-domain rhs (a
                    // const str): box the current value and call
                    // pyobj_sub - a runtime TypeError for str-str (u21);
                    // a raw-domain rhs bails in the py twin ("cannot
                    // coerce rawstr to i64", u32) and str *= int bails
                    // too (u31) - bail likewise
                    let cur = b.nx();
                    b.line(format!(
                        "  %\"{}\" = inttoptr i64 %\"{}\" to i8*", cur, g));
                    let rhs_tv = eval_expr(b, &rhs_e, slot_ref, slot_ref, &fs);
                    let robj = match &rhs_tv {
                        Typed::PStr(r) | Typed::Pyo(r) => r.clone(),
                        _ => bail("dict aug str op"),
                    };
                    let cb = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call {{i32, i8*}}* @\"rawstr_to_pystr\"(i8* %\"{}\")",
                        cb, cur));
                    let sub = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_sub\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {})",
                        sub, cb, robj));
                    let rr = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* %\"{}\")",
                        rr, sub));
                    let pi = b.nx();
                    b.line(format!(
                        "  %\"{}\" = ptrtoint i8* %\"{}\" to i64", pi, rr));
                    stored = format!("%\"{}\"", pi);
                } else {
                    bail("dict aug str op");
                }
            } else if val_ty == "float" {
                // get bits -> bitcast current to double -> fop (no
                // overflow checks on the float plane) -> bitcast store
                // (v3/v6 probes)
                let cur = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast i64 %\"{}\" to double", cur, g));
                let rhs_tv = eval_expr(b, &rhs_e, slot_ref, slot_ref, &fs);
                let Typed::F64(r) = &rhs_tv else { bail("dict aug float rhs") };
                let instr = match op.as_str() {
                    "+=" => "fadd", "-=" => "fsub", "*=" => "fmul",
                    _ => bail("dict aug float op"),
                };
                let res = b.nx();
                b.line(format!(
                    "  %\"{}\" = {} double %\"{}\", {}", res, instr, cur, r));
                let ib = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast double %\"{}\" to i64", ib, res));
                stored = format!("%\"{}\"", ib);
            } else {
                let rhs_tv = eval_expr(b, &rhs_e, slot_ref, slot_ref, &fs);
                let Typed::I64(r) = &rhs_tv else { bail("dict aug int rhs") };
                let which = match op.as_str() {
                    "+=" => "+", "-=" => "-", "*=" => "*",
                    _ => bail("dict aug int op"),
                };
                stored = if which == "*" {
                    b.checked_mul(&format!("%\"{}\"", g), r)
                } else {
                    b.checked_raw(&format!("%\"{}\"", g), r, which)
                };
            }
            let karg2 = dict_key_view(b, &kv, key_str);
            b.silent();
            if key_str {
                b.line(format!(
                    "  call void @\"rawdict_str_set\"(i8* %\"{}\", i8* {}, i64 {})",
                    l, karg2, stored));
            } else {
                b.line(format!(
                    "  call void @\"rawdict_set\"(i8* %\"{}\", i64 {}, i64 {})",
                    l, karg2, stored));
            }
            return;
        }
        let elem = lst_elem_ty(&n);
        if elem == "str" {
            // an element of a list[str] is a rawstr pointer in i64 bits:
            // the int arithmetic below added to the POINTER (`xs[1] += 1`
            // stored pointer+1 and the next print ran off the string - a
            // SEGV, where CPython raises TypeError). No list[str] aug is
            // lowered here
            bail("augmented assignment to an element of a list[str]");
        }
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let l = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** {}", l, lst_slot(&n)));
        let k = b.expr_i64_raw(&st.get(1).get(2), slot_ref);
        // the read is what CPython does first: an out-of-range index
        // reports "list index out of range" before the rhs runs
        let (dbc, sel) = b.list_slot(&format!("%\"{}\"", l), &k, "aug",
            "IndexError: list index out of range");
        let gep = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr i64, i64* {}, i64 {}", gep, dbc, sel));
        let ld = b.nx();
        b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", ld, gep));
        if elem == "float" {
            let cur = b.nx();
            b.line(format!(
                "  %\"{}\" = bitcast i64 %\"{}\" to double", cur, ld));
            let rhs_v = eval_expr(b, &rhs_e, slot_ref, slot_ref, &fs);
            let r = to_f64(b, rhs_v);
            let instr = match op.as_str() {
                "+=" => "fadd", "-=" => "fsub", "*=" => "fmul",
                _ => bail("aug float op"),
            };
            let res = b.nx();
            b.line(format!(
                "  %\"{}\" = {} double %\"{}\", {}", res, instr, cur, r));
            let ib = b.nx();
            b.line(format!(
                "  %\"{}\" = bitcast double %\"{}\" to i64", ib, res));
            b.silent();
            b.line(format!(
                "  store i64 %\"{}\", i64* %\"{}\"", ib, gep));
        } else {
            let rhs_v = eval_expr(b, &rhs_e, slot_ref, slot_ref, &fs);
            let Typed::I64(r) = rhs_v else { bail("aug int rhs") };
            let which = match op.as_str() {
                "+=" => "+", "-=" => "-", "*=" => "*",
                _ => bail("aug int op"),
            };
            let res = if which == "*" {
                b.checked_mul(&format!("%\"{}\"", ld), &r)
            } else {
                b.checked_raw(&format!("%\"{}\"", ld), &r, which)
            };
            b.silent();
            b.line(format!(
                "  store i64 {}, i64* %\"{}\"", res, gep));
        }
        return;
    }

    let slot = st.get(1).get(1).str_of();
    let fs = F_SLOTS.with(|f| f.borrow().clone());
    // a name with a slot in this function is answered by that slot only:
    // no module registry may stand in for it (a pyobj local named like a
    // module float took the float path below and stored into the module
    // global: `6 1.5` came out as `5 2.5`)
    let has_local_slot = IN_FN.with(|v| *v.borrow()) && is_fn_local(&slot);
    if is_local_f(&slot) || (!has_local_slot && fs.iter().any(|f| f == &slot)) {
        // float aug: rhs, load target, unchecked fop, store
        let rhs_v = eval_mod(b, &rhs_e, &fs);
        let r = to_f64(b, rhs_v);
        let tgt = if is_local_f(&slot) { format!("%\"{}\"", slot) }
                  else { format!("@\"{}\"", slot) };
        let l = b.nx();
        b.line(format!("  %\"{}\" = load double, double* {}", l, tgt));
        let instr = match op.as_str() {
            "+=" => "fadd", "-=" => "fsub", "*=" => "fmul",
            _ => bail("aug float op"),
        };
        let res = b.nx();
        b.line(format!(
            "  %\"{}\" = {} double %\"{}\", {}", res, instr, l, r));
        b.silent();
        b.line(format!("  store double %\"{}\", double* {}", res, tgt));
        return;
    }
    if is_py(&slot) {
        check_comp_dead(&slot);
        // pyobj aug (the py twin's generic arm): the target is read
        // first, then the right-hand side, pyobj_add / _sub / _mul, the
        // store. A pyobj name used to fall through to the int arm, which
        // read and wrote a MODULE int global of that name - a function's
        // parameter or local named a global that does not exist (use of
        // undefined value '@x')
        // Mirror silu/typed_codegen.py::_conv_aug_assign: evaluate rhs
        // first, load the target slot, then box rhs if needed (so `[2, 3]`
        // builds before the load, while scalar `1` boxes after the load).
        let tgt = py_slot(&slot);
        refuse_none_operand(&rhs_e, "an augmented assignment");
        let rv = eval_expr(b, &rhs_e, slot_ref, slot_ref, &fs);
        let l = b.nx();
        b.line(format!(
            "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}", l, tgt));
        let r = to_pyobj(b, rv);
        let opfn = match op.as_str() {
            "+=" => "pyobj_add", "-=" => "pyobj_sub",
            "*=" => "pyobj_mul", _ => bail("aug pyobj op"),
        };
        let res = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"{}\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {})",
            res, opfn, l, r));
        b.silent();
        b.line(format!(
            "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", res, tgt));
        return;
    }
    let rhs = b.expr_i64_raw(&rhs_e, slot_ref);
    let which = match op.as_str() {
        "+=" => "+", "-=" => "-", _ => bail("aug op"),
    };
    // the int slot: a function's int local, else a declared module int
    // global. A name holding any other slot (a str / bool / list / dict
    // / instance / buffer local, a module global of another kind) cannot
    // take an i64 load and store - refused, not emitted
    let target = if is_local_i(&slot) { format!("%\"{}\"", slot) }
                 else {
                     if has_local_slot {
                         bail(&format!("augmented assignment to '{}' which holds a slot of another kind", slot));
                     }
                     match declared_global_ty(&slot).as_deref() {
                         Some("i64") => slot_ref(&slot),
                         _ => bail(&format!("augmented assignment to '{}': no int slot", slot)),
                     }
                 };
    let l = b.nx_raw();
    b.line_raw(format!("  %\"{}\" = load i64, i64* {}", l, target));
    let res = b.checked_raw(&format!("%\"{}\"", l), &rhs, which);
    b.silent_raw();
    b.line_raw(format!("  store i64 {}, i64* {}", res, target));
}

// extra raw-pass-through helpers on FnB used by conv_aug_assign
// (borrow gymnastics kept out of the statement layer)
impl FnB {
    fn expr_i64_raw(&mut self, e: &Val, slot_ref: &dyn Fn(&str) -> String) -> String {
        self.expr_i64(e, slot_ref)
    }
    fn nx_raw(&mut self) -> String { self.nx() }
    fn silent_raw(&mut self) { self.silent(); }
    fn line_raw(&mut self, l: String) { self.line(l); }
    fn checked_raw(&mut self, lhs: &str, rhs: &str, which: &str) -> String {
        self.checked_addsub(lhs, rhs, which)
    }
}

// dynamic-instance layer: (class, [(field, ty)])
type ClassDef = (String, Vec<(String, String)>);

// shared float-global registry (thread-local so the recursive block
// converter can update it from any nesting depth)
thread_local! {
    static F_SLOTS: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static FUNC_DEFS: RefCell<Vec<Val>> = const { RefCell::new(Vec::new()) };
    static MAIN_ALLOCAS: RefCell<Vec<(String, String)>> = const { RefCell::new(Vec::new()) };
    static FN_B: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) }; // local bools
}

fn alloca_ty(t: &str) -> &'static str {
    match t {
        "bool" => "i1",
        "view" => "{i64, i64, i8*, i64}",
        "pyobj" => "{i32, i8*}*",
        "list" | "str" | "inst" | "i8*" => "i8*",
        "float" => "double",
        t if t.starts_with("list:") || t.starts_with("inst:")
            || t == "str" || t == "buf" => "i8*",
        _ => "i64",
    }
}

fn entry_alloca(b: &mut FnB, base: &str, ty: &str) -> String {
    let nm = b.uniq_label(base);
    b.reg_names.push(nm.clone());
    if IN_FN.with(|v| *v.borrow()) {
        FN_ALLOCAS.with(|f| f.borrow_mut().push((nm.clone(), ty.to_string())));
    } else {
        MAIN_ALLOCAS.with(|m| m.borrow_mut().push((nm.clone(), ty.to_string())));
    }
    nm
}

thread_local! {
    static FN_STOR: RefCell<Vec<(String, String)>> = const { RefCell::new(Vec::new()) };
    static FN_PARAM_NAMES: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static FN_ASSIGNED: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static CV_ERR_NAME: RefCell<Option<String>> = const { RefCell::new(None) };
    static TEMP_STRS: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    // P9: concat results / obj->rawstr coercion temps awaiting
    // consumption - freed when a later concat copies their bytes,
    // mirroring the Python twin's _owned_str_fresh registration
    static CONCAT_TEMPS: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static COMPARE_VIEW: RefCell<bool> = const { RefCell::new(false) };
    static SPLIT_FORM: RefCell<bool> = const { RefCell::new(false) };
    static PENDING_PAIR: RefCell<Option<String>> = const { RefCell::new(None) };
    static SLICE_NO_COPY: RefCell<bool> = const { RefCell::new(false) };
    static DYN_CLASSES: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static PY_SLOTS: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    // enclosing match_end targets: while_end branches back to the match
    // merge, an inner match ends with a forward branch to the parent's
    // merge (jsonparse main evidence)
    static MATCH_END: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    // whether the tagged-union Json runtime is pulled in
    static TAGGED: RefCell<bool> = const { RefCell::new(false) };
    // loop-body nesting depth; a match case body records the depth it
    // entered at so the block-fallthrough rule can tell a case body
    // (branch to match_end) from a while body (the loop re-branches)
    static LOOP_DEPTH: RefCell<usize> = const { RefCell::new(0) };
    static CASE_DEPTH: RefCell<Vec<usize>> = const { RefCell::new(Vec::new()) };
    static CONTINUE_TO: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static ENUM_CTR: RefCell<usize> = const { RefCell::new(0) };
    static PY_RETS: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    // dynamic-instance layer: enums, classes, method signatures
    static ENUMS: RefCell<Vec<(String, Vec<String>)>> = const { RefCell::new(Vec::new()) };
    static CLASSES: RefCell<Vec<ClassDef>> =
        const { RefCell::new(Vec::new()) }; // (class, [(field, ty)])
    static FN_TY: RefCell<Vec<(String, String)>> = const { RefCell::new(Vec::new()) };
    // module-level instance globals: name -> class (g2 probe)
    static GLOBAL_TY: RefCell<Vec<(String, String)>> = const { RefCell::new(Vec::new()) };
    // names first bound by `b = a` (a typed container NAME): (name, source, kind).
    // Re-bound to another kind the name is dynamic in the Python planes
    // and its first binding a detached copy - refused there; here too
    static ALIAS_SLOTS: RefCell<Vec<(String, String, ContKind)>> = const { RefCell::new(Vec::new()) };
    static FN_S: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) }; // local strs
    static FN_SBUF: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) }; // local strbufs
}

/// Is `name` a global the module's own code declared (in the tail)?
/// Not for a name the function being converted rebinds: inside that
/// function the name is its local (scope_rebound), whatever the module
/// holds under it.
fn is_declared(name: &str) -> bool {
    if scope_rebound(name) { return false; }
    TAIL.with(|t| t.borrow().iter()
        .any(|g| g.contains(&format!("@\"{}\"", name))))
}

/// A name the function being converted rebinds is LOCAL to it: no
/// module-scope table may answer for it - not the kind, not the storage
/// slot. This is the Python plane's `_scope_rebound`: the names are
/// `forget_module_bindings`' at the function's entry.
fn scope_rebound(name: &str) -> bool {
    IN_FN.with(|v| *v.borrow())
        && FN_REBOUND.with(|r| r.borrow().iter().any(|x| x == name))
}

/// The function being converted lists `name` in one of its own
/// registries: the name is local, and no module registry may answer for
/// it (a function-local int under a module-level float of the same name
/// was loaded as the module's double).
fn has_fn_slot(n: &str) -> bool {
    // FN_PY too: a dynamic parameter or local under the name of a
    // module-level typed list or dict is that local inside its function
    // (the callee of `def g(d): d.clear()` with a module-level
    // `d: dict[str, int]` cleared the MODULE dict, never its own copy)
    is_local_s(n) || is_local_buf(n) || is_local_i(n) || is_local_f(n)
        || is_local_b(n)
        || FN_PY.with(|f| f.borrow().iter().any(|k| k == n))
        || FN_L.with(|f| f.borrow().iter().any(|(k, _)| k == n))
        || FN_D.with(|f| f.borrow().iter().any(|k| k == n))
        || FN_JSON.with(|f| f.borrow().iter().any(|k| k == n))
        || fn_ty_of(n).is_some()
}

/// The module-level, name-keyed registries, as they stand between
/// functions. A function's conversion registers its own bindings in
/// these very tables too; they are put back when the function ends, so
/// no later function sees the local: a list local named like a module
/// int had every later reader of the global load a list header where
/// the int is.
#[derive(Clone, Default)]
struct ModuleNames {
    strs: Vec<String>,
    lists: Vec<String>,
    dicts: Vec<String>,
    dict_keys: Vec<(String, String)>,
    dict_vals: Vec<(String, String)>,
    jsons: Vec<String>,
    floats: Vec<String>,
    pyobjs: Vec<String>,
    global_ty: Vec<(String, String)>,
    list_elem: Vec<(String, String)>,
    aliases: Vec<(String, String, ContKind)>,
}

fn module_names() -> ModuleNames {
    ModuleNames {
        strs: STR_SLOTS.with(|t| t.borrow().clone()),
        lists: LST_SLOTS.with(|t| t.borrow().clone()),
        dicts: DCT_SLOTS.with(|t| t.borrow().clone()),
        dict_keys: DCT_KEYS.with(|t| t.borrow().clone()),
        dict_vals: DCT_VALS.with(|t| t.borrow().clone()),
        jsons: JSON_SLOTS.with(|t| t.borrow().clone()),
        floats: F_SLOTS.with(|t| t.borrow().clone()),
        pyobjs: PY_SLOTS.with(|t| t.borrow().clone()),
        global_ty: GLOBAL_TY.with(|t| t.borrow().clone()),
        list_elem: LST_ELEM.with(|t| t.borrow().clone()),
        aliases: ALIAS_SLOTS.with(|t| t.borrow().clone()),
    }
}

fn restore_module_names(m: ModuleNames) {
    STR_SLOTS.with(|t| *t.borrow_mut() = m.strs);
    LST_SLOTS.with(|t| *t.borrow_mut() = m.lists);
    DCT_SLOTS.with(|t| *t.borrow_mut() = m.dicts);
    DCT_KEYS.with(|t| *t.borrow_mut() = m.dict_keys);
    DCT_VALS.with(|t| *t.borrow_mut() = m.dict_vals);
    JSON_SLOTS.with(|t| *t.borrow_mut() = m.jsons);
    F_SLOTS.with(|t| *t.borrow_mut() = m.floats);
    PY_SLOTS.with(|t| *t.borrow_mut() = m.pyobjs);
    GLOBAL_TY.with(|t| *t.borrow_mut() = m.global_ty);
    LST_ELEM.with(|t| *t.borrow_mut() = m.list_elem);
    ALIAS_SLOTS.with(|t| *t.borrow_mut() = m.aliases);
}

thread_local! {
    // every name the function being converted rebinds: its parameters
    // and each local it binds anywhere in its body (the Python plane's
    // `_scope_rebound`)
    static FN_REBOUND: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
}

/// The Python plane's `_forget_module_bindings`: a name this function
/// rebinds (a parameter, or a local it binds anywhere in its body) is
/// local - the module scope must not answer for it. Every container
/// dispatch asks the module registries by NAME (is `xs` a typed list,
/// `d` a dict, `c` an instance...), so a module-level registration
/// under a local's name made `def g(d): d["a"] = 7` store into the
/// MODULE dict beside a module-level `d: dict[str, int]`, and
/// `len(v)` read the module list when the function had just bound `v`
/// to a string. Whatever the function's own conversion registers under
/// such a name enters these tables after this; they are put back when
/// the function ends (restore_module_names).
fn forget_module_bindings(rebound: &[String]) {
    let drop_name = |n: &String| !rebound.contains(n);
    STR_SLOTS.with(|t| t.borrow_mut().retain(drop_name));
    LST_SLOTS.with(|t| t.borrow_mut().retain(drop_name));
    DCT_SLOTS.with(|t| t.borrow_mut().retain(drop_name));
    JSON_SLOTS.with(|t| t.borrow_mut().retain(drop_name));
    F_SLOTS.with(|t| t.borrow_mut().retain(drop_name));
    PY_SLOTS.with(|t| t.borrow_mut().retain(drop_name));
    DCT_KEYS.with(|t| t.borrow_mut().retain(|(n, _)| drop_name(n)));
    DCT_VALS.with(|t| t.borrow_mut().retain(|(n, _)| drop_name(n)));
    GLOBAL_TY.with(|t| t.borrow_mut().retain(|(n, _)| drop_name(n)));
    LST_ELEM.with(|t| t.borrow_mut().retain(|(n, _)| drop_name(n)));
}

/// Whether the function being converted holds a slot for `name`: a
/// parameter, or a local it declared (FN_ALLOCAS lists every local).
fn is_fn_local(name: &str) -> bool {
    FN_PARAM_NAMES.with(|p| p.borrow().iter().any(|x| x == name))
        || FN_ALLOCAS.with(|f| f.borrow().iter().any(|(k, _)| k == name))
        || has_fn_slot(name)
}

// Comprehension target scope tracking (B4): a comprehension target that was
// not live in the enclosing scope gets an IR slot for the loop, but is out of
// scope once the comprehension ends. Any read outside an active comprehension
// bails with `unknown name: <name>` unless a subsequent real assignment binds
// the name (reviving the slot without emitting a duplicate IR symbol).
thread_local! {
    static MOD_COMP_DEAD: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static FN_COMP_DEAD: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static COMP_ACTIVE: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
}

fn is_comp_dead(name: &str) -> bool {
    if COMP_ACTIVE.with(|a| a.borrow().iter().any(|x| x == name)) {
        return false;
    }
    if IN_FN.with(|v| *v.borrow()) {
        if FN_COMP_DEAD.with(|d| d.borrow().iter().any(|x| x == name)) {
            return true;
        }
        if is_fn_local(name) {
            return false;
        }
    }
    MOD_COMP_DEAD.with(|d| d.borrow().iter().any(|x| x == name))
}

fn check_comp_dead(name: &str) {
    if is_comp_dead(name) {
        bail(&format!("unknown name: {}", name));
    }
}

fn revive_comp_dead(name: &str) {
    if IN_FN.with(|v| *v.borrow()) {
        FN_COMP_DEAD.with(|d| d.borrow_mut().retain(|x| x != name));
    } else {
        MOD_COMP_DEAD.with(|d| d.borrow_mut().retain(|x| x != name));
    }
}

// B10: conservative tracking of the statically-known runtime tag family of
// dynamic (pyobj) variables, so subscripting a dynamic list / tuple / str
// with a statically-known non-int / non-bool key (str, None, float, container)
// fails loudly at compile time while dynamic dicts and merely-dynamic keys
// (`def f(xs, k): return xs[k]`) keep working untouched.
thread_local! {
    static MOD_PY_KIND: RefCell<Vec<(String, &'static str)>> = const { RefCell::new(Vec::new()) };
    static MOD_PY_MIXED: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
    static FN_PY_KIND: RefCell<Vec<(String, &'static str)>> = const { RefCell::new(Vec::new()) };
}

fn py_kind_of(name: &str) -> Option<&'static str> {
    if IN_FN.with(|v| *v.borrow()) {
        if let Some(k) = FN_PY_KIND.with(|m| m.borrow().iter()
                .find(|(n, _)| n == name).map(|(_, k)| *k)) {
            return Some(k);
        }
        if is_fn_local(name) {
            return None;
        }
    }
    MOD_PY_KIND.with(|m| m.borrow().iter()
        .find(|(n, _)| n == name).map(|(_, k)| *k))
}

fn is_py_seq(name: &str) -> bool {
    py_kind_of(name) == Some("seq")
}

fn set_py_kind(name: &str, kind: Option<&'static str>) {
    if IN_FN.with(|v| *v.borrow()) {
        FN_PY_KIND.with(|m| {
            let mut v = m.borrow_mut();
            v.retain(|(n, _)| n != name);
            if let Some(k) = kind {
                v.push((name.to_string(), k));
            }
        });
    } else {
        MOD_PY_KIND.with(|m| {
            let mut v = m.borrow_mut();
            let prev = v.iter().find(|(n, _)| n == name).map(|(_, k)| *k);
            if prev.is_some() && prev != kind {
                MOD_PY_MIXED.with(|mx| {
                    let mut mv = mx.borrow_mut();
                    if !mv.iter().any(|x| x == name) { mv.push(name.to_string()); }
                });
            }
            v.retain(|(n, _)| n != name);
            if let Some(k) = kind {
                v.push((name.to_string(), k));
            }
        });
    }
}

fn clear_py_kinds_for(stmts: &[Val]) {
    let mut names = Vec::new();
    for st in stmts { locals_of(st, &mut names); }
    for n in names { set_py_kind(&n, None); }
}

fn infer_py_kind(rhs: &Val) -> Option<&'static str> {
    match rhs.head() {
        "list" | "tuple" | "list_comp" => Some("seq"),
        "dict" => Some("dict"),
        "set" => Some("set"),
        "fstring" => Some("seq"),
        "const" => match rhs.get(1) {
            Val::Null => Some("none"),
            Val::Str(_) => Some("seq"),
            Val::Float(_) => Some("float"),
            Val::Int(_) | Val::Bool(_) => Some("int"),
            _ => None,
        },
        "name" => {
            let src = rhs.get(1).str_of();
            if let Some(ck) = container_kind(rhs) {
                return match ck {
                    ContKind::List(_) => Some("seq"),
                    ContKind::Dict(_, _) => Some("dict"),
                };
            }
            if is_local_s(&src) || (!has_fn_slot(&src)
                && STR_SLOTS.with(|s| s.borrow().iter().any(|x| x == &src))) {
                return Some("seq");
            }
            if is_py(&src) { return py_kind_of(&src); }
            None
        }
        "call" => {
            if rhs.get(1).head() == "name" {
                let fn_ = rhs.get(1).get(1).str_of();
                if matches!(fn_.as_str(), "list" | "tuple") { return Some("seq"); }
                if fn_ == "dict" { return Some("dict"); }
                if fn_ == "set" { return Some("set"); }
            }
            if is_str_expr(rhs) { return Some("seq"); }
            None
        }
        "+" if is_str_expr(rhs) => Some("seq"),
        _ => None,
    }
}

fn check_seq_key_ast(key_node: &Val, what: &str) {
    if key_node.head() == "slice" { return; }
    match key_node.head() {
        "const" => match key_node.get(1) {
            Val::Str(_) => bail(&format!("{} indices must be integers, not str", what)),
            Val::Float(_) => bail(&format!("{} indices must be integers, not float", what)),
            Val::Null => bail(&format!("{} indices must be integers, not NoneType", what)),
            _ => {}
        },
        "list" | "tuple" | "dict" | "set" | "list_comp" => {
            bail(&format!("{} indices must be integers, not {}", what, key_node.head()));
        }
        "fstring" => {
            bail(&format!("{} indices must be integers, not str", what));
        }
        "name" => {
            let kn = key_node.get(1).str_of();
            if is_py(&kn) {
                if let Some(k @ ("seq" | "dict" | "set" | "none" | "float")) = py_kind_of(&kn) {
                    bail(&format!("{} indices must be integers, not {}", what, k));
                }
            }
        }
        _ => {}
    }
}

fn check_seq_key_typed(kv: &Typed, what: &str) {
    match kv {
        Typed::Str(_) | Typed::PStr(_) => {
            bail(&format!("{} indices must be integers, not str", what));
        }
        Typed::F64(_) => {
            bail(&format!("{} indices must be integers, not float", what));
        }
        Typed::Inst(r) => {
            if r == "null" {
                bail(&format!("{} indices must be integers, not NoneType", what));
            }
            bail(&format!("{} indices must be integers, not container", what));
        }
        Typed::I64(_) | Typed::Bool(_) | Typed::Pyo(_) => {}
    }
}

/// A function reads a name it assigns before any slot for it exists:
/// the read precedes the first assignment (CPython: UnboundLocalError).
/// Such a read used to fall through to a module global of the same name
/// and answer with its value.
fn check_unassigned_read(name: &str) {
    check_comp_dead(name);
    if IN_FN.with(|v| *v.borrow())
        && FN_ASSIGNED.with(|f| f.borrow().iter().any(|x| x == name))
        && !is_fn_local(name) {
        bail(&format!("read of local '{}' before assignment", name));
    }
}

/// Load a function-local Json slot (a local `it = items[i]`), as the
/// `%"n"` counterpart of the module-level `@"n"` load.
fn load_fn_json(b: &mut FnB, slot: &str, n: &str) -> Typed {
    b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", slot, n));
    Typed::Inst(format!("%\"{}\"", slot))
}

// the LLVM type token of a module global the assign emitter declared
// ("i64", "double", ...), None when undeclared - and for a name the
// function being converted rebinds: that one's slot is the function's
// own, never the module global's
fn declared_global_ty(name: &str) -> Option<String> {
    if scope_rebound(name) { return None; }
    let tag = format!("@\"{}\" = global ", name);
    TAIL.with(|t| {
        let found = t.borrow().iter()
            .find_map(|g| g.strip_prefix(&tag))
            .map(|rest| rest.split_whitespace().next().unwrap_or("").to_string());
        found
    })
}

// int/float comparison condition -> i1 ref; ops shared by while/if
// i1-producing expressions: comparisons, str ==, is, isdigit,
// bool names, and/or sc chains (truthy ending for conditions,
// unbox ending for bool assignments)
fn eval_i1(b: &mut FnB, e: &Val) -> String {
    let fs = F_SLOTS.with(|f| f.borrow().clone());
    match e.head() {
        "and" | "or" => emit_sc(b, e, true),
        "not" => {
            let r = eval_i1(b, &e.get(1));
            let x = b.nx();
            b.line(format!("  %\"{}\" = xor i1 {}, -1", x, r));
            format!("%\"{}\"", x)
        }
        "is" | "is not" => {
            let v = eval_mod(b, &e.get(1), &fs);
            if let Val::Bool(want) = e.get(2).get(1) {
                let obj = to_pyobj(b, v);
                // P5: every bool IS @silu_true/@silu_false (create_bool
                // hands out the two immortal singleton boxes; audited -
                // no other tag-3 construction exists), so identity is a
                // single pointer compare. The null case is covered for
                // free (null != singleton). Replaces the old 11-opcode
                // and(non_null, and(tag==3, payload==want)) walk.
                let s = b.nx();
                b.line(format!(
                    "  %\"{}\" = icmp eq {{i32, i8*}}* {}, @\"{}\"",
                    s, obj, if want { "silu_true" } else { "silu_false" }));
                if e.head() == "is not" {
                    let x = b.nx();
                    b.line(format!("  %\"{}\" = xor i1 %\"{}\", -1", x, s));
                    return format!("%\"{}\"", x);
                }
                return format!("%\"{}\"", s);
            }
            let ic = b.nx();
            match v {
                Typed::Inst(r) | Typed::Str(r) => {
                    b.line(format!(
                        "  %\"{}\" = icmp eq i8* {}, null", ic, r));
                }
                Typed::Pyo(r) | Typed::PStr(r) => {
                    b.line(format!(
                        "  %\"{}\" = icmp eq {{i32, i8*}}* {}, null", ic, r));
                }
                other => bail(&format!("is operand in {}: {:?} / {:?}",
                    CUR_FN.with(|f| f.borrow().clone()), other, e)),
            }
            if e.head() == "is not" {
                let x = b.nx();
                b.line(format!("  %\"{}\" = xor i1 %\"{}\", -1", x, ic));
                return format!("%\"{}\"", x);
            }
            format!("%\"{}\"", ic)
        }
        "call" if e.get(1).head() == "attribute"
            && e.get(1).get(2).str_of() == "isdigit" => {
            let base = e.get(1).get(1);
            let v = eval_mod(b, &base, &fs);
            let r = to_raw(b, v);
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call i1 @\"rawstr_isdigit\"(i8* {})", c, r));
            format!("%\"{}\"", c)
        }
        "in" | "not in" => {
            // CPython's order: the item, then the container. The probe
            // the container's kind selects - and a cross-type item's
            // False - is emit_membership's (the eval_expr copy agrees)
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let iv = eval_mod(b, &e.get(1), &fs);
            let dv = eval_mod(b, &e.get(2), &fs);
            let c = emit_membership(b, e, iv, dv);
            if e.head() == "not in" {
                let x = b.nx();
                b.line(format!("  %\"{}\" = xor i1 {}, -1", x, c));
                return format!("%\"{}\"", x);
            }
            c
        }
        "==" | "!=" | "<" | "<=" | ">" | ">=" => {
            // compare-context subscripts: dead value conversion (view
            // mode) first, then the fused compare with fresh loads
            let fused_pattern = e.get(1).head() == "subscript"
                && is_str_expr(&e.get(1))
                && e.get(2).head() == "const"
                && matches!(e.get(2).get(1), Val::Str(_));
            if fused_pattern {
                // dead value conversion pauses after insertvalue; the
                // rhs const chain (gep+create_str) lands between the
                // pair halves, then the view stores complete it
                PENDING_PAIR.with(|c| *c.borrow_mut() =
                    Some(String::new()));
                COMPARE_VIEW.with(|c| *c.borrow_mut() = true);
            }
            let lt = eval_mod(b, &e.get(1), &fs);
            COMPARE_VIEW.with(|c| *c.borrow_mut() = false);
            let rt = eval_mod(b, &e.get(2), &fs);
            let pending = PENDING_PAIR.with(|c| c.borrow().clone());
            PENDING_PAIR.with(|c| *c.borrow_mut() = None);
            let view_ref = if let Some(pr) = pending {
                if !pr.is_empty() { Some(b.finish_view_split(&pr)) } else { None }
            } else { None };
            if e.get(1).get(1).head() == "attribute"
                && matches!(rt, Typed::PStr(_))
                && view_ref.is_some() {
                let view = view_ref.clone().unwrap();
                let text = e.get(2).get(1).str_of();
                let blen = text.len() as i64;
                let gname = add_str(&text);
                let g = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                    g, blen + 1, blen + 1, gname));
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i1 @\"rawstr_eq_cstr\"(i8* {}, i8* %\"{}\", i64 {})",
                    c, view, g, blen));
                if e.head() == "!=" {
                    let x = b.nx();
                    b.line(format!("  %\"{}\" = xor i1 %\"{}\", -1", x, c));
                    return format!("%\"{}\"", x);
                }
                return format!("%\"{}\"", c);
            }
            // fused subscript-vs-const: s[k] op "c" (no char1/cv)
            if matches!(lt, Typed::Str(_))
                && e.get(1).head() == "subscript"
                && e.get(2).head() == "const"
                && matches!(e.get(2).get(1), Val::Str(_))
                && matches!(rt, Typed::PStr(_)) {
                let _old = match lt { Typed::Str(r) => r, _ => unreachable!() };
                // fresh base load AFTER the dead chain (ref: load s)
                let bn = e.get(1).get(1).get(1).str_of();
                let bslot = if is_local_s(&bn) {
                    format!("%\"{}\"", bn) } else { format!("@\"{}\"", bn) };
                let sl = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** {}",
                    sl, bslot));
                let sr = format!("%\"{}\"", sl);
                let idxe = e.get(1).get(2);
                let iv = eval_mod(b, &idxe, &fs);
                let Typed::I64(k) = iv else { bail("fused idx") };
                let text = e.get(2).get(1).str_of();
                let blen = text.len() as i64;
                let gname = add_str(&text);
                let g = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                    g, blen + 1, blen + 1, gname));
                match e.head() {
                    "==" | "!=" => {
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i1 @\"rawstr_at_eq_cstr\"(i8* {}, i64 {}, i8* %\"{}\", i64 {})",
                            c, sr, k, g, blen));
                        if e.head() == "!=" {
                            let x = b.nx();
                            b.line(format!(
                                "  %\"{}\" = xor i1 %\"{}\", -1", x, c));
                            return format!("%\"{}\"", x);
                        }
                        return format!("%\"{}\"", c);
                    }
                    _ => {
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i64 @\"rawstr_at_cmp_cstr\"(i8* {}, i64 {}, i8* %\"{}\", i64 {})",
                            c, sr, k, g, blen));
                        let pred = match e.head() {
                            ">=" => "sge", "<=" => "sle",
                            ">" => "sgt", _ => "slt" };
                        let ic = b.nx();
                        b.line(format!(
                            "  %\"{}\" = icmp {} i64 %\"{}\", 0", ic, pred, c));
                        return format!("%\"{}\"", ic);
                    }
                }
            }
            if matches!(e.head(), "==" | "!=")
                && matches!(lt, Typed::Pyo(_))
                && matches!(rt, Typed::PStr(_))
                && e.get(2).head() == "const"
                && matches!(e.get(2).get(1), Val::Str(_)) {
                let l = match &lt { Typed::Pyo(r) => r, _ => unreachable!() };
                let text = e.get(2).get(1).str_of();
                let blen = text.len() as i64;
                let gname = add_str(&text);
                let g = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                    g, blen + 1, blen + 1, gname));
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i1 @\"pyobj_str_eq_cstr\"({{i32, i8*}}* {}, i8* %\"{}\", i64 {})",
                    c, l, g, blen));
                if e.head() == "!=" {
                    let x = b.nx();
                    b.line(format!("  %\"{}\" = xor i1 %\"{}\", -1", x, c));
                    return format!("%\"{}\"", x);
                }
                return format!("%\"{}\"", c);
            }
            if matches!(e.head(), "==" | "!=")
                && (matches!(lt, Typed::Pyo(_)) || matches!(rt, Typed::Pyo(_))) {
                let l = to_pyobj(b, lt);
                let r = to_pyobj(b, rt);
                let f = if e.head() == "==" { "pyobj_eq" } else { "pyobj_ne" };
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"{}\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
                    c, f, l, r));
                return emit_pyo_truthy(b, &format!("%\"{}\"", c));
            }
            if matches!(e.head(), "==" | "!=")
                && (matches!(lt, Typed::Str(_) | Typed::PStr(_))
                    || matches!(rt, Typed::Str(_) | Typed::PStr(_))) {
                // const rhs gets a fresh cstr slot; two raw strings use rawstr_eq
                let lr = to_raw(b, lt);
                let const_rhs = e.get(2).head() == "const"
                    && matches!(e.get(2).get(1), Val::Str(_));
                let (rr, rlen) = if const_rhs {
                    let text = e.get(2).get(1).str_of();
                    let gname = add_str(&text);
                    let blen = text.len() as i64;
                    let g = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                        g, blen + 1, blen + 1, gname));
                    (format!("%\"{}\"", g), blen)
                } else {
                    (to_raw(b, rt), 0i64)
                };
                let c = b.nx();
                if const_rhs {
                    b.line(format!(
                        "  %\"{}\" = call i1 @\"rawstr_eq_cstr\"(i8* {}, i8* {}, i64 {})",
                        c, lr, rr, rlen));
                } else {
                    b.line(format!(
                        "  %\"{}\" = call i1 @\"rawstr_eq\"(i8* {}, i8* {})", c, lr, rr));
                }
                if e.head() == "!=" {
                    let x = b.nx();
                    b.line(format!("  %\"{}\" = xor i1 %\"{}\", -1", x, c));
                    return format!("%\"{}\"", x);
                }
                return format!("%\"{}\"", c);
            }
            if matches!(e.head(), "<" | "<=" | ">" | ">=")
                && (matches!(lt, Typed::Pyo(_)) || matches!(rt, Typed::Pyo(_))) {
                let l = to_pyobj(b, lt);
                let r = to_pyobj(b, rt);
                let f = match e.head() {
                    "<" => "pyobj_lt", "<=" => "pyobj_le",
                    ">" => "pyobj_gt", _ => "pyobj_ge",
                };
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"{}\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
                    c, f, l, r));
                return emit_pyo_truthy(b, &format!("%\"{}\"", c));
            }
            let pred = match e.head() {
                "<" => "slt", "<=" => "sle", ">" => "sgt", ">=" => "sge",
                "==" => "eq", _ => "ne",
            };
            if matches!(lt, Typed::F64(_)) || matches!(rt, Typed::F64(_)) {
                // mixed: silent, sitofp, then the fcmp slot (calc).
                // `!=` is UNordered (une): CPython's NaN != NaN is True,
                // and the ordered `one` answers False for any NaN operand
                let l = to_f64(b, lt);
                let r = to_f64(b, rt);
                let ic = b.nx();
                let fp = match pred { "slt" => "olt", "sle" => "ole",
                                     "sgt" => "ogt", "sge" => "oge",
                                     "eq" => "oeq", "ne" => "une",
                                     _ => bail("float compare op") };
                b.line(format!(
                    "  %\"{}\" = fcmp {} double {}, {}", ic, fp, l, r));
                format!("%\"{}\"", ic)
            } else {
                let (Typed::I64(l), Typed::I64(r)) = (&lt, &rt) else {
                    bail(&format!("cond types: {:?}", e)) };
                let ic = b.nx();
                b.line(format!(
                    "  %\"{}\" = icmp {} i64 {}, {}", ic, pred, l, r));
                format!("%\"{}\"", ic)
            }
        }
        "call" => {
            match eval_mod(b, e, &fs) {
                Typed::Bool(r) => r,
                Typed::Pyo(r) | Typed::PStr(r) => emit_pyo_truthy(b, &r),
                _ => bail("i1 call type"),
            }
        }
        "const" if matches!(e.get(1), Val::Bool(_)) => {
            matches!(&e.items()[1], Val::Bool(v) if *v).to_string()
        }
        "name" if is_local_b(&e.get(1).str_of()) => {
            let l = b.nx();
            b.line(format!(
                "  %\"{}\" = load i1, i1* %\"{}\"", l, e.get(1).str_of()));
            format!("%\"{}\"", l)
        }
        "name" if is_py(&e.get(1).str_of()) => {
            let v = eval_mod(b, e, &fs);
            let Typed::Pyo(r) = v else { bail("pyobj condition") };
            emit_pyo_truthy(b, &r)
        }
        "attribute" => {
            // if obj.bool_field: the field read is Typed::Bool - use the
            // i1 directly as the branch value (selfhost/ir_interp.si's
            // if v.b: evidence; the Python plane supports this shape)
            let v = eval_mod(b, e, &fs);
            let Typed::Bool(r) = v else { bail("attribute condition not bool") };
            r
        }
        _ => bail(&format!("i1 expr: {:?}", e)),
    }
}

// and/or short-circuit: boxed sc_result chain; the sc_end block is
// created before the first operand's eval blocks, then per-operand
// sc_finish/sc_next, truthy_call, truthy_merge (calc, parse_number).
// The IR and/or is variadic: operand k+1 evaluates inside sc_next.k
enum ScVal { I1(String), Pyo(String) }

fn emit_pyo_truthy(b: &mut FnB, value: &str) -> String {
    let pred = b.blocks[b.cur].0.clone();
    let nz = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp eq {{i32, i8*}}* {}, null", nz, value));
    let tm_lbl = b.uniq_label("truthy_merge");
    let tc_lbl = b.uniq_label("truthy_call");
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", nz, tm_lbl, tc_lbl));
    let tcb = b.add_block(&tc_lbl);
    let tmb = b.add_block(&tm_lbl);
    b.pos(tcb);
    let tv = b.nx();
    b.line(format!(
        "  %\"{}\" = call i1 @\"pyobj_truthy\"({{i32, i8*}}* {})", tv, value));
    b.silent();
    b.line(format!("  br label %\"{}\"", tm_lbl));
    b.pos(tmb);
    let ph = b.nx();
    b.line(format!(
        "  %\"{}\" = phi  i1 [0, %\"{}\"], [%\"{}\", %\"{}\"]",
        ph, pred, tv, tc_lbl));
    format!("%\"{}\"", ph)
}

fn call_returns_pyo(e: &Val) -> bool {
    if e.head() != "call" { return false; }
    let target = if e.get(1).head() == "name" {
        e.get(1).get(1).str_of()
    } else if e.get(1).head() == "attribute"
        && e.get(1).get(1).head() == "name" {
        let bn = e.get(1).get(1).get(1).str_of();
        match fn_ty_of(&bn) {
            Some(c) => format!("{}__{}", c, e.get(1).get(2).str_of()),
            None => return false,
        }
    } else { return false; };
    if matches!(target.as_str(), "str" | "read_file" | "read_stdin" | "input") {
        return true;
    }
    FN_SIGS.with(|s| s.borrow().iter()
        .any(|(n, _, r)| n == &target && (r == "pyobj" || r == "none")))
}

fn dynamic_expr(e: &Val) -> bool {
    match e.head() {
        "name" => is_py(&e.get(1).str_of()),
        "call" => call_returns_pyo(e),
        "subscript" => dynamic_expr(&e.get(1)),
        "+" | "-" | "*" | "/" | "//" | "%" =>
            dynamic_expr(&e.get(1)) || dynamic_expr(&e.get(2)),
        "if_expr" | "list_comp" => true,
        "list" | "tuple" | "dict" => !raw_str_list_expr(e),
        _ => false,
    }
}

fn eval_sc_operand(b: &mut FnB, e: &Val) -> ScVal {
    if e.head() == "and" || e.head() == "or" {
        return ScVal::Pyo(emit_sc_value(b, e));
    }
    if call_returns_pyo(e) {
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        return match eval_mod(b, e, &fs) {
            Typed::Pyo(r) | Typed::PStr(r) => ScVal::Pyo(r),
            _ => bail("dynamic call condition"),
        };
    }
    let ordered = matches!(e.head(), "<" | "<=" | ">" | ">=")
        || (matches!(e.head(), "==" | "!=")
            && !(e.get(2).head() == "const" && matches!(e.get(2).get(1), Val::Str(_))));
    let py_name = |v: &Val| dynamic_expr(v);
    if ordered && (py_name(&e.get(1)) || py_name(&e.get(2))) {
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let lt = eval_mod(b, &e.get(1), &fs);
        let rt = eval_mod(b, &e.get(2), &fs);
        let l = to_pyobj(b, lt);
        let r = to_pyobj(b, rt);
        let f = match e.head() {
            "==" => "pyobj_eq", "!=" => "pyobj_ne",
            "<" => "pyobj_lt", "<=" => "pyobj_le",
            ">" => "pyobj_gt", _ => "pyobj_ge",
        };
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"{}\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
            c, f, l, r));
        return ScVal::Pyo(format!("%\"{}\"", c));
    }
    ScVal::I1(eval_i1(b, e))
}

fn emit_sc_inner(b: &mut FnB, e: &Val,
                 truthy: bool, value_only: bool) -> String {
    let is_and = e.head() == "and";
    let srn = entry_alloca(b, "sc_result", "pyobj");
    let ed_lbl = b.uniq_label("sc_end");
    let ed_b = b.add_block(&ed_lbl);
    let n_ops = e.items().len() - 1;
    let mut cur = eval_sc_operand(b, &e.get(1));
    for k in 1..n_ops {
        let cond = match &cur {
            ScVal::I1(r) => r.clone(),
            ScVal::Pyo(r) => emit_pyo_truthy(b, r),
        };
        let f_lbl = b.uniq_label("sc_finish");
        let n_lbl = b.uniq_label("sc_next");
        b.silent();
        if is_and {
            b.line(format!(
                "  br i1 {}, label %\"{}\", label %\"{}\"", cond, n_lbl, f_lbl));
        } else {
            b.line(format!(
                "  br i1 {}, label %\"{}\", label %\"{}\"", cond, f_lbl, n_lbl));
        }
        let fb = b.add_block(&f_lbl);
        let nb = b.add_block(&n_lbl);
        b.pos(fb);
        let stored = match &cur {
            ScVal::I1(r) => {
                let cb = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"create_bool\"(i1 {})", cb, r));
                format!("%\"{}\"", cb)
            }
            ScVal::Pyo(r) => r.clone(),
        };
        b.silent();
        b.line(format!(
            "  store {{i32, i8*}}* {}, {{i32, i8*}}** %\"{}\"", stored, srn));
        b.silent();
        b.line(format!("  br label %\"{}\"", ed_lbl));
        b.pos(nb);
        cur = eval_sc_operand(b, &e.get(k + 1));
    }
    if !truthy {
        // assignment and/or: free TEMP strs produced by B's eval
        let temps = TEMP_STRS.with(|t| t.borrow().clone());
        for tr in temps.iter() {
            b.silent();
            b.line(format!("  call void @\"rawstr_free\"(i8* {})", tr));
        }
        TEMP_STRS.with(|t| *t.borrow_mut() = Vec::new());
    }
    let stored = match &cur {
        ScVal::I1(r) => {
            let cb = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"create_bool\"(i1 {})", cb, r));
            format!("%\"{}\"", cb)
        }
        ScVal::Pyo(r) => r.clone(),
    };
    b.silent();
    b.line(format!(
        "  store {{i32, i8*}}* {}, {{i32, i8*}}** %\"{}\"", stored, srn));
    b.silent();
    b.line(format!("  br label %\"{}\"", ed_lbl));
    b.pos(ed_b);
    let ld = b.nx();
    b.line(format!(
        "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** %\"{}\"", ld, srn));
    if value_only {
        return format!("%\"{}\"", ld);
    }
    if !truthy {
        let ub = b.nx();
        b.line(format!(
            "  %\"{}\" = call i1 @\"unbox_bool\"({{i32, i8*}}* %\"{}\")",
            ub, ld));
        return format!("%\"{}\"", ub);
    }
    emit_pyo_truthy(b, &format!("%\"{}\"", ld))
}

fn emit_sc(b: &mut FnB, e: &Val, truthy: bool) -> String {
    emit_sc_inner(b, e, truthy, false)
}

fn emit_sc_value(b: &mut FnB, e: &Val) -> String {
    emit_sc_inner(b, e, true, true)
}

fn eval_ordered_bool(b: &mut FnB, e: &Val) -> String {
    if matches!(e.head(), "==" | "!=" | "<" | "<=" | ">" | ">=")
        && (dynamic_expr(&e.get(1)) || dynamic_expr(&e.get(2))) {
        return match eval_sc_operand(b, e) {
            ScVal::I1(r) => r,
            ScVal::Pyo(r) => {
                let u = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i1 @\"unbox_bool\"({{i32, i8*}}* {})", u, r));
                format!("%\"{}\"", u)
            }
        };
    }
    eval_i1(b, e)
}

// conditions share eval_i1 (comparisons, sc chains, bools)
fn emit_cond(b: &mut FnB, cond: &Val) -> String {
    eval_i1(b, cond)
}

// [0] * n fill loop: rawlist_new then inline fill_cond/body/end; the
// new register is stored to the global in fill_end (fannkuch evidence)
fn emit_fill(b: &mut FnB, name: &str, fill: &Val, count_e: &Val) {
    let fs = F_SLOTS.with(|f| f.borrow().clone());
    let cnt = {
        let v = eval_mod(b, count_e, &fs);
        let Typed::I64(r) = v else { bail("fill count type") };
        r
    };
    let (fill_int, fill_flt) = match fill.items().get(1) {
        Some(Val::List(vs)) if vs.len() == 1 => match &vs[0] {
            Val::List(el) if el.len() == 2 && el[0] == Val::Str("const".into())
                && matches!(el[1], Val::Int(_)) =>
                (Some(el[1].int_of()), None),
            Val::List(el) if el.len() == 2 && el[0] == Val::Str("const".into())
                && matches!(el[1], Val::Float(_)) =>
                (None, Some(match el[1] { Val::Float(v) => v, _ => 0.0 })),
            _ => bail("fill value"),
        },
        _ => bail("fill value"),
    };
    let c = b.nx();
    b.line(format!("  %\"{}\" = call i8* @\"rawlist_new\"(i64 8)", c));
    let fln = entry_alloca(b, "fill_list", "i8*");
    b.silent();
    b.line(format!("  store i8* %\"{}\", i8** %\"{}\"", c, fln));
    let fin = entry_alloca(b, "fill_i", "int");
    b.silent();
    b.line(format!("  store i64 0, i64* %\"{}\"", fin));
    let fc_lbl = b.uniq_label("fill_cond");
    b.silent();
    b.line(format!("  br label %\"{}\"", fc_lbl));
    let fc_b = b.add_block(&fc_lbl);
    let fb_lbl = b.uniq_label("fill_body");
    let fb_b = b.add_block(&fb_lbl);
    let fe_lbl = b.uniq_label("fill_end");
    let fe_b = b.add_block(&fe_lbl);
    b.pos(fc_b);
    let idx = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", idx, fin));
    let ic = b.nx();
    b.line(format!("  %\"{}\" = icmp slt i64 %\"{}\", {}", ic, idx, cnt));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", ic, fb_lbl, fe_lbl));
    b.pos(fb_b);
    if let Some(iv) = fill_int {
        let lp = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", lp, fln));
        let pu = b.nx();
        b.line(format!(
            "  %\"{}\" = call i64 @\"rawlist_push\"(i8* %\"{}\", i64 {})",
            pu, lp, iv));
    } else {
        // float fill: const bitcast, list load, then the push slot
        let fv = fill_flt.unwrap_or(0.0);
        let ib = b.nx();
        b.line(format!(
            "  %\"{}\" = bitcast double {} to i64", ib, double_bits(fv)));
        let lp = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", lp, fln));
        let pu = b.nx();
        b.line(format!(
            "  %\"{}\" = call i64 @\"rawlist_push\"(i8* %\"{}\", i64 %\"{}\")",
            pu, lp, ib));
    }
    let inc = b.nx();
    b.line(format!("  %\"{}\" = add i64 %\"{}\", 1", inc, idx));
    b.silent();
    b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", inc, fin));
    b.silent();
    b.line(format!("  br label %\"{}\"", fc_lbl));
    b.pos(fe_b);
    b.silent();
    b.line(format!("  store i8* %\"{}\", i8** @\"{}\"", c, name));
}

// ann_assign: typed module binding (dict/list/str/float/int), usable at
// any nesting depth in main
// would the annotation `ann` on the existing name `name` need a second
// function-local slot? Reached only after a name whose slot IS the same
// scalar kind returned to a plain assignment: a pyobj parameter or
// local annotated as anything, a list or dict local annotated as a
// scalar. A list or dict annotated as a container is the arms' own
// business (they reuse the slot)
fn ann_needs_second_slot(name: &str, ann: &Val) -> bool {
    let scalar = ann.head() == "name"
        && matches!(ann.get(1).str_of().as_str(),
                    "int" | "float" | "bool" | "str");
    is_py(name)
        || (scalar && (FN_L.with(|f| f.borrow().iter().any(|(k, _)| k == name))
            || FN_D.with(|f| f.borrow().iter().any(|k| k == name))))
}

fn ann_slot_kind(ann: &Val) -> Option<String> {
    if ann.head() == "subscript" {
        let base = ann.get(1).get(1).str_of();
        if base == "list" {
            let elem0 = ann.get(2).get(1).str_of();
            let elem = if elem0 == "Json" { "json".to_string() } else { elem0 };
            return Some(format!("list:{}", elem));
        }
        if base == "dict" {
            let tp = ann.get(2);
            let tv = tp.items().get(1).cloned().unwrap_or(Val::Null);
            let kty = tv_valtype(&tv);
            let vty = match &tv {
                Val::List(vs) if vs.len() == 2 => vs[1].get(1).str_of(),
                _ => String::new(),
            };
            return Some(format!("dict:{}:{}", kty, vty));
        }
        return None;
    }
    if ann.head() == "name" {
        let t = ann.get(1).str_of();
        if is_obj_annotation(&t) { return Some("pyobj".into()); }
        if matches!(t.as_str(), "int" | "float" | "bool" | "str" | "strbuf" | "Json") {
            return Some(t);
        }
        if is_enum(&t) { return Some("int".into()); }
        if is_class(&t) { return Some(format!("class:{}", t)); }
        return Some(format!("unknown:{}", t));
    }
    None
}

fn existing_mod_slot_kind(name: &str) -> Option<String> {
    let gty = declared_global_ty(name)?;
    if STR_SLOTS.with(|s| s.borrow().iter().any(|k| k == name)) { return Some("str".into()); }
    if F_SLOTS.with(|s| s.borrow().iter().any(|k| k == name)) { return Some("float".into()); }
    if PY_SLOTS.with(|s| s.borrow().iter().any(|k| k == name)) { return Some("pyobj".into()); }
    if JSON_SLOTS.with(|s| s.borrow().iter().any(|k| k == name)) { return Some("Json".into()); }
    if LST_SLOTS.with(|s| s.borrow().iter().any(|k| k == name)) {
        return Some(format!("list:{}", lst_elem_ty(name)));
    }
    if DCT_SLOTS.with(|s| s.borrow().iter().any(|k| k == name)) {
        return Some(format!("dict:{}:{}", dct_key_ty(name), dct_val_ty(name)));
    }
    if let Some(cls) = global_ty_of(name) {
        return Some(format!("class:{}", cls));
    }
    if gty == "i64" { return Some("int".into()); }
    if gty == "i1" { return Some("bool".into()); }
    Some(format!("global:{}", gty))
}

fn existing_fn_slot_kind(name: &str) -> Option<String> {
    if is_local_i(name) { return Some("int".into()); }
    if is_local_f(name) { return Some("float".into()); }
    if is_local_s(name) { return Some("str".into()); }
    if is_local_b(name) { return Some("bool".into()); }
    if is_local_buf(name) { return Some("strbuf".into()); }
    if FN_JSON.with(|f| f.borrow().iter().any(|k| k == name)) { return Some("Json".into()); }
    if let Some(el) = FN_L.with(|f| f.borrow().iter()
            .find(|(k, _)| k == name).map(|(_, t)| t.clone())) {
        return Some(format!("list:{}", el));
    }
    if FN_D.with(|f| f.borrow().iter().any(|k| k == name)) {
        return Some(format!("dict:{}:{}", dct_key_ty(name), dct_val_ty(name)));
    }
    if let Some(cls) = fn_ty_of(name) {
        return Some(format!("class:{}", cls));
    }
    if FN_PY.with(|f| f.borrow().iter().any(|k| k == name)) {
        return Some("pyobj".into());
    }
    None
}

fn conv_ann_assign(b: &mut FnB, st: &Val) {
    let name = st.get(1).str_of();
    let init = st.get(2);
    let in_fn = IN_FN.with(|v| *v.borrow());
    let mut reusing_fn = false;
    if in_fn {
        if let Some(existing) = existing_fn_slot_kind(&name) {
            let req = ann_slot_kind(&st.get(3));
            if req.as_deref() != Some(existing.as_str()) {
                if ann_needs_second_slot(&name, &st.get(3)) {
                    bail("annotating a pyobj parameter or local, or a list or dict local as a scalar: a second slot this emitter has no name for");
                }
                bail(&format!(
                    "re-annotating local '{}' from {} to {}",
                    name, existing, req.unwrap_or_else(|| "?".into())));
            }
            if is_local_i(&name) || is_local_f(&name) || is_local_s(&name)
                || is_local_b(&name) || fn_ty_of(&name).is_some() {
                let reassignment = Val::List(vec![
                    Val::Str("assign".into()), Val::Str(name), init]);
                conv_assign(b, &reassignment);
                return;
            }
            reusing_fn = true;
        }
    }
    if in_fn && !reusing_fn && ann_needs_second_slot(&name, &st.get(3)) {
        // the name is a pyobj parameter or local, or a list / dict local
        // annotated as a scalar: from here on it is a slot of the new
        // kind - a second slot under a new name, the old value converted
        // (the Python plane does that). This emitter has no name for a
        // second slot: it declared the same local name twice and read
        // the old slot under the new kind (a pyobj box handed to
        // rawstr_concat) - C clang rejects the module. Refused by name
        bail("annotating a pyobj parameter or local, or a list or dict local as a scalar: a second slot this emitter has no name for");
    }
    if in_fn && st.get(3).head() == "subscript"
        && st.get(3).get(1).get(1).str_of() == "list" {
        // function-local list: alloca + rawlist_new + store
        let elem0 = st.get(3).get(2).get(1).str_of();
        let elem = if elem0 == "Json" { "json".to_string() } else { elem0 };
        if !is_class(&elem) && elem != "int" && elem != "str"
            && elem != "float" && elem != "json" { bail("local list elem"); }
        if !reusing_fn {
            FN_ALLOCAS.with(|f| f.borrow_mut().push((name.clone(), "list".into())));
            FN_L.with(|l| l.borrow_mut().push((name.clone(), elem.clone())));
        }
        let c = if init.head() == "list" {
            if init.get(1).items().is_empty() {
                let c = b.nx();
                b.line(format!("  %\"{}\" = call i8* @\"rawlist_new\"(i64 8)", c));
                format!("%\"{}\"", c)
            } else {
                if elem != "str" { bail("local list literal elem"); }
                emit_raw_str_list(b, &init)
            }
        } else {
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let v = eval_mod(b, &init, &fs);
            match v {
                Typed::Inst(r) | Typed::Str(r) => r,
                Typed::Pyo(r) | Typed::PStr(r) => {
                    // a dynamic answer of the annotated element kind is
                    // unboxed to THAT kind (the Python plane's _unbox
                    // dispatches the same way): the str conversion was
                    // used for every list, so `ys: list[int] = get([7])`
                    // read int elements as pointers (a run-time
                    // "TypeError: expected str")
                    let conv = if elem == "str" {
                        "pylist_to_rawlist_str"
                    } else if elem == "float" {
                        "pylist_to_rawlist_f64"
                    } else {
                        "pylist_to_rawlist"
                    };
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"{}\"({{i32, i8*}}* {})",
                        c, conv, r));
                    format!("%\"{}\"", c)
                }
                _ => bail("local list init"),
            }
        };
        b.silent();
        b.line(format!("  store i8* {}, i8** %\"{}\"", c, name));
        return;
    }
    if IN_FN.with(|v| *v.borrow()) && st.get(3).head() == "subscript"
        && st.get(3).get(1).get(1).str_of() == "dict"
        && init.head() != "dict" {
        // dict-typed ann_assign bound to an existing dict expression:
        // REFERENCE bind (python-plane semantics - dicts share pointers
        // on assignment), not a fresh allocation. Registers the local in
        // the dict slot tables, then stores the RHS's raw pointer.
        let tp = st.get(3).get(2);
        let tv = tp.items().get(1).cloned().unwrap_or(Val::Null);
        let vty = tv_valtype(&tv);
        if !reusing_fn {
            FN_ALLOCAS.with(|f| f.borrow_mut().push((name.clone(), "list".into())));
            DCT_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
            DCT_KEYS.with(|m| m.borrow_mut().push((name.clone(), vty)));
            let va = match &tv { Val::List(vs) if vs.len() == 2 =>
                vs[1].get(1).str_of(), _ => String::new() };
            DCT_VALS.with(|m| m.borrow_mut().push((name.clone(), va)));
            FN_D.with(|f| f.borrow_mut().push(name.clone()));
        }
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let dv = eval_mod(b, &init, &fs);
        let r = match dv {
            Typed::Inst(r) | Typed::Str(r) => r,
            Typed::Pyo(obj) => {
                // a dynamic value: unboxed into the annotated kind (the
                // Python plane's _unbox -> pydict_to_rawdict_*; the raw
                // str converter this used to take read the box as a
                // string, so a legal program panicked at run time)
                if !dyn_unbox_is_fresh(&init) {
                    bail("dict reference bind: the dynamic value may be the \
                          container of a name, and this oracle has no analysis \
                          that follows the copy the unbox makes of it");
                }
                let sig = format!(
                    "dict:{}{}",
                    match dct_key_ty(&name).as_str() {
                        "int" => "i", _ => "s" },
                    match dct_val_ty(&name).as_str() {
                        "int" => "i", "float" => "f", "str" => "s",
                        _ => bail("dict reference bind: dict[str, Json]") });
                let conv = match dict_unbox_fn(&sig) {
                    Some(c) => c,
                    None => bail("dict reference bind kind"),
                };
                let u = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"{}\"({{i32, i8*}}* {})", u, conv, obj));
                format!("%\"{}\"", u)
            }
            Typed::PStr(_) => bail("dict reference bind from a str value"),
            Typed::I64(_) | Typed::F64(_) | Typed::Bool(_) =>
                bail("dict reference bind rhs"),
        };
        b.silent();
        b.line(format!("  store i8* {}, i8** %\"{}\"", r, name));
        return;
    }
    if IN_FN.with(|v| *v.borrow()) && st.get(3).head() == "subscript"
        && st.get(3).get(1).get(1).str_of() == "dict" {
        // function-local dict: alloca + rawdict_new + per-entry sets off
        // the fresh dict + store (jsonparse_json parse_object o evidence
        // for the empty init; u23/u24 for the entries). The alloca RECORD
        // registers after the entries - a literal's key views allocate
        // first, then the target slot (u23 prologue order)
        let tp = st.get(3).get(2);
        let tv = tp.items().get(1).cloned().unwrap_or(Val::Null);
        let vty = tv_valtype(&tv);
        if !reusing_fn {
            DCT_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
            DCT_KEYS.with(|m| m.borrow_mut().push((name.clone(), vty)));
            let va = match &tv { Val::List(vs) if vs.len() == 2 =>
                vs[1].get(1).str_of(), _ => String::new() };
            DCT_VALS.with(|m| m.borrow_mut().push((name.clone(), va)));
            FN_D.with(|f| f.borrow_mut().push(name.clone()));
        }
        let c = b.nx();
        b.line(format!("  %\"{}\" = call i8* @\"rawdict_new\"()", c));
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let n_at = |n: &str| format!("%\"{}\"", n);
        let c_ref = format!("%\"{}\"", c);
        for pair in init.get(1).items() {
            emit_dict_literal_entry(b, &pair, &c_ref,
                dct_key_ty(&name) == "str", &dct_val_ty(&name),
                true, &n_at, &n_at, &fs);
        }
        if !reusing_fn {
            FN_ALLOCAS.with(|f| f.borrow_mut().push((name.clone(), "list".into())));
        }
        b.silent();
        b.line(format!("  store i8* %\"{}\", i8** %\"{}\"", c, name));
        return;
    }
    if IN_FN.with(|v| *v.borrow()) && st.get(3).head() == "name" {
        // function-local binding: record the alloca, typed init store
        let t = st.get(3).get(1).str_of();
        if t == "strbuf" {
            // strbuf local: plain alloca (NO null store, no silence),
            // reference semantics - the pointer is shared as-is. The
            // alloca RECORD registers after the RHS eval (the u10
            // convention: view-producing inits allocate their views
            // first, then the target slot - x2 prologue)
            if !reusing_fn {
                FN_SBUF.with(|y| y.borrow_mut().push(name.clone()));
            }
            let fs2 = F_SLOTS.with(|f| f.borrow().clone());
            let v = eval_mod(b, &init, &fs2);
            let r = to_raw(b, v);
            if !reusing_fn {
                FN_ALLOCAS.with(|f| f.borrow_mut().push((name.clone(), "buf".into())));
            }
            // every buf declaration closes with ONE silent before
            // the store (probe make .7 and user_main .5)
            b.silent();
            b.line(format!("  store i8* {}, i8** %\"{}\"", r, name));
            return;
        }
        if t == "str" {
            // str local: alloca (null in splice), free-old + store.
            // The alloca RECORD registers after the RHS eval: a
            // view-producing init (d.pop/get/setdefault key views) makes
            // the py twin allocate the view first, then the target slot
            // (u10 prologue order)
            FN_S.with(|y| y.borrow_mut().push(name.clone()));
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            SLICE_NO_COPY.with(|c| *c.borrow_mut() = true);
            refuse_instance_operand(&init, "str slot init");
            let v = eval_mod(b, &init, &fs);
            SLICE_NO_COPY.with(|c| *c.borrow_mut() = false);
            let r = to_raw_alias(b, v, init.head() == "name" || borrows_dict_entry(&init));
            FN_ALLOCAS.with(|f| f.borrow_mut().push((name.clone(), "str".into())));
            b.silent(); // value conversion slot (calc: .4 -> .6)
            TEMP_STRS.with(|t| t.borrow_mut().retain(|x| x != &r));
            let oldr = b.nx();
            b.line(format!(
                "  %\"{}\" = load i8*, i8** %\"{}\"", oldr, name));
            b.silent();
            b.line(format!(
                "  call void @\"rawstr_free\"(i8* %\"{}\")", oldr));
            b.silent();
            b.line(format!("  store i8* {}, i8** %\"{}\"", r, name));
            return;
        }
        if t == "bool" {
            if is_local_b(&name) { bail("dup bool local"); }
            let r = if init.head() == "const"
                && matches!(init.get(1), Val::Bool(_)) {
                matches!(&init.items()[1], Val::Bool(v) if *v).to_string()
            } else if init.head() == "and" || init.head() == "or" {
                emit_sc(b, &init, false)
            } else { eval_ordered_bool(b, &init) };
            // the alloca joins the entry batch AFTER the RHS's own entry
            // allocations (sc_result, views): the py twin declares the
            // local once the value exists
            FN_ALLOCAS.with(|f| f.borrow_mut().push((name.clone(), "bool".into())));
            FN_B.with(|y| y.borrow_mut().push(name.clone()));
            b.silent();
            b.line(format!("  store i1 {}, i1* %\"{}\"", r, name));
            return;
        }
        if is_obj_annotation(&t) {
            if !reusing_fn {
                FN_ALLOCAS.with(|f| f.borrow_mut().push((name.clone(), "pyobj".into())));
                FN_PY.with(|f| f.borrow_mut().push(name.clone()));
                PY_SLOTS.with(|s| s.borrow_mut().push(name.clone()));
            }
            let k = infer_py_kind(&init).or_else(|| match t.as_str() {
                "list" | "tuple" => Some("seq"),
                "dict" => Some("dict"),
                "set" => Some("set"),
                _ => None,
            });
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let v = eval_mod(b, &init, &fs);
            let r = to_pyobj(b, v);
            revive_comp_dead(&name);
            set_py_kind(&name, k);
            b.silent();
            b.line(format!(
                "  store {{i32, i8*}}* {}, {{i32, i8*}}** %\"{}\"", r, name));
            return;
        }
        if t != "int" && t != "float" {
            if is_class(&t) {
                // instance local: storage typed by the init expr
                if fn_ty_of(&name).is_some() { bail("dup inst local"); }
                let fs = F_SLOTS.with(|f| f.borrow().clone());
                let v = eval_mod(b, &init, &fs);
                match v {
                    Typed::Inst(r) => {
                        FN_ALLOCAS.with(|f| f.borrow_mut()
                            .push((name.clone(), "i8*".into())));
                        FN_TY.with(|y| y.borrow_mut()
                            .push((name.clone(), t.clone())));
                        FN_STOR.with(|y| y.borrow_mut()
                            .push((name.clone(), "i8*".into())));
                        b.silent();
                        b.line(format!(
                            "  store i8* {}, i8** %\"{}\"", r, name));
                    }
                    Typed::I64(r) => {
                        FN_ALLOCAS.with(|f| f.borrow_mut()
                            .push((name.clone(), "i64".into())));
                        FN_TY.with(|y| y.borrow_mut()
                            .push((name.clone(), t.clone())));
                        FN_STOR.with(|y| y.borrow_mut()
                            .push((name.clone(), "i64".into())));
                        b.silent();
                        b.line(format!(
                            "  store i64 {}, i64* %\"{}\"", r, name));
                    }
                    _ => bail("inst local init"),
                }
                return;
            }
            bail(&format!("local type {} in {}: {:?}", t,
                CUR_FN.with(|f| f.borrow().clone()), st));
        }
        if is_local_i(&name) || is_local_f(&name) {
            bail(&format!("dup local {} in {}", name,
                CUR_FN.with(|f| f.borrow().clone())));
        }
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_mod(b, &init, &fs);
        // the alloca joins the entry batch AFTER the RHS's own entry
        // allocations - the Python twin declares the local once the
        // value exists (the g7 probe's view/alloca interleaving)
        FN_ALLOCAS.with(|f| f.borrow_mut().push((name.clone(), t.to_string())));
        if t == "float" {
            let r = to_f64(b, v);
            b.silent();
            b.line(format!("  store double {}, double* %\"{}\"", r, name));
            FN_F.with(|f| f.borrow_mut().push(name.clone()));
        } else {
            let r = match &v {
                Typed::I64(r) => r.clone(),
                Typed::Pyo(p) => {
                    let u = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i64 @\"unbox_int\"({{i32, i8*}}* {})",
                        u, p));
                    format!("%\"{}\"", u)
                }
                _ => bail("local init type"),
            };
            b.silent();
            b.line(format!("  store i64 {}, i64* %\"{}\"", r, name));
            FN_I.with(|f| f.borrow_mut().push(name.clone()));
        }
        return;
    }
    // Module-level re-annotation: if the global already exists, the new
    // annotation must match its existing slot kind (otherwise bail loudly
    // instead of emitting a duplicate global or storing the wrong type).
    // When the kind matches, reuse the existing global declaration.
    let reusing = if let Some(existing) = existing_mod_slot_kind(&name) {
        let req = ann_slot_kind(&st.get(3));
        if req.as_deref() != Some(existing.as_str()) {
            bail(&format!(
                "re-annotating module global '{}' from {} to {}",
                name, existing, req.unwrap_or_else(|| "?".into())));
        }
        true
    } else {
        false
    };
    if st.get(3).head() == "subscript"
        && st.get(3).get(1).get(1).str_of() == "dict" {
        let tp = st.get(3).get(2);
        let tv = tp.items().get(1).cloned().unwrap_or(Val::Null);
        let ok_types = tp.head() == "tuple"
            && matches!(&tv, Val::List(vs) if vs.len() == 2
                && vs.iter().all(|v| ["int", "str", "float", "Json"].contains(&v.get(1).str_of().as_str())));
        if !ok_types { bail("dict elem types"); }
        let vty = tv_valtype(&tv);
        // dict[str,Json]: the VALUE annotation (second tuple member)
        let val_ann = match &tv { Val::List(vs) if vs.len() == 2 =>
            vs[1].get(1).str_of(), _ => String::new() };
        if init.head() == "call" && val_ann == "Json" {
            // dict[str,Json] = json_dict(x): unwrap the tagged dict pointer
            // into the raw dict global (jsonparse_json main o)
            if !reusing {
                DCT_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                DCT_KEYS.with(|m| m.borrow_mut().push((name.clone(), vty)));
                DCT_VALS.with(|m| m.borrow_mut().push((name.clone(), val_ann.clone())));
            }
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let v = eval_mod(b, &init, &fs);
            let r = match v {
                Typed::Inst(r) | Typed::Str(r) => r,
                _ => bail("json_dict init"),
            };
            b.silent();
            b.line(format!("  store i8* {}, i8** @\"{}\"", r, name));
            if !reusing { tail_push(format!("@\"{}\" = global i8* null", name)); }
            return;
        }
        if init.head() != "dict" {
            bail("dict init");
        }
        if !reusing {
            DCT_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
            DCT_KEYS.with(|m| m.borrow_mut().push(
                (name.clone(), tv_valtype(&tv))));
            let va2 = match &tv { Val::List(vs) if vs.len() == 2 =>
                vs[1].get(1).str_of(), _ => String::new() };
            DCT_VALS.with(|m| m.borrow_mut().push((name.clone(), va2)));
        }
        let c = b.nx();
        b.line(format!("  %\"{}\" = call i8* @\"rawdict_new\"()", c));
        // non-empty literals: per-entry value-convert -> key -> view ->
        // set off the fresh dict (t2/t9/u25-u27); the store lands after
        // the last entry
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let n_at = |n: &str| format!("@\"{}\"", n);
        let c_ref = format!("%\"{}\"", c);
        for pair in init.get(1).items() {
            emit_dict_literal_entry(b, &pair, &c_ref,
                dct_key_ty(&name) == "str", &dct_val_ty(&name),
                true, &n_at, &n_at, &fs);
        }
        b.silent();
        b.line(format!("  store i8* %\"{}\", i8** @\"{}\"", c, name));
        if !reusing { tail_push(format!("@\"{}\" = global i8* null", name)); }
    } else if st.get(3).head() == "subscript"
        && st.get(3).get(1).get(1).str_of() == "list" {
        let elem0 = st.get(3).get(2).get(1).str_of();
        let elem = if elem0 == "Json" { "json".to_string() } else { elem0 };
        if elem != "int" && elem != "float" && elem != "str" && elem != "json"
            && !is_class(&elem) && !is_enum(&elem) {
            bail("list elem type");
        }
        if !reusing {
            LST_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
            LST_ELEM.with(|m| m.borrow_mut().push((name.clone(), elem.clone())));
        }
        if init.head() == "list" {
            // [] literal, [v] * n fill loop, or non-empty literal
            let elems = init.items().get(1).cloned().unwrap_or(Val::Null);
            if matches!(&elems, Val::List(v) if v.is_empty()) {
                let c = b.nx();
                b.line(format!("  %\"{}\" = call i8* @\"rawlist_new\"(i64 8)", c));
                b.silent();
                b.line(format!("  store i8* %\"{}\", i8** @\"{}\"", c, name));
            } else if let Val::List(vs) = &elems {
                // non-empty literal: new + per-element eval + push
                let c = b.nx();
                b.line(format!("  %\"{}\" = call i8* @\"rawlist_new\"(i64 8)", c));
                let fs = F_SLOTS.with(|f| f.borrow().clone());
                for el in vs.iter() {
                    let v = eval_mod(b, el, &fs);
                    if elem == "float" {
                        let r = to_f64(b, v);
                        let ib = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast double {} to i64", ib, r));
                        let pu = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i64 @\"rawlist_push\"(i8* %\"{}\", i64 %\"{}\")",
                            pu, c, ib));
                    } else if elem == "str" {
                        // str elements: to_raw + rawlist_str_push; the
                        // coercion temp is NOT freed - the Python twin's
                        // literal builder leaks it too (byte-aligned)
                        let r = to_raw(b, v);
                        let pu = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i64 @\"rawlist_str_push\"(i8* %\"{}\", i8* {})",
                            pu, c, r));
                    } else {
                        let Typed::I64(r) = v else { bail("elem type") };
                        let pu = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i64 @\"rawlist_push\"(i8* %\"{}\", i64 {})",
                            pu, c, r));
                    }
                }
                b.silent();
                b.line(format!("  store i8* %\"{}\", i8** @\"{}\"", c, name));
            } else { bail("list init"); }
        } else if init.head() == "*" {
            emit_fill(b, &name, &init.get(1), &init.get(2));
        } else if elem == "json" && init.head() == "call" {
            // list[Json] = json_list(x): unwrap the tagged list pointer
            // into the raw list global (jsonparse_json main items)
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let v = eval_mod(b, &init, &fs);
            let r = match v {
                Typed::Inst(r) | Typed::Str(r) => r,
                _ => bail("json_list init"),
            };
            b.silent();
            b.line(format!("  store i8* {}, i8** @\"{}\"", r, name));
        } else {
                // call/expression init: the raw list passes its pointer;
                // a boxed str-list converts via pylist_to_rawlist_str
                // (parts = s.split(" ") evidence)
                let fs = F_SLOTS.with(|f| f.borrow().clone());
                let v = eval_mod(b, &init, &fs);
                let r = match &v {
                    Typed::Inst(r) | Typed::Str(r) => r.clone(),
                    Typed::Pyo(_) | Typed::PStr(_) => {
                        if elem != "str" { bail("list call init"); }
                        let py = to_pyobj(b, v);
                        let cc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"pylist_to_rawlist_str\"({{i32, i8*}}* {})",
                            cc, py));
                        format!("%\"{}\"", cc)
                    }
                    _ => bail("list call init"),
                };
                b.silent();
                b.line(format!("  store i8* {}, i8** @\"{}\"", r, name));
            }
        if !reusing { tail_push(format!("@\"{}\" = global i8* null", name)); }
    } else {
        let anno = st.get(3).get(1).str_of();
        if anno == "Json" {
            // Json module binding: i8* global holding the tagged block
            // pointer (jsonparse_json main data evidence)
            if !reusing {
                JSON_SLOTS.with(|sl| sl.borrow_mut().push(name.clone()));
                tail_push(format!("@\"{}\" = global i8* null", name));
            }
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let v = eval_mod(b, &init, &fs);
            let r = match v {
                Typed::Inst(r) | Typed::Str(r) => r,
                _ => bail("json init"),
            };
            b.silent();
            b.line(format!("  store i8* {}, i8** @\"{}\"", r, name));
            return;
        }
        if anno == "str" {
            if !reusing { STR_SLOTS.with(|sl| sl.borrow_mut().push(name.clone())); }
            // the literal test must include the head: a NAME node is
            // ["name", "v"], whose second item is a Val::Str too. It
            // fell through to the literal arm, and `s: str = v` stored
            // the string "v" (the variable's NAME) - accepted but wrong
            // bytes, where the python plane copies v's value
            if !(init.head() == "const"
                 && matches!(&init.items().get(1), Some(Val::Str(_)))) {
                // call/expr init: no init constant (doc = input());
                // slice inits keep the slice's own buffer (no copy).
                // The global declaration lands AFTER the init
                // evaluation - the Python twin declares the module
                // global once the value exists, so strings the init
                // interns precede it in the tail (join_concat probe
                // evidence)
                SLICE_NO_COPY.with(|c| *c.borrow_mut() = true);
                refuse_instance_operand(&init, "str slot init");
                let fsx = F_SLOTS.with(|f| f.borrow().clone());
                let v = eval_mod(b, &init, &fsx);
                if !reusing { tail_push(format!("@\"{}\" = global i8* null", name)); }
                let r = to_raw_alias(b, v, init.head() == "name" || borrows_dict_entry(&init));
                let oldr = b.nx();
                b.line(format!(
                    "  %\"{}\" = load i8*, i8** @\"{}\"", oldr, name));
                b.silent();
                b.line(format!(
                    "  call void @\"rawstr_free\"(i8* %\"{}\")", oldr));
                b.silent();
                b.line(format!(
                    "  store i8* {}, i8** @\"{}\"", r, name));
                return;
            }
            let text = match &init.items()[1] { Val::Str(v) => v.clone(),
                                                _ => String::new() };
            let gname = add_str(&text);
            let g = b.nx();
            let blen = text.len();
            b.line(format!(
                "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                g, blen + 1, blen + 1, gname));
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"create_str\"(i8* %\"{}\", i32 {})",
                c, g, blen));
            let pr = b.nx();
            b.line(format!(
                "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* %\"{}\")",
                pr, c));
            let old = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", old, name));
            b.silent();
            b.line(format!("  call void @\"rawstr_free\"(i8* %\"{}\")", old));
            b.silent();
            b.line(format!("  store i8* %\"{}\", i8** @\"{}\"", pr, name));
            if !reusing { tail_push(format!("@\"{}\" = global i8* null", name)); }
        } else if anno == "float" {
            if !reusing { F_SLOTS.with(|f| f.borrow_mut().push(name.clone())); }
            // the global ALWAYS declares 0x0 and the value stores in
            // main (SOLAR_MASS convention; the const-folded decl was
            // accepted-but-divergent bytes - v7 probe)
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let v = eval_mod(b, &init, &fs);
            let r = to_f64(b, v);
            if !reusing {
                tail_push(format!("@\"{}\" = global double {}",
                                  name, double_bits(0.0)));
            }
            b.silent();
            b.line(format!("  store double {}, double* @\"{}\"",
                           r, name));
        } else if is_class(&anno) {
            // module-level instance global: the ctor evals to an Inst
            // pointer (malloc + field stores inside the ctor arm); the
            // i8* slot owns it (the g2 probe)
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let v = eval_mod(b, &init, &fs);
            let ptr = match &v {
                Typed::Inst(r) => r.clone(),
                _ => bail("instance init"),
            };
            if !reusing {
                GLOBAL_TY.with(|t| t.borrow_mut()
                    .push((name.clone(), anno.clone())));
                tail_push(format!("@\"{}\" = global i8* null", name));
            }
            b.silent();
            b.line(format!("  store i8* {}, i8** @\"{}\"", ptr, name));
        } else if is_obj_annotation(&anno) {
            // the object global holds the pyobj DIRECTLY ({i32,i8*}*):
            // the init converts through the dynamic layer - a const str
            // is create_str (no pystr_to_rawstr), an int create_int
            // (w1/w2 probes); the global decl lands in the tail
            let k = infer_py_kind(&init).or_else(|| match anno.as_str() {
                "list" | "tuple" => Some("seq"),
                "dict" => Some("dict"),
                "set" => Some("set"),
                _ => None,
            });
            if !reusing { PY_SLOTS.with(|t| t.borrow_mut().push(name.clone())); }
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let v = eval_mod(b, &init, &fs);
            let r = to_pyobj(b, v);
            revive_comp_dead(&name);
            set_py_kind(&name, k);
            b.silent();
            b.line(format!(
                "  store {{i32, i8*}}* {}, {{i32, i8*}}** @\"{}\"", r, name));
            if !reusing {
                tail_push(format!("@\"{}\" = global {{i32, i8*}}* null", name));
            }
        } else {
            // int binding: rhs eval first, then slot + global + store
            // (spectral: rhs-created strings number before the slot)
            if init.head() == "const" && matches!(init.get(1), Val::Int(_)) {
                if !reusing { tail_push(format!("@\"{}\" = global i64 0", name)); }
                b.silent();
                b.line(format!("  store i64 {}, i64* @\"{}\"",
                               init.get(1).int_of(), name));
            } else if init.head() == "name"
                && declared_global_ty(&init.get(1).str_of()).as_deref() == Some("i64") {
                let src = init.get(1).str_of();
                let l = b.nx();
                b.line(format!("  %\"{}\" = load i64, i64* @\"{}\"", l, src));
                if !reusing { tail_push(format!("@\"{}\" = global i64 0", name)); }
                b.silent();
                b.line(format!("  store i64 %\"{}\", i64* @\"{}\"", l, name));
            } else {
                let fs = F_SLOTS.with(|f| f.borrow().clone());
                let v = eval_mod(b, &init, &fs);
                let r = match &v {
                    Typed::I64(r) => r.clone(),
                    // a boxed int result (the 1-arg dict get phi): the
                    // Python twin unboxes at the coercion boundary
                    Typed::Pyo(p) => {
                        let u = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i64 @\"unbox_int\"({{i32, i8*}}* {})",
                            u, p));
                        format!("%\"{}\"", u)
                    }
                    _ => bail("ann_assign type"),
                };
                if !reusing { tail_push(format!("@\"{}\" = global i64 0", name)); }
                b.silent();
                b.line(format!("  store i64 {}, i64* @\"{}\"", r, name));
            }
        }
    }
}

fn conv_str_list_decl(b: &mut FnB, name: &str, rhs: &Val) {
    let c = b.nx();
    b.line(format!("  %\"{}\" = call i8* @\"rawlist_new\"(i64 8)", c));
    let fs = F_SLOTS.with(|f| f.borrow().clone());
    for el in rhs.get(1).items() {
        let v = eval_mod(b, &el, &fs);
        let r = to_raw(b, v);
        let p = b.nx();
        b.line(format!(
            "  %\"{}\" = call i64 @\"rawlist_str_push\"(i8* %\"{}\", i8* {})",
            p, c, r));
        maybe_free_owned(b, &r);
    }
    if IN_FN.with(|v| *v.borrow()) {
        FN_ALLOCAS.with(|f| f.borrow_mut().push((name.to_string(), "list".into())));
        FN_L.with(|f| f.borrow_mut().push((name.to_string(), "str".into())));
        b.silent();
        b.line(format!("  store i8* %\"{}\", i8** %\"{}\"", c, name));
    } else {
        tail_push(format!("@\"{}\" = global i8* null", name));
        LST_SLOTS.with(|f| f.borrow_mut().push(name.to_string()));
        LST_ELEM.with(|f| f.borrow_mut().push((name.to_string(), "str".into())));
        b.silent();
        b.line(format!("  store i8* %\"{}\", i8** @\"{}\"", c, name));
    }
}

// plain assign: float/str paths keep their shapes; int target stores the
// evaluated rhs; an UNDECLARED name auto-registers a global + slot AFTER
// the rhs eval (fannkuch k/tmp/j evidence)
// the i8* of an attribute store's base. A module-level instance global
// (class in GLOBAL_TY) is loaded straight from its slot: eval_mod has no
// arm for such a name and answered an int load of its own. Emitted AFTER
// the value conversion, as the Python twin orders it.
fn module_inst_base(b: &mut FnB, node: &Val, base_global: bool) -> Option<String> {
    if base_global {
        let l = b.nx();
        b.line(format!(
            "  %\"{}\" = load i8*, i8** @\"{}\"", l, node.get(1).str_of()));
        return Some(format!("%\"{}\"", l));
    }
    match eval_mod(b, node, &F_SLOTS.with(|f| f.borrow().clone())) {
        Typed::Inst(r) | Typed::Str(r) => Some(r),
        _ => None,
    }
}

fn conv_assign(b: &mut FnB, st: &Val) {
    if st.get(1).head() == "attribute" {
        let target = st.get(1);
        // a module-level instance global carries its class in GLOBAL_TY
        // (a function-local one in FN_TY): `c.x = 5` at module level
        let base_node = target.get(1);
        let base_global = base_node.head() == "name"
            && global_ty_of(&base_node.get(1).str_of()).is_some();
        let cls = expr_class(&base_node)
            .or_else(|| if base_global {
                global_ty_of(&base_node.get(1).str_of())
            } else { None })
            .unwrap_or_else(|| bail("attribute assign class"));
        let fields = class_fields(&cls)
            .unwrap_or_else(|| bail("attribute assign fields"));
        let fld = target.get(2).str_of();
        let (off, fty) = fields.iter().position(|(f, _)| f == &fld)
            .map(|i| ((i * 8) as i64, fields[i].1.clone()))
            .unwrap_or_else(|| bail("attribute assign field"));
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_mod(b, &st.get(2), &fs);
        if let Some(cls) = instance_class_of(&st.get(2)) {
            // an instance goes into a field of its own class only: into an
            // int field its pointer was stored (invalid IR), into a str
            // field copied as a string
            if fty != cls {
                bail(&format!(
                    "attribute assign: a '{}' instance into a field of type '{}'",
                    cls, fty));
            }
        }
        if fty == "str" {
            // one copy, after the base load: the field owns its buffer
            // (RAWSTR->RAWSTR assignment eagerly copies - the Python
            // plane's _coerce). The old shape copied twice (copy 1
            // leaked; selfhost/ir_interp.si's err stores exposed it).
            let r = to_raw(b, v);
            let base = module_inst_base(b, &base_node, base_global)
                .unwrap_or_else(|| bail("attribute assign base"));
            let cp2 = b.nx();
            b.line(format!(
                "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp2, r));
            let gp = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr i8, i8* {}, i64 {}", gp, base, off));
            let bc = b.nx();
            b.line(format!("  %\"{}\" = bitcast i8* %\"{}\" to i8**", bc, gp));
            let old = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", old, bc));
            b.silent();
            b.line(format!("  call void @\"rawstr_free\"(i8* %\"{}\")", old));
            b.silent();
            b.line(format!("  store i8* %\"{}\", i8** %\"{}\"", cp2, bc));
            return;
        }
        let r = match v {
            Typed::I64(r) if is_enum(&fty) || fty == "int" => r,
            Typed::Bool(r) if fty == "bool" => r,
            Typed::F64(r) if fty == "float" => r,
            Typed::Inst(r) | Typed::Str(r) => r,
            Typed::I64(r) => {
                let pt = b.nx();
                b.line(format!("  %\"{}\" = inttoptr i64 {} to i8*", pt, r));
                format!("%\"{}\"", pt)
            }
            _ => bail("attribute assign value"),
        };
        let base = module_inst_base(b, &base_node, base_global)
            .unwrap_or_else(|| bail("attribute assign base"));
        let gp = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr i8, i8* {}, i64 {}", gp, base, off));
        let ll = if fty == "bool" { "i1" }
                 else if fty == "float" { "double" }
                 else if is_enum(&fty) || fty == "int" { "i64" } else { "i8*" };
        let bc = b.nx();
        b.line(format!("  %\"{}\" = bitcast i8* %\"{}\" to {}*", bc, gp, ll));
        b.silent();
        b.line(format!("  store {} {}, {}* %\"{}\"", ll, r, ll, bc));
        return;
    }
    let name = st.get(1).str_of();
    let rhs = st.get(2);
    // Assignment makes a name local. A name this function assigns that
    // has no local slot yet is being declared by this store, even when a
    // module global of that name exists - the store must not land in
    // the global (`xs = [1]` at module level and `xs = [2, 3]` in a
    // function left len(xs) == 2 at module level). It takes the
    // auto-declaration arms, which know about functions.
    let shadow = IN_FN.with(|v| *v.borrow())
        && !is_fn_local(&name)
        && FN_ASSIGNED.with(|f| f.borrow().iter().any(|x| x == &name));
    if IN_FN.with(|v| *v.borrow()) && (is_local_i(&name) || is_local_f(&name)) {
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_mod(b, &rhs, &fs);
        if is_local_f(&name) {
            let r = to_f64(b, v);
            b.silent();
            b.line(format!("  store double {}, double* %\"{}\"", r, name));
        } else {
            let Typed::I64(r) = v else { bail("local assign type") };
            b.silent();
            b.line(format!("  store i64 {}, i64* %\"{}\"", r, name));
        }
        return;
    }
    let is_f = F_SLOTS.with(|f| f.borrow().iter().any(|x| x == &name));
    let is_s = STR_SLOTS.with(|s| s.borrow().iter().any(|x| x == &name));
    if is_f && !shadow {
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_mod(b, &rhs, &fs);
        let r = to_f64(b, v);
        b.silent();
        b.line(format!("  store double {}, double* @\"{}\"", r, name));
    } else if is_local_b(&name) {
        // bool local: const True/False direct, and/or via sc+unbox
        if rhs.head() == "const" && matches!(rhs.get(1), Val::Bool(_)) {
            let v = matches!(&rhs.items()[1], Val::Bool(v) if *v);
            b.silent();
            b.line(format!("  store i1 {}, i1* %\"{}\"", v, name));
        } else {
            let rhs2 = st.get(2);
            let r = if rhs2.head() == "and" || rhs2.head() == "or" {
                emit_sc(b, &rhs2, false) // assignment: unbox_bool
            } else { eval_ordered_bool(b, &rhs2) };
            b.silent();
            b.line(format!("  store i1 {}, i1* %\"{}\"", r, name));
        }
    } else if is_py(&name) && !shadow {
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_mod(b, &rhs, &fs);
        let dk = container_kind(&rhs);
        if let (true, Some(k)) = (is_typed_container(&v), dk.as_ref()) {
            bail(&detach_bail(&rhs, k, &name));
        }
        let r = to_pyobj(b, v);
        revive_comp_dead(&name);
        set_py_kind(&name, infer_py_kind(&rhs));
        b.silent();
        b.line(format!(
            "  store {{i32, i8*}}* {}, {{i32, i8*}}** {}", r, py_slot(&name)));
    } else if fn_ty_of(&name).is_some() {
        // instance local store by storage type
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_mod(b, &rhs, &fs);
        // a typed container NAME into an instance slot: not an instance
        // (the Python planes refuse it or hold a detached copy) - never
        // its pointer in the instance slot
        let dk = container_kind(&rhs);
        if let (true, Some(k)) = (is_typed_container(&v), dk.as_ref()) {
            bail(&detach_bail(&rhs, k, &name));
        }
        let stor = inst_stor(&name).unwrap_or_else(|| "i64".into());
        match (v, stor.as_str()) {
            (Typed::Inst(r), "i8*") => {
                b.silent();
                b.line(format!("  store i8* {}, i8** %\"{}\"", r, name));
            }
            (Typed::Inst(r), _) => {
                let pt = b.nx();
                b.line(format!(
                    "  %\"{}\" = ptrtoint i8* {} to i64", pt, r));
                b.silent();
                b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", pt, name));
            }
            (Typed::I64(r), "i8*") => {
                let pt = b.nx();
                b.line(format!(
                    "  %\"{}\" = inttoptr i64 {} to i8*", pt, r));
                b.silent();
                b.line(format!("  store i8* %\"{}\", i8** %\"{}\"", pt, name));
            }
            (Typed::I64(r), _) => {
                b.silent();
                b.line(format!("  store i64 {}, i64* %\"{}\"", r, name));
            }
            _ => bail("inst assign type"),
        }
    } else if FN_L.with(|f| f.borrow().iter().any(|(k, _)| k == &name))
        && rhs.head() == "list"
        && matches!(&rhs.items().get(1), Some(Val::List(v)) if v.is_empty()) {
        // list local REASSIGNment to a fresh empty list (lit = [] after
        // a flush): new rawlist straight into the existing slot, no
        // alloca re-registration (probe p1: rawlist_new(8) + store)
        let c = b.nx();
        b.line(format!("  %\"{}\" = call i8* @\"rawlist_new\"(i64 8)", c));
        b.line(format!("  store i8* %\"{}\", i8** %\"{}\"", c, name));
        b.silent(); // discarded stmt-result slot (probe p1: .15+.16 before .17)
    } else if is_local_buf(&name) {
        // buf local reassignment (lit = strbuf()): the stmt-layer
        // null-result silent, then the ctor rhs, then a plain store
        // into the EXISTING slot - no alloca re-registration, no
        // null store (probe parse_fstring: silent .290, gep @"str."
        // .291, new_copy .292, store)
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_mod(b, &rhs, &fs);
        let r = to_raw(b, v);
        b.line(format!("  store i8* {}, i8** %\"{}\"", r, name));
        b.silent(); // discarded stmt-result slot (probe z6: .20 stmt, .21 pre-push)
    } else if shadow || (!is_s && !is_local_s(&name)
        && !is_declared(&name) && !is_local_i(&name)
        && !is_local_f(&name) && !is_local_b(&name)
        && !FN_L.with(|f| f.borrow().iter().any(|(k, _)| k == &name))
        && !is_py(&name)
        && fn_ty_of(&name).is_none()) {
        // Json subscript read: it = items[i] (list[Json]) or n1 = o["id"]
        // (dict[str,Json]). The element is an i64 slot bit-pattern; the
        // target auto-declares a Json slot and inttoptr's the bits
        // (jsonparse_json main evidence)
        if rhs.head() == "subscript" && rhs.get(1).head() == "name" {
            let bn = rhs.get(1).get(1).str_of();
            let is_json_elem =
                (LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &bn))
                    && lst_elem_ty(&bn) == "json")
                || (FN_L.with(|t| t.borrow().iter().any(|(k, e)|
                        k == &bn && e == "json")))
                || (DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &bn))
                    && dct_key_ty(&bn) == "str" && dct_val_is_json(&bn));
            if is_json_elem {
                // rhs (with its bounds-check panic string) is created
                // BEFORE the target binding, matching _convert_node ->
                // _declare_var order in the reference
                let fs = F_SLOTS.with(|f| f.borrow().clone());
                let v = eval_mod(b, &rhs, &fs);
                let Typed::I64(bits) = v else { bail("json subscript") };
                let pt = b.nx();
                b.line(format!(
                    "  %\"{}\" = inttoptr i64 {} to i8*", pt, bits));
                b.silent();
                if IN_FN.with(|v| *v.borrow()) {
                    // a function-local Json slot: a plain alloca (no
                    // initializer), stored straight away
                    FN_ALLOCAS.with(|f| f.borrow_mut()
                        .push((name.clone(), "i8*".into())));
                    FN_JSON.with(|t| t.borrow_mut().push(name.clone()));
                    b.line(format!(
                        "  store i8* %\"{}\", i8** %\"{}\"", pt, name));
                } else {
                    JSON_SLOTS.with(|sl| sl.borrow_mut().push(name.clone()));
                    tail_push(format!("@\"{}\" = global i8* null", name));
                    b.line(format!(
                        "  store i8* %\"{}\", i8** @\"{}\"", pt, name));
                }
                return;
            }
        }
        if rhs.head() == "list" && !rhs.get(1).items().is_empty()
            && rhs.get(1).items().iter().all(is_str_expr) {
            conv_str_list_decl(b, &name, &rhs);
            return;
        }
        // untyped container literals: dynamic pyobj (parse_array/object)
        if rhs.head() == "list" || rhs.head() == "dict" {
            let elems = rhs.items().get(1).cloned().unwrap_or(Val::Null);
            let empty = matches!(&elems, Val::List(v) if v.is_empty());
            if empty {
                let ctor = if rhs.head() == "list" { "create_list" }
                           else { "create_dict" };
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"{}\"()",
                    c, ctor));
                if IN_FN.with(|v| *v.borrow()) {
                    FN_ALLOCAS.with(|f| f.borrow_mut()
                        .push((name.clone(), "pyobj".into())));
                    PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                    FN_PY.with(|t| t.borrow_mut().push(name.clone()));
                    b.silent();
                    b.line(format!(
                        "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** %\"{}\"",
                        c, name));
                } else {
                    tail_push(format!(
                        "@\"{}\" = global {{i32, i8*}}* null", name));
                    PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                    b.silent();
                    b.line(format!(
                        "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** @\"{}\"",
                        c, name));
                }
                return;
            }
        }
        // w = vocab[k]: str-element read via copy_into; the destination
        // auto-declares (str global, or a function-local slot) BEFORE
        // the rhs (wordcount evidence)
        if rhs.head() == "subscript" && rhs.get(1).head() == "name" {
            let bn2 = rhs.get(1).get(1).str_of();
            if LST_SLOTS.with(|t| t.borrow().iter().any(|x| x == &bn2))
                && lst_elem_ty(&bn2) == "str" {
                let in_fn = IN_FN.with(|v| *v.borrow());
                if in_fn {
                    FN_ALLOCAS.with(|f| f.borrow_mut()
                        .push((name.clone(), "str".into())));
                    FN_S.with(|t| t.borrow_mut().push(name.clone()));
                } else {
                    tail_push(format!("@\"{}\" = global i8* null", name));
                    STR_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                }
                let slot = if in_fn { format!("%\"{}\"", name) }
                           else { format!("@\"{}\"", name) };
                let l = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", l, bn2));
                if in_fn {
                    // the new local's null-initializing store (emitted in
                    // the entry block, but created - and numbered - here)
                    b.silent();
                }
                let k = b.expr_i64(&rhs.get(2), &global_slot);
                let d = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** {}", d, slot));
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawlist_str_copy_into\"(i8* %\"{}\", i64 {}, i8* %\"{}\")",
                    c, l, k, d));
                b.silent();
                b.line(format!("  store i8* %\"{}\", i8** {}", c, slot));
                return;
            }
        }
        // auto-declared locals from typed rhs (ch = src[pos], start = pos)
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let slice_init = rhs.head() == "subscript" && rhs.get(2).head() == "slice";
        SLICE_NO_COPY.with(|c| *c.borrow_mut() = slice_init);
        let v = eval_mod(b, &rhs, &fs);
        SLICE_NO_COPY.with(|c| *c.borrow_mut() = false);
        // a typed list or dict NAME bound to a plain name is that container
        // itself: the Python planes give an unannotated name the typed
        // kind when its assignments all yield one (it shares the object).
        // A typed container FIELD bound to a dynamic name would be a
        // detached copy there - refused unless nothing can see the copy;
        // this oracle has no such analysis and refuses by name. (A typed
        // container value used to bind a pyobj name, the Python plane's
        // _box: the container pointer was read as a string by the
        // declaration below)
        let v = match &v {
            Typed::Inst(r) => {
                let ck = field_container_kind(&rhs);
                if let Some(k) = ck.as_ref() {
                    if rhs.head() != "name" {
                        bail(&detach_bail(&rhs, k, &name));
                    }
                }
                if ck.is_some() { v } else {
                    match box_container_expr(b, &rhs, r) {
                        Some(obj) => Typed::Pyo(obj),
                        None => v,
                    }
                }
            }
            Typed::Pyo(r) if rhs.head() == "call"
                && rhs.get(1).head() == "attribute"
                && rhs.get(1).get(2).str_of() == "join"
                && expr_class(&rhs.get(1).get(1)).is_none() => Typed::PStr(r.clone()),
            _ => v,
        };
        match v {
            Typed::Str(_) | Typed::PStr(_) => {
                if rhs.head() == "attribute" {
                    let obj = to_pyobj(b, v);
                    if IN_FN.with(|v| *v.borrow()) {
                        FN_ALLOCAS.with(|f| f.borrow_mut()
                            .push((name.clone(), "pyobj".into())));
                        FN_PY.with(|f| f.borrow_mut().push(name.clone()));
                        PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                        b.silent();
                        b.line(format!(
                            "  store {{i32, i8*}}* {}, {{i32, i8*}}** %\"{}\"", obj, name));
                    } else {
                        tail_push(format!(
                            "@\"{}\" = global {{i32, i8*}}* null", name));
                        PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                        b.silent();
                        b.line(format!(
                            "  store {{i32, i8*}}* {}, {{i32, i8*}}** @\"{}\"", obj, name));
                    }
                    return;
                }
                // `s = c` copied the instance block as a string
                refuse_instance_operand(&rhs, "str slot assignment");
                let r = to_raw_alias(b, v, rhs.head() == "name" || borrows_dict_entry(&rhs));
                // _declare_var null-stores every new RAWSTR local: one
                // silent slot between the rhs conversion and the old-value
                // load (probe lit / jsonparse out evidence). Module
                // context (main, IN_FN=false) declares a true global -
                // the int/float auto-decl precedent, so functions can
                // see the name (g-#10: the unconditional local broke
                // cross-function references and diverged from py)
                if IN_FN.with(|v| *v.borrow()) {
                    FN_ALLOCAS.with(|f| f.borrow_mut()
                        .push((name.clone(), "str".into())));
                    FN_S.with(|y| y.borrow_mut().push(name.clone()));
                    b.silent();
                    TEMP_STRS.with(|t| t.borrow_mut().retain(|x| x != &r));
                    let old = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** %\"{}\"", old, name));
                    b.silent();
                    b.line(format!(
                        "  call void @\"rawstr_free\"(i8* %\"{}\")", old));
                    b.silent();
                    b.line(format!("  store i8* {}, i8** %\"{}\"", r, name));
                } else {
                    tail_push(format!(
                        "@\"{}\" = global i8* null", name));
                    STR_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                    TEMP_STRS.with(|t| t.borrow_mut().retain(|x| x != &r));
                    let old = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** @\"{}\"", old, name));
                    b.silent();
                    b.line(format!(
                        "  call void @\"rawstr_free\"(i8* %\"{}\")", old));
                    b.silent();
                    b.line(format!("  store i8* {}, i8** @\"{}\"", r, name));
                }
            }
            Typed::F64(_) => {
                // float rhs auto-declares a float slot (mandelbrot/nbody)
                let r = to_f64(b, v);
                if IN_FN.with(|v| *v.borrow()) && is_dyn_for_target(&name) {
                    // also a dynamic-loop target: a pyobj from here on
                    decl_dyn_target_from_scalar(b, &name, &r, true);
                    return;
                }
                if IN_FN.with(|v| *v.borrow()) {
                    FN_ALLOCAS.with(|f| f.borrow_mut()
                        .push((name.clone(), "float".into())));
                    FN_F.with(|y| y.borrow_mut().push(name.clone()));
                    b.silent();
                    b.line(format!(
                        "  store double {}, double* %\"{}\"", r, name));
                } else {
                    tail_push(format!(
                        "@\"{}\" = global double {}", name, double_bits(0.0)));
                    F_SLOTS.with(|f| f.borrow_mut().push(name.clone()));
                    b.silent();
                    b.line(format!(
                        "  store double {}, double* @\"{}\"", r, name));
                }
            }
            Typed::Pyo(r) => {
                let k = infer_py_kind(&rhs);
                if IN_FN.with(|v| *v.borrow()) {
                    FN_ALLOCAS.with(|f| f.borrow_mut()
                        .push((name.clone(), "pyobj".into())));
                    PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                    FN_PY.with(|t| t.borrow_mut().push(name.clone()));
                    b.silent();
                    b.line(format!(
                        "  store {{i32, i8*}}* {}, {{i32, i8*}}** %\"{}\"",
                        r, name));
                } else {
                    tail_push(format!(
                        "@\"{}\" = global {{i32, i8*}}* null", name));
                    PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                    b.silent();
                    b.line(format!(
                        "  store {{i32, i8*}}* {}, {{i32, i8*}}** @\"{}\"",
                        r, name));
                }
                set_py_kind(&name, k);
            }
            Typed::Inst(r) => {
                // `e = g()` where g answers a typed dict: the name IS
                // that rawdict (the typed ABI answers the container
                // itself; the Python planes bind the pointer and give
                // the name the callee's key/value kinds)
                let dict_sig = if rhs.head() == "call"
                    && rhs.get(1).head() == "name" {
                    let cn = rhs.get(1).get(1).str_of();
                    FN_SIGS.with(|s| s.borrow().iter()
                        .find(|(k, _, _)| *k == cn)
                        .map(|(_, _, rr)| rr.clone()))
                        .filter(|rr| rr.starts_with("dict:"))
                } else { None };
                if let Some(sig) = dict_sig {
                    let (dk, dv) = dict_rty_parts(&sig);
                    if IN_FN.with(|v| *v.borrow()) {
                        FN_ALLOCAS.with(|f| f.borrow_mut()
                            .push((name.clone(), "list".into())));
                        FN_D.with(|f| f.borrow_mut().push(name.clone()));
                        DCT_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                        DCT_KEYS.with(|m| m.borrow_mut()
                            .push((name.clone(), dk)));
                        DCT_VALS.with(|m| m.borrow_mut()
                            .push((name.clone(), dv)));
                        b.silent();
                        b.line(format!(
                            "  store i8* {}, i8** %\"{}\"", r, name));
                    } else {
                        tail_push(format!(
                            "@\"{}\" = global i8* null", name));
                        DCT_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                        DCT_KEYS.with(|m| m.borrow_mut()
                            .push((name.clone(), dk)));
                        DCT_VALS.with(|m| m.borrow_mut()
                            .push((name.clone(), dv)));
                        b.silent();
                        b.line(format!(
                            "  store i8* {}, i8** @\"{}\"", r, name));
                    }
                    return;
                }
                if r == "null" {
                    if IN_FN.with(|v| *v.borrow()) {
                        FN_ALLOCAS.with(|f| f.borrow_mut()
                            .push((name.clone(), "pyobj".into())));
                        FN_PY.with(|f| f.borrow_mut().push(name.clone()));
                        PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                        b.silent();
                        b.line(format!(
                            "  store {{i32, i8*}}* null, {{i32, i8*}}** %\"{}\"", name));
                    } else {
                        tail_push(format!(
                            "@\"{}\" = global {{i32, i8*}}* null", name));
                        PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                        b.silent();
                        b.line(format!(
                            "  store {{i32, i8*}}* null, {{i32, i8*}}** @\"{}\"", name));
                    }
                    set_py_kind(&name, Some("none"));
                    return;
                }
                if let Some(cls) = expr_class(&rhs) {
                    if IN_FN.with(|v| *v.borrow()) {
                        FN_ALLOCAS.with(|f| f.borrow_mut()
                            .push((name.clone(), "i8*".into())));
                        FN_TY.with(|y| y.borrow_mut().push((name.clone(), cls)));
                        FN_STOR.with(|y| y.borrow_mut()
                            .push((name.clone(), "i8*".into())));
                        b.silent();
                        b.line(format!("  store i8* {}, i8** %\"{}\"", r, name));
                    } else {
                        GLOBAL_TY.with(|t| t.borrow_mut()
                            .push((name.clone(), cls)));
                        tail_push(format!("@\"{}\" = global i8* null", name));
                        b.silent();
                        b.line(format!("  store i8* {}, i8** @\"{}\"", r, name));
                    }
                    return;
                }
                // str.split() returns a rawlist_str (i8*), NOT a rawstr -
                // registering it in STR_SLOTS caused len(parts) and
                // parts[0] to read rawlist memory as a rawstr header
                let is_split = rhs.head() == "call"
                    && rhs.get(1).head() == "attribute"
                    && rhs.get(1).get(2).str_of() == "split";
                if is_split {
                    if IN_FN.with(|v| *v.borrow()) {
                        FN_ALLOCAS.with(|f| f.borrow_mut()
                            .push((name.clone(), "list".into())));
                        FN_L.with(|l| l.borrow_mut()
                            .push((name.clone(), "str".into())));
                        b.silent();
                        b.line(format!(
                            "  store i8* {}, i8** %\"{}\"", r, name));
                    } else {
                        tail_push(format!(
                            "@\"{}\" = global i8* null", name));
                        LST_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                        LST_ELEM.with(|e| e.borrow_mut()
                            .push((name.clone(), "str".into())));
                        b.silent();
                        b.line(format!(
                            "  store i8* {}, i8** @\"{}\"", r, name));
                    }
                    return;
                }
                if let Some(kind) = container_kind(&rhs) {
                    // `b = a`: a typed list or dict NAME bound to a plain
                    // name is that container itself - an alias over the
                    // SAME raw list / dict (the Python plane gives an
                    // unannotated name the typed kind when its
                    // assignments all yield one). Every family this
                    // oracle can read; an instance list it cannot. (The
                    // str-valued declaration below used to take a list -
                    // its header was read as a string, len() answered 0)
                    if let ContKind::List(a) = &kind {
                        if a != "int" && a != "float" && a != "str" && a != "json" {
                            bail(&format!("list[{}] name bound to a plain name", a));
                        }
                    }
                    let in_fn = IN_FN.with(|v| *v.borrow());
                    ALIAS_SLOTS.with(|t| t.borrow_mut().push(
                        (name.clone(), rhs.get(1).str_of(), kind.clone())));
                    match &kind {
                        ContKind::List(a) => {
                            if in_fn {
                                FN_ALLOCAS.with(|f| f.borrow_mut()
                                    .push((name.clone(), "list".into())));
                                FN_L.with(|l| l.borrow_mut()
                                    .push((name.clone(), a.clone())));
                            } else {
                                tail_push(format!("@\"{}\" = global i8* null", name));
                                LST_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                                LST_ELEM.with(|e| e.borrow_mut()
                                    .push((name.clone(), a.clone())));
                            }
                        }
                        ContKind::Dict(k, vt) => {
                            if in_fn {
                                FN_ALLOCAS.with(|f| f.borrow_mut()
                                    .push((name.clone(), "list".into())));
                                DCT_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                                DCT_KEYS.with(|m| m.borrow_mut()
                                    .push((name.clone(), k.clone())));
                                DCT_VALS.with(|m| m.borrow_mut()
                                    .push((name.clone(), vt.clone())));
                                FN_D.with(|f| f.borrow_mut().push(name.clone()));
                            } else {
                                DCT_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                                DCT_KEYS.with(|m| m.borrow_mut()
                                    .push((name.clone(), k.clone())));
                                DCT_VALS.with(|m| m.borrow_mut()
                                    .push((name.clone(), vt.clone())));
                                tail_push(format!("@\"{}\" = global i8* null", name));
                            }
                        }
                    }
                    let slot = if in_fn {
                        format!("%\"{}\"", name) } else { format!("@\"{}\"", name) };
                    b.silent();
                    b.line(format!("  store i8* {}, i8** {}", r, slot));
                    return;
                }
                // str-valued auto-decl (parse_string result): i8* slot;
                // the local pre-exists (null in prologue) so assignments
                // free the old value first (parse_object key evidence)
                if IN_FN.with(|v| *v.borrow()) {
                    FN_ALLOCAS.with(|f| f.borrow_mut()
                        .push((name.clone(), "str".into())));
                    FN_S.with(|y| y.borrow_mut().push(name.clone()));
                    // call result holds one temp slot before the old-value
                    // load (ref: call .121, silent .122, load key .123)
                    b.silent();
                    let old = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** %\"{}\"", old, name));
                    b.silent();
                    b.line(format!(
                        "  call void @\"rawstr_free\"(i8* %\"{}\")", old));
                    b.silent();
                    b.line(format!(
                        "  store i8* {}, i8** %\"{}\"", r, name));
                } else {
                    tail_push(format!(
                        "@\"{}\" = global i8* null", name));
                    STR_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                    b.silent();
                    b.line(format!(
                        "  store i8* {}, i8** @\"{}\"", r, name));
                }
            }
            Typed::I64(r) => {
                if rhs.head() == "attribute" {
                    let obj = to_pyobj(b, Typed::I64(r));
                    if IN_FN.with(|v| *v.borrow()) {
                        FN_ALLOCAS.with(|f| f.borrow_mut()
                            .push((name.clone(), "pyobj".into())));
                        FN_PY.with(|f| f.borrow_mut().push(name.clone()));
                        PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                        b.silent();
                        b.line(format!(
                            "  store {{i32, i8*}}* {}, {{i32, i8*}}** %\"{}\"", obj, name));
                    } else {
                        tail_push(format!(
                            "@\"{}\" = global {{i32, i8*}}* null", name));
                        PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                        b.silent();
                        b.line(format!(
                            "  store {{i32, i8*}}* {}, {{i32, i8*}}** @\"{}\"", obj, name));
                    }
                    return;
                }
                if IN_FN.with(|v| *v.borrow()) && is_dyn_for_target(&name) {
                    // also a dynamic-loop target elsewhere in the
                    // function: a pyobj from here on
                    decl_dyn_target_from_scalar(b, &name, &r, false);
                    return;
                }
                if IN_FN.with(|v| *v.borrow()) {
                    // function-local auto int: alloca, not a global
                    FN_ALLOCAS.with(|f| f.borrow_mut()
                        .push((name.clone(), "int".into())));
                    FN_I.with(|y| y.borrow_mut().push(name.clone()));
                    b.silent();
                    b.line(format!("  store i64 {}, i64* %\"{}\"", r, name));
                } else {
                    tail_push(format!("@\"{}\" = global i64 0", name));
                    b.silent();
                    b.line(format!("  store i64 {}, i64* @\"{}\"", r, name));
                }
            }
            _ => bail("auto decl type"),
        }
    } else if is_s || is_local_s(&name) {
        if rhs.head() == "+" && rhs.get(2).head() == "const"
            && matches!(rhs.get(2).get(1), Val::Str(_)) {
            // s = s + "lit" -> rawstr_append(s, lit, len)
            let lit = match &rhs.get(2).items()[1] {
                Val::Str(v) => v.clone(), _ => bail("str rhs") };
            let gname = add_str(&lit);
            let g = b.nx();
            let blen = lit.len();
            b.line(format!(
                "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                g, blen + 1, blen + 1, gname));
            let l = b.nx();
            let slot = if is_local_s(&name) { format!("%\"{}\"", name) }
                       else { format!("@\"{}\"", name) };
            b.line(format!("  %\"{}\" = load i8*, i8** {}", l, slot));
            // the append answers the buffer that holds the result - the
            // slot's own, unless it held a pooled single character
            // (`c = s[0]; c = c + "x"` builds a fresh one)
            let gr = b.nx();
            b.line(format!(
                "  %\"{}\" = call i8* @\"rawstr_append\"(i8* %\"{}\", i8* %\"{}\", i64 {})",
                gr, l, g, blen));
            b.silent();
            b.line(format!("  store i8* %\"{}\", i8** {}", gr, slot));
        } else if rhs.head() == "+" && rhs.get(1).head() == "name"
            && rhs.get(1).get(1).str_of() == name
            && is_str_expr(&rhs.get(2)) {
            // x = x + rhs: in-place append with rhs len/data
            let slot = if is_local_s(&name) { format!("%\"{}\"", name) }
                       else { format!("@\"{}\"", name) };
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let rv = eval_mod(b, &rhs.get(2), &fs);
            let owned = matches!(rv, Typed::PStr(_) | Typed::Pyo(_));
            let r = to_raw(b, rv);
            let bc = b.nx();
            b.line(format!(
                "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*", bc, r));
            let gl = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 0",
                gl, bc));
            let len = b.nx();
            b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", len, gl));
            let gd = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
                gd, bc));
            let data = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", data, gd));
            let l = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** {}", l, slot));
            let gr = b.nx();
            b.line(format!(
                "  %\"{}\" = call i8* @\"rawstr_append\"(i8* %\"{}\", i8* %\"{}\", i64 %\"{}\")",
                gr, l, data, len));
            b.silent();
            b.line(format!("  store i8* %\"{}\", i8** {}", gr, slot));
            if owned {
                b.silent();
                b.line(format!("  call void @\"rawstr_free\"(i8* {})", r));
            }
        } else {
            // general str rhs: eval, free the old value, store new.
            // char1 rhs consumes ONE extra silent slot before the
            // old-value load (calc: .65 char1 -> .67 load ch)
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let was_char1 = rhs.head() == "subscript" && rhs.get(2).head() != "slice";
            let v = eval_mod(b, &rhs, &fs);
            // a typed container NAME into a str slot: a detached copy in
            // the Python planes (refused unless unseen) - never a string
            let dk = container_kind(&rhs);
            if let (true, Some(k)) = (is_typed_container(&v), dk.as_ref()) {
                bail(&detach_bail(&rhs, k, &name));
            }
            refuse_instance_operand(&rhs, "str slot assignment");
            let r = to_raw_alias(b, v, rhs.head() == "name" || borrows_dict_entry(&rhs));
            if was_char1 { b.silent(); }
            TEMP_STRS.with(|t| t.borrow_mut().retain(|x| x != &r));
            let slot = if is_local_s(&name) { format!("%\"{}\"", name) }
                       else { format!("@\"{}\"", name) };
            let old = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** {}", old, slot));
            b.silent();
            b.line(format!(
                "  call void @\"rawstr_free\"(i8* %\"{}\")", old));
            b.silent();
            b.line(format!("  store i8* {}, i8** {}", r, slot));
        }
    } else {
        if FN_L.with(|t| t.borrow().iter().any(|(k, e)| k == &name && e == "str")) {
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let v = eval_mod(b, &rhs, &fs);
            let r = match v {
                Typed::Inst(r) | Typed::Str(r) => r,
                Typed::Pyo(r) | Typed::PStr(r) => {
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"pylist_to_rawlist_str\"({{i32, i8*}}* {})",
                        c, r));
                    format!("%\"{}\"", c)
                }
                _ => bail("raw list assign"),
            };
            b.silent();
            b.line(format!("  store i8* {}, i8** {}", r, lst_slot(&name)));
            return;
        }
        if LST_SLOTS.with(|t| t.borrow().iter().any(|x| x == &name))
            || DCT_SLOTS.with(|t| t.borrow().iter().any(|x| x == &name)) {
            // `b = a2`: a typed container NAME re-bound to another name
            // of the very same kind is that container itself again (the
            // Python planes: the name keeps its kind, the store shares
            // the object); anything else into it is refused
            if let Some(kind) = container_kind(&rhs) {
                let mine = bound_container_kind(&name);
                if mine.as_ref() == Some(&kind) {
                    let fs = F_SLOTS.with(|f| f.borrow().clone());
                    let v = eval_mod(b, &rhs, &fs);
                    let Typed::Inst(r) = v else { bail("alias rebind type") };
                    let slot = match kind {
                        ContKind::List(_) => lst_slot(&name),
                        ContKind::Dict(..) => dct_slot(&name),
                    };
                    b.silent();
                    b.line(format!("  store i8* {}, i8** {}", r, slot));
                    return;
                }
                bail(&format!(
                    "the container name '{}' is re-bound to another kind", name));
            }
            // `b = a` then `b = 5`: the alias name takes a value of
            // another kind (the Python planes' detached-copy refusal)
            if let Some((_, source, kind)) = ALIAS_SLOTS.with(|t| t.borrow().iter()
                    .find(|(k, _, _)| k == &name).cloned()) {
                bail(&detach_rebind_bail(&source, &kind, &name));
            }
            bail("assign to container");
        }
        if rhs.head() == "list" && !rhs.get(1).items().is_empty()
            && rhs.get(1).items().iter().all(is_str_expr) {
            conv_str_list_decl(b, &name, &rhs);
            return;
        }
        // untyped container literals: dynamic pyobj (parse_array/object)
        if rhs.head() == "list" || rhs.head() == "dict" {
            let elems = rhs.items().get(1).cloned().unwrap_or(Val::Null);
            let empty = matches!(&elems, Val::List(v) if v.is_empty());
            if empty {
                let ctor = if rhs.head() == "list" { "create_list" }
                           else { "create_dict" };
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"{}\"()",
                    c, ctor));
                if IN_FN.with(|v| *v.borrow()) {
                    FN_ALLOCAS.with(|f| f.borrow_mut()
                        .push((name.clone(), "pyobj".into())));
                    PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                    FN_PY.with(|t| t.borrow_mut().push(name.clone()));
                    b.silent();
                    b.line(format!(
                        "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** %\"{}\"",
                        c, name));
                } else {
                    tail_push(format!(
                        "@\"{}\" = global {{i32, i8*}}* null", name));
                    PY_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                    b.silent();
                    b.line(format!(
                        "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** @\"{}\"",
                        c, name));
                }
                return;
            }
        }
        // w = vocab[k]: str-element read via copy_into; the destination
        // auto-declares (str global) BEFORE the rhs (wordcount evidence)
        if rhs.head() == "subscript" && rhs.get(1).head() == "name" {
            let bn = rhs.get(1).get(1).str_of();
            if LST_SLOTS.with(|t| t.borrow().iter().any(|x| x == &bn))
                && lst_elem_ty(&bn) == "str" {
                if !is_declared(&name) {
                    tail_push(format!("@\"{}\" = global i8* null", name));
                    STR_SLOTS.with(|t| t.borrow_mut().push(name.clone()));
                }
                let l = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", l, bn));
                let k = b.expr_i64(&rhs.get(2), &global_slot);
                let d = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", d, name));
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawlist_str_copy_into\"(i8* %\"{}\", i64 {}, i8* %\"{}\")",
                    c, l, k, d));
                b.silent();
                b.line(format!("  store i8* %\"{}\", i8** @\"{}\"", c, name));
                return;
            }
        }
        // a typed container name with only a function-local registration
        // (FN_L / FN_D; it is in no module registry): re-bound to a name
        // of the same kind it aliases that object
        if let Some(kind) = container_kind(&rhs) {
            if let Some(mine) = bound_container_kind(&name) {
                if mine != kind {
                    bail(&format!(
                        "the container name '{}' is re-bound to another kind", name));
                }
                let fs = F_SLOTS.with(|f| f.borrow().clone());
                let v = eval_mod(b, &rhs, &fs);
                let Typed::Inst(r) = v else { bail("alias rebind type") };
                let slot = match kind {
                    ContKind::List(_) => lst_slot(&name),
                    ContKind::Dict(..) => dct_slot(&name),
                };
                b.silent();
                b.line(format!("  store i8* {}, i8** {}", r, slot));
                return;
            }
        }
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_mod(b, &rhs, &fs);
        if PY_SLOTS.with(|t| t.borrow().iter().any(|x| x == &name)) {
            // an object-annotated slot rides the pyobj domain: the rhs
            // boxes via to_pyobj (const str -> create_str identity, an
            // int -> create_int - w2's re-assignment)
            let dk = container_kind(&rhs);
            if let (true, Some(k)) = (is_typed_container(&v), dk.as_ref()) {
                bail(&detach_bail(&rhs, k, &name));
            }
            let r = to_pyobj(b, v);
            revive_comp_dead(&name);
            set_py_kind(&name, infer_py_kind(&rhs));
            b.silent();
            b.line(format!(
                "  store {{i32, i8*}}* {}, {{i32, i8*}}** {}",
                r, py_slot(&name)));
            return;
        }
        if let Typed::F64(_) = v {
            // float rhs auto-declares a float global (SOLAR_MASS evidence)
            match declared_global_ty(&name).as_deref() {
                None => {
                    tail_push(format!(
                        "@\"{}\" = global double {}", name, double_bits(0.0)));
                    F_SLOTS.with(|f| f.borrow_mut().push(name.clone()));
                }
                Some("double") => {}
                // declared as another kind by an earlier assignment: the
                // store went through the old slot and print(x) showed
                // the raw double bits (`x = 10; x = x / 4`). The python
                // plane keeps such a name dynamic - no raw slot can.
                Some(_) => bail(&format!(
                    "name '{}' is rebound to another kind", name)),
            }
            let r = to_f64(b, v);
            b.silent();
            b.line(format!("  store double {}, double* @\"{}\"", r, name));
            return;
        }
        let dk = container_kind(&rhs);
        if let (true, Some(k)) = (is_typed_container(&v), dk.as_ref()) {
            // `b = 5` then `b = a`: no raw slot of another kind can hold
            // it and a dynamic one would be a detached copy
            bail(&detach_bail(&rhs, k, &name));
        }
        let Typed::I64(r) = v else { bail("assign type") };
        match declared_global_ty(&name).as_deref() {
            None => { tail_push(format!("@\"{}\" = global i64 0", name)); }
            Some("i64") => {}
            Some(_) => bail(&format!(
                "name '{}' is rebound to another kind", name)),
        }
        b.silent();
        b.line(format!("  store i64 {}, i64* @\"{}\"", r, name));
    }
}

// subscript store: CPython's order - the value, then the container,
// then the key (an assignment evaluates right to left; py
// _conv_subscript_assign). dict keeps (value, obj, key) + rawdict_set;
// list uses (value, obj, key) + bounds-checked element store. The
// counting idiom (pure operands only, see is_counting_idiom) keeps its
// fused one-probe order.
fn conv_subscript_assign(b: &mut FnB, st: &Val) {
    if st.get(1).head() == "attribute" && st.get(1).get(1).head() == "name" {
        let bn = st.get(1).get(1).get(1).str_of();
        let cls = fn_ty_of(&bn).unwrap_or_else(|| bail("subscript attr class"));
        let fields = class_fields(&cls).unwrap_or_else(|| bail("subscript attr fields"));
        let fld = st.get(1).get(2).str_of();
        let fty = fields.iter().find(|(f, _)| f == &fld)
            .map(|(_, t)| t.clone()).unwrap_or_else(|| bail("subscript attr field"));
        if fty.starts_with("dict:str:") {
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            // the value first, then the container, then the key
            let vv = eval_mod(b, &st.get(3), &fs);
            let Typed::I64(v) = vv else { bail("subscript attr dict value") };
            let dv = eval_mod(b, &st.get(1), &fs);
            let d = match dv {
                Typed::Inst(r) | Typed::Str(r) => r,
                _ => bail("subscript attr dict"),
            };
            let kv = eval_mod(b, &st.get(2), &fs);
            let k = to_raw(b, kv);
            b.silent();
            b.line(format!(
                "  call void @\"rawdict_str_set\"(i8* {}, i8* {}, i64 {})", d, k, v));
            return;
        }
    }
    if st.get(1).head() != "name" { bail("subscript_assign base"); }
    let obj = st.get(1).get(1).str_of();
    if DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &obj)) {
        // d[k] = d.get(k, def) + N idiom: entry slot pointer pattern.
        // Decided on the statement alone, before anything is evaluated
        // - the fused order is its own
        let val = st.get(3);
        if is_counting_idiom(st, &obj) {
            let dl = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** {}", dl, dct_slot(&obj)));
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            // the view is the unstepped slice (slice_step_is_one), as
            // the subscript read's
            let slice_sub = as_slice_sub(&st.get(2))
                .filter(|(_, sl)| slice_step_is_one(sl));
            let kr = if let Some((bname, sl)) = slice_sub {
                emit_slice_view(b, &bname, &sl)
            } else {
                // a statically known list, dict or set is no key (py's
                // _refuse_unhashable_item)
                refuse_unhashable_needle(&st.get(2));
                let kv = eval_mod(b, &st.get(2), &fs);
                none_key_guard(b, &kv, "TypeError: expected str key");
                to_raw(b, kv)
            };
            let gargs = val.get(1).get(2).items();
            let defv = eval_mod(b, &gargs[1], &fs);
            let Typed::I64(def) = defv else { bail("get idiom default") };
            let en = b.nx();
            b.line(format!(
                "  %\"{}\" = call i8* @\"rawdict_str_entry\"(i8* %\"{}\", i8* {}, i64 {})",
                en, dl, kr, def));
            let bc = b.nx();
            b.line(format!("  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc, en));
            let ld = b.nx();
            b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", ld, bc));
            let rhs_v = eval_mod(b, &val.get(2), &fs);
            let Typed::I64(r) = rhs_v else { bail("get idiom rhs") };
            let res = b.checked_raw(&format!("%\"{}\"", ld), &r, "+");
            b.silent();
            b.line(format!("  store i64 {}, i64* %\"{}\"", res, bc));
            return;
        }
        if dct_key_ty(&obj) == "str" {
            // o[key] = value on a str-keyed dict. Value order: the
            // value, then obj, then the value's bits in the slot's
            // kind (py converts them after the container, before the
            // key), then key; rawdict_str_set. The bits follow the
            // alias rule (dict_store_value_bits)
            let fs = F_SLOTS.with(|f| f.borrow().clone());
            let vv = eval_mod(b, &st.get(3), &fs);
            // the None literal is never a str key (the Python twin's
            // _refuse_none_str_key): it rode through to_raw as a null
            // i8* and rawdict_str_set stored a key of no bytes
            if st.get(2).head() == "const" && matches!(st.get(2).get(1), Val::Null) {
                bail("None cannot be used as str");
            }
            // ... and neither is a statically known list, dict or set
            // (py's _refuse_unhashable_item)
            refuse_unhashable_needle(&st.get(2));
            let l = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** {}", l, dct_slot(&obj)));
            let vbits = dict_store_value_bits(b, &st.get(3), vv, &dct_val_ty(&obj));
            let kr = {
                let kv = eval_mod(b, &st.get(2), &fs);
                match kv {
                    Typed::Str(r) | Typed::Inst(r) => r,
                    Typed::PStr(_) | Typed::Pyo(_) => {
                        // pystr-domain key: the Python twin validates the
                        // tag and borrows the view (dict store evidence).
                        // A None key cannot be stored: the refusal a key
                        // of the wrong kind gets
                        none_key_guard(b, &kv, "TypeError: expected str key");
                        let py = to_pyobj(b, kv);
                        emit_pyobj_key_view(b, &py)
                    }
                    _ => bail("dict str key"),
                }
            };
            b.silent();
            b.line(format!(
                "  call void @\"rawdict_str_set\"(i8* %\"{}\", i8* {}, i64 {})",
                l, kr, vbits));
            return;
        }
        // the value first (evaluated), then the dict, then the value's
        // bits in the slot's kind, then the key. The dict's slot is the
        // local/global one (dct_slot): the module form was hardcoded, so
        // a function-local `d: dict[int, int]` was loaded from a global
        // that does not exist (use of undefined value '@d')
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let vv = eval_expr(b, &st.get(3), &global_slot, &global_slot, &fs);
        let l = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** {}", l, dct_slot(&obj)));
        let v = if dct_val_ty(&obj) == "float" {
            // float values bitcast into the slot's i64 bits (v4); an
            // int or a bool converts first (py _coerce to F64)
            let value = match vv {
                Typed::F64(r) => r,
                Typed::I64(r) => to_f64_ref(b, &r),
                Typed::Bool(r) => {
                    let z = b.nx();
                    b.line(format!(
                        "  %\"{}\" = zext i1 {} to i64", z, r));
                    to_f64_ref(b, &format!("%\"{}\"", z))
                }
                _ => bail("dict int-key value"),
            };
            let bt = b.nx();
            b.line(format!(
                "  %\"{}\" = bitcast double {} to i64", bt, value));
            format!("%\"{}\"", bt)
        } else {
            let Typed::I64(r) = vv else { bail("expr_i64 type") };
            r
        };
        let k = b.expr_i64_raw(&st.get(2), &global_slot);
        b.silent();
        b.line(format!(
            "  call void @\"rawdict_set\"(i8* %\"{}\", i64 {}, i64 {})",
            l, k, v));
    } else if is_py(&obj) {
        check_comp_dead(&obj);
        // dynamic store: pyobj_subscript_set(obj, pykey, pyval) -
        // the value first, then the container, then the key
        let key_node = st.get(2);
        let seq_recv = is_py_seq(&obj);
        if seq_recv { check_seq_key_ast(&key_node, "sequence"); }
        // an instance key/value was boxed as a string of its block
        refuse_instance_operand(&st.get(2), "dynamic subscript store key");
        refuse_instance_operand(&st.get(3), "dynamic subscript store value");
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let vv = eval_mod(b, &st.get(3), &fs);
        let dl = b.nx();
        b.line(format!(
            "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}",
            dl, py_slot(&obj)));
        let kv = eval_mod(b, &key_node, &fs);
        if seq_recv { check_seq_key_typed(&kv, "sequence"); }
        // a typed str rides as a rawstr; every other key - and the
        // value - is boxed by its expression (to_pyobj_expr: an empty
        // dict literal, a typed list or dict, an instance)
        let ps = match kv {
            Typed::Str(r) | Typed::Inst(r)
                if !is_empty_dict_literal(&key_node) => {
                let ps = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"rawstr_to_pystr\"(i8* {})",
                    ps, r));
                format!("%\"{}\"", ps)
            }
            other => to_pyobj_expr(b, &key_node, other),
        };
        let pv = to_pyobj_expr(b, &st.get(3), vv);
        b.silent();
        b.line(format!(
            "  call void @\"pyobj_subscript_set\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {}, {{i32, i8*}}* {})",
            dl, ps, pv));
    } else if LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &obj))
        || FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == &obj)) {
        // the value first (evaluated), then the obj load, then the
        // value's bits in the element kind (py converts them after the
        // container, before the key), then the key eval
        let elem = lst_elem_ty(&obj);
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let vv = eval_expr(b, &st.get(3), &global_slot, &global_slot, &fs);
        let l = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** {}",
            l, lst_slot(&obj)));
        if elem == "str" {
            // list[str]: the element slot takes its own copy of a raw
            // str, or the unboxed copy of a pystr (py _coerce to
            // RAWSTR); rawlist_str_set frees the old element
            let v = match vv {
                Typed::Str(r) => {
                    let cp = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                    format!("%\"{}\"", cp)
                }
                Typed::Inst(r) if is_str_expr(&st.get(3)) => {
                    let cp = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                    format!("%\"{}\"", cp)
                }
                Typed::PStr(_) | Typed::Pyo(_) => to_raw(b, vv),
                _ => bail("list set value type"),
            };
            let k = b.expr_i64_raw(&st.get(2), &global_slot);
            b.silent();
            b.line(format!(
                "  call void @\"rawlist_str_set\"(i8* %\"{}\", i64 {}, i8* {})",
                l, k, v));
            return;
        }
        let v = if elem == "float" {
            // py _coerce to F64: an int or a bool converts first
            match vv {
                Typed::F64(r) => r,
                Typed::I64(r) => to_f64_ref(b, &r),
                Typed::Bool(r) => {
                    let z = b.nx();
                    b.line(format!(
                        "  %\"{}\" = zext i1 {} to i64", z, r));
                    to_f64_ref(b, &format!("%\"{}\"", z))
                }
                _ => bail("list set value type"),
            }
        } else {
            let Typed::I64(r) = vv else { bail("expr_i64 type") };
            r
        };
        let k = b.expr_i64_raw(&st.get(2), &global_slot);
        b.list_set(&format!("%\"{}\"", l), &k, &v, &elem);
    } else { bail("subscript_assign target"); }
}

// ------------------------------------------------------------- membership
// `item in container` / `not in` with both operands ALREADY evaluated.
// CPython evaluates the item first and the container second; that is
// the two `in` arms' job (eval_i1 and eval_expr, each in its own
// evaluator) - this emits the probe the container's static kind
// selects, the Python twin's _typed_contains and its _contains_*
// helpers shape for shape. A cross-type item answers False where
// CPython does: the element kind's unboxing used to die on a
// TypeError, and the key view on a null (None). Returns the i1 of
// `in` - an anonymous register, or the constant `0`; the caller
// applies `not in`.
fn emit_membership(b: &mut FnB, e: &Val, iv: Typed, dv: Typed) -> String {
    let item = e.get(1);
    let cont = e.get(2);
    // str container: rawstr_contains over the needle - a raw slot is
    // borrowed, a coerced value a temporary freed after the call (the
    // str operand rule: a non-str item is refused by to_raw)
    if !matches!(dv, Typed::Pyo(_) | Typed::PStr(_)) && is_str_expr(&cont) {
        let d = to_raw(b, dv);
        let owned = matches!(iv, Typed::PStr(_) | Typed::Pyo(_));
        let k = to_raw(b, iv);
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call i1 @\"rawstr_contains\"(i8* {}, i8* {})", c, d, k));
        if owned {
            b.silent();
            b.line(format!("  call void @\"rawstr_free\"(i8* {})", k));
        }
        return format!("%\"{}\"", c);
    }
    // dynamic container: pyobj_contains over both boxes
    if matches!(dv, Typed::Pyo(_) | Typed::PStr(_)) {
        // the item boxed as a string of its block (`c in [c]`: SIGSEGV)
        refuse_instance_operand(&e.get(1), "membership item");
        let d = to_pyobj(b, dv);
        // boxed by its expression: an empty dict literal `{}` is a dict
        // box, not the rawstr to_pyobj made of it (answered False)
        let item_box = to_pyobj_expr(b, &item, iv);
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call i1 @\"pyobj_contains\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
            c, d, item_box));
        return format!("%\"{}\"", c);
    }
    if cont.head() == "name" {
        let cn = cont.get(1).str_of();
        let is_list_slot =
            FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == &cn))
            || LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &cn));
        if is_list_slot {
            let d = match &dv {
                Typed::Inst(r) | Typed::Str(r) => r.clone(),
                _ => bail("list membership container"),
            };
            let elem = lst_elem_ty(&cn);
            if elem == "str" {
                return emit_str_membership(b, &item, iv, &d, "rawlist_str_contains", false, false);
            }
            if elem == "float" {
                return emit_float_membership(b, iv, &d);
            }
            if elem == "int" {
                return emit_int_membership(b, iv, &d, "rawlist_contains_bits", false);
            }
            // any other element kind (Json): the bit pattern of the
            // coerced item, the shape this arm always had
            let arg = match &iv {
                Typed::I64(r) => r.clone(),
                Typed::Bool(r) => {
                    let z = b.nx();
                    b.line(format!(
                        "  %\"{}\" = zext i1 {} to i64", z, r));
                    format!("%\"{}\"", z)
                }
                Typed::F64(r) => {
                    let bt = b.nx();
                    b.line(format!(
                        "  %\"{}\" = bitcast double {} to i64", bt, r));
                    format!("%\"{}\"", bt)
                }
                _ => bail("list membership item"),
            };
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call i1 @\"rawlist_contains_bits\"(i8* {}, i64 {})",
                c, d, arg));
            return format!("%\"{}\"", c);
        }
        let is_dict = DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &cn));
        if is_dict && dct_key_ty(&cn) != "str" {
            // an int-keyed raw dict probes with an int (rawdict_has) -
            // the str-key probe on it was a wrong-bytes shape
            let d = match &dv {
                Typed::Inst(r) | Typed::Str(r) => r.clone(),
                _ => bail("dict membership container"),
            };
            // a typed dict's needle must be hashable (py's
            // _refuse_unhashable_item / pyobj_hash_key)
            refuse_unhashable_needle(&item);
            let hashable = !is_str_const_node(&item);
            return emit_int_membership(b, iv, &d, "rawdict_has", hashable);
        }
    }
    if !is_str_dict_expr(&cont) {
        bail(&format!("membership container in {}: {:?}",
            CUR_FN.with(|f| f.borrow().clone()), e));
    }
    let d = match dv {
        Typed::Inst(r) | Typed::Str(r) => r,
        _ => bail(&format!("membership container in {}: {:?}",
            CUR_FN.with(|f| f.borrow().clone()), e)),
    };
    // a typed dict's needle must be hashable (py's
    // _refuse_unhashable_item / pyobj_hash_key)
    refuse_unhashable_needle(&item);
    let hashable = !is_str_const_node(&item);
    emit_str_membership(b, &item, iv, &d, "rawdict_str_has", true, hashable)
}

// py's _is_str_const_node: the IR node is a string constant, a str box
// by construction wherever it is boxed
fn is_str_const_node(node: &Val) -> bool {
    node.head() == "const" && matches!(node.get(1), Val::Str(_))
}

// py's _refuse_unhashable_item: a statically known list, dict or set is
// no needle for a typed dict's membership test - CPython raises
// TypeError before it looks anything up; the rawdict probes answered a
// constant False here (and `not in` a constant True). A tuple literal
// is hashable (its elements are checked at run time). The run-time half
// of the rule is pyobj_hash_key, the first instruction of the mbr_nn
// block
fn refuse_unhashable_needle(item: &Val) {
    let name = match item.head() {
        "list" | "list_comp" => "list",
        "dict" | "dict_comp" => "dict",
        "set" | "set_comp" => "set",
        "name" => {
            let n = item.get(1).str_of();
            let is_list =
                LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n))
                || FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == &n));
            if is_list {
                "list"
            } else if DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n)) {
                "dict"
            } else {
                return;
            }
        }
        _ => return,
    };
    bail(&format!("unhashable type: '{}'", name));
}

// the container is a str-keyed raw dict by its declaration: a dict
// name (module-level or function-local) with str keys, or a dict:str:*
// field. Anything else typed reaching the dict probe was read as a
// hash table - a list handed to rawdict_str_has SIGSEGV'd
fn is_str_dict_expr(e: &Val) -> bool {
    if e.head() == "name" {
        let n = e.get(1).str_of();
        return DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n))
            && dct_key_ty(&n) == "str";
    }
    if e.head() == "attribute" && e.get(1).head() == "name" {
        let bn = e.get(1).get(1).str_of();
        let fld = e.get(2).str_of();
        return fn_ty_of(&bn).and_then(|c| class_fields(&c))
            .and_then(|fs| fs.into_iter().find(|(f, _)| f == &fld))
            .map(|(_, t)| t.starts_with("dict:str:"))
            .unwrap_or(false);
    }
    false
}

// the pystr key view of emit_pyobj_key_view without its tag check (the
// caller made it, and answers False instead of a TypeError): returns
// the view pointer
fn emit_str_view_of(b: &mut FnB, py: &str) -> String {
    let gp1 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* {}, i32 0, i32 1",
        gp1, py));
    let pay = b.nx();
    b.line(format!(
        "  %\"{}\" = load i8*, i8** %\"{}\"", pay, gp1));
    let pbc = b.nx();
    b.line(format!(
        "  %\"{}\" = bitcast i8* %\"{}\" to {{i32, i8*}}*", pbc, pay));
    let pc1 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* %\"{}\", i32 0, i32 1",
        pc1, pbc));
    let chars = b.nx();
    b.line(format!(
        "  %\"{}\" = load i8*, i8** %\"{}\"", chars, pc1));
    let pc0 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* %\"{}\", i32 0, i32 0",
        pc0, pbc));
    let len32 = b.nx();
    b.line(format!(
        "  %\"{}\" = load i32, i32* %\"{}\"", len32, pc0));
    let sx = b.nx();
    b.line(format!(
        "  %\"{}\" = sext i32 %\"{}\" to i64", sx, len32));
    let vn = entry_alloca(b, "str_view", "view");
    for fld in [0u32, 1, 3] {
        let g = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 {}",
            g, vn, fld));
        b.silent();
        b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", sx, g));
    }
    let g2 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
        g2, vn));
    b.silent();
    b.line(format!("  store i8* %\"{}\", i8** %\"{}\"", chars, g2));
    let vbc = b.nx();
    b.line(format!(
        "  %\"{}\" = bitcast {{i64, i64, i8*, i64}}* %\"{}\" to i8*",
        vbc, vn));
    format!("%\"{}\"", vbc)
}

// call i1 @probe(i8* d, i8* k) - the str-domain probes
fn emit_str_probe(b: &mut FnB, d: &str, probe: &str, k: &str) -> String {
    let c = b.nx();
    b.line(format!(
        "  %\"{}\" = call i1 @\"{}\"(i8* {}, i8* {})", c, probe, d, k));
    format!("%\"{}\"", c)
}

// call i1 @probe(i8* d, i64 k) - the int- and float-domain bit probes
fn emit_int_probe(b: &mut FnB, d: &str, probe: &str, k: &str) -> String {
    let c = b.nx();
    b.line(format!(
        "  %\"{}\" = call i1 @\"{}\"(i8* {}, i64 {})", c, probe, d, k));
    format!("%\"{}\"", c)
}

// the str domain: a str-keyed raw dict (as_view: a view of the str
// box's bytes) or a list[str] (an unboxed copy, freed after the
// probe). A raw str is borrowed; a dynamic item answers False unless
// it is a str box (Null included); an int, a float or a bool is False
// (CPython's `1 in ["a"]`); another typed value is not a key.
// hashable: the container is a typed dict, whose dynamic needle must be
// hashable (pyobj_hash_key, py's _contains_obj_str)
fn emit_str_membership(b: &mut FnB, item: &Val, iv: Typed, d: &str,
                       probe: &str, as_view: bool, hashable: bool) -> String {
    let py = match &iv {
        Typed::Pyo(r) | Typed::PStr(r) => r.clone(),
        // the None literal rides as "null": a dynamic value (py's OBJ
        // null constant), whose probe answers False
        Typed::Inst(r) if r == "null" => r.clone(),
        Typed::Str(_) => {
            let k = to_raw(b, iv);
            return emit_str_probe(b, d, probe, &k);
        }
        Typed::Inst(_) => {
            // only a str-typed expression rides as a raw buffer (a
            // `-> str` call); a container or an instance is not a key
            if !is_str_expr(item) {
                bail(&format!("membership item in {}: {:?}",
                    CUR_FN.with(|f| f.borrow().clone()), item));
            }
            let k = to_raw(b, iv);
            return emit_str_probe(b, d, probe, &k);
        }
        _ => return "0".to_string(),
    };
    let pred = b.blocks[b.cur].0.clone();
    let nn_lbl = b.uniq_label("mbr_nn");
    let nn_b = b.add_block(&nn_lbl);
    let str_lbl = b.uniq_label("mbr_str");
    let str_b = b.add_block(&str_lbl);
    let merge_lbl = b.uniq_label("mbr_merge");
    let merge_b = b.add_block(&merge_lbl);
    let nn = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp ne {{i32, i8*}}* {}, null", nn, py));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", nn, nn_lbl, merge_lbl));
    b.pos(nn_b);
    if hashable {
        // a list, a dict or a set box is CPython's TypeError (the None
        // literal never reaches this block: its null test went to the
        // merge above)
        b.silent();
        b.line(format!(
            "  call void @\"pyobj_hash_key\"({{i32, i8*}}* {})", py));
    }
    let gp = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* {}, i32 0, i32 0",
        gp, py));
    let tg = b.nx();
    b.line(format!(
        "  %\"{}\" = load i32, i32* %\"{}\"", tg, gp));
    let eq = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp eq i32 %\"{}\", 2", eq, tg));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", eq, str_lbl, merge_lbl));
    b.pos(str_b);
    let hit = if as_view {
        let view = emit_str_view_of(b, &py);
        emit_str_probe(b, d, probe, &view)
    } else {
        let k = b.nx();
        b.line(format!(
            "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* {})", k, py));
        let hit = emit_str_probe(b, d, probe, &format!("%\"{}\"", k));
        b.silent();
        b.line(format!("  call void @\"rawstr_free\"(i8* %\"{}\")", k));
        hit
    };
    b.silent();
    b.line(format!("  br label %\"{}\"", merge_lbl));
    b.pos(merge_b);
    let ph = b.nx();
    b.line(format!(
        "  %\"{}\" = phi  i1 [0, %\"{}\"], [0, %\"{}\"], [{}, %\"{}\"]",
        ph, pred, nn_lbl, hit, str_lbl));
    format!("%\"{}\"", ph)
}

// the float half of an int-domain probe, emitted into the CURRENT
// block (py _contains_float_exact): a double that is a finite exact
// i64 probes (`1.0 in [1, 2]`), anything else is False (`1.5`, NaN,
// 1e30) - fptosi is poison for those, so it only runs behind the range
// check. trunc_b / probe_b / merge_b are the caller's blocks; `extra`
// adds [value, block] entries to the merge phi for the paths reaching
// it from elsewhere. Leaves the builder in the merge block.
fn emit_float_exact(b: &mut FnB, value: &str, d: &str, probe: &str,
                    trunc_b: usize, probe_b: usize, merge_b: usize,
                    extra: &[(String, String)]) -> String {
    let pred = b.blocks[b.cur].0.clone();
    let not_nan = b.nx();
    b.line(format!(
        "  %\"{}\" = fcmp oeq double {}, {}", not_nan, value, value));
    let lo = b.nx();
    b.line(format!(
        "  %\"{}\" = fcmp oge double {}, {}", lo, value,
        double_bits(-9223372036854775808.0)));
    let hi = b.nx();
    b.line(format!(
        "  %\"{}\" = fcmp olt double {}, {}", hi, value,
        double_bits(9223372036854775808.0)));
    let in_range = b.nx();
    b.line(format!(
        "  %\"{}\" = and i1 %\"{}\", %\"{}\"", in_range, lo, hi));
    let fits = b.nx();
    b.line(format!(
        "  %\"{}\" = and i1 %\"{}\", %\"{}\"", fits, not_nan, in_range));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
        fits, b.blocks[trunc_b].0, b.blocks[merge_b].0));
    b.pos(trunc_b);
    let as_int = b.nx();
    b.line(format!(
        "  %\"{}\" = fptosi double {} to i64", as_int, value));
    let back = b.nx();
    b.line(format!(
        "  %\"{}\" = sitofp i64 %\"{}\" to double", back, as_int));
    let exact = b.nx();
    b.line(format!(
        "  %\"{}\" = fcmp oeq double %\"{}\", {}", exact, back, value));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
        exact, b.blocks[probe_b].0, b.blocks[merge_b].0));
    b.pos(probe_b);
    let hit = emit_int_probe(b, d, probe, &format!("%\"{}\"", as_int));
    b.silent();
    b.line(format!("  br label %\"{}\"", b.blocks[merge_b].0));
    b.pos(merge_b);
    let mut entries = vec![
        format!("[0, %\"{}\"]", pred),
        format!("[0, %\"{}\"]", b.blocks[trunc_b].0),
        format!("[{}, %\"{}\"]", hit, b.blocks[probe_b].0),
    ];
    for (v, blk) in extra {
        entries.push(format!("[{}, %\"{}\"]", v, blk));
    }
    let ph = b.nx();
    b.line(format!(
        "  %\"{}\" = phi  i1 {}", ph, entries.join(", ")));
    format!("%\"{}\"", ph)
}

// a dynamic item against an int-element raw list or an int-keyed raw
// dict, by its tag: int and bool (0, 3) probe as i64, float (1) probes
// when it is an exact int, anything else - a null (None) included -
// is False. The unboxings only run behind their own tag check (they
// answer a TypeError). hashable: the container is a typed dict (py's
// _contains_obj_int).
fn emit_obj_int_membership(b: &mut FnB, obj: &str, d: &str, probe: &str,
                            hashable: bool) -> String {
    let pred = b.blocks[b.cur].0.clone();
    let nn_lbl = b.uniq_label("mbr_nn");
    let nn_b = b.add_block(&nn_lbl);
    let int_lbl = b.uniq_label("mbr_int");
    let int_b = b.add_block(&int_lbl);
    let fchk_lbl = b.uniq_label("mbr_fchk");
    let fchk_b = b.add_block(&fchk_lbl);
    let flt_lbl = b.uniq_label("mbr_flt");
    let flt_b = b.add_block(&flt_lbl);
    let trunc_lbl = b.uniq_label("mbr_trunc");
    let trunc_b = b.add_block(&trunc_lbl);
    let probe_lbl = b.uniq_label("mbr_probe");
    let probe_b = b.add_block(&probe_lbl);
    let merge_lbl = b.uniq_label("mbr_merge");
    let merge_b = b.add_block(&merge_lbl);
    let nn = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp ne {{i32, i8*}}* {}, null", nn, obj));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", nn, nn_lbl, merge_lbl));
    b.pos(nn_b);
    if hashable {
        // a list, a dict or a set box is CPython's TypeError
        b.silent();
        b.line(format!(
            "  call void @\"pyobj_hash_key\"({{i32, i8*}}* {})", obj));
    }
    let gp = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* {}, i32 0, i32 0",
        gp, obj));
    let tag = b.nx();
    b.line(format!(
        "  %\"{}\" = load i32, i32* %\"{}\"", tag, gp));
    let is_int = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp eq i32 %\"{}\", 0", is_int, tag));
    let is_bool = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp eq i32 %\"{}\", 3", is_bool, tag));
    let intish = b.nx();
    b.line(format!(
        "  %\"{}\" = or i1 %\"{}\", %\"{}\"", intish, is_int, is_bool));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", intish, int_lbl, fchk_lbl));
    b.pos(int_b);
    let item_int = b.nx();
    b.line(format!(
        "  %\"{}\" = call i64 @\"unbox_int\"({{i32, i8*}}* {})", item_int, obj));
    let int_hit = emit_int_probe(b, d, probe, &format!("%\"{}\"", item_int));
    b.silent();
    b.line(format!("  br label %\"{}\"", merge_lbl));
    b.pos(fchk_b);
    let is_float = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp eq i32 %\"{}\", 1", is_float, tag));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", is_float, flt_lbl, merge_lbl));
    b.pos(flt_b);
    let value = b.nx();
    b.line(format!(
        "  %\"{}\" = call double @\"unbox_float\"({{i32, i8*}}* {})", value, obj));
    let extra = vec![
        ("0".to_string(), pred),
        (int_hit, int_lbl),
        ("0".to_string(), fchk_lbl),
    ];
    emit_float_exact(b, &format!("%\"{}\"", value), d, probe,
                     trunc_b, probe_b, merge_b, &extra)
}

// the int domain: an int-element raw list or an int-keyed raw dict.
// An int or a bool probes as i64, a float when it is an exact int, a
// dynamic item by its tag, anything else typed is False (CPython's
// `"a" in [1, 2]`; a coercion error before)
fn emit_int_membership(b: &mut FnB, iv: Typed, d: &str, probe: &str,
                        hashable: bool) -> String {
    match &iv {
        Typed::I64(r) => emit_int_probe(b, d, probe, r),
        Typed::Bool(r) => {
            let z = b.nx();
            b.line(format!(
                "  %\"{}\" = zext i1 {} to i64", z, r));
            emit_int_probe(b, d, probe, &format!("%\"{}\"", z))
        }
        Typed::F64(r) => {
            let trunc_lbl = b.uniq_label("mbr_trunc");
            let trunc_b = b.add_block(&trunc_lbl);
            let probe_lbl = b.uniq_label("mbr_probe");
            let probe_b = b.add_block(&probe_lbl);
            let merge_lbl = b.uniq_label("mbr_merge");
            let merge_b = b.add_block(&merge_lbl);
            emit_float_exact(b, r, d, probe, trunc_b, probe_b, merge_b, &[])
        }
        Typed::Pyo(r) | Typed::PStr(r) => emit_obj_int_membership(b, r, d, probe, hashable),
        // the None literal rides as "null": a dynamic value (py's OBJ
        // null constant), whose probe answers False
        Typed::Inst(r) if r == "null" => emit_obj_int_membership(b, r, d, probe, hashable),
        _ => "0".to_string(),
    }
}

// the float domain: a list[float], a bit-compare. An int, a bool or a
// float probes as a double, a dynamic item by its tag (int and bool
// convert - the unboxing does it), anything else typed is False
fn emit_float_membership(b: &mut FnB, iv: Typed, d: &str) -> String {
    let value = match &iv {
        Typed::F64(r) => r.clone(),
        Typed::I64(r) => to_f64_ref(b, r),
        Typed::Bool(r) => {
            let z = b.nx();
            b.line(format!(
                "  %\"{}\" = zext i1 {} to i64", z, r));
            to_f64_ref(b, &format!("%\"{}\"", z))
        }
        Typed::Pyo(r) | Typed::PStr(r) => return emit_obj_float_membership(b, r, d),
        // the None literal rides as "null": a dynamic value (py's OBJ
        // null constant), whose probe answers False
        Typed::Inst(r) if r == "null" => return emit_obj_float_membership(b, r, d),
        _ => return "0".to_string(),
    };
    let bt = b.nx();
    b.line(format!(
        "  %\"{}\" = bitcast double {} to i64", bt, value));
    emit_int_probe(b, d, "rawlist_contains_bits", &format!("%\"{}\"", bt))
}

fn emit_obj_float_membership(b: &mut FnB, obj: &str, d: &str) -> String {
    let pred = b.blocks[b.cur].0.clone();
    let nn_lbl = b.uniq_label("mbr_nn");
    let nn_b = b.add_block(&nn_lbl);
    let num_lbl = b.uniq_label("mbr_num");
    let num_b = b.add_block(&num_lbl);
    let merge_lbl = b.uniq_label("mbr_merge");
    let merge_b = b.add_block(&merge_lbl);
    let nn = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp ne {{i32, i8*}}* {}, null", nn, obj));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", nn, nn_lbl, merge_lbl));
    b.pos(nn_b);
    let gp = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* {}, i32 0, i32 0",
        gp, obj));
    let tag = b.nx();
    b.line(format!(
        "  %\"{}\" = load i32, i32* %\"{}\"", tag, gp));
    let is_float = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp eq i32 %\"{}\", 1", is_float, tag));
    let is_int = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp eq i32 %\"{}\", 0", is_int, tag));
    let is_bool = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp eq i32 %\"{}\", 3", is_bool, tag));
    let intish = b.nx();
    b.line(format!(
        "  %\"{}\" = or i1 %\"{}\", %\"{}\"", intish, is_int, is_bool));
    let is_num = b.nx();
    b.line(format!(
        "  %\"{}\" = or i1 %\"{}\", %\"{}\"", is_num, is_float, intish));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", is_num, num_lbl, merge_lbl));
    b.pos(num_b);
    let value = b.nx();
    b.line(format!(
        "  %\"{}\" = call double @\"unbox_float\"({{i32, i8*}}* {})", value, obj));
    let bits = b.nx();
    b.line(format!(
        "  %\"{}\" = bitcast double %\"{}\" to i64", bits, value));
    let hit = emit_int_probe(b, d, "rawlist_contains_bits", &format!("%\"{}\"", bits));
    b.silent();
    b.line(format!("  br label %\"{}\"", merge_lbl));
    b.pos(merge_b);
    let ph = b.nx();
    b.line(format!(
        "  %\"{}\" = phi  i1 [0, %\"{}\"], [0, %\"{}\"], [{}, %\"{}\"]",
        ph, pred, nn_lbl, hit, num_lbl));
    format!("%\"{}\"", ph)
}

// py _pure_assign_operand: a side-effect-free subscript-assign
// operand - a scalar constant, a name, a unary minus, an arithmetic
// combination of those, or a slice of a name with such bounds
// (knucleotide's dna[i:i+k]). Anything else - a call above all, a
// method, a plain subscript with its bounds check - may run code of
// its own between the operands.
fn pure_assign_operand(v: &Val) -> bool {
    match v.head() {
        "const" => !matches!(v.get(1), Val::List(_)),
        "name" => true,
        "-" if v.get(2).head() == "" => pure_assign_operand(&v.get(1)),
        "+" | "-" | "*" | "/" | "//" | "%" | "|" | "&" | "^" | "<<" | ">>" => {
            v.get(2).head() != "" && pure_assign_operand(&v.get(1))
                && pure_assign_operand(&v.get(2))
        }
        "subscript" => {
            let sl = v.get(2);
            if v.get(1).head() != "name" || sl.head() != "slice"
                || sl.get(1).head() == "" || sl.get(2).head() == "" {
                return false;
            }
            // the step must be the step 1 (py's _step_is_one)
            if !slice_step_is_one(&sl) {
                return false;
            }
            pure_assign_operand(&sl.get(1)) && pure_assign_operand(&sl.get(2))
        }
        _ => false,
    }
}

// py _is_counting_idiom: d[k] = d.get(k, default) <op> rhs with every
// operand side-effect-free, on this dict's numeric kind. The fused
// order (obj, key, default, current value, rhs) is not CPython's (rhs
// first) - harmless for names and constants only; a call anywhere, a
// keyword argument, another receiver or key took the general store.
// This mirror fuses the int dict's `+` (the corpus idiom: wordcount,
// knucleotide); the other ops and the float kind take the general
// store, as they did.
fn is_counting_idiom(st: &Val, obj: &str) -> bool {
    let val = st.get(3);
    if dct_key_ty(obj) != "str" || dct_val_ty(obj) != "int" {
        return false;
    }
    if val.head() != "+" {
        return false;
    }
    let call = val.get(1);
    let callee = call.get(1);
    if call.head() != "call" || callee.head() != "attribute"
        || callee.get(1) != st.get(1)
        || callee.get(2).str_of() != "get" {
        return false;
    }
    let args = call.get(2);
    if args.items().len() != 2 || args.get(0) != st.get(2) {
        return false;
    }
    if call.items().len() >= 4 && !call.get(3).items().is_empty() {
        return false; // keyword arguments: not this call's positional shape
    }
    pure_assign_operand(&st.get(2)) && pure_assign_operand(&args.get(1))
        && pure_assign_operand(&val.get(2))
}

// the value of a str-keyed dict store as the i64 riding the slot (py
// _conv_subscript_assign: _convert_node_to_kind(.., value_kind)). A
// pystr-domain value unboxes (pystr_to_rawstr: a fresh buffer the
// dict owns), an int passes through, a bool widens, a float rides its
// bit pattern. A raw str COPIES - the alias rule (py _coerce
// RAWSTR->RAWSTR: the dict owns its own buffer, a later `s += ..`
// must not rewrite the entry), and so does a str-returning call; a
// Json value is the tagged block's pointer (jsonparse_json
// parse_object o[key]=parse_value evidence). Other typed producers
// are not str values (loud, where the pointer rode the slot)
fn is_json_subscript(e: &Val) -> bool {
    if e.head() != "subscript" || e.get(1).head() != "name" { return false; }
    let bn = e.get(1).get(1).str_of();
    (LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &bn)) && lst_elem_ty(&bn) == "json")
        || FN_L.with(|t| t.borrow().iter().any(|(k, el)| k == &bn && el == "json"))
        || (DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &bn)) && dct_val_is_json(&bn))
}

fn dict_store_value_bits(b: &mut FnB, node: &Val, vv: Typed, vty: &str) -> String {
    let raw_copy = |b: &mut FnB, r: &str| {
        let cp = b.nx();
        b.line(format!(
            "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
        let pt = b.nx();
        b.line(format!(
            "  %\"{}\" = ptrtoint i8* %\"{}\" to i64", pt, cp));
        format!("%\"{}\"", pt)
    };
    match vty {
        "str" => match &vv {
            Typed::Str(r) => raw_copy(b, r),
            Typed::Inst(r) => {
                let is_str_call = node.head() == "call"
                    && node.get(1).head() == "name"
                    && FN_SIGS.with(|m| m.borrow().iter()
                        .find(|(k, _, _rty)| k == &node.get(1).get(1).str_of())
                        .map(|(_, _, rty)| rty == "str").unwrap_or(false));
                if !is_str_call { bail("dict str value"); }
                raw_copy(b, r)
            }
            Typed::PStr(_) | Typed::Pyo(_) => {
                let raw = to_raw(b, vv);
                let pt = b.nx();
                b.line(format!(
                    "  %\"{}\" = ptrtoint i8* {} to i64", pt, raw));
                format!("%\"{}\"", pt)
            }
            _ => bail("cannot coerce value to str for dict[str, str]"),
        },
        "Json" => match &vv {
            Typed::Inst(r) if is_json_expr(node) => {
                let pt = b.nx();
                b.line(format!(
                    "  %\"{}\" = ptrtoint i8* {} to i64", pt, r));
                format!("%\"{}\"", pt)
            }
            _ => bail("dict[str, Json] value must be Json"),
        },
        "float" => {
            let fref = match vv {
                Typed::F64(r) => r,
                Typed::I64(r) => to_f64_ref(b, &r),
                Typed::Bool(r) => {
                    let z = b.nx();
                    b.line(format!("  %\"{}\" = zext i1 {} to i64", z, r));
                    to_f64_ref(b, &format!("%\"{}\"", z))
                }
                Typed::Pyo(p) | Typed::PStr(p) => {
                    let u = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call double @\"unbox_float\"({{i32, i8*}}* {})",
                        u, p));
                    format!("%\"{}\"", u)
                }
                _ => bail("dict float value"),
            };
            let bt = b.nx();
            b.line(format!(
                "  %\"{}\" = bitcast double {} to i64", bt, fref));
            format!("%\"{}\"", bt)
        }
        "int" | "" => match vv {
            Typed::I64(r) => r,
            Typed::Bool(r) => {
                let z = b.nx();
                b.line(format!("  %\"{}\" = zext i1 {} to i64", z, r));
                format!("%\"{}\"", z)
            }
            Typed::Pyo(p) | Typed::PStr(p) => {
                let u = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i64 @\"unbox_int\"({{i32, i8*}}* {})",
                    u, p));
                format!("%\"{}\"", u)
            }
            _ => bail("dict int value"),
        },
        other => bail(&format!("dict value type '{}'", other)),
    }
}

fn emit_return_str_drops(b: &mut FnB, locals: &[String]) {
    for nm in locals {
        if FN_PARAM_NAMES.with(|p| p.borrow().contains(nm)) { continue; }
        let lf = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", lf, nm));
        b.silent();
        b.line(format!("  call void @\"rawstr_free\"(i8* %\"{}\")", lf));
    }
}

// P8 switch-path eligibility: every case is a plain int-const value
// pattern or the TRAILING unnamed wildcard, no guards, no duplicates,
// at least one value arm. Structural decision mirrored by the Python
// twin's _match_switch_arms (silu/typed_match.py) - keep both in lock
// step (reference/PROPOSALS.md P8).
// P8 switch-lowering plan: (literal-arm list, trailing wildcard)
type SwitchPlan = (Vec<(i64, Vec<Val>)>, Option<Vec<Val>>);

fn match_switch_arms(
    cases: &[Val],
) -> Option<SwitchPlan> {
    let mut arms: Vec<(i64, Vec<Val>)> = Vec::new();
    let mut wild: Option<Vec<Val>> = None;
    for (ci, c) in cases.iter().enumerate() {
        if c.head() != "match_case" {
            return None;
        }
        if !matches!(c.get(2), Val::Null) {
            return None;
        }
        let pat = c.get(1);
        if pat.head() == "match_as"
            && matches!(pat.get(1), Val::Null)
            && matches!(pat.get(2), Val::Null)
        {
            if wild.is_some() || ci + 1 != cases.len() {
                return None;
            }
            wild = Some(c.get(3).items());
            continue;
        }
        if pat.head() == "match_value" {
            let mv = pat.get(1);
            if mv.head() == "const" {
                if let Val::Int(v) = mv.get(1) {
                    if arms.iter().any(|(k, _)| *k == v) {
                        return None;
                    }
                    arms.push((v, c.get(3).items()));
                    continue;
                }
            }
        }
        return None;
    }
    if arms.is_empty() {
        None
    } else {
        Some((arms, wild))
    }
}

// P8 switch lowering: block creation order default, cases in source
// order, end is the byte contract with llvmlite; the switch renders
// as ONE line `switch i64 %v, label %d [i64 1, label %c i64 5, ...]`
// and consumes exactly one anonymous slot like br (numbering proven
// identical to cbranch; named blocks consume none). Case bodies close
// via the conv_block tail rule through MATCH_END; the default block
// is closed here. Returns true when the match terminated the block
// (trailing statement of a function: typed default ret, exactly like
// the chain arm).
fn conv_match_switch(
    b: &mut FnB,
    plan: &SwitchPlan,
    vref: &str,
    end_lbl: String,
    stmts: &[Val],
    i: usize,
    loops: &mut Vec<String>,
) -> bool {
    let (arms, wild) = plan;
    MATCH_END.with(|m| m.borrow_mut().push(end_lbl.clone()));
    let def_lbl = b.uniq_label("match_default");
    let def_b = b.add_block(&def_lbl);
    let mut case_lbls: Vec<String> = Vec::new();
    let mut case_bs: Vec<usize> = Vec::new();
    for _ in arms.iter() {
        let cl = b.uniq_label("match_case");
        let cb = b.add_block(&cl);
        case_lbls.push(cl);
        case_bs.push(cb);
    }
    let end_b = b.add_block(&end_lbl);
    let mut swline =
        format!("  switch i64 {}, label %\"{}\" [", vref, def_lbl);
    for (si, (sval, _)) in arms.iter().enumerate() {
        if si > 0 {
            swline.push(' ');
        }
        swline.push_str(&format!("i64 {}, label %\"{}\"", sval, case_lbls[si]));
    }
    swline.push(']');
    b.silent();
    b.line(swline);
    for (si, (_sval, sbody)) in arms.iter().enumerate() {
        b.pos(case_bs[si]);
        CASE_DEPTH.with(|c| {
            c.borrow_mut().push(LOOP_DEPTH.with(|d| *d.borrow()))
        });
        conv_block(b, sbody, loops);
        CASE_DEPTH.with(|c| c.borrow_mut().pop());
    }
    b.pos(def_b);
    if let Some(wbody) = wild {
        CASE_DEPTH.with(|c| {
            c.borrow_mut().push(LOOP_DEPTH.with(|d| *d.borrow()))
        });
        conv_block(b, wbody, loops);
        CASE_DEPTH.with(|c| c.borrow_mut().pop());
    }
    let term = b.blocks[b.cur].1.last()
        .map(|l| l.trim_start().starts_with("br ")
            || l.trim_start().starts_with("ret ")
            || l.trim_start().starts_with("unreachable"))
        .unwrap_or(false);
    if !term {
        b.silent();
        b.line(format!("  br label %\"{}\"", end_lbl));
    }
    MATCH_END.with(|m| m.borrow_mut().pop());
    b.pos(end_b);
    let is_last = i + 1 >= stmts.len();
    if is_last && IN_FN.with(|v| *v.borrow()) {
        let rty = FN_RET.with(|r| r.borrow().clone());
        b.silent();
        emit_default_ret(b, &rty);
        return true;
    }
    false
}

// recursive main-body statement converter; `loops` stacks enclosing
// loop-end labels for break. Returns true when the current block was
// terminated (break) so callers skip their trailing br.
fn conv_block(b: &mut FnB, stmts: &[Val], loops: &mut Vec<String>) -> bool {
    let mut i = 0usize;
    while i < stmts.len() {
        let st = stmts[i].clone();
        if !matches!(st, Val::List(_)) { i += 1; continue; }
        detach_keep_check(&st);
        answer_check(&st);
        if KEPT.with(|k| !k.borrow().is_empty()) { kept_scan(&st); }
        match st.head() {
            "line" => { b.line_store(st.get(1).int_of()); }
            "ann_assign" => { conv_ann_assign(b, &st); }
            "assign" => { conv_assign(b, &st); }
            "aug_assign" => {
                conv_aug_assign(b, &st, &global_slot);
            }
            "subscript_assign" => { conv_subscript_assign(b, &st); }
            "call" if st.get(1).head() == "name"
                     && st.get(1).get(1).str_of() == "print"
                     && !callee_is_bound("print") => {
                // (a `print` the program binds is the call statement
                // below, through call_program_name)
                conv_print(b, &st);
            }
            "call" if st.get(1).head() == "attribute"
                     && st.get(1).get(2).str_of() == "append" => {
                let recv = st.get(1).get(1);
                if recv.head() != "name" {
                    let raw_attr = recv.head() == "attribute"
                        && recv.get(1).head() == "name" && {
                            let bn = recv.get(1).get(1).str_of();
                            let fld = recv.get(2).str_of();
                            fn_ty_of(&bn).and_then(|c| class_fields(&c))
                                .and_then(|fs| fs.into_iter().find(|(f, _)| f == &fld))
                                .map(|(_, t)| t == "list:str").unwrap_or(false)
                        };
                    if raw_attr {
                        let fs = F_SLOTS.with(|f| f.borrow().clone());
                        let rv = eval_mod(b, &recv, &fs);
                        let list = match rv {
                            Typed::Inst(r) | Typed::Str(r) => r,
                            _ => bail("raw attr append"),
                        };
                        let args = st.get(2).items();
                        if args.len() != 1 { bail("append arity"); }
                        let av = eval_mod(b, &args[0], &fs);
                        let needs_copy = matches!(&av, Typed::Str(_) | Typed::Inst(_));
                        // P9: the arg's pystr->rawstr coercion temp (the
                        // PStr consts / str() calls too, not just the
                        // Pyo dynamic sources) and the char1 view temps
                        // die once the push has copied the bytes -
                        // matching the Python twin's name-diff free
                        let coerced = matches!(&av, Typed::PStr(_) | Typed::Pyo(_));
                        let r = to_raw(b, av);
                        // P9: the ORIGINAL (pre-copy) value is the
                        // registered owned temp - the push copies it,
                        // the original dies
                        let orig_owned = maybe_free_owned_probe(b, &r);
                        let orig = r.clone();
                        let r = if needs_copy {
                            let cp = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                            format!("%\"{}\"", cp)
                        } else { r };
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i64 @\"rawlist_str_push\"(i8* {}, i8* {})",
                            c, list, r));
                        if coerced {
                            CONCAT_TEMPS
                                .with(|t| t.borrow_mut().retain(|x| x != &orig));
                            b.silent();
                            b.line(format!(
                                "  call void @\"rawstr_free\"(i8* {})", orig));
                        } else {
                            let view_temp = TEMP_STRS
                                .with(|t| t.borrow().iter().any(|x| x == &orig));
                            if view_temp {
                                TEMP_STRS
                                    .with(|t| t.borrow_mut().retain(|x| x != &orig));
                                b.silent();
                                b.line(format!(
                                    "  call void @\"rawstr_free\"(i8* {})", orig));
                            } else if orig_owned {
                                maybe_free_owned(b, &orig);
                            }
                        }
                    } else {
                    let fs = F_SLOTS.with(|f| f.borrow().clone());
                    let rv = eval_mod(b, &recv, &fs);
                    let list = to_pyobj(b, rv);
                    let args = st.get(2).items();
                    if args.len() != 1 { bail("append arity"); }
                    let av = eval_mod(b, &args[0], &fs);
                    let arg = to_pyobj_expr(b, &args[0], av);
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call {{i32, i8*}}* @\"list_append\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
                        c, list, arg));
                    }
                } else {
                let obj = st.get(1).get(1).get(1).str_of();
                if !LST_SLOTS.with(|t| t.borrow().iter()
                        .any(|f| f == &obj))
                    && !FN_L.with(|t| t.borrow().iter()
                        .any(|(k, _)| k == &obj))
                    && !is_py(&obj) {
                    bail(&format!("append target {} in {}: locals={:?}", obj,
                        CUR_FN.with(|f| f.borrow().clone()),
                        FN_PY.with(|f| f.borrow().clone())));
                }
                let args = st.get(2).items();
                if args.len() != 1 { bail("append arity"); }
                let l = b.nx(); // object load first, then arg eval
                if !is_py(&obj) {
                b.line(format!("  %\"{}\" = load i8*, i8** {}",
                    l, lst_slot(&obj)));
                let elem = lst_elem_ty(&obj);
                let fs = F_SLOTS.with(|f| f.borrow().clone());
                let v = eval_mod(b, &args[0], &fs);
                if elem == "str" {
                    if !matches!(v, Typed::Str(_) | Typed::PStr(_) | Typed::Inst(_)
                        | Typed::Pyo(_)) {
                        bail(&format!("str append arg {:?} is_py={} locals={:?} v={:?}",
                            args[0], is_py(&args[0].get(1).str_of()),
                            FN_PY.with(|f| f.borrow().clone()), v));
                    }
                    // str append: to_raw, copy only an existing rawstr
                    let needs_copy = matches!(&v, Typed::Str(_) | Typed::Inst(_));
                    // P9: the arg's pystr->rawstr coercion temp (PStr
                    // consts / str() calls too) and char1 view temps die
                    // with the push - matching the Python twin
                    let coerced = matches!(&v, Typed::PStr(_) | Typed::Pyo(_));
                    let r = to_raw(b, v);
                    let orig_owned = maybe_free_owned_probe(b, &r);
                    let orig = r.clone();
                    let r = if needs_copy {
                        let cp = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                        format!("%\"{}\"", cp)
                    } else { r };
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i64 @\"rawlist_str_push\"(i8* %\"{}\", i8* {})",
                        c, l, r));
                    if coerced {
                        CONCAT_TEMPS
                            .with(|t| t.borrow_mut().retain(|x| x != &orig));
                        b.silent();
                        b.line(format!(
                            "  call void @\"rawstr_free\"(i8* {})", orig));
                    } else {
                        let view_temp = TEMP_STRS
                            .with(|t| t.borrow().iter().any(|x| x == &orig));
                        if view_temp {
                            TEMP_STRS
                                .with(|t| t.borrow_mut().retain(|x| x != &orig));
                            b.silent();
                            b.line(format!(
                                "  call void @\"rawstr_free\"(i8* {})", orig));
                        } else if orig_owned {
                            maybe_free_owned(b, &orig);
                        }
                    }
                } else if elem == "float" {
                    let r = to_f64(b, v);
                    let ib = b.nx();
                    b.line(format!(
                        "  %\"{}\" = bitcast double {} to i64", ib, r));
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i64 @\"rawlist_push\"(i8* %\"{}\", i64 %\"{}\")",
                        c, l, ib));
                } else if let Typed::Inst(r) = &v {
                    // a user-class instance belongs in a list of its own
                    // class (or of Json blocks); pushed into a list[int] it
                    // rode as its pointer's bits - the typed planes'
                    // compile-time refusal
                    if !is_class(&elem) && elem != "json" {
                        refuse_instance_operand(&args[0], "append to a list[int]");
                    }
                    // instance elements push as i64 (ptrtoint)
                    let pt = b.nx();
                    b.line(format!(
                        "  %\"{}\" = ptrtoint i8* {} to i64", pt, r));
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i64 @\"rawlist_push\"(i8* %\"{}\", i64 %\"{}\")",
                        c, l, pt));
                } else {
                    let Typed::I64(r) = &v else {
                        bail(&format!("append type {} in {}: {:?}", elem,
                            CUR_FN.with(|f| f.borrow().clone()), v)) };
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i64 @\"rawlist_push\"(i8* %\"{}\", i64 {})",
                        c, l, r));
                }
                } else {
                    // dynamic append: list_append(pyobj, pyobj)
                    check_comp_dead(&obj);
                    b.line(format!(
                        "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}",
                        l, py_slot(&obj)));
                    let fs2 = F_SLOTS.with(|f| f.borrow().clone());
                    let v = eval_mod(b, &args[0], &fs2);
                    let r = to_pyobj_expr(b, &args[0], v);
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call {{i32, i8*}}* @\"list_append\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {})",
                        c, l, r));
                }
                }
            }
            "call" => {
                // bare expression statement: valued call, discard result
                let fs = F_SLOTS.with(|f| f.borrow().clone());
                let rv = eval_mod(b, &st, &fs);
                // P9: a discarded rawstr result is a statement temporary
                // - the Python twin frees it like a Rust end-of-statement
                // drop (the assignment family aliases slot storage and is
                // dispatched by its own arms, never here)
                if let Typed::Str(r) = rv {
                    // ... unless it borrows a str-valued dict's entry
                    // (d.get(k) / d.setdefault(k, v) as a statement):
                    // the dict keeps that buffer (mirror of
                    // _mark_borrowed_str)
                    if !borrows_dict_entry(&st) {
                        b.silent();
                        b.line(format!(
                            "  call void @\"rawstr_free\"(i8* {})", r));
                    }
                }
            }
            "while" => {
                let body = st.get(2).items();
                clear_py_kinds_for(&body);
                let cond_lbl = b.uniq_label("while_cond");
                let cond_b = b.add_block(&cond_lbl);
                let body_lbl = b.uniq_label("while_body");
                let body_b = b.add_block(&body_lbl);
                let end_lbl = b.uniq_label("while_end");
                let end_b = b.add_block(&end_lbl);
                b.silent();
                b.line(format!("  br label %\"{}\"", cond_lbl));
                b.pos(cond_b);
                let ic = emit_cond(b, &st.get(1));
                b.silent();
                b.line(format!(
                    "  br i1 {}, label %\"{}\", label %\"{}\"",
                    ic, body_lbl, end_lbl));
                b.pos(body_b);
                loops.push(end_lbl.clone());
                CONTINUE_TO.with(|c| c.borrow_mut().push(cond_lbl.clone()));
                LOOP_DEPTH.with(|d| *d.borrow_mut() += 1);
                conv_block(b, &body, loops);
                LOOP_DEPTH.with(|d| *d.borrow_mut() -= 1);
                CONTINUE_TO.with(|c| { c.borrow_mut().pop(); });
                loops.pop();
                b.silent();
                b.line(format!("  br label %\"{}\"", cond_lbl));
                b.pos(end_b);
            }
            "for" => {
                refuse_bound_loop_head(&st.get(2));
                let iter_is_buf = st.get(2).head() == "name"
                    && is_local_buf(&st.get(2).get(1).str_of());
                let dynamic_for = iter_is_buf
                    || st.get(2).head() != "name"
                    || is_py(&st.get(2).get(1).str_of());
                let is_range = st.get(2).head() == "call"
                    && st.get(2).get(1).head() == "name"
                    && st.get(2).get(1).get(1).str_of() == "range";
                if !iter_is_buf && is_str_expr(&st.get(2)) {
                    conv_str_for(b, &st, loops);
                } else if is_range {
                    conv_range_for(b, &st, loops);
                } else if dynamic_for {
                    conv_dyn_for(b, &st, loops);
                } else {
                if st.get(1).head() != "name" { bail("for target"); }
                if st.get(2).head() != "name" { bail("for iter"); }
                if !st.get(4).items().is_empty() { bail("for orelse"); }
                let target = st.get(1).get(1).str_of();
                let iname = st.get(2).get(1).str_of();
                if !LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &iname))
                    && !FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == &iname)) {
                    bail(&format!("for iter type in {}: {:?}",
                        CUR_FN.with(|f| f.borrow().clone()), st));
                }
                let elem = lst_elem_ty(&iname);
                let local_target = IN_FN.with(|v| *v.borrow());
                // the iterator's index is registered BEFORE the target:
                // the prologue prints allocas in reverse registration
                // order, and the Python plane puts the target first
                // (probe func/typed_container_params)
                let idxn = entry_alloca(b, "riter_idx", "int");
                if local_target {
                    if elem == "str" && !is_local_s(&target) {
                        guard_for_target(&target, "str", "for target");
                        FN_ALLOCAS.with(|f| f.borrow_mut()
                            .push((target.clone(), "str".into())));
                        FN_S.with(|f| f.borrow_mut().push(target.clone()));
                    } else if elem != "str" && !is_local_i(&target) {
                        guard_for_target(&target, "int", "for target");
                        FN_ALLOCAS.with(|f| f.borrow_mut()
                            .push((target.clone(), "int".into())));
                        FN_I.with(|f| f.borrow_mut().push(target.clone()));
                    }
                } else {
                    if is_declared(&target) { bail("dup for target"); }
                    tail_push(format!("@\"{}\" = global i64 0", target));
                }
                let target_slot = if local_target { format!("%\"{}\"", target) }
                                  else { format!("@\"{}\"", target) };
                let body = st.get(3).items();

                let l = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** {}", l, lst_slot(&iname)));
                b.silent();
                b.line(format!("  store i64 0, i64* %\"{}\"", idxn));
                let rc_lbl = b.uniq_label("riter_cond");
                b.silent();
                b.line(format!("  br label %\"{}\"", rc_lbl));
                let cond_b = b.add_block(&rc_lbl);
                let rb_lbl = b.uniq_label("riter_body");
                let body_b = b.add_block(&rb_lbl);
                let ri_lbl = b.uniq_label("riter_incr");
                let incr_b = b.add_block(&ri_lbl);
                let re_lbl = b.uniq_label("riter_end");
                let end_b = b.add_block(&re_lbl);
                b.pos(cond_b);
                let idx = b.nx();
                b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", idx, idxn));
                // an index walk over the LIVE length (CPython's list
                // iterator): the length is read every iteration
                let lenc = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i64 @\"rawlist_len\"(i8* %\"{}\")", lenc, l));
                let ic = b.nx();
                b.line(format!(
                    "  %\"{}\" = icmp slt i64 %\"{}\", %\"{}\"", ic, idx, lenc));
                b.silent();
                b.line(format!(
                    "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
                    ic, rb_lbl, re_lbl));
                b.pos(body_b);
                let bc = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast i8* %\"{}\" to {{i64, i64, i8*}}*", bc, l));
                let gp = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr {{i64, i64, i8*}}, {{i64, i64, i8*}}* %\"{}\", i32 0, i32 2",
                    gp, bc));
                let dp = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", dp, gp));
                let bc2 = b.nx();
                b.line(format!("  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc2, dp));
                let ep = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr i64, i64* %\"{}\", i64 %\"{}\"",
                    ep, bc2, idx));
                let el = b.nx();
                b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", el, ep));
                if elem == "str" {
                    let pt = b.nx();
                    b.line(format!("  %\"{}\" = inttoptr i64 %\"{}\" to i8*", pt, el));
                    let cp = b.nx();
                    b.line(format!("  %\"{}\" = call i8* @\"rawstr_copy\"(i8* %\"{}\")", cp, pt));
                    let old = b.nx();
                    b.line(format!("  %\"{}\" = load i8*, i8** {}", old, target_slot));
                    b.silent();
                    b.line(format!("  call void @\"rawstr_free\"(i8* %\"{}\")", old));
                    b.silent();
                    b.line(format!("  store i8* %\"{}\", i8** {}", cp, target_slot));
                } else {
                    b.silent();
                    b.line(format!("  store i64 %\"{}\", i64* {}", el, target_slot));
                }
                loops.push(re_lbl.clone());
                CONTINUE_TO.with(|c| c.borrow_mut().push(ri_lbl.clone()));
                LOOP_DEPTH.with(|d| *d.borrow_mut() += 1);
                conv_block(b, &body, loops);
                LOOP_DEPTH.with(|d| *d.borrow_mut() -= 1);
                CONTINUE_TO.with(|c| { c.borrow_mut().pop(); });
                loops.pop();
                b.silent();
                b.line(format!("  br label %\"{}\"", ri_lbl));
                b.pos(incr_b);
                let il = b.nx();
                b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", il, idxn));
                let ia = b.nx();
                b.line(format!("  %\"{}\" = add i64 %\"{}\", 1", ia, il));
                b.silent();
                b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", ia, idxn));
                b.silent();
                b.line(format!("  br label %\"{}\"", rc_lbl));
                b.pos(end_b);
                }
            }
            "if" => {
                let then_body = st.get(2).items();
                let orelse = st.get(3).items();
                let ic = emit_cond(b, &st.get(1));
                let t_lbl = b.uniq_label("if_then");
                let t_b = b.add_block(&t_lbl);
                let e_lbl = b.uniq_label("if_else");
                let e_b = b.add_block(&e_lbl);
                let m_lbl = b.uniq_label("if_merge");
                let m_b = b.add_block(&m_lbl);
                b.silent();
                b.line(format!(
                    "  br i1 {}, label %\"{}\", label %\"{}\"", ic, t_lbl, e_lbl));
                b.pos(t_b);
                let saved_pk = if IN_FN.with(|v| *v.borrow()) {
                    FN_PY_KIND.with(|m| m.borrow().clone())
                } else {
                    MOD_PY_KIND.with(|m| m.borrow().clone())
                };
                LOOP_DEPTH.with(|d| *d.borrow_mut() += 1);
                let t_term = conv_block(b, &then_body, loops);
                LOOP_DEPTH.with(|d| *d.borrow_mut() -= 1);
                if !t_term {
                    b.silent();
                    b.line(format!("  br label %\"{}\"", m_lbl));
                }
                if IN_FN.with(|v| *v.borrow()) {
                    FN_PY_KIND.with(|m| *m.borrow_mut() = saved_pk.clone());
                } else {
                    MOD_PY_KIND.with(|m| *m.borrow_mut() = saved_pk.clone());
                }
                b.pos(e_b);
                LOOP_DEPTH.with(|d| *d.borrow_mut() += 1);
                let e_term = conv_block(b, &orelse, loops);
                LOOP_DEPTH.with(|d| *d.borrow_mut() -= 1);
                if !e_term {
                    b.silent();
                    b.line(format!("  br label %\"{}\"", m_lbl));
                }
                if IN_FN.with(|v| *v.borrow()) {
                    FN_PY_KIND.with(|m| *m.borrow_mut() = saved_pk);
                } else {
                    MOD_PY_KIND.with(|m| *m.borrow_mut() = saved_pk);
                }
                clear_py_kinds_for(&then_body);
                clear_py_kinds_for(&orelse);
                b.pos(m_b);
            }
            "return" if IN_FN.with(|v| *v.borrow()) => {
                let rty = FN_RET.with(|r| r.borrow().clone());
                let fs = F_SLOTS.with(|f| f.borrow().clone());
                let mut v = if matches!(st.get(1), Val::Null) {
                    match rty.as_str() {
                        "none" | "pyobj" => Typed::Pyo("null".into()),
                        "int" => Typed::I64("0".into()),
                        "bool" => Typed::Bool("false".into()),
                        "float" => Typed::F64(double_bits(0.0)),
                        "str" => {
                            let gname = add_str("");
                            let g = b.nx();
                            b.line(format!(
                                "  %\"{}\" = getelementptr [1 x i8], [1 x i8]* @\"{}\", i32 0, i32 0",
                                g, gname));
                            let c = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i8* @\"rawstr_new_copy\"(i8* %\"{}\", i64 0)",
                                c, g));
                            Typed::Str(format!("%\"{}\"", c))
                        }
                        _ => Typed::Inst("null".into()),
                    }
                } else {
                    eval_mod(b, &st.get(1), &fs)
                };
                // rawstr returns are copied before any local drops
                if rty == "str" && !matches!(st.get(1), Val::Null) {
                    v = match v {
                        Typed::Str(r) | Typed::Inst(r) => {
                            none_as_str(&r);
                            let cp = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                            Typed::Str(format!("%\"{}\"", cp))
                        }
                        Typed::PStr(_) | Typed::Pyo(_) => {
                            let r = to_raw(b, v);
                            Typed::Str(r)
                        }
                        other => other,
                    };
                }
                let locals = FN_S.with(|y| y.borrow().clone());
                // Json returns box first, then free the str locals (the
                // tagged_new_ptr/copy precede the ch free, parse_value
                // evidence); other returns free before the value dispatch
                if rty != "json" && rty != "pyobj" && rty != "none" {
                for nm in locals.iter() {
                    if FN_PARAM_NAMES.with(|p| p.borrow().contains(nm)) {
                        continue;
                    }
                    let lf = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** %\"{}\"", lf, nm));
                    b.silent();
                    b.line(format!(
                        "  call void @\"rawstr_free\"(i8* %\"{}\")", lf));
                }
                }
                if rty == "float" {
                    let r = to_f64(b, v);
                    b.silent();
                    b.line(format!("  ret double {}", r));
                } else if let Typed::Pyo(r) = &v {
                    // a box is only a valid answer for a function that
                    // returns one. An int-returning function unboxes
                    // (`return xs[n - 1]` in an `-> int` function); the
                    // pointer used to be returned from the i64 function
                    // as is, which clang rejects
                    let int_rty = !matches!(rty.as_str(),
                        "none" | "pyobj" | "float" | "bool" | "str" | "json" | "buf")
                        && !rty.starts_with("list:") && !rty.starts_with("inst:")
                        && !rty.starts_with("dict:");
                    if rty.starts_with("dict:") {
                        // a dynamic value returned from a dict-annotated
                        // function is unboxed into that kind (the Python
                        // plane's _coerce -> _unbox -> a fresh rawdict).
                        // The copy is invisible only when the box is a
                        // container nobody else holds - the Python plane
                        // follows it otherwise (_detach_copy_is_seen);
                        // this oracle stops here.
                        if !dyn_unbox_is_fresh(a_at(&st, 1)) {
                            bail(&format!(
                                "returning a boxed value from a {} function: the box \
                                 may be the container of a name, and this oracle has no \
                                 analysis that follows the copy the unbox makes of it",
                                rty));
                        }
                        let conv = match dict_unbox_fn(&rty) {
                            Some(c) => c,
                            None => bail(&format!(
                                "returning a boxed value from a {} function", rty)),
                        };
                        let u = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"{}\"({{i32, i8*}}* {})",
                            u, conv, r));
                        b.silent();
                        b.line(format!("  ret i8* %\"{}\"", u));
                    } else if int_rty {
                        let u = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i64 @\"unbox_int\"({{i32, i8*}}* {})",
                            u, r));
                        b.silent();
                        b.line(format!("  ret i64 %\"{}\"", u));
                    } else if rty == "pyobj" || rty == "none" {
                        emit_return_str_drops(b, &locals);
                        b.silent();
                        b.line(format!(
                            "  ret {{i32, i8*}}* {}", r));
                    } else {
                        bail(&format!("returning a boxed value from a {} function", rty));
                    }
                } else if rty == "pyobj" || rty == "none" {
                    let r = to_pyobj_expr(b, &st.get(1), v);
                    emit_return_str_drops(b, &locals);
                    b.silent();
                    b.line(format!("  ret {{i32, i8*}}* {}", r));
                } else if rty == "json" {
                    // Json return: box the value into a tagged block, THEN
                    // free the str locals (ch free follows tagged_new_ptr,
                    // parse_value evidence)
                    macro_rules! free_str_locals {
                        ($bb:expr) => {
                            for nm in locals.iter() {
                                if FN_PARAM_NAMES.with(|p| p.borrow().contains(nm)) {
                                    continue;
                                }
                                let lf = $bb.nx();
                                $bb.line(format!(
                                    "  %\"{}\" = load i8*, i8** %\"{}\"", lf, nm));
                                $bb.silent();
                                $bb.line(format!(
                                    "  call void @\"rawstr_free\"(i8* %\"{}\")", lf));
                            }
                        };
                    }
                    let src = &st.get(1);
                    let callee_json = src.head() == "call"
                        && src.get(1).head() == "name"
                        && FN_SIGS.with(|m| m.borrow().iter().any(|(k, _, r)|
                            *k == src.get(1).get(1).str_of() && r == "json"));
                    if callee_json {
                        let r = match &v {
                            Typed::Inst(r) | Typed::Str(r) => r.clone(),
                            _ => bail("json ret callee"),
                        };
                        free_str_locals!(b);
                        b.silent();
                        b.line(format!("  ret i8* {}", r));
                    } else {
                        // decide the box kind from the SOURCE type: a call
                        // uses the callee's return type (parse_string->str
                        // yields Inst, not Str), a local name uses its
                        // container registration (list[Json]/dict[Json])
                        let callee_rty = if src.head() == "call"
                            && src.get(1).head() == "name" {
                            FN_SIGS.with(|m| m.borrow().iter()
                                .find(|(k, _, _)| *k == src.get(1).get(1).str_of())
                                .map(|(_, _, r)| r.clone()))
                        } else { None };
                        let (tag, is_ptr, copy) = match callee_rty.as_deref() {
                            Some("str") => (4, true, true),
                            Some("int") => (1, false, false),
                            _ => match &v {
                                Typed::I64(_) => (1, false, false),
                                Typed::Str(_) => (4, true, true),
                                _ if src.head() == "name"
                                    && FN_L.with(|l| l.borrow().iter().any(|(k, _)|
                                        *k == src.get(1).str_of())) => (5, true, false),
                                _ if src.head() == "name"
                                    && FN_D.with(|l| l.borrow().iter()
                                        .any(|k| *k == src.get(1).str_of())) => (6, true, false),
                                _ => bail("json ret src"),
                            },
                        };
                        let r = match &v {
                            Typed::I64(r) => r.clone(),
                            Typed::Str(r) | Typed::Inst(r) => r.clone(),
                            _ => bail("json ret val"),
                        };
                        if is_ptr {
                            // str payload is copied first; list/dict not
                            let r2 = if copy {
                                let cp = b.nx();
                                b.line(format!(
                                    "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                                format!("%\"{}\"", cp)
                            } else { r };
                            let c = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i8* @\"tagged_new_ptr\"(i32 {}, i8* {})",
                                c, tag, r2));
                            free_str_locals!(b);
                            b.silent();
                            b.line(format!("  ret i8* %\"{}\"", c));
                        } else {
                            let c = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i8* @\"tagged_new_scalar\"(i32 {}, i64 {})",
                                c, tag, r));
                            free_str_locals!(b);
                            b.silent();
                            b.line(format!("  ret i8* %\"{}\"", c));
                        }
                    }
                } else if rty == "bool" {
                    let Typed::Bool(r) = v else { bail("ret bool type") };
                    b.silent();
                    b.line(format!("  ret i1 {}", r));
                } else if rty.starts_with("inst:") || rty == "str"
                    || rty == "buf" || rty.starts_with("list:")
                    || rty.starts_with("dict:") {
                    match v {
                        Typed::Inst(r) | Typed::Str(r) => {
                            b.silent();
                            b.line(format!("  ret i8* {}", r));
                        }
                        Typed::I64(r) => {
                            let pt = b.nx();
                            b.line(format!(
                                "  %\"{}\" = inttoptr i64 {} to i8*",
                                pt, r));
                            b.silent();
                            b.line(format!(
                                "  ret i8* %\"{}\"", pt));
                        }
                        _ => bail("ret ptr type"),
                    }
                } else if rty == "int" {
                    let Typed::I64(r) = &v else {
                        bail(&format!("ret type {} in {}: {:?}", rty,
                            CUR_FN.with(|f| f.borrow().clone()), v)) };
                    b.silent();
                    b.line(format!("  ret i64 {}", r));
                } else {
                    bail(&format!("unsupported ret type {} in {}: {:?}", rty,
                        CUR_FN.with(|f| f.borrow().clone()), v));
                }
                return true;
            }
            "break" => {
                let end = loops.last().cloned()
                    .unwrap_or_else(|| bail("break outside loop"));
                b.silent();
                b.line(format!("  br label %\"{}\"", end));
                return true;
            }
            "continue" => {
                let target = CONTINUE_TO.with(|c| c.borrow().last().cloned())
                    .unwrap_or_else(|| bail("continue outside loop"));
                b.silent();
                b.line(format!("  br label %\"{}\"", target));
                return true;
            }
            "enum_def" => {
                // enums are compile-time tables, not module globals
            }
            "from_import" | "import" => {
                // pinned frontend imports are compile-time/no-op declarations:
                // no code and no module global slot
            }
            "class_def" => {
                // classes are layouts only; each method has a predeclared
                // function global, just like a top-level def
            }
            "match" => {
                // scrutinee read once, then a case_next chain; wildcard
                // cases br through case_next.N to match_end (calc)
                let fs = F_SLOTS.with(|f| f.borrow().clone());
                let sv = eval_mod(b, &st.get(1), &fs);
                let cases = st.get(2).items();
                let end_lbl = b.uniq_label("match_end");
                let pyo_ref = match &sv {
                    Typed::Pyo(r) => Some(r.clone()),
                    _ => None,
                };
                let vref = match sv.clone() {
                    Typed::I64(r) => r,
                    _ => {
                        if pyo_ref.is_none() {
                            bail("match scrutinee");
                        }
                        String::new()
                    }
                };
                if !vref.is_empty() {
                    if let Some(sw_plan) = match_switch_arms(&cases) {
                        if conv_match_switch(b, &sw_plan, &vref,
                            end_lbl.clone(), stmts, i, loops) {
                            return true;
                        }
                        i += 1;
                        continue;
                    }
                }
                MATCH_END.with(|m| m.borrow_mut().push(end_lbl.clone()));
                for (ci, c) in cases.iter().enumerate() {
                    // match_case = [match_case, pattern, guard, body]
                    let pat = c.get(1);
                    let cbody = c.get(3).items();
                    let body_lbl = b.uniq_label("case_body");
                    let next_lbl = b.uniq_label("case_next");
                    if ci == 0 {
                        // match_end created BEFORE case_body (ref order)
                        let eb = b.add_block(&end_lbl);
                        let _ = eb;
                        let bb = b.add_block(&body_lbl);
                        let _ = bb;
                        let nb = b.add_block(&next_lbl);
                        let _ = nb;
                    } else {
                        let bb = b.add_block(&body_lbl);
                        let _ = bb;
                        let nb = b.add_block(&next_lbl);
                        let _ = nb;
                    }
                    if !matches!(c.get(2), Val::Null) {
                        bail("match guard");
                    }
                    if pat.head() == "match_class" {
                        // dynamic class: validate pattern before emitting
                        // (mirroring silu/typed_match.py::_match_class_head)
                        let pr = pyo_ref.clone().unwrap_or_else(|| {
                            bail("match_class scrutinee") });
                        let cls_node = pat.get(1);
                        if cls_node.head() != "name" {
                            bail("class patterns need a known class name");
                        }
                        let cn = cls_node.get(1).str_of();
                        let fields = class_fields(&cn)
                            .unwrap_or_else(|| bail(&format!(
                                "class patterns need a known class name, got {}", cn)));
                        let cid_val = class_cid(&cn);
                        if cid_val == 0 {
                            bail(&format!("unknown class in pattern: {}", cn));
                        }
                        let check_cap = |sub: &Val| -> Option<String> {
                            if sub.head() == "match_as" && matches!(sub.get(1), Val::Null) {
                                if let Val::Str(nm) = sub.get(2) {
                                    if !nm.is_empty() { return Some(nm); }
                                }
                            }
                            None
                        };
                        let mut bindings: Vec<(String, usize, String)> = Vec::new();
                        for (pos_i, sub) in pat.get(2).items().iter().enumerate() {
                            let bname = check_cap(sub).unwrap_or_else(|| bail(
                                "class patterns support simple captures (case C(x) / C(k=x))"));
                            if pos_i >= fields.len() {
                                bail(&format!(
                                    "class pattern for '{}' binds more captures than the class has fields",
                                    cn));
                            }
                            if bindings.iter().any(|(n, _, _)| n == &bname) {
                                bail(&format!(
                                    "duplicate capture name '{}' in class pattern", bname));
                            }
                            bindings.push((bname, pos_i, fields[pos_i].1.clone()));
                        }
                        let cap_fields = pat.get(3).items();
                        let cap_binds = pat.get(4).items();
                        if cap_fields.len() != cap_binds.len() {
                            bail("class pattern keyword mismatch");
                        }
                        for (attr_v, sub) in cap_fields.iter().zip(cap_binds.iter()) {
                            let fname = attr_v.str_of();
                            let fi = fields.iter().position(|(f, _)| f == &fname)
                                .unwrap_or_else(|| bail(&format!(
                                    "class pattern for '{}' references unknown field '{}'",
                                    cn, fname)));
                            let bname = check_cap(sub).unwrap_or_else(|| bail(
                                "class patterns support simple captures (case C(x) / C(k=x))"));
                            if bindings.iter().any(|(n, _, _)| n == &bname) {
                                bail(&format!(
                                    "duplicate capture name '{}' in class pattern", bname));
                            }
                            bindings.push((bname, fi, fields[fi].1.clone()));
                        }
                        let cid = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i64 @\"pyobj_instance_cid\"({{i32, i8*}}* {})",
                            cid, pr));
                        let eq = b.nx();
                        b.line(format!(
                            "  %\"{}\" = icmp eq i64 %\"{}\", {}",
                            eq, cid, cid_val));
                        b.silent();
                        b.line(format!(
                            "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
                            eq, body_lbl, next_lbl));
                        // captures in the body block: instance_ptr + field
                        let bi = b.blocks.iter()
                            .position(|(l, _)| l == &body_lbl)
                            .unwrap_or_else(|| bail("case body missing"));
                        b.pos(bi);
                        let ptr = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"pyobj_instance_ptr\"({{i32, i8*}}* {})",
                            ptr, pr));
                        let in_fn = IN_FN.with(|v| *v.borrow());
                        for (bname, fi, fty) in bindings {
                            let target_kind = match fty.as_str() {
                                "str" => "str",
                                "list" | "dict" => "pyobj",
                                "int" => "int",
                                "float" => "float",
                                _ if is_enum(&fty) => "int",
                                _ => bail(&format!(
                                    "class pattern capture of field type '{}'", fty)),
                            };
                            let reusing = if in_fn {
                                if let Some(prev) = existing_fn_slot_kind(&bname) {
                                    if prev != target_kind {
                                        bail(&format!(
                                            "class pattern capture '{}' ({}) conflicts with existing local slot ({})",
                                            bname, target_kind, prev));
                                    }
                                    true
                                } else { false }
                            } else if let Some(prev) = existing_mod_slot_kind(&bname) {
                                if prev != target_kind {
                                    bail(&format!(
                                        "class pattern capture '{}' ({}) conflicts with existing global slot ({})",
                                        bname, target_kind, prev));
                                }
                                true
                            } else { false };
                            let off = (fi * 8) as i64;
                            let gp = b.nx();
                            b.line(format!(
                                "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 {}",
                                gp, ptr, off));
                            let slot_ref_str = if in_fn {
                                format!("%\"{}\"", bname)
                            } else {
                                format!("@\"{}\"", bname)
                            };
                            match target_kind {
                                "str" => {
                                    let bc = b.nx();
                                    b.line(format!(
                                        "  %\"{}\" = bitcast i8* %\"{}\" to i8**", bc, gp));
                                    let ld = b.nx();
                                    b.line(format!(
                                        "  %\"{}\" = load i8*, i8** %\"{}\"", ld, bc));
                                    // capture -> raw str, COPY first
                                    let cp = b.nx();
                                    b.line(format!(
                                        "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* %\"{}\")",
                                        cp, ld));
                                    if !reusing {
                                        if in_fn {
                                            FN_ALLOCAS.with(|f| f.borrow_mut()
                                                .push((bname.clone(), "str".into())));
                                            FN_S.with(|t| t.borrow_mut().push(bname.clone()));
                                            b.silent(); // entry null-store slot
                                        } else {
                                            tail_push(format!(
                                                "@\"{}\" = global i8* null", bname));
                                            STR_SLOTS.with(|t| t.borrow_mut().push(bname.clone()));
                                        }
                                    }
                                    b.silent();
                                    b.line(format!(
                                        "  store i8* %\"{}\", i8** {}", cp, slot_ref_str));
                                }
                                "pyobj" => {
                                    let bc = b.nx();
                                    b.line(format!(
                                        "  %\"{}\" = bitcast i8* %\"{}\" to {{i32, i8*}}**", bc, gp));
                                    let ld = b.nx();
                                    b.line(format!(
                                        "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** %\"{}\"", ld, bc));
                                    if !reusing {
                                        if in_fn {
                                            FN_ALLOCAS.with(|f| f.borrow_mut()
                                                .push((bname.clone(), "pyobj".into())));
                                            FN_PY.with(|t| t.borrow_mut().push(bname.clone()));
                                            PY_SLOTS.with(|t| t.borrow_mut().push(bname.clone()));
                                        } else {
                                            tail_push(format!(
                                                "@\"{}\" = global {{i32, i8*}}* null", bname));
                                            PY_SLOTS.with(|t| t.borrow_mut().push(bname.clone()));
                                        }
                                    }
                                    revive_comp_dead(&bname);
                                    set_py_kind(&bname, if fty == "list" { Some("seq") } else { Some("dict") });
                                    b.silent();
                                    b.line(format!(
                                        "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", ld, slot_ref_str));
                                }
                                "float" => {
                                    let bc = b.nx();
                                    b.line(format!(
                                        "  %\"{}\" = bitcast i8* %\"{}\" to double*", bc, gp));
                                    let ld = b.nx();
                                    b.line(format!(
                                        "  %\"{}\" = load double, double* %\"{}\"", ld, bc));
                                    if !reusing {
                                        if in_fn {
                                            FN_ALLOCAS.with(|f| f.borrow_mut()
                                                .push((bname.clone(), "float".into())));
                                            FN_F.with(|t| t.borrow_mut().push(bname.clone()));
                                        } else {
                                            tail_push(format!(
                                                "@\"{}\" = global double {}", bname, double_bits(0.0)));
                                            F_SLOTS.with(|t| t.borrow_mut().push(bname.clone()));
                                        }
                                    }
                                    b.silent();
                                    b.line(format!(
                                        "  store double %\"{}\", double* {}", ld, slot_ref_str));
                                }
                                _ => {
                                    let bc = b.nx();
                                    b.line(format!(
                                        "  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc, gp));
                                    let ld = b.nx();
                                    b.line(format!(
                                        "  %\"{}\" = load i64, i64* %\"{}\"", ld, bc));
                                    if !reusing {
                                        if in_fn {
                                            FN_ALLOCAS.with(|f| f.borrow_mut()
                                                .push((bname.clone(), "int".into())));
                                            FN_I.with(|t| t.borrow_mut().push(bname.clone()));
                                        } else {
                                            tail_push(format!(
                                                "@\"{}\" = global i64 0", bname));
                                        }
                                    }
                                    b.silent();
                                    b.line(format!(
                                        "  store i64 %\"{}\", i64* {}", ld, slot_ref_str));
                                }
                            }
                        }
                        // continue converting the case body after captures
                        CASE_DEPTH.with(|c| c.borrow_mut()
                            .push(LOOP_DEPTH.with(|d| *d.borrow())));
                        conv_block(b, &cbody, loops);
                        CASE_DEPTH.with(|c| c.borrow_mut().pop());
                        let ni = b.blocks.iter()
                            .position(|(l, _)| l == &next_lbl)
                            .unwrap_or_else(|| bail("case next missing"));
                        b.pos(ni);
                        continue;
                    }
                    if pat.head() == "match_value" {
                        let mv = pat.get(1);
                        let variant = mv.get(2).str_of();
                        let enum_ = mv.get(1).get(1).str_of();
                        let k = enum_val(&enum_, &variant)
                            .unwrap_or_else(|| bail("enum variant"));
                        let eq = b.nx();
                        b.line(format!(
                            "  %\"{}\" = icmp eq i64 {}, {}",
                            eq, vref, k));
                        b.silent();
                        b.line(format!(
                            "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
                            eq, body_lbl, next_lbl));
                    } else if pat.head() == "match_as"
                        && matches!(pat.get(1), Val::Null)
                        && matches!(pat.get(2), Val::Null) {
                        // wildcard: case_next brs to the wildcard BODY
                        b.silent();
                        b.line(format!("  br label %\"{}\"", body_lbl));
                    } else {
                        bail("unsupported match pattern");
                    }
                    let bi = b.blocks.iter().position(|(l, _)| l == &body_lbl)
                        .unwrap_or_else(|| bail("case body missing"));
                    b.pos(bi);
                    CASE_DEPTH.with(|c| c.borrow_mut()
                        .push(LOOP_DEPTH.with(|d| *d.borrow())));
                    conv_block(b, &cbody, loops);
                    CASE_DEPTH.with(|c| c.borrow_mut().pop());
                    let ni = b.blocks.iter()
                        .position(|(l, _)| l == &next_lbl)
                        .unwrap_or_else(|| bail("case next missing"));
                    b.pos(ni);
                }
                // trailing case_next brs to match_end
                b.silent();
                b.line(format!("  br label %\"{}\"", end_lbl));
                MATCH_END.with(|m| m.borrow_mut().pop());
                let e_idx = b.blocks.iter()
                    .position(|(l, _)| l == &end_lbl);
                let is_last = i + 1 >= stmts.len();
                if let Some(i2) = e_idx {
                    b.pos(i2);
                    if is_last && IN_FN.with(|v| *v.borrow()) {
                        // trailing match: typed default ret in match_end;
                        // the parent-merge branch (if any) is emitted by
                        // the enclosing block's fallthrough rule
                        let rty = FN_RET.with(|r| r.borrow().clone());
                        b.silent();
                        emit_default_ret(b, &rty);
                        return true;
                    }
                }
                // match_end is a merge block: following stmts flow here;
                // when this match was nested, the parent's fallthrough
                // rule appends br match_end.<parent> to this block
            }
"raise" => {
                // raise SystemExit(N): free str locals, trunc, exit
                let locals = FN_S.with(|y| y.borrow().clone());
                for nm in locals.iter() {
                    if FN_PARAM_NAMES.with(|p| p.borrow().contains(nm)) {
                        continue;
                    }
                    let lf = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** %\"{}\"", lf, nm));
                    b.silent();
                    b.line(format!(
                        "  call void @\"rawstr_free\"(i8* %\"{}\")", lf));
                }
                let arg = st.get(1);
                if arg.head() != "call"
                    || arg.get(1).get(1).str_of() != "SystemExit" {
                    bail("raise target");
                }
                let a = &arg.get(2).items()[0];
                if !matches!(a.get(1), Val::Int(_)) { bail("exit arg"); }
                let fs = F_SLOTS.with(|f| f.borrow().clone());
                let v = eval_mod(b, a, &fs);
                let Typed::I64(r) = v else { bail("exit arg type") };
                let t = b.nx();
                b.line(format!("  %\"{}\" = trunc i64 {} to i32", t, r));
                b.silent();
                b.line(format!("  call void @\"exit\"(i32 %\"{}\")", t));
                b.silent();
                b.line("  unreachable".into());
                return true;
            }
            "attribute_aug_assign" => {
                // frontend-desugared self.f op= v -> attribute-target aug
                let rebuilt = Val::List(vec![
                    Val::Str("aug_assign".into()),
                    Val::List(vec![Val::Str("attribute".into()),
                        st.get(1).clone(), st.get(2).clone()]),
                    st.get(3).clone(), st.get(4).clone()]);
                conv_aug_assign(b, &rebuilt, &global_slot);
            }
            "func_def" => {
                FUNC_DEFS.with(|f| f.borrow_mut().push(st.clone()));
            }
            _ => bail(st.head()),
        }
        i += 1;
    }
    // statements exhausted inside a case body: fall through to the
    // innermost match merge unless the current block already terminates.
    // Only case bodies do this; a while body is closed by the loop's own
    // back-branch (panic_ok vs while_cond evidence in jsonparse main)
    let in_case = CASE_DEPTH.with(|c| c.borrow().last().cloned())
        .map(|d| d == LOOP_DEPTH.with(|l| *l.borrow()))
        .unwrap_or(false);
    if in_case {
        if let Some(me) = MATCH_END.with(|m| m.borrow().last().cloned()) {
            let term = b.blocks[b.cur].1.last()
                .map(|l| l.trim_start().starts_with("br ")
                    || l.trim_start().starts_with("ret ")
                    || l.trim_start().starts_with("unreachable"))
                .unwrap_or(false);
            if !term {
                b.silent();
                b.line(format!("  br label %\"{}\"", me));
            }
        }
    }
    false
}

// rawstr iteration: byte offset + UTF-8 width + fresh one-codepoint rawstr
fn conv_str_for(b: &mut FnB, st: &Val, loops: &mut Vec<String>) {
    if st.get(1).head() != "name" { bail("str for target"); }
    let target = st.get(1).get(1).str_of();
    let fs = F_SLOTS.with(|f| f.borrow().clone());
    let sv = eval_mod(b, &st.get(2), &fs);
    let strp = to_raw(b, sv);
    let cond_lbl = b.uniq_label("siter_cond");
    let cond_b = b.add_block(&cond_lbl);
    let body_lbl = b.uniq_label("siter_body");
    let body_b = b.add_block(&body_lbl);
    let incr_lbl = b.uniq_label("siter_incr");
    let incr_b = b.add_block(&incr_lbl);
    let end_lbl = b.uniq_label("siter_end");
    let end_b = b.add_block(&end_lbl);
    let offn = entry_alloca(b, "siter_off", "int");
    let seqn = entry_alloca(b, "siter_seq", "int");
    b.silent();
    b.line(format!("  store i64 0, i64* %\"{}\"", offn));
    let bc = b.nx();
    b.line(format!(
        "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*", bc, strp));
    let gl = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 0",
        gl, bc));
    let len = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", len, gl));
    let gd = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
        gd, bc));
    let data = b.nx();
    b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", data, gd));
    b.silent();
    b.line(format!("  br label %\"{}\"", cond_lbl));
    b.pos(cond_b);
    let off = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", off, offn));
    let more = b.nx();
    b.line(format!("  %\"{}\" = icmp slt i64 %\"{}\", %\"{}\"", more, off, len));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", more, body_lbl, end_lbl));
    b.pos(body_b);
    let gp = b.nx();
    b.line(format!("  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 %\"{}\"", gp, data, off));
    let lead = b.nx();
    b.line(format!("  %\"{}\" = load i8, i8* %\"{}\"", lead, gp));
    let a1 = b.nx();
    b.line(format!("  %\"{}\" = and i8 %\"{}\", 224", a1, lead));
    let c1 = b.nx();
    b.line(format!("  %\"{}\" = icmp eq i8 %\"{}\", 192", c1, a1));
    let a2 = b.nx();
    b.line(format!("  %\"{}\" = and i8 %\"{}\", 240", a2, lead));
    let c2 = b.nx();
    b.line(format!("  %\"{}\" = icmp eq i8 %\"{}\", 224", c2, a2));
    let a3 = b.nx();
    b.line(format!("  %\"{}\" = and i8 %\"{}\", 248", a3, lead));
    let c3 = b.nx();
    b.line(format!("  %\"{}\" = icmp eq i8 %\"{}\", 240", c3, a3));
    let s4 = b.nx();
    b.line(format!("  %\"{}\" = select  i1 %\"{}\", i64 4, i64 1", s4, c3));
    let s3 = b.nx();
    b.line(format!("  %\"{}\" = select  i1 %\"{}\", i64 3, i64 %\"{}\"", s3, c2, s4));
    let seq = b.nx();
    b.line(format!("  %\"{}\" = select  i1 %\"{}\", i64 2, i64 %\"{}\"", seq, c1, s3));
    b.silent();
    b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", seq, seqn));
    let cs = b.nx();
    b.line(format!("  %\"{}\" = call i8* @\"malloc\"(i64 32)", cs));
    let cstruct = b.nx();
    b.line(format!(
        "  %\"{}\" = bitcast i8* %\"{}\" to {{i64, i64, i8*, i64}}*", cstruct, cs));
    let buf = b.nx();
    b.line(format!("  %\"{}\" = call i8* @\"malloc\"(i64 %\"{}\")", buf, seq));
    let src = b.nx();
    b.line(format!("  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 %\"{}\"", src, data, off));
    b.silent();
    b.line(format!(
        "  call void @\"llvm.memcpy.p0i8.p0i8.i64\"(i8* %\"{}\", i8* %\"{}\", i64 %\"{}\", i1 0)",
        buf, src, seq));
    for (fld, val) in [(0, seq.clone()), (1, seq.clone()), (3, "1".into())] {
        let g = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 {}",
            g, cstruct, fld));
        let vtxt = if val == "1" { "1".into() } else { format!("%\"{}\"", val) };
        b.silent();
        b.line(format!("  store i64 {}, i64* %\"{}\"", vtxt, g));
    }
    let g2 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
        g2, cstruct));
    b.silent();
    b.line(format!("  store i8* %\"{}\", i8** %\"{}\"", buf, g2));
    // _declare_var(null store) precedes the final char-struct bitcast
    if !IN_FN.with(|v| *v.borrow()) {
        bail("module-level str for target");
    }
    if !is_local_s(&target) {
        guard_for_target(&target, "str", "for target");
        FN_ALLOCAS.with(|f| f.borrow_mut().push((target.clone(), "str".into())));
        FN_S.with(|f| f.borrow_mut().push(target.clone()));
        b.silent();
    }
    let cv = b.nx();
    b.line(format!(
        "  %\"{}\" = bitcast {{i64, i64, i8*, i64}}* %\"{}\" to i8*", cv, cstruct));
    let old = b.nx();
    b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", old, target));
    b.silent();
    b.line(format!("  call void @\"rawstr_free\"(i8* %\"{}\")", old));
    b.silent();
    b.line(format!("  store i8* %\"{}\", i8** %\"{}\"", cv, target));
    loops.push(end_lbl.clone());
    // `continue` goes to the increment like in every other loop (it used
    // to jump to the condition and reread the same character forever)
    CONTINUE_TO.with(|c| c.borrow_mut().push(incr_lbl.clone()));
    LOOP_DEPTH.with(|d| *d.borrow_mut() += 1);
    conv_block(b, &st.get(3).items(), loops);
    LOOP_DEPTH.with(|d| *d.borrow_mut() -= 1);
    CONTINUE_TO.with(|c| { c.borrow_mut().pop(); });
    loops.pop();
    let term = b.blocks[b.cur].1.last().map(|l| {
        let l = l.trim_start();
        l.starts_with("br ") || l.starts_with("ret ") || l == "unreachable"
    }).unwrap_or(false);
    if !term {
        b.silent();
        b.line(format!("  br label %\"{}\"", incr_lbl));
    }
    b.pos(incr_b);
    let lo = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", lo, offn));
    let ls = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", ls, seqn));
    let next = b.nx();
    b.line(format!("  %\"{}\" = add i64 %\"{}\", %\"{}\"", next, lo, ls));
    b.silent();
    b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", next, offn));
    b.silent();
    b.line(format!("  br label %\"{}\"", cond_lbl));
    b.pos(end_b);
}

// range(n): integer counter, loop_init/cond/body/end/incr block family
fn conv_range_for(b: &mut FnB, st: &Val, loops: &mut Vec<String>) {
    if st.get(1).head() != "name" || !IN_FN.with(|v| *v.borrow()) {
        bail("range for target");
    }
    let target = st.get(1).get(1).str_of();
    let args = st.get(2).get(2).items();
    if args.len() != 1 { bail("range arity"); }
    let fs = F_SLOTS.with(|f| f.borrow().clone());
    let sv = eval_mod(b, &args[0], &fs);
    let Typed::I64(total) = sv else { bail("range stop") };
    let idxn = entry_alloca(b, "range_counter", "int");
    b.silent();
    b.line(format!("  store i64 0, i64* %\"{}\"", idxn));
    let init_lbl = b.uniq_label("loop_init");
    let init_b = b.add_block(&init_lbl);
    let cond_lbl = b.uniq_label("loop_cond");
    let cond_b = b.add_block(&cond_lbl);
    let body_lbl = b.uniq_label("loop_body");
    let body_b = b.add_block(&body_lbl);
    let end_lbl = b.uniq_label("loop_end");
    let end_b = b.add_block(&end_lbl);
    let incr_lbl = b.uniq_label("loop_incr");
    let incr_b = b.add_block(&incr_lbl);
    b.silent();
    b.line(format!("  br label %\"{}\"", init_lbl));
    b.pos(init_b);
    b.silent();
    b.line(format!("  br label %\"{}\"", cond_lbl));
    b.pos(cond_b);
    let cur = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", cur, idxn));
    let more = b.nx();
    b.line(format!("  %\"{}\" = icmp slt i64 %\"{}\", {}", more, cur, total));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", more, body_lbl, end_lbl));
    b.pos(body_b);
    if !is_local_i(&target) {
        guard_for_target(&target, "int", "for target");
        FN_ALLOCAS.with(|f| f.borrow_mut().push((target.clone(), "int".into())));
        FN_I.with(|f| f.borrow_mut().push(target.clone()));
    }
    b.silent();
    b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", cur, target));
    loops.push(end_lbl.clone());
    CONTINUE_TO.with(|c| c.borrow_mut().push(incr_lbl.clone()));
    LOOP_DEPTH.with(|d| *d.borrow_mut() += 1);
    conv_block(b, &st.get(3).items(), loops);
    LOOP_DEPTH.with(|d| *d.borrow_mut() -= 1);
    CONTINUE_TO.with(|c| { c.borrow_mut().pop(); });
    loops.pop();
    let term = b.blocks[b.cur].1.last().map(|l| {
        let l = l.trim_start();
        l.starts_with("br ") || l.starts_with("ret ") || l == "unreachable"
    }).unwrap_or(false);
    if !term {
        b.silent();
        b.line(format!("  br label %\"{}\"", incr_lbl));
    }
    b.pos(incr_b);
    let il = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", il, idxn));
    let next = b.nx();
    b.line(format!("  %\"{}\" = add i64 %\"{}\", 1", next, il));
    b.silent();
    b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", next, idxn));
    b.silent();
    b.line(format!("  br label %\"{}\"", cond_lbl));
    b.pos(end_b);
}

fn conv_rawlist_enum_for(b: &mut FnB, st: &Val, loops: &mut Vec<String>) {
    let names = st.get(1).get(1).items();
    if names.len() != 2 { bail("raw enumerate target"); }
    let idx_name = names[0].str_of();
    let val_name = names[1].str_of();
    let seq = st.get(2).get(2).get(0);
    let ctr = ENUM_CTR.with(|c| {
        let mut c = c.borrow_mut();
        let n = *c;
        *c += 1;
        format!("__enum_ctr_{}", n)
    });
    // the counter's slot belongs to the scope: a function-local alloca,
    // or - at module level - a module global (reg_py decides). Registered
    // as a function alloca in both scopes before, so a module-level
    // `for i, w in enumerate(words)` named a value never defined
    reg_py(&ctr);
    let z = b.nx();
    b.line(format!("  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 0)", z));
    b.silent();
    b.line(format!("  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", z, py_slot(&ctr)));
    let fs = F_SLOTS.with(|f| f.borrow().clone());
    let iv = eval_mod(b, &seq, &fs);
    let list = match iv {
        Typed::Inst(r) | Typed::Str(r) => r,
        _ => bail("raw enumerate iter"),
    };
    let idxn = entry_alloca(b, "riter_idx", "int");
    b.silent();
    b.line(format!("  store i64 0, i64* %\"{}\"", idxn));
    let cond_lbl = b.uniq_label("riter_cond");
    b.silent();
    b.line(format!("  br label %\"{}\"", cond_lbl));
    let cond_b = b.add_block(&cond_lbl);
    let body_lbl = b.uniq_label("riter_body");
    let body_b = b.add_block(&body_lbl);
    let incr_lbl = b.uniq_label("riter_incr");
    let incr_b = b.add_block(&incr_lbl);
    let end_lbl = b.uniq_label("riter_end");
    let end_b = b.add_block(&end_lbl);
    b.pos(cond_b);
    let idx = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", idx, idxn));
    // live length, read every iteration (CPython's list iterator)
    let len = b.nx();
    b.line(format!("  %\"{}\" = call i64 @\"rawlist_len\"(i8* {})", len, list));
    let more = b.nx();
    b.line(format!("  %\"{}\" = icmp slt i64 %\"{}\", %\"{}\"", more, idx, len));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", more, body_lbl, end_lbl));
    b.pos(body_b);
    let bc = b.nx();
    b.line(format!("  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*}}*", bc, list));
    let gp = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i64, i64, i8*}}, {{i64, i64, i8*}}* %\"{}\", i32 0, i32 2",
        gp, bc));
    let dp = b.nx();
    b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", dp, gp));
    let bc2 = b.nx();
    b.line(format!("  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc2, dp));
    let ep = b.nx();
    b.line(format!("  %\"{}\" = getelementptr i64, i64* %\"{}\", i64 %\"{}\"",
        ep, bc2, idx));
    let el = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", el, ep));
    // every element is a str: conv_dyn_for picks this loop when (and
    // only when) raw_str_list_expr says so. The kind used to be read off
    // the NAME of the list, which is empty for `enumerate(f())` or
    // `enumerate(h.words)`: those loops stored the str pointer as an int
    // (`for i, w in enumerate(f()): print(i, w)` printed the address)
    let pt = b.nx();
    b.line(format!("  %\"{}\" = inttoptr i64 %\"{}\" to i8*", pt, el));
    let cp = b.nx();
    b.line(format!("  %\"{}\" = call i8* @\"rawstr_copy\"(i8* %\"{}\")", cp, pt));
    // the target's slot: the function's local (a fresh one is
    // null-initialized, which takes the silent slot of the store), or -
    // at module level - a module str global, declared here unless the
    // module already has one of that name (reused, no slot)
    let vslot = if is_local_s(&val_name) {
        format!("%\"{}\"", val_name)
    } else if IN_FN.with(|v| *v.borrow()) {
        guard_for_target(&val_name, "str", "for target");
        FN_ALLOCAS.with(|f| f.borrow_mut().push((val_name.clone(), "str".into())));
        FN_S.with(|f| f.borrow_mut().push(val_name.clone()));
        // _declare_var null-stores the fresh RAWSTR loop target
        b.silent();
        format!("%\"{}\"", val_name)
    } else {
        if !STR_SLOTS.with(|s| s.borrow().iter().any(|x| x == &val_name)) {
            guard_for_target(&val_name, "str", "for target");
            tail_push(format!("@\"{}\" = global i8* null", val_name));
            STR_SLOTS.with(|s| s.borrow_mut().push(val_name.clone()));
        }
        format!("@\"{}\"", val_name)
    };
    let old = b.nx();
    b.line(format!("  %\"{}\" = load i8*, i8** {}", old, vslot));
    b.silent();
    b.line(format!("  call void @\"rawstr_free\"(i8* %\"{}\")", old));
    b.silent();
    b.line(format!("  store i8* %\"{}\", i8** {}", cp, vslot));
    if !is_py(&idx_name) {
        guard_for_target(&idx_name, "pyobj", "for target");
        reg_py(&idx_name);
    }
    revive_comp_dead(&idx_name);
    set_py_kind(&idx_name, Some("int"));
    let ci = b.nx();
    b.line(format!("  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}", ci, py_slot(&ctr)));
    b.silent();
    b.line(format!("  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", ci, py_slot(&idx_name)));
    let cv = b.nx();
    b.line(format!("  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}", cv, py_slot(&ctr)));
    let one = b.nx();
    b.line(format!("  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 1)", one));
    let next = b.nx();
    b.line(format!(
        "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_add\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* %\"{}\")",
        next, cv, one));
    b.silent();
    b.line(format!("  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", next, py_slot(&ctr)));
    loops.push(end_lbl.clone());
    CONTINUE_TO.with(|c| c.borrow_mut().push(incr_lbl.clone()));
    LOOP_DEPTH.with(|d| *d.borrow_mut() += 1);
    conv_block(b, &st.get(3).items(), loops);
    LOOP_DEPTH.with(|d| *d.borrow_mut() -= 1);
    CONTINUE_TO.with(|c| { c.borrow_mut().pop(); });
    loops.pop();
    let term = b.blocks[b.cur].1.last().map(|l| {
        let l = l.trim_start();
        l.starts_with("br ") || l.starts_with("ret ") || l == "unreachable"
    }).unwrap_or(false);
    if !term {
        b.silent();
        b.line(format!("  br label %\"{}\"", incr_lbl));
    }
    b.pos(incr_b);
    let il = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", il, idxn));
    let next = b.nx();
    b.line(format!("  %\"{}\" = add i64 %\"{}\", 1", next, il));
    b.silent();
    b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", next, idxn));
    b.silent();
    b.line(format!("  br label %\"{}\"", cond_lbl));
    b.pos(end_b);
}

// ------------------------------------------------------------ loop targets
thread_local! {
    // names the function being converted binds as the targets of loops
    // over a dynamic iterable (the loops conv_dyn_for lowers). convert_func
    // sets it per function; the module level leaves it empty
    static DYN_FOR_TARGETS: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
}

fn is_dyn_for_target(name: &str) -> bool {
    DYN_FOR_TARGETS.with(|t| t.borrow().iter().any(|n| n == name))
}

/// Whether `iter` is, for certain, an iterable conv_block routes to
/// conv_dyn_for - a loop whose target is a pyobj: a list / tuple / dict
/// literal, `enumerate(<name>)`, or a name which is an unannotated
/// parameter the function never rebinds, or a module-level pyobj global
/// the function does not bind. A str name never is. Everything else
/// (`range`, a call, a typed list, any other expression) is left
/// undecided: a wrong "dynamic" would make a name a pyobj whose loop
/// then wants a typed slot (refused by guard_for_target, but a program
/// that compiled before would stop compiling), so only the certain cases
/// answer true. A missed case costs a refusal at the loop, never bytes.
fn dyn_iterable(iter: &Val, locals: &[String], pyobj_params: &[String]) -> bool {
    if iter.head() == "call" && iter.get(1).head() == "name" {
        let args = iter.get(2).items();
        if iter.get(1).get(1).str_of() == "enumerate" && args.len() == 1
            && args[0].head() == "name" {
            return dyn_iterable(&args[0], locals, pyobj_params);
        }
        return false;
    }
    if iter.head() == "name" {
        let n = iter.get(1).str_of();
        if STR_SLOTS.with(|s| s.borrow().iter().any(|x| x == &n)) { return false; }
        if pyobj_params.contains(&n) { return true; }
        if locals.contains(&n) { return false; }
        return PY_SLOTS.with(|t| t.borrow().iter().any(|x| x == &n));
    }
    matches!(iter.head(), "list" | "tuple" | "dict")
}

fn collect_dyn_for(stmts: &[Val], locals: &[String], pyobj_params: &[String],
                   out: &mut Vec<String>) {
    for st in stmts {
        if !matches!(st, Val::List(_)) { continue; }
        match st.head() {
            "for" => {
                if dyn_iterable(&st.get(2), locals, pyobj_params) {
                    bound_names(&st.get(1), out);
                }
                collect_dyn_for(&st.get(3).items(), locals, pyobj_params, out);
                collect_dyn_for(&st.get(4).items(), locals, pyobj_params, out);
            }
            "if" => {
                collect_dyn_for(&st.get(2).items(), locals, pyobj_params, out);
                collect_dyn_for(&st.get(3).items(), locals, pyobj_params, out);
            }
            "while" => collect_dyn_for(&st.get(2).items(), locals, pyobj_params, out),
            "match" => {
                for case in st.get(2).items() {
                    collect_dyn_for(&case.get(3).items(), locals, pyobj_params, out);
                }
            }
            _ => {}
        }
    }
}

/// Whether `name` already holds a slot of another kind than `kind`
/// ("pyobj", "int" or "str"): a parameter or local of the function being
/// converted, or - outside a function - a declared module global. A name
/// with no slot yet, or one of the same kind, answers false.
fn target_slot_taken(name: &str, kind: &str) -> bool {
    let same = match kind {
        "int" => is_local_i(name),
        "str" => is_local_s(name),
        _ => is_py(name),
    };
    if same { return false; }
    if IN_FN.with(|v| *v.borrow()) {
        // a pyobj local has no slot of its own next to a module-level
        // instance global of the same name (the old unpack guard's rule)
        is_fn_local(name) || (kind == "pyobj" && global_ty_of(name).is_some())
    } else {
        is_declared(name)
    }
}

/// A loop is about to bind `name` as a slot of kind `kind` ("pyobj",
/// "int" or "str"). A name that already holds a slot of another kind
/// cannot take it: this emitter names a function's slots and a module's
/// globals by the source name, so the loop used to declare a SECOND
/// `"i"` next to the int one (`multiple definition of local value named
/// 'i'`, `redefinition of global '@i'` - clang rejects the module), or
/// store a pyobj through a typed slot. A name with no slot yet, or one
/// of the same kind (an int counter reused by another range loop), is
/// left to the caller. `what` names the construct in the refusal.
fn guard_for_target(name: &str, kind: &str, what: &str) {
    if target_slot_taken(name, kind) {
        bail(&format!("{} {} already holds a slot of another kind (a loop target cannot change the kind of a name)", what, name));
    }
}

/// The first binding of a name that is a dynamic-loop target elsewhere in
/// the function: a pyobj local from the start, the scalar boxed. The
/// Python plane's `_walk_assign_kinds` sees the loop's rebinding as a
/// kind conflict and keeps such a name a pyobj for the whole function;
/// this emitter types a local at its first binding, in statement order,
/// so the int slot came first and the loop declared a second `"i"`.
/// `r` is the evaluated i64 / double.
fn decl_dyn_target_from_scalar(b: &mut FnB, name: &str, r: &str, is_float: bool) {
    let z = b.nx();
    if is_float {
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"create_float\"(double {})", z, r));
    } else {
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 {})", z, r));
    }
    reg_py(name);
    b.silent();
    b.line(format!(
        "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** %\"{}\"", z, name));
}

// dynamic object iteration: iter_keys + indexed list_get + explicit incr
fn conv_dyn_for(b: &mut FnB, st: &Val, loops: &mut Vec<String>) {
    let is_enumerate = st.get(2).head() == "call"
        && st.get(2).get(1).head() == "name"
        && st.get(2).get(1).get(1).str_of() == "enumerate";
    // `for a, b in seq`: each name takes one field of the boxed element
    let is_unpack = st.get(1).head() == "tuple_unpack" && !is_enumerate;
    let targets: Vec<String> = if st.get(1).head() == "name" {
        vec![st.get(1).get(1).str_of()]
    } else if st.get(1).head() == "tuple_unpack" {
        st.get(1).get(1).items().iter().map(|v| v.str_of()).collect()
    } else {
        bail(&format!("dynamic for target in {}: {:?}",
            CUR_FN.with(|f| f.borrow().clone()), st));
    };
    if targets.len() != 1 && !(is_enumerate && targets.len() == 2)
        && !is_unpack {
        bail("dynamic for target arity");
    }
    if !st.get(4).items().is_empty() { bail("dynamic for orelse"); }
    let iter_node = if is_enumerate { st.get(2).get(2).get(0) }
                    else { st.get(2) };
    // `for x in None`: pyobj_iter_keys read the null box the literal
    // became (the typed planes: CPython's TypeError, at compile time)
    refuse_none_operand(&iter_node, "the iterable of a for loop");
    if is_enumerate && raw_str_list_expr(&iter_node) {
        conv_rawlist_enum_for(b, st, loops);
        return;
    }
    let ctr = if is_enumerate {
        let n = ENUM_CTR.with(|c| {
            let mut c = c.borrow_mut();
            let n = *c;
            *c += 1;
            n
        });
        let name = format!("__enum_ctr_{}", n);
        // the counter's slot belongs to the scope: a function-local
        // alloca, or - at module level - a module global (reg_py decides).
        // It used to be registered as a function alloca in both scopes, so
        // a module-level enumerate loop referenced a value never defined
        // (`use of undefined value '%__enum_ctr_0'`)
        reg_py(&name);
        let z = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 0)", z));
        b.silent();
        b.line(format!(
            "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", z, py_slot(&name)));
        Some(name)
    } else { None };
    let fs = F_SLOTS.with(|f| f.borrow().clone());
    let iv = eval_mod(b, &iter_node, &fs);
    let iter = to_pyobj(b, iv);
    let keys = b.nx();
    b.line(format!(
        "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_iter_keys\"({{i32, i8*}}* {})",
        keys, iter));
    // mirror of _capture_dict_shape: the key list is a snapshot, a dict
    // is watched through its own shape (count, slots in use, entries)
    let dc = b.nx();
    b.line(format!(
        "  %\"{}\" = call i64 @\"pyobj_dict_count\"({{i32, i8*}}* {})", dc, iter));
    let du = b.nx();
    b.line(format!(
        "  %\"{}\" = call i64 @\"pyobj_dict_used\"({{i32, i8*}}* {})", du, iter));
    let de = b.nx();
    b.line(format!(
        "  %\"{}\" = call i64 @\"pyobj_dict_entries_bits\"({{i32, i8*}}* {})", de, iter));
    let idxn = entry_alloca(b, "iter_idx", "int");
    b.silent();
    b.line(format!("  store i64 0, i64* %\"{}\"", idxn));
    let cond_lbl = b.uniq_label("iter_cond");
    let cond_b = b.add_block(&cond_lbl);
    let body_lbl = b.uniq_label("iter_body");
    let body_b = b.add_block(&body_lbl);
    let incr_lbl = b.uniq_label("iter_incr");
    let incr_b = b.add_block(&incr_lbl);
    let end_lbl = b.uniq_label("iter_end");
    let end_b = b.add_block(&end_lbl);
    b.silent();
    b.line(format!("  br label %\"{}\"", cond_lbl));
    b.pos(cond_b);
    // mirror of _watch_dict_shape at the loop head, before the bound
    // test (a mutation in the LAST body still raises, as in CPython)
    let dw = b.nx();
    b.line(format!(
        "  %\"{}\" = call i64 @\"pyobj_dict_watch\"({{i32, i8*}}* {}, i64 %\"{}\", i64 %\"{}\", i64 %\"{}\")",
        dw, iter, dc, du, de));
    let w_size = b.nx();
    b.line(format!("  %\"{}\" = icmp eq i64 %\"{}\", 1", w_size, dw));
    b.overflow_check(&format!("%\"{}\"", w_size),
        "RuntimeError: dictionary changed size during iteration");
    let w_churn = b.nx();
    b.line(format!("  %\"{}\" = icmp eq i64 %\"{}\", 2", w_churn, dw));
    b.overflow_check(&format!("%\"{}\"", w_churn),
        "RuntimeError: dictionary modified during iteration");
    // the length is read every iteration (CPython's list iterator): a
    // list grows into its own loop
    let len = b.nx();
    b.line(format!(
        "  %\"{}\" = call i64 @\"list_length\"({{i32, i8*}}* %\"{}\")", len, keys));
    let idx = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", idx, idxn));
    let more = b.nx();
    b.line(format!("  %\"{}\" = icmp slt i64 %\"{}\", %\"{}\"", more, idx, len));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", more, body_lbl, end_lbl));
    b.pos(body_b);
    let key = b.nx();
    b.line(format!(
        "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 %\"{}\")", key, idx));
    let val = b.nx();
    b.line(format!(
        "  %\"{}\" = call {{i32, i8*}}* @\"list_get\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* %\"{}\")",
        val, keys, key));
    for name in targets.iter().rev() {
        if !is_py(name) && !is_unpack {
            guard_for_target(name, "pyobj", "for target");
            reg_py(name);
        }
        if !is_unpack {
            revive_comp_dead(name);
            set_py_kind(name, None);
        }
    }
    if is_unpack {
        // mirror of _unpack_boxed_into_targets: the element list of the
        // generic iteration (a dict by its keys, a str by its characters)
        // behind the unpack's own gate
        let elems = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_unpack_keys\"({{i32, i8*}}* %\"{}\")",
            elems, val));
        let actual_n = b.nx();
        b.line(format!(
            "  %\"{}\" = call i64 @\"pyobj_len_raw\"({{i32, i8*}}* %\"{}\")",
            actual_n, elems));
        let ne = b.nx();
        b.line(format!(
            "  %\"{}\" = icmp ne i64 %\"{}\", {}", ne, actual_n, targets.len()));
        b.unpack_check(&format!("%\"{}\"", ne), &format!("{}", targets.len()), &format!("%\"{}\"", actual_n));
        for (t_idx, tname) in targets.iter().enumerate() {
            let idx_obj = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 {})", idx_obj, t_idx));
            let part = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_subscript\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* %\"{}\")",
                part, elems, idx_obj));
            if !is_py(tname) {
                // the name takes a pyobj slot. Refused as before for a
                // declared module global or a module-level instance of
                // that name, and now for ANY other slot of the function
                // too (int/str/float/bool, and the list / dict / Json /
                // buffer / typed-parameter slots the old test missed:
                // those got a second `"x"` alloca)
                if is_declared(tname) || global_ty_of(tname).is_some()
                    || target_slot_taken(tname, "pyobj") {
                    bail(&format!("for unpack target {} is typed", tname));
                }
                reg_py(tname);
            }
            revive_comp_dead(tname);
            set_py_kind(tname, None);
            b.silent();
            b.line(format!(
                "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", part, py_slot(tname)));
        }
    } else {
    let value_target = targets.last().unwrap();
    b.silent();
    b.line(format!(
        "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", val, py_slot(value_target)));
    }
    if let Some(counter) = ctr {
        let cl = b.nx();
        b.line(format!(
            "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}", cl, py_slot(&counter)));
        b.silent();
        b.line(format!(
            "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", cl, py_slot(&targets[0])));
        let cv = b.nx();
        b.line(format!(
            "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}", cv, py_slot(&counter)));
        let one = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 1)", one));
        let next = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_add\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* %\"{}\")",
            next, cv, one));
        b.silent();
        b.line(format!(
            "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", next, py_slot(&counter)));
    }
    loops.push(end_lbl.clone());
    CONTINUE_TO.with(|c| c.borrow_mut().push(incr_lbl.clone()));
    LOOP_DEPTH.with(|d| *d.borrow_mut() += 1);
    conv_block(b, &st.get(3).items(), loops);
    LOOP_DEPTH.with(|d| *d.borrow_mut() -= 1);
    CONTINUE_TO.with(|c| { c.borrow_mut().pop(); });
    loops.pop();
    let term = b.blocks[b.cur].1.last().map(|l| {
        let l = l.trim_start();
        l.starts_with("br ") || l.starts_with("ret ") || l == "unreachable"
    }).unwrap_or(false);
    if !term {
        b.silent();
        b.line(format!("  br label %\"{}\"", incr_lbl));
    }
    b.pos(incr_b);
    let il = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", il, idxn));
    let next = b.nx();
    b.line(format!("  %\"{}\" = add i64 %\"{}\", 1", next, il));
    b.silent();
    b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", next, idxn));
    b.silent();
    b.line(format!("  br label %\"{}\"", cond_lbl));
    b.pos(end_b);
}

// P9: membership probe (no side effects)
fn maybe_free_owned_probe(_b: &mut FnB, r: &str) -> bool {
    CONCAT_TEMPS.with(|t| t.borrow().iter().any(|x| x == r))
}

// P9: free an owned expression temp (concat result / obj->rawstr
// coercion / slice / str-get) once a consuming runtime call has copied
// its bytes; no-op for unregistered values
fn maybe_free_owned(b: &mut FnB, r: &str) {
    let ct = CONCAT_TEMPS.with(|t| t.borrow().iter().any(|x| x == r));
    if ct {
        CONCAT_TEMPS.with(|t| t.borrow_mut().retain(|x| x != r));
        b.silent();
        b.line(format!("  call void @\"rawstr_free\"(i8* {})", r));
    }
}

// Builtin call arity - the Python plane's tables, verbatim
// (silu/typed_helpers.py _BUILTIN_ARITY / _METHOD_ARITY): name ->
// (least, most) positional arguments the compiled planes implement
// (method entries add the owner type).
// Refused before a byte is emitted: this converter used to serve
// whatever its own arm happened to read ("abc".upper(1) ran as upper(),
// strbuf(x).to_str(1) as to_str()).
const BUILTIN_ARITY: &[(&str, usize, usize)] = &[
    ("len", 1, 1), ("chr", 1, 1), ("ord", 1, 1), ("repr", 1, 1),
    ("input", 0, 0), ("read_stdin", 0, 0), ("isinstance", 2, 2),
    ("file_exists", 1, 1), ("read_file", 1, 1), ("strbuf", 0, 1),
    ("int", 1, 2), ("bool", 1, 1), ("float", 1, 1), ("str", 0, 1),
    ("list", 0, 1), ("tuple", 0, 1), ("set", 0, 1), ("dict", 0, 1),
    ("sum", 1, 2), ("sorted", 1, 1), ("all", 1, 1), ("zip", 2, 2),
    ("json_tag", 1, 1), ("json_free", 1, 1), ("json_int", 1, 1),
    ("json_float", 1, 1), ("json_bool", 1, 1), ("json_str", 1, 1),
    ("json_list", 1, 1), ("json_dict", 1, 1),
];
// method -> (least, most, owner): the owner is the type CPython names
// in the message when exactly one type owns the name ("list.append()",
// "set.add()", "dict.keys()", "str.join()"); "" for a shared name.
const METHOD_ARITY: &[(&str, usize, usize, &str)] = &[
    ("append", 1, 1, "list"), ("reverse", 0, 0, "list"),
    ("insert", 2, 2, ""),
    ("count", 1, 1, ""), ("index", 1, 3, ""), ("pop", 0, 2, ""),
    ("clear", 0, 0, ""), ("copy", 0, 0, ""), ("len", 0, 0, ""),
    ("get", 1, 2, ""), ("setdefault", 1, 2, ""), ("update", 0, 1, ""),
    ("keys", 0, 0, "dict"), ("values", 0, 0, "dict"),
    ("items", 0, 0, "dict"),
    ("__getitem__", 1, 1, ""), ("__setitem__", 2, 2, ""),
    ("__delitem__", 1, 1, ""),
    ("find", 1, 3, ""), ("rfind", 1, 3, ""), ("startswith", 1, 3, ""),
    ("endswith", 1, 3, ""), ("split", 0, 1, ""), ("strip", 0, 0, ""),
    ("replace", 2, 2, ""), ("join", 1, 1, "str"),
    ("upper", 0, 0, ""), ("lower", 0, 0, ""), ("isdigit", 0, 0, ""),
    ("isalpha", 0, 0, ""), ("isspace", 0, 0, ""),
    ("add", 1, 1, "set"), ("discard", 1, 1, "set"),
    ("remove", 1, 1, "set"),
    ("push", 1, 1, ""), ("to_str", 0, 0, ""),
];

/// CPython's wording for a violated argument count (_arity_error)
fn arity_error(name: &str, least: usize, most: usize, given: usize) -> String {
    let label = format!("{}()", name);
    if least == most {
        if least == 0 {
            return format!("{} takes no arguments ({} given)", label, given);
        }
        if least == 1 {
            return format!("{} takes exactly one argument ({} given)",
                label, given);
        }
        return format!("{} takes exactly {} arguments ({} given)",
            label, least, given);
    }
    if given < least {
        return format!("{} takes at least {} argument{} ({} given)", label,
            least, if least == 1 { "" } else { "s" }, given);
    }
    format!("{} takes at most {} argument{} ({} given)", label, most,
        if most == 1 { "" } else { "s" }, given)
}

/// The message refusing `given` arguments to `name`, or None when the
/// count lies in the table's span (or the table does not list the name).
/// Builtin entries are (name, least, most), method entries add the owner
/// type CPython names in the message.
fn arity_violation_dyn(table: &[(&str, usize, usize, &str)], name: &str,
                       given: usize) -> Option<String> {
    let &(_, least, most, owner) = table.iter().find(|(n, _, _, _)| *n == name)?;
    if least <= given && given <= most { return None; }
    let label = if owner.is_empty() { name.to_string() }
                else { format!("{}.{}", owner, name) };
    Some(arity_error(&label, least, most, given))
}

fn arity_violation(table: &[(&str, usize, usize)], name: &str, given: usize)
    -> Option<String> {
    let &(_, least, most) = table.iter().find(|(n, _, _)| *n == name)?;
    if least <= given && given <= most { return None; }
    Some(arity_error(name, least, most, given))
}

/// Some user class defines a method of this name: the call may be that
/// method, whose own signature governs, so the builtin table steps
/// aside (the Python plane's `_dyn_member_classes(name, True)`).
fn class_defines_method(mname: &str) -> bool {
    let suffix = format!("__{}", mname);
    FN_SIGS.with(|s| s.borrow().iter().any(|(k, _, _)|
        k.len() > suffix.len() && k.ends_with(&suffix)
            && is_class(&k[..k.len() - suffix.len()])))
}

// module-level walk (main body). Returns fn_defs; globals land in TAIL.
fn reject_unbound_calls(v: &Val) {
    if v.head() == "call" {
        let kwargs = v.get(3).items();
        if !kwargs.is_empty() {
            let name = if v.get(1).head() == "name" {
                v.get(1).get(1).str_of()
            } else { String::new() };
            // constructors and dict() bind their own keyword
            // arguments; print() accepts `end` only
            let bound = name == "dict"
                || (!name.is_empty() && is_class(&name))
                || (name == "print"
                    && kwargs.iter().all(|k| k.get(0).str_of() == "end"));
            if !bound {
                bail(&format!(
                    "keyword arguments on a call to '{}'", name));
            }
        }
        let nargs = v.get(2).items().len();
        if v.get(1).head() == "name" {
            let fname = v.get(1).get(1).str_of();
            let known = FN_SIGS.with(|s| s.borrow().iter()
                .find(|(k, _, _)| k == &fname)
                .map(|(_, a, _)| a.len()));
            if let Some(want) = known {
                if nargs != want {
                    bail(&format!(
                        "call to '{}' with {} args (expected {})",
                        fname, nargs, want));
                }
            } else if let Some(message) =
                    arity_violation(BUILTIN_ARITY, &fname, nargs) {
                bail(&message);
            }
        }
        if v.get(1).head() == "attribute" {
            // ONE gate for every builtin method call, the same table
            // the Python plane consults
            let mname = v.get(1).get(2).str_of();
            if !class_defines_method(&mname) {
                if let Some(message) =
                        arity_violation_dyn(METHOD_ARITY, &mname, nargs) {
                    bail(&message);
                }
            }
        }
    }
    if let Val::List(items) = v {
        for it in items.iter() { reject_unbound_calls(it); }
    }
}

// A module variable's LLVM global is named after its source name, and
// the functions of the module live in the same symbol namespace - the
// py twin's _module_name_clashes (silu/silu_ir_to_llvm.py), over the
// same IR, with the same refusals and the same rename. A module
// variable `main` (no `def main`) took the entry point's own symbol
// (the binary died calling into the data segment): the variable is
// renamed here, before anything reads the tree. A module-level binding
// of a function name (`def f() ...` then `f = 5`) made the function's
// definition vanish: refused by name.
const MODULE_MAIN: &str = "__silu_main_var";
const REBIND_TEXT: &str = "a function name cannot be rebound by an assignment: '";
const MODULE_MAIN_TEXT: &str = "the module variable 'main' can only be bound by a plain assignment of a literal here: the program entry owns the name main, and a value that may be a function would be called by the interpreter";
// The Python twin's _rename_main_callsites (silu/silu_ir_to_llvm.py): a
// user `def main` is emitted under __silu_user_main and the program
// entry owns the symbol main, so every call of `main(...)` the program
// writes - the module's own code, any function's body, main's own
// recursion - calls __silu_user_main. It used to be refused: the call
// went out as `call @"main"`, the C entry itself.
fn rename_main_callsites(node: &mut Val) {
    let items = match node { Val::List(v) => v, _ => return };
    if items.len() >= 3 && items[0].str_of() == "call"
        && items[1].head() == "name" && items[1].get(1).str_of() == "main" {
        if let Val::List(callee) = &mut items[1] {
            callee[1] = Val::Str("__silu_user_main".into());
        }
    }
    for child in items.iter_mut() { rename_main_callsites(child); }
}

// every function symbol of the module: the top-level definitions, the
// methods (Class__method) - nested ones arrive hoisted. The node rides
// along so the reserved-name checks can read the def's annotations
fn function_symbols(stmts: &[Val], class: Option<&str>,
                    out: &mut Vec<(String, Val)>) {
    for st in stmts {
        let head = st.head();
        if head == "func_def" {
            let name = st.get(1).str_of();
            let sym = match class {
                Some(c) => format!("{}__{}", c, name),
                None => name,
            };
            out.push((sym, st.clone()));
        } else if head == "class_def" {
            function_symbols(&st.get(3).items(), Some(&st.get(1).str_of()), out);
        } else if head != "lambda" && head != "module" && head != "class_def" {
            // a definition inside one of the module's own blocks
            for part in st.items() {
                if matches!(part, Val::List(_)) {
                    function_symbols(&[part.clone()], class, out);
                }
            }
        }
    }
}

// (name, form, value) of every name the MODULE scope binds: an
// assignment target, a tuple unpack, an augmented assignment's name, a
// for or comprehension target, a match capture, an except name. The
// bodies of functions, lambdas and classes bind their own scopes and
// are not entered; every other nested list is walked.
fn module_bindings(node: &Val, sink: &mut Vec<(String, &'static str, Val)>) {
    let items = match node { Val::List(v) => v, _ => return };
    if items.is_empty() { return; }
    let head = node.head();
    if head.is_empty() {
        // not a node: a statement list, a generator (target, iterable,
        // conditions), a pair
        if items.len() == 3 && items[0].head() == "name" {
            sink.push((items[0].get(1).str_of(), "iter", Val::Null));
        }
        for child in items { module_bindings(child, sink); }
        return;
    }
    if head == "func_def" || head == "lambda" || head == "class_def" { return; }
    let name_of = |v: &Val| matches!(v, Val::Str(_));
    if items.len() < 3 { return; }
    if (head == "assign" || head == "ann_assign") && name_of(&items[1]) {
        sink.push((items[1].str_of(), "store", items[2].clone()));
    } else if head == "tuple_assign" {
        for name in items[1].items() {
            if name_of(&name) { sink.push((name.str_of(), "unpack", Val::Null)); }
        }
    } else if head == "aug_assign" && items[1].head() == "name" {
        sink.push((items[1].get(1).str_of(), "aug", Val::Null));
    } else if head == "for" {
        binding_target(&items[1], "iter", sink);
    } else if head == "match_star" && name_of(&items[1]) {
        sink.push((items[1].str_of(), "capture", Val::Null));
    } else if (head == "match_as" || head == "except") && name_of(&items[2]) {
        sink.push((items[2].str_of(), "capture", Val::Null));
    }
    for child in items.iter().skip(1) { module_bindings(child, sink); }
}

// the names a for target binds: a plain name, a name node, a tuple of
// either (`tuple_unpack` and its names)
fn binding_target(target: &Val, form: &'static str,
                  sink: &mut Vec<(String, &'static str, Val)>) {
    match target {
        Val::Str(_) => sink.push((target.str_of(), form, Val::Null)),
        Val::List(parts) if !parts.is_empty() => {
            if parts[0].head() == "name" && parts.len() >= 2 {
                sink.push((parts[1].str_of(), form, Val::Null));
            } else if let Val::Str(_) = parts[0] {
                for part in parts.iter().skip(1) { binding_target(part, form, sink); }
            } else {
                for part in parts { binding_target(part, form, sink); }
            }
        }
        _ => {}
    }
}

// a constant, a container of constants, a negated constant
fn literal_value(node: &Val) -> bool {
    let items = match node { Val::List(v) => v, _ => return false };
    if items.is_empty() { return false; }
    let head = node.head();
    if head == "const" { return true; }
    if (head == "list" || head == "set" || head == "tuple") && items.len() == 2 {
        return items[1].items().iter().all(literal_value);
    }
    if head == "dict" && items.len() == 2 {
        return items[1].items().iter().all(|pair| {
            let p = pair.items();
            p.len() == 2 && literal_value(&p[0]) && literal_value(&p[1])
        });
    }
    (head == "-" || head == "+") && items.len() == 2 && literal_value(&items[1])
}

// whether a module-level binding of the variable `main` can be renamed
// safely: the interpreter calls whatever the name `main` holds at the
// end and these planes only call a `def main`, so a value that may be a
// function would leave them exiting 0 where it calls
fn literal_binding(form: &str, value: &Val) -> bool {
    if form == "aug" { return true; }
    if form != "store" { return false; }
    matches!(value, Val::Null) || literal_value(value)
}

// rewrite the identifier `main` to __silu_main_var wherever it names a
// variable: every name node and every string operand, in the module's
// own statements and in every function. Left alone: constant payloads,
// attribute names, the keyword names of a record's constructor (they
// are the field names), the names of functions and classes, imports.
fn rename_module_main(node: &mut Val, classes: &[String]) {
    let head = node.head().to_string();
    let items = match node { Val::List(v) => v, _ => return };
    if items.is_empty() { return; }
    // a list that is not a node (a parameter list, a keyword name and
    // its value): no IR node kind is called `main`
    if head.is_empty() || head == "main" {
        rename_from(items, 0, classes);
        return;
    }
    if head == "const" || head == "import" || head == "from_import"
        || head == "c_extern" {
        return;
    }
    if head == "attribute" {
        if items.len() > 1 { rename_module_main(&mut items[1], classes); }
        return;
    }
    if head == "class_def" {
        // the class's own names (fields, members) stay; its methods are
        // function scopes
        for child in items.iter_mut().skip(1) {
            if let Val::List(stmts) = child {
                for stmt in stmts.iter_mut() {
                    if stmt.head() == "func_def" { rename_module_main(stmt, classes); }
                }
            }
        }
        return;
    }
    if head == "call" && is_ctor_call(items, classes) {
        rename_module_main(&mut items[1], classes);
        rename_module_main(&mut items[2], classes);
        if let Val::List(pairs) = &mut items[3] {
            for pair in pairs.iter_mut() {
                let p = match pair { Val::List(p) if p.len() == 2 => p, _ => continue };
                rename_module_main(&mut p[1], classes);
            }
        }
        return;
    }
    rename_from(items, if head == "func_def" { 2 } else { 1 }, classes);
}

// a call of a record's constructor: `C(...)` under the name of a class
// of the module (the keyword names name its fields)
fn is_ctor_call(items: &[Val], classes: &[String]) -> bool {
    items.len() >= 4 && items[1].head() == "name"
        && classes.contains(&items[1].get(1).str_of())
}

fn rename_from(items: &mut Vec<Val>, start: usize, classes: &[String]) {
    for child in items.iter_mut().skip(start) {
        match child {
            Val::Str(s) if s == "main" => *child = Val::Str(MODULE_MAIN.into()),
            Val::List(_) => rename_module_main(child, classes),
            _ => {}
        }
    }
}

// the names of the module's record classes: their constructors are
// called under the class's name
fn class_names(node: &Val, out: &mut Vec<String>) {
    let items = match node { Val::List(v) => v, _ => return };
    if items.is_empty() { return; }
    if node.head() == "class_def" {
        if let Val::Str(_) = items[1] { out.push(items[1].str_of()); }
    }
    for child in items {
        if let Val::List(_) = child { class_names(child, out); }
    }
}

// py twin's _RESERVED_NAME_TAIL (silu/silu_ir_to_llvm.py): the refusal
// word of the reserved-name check, joined as format!("'{}{}", name,
// RESERVED_NAME_TEXT) the way REBIND_TEXT is
const RESERVED_NAME_TEXT: &str = "' is a name the generated code already uses (a runtime, C, or entry symbol): choose another name for the module-level binding";

// every symbol the runtime prefixes define, declare or reference,
// derived from the emitted text itself (never a hand-maintained list) -
// the same universe the py twin reads off its module's symbol table -
// plus the private entry names the prefixes do not carry but the
// generated program defines all the same
fn reserved_symbols() -> Vec<String> {
    let mut out = Vec::new();
    for src in [CONST_PREFIX, TAGGED_PREFIX] {
        let mut from = 0;
        while let Some(hit) = src[from..].find("@\"") {
            let start = from + hit + 2;
            if let Some(end) = src[start..].find('"') {
                out.push(src[start..start + end].to_string());
            }
            from = start;
        }
    }
    for name in ["__silu_user_main", "__silu_main_var", "silu_fn_table"] {
        out.push(name.to_string());
    }
    out
}

// the py twin's _RESERVED_LIBM_1ARG / _RESERVED_LIBM_2ARG
// (silu/silu_ir_to_llvm.py): the C math functions clang folds on sight
// at the C prototype. A module-level def under one of these names,
// arity-matched, whose annotations do not prove another representation
// is emitted as an internal function of that name and clang replaces
// every call of it with the real libc call - the body never runs
// (`def sqrt(x: float) -> float: return 1.5` printed libc's
// 1.4142135623730951; a fully unannotated def folded too, the kinds
// are inferred). An annotation of another kind proves a different
// prototype and stays legal (`def floor(x: float) -> int` answers 9);
// so does a module VARIABLE of the name. Defs only, same words.
const RESERVED_LIBM_1ARG: [&str; 25] = [
    "sqrt", "exp", "log", "log2", "log10", "exp2", "log1p", "logb",
    "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh",
    "tanh", "erf", "floor", "ceil", "round", "trunc", "nearbyint",
    "rint", "fabs",
];
const RESERVED_LIBM_2ARG: [&str; 3] = ["atan2", "fmod", "remainder"];

// the py twin's _libm_anno_proves_other: true when the annotation
// textually proves the slot is not a plain float. A missing
// annotation proves nothing - its kind may still be inferred float at
// the call sites - so the def refuses
fn libm_anno_proves_other(a: &Val) -> bool {
    if matches!(a, Val::Null) {
        return false;
    }
    !(a.head() == "name" && a.get(1).str_of() == "float")
}

// whether this func_def's name+prototype is one clang folds
fn libm_hijack(fd: &Val) -> bool {
    let name = fd.get(1).str_of();
    let params = fd.get(2).items();
    let (list, arity): (&[&str], usize) = if params.len() == 1 {
        (&RESERVED_LIBM_1ARG, 1)
    } else if params.len() == 2 {
        (&RESERVED_LIBM_2ARG, 2)
    } else {
        return false;
    };
    if !list.contains(&name.as_str()) {
        return false;
    }
    let annos = fd.get(4).items();
    if annos.len() != arity {
        return true;
    }
    for a in annos.iter() {
        if libm_anno_proves_other(a) {
            return false;
        }
    }
    let ret = fd.get(5);
    !libm_anno_proves_other(&ret)
}

fn module_name_clashes(stmts: &mut Vec<Val>) {
    let reserved = reserved_symbols();
    let mut bound = Vec::new();
    for st in stmts.iter() { module_bindings(st, &mut bound); }
    let mut funcs = Vec::new();
    function_symbols(stmts, None, &mut funcs);
    // a module-level binding of a name the generated code already uses
    // (printf, pow, rawstr_append, __silu_user_main, ...): the user
    // symbol would take over the runtime's calls or clash with the
    // declaration - refused by name before anything is emitted
    for (name, _form, _value) in &bound {
        if name != "main" && reserved.iter().any(|s| s == name) {
            bail(&format!("'{}{}", name, RESERVED_NAME_TEXT));
        }
    }
    for (f, fd) in &funcs {
        if f != "main"
            && (reserved.iter().any(|s| s == f) || libm_hijack(fd))
        {
            bail(&format!("'{}{}", f, RESERVED_NAME_TEXT));
        }
    }
    for (name, _form, _value) in &bound {
        if funcs.iter().any(|(f, _)| f == name) {
            bail(&format!("{}{}'", REBIND_TEXT, name));
        }
    }
    // a user `def main` is emitted under __silu_user_main: the calls of
    // `main(...)` the program writes follow (rename_main_callsites)
    if funcs.iter().any(|(f, _)| f == "main") {
        for st in stmts.iter_mut() { rename_main_callsites(st); }
    }
    if !bound.iter().any(|b| b.0 == "main") { return; }
    for (name, form, value) in &bound {
        if name == "main" && !literal_binding(form, value) {
            bail(MODULE_MAIN_TEXT);
        }
    }
    let mut classes = Vec::new();
    for st in stmts.iter() { class_names(st, &mut classes); }
    for st in stmts.iter_mut() { rename_module_main(st, &classes); }
}

fn walk_module(stmts: &[Val]) -> Vec<Val> {
    let mut b = FnB::new(1); // .1 = main ret slot
    let mut loops: Vec<String> = Vec::new();
    // P9 boundary: drop registrations leaked from an earlier phase
    CONCAT_TEMPS.with(|t| *t.borrow_mut() = Vec::new());
    TEMP_STRS.with(|t| *t.borrow_mut() = Vec::new());
    conv_block(&mut b, stmts, &mut loops);
    let has_user_main = stmts.iter().any(|st| {
        st.head() == "func_def" && st.get(1).str_of() == "main"
    });
    if has_user_main {
        let (main_atys, main_rty) = FN_SIGS.with(|m| m.borrow().iter()
            .find(|(k, _, _)| k == "main")
            .map(|(_, a, r)| (a.clone(), r.clone()))
            .unwrap_or_else(|| (Vec::new(), "int".into())));
        // the entry calls main with no argument, so a main that takes
        // one can never run - the Python plane refuses it by name (the
        // interpreter raises at run time)
        if !main_atys.is_empty() {
            bail(&format!(
                "main() takes {} argument(s); the program entry calls it with none",
                main_atys.len()));
        }
        let rll = rty_to_ll(&main_rty);
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call {} @\"__silu_user_main\"()", c, rll));
        if main_rty == "int" {
            let t = b.nx();
            b.line(format!("  %\"{}\" = trunc i64 %\"{}\" to i32", t, c));
            b.silent();
            b.line(format!("  ret i32 %\"{}\"", t));
        } else if main_rty == "bool" {
            // main's answer is the process exit code: a bool is 0 or 1
            // (the py twin's zext)
            let z = b.nx();
            b.line(format!("  %\"{}\" = zext i1 %\"{}\" to i32", z, c));
            b.silent();
            b.line(format!("  ret i32 %\"{}\"", z));
        } else if main_rty == "pyobj" || main_rty == "none" {
            // a boxed answer is read at run time: an int box is the
            // code, a bool box is 0 or 1, every other box and None are
            // 0 (pyobj_exit_code, the py twin's entry emission)
            let e = b.nx();
            b.line(format!(
                "  %\"{}\" = call i32 @\"pyobj_exit_code\"({{i32, i8*}}* %\"{}\")",
                e, c));
            b.silent();
            b.line(format!("  ret i32 %\"{}\"", e));
        } else {
            b.silent();
            b.line("  ret i32 0".into());
        }
    } else {
        b.silent(); // ret
        b.line("  ret i32 0".into());
    }
    // the b.render tail already ends with the inter-function blank
    // (the blocks' rendering); py's main follows the same single blank
    let mut out = b.render("define i32 @\"main\"()\n");
    let mut alloca_lines = String::new();
    MAIN_ALLOCAS.with(|m| {
        for (nm, ty) in m.borrow().iter().rev() {
            alloca_lines.push_str(&format!(
                "  %\"{}\" = alloca {}\n", nm, alloca_ty(ty)));
        }
    });
    if let Some(epos) = out.find("entry:\n") {
        out.insert_str(epos + "entry:\n".len(), &alloca_lines);
    }
    MAIN_OUT.with(|m| *m.borrow_mut() = Some(out));
    FUNC_DEFS.with(|f| f.borrow().clone())
}

thread_local! {
    static MAIN_OUT: RefCell<Option<String>> = const { RefCell::new(None) };
}

// The Python twin's rule (silu/typed_helpers.py: ALWAYSINLINE_MAX_IR_NODES
// / ir_size): a typed function is `alwaysinline` only up to this many IR
// nodes. Force-inlining a cluster of helpers that call each other is
// exponential - the always-inliner copies each callee into every caller,
// including into the copies - so a bigger body stays internal and LLVM's
// regular inliner decides.
const ALWAYSINLINE_MAX_IR_NODES: usize = 200;

/// Number of IR nodes in a subtree: every list node, as ir_size.
fn ir_size(v: &Val) -> usize {
    match v {
        Val::List(xs) => 1usize + xs.iter().map(ir_size).sum::<usize>(),
        _ => 0,
    }
}

// convert one function: params + body via conv_block with the FN_*
// context (locals shadow globals); allocas splice in reverse
// first-appearance order (params first) after the entry label
fn convert_func(fd: &Val) -> String {
    let params = fd.get(2).items();
    let annos = fd.get(4).items();
    let ret_anno = fd.get(5);
    let body = fd.get(3).items();
    {
        // a local that may be read before any statement assigning it ran:
        // the Python plane checks a flag and raises UnboundLocalError;
        // this emitter would read the slot - refuse the function
        let unbound = maybe_unbound(&body,
            &params.iter().map(|p| p.str_of()).collect::<Vec<_>>());
        if !unbound.is_empty() {
            bail(&format!("a local of '{}' may be read before any statement that assigns it has run ({}) - definite assignment is not lowered here",
                fd.get(1).str_of(), unbound.join(", ")));
        }
    }
    let mut name = fd.get(1).str_of();
    if name == "main" { name = "__silu_user_main".into(); }
    CUR_FN.with(|f| *f.borrow_mut() = name.clone());

    let mut atys = Vec::new();
    for (p, a) in params.iter().zip(annos.iter()) {
        if p.str_of().is_empty() { bail("param name"); }
        if matches!(a, Val::Null) {
            atys.push("pyobj".into());
            continue;
        }
        if a.head() == "name" {
            let t = a.get(1).str_of();
            if t != "int" && t != "float" && t != "bool" && !is_obj_annotation(&t)
                && !is_class(&t) && t != "str" && t != "strbuf" && !is_enum(&t) {
                bail(&format!("param type {} in {}", t, name));
            }
            if is_class(&t) { atys.push(format!("inst:{}", t)); }
            else if is_obj_annotation(&t) { atys.push("pyobj".into()); }
            else if t == "strbuf" { atys.push("buf".into()); }
            else if t == "str" { atys.push("str".into()); }
            else if is_enum(&t) { atys.push("int".into()); }
            else { atys.push(t.to_string()); }
        } else if a.head() == "subscript"
            && a.get(1).get(1).str_of() == "list" {
            atys.push(format!("list:{}", a.get(2).get(1).str_of()));
        } else if a.head() == "subscript"
            && a.get(1).get(1).str_of() == "dict" {
            match dict_rty(a) {
                Some(t) => atys.push(t),
                None => bail(&format!("param type in {}: {:?}", name, a)),
            }
        } else { bail(&format!("param type in {}: {:?}", name, a)); }
    }
    // missing return annotation -> infer from return statements
    // (parse_string -> str i8* + alwaysinline; parse_value -> pyobj)
    // The annotation is the contract (the Python twin's
    // _infer_function_signatures): a raw result has no None form, so a
    // function that can fall off the end - None in Python - is refused.
    // It used to return the kind's zero, "" / 0 / a null pointer.
    let anno_is_raw = match ret_anno.head() {
        "const" => false,             // -> None
        "subscript" => true,          // list[...] / dict[...]
        "name" => !is_obj_annotation(&ret_anno.get(1).str_of()),
        _ => false,                   // no annotation
    };
    if anno_is_raw && !definitely_returns(&body) {
        bail(&format!(
            "function '{}' can fall off the end without returning, but its '-> {}' result cannot be None - return on every path or annotate '-> object'",
            fd.get(1).str_of(), annotation_text(&ret_anno)));
    }
    let rty = resolve_fn_rty(&name, &body, &params, &annos, &ret_anno, &atys);
    // a container answered raw: the function is of the typed ABI, and its
    // callers take its answer for the container itself (answer_check)
    FN_RAW_RET.with(|f| *f.borrow_mut() =
        rty.starts_with("list:") || rty.starts_with("dict:"));

    let pyobj_params: Vec<String> = params.iter().zip(atys.iter())
        .filter(|(_, t)| *t == "pyobj")
        .map(|(p, _)| p.str_of()).collect();
    let mut fn_locals: Vec<String> = params.iter().map(|p| p.str_of()).collect();
    for st in &body { locals_of(st, &mut fn_locals); }

    // The module-level registries as they stand between functions.
    // Whatever this function registers under a module global's name
    // stays inside it (restored at its end) - and whatever the MODULE
    // registered under one of this function's own names stays out of
    // it: inside the function that name is its local (the Python
    // plane's _forget_module_bindings). First, before any statement of
    // the function inspects a name.
    let saved_names = module_names();
    ALIAS_MODULE.with(|m| *m.borrow_mut() = Some(saved_names.clone()));
    FN_REBOUND.with(|r| *r.borrow_mut() = fn_locals.clone());
    forget_module_bindings(&fn_locals);

    // the names this function binds as targets of loops over a dynamic
    // iterable: a pyobj from their first binding (decl_dyn_target_from_scalar)
    let mut dyn_targets: Vec<String> = Vec::new();
    collect_dyn_for(&body, &fn_locals, &pyobj_params, &mut dyn_targets);
    DYN_FOR_TARGETS.with(|t| *t.borrow_mut() = dyn_targets);

    // copies the module's own code keeps are visible here (kept_read);
    // a function's own end with it
    // the module's own copies stay visible through every function (a
    // function that reaches one of them is refused); the records a
    // function makes are its own and end with it. The snapshot is the
    // whole table: at module level every record is a module record, so
    // restoring "the records that stand now, module ones only" keeps the
    // marks this function made on them and drops its own
    let saved_kept: Vec<Kept> = KEPT.with(|k| k.borrow().clone());
    KEPT.with(|k| k.borrow_mut().retain(|r| r.module));
    FN_I.with(|f| *f.borrow_mut() = Vec::new());
    FN_F.with(|f| *f.borrow_mut() = Vec::new());
    FN_L.with(|f| *f.borrow_mut() = Vec::new());
    FN_PY.with(|f| *f.borrow_mut() = Vec::new());
    FN_COMP_DEAD.with(|f| *f.borrow_mut() = Vec::new());
    FN_PY_KIND.with(|f| *f.borrow_mut() = Vec::new());
    // the names holding the copy a call answered: the function's own
    // (the module's are put back at its end)
    let saved_answer_names =
        ANSWER_NAMES.with(|a| std::mem::take(&mut *a.borrow_mut()));
    let saved_typed_alias =
        TYPED_ALIAS.with(|t| std::mem::take(&mut *t.borrow_mut()));
    let saved_typed_answers =
        TYPED_ANSWERS.with(|t| std::mem::take(&mut *t.borrow_mut()));
    for (p, a) in params.iter().zip(annos.iter()) {
        if a.head() == "name" {
            let k = match a.get(1).str_of().as_str() {
                "list" | "tuple" => Some("seq"),
                "dict" => Some("dict"),
                "set" => Some("set"),
                _ => None,
            };
            if let Some(kind) = k {
                FN_PY_KIND.with(|m| m.borrow_mut().push((p.str_of(), kind)));
            }
        }
    }
    FN_D.with(|f| *f.borrow_mut() = Vec::new());
    FN_TY.with(|y| *y.borrow_mut() = Vec::new());
    FN_S.with(|y| *y.borrow_mut() = Vec::new());
    FN_JSON.with(|y| *y.borrow_mut() = Vec::new());
    FN_SBUF.with(|y| *y.borrow_mut() = Vec::new());
    FN_B.with(|y| *y.borrow_mut() = Vec::new());
    FN_STOR.with(|y| *y.borrow_mut() = Vec::new());
    TEMP_STRS.with(|t| *t.borrow_mut() = Vec::new());
    CONCAT_TEMPS.with(|t| *t.borrow_mut() = Vec::new());
    FN_ALLOCAS.with(|f| *f.borrow_mut() = Vec::new());
    FN_PARAMS.with(|f| *f.borrow_mut() = Vec::new());
    FN_PARAM_NAMES.with(|f| *f.borrow_mut() = params.iter()
        .map(|p| p.str_of()).collect());
    fn collect_assigned(stmts: &[Val], out: &mut Vec<String>) {
        for st in stmts {
            if !matches!(st, Val::List(_)) { continue; }
            match st.head() {
                "assign" | "ann_assign" => {
                    if let Some(Val::Str(nm)) = st.items().get(1) {
                        if !out.contains(nm) { out.push(nm.clone()); }
                    }
                }
                "aug_assign" => {
                    let t = st.get(1);
                    if t.head() == "name" {
                        let nm = t.get(1).str_of();
                        if !out.contains(&nm) { out.push(nm); }
                    }
                }
                "if" => {
                    collect_assigned(&st.get(2).items(), out);
                    collect_assigned(&st.get(3).items(), out);
                }
                "while" => collect_assigned(&st.get(2).items(), out),
                "for" => {
                    fn add_tgt(t: &Val, out: &mut Vec<String>) {
                        if let Val::Str(nm) = t {
                            if !out.contains(nm) { out.push(nm.clone()); }
                        } else if t.head() == "name" {
                            let nm = t.get(1).str_of();
                            if !out.contains(&nm) { out.push(nm); }
                        } else if t.head() == "tuple" {
                            for el in t.get(1).items() { add_tgt(&el, out); }
                        }
                    }
                    add_tgt(&st.get(1), out);
                    collect_assigned(&st.get(3).items(), out);
                }
                _ => {}
            }
        }
    }
    let mut fn_assigned: Vec<String> = Vec::new();
    collect_assigned(&body, &mut fn_assigned);
    FN_ASSIGNED.with(|f| *f.borrow_mut() = fn_assigned);
    FN_RET.with(|r| *r.borrow_mut() = rty.to_string());
    IN_FN.with(|v| *v.borrow_mut() = true);

    let n = params.len();
    let arg_ll = |t: &str| match t {
        "float" => "double",
        "bool" => "i1",
        t if t.starts_with("list:") || t.starts_with("inst:")
            || t.starts_with("dict:")
            || t == "str" || t == "json" || t == "buf" => "i8*",
        "pyobj" => "{i32, i8*}*",
        _ => "i64",
    };
    let rty_ll = rty_to_ll(&rty);
    let header = format!(
        "define internal {} @\"{}\"({}){}\n",
        rty_ll, name,
        params.iter().zip(atys.iter()).enumerate()
            .map(|(i, (_, t))| format!("{} %\".{}\"",
                arg_ll(t), i + 1))
            .collect::<Vec<_>>().join(", "),
        if rty == "none" || rty == "pyobj" { "" }
        else if 1 + body.iter().map(ir_size).sum::<usize>()
            <= ALWAYSINLINE_MAX_IR_NODES { " alwaysinline" }
        else { "" });

    let mut b = FnB::new(n + 1); // .1..N args, .N+1 ret slot
    // container params: alloca+store pairs in the splice, forward order
    let mut container_pairs = String::new();
    // owned str params (whole-use: slice base / len arg / by-name
    // compare) flip the prologue to the split form: params REVERSED
    // (str: alloca+null+store, container: bare alloca), container
    // stores deferred forward (jsonparse evidence)
    fn str_owned(body: &[Val], pn: &str) -> bool {
        fn scan(v: &Val, pn: &str) -> bool {
            if let Val::List(items) = v {
                let h = v.head();
                if h == "subscript" && v.get(1).head() == "name"
                    && v.get(1).get(1).str_of() == pn
                    && v.get(2).head() == "slice" { return true; }
                if h == "call" && v.get(1).head() == "name"
                    && v.get(1).get(1).str_of() == "len" {
                    let ia = v.get(2).items();
                    if ia.len() == 1 && ia[0].head() == "name"
                        && ia[0].get(1).str_of() == pn { return true; }
                }
                if (h == "==" || h == "!=")
                    && v.get(1).head() == "name"
                    && v.get(1).get(1).str_of() == pn
                    && v.get(2).head() == "const"
                    && matches!(v.get(2).get(1), Val::Str(_)) { return true; }
                for i in items { if scan(i, pn) { return true; } }
            }
            false
        }
        scan(&Val::List({
            let mut v = vec![Val::Str("body".into())];
            v.extend_from_slice(body);
            v
        }), pn)
    }
    SPLIT_FORM.with(|x| *x.borrow_mut() = false);
    // split form (reversed params, str null-init) applies when an owned
    // str param is detected (slice/len/by-name compare) OR the function
    // carries an explicit return annotation (typed path: _declare_var
    // null-inits every RAWSTR param). pyobj-returning functions without
    // an annotation keep the plain prologue (jsonparse.si parse_value vs
    // jsonparse_json parse_value evidence)
    let has_ret_anno = !matches!(ret_anno, Val::Null)
        && rty != "none" && rty != "pyobj";
    let any_owned = rty != "none" && rty != "pyobj" && (params.iter().zip(atys.iter())
        .any(|(p, t)| t == "str" && str_owned(&body, &p.str_of()))
        || has_ret_anno);
    if !any_owned {
    for (i, (p, t)) in params.iter().zip(atys.iter()).enumerate() {
        if t == "buf" {
            // strbuf param: container-pair alloca+store, no split form
            FN_SBUF.with(|y| y.borrow_mut().push(p.str_of()));
            container_pairs.push_str(&format!(
                "  %\"{}\" = alloca i8*\n  store i8* %\".{}\", i8** %\"{}\"\n",
                p.str_of(), i + 1, p.str_of()));
        } else if t.starts_with("list:") {
            FN_L.with(|f| f.borrow_mut()
                .push((p.str_of(), t.split(':').nth(1).unwrap_or("int").to_string())));
            container_pairs.push_str(&format!(
                "  %\"{}\" = alloca i8*\n  store i8* %\".{}\", i8** %\"{}\"\n",
                p.str_of(), i + 1, p.str_of()));
        } else if t.starts_with("dict:") {
            // a typed dict parameter: one i8* pair, registered with its
            // key/value kinds (subscript, len and print read them)
            let (dk, dv) = dict_rty_parts(t);
            FN_D.with(|f| f.borrow_mut().push(p.str_of()));
            DCT_SLOTS.with(|m| m.borrow_mut().push(p.str_of()));
            DCT_KEYS.with(|m| m.borrow_mut().push((p.str_of(), dk)));
            DCT_VALS.with(|m| m.borrow_mut().push((p.str_of(), dv)));
            container_pairs.push_str(&format!(
                "  %\"{}\" = alloca i8*\n  store i8* %\".{}\", i8** %\"{}\"\n",
                p.str_of(), i + 1, p.str_of()));
        } else if t == "str" {
            // unowned str params: direct alloca+store, no null-init
            // (parse_array/object/value); the null pair is split-form only
            FN_S.with(|y| y.borrow_mut().push(p.str_of()));
            if rty != "none" && rty != "pyobj" {
                FN_PARAMS.with(|f| f.borrow_mut()
                    .push((p.str_of(), t.clone())));
            }
            container_pairs.push_str(&format!(
                "  %\"{}\" = alloca i8*\n  store i8* %\".{}\", i8** %\"{}\"\n",
                p.str_of(), i + 1, p.str_of()));
        } else if t == "pyobj" {
            FN_PY.with(|f| f.borrow_mut().push(p.str_of()));
            PY_SLOTS.with(|f| f.borrow_mut().push(p.str_of()));
            container_pairs.push_str(&format!(
                "  %\"{}\" = alloca {{i32, i8*}}*\n  store {{i32, i8*}}* %\".{}\", {{i32, i8*}}** %\"{}\"\n",
                p.str_of(), i + 1, p.str_of()));
        } else {
            if rty == "none" || rty == "pyobj" {
                if let Some(cls) = t.strip_prefix("inst:") {
                    FN_TY.with(|y| y.borrow_mut()
                        .push((p.str_of(), cls.to_string())));
                    container_pairs.push_str(&format!(
                        "  %\"{}\" = alloca i8*\n  store i8* %\".{}\", i8** %\"{}\"\n",
                        p.str_of(), i + 1, p.str_of()));
                    continue;
                }
                if t == "float" { FN_F.with(|f| f.borrow_mut().push(p.str_of())); }
                else if t == "bool" { FN_B.with(|f| f.borrow_mut().push(p.str_of())); }
                else { FN_I.with(|f| f.borrow_mut().push(p.str_of())); }
                let ll = arg_ll(t);
                container_pairs.push_str(&format!(
                    "  %\"{}\" = alloca {}\n  store {} %\".{}\", {}* %\"{}\"\n",
                    p.str_of(), ll, ll, i + 1, ll, p.str_of()));
                continue;
            }
            FN_PARAMS.with(|f| f.borrow_mut()
                .push((p.str_of(), t.clone())));
            if let Some(cls) = t.strip_prefix("inst:") {
                FN_TY.with(|y| y.borrow_mut()
                    .push((p.str_of(), cls.to_string())));
                // instance params: i8* alloca+store pairs (calc evidence)
                container_pairs.push_str(&format!(
                    "  %\"{}\" = alloca i8*\n  store i8* %\".{}\", i8** %\"{}\"\n",
                    p.str_of(), i + 1, p.str_of()));
                continue;
            }
            if t == "float" { FN_F.with(|f| f.borrow_mut().push(p.str_of())); }
            else if t == "bool" { FN_B.with(|f| f.borrow_mut().push(p.str_of())); }
            else { FN_I.with(|f| f.borrow_mut().push(p.str_of())); }
        }
    }
    // param stores forward at body start (silent slots); container
    // stores live in the splice but STILL consume their slot
    for (i, (p, t)) in params.iter().zip(atys.iter()).enumerate() {
        if SPLIT_FORM.with(|x| *x.borrow_mut()) { break; }
        if rty == "none" || rty == "pyobj" {
            b.silent();
            continue;
        }
        // str pairs consume one splice slot (direct store); scalars one
        if t == "str" { b.silent(); continue; }
        b.silent();
        if t.starts_with("list:") || t.starts_with("inst:")
            || t.starts_with("dict:") || t == "pyobj" {
            continue;
        }
        let ll = arg_ll(t);
        b.line(format!("  store {} %\".{}\", {}* %\"{}\"",
            ll, i + 1, ll, p.str_of()));
    }
    } else {
        // split form: params REVERSED (str: alloca+null+store inline;
        // containers: bare alloca), container stores deferred forward
        let mut deferred: Vec<String> = Vec::new();
        for (i, (p, t)) in params.iter().zip(atys.iter()).enumerate().rev() {
            if t == "str" {
                FN_S.with(|y| y.borrow_mut().push(p.str_of()));
                container_pairs.push_str(&format!(
                    "  %\"{}\" = alloca i8*\n  store i8* null, i8** %\"{}\"\n",
                    p.str_of(), p.str_of()));
                deferred.insert(0, format!(
                    "  store i8* %\".{}\", i8** %\"{}\"",
                    i + 1, p.str_of()));
                b.silent(); b.silent();
            } else if t.starts_with("inst:") {
                FN_TY.with(|y| y.borrow_mut().push(
                    (p.str_of(), t.strip_prefix("inst:").unwrap_or("").to_string())));
                container_pairs.push_str(&format!(
                    "  %\"{}\" = alloca i8*\n", p.str_of()));
                deferred.insert(0, format!(
                    "  store i8* %\".{}\", i8** %\"{}\"",
                    i + 1, p.str_of()));
                b.silent();
            } else if t.starts_with("list:") {
                FN_L.with(|f| f.borrow_mut().push(
                    (p.str_of(), t.split(':').nth(1).unwrap_or("int").to_string())));
                container_pairs.push_str(&format!(
                    "  %\"{}\" = alloca i8*\n", p.str_of()));
                deferred.insert(0, format!(
                    "  store i8* %\".{}\", i8** %\"{}\"",
                    i + 1, p.str_of()));
                b.silent();
            } else if t.starts_with("dict:") {
                let (dk, dv) = dict_rty_parts(t);
                FN_D.with(|f| f.borrow_mut().push(p.str_of()));
                DCT_SLOTS.with(|m| m.borrow_mut().push(p.str_of()));
                DCT_KEYS.with(|m| m.borrow_mut().push((p.str_of(), dk)));
                DCT_VALS.with(|m| m.borrow_mut().push((p.str_of(), dv)));
                container_pairs.push_str(&format!(
                    "  %\"{}\" = alloca i8*\n", p.str_of()));
                deferred.insert(0, format!(
                    "  store i8* %\".{}\", i8** %\"{}\"",
                    i + 1, p.str_of()));
                b.silent();
            } else if t == "pyobj" {
                FN_PY.with(|f| f.borrow_mut().push(p.str_of()));
                PY_SLOTS.with(|f| f.borrow_mut().push(p.str_of()));
                container_pairs.push_str(&format!(
                    "  %\"{}\" = alloca {{i32, i8*}}*\n", p.str_of()));
                deferred.insert(0, format!(
                    "  store {{i32, i8*}}* %\".{}\", {{i32, i8*}}** %\"{}\"",
                    i + 1, p.str_of()));
                b.silent();
            } else {
                if t == "float" { FN_F.with(|f| f.borrow_mut().push(p.str_of())); }
                else if t == "bool" { FN_B.with(|f| f.borrow_mut().push(p.str_of())); }
                else { FN_I.with(|f| f.borrow_mut().push(p.str_of())); }
                container_pairs.push_str(&format!(
                    "  %\"{}\" = alloca {}\n", p.str_of(), arg_ll(t)));
                deferred.insert(0, format!(
                    "  store {} %\".{}\", {}* %\"{}\"",
                    arg_ll(t), i + 1, arg_ll(t), p.str_of()));
                b.silent();
            }
        }
        for d in deferred {
            container_pairs.push_str(&d);
            container_pairs.push('\n');
        }
    }

    let mut loops: Vec<String> = Vec::new();
    let ended = conv_block(&mut b, &body, &mut loops);
    if !ended {
        // implicit returns drop owned local raw strings first
        let locals = FN_S.with(|f| f.borrow().clone());
        for nm in locals {
            if FN_PARAM_NAMES.with(|p| p.borrow().iter().any(|x| x == &nm)) {
                continue;
            }
            let l = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", l, nm));
            b.silent();
            b.line(format!("  call void @\"rawstr_free\"(i8* %\"{}\")", l));
        }
        if rty != "str" { b.silent(); }
        match rty.as_str() {
            "str" => {
                let gname = add_str("");
                let g = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr [1 x i8], [1 x i8]* @\"{}\", i32 0, i32 0",
                    g, gname));
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawstr_new_copy\"(i8* %\"{}\", i64 0)",
                    c, g));
                b.silent();
                b.line(format!("  ret i8* %\"{}\"", c));
            }
            _ => emit_default_ret(&mut b, &rty),
        }
    }
    IN_FN.with(|v| *v.borrow_mut() = false);
    DYN_FOR_TARGETS.with(|t| *t.borrow_mut() = Vec::new());
    FN_COMP_DEAD.with(|f| *f.borrow_mut() = Vec::new());
    FN_PY_KIND.with(|f| *f.borrow_mut() = Vec::new());
    FN_REBOUND.with(|r| *r.borrow_mut() = Vec::new());
    restore_module_names(saved_names);
    {
        // the function is over: a copy a call answered that it changed in
        // place took the change with it - the program changed the
        // container, the compiled program would change nothing
        let hit = KEPT.with(|k| {
            let mut out = String::new();
            for rec in k.borrow().iter() {
                if !rec.module && rec.answer && rec.copy_changed {
                    out = format!(
                        "cannot compile the function '{}': it changes in place a \
                         detached COPY of the typed {} '{}' - the answer of a \
                         function of the dynamic ABI - and gives the change to \
                         nobody: the container would stay as it was, and they \
                         would not be one object",
                        name, kept_noun(&rec.source), rec.source);
                    break;
                }
            }
            out
        });
        if !hit.is_empty() { bail(&hit); }
    }
    KEPT.with(|k| {
        let mut k = k.borrow_mut();
        let mut out: Vec<Kept> = k.iter().filter(|r| r.module).cloned().collect();
        for rec in saved_kept {
            if !out.iter().any(|o| o.holder == rec.holder && o.source == rec.source) {
                out.push(rec);
            }
        }
        *k = out;
    });
    ANSWER_NAMES.with(|a| *a.borrow_mut() = saved_answer_names);
    TYPED_ALIAS.with(|t| *t.borrow_mut() = saved_typed_alias);
    TYPED_ANSWERS.with(|t| *t.borrow_mut() = saved_typed_answers);

    // allocas: LOCALS reversed first, then PARAMS reversed (spectral)
    let mut alloca_lines = String::new();
    FN_ALLOCAS.with(|f| {
        for (nm, ty) in f.borrow().iter().rev() {
            alloca_lines.push_str(&format!("  %\"{}\" = alloca {}\n",
                nm, alloca_ty(ty)));
            if ty == "str" {
                alloca_lines.push_str(&format!(
                    "  store i8* null, i8** %\"{}\"\n", nm));
            }
        }
    });
    FN_PARAMS.with(|f| {
        for (nm, ty) in f.borrow().iter().rev() {
            if ty.starts_with("inst:") || ty == "str"
                || ty.starts_with("list:") { continue; }
            alloca_lines.push_str(&format!("  %\"{}\" = alloca {}\n",
                nm, alloca_ty(ty)));
        }
    });
    alloca_lines.push_str(&container_pairs);
    let mut out = b.render(&header);
    if let Some(epos) = out.find("entry:\n") {
        out.insert_str(epos + "entry:\n".len(), &alloca_lines);
    } else {
        out.push_str(&alloca_lines);
    }
    out
}

#[derive(Clone, Debug)]
enum Typed { I64(String), F64(String), Str(String), PStr(String),
             Inst(String), Pyo(String), Bool(String) } // Bool = i1 value

fn expr_class(e: &Val) -> Option<String> {
    match e.head() {
        "name" => fn_ty_of(&e.get(1).str_of()),
        "call" => {
            let fname = if e.get(1).head() == "name" {
                let cn = e.get(1).get(1).str_of();
                if is_class(&cn) && !is_dyn_class(&cn) {
                    return Some(cn);
                }
                cn
            } else if e.get(1).head() == "attribute"
                && e.get(1).get(1).head() == "name" {
                let bn = e.get(1).get(1).get(1).str_of();
                let cls = fn_ty_of(&bn)?;
                format!("{}__{}", cls, e.get(1).get(2).str_of())
            } else { return None; };
            FN_SIGS.with(|s| s.borrow().iter().find(|(k, _, _)| k == &fname)
                .and_then(|(_, _, r)| r.strip_prefix("inst:").map(str::to_string)))
        }
        "subscript" if e.get(1).head() == "attribute"
            && e.get(1).get(1).head() == "name" => {
            let bn = e.get(1).get(1).get(1).str_of();
            let fld = e.get(1).get(2).str_of();
            fn_ty_of(&bn).and_then(|c| class_fields(&c))
                .and_then(|fs| fs.into_iter().find(|(f, _)| f == &fld))
                .and_then(|(_, t)| t.strip_prefix("list:").map(str::to_string))
                .filter(|t| is_class(t))
        }
        _ => None,
    }
}

fn is_str_expr(e: &Val) -> bool {
    match e.head() {
        "const" => matches!(e.get(1), Val::Str(_)),
        "name" => {
            let n = e.get(1).str_of();
            is_local_s(&n) || STR_SLOTS.with(|s| s.borrow().iter().any(|x| x == &n))
        }
        "attribute" if e.get(1).head() == "name" => {
            let bn = e.get(1).get(1).str_of();
            let fld = e.get(2).str_of();
            fn_ty_of(&bn).and_then(|c| class_fields(&c))
                .and_then(|fs| fs.into_iter().find(|(f, _)| f == &fld))
                .map(|(_, t)| t == "str").unwrap_or(false)
        }
        "subscript" => {
            // a str-valued dict's read IS a str expr (d["k"] + ... rides
            // the concat arm - u30; the char-pair pause machinery no-ops
            // on it: the dict read never registers a pending pair)
            if e.get(1).head() == "name" {
                let bn = e.get(1).get(1).str_of();
                if DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &bn))
                    && dct_val_ty(&bn) == "str" {
                    return true;
                }
            }
            is_str_expr(&e.get(1))
        }
        "+" => is_str_expr(&e.get(1)) || is_str_expr(&e.get(2)),
        "call" => {
            if e.get(1).head() == "attribute" && e.get(1).get(2).str_of() == "join" {
                return true;
            }
            let target = if e.get(1).head() == "name" {
                e.get(1).get(1).str_of()
            } else if e.get(1).head() == "attribute"
                && e.get(1).get(1).head() == "name" {
                let bn = e.get(1).get(1).get(1).str_of();
                match fn_ty_of(&bn) {
                    Some(c) => format!("{}__{}", c, e.get(1).get(2).str_of()),
                    None => return false,
                }
            } else { return false; };
            if matches!(target.as_str(),
                "chr" | "str" | "unescape" | "json_quote" | "read_file"
                | "read_stdin" | "read_line" | "input") {
                return true;
            }
            FN_SIGS.with(|s| s.borrow().iter()
                .any(|(n, _, r)| n == &target && r == "str"))
        }
        _ => false,
    }
}

// a NAME passed to a parameter of a typed list: a dynamic (pyobj) list
// is unboxed to the parameter's kind, as the Python plane does. Loaded
// as a raw list it handed the callee a box where a {len, cap, items}
// header belongs (`ys = [1, 2]; print(f(ys))` answered 4 for 2); a
// typed list is its slot's pointer. For a dynamic name the second answer
// is (the box loaded, the copy made of it): the copy may have to go
// back into the box after the call (alias calls)
fn list_arg(b: &mut FnB, nm: &str, ty: &str)
    -> (String, Option<(String, String)>) {
    if is_py(nm) {
        check_comp_dead(nm);
        let l = b.nx();
        b.line(format!("  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}",
            l, py_slot(nm)));
        let conv = if ty == "list:str" {
            "pylist_to_rawlist_str"
        } else { "pylist_to_rawlist" };
        let rl = b.nx();
        b.line(format!("  %\"{}\" = call i8* @\"{}\"({{i32, i8*}}* %\"{}\")",
            rl, conv, l));
        return (format!("i8* %\"{}\"", rl),
                Some((format!("{{i32, i8*}}* %\"{}\"", l),
                      format!("i8* %\"{}\"", rl))));
    }
    let l = b.nx();
    b.line(format!("  %\"{}\" = load i8*, i8** {}", l, lst_slot(nm)));
    (format!("i8* %\"{}\"", l), None)
}

/// A call of a function of the module: the arguments left to right,
/// the call by its collected signature. The tail of eval_expr's "call"
/// arm, which only a name no builtin answers reached - and which the
/// gate of a name the program binds (`callee_is_bound`) goes to
/// directly, ahead of every builtin arm (a def of the program named
/// `str` or `int` used to answer the builtin under that name).
fn user_call(b: &mut FnB, e: &Val, slot_i: &dyn Fn(&str) -> String,
             slot_f: &dyn Fn(&str) -> String, fslots: &[String]) -> Typed {
    // user function call: eval args left to right, valued call;
    // arg/return types come from the collected signatures
    let fname = e.get(1).get(1).str_of();
    if e.get(1).head() != "name" { bail("call target"); }
    // the user main is tabled as `main` and called under its emitted name
    let key = if fname == "__silu_user_main" { "main" } else { fname.as_str() };
    let sig = FN_SIGS.with(|m| m.borrow().iter()
        .find(|(k, _, _)| k == key).cloned());
    let (_, atys, rty) = match sig {
        Some(t) => t,
        None => bail(&format!("unknown function: {}", fname)),
    };
    let args = e.get(2).items();
    let mut parts = Vec::new();
    let mut writebacks: Vec<(String, String, String, String)> = Vec::new();
    // alias calls: which arguments are dynamic values, and the
    // dynamic lists unboxed into a typed parameter's copy
    let mut alias_fams: Vec<Option<String>> = Vec::new();
    let mut alias_backs: Vec<(usize, String, String, String, String)> = Vec::new();
    // typed lists boxed into a dynamic parameter's copy
    let mut alias_t2d: Vec<(usize, String, String, String, String)> = Vec::new();
    // dynamic values unboxed into a typed dict parameter's copy
    let mut dict_unbox_args: Vec<(usize, String, String)> = Vec::new();
    for (i, a) in args.iter().enumerate() {
        let ty = atys.get(i).map(|s| s.as_str()).unwrap_or("int");
        if std::env::var("SB_DBG").is_ok() {
            eprintln!("ARG ty={} head={:?}", ty, a.head());
        }
        if ty.starts_with("list:") {
            // container arg: a name loads its slot (a dynamic one is
            // unboxed), a str literal builds a pylist, any other literal
            // boxes and unboxes (the Python plane's shape)
            if a.head() == "name" {
                let nm = a.get(1).str_of();
                let (part, unboxed) = list_arg(b, &nm, ty);
                if let Some((ref bx, ref raw)) = unboxed {
                    alias_backs.push((i, nm, ty.to_string(), bx.clone(), raw.clone()));
                }
                // an unboxed dynamic list is a dynamic value
                alias_fams.push(alias_unboxed_family(a, unboxed.is_some()));
                parts.push(part);
                continue;
            }
            if a.head() == "list" {
                let elems = a.items().get(1).cloned()
                    .unwrap_or(Val::Null);
                if ty == "list:str" {
                    // str-typed callee param: boxed build then
                    // pylist_to_rawlist_str (probe(["alpha",
                    // "beta"]) evidence) - the Python twin keys
                    // this on the PARAM type, not the callee ret
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call {{i32, i8*}}* @\"create_list\"()", c));
                    if let Val::List(vs) = &elems {
                        for el in vs.iter() {
                            let ev = eval_expr(b, el, slot_i, slot_f, fslots);
                            let s = to_pyobj(b, ev);
                            let ap = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call {{i32, i8*}}* @\"list_append\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {})",
                                ap, c, s));
                        }
                    }
                    let rl = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"pylist_to_rawlist_str\"({{i32, i8*}}* %\"{}\")",
                        rl, c));
                    alias_fams.push(None);
                    parts.push(format!("i8* %\"{}\"", rl));
                    continue;
                }
                if rty == "pyobj" || rty == "json" {
                    // pyobj/json-callee list literal arg: boxed domain
                    // create_list + create_int + list_append,
                    // then pylist_to_rawlist (main [0] evidence)
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call {{i32, i8*}}* @\"create_list\"()", c));
                    if let Val::List(vs) = &elems {
                        for el in vs.iter() {
                            let ev = eval_expr(b, el, slot_i, slot_f, fslots);
                            let Typed::I64(r) = ev else {
                                bail("py list lit elem") };
                            let bi = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 {})",
                                bi, r));
                            let ap = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call {{i32, i8*}}* @\"list_append\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* %\"{}\")",
                                ap, c, bi));
                        }
                    }
                    let rl = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"pylist_to_rawlist\"({{i32, i8*}}* %\"{}\")",
                        rl, c));
                    alias_fams.push(None);
                    parts.push(format!("i8* %\"{}\"", rl));
                    continue;
                }
                // any other typed list parameter: the Python plane
                // has no unboxer for the kind but int (list[float]
                // stays a compile-time refusal there), and for int it
                // boxes the literal into a pylist and unboxes the box
                // (create_list + per-element box + pylist_to_rawlist) -
                // a rawlist_new built here was a different shape nobody
                // compared until a dict-parameter probe let the oracle
                // reach this arm
                if ty != "list:int" {
                    bail(&format!("list literal arg for a '{}' parameter", ty));
                }
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"create_list\"()", c));
                if let Val::List(vs) = &elems {
                    for el in vs.iter() {
                        let ev = eval_expr(b, el, slot_i, slot_f, fslots);
                        let obj = to_pyobj(b, ev);
                        let ap = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call {{i32, i8*}}* @\"list_append\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {})",
                            ap, c, obj));
                    }
                }
                let rl = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"pylist_to_rawlist\"({{i32, i8*}}* %\"{}\")",
                    rl, c));
                alias_fams.push(None);
                parts.push(format!("i8* %\"{}\"", rl));
                continue;
            }
            bail("call list arg");
        }
        let av = eval_expr(b, a, slot_i, slot_f, fslots);
        alias_fams.push(alias_arg_family(a, &av));
        match (av, ty) {
            (Typed::I64(r), "int") => parts.push(format!("i64 {}", r)),
            (Typed::Pyo(r), "int") => {
                let u = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i64 @\"unbox_int\"({{i32, i8*}}* {})", u, r));
                parts.push(format!("i64 %\"{}\"", u));
            }
            (Typed::Bool(r), "bool") => parts.push(format!("i1 {}", r)),
            (Typed::Pyo(r), "bool") => {
                let u = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i1 @\"unbox_bool\"({{i32, i8*}}* {})", u, r));
                parts.push(format!("i1 %\"{}\"", u));
            }
            (v, "pyobj") if raw_str_list_expr(a) && a.head() == "name" => {
                let raw = match &v {
                    Typed::Inst(r) | Typed::Str(r) => r.clone(),
                    _ => bail("raw list call writeback"),
                };
                let boxed = to_pyobj_expr(b, a, v);
                parts.push(format!("{{i32, i8*}}* {}", boxed));
                // a callee that only reads the list keeps the
                // write-back the call always had; one that changes
                // its copy gets the copy back into the list, in
                // place (alias calls)
                if alias_reads(&fname, i) {
                    let before = b.nx();
                    b.line(format!("  %\"{}\" = call i64 @\"rawlist_len\"(i8* {})",
                        before, raw));
                    writebacks.push(
                        (a.get(1).str_of(), raw, before, boxed));
                } else {
                    alias_t2d.push((i, a.get(1).str_of(),
                        "rawlist_str".to_string(), raw, boxed));
                }
            }
            (v, "pyobj") => {
                // a typed list NAME of another family (int,
                // float) or a typed dict NAME: a copy inside the
                // callee (alias calls)
                let t2d = match &v {
                    Typed::Inst(raw) | Typed::Str(raw)
                        if a.head() == "name" => {
                        alias_arg_family(a, &v)
                            .filter(|f| alias_is_typed_family(f))
                            .map(|f| (i, a.get(1).str_of(), f,
                                      raw.clone()))
                    }
                    _ => None,
                };
                let r = to_pyobj_expr(b, a, v);
                if let Some((index, nm, fam, raw)) = t2d {
                    alias_t2d.push((index, nm, fam, raw, r.clone()));
                }
                parts.push(format!("{{i32, i8*}}* {}", r));
            }
            (Typed::Pyo(r), "float") => {
                let u = b.nx();
                b.line(format!(
                    "  %\"{}\" = call double @\"unbox_float\"({{i32, i8*}}* {})", u, r));
                parts.push(format!("double %\"{}\"", u));
            }
            (v, "float") => {
                let r = to_f64(b, v);
                parts.push(format!("double {}", r));
            }
            (Typed::Pyo(r), t) if t.starts_with("dict:") => {
                // a dynamic value for a typed dict parameter: unboxed at
                // the call site (the Python plane's _coerce -> _unbox).
                // The unbox is a COPY; whether the callee may change it
                // is the copy-back question below, once every argument's
                // family is known.
                let an = if a.head() == "name" {
                    a.get(1).str_of()
                } else { String::new() };
                dict_unbox_args.push((i, an, t.to_string()));
                let conv = match dict_unbox_fn(t) {
                    Some(c) => c,
                    None => bail(&format!(
                        "call arg type: a dynamic value for a '{}' parameter", t)),
                };
                let u = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"{}\"({{i32, i8*}}* {})", u, conv, r));
                parts.push(format!("i8* %\"{}\"", u));
            }
            (v, t) if t.starts_with("dict:") => {
                let r = match v {
                    Typed::Inst(r) | Typed::Str(r) => r,
                    _ => bail(&format!(
                        "call arg type: a value for a '{}' parameter", t)),
                };
                parts.push(format!("i8* {}", r));
            }
            (v, t) if t == "str" || t == "buf"
                || t.starts_with("inst:")
                || t.starts_with("list:") => {
                let r = match v {
                    Typed::Inst(r) | Typed::Str(r) => {
                        if t == "str" { none_as_str(&r); }
                        r
                    }
                    Typed::PStr(_) | Typed::Pyo(_) => to_raw(b, v),
                    // an int for a pointer parameter became the
                    // pointer (f(5) for `a: C`: SIGSEGV on the first
                    // field read) - the typed planes refuse it
                    Typed::I64(_) => bail(&format!(
                        "call arg type: an int for a '{}' parameter", t)),
                    _ => bail("call arg type"),
                };
                parts.push(format!("i8* {}", r));
            }
            _ => { eprintln!("ucall fail f={} ty={}", fname, ty);
                bail("call arg type") },
        }
    }
    // a dynamic value unboxed into a typed dict parameter is a COPY. The
    // callee may change it in place, and then the caller's box (the very
    // object of a name, of a module-level container, what another
    // parameter holds) would answer stale values: the Python plane pours
    // the copy back, and a dict has no copy-back there. Its refusal
    // conditions are the alias walk's; this oracle asks the same ones.
    for (index, arg, kind) in &dict_unbox_args {
        let own_fresh = args.get(*index)
            .map(|n| n.head() != "name" && alias_arg_is_fresh(n))
            .unwrap_or(false);
        if own_fresh { continue; }
        if alias_needs_back(&fname, *index, arg, &args, 0, &alias_fams,
                            "obj", Some("dict"), false) {
            // the same sentence the Python plane reaches when the plan
            // needs a copy-back the dict kind does not have
            let pname = alias_fn(&fname)
                .map(|(_, ps, _)| ps.get(*index).cloned()
                    .unwrap_or_else(|| format!("{}", index + 1)))
                .unwrap_or_default();
            let arg_desc = if arg.is_empty() {
                format!("argument {}", index + 1)
            } else {
                format!("the argument '{}'", arg)
            };
            bail(&format!(
                "cannot compile the call of '{}' with {} (a dict of another \
                 representation inside '{}', where its parameter '{}' is a copy): a {} \
                 parameter has no copy-back yet",
                fname, arg_desc, fname, pname, dict_family_name(kind)));
        }
    }
    let c = b.nx();
    let rll = rty_to_ll(&rty);
    b.line(format!("  %\"{}\" = call {} @\"{}\"({})",
        c, rll, fname, parts.join(", ")));
    if rty == "buf" {
        return Typed::Str(format!("%\"{}\"", c));
    }
    for (nm, _raw, before, boxed) in writebacks {
        let back = b.nx();
        b.line(format!(
            "  %\"{}\" = call i8* @\"pylist_to_rawlist_str\"({{i32, i8*}}* {})",
            back, boxed));
        let after = b.nx();
        b.line(format!("  %\"{}\" = call i64 @\"rawlist_len\"(i8* %\"{}\")",
            after, back));
        let ne = b.nx();
        b.line(format!(
            "  %\"{}\" = icmp ne i64 %\"{}\", %\"{}\"", ne, after, before));
        let old = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** {}", old, lst_slot(&nm)));
        let sel = b.nx();
        b.line(format!(
            "  %\"{}\" = select  i1 %\"{}\", i8* %\"{}\", i8* %\"{}\"",
            sel, ne, back, old));
        b.silent();
        b.line(format!("  store i8* %\"{}\", i8** {}", sel, lst_slot(&nm)));
    }
    alias_emit_backs(b, &fname, &alias_backs, &alias_fams, &args, 0);
    alias_emit_t2d(b, &fname, &alias_t2d, &alias_fams, &args, 0);
    if rty == "float" { return Typed::F64(format!("%\"{}\"", c)); }
    if rty == "bool" { return Typed::Bool(format!("%\"{}\"", c)); }
    if rty == "str" || rty == "json" || rty.starts_with("inst:")
        || rty.starts_with("list:") || rty.starts_with("dict:") {
        return Typed::Inst(format!("%\"{}\"", c));
    }
    if rty == "none" || rty == "pyobj" {
        return Typed::Pyo(format!("%\"{}\"", c));
    }
    Typed::I64(format!("%\"{}\"", c))
}

/// The Python twin's `_callee_is_bound`: is the called name the
/// program's own, in the scope the call is written in? A called name
/// resolves like any read of it: to the enclosing function's own
/// variable first (scope_rebound: local throughout the function, also
/// where no slot is declared yet), then to a module-level binding (a
/// def, or a variable the module's code has bound by this statement),
/// and only then to a builtin. The builtin arms used to come first,
/// whatever the program had bound under the name: `def str(n) -> int`
/// and `str(7)` answered 7, `len = 5` and `len("abc")` answered 3, and
/// `def g(len): return len([1, 2])` answered the builtin's answer for
/// the parameter's.
fn callee_is_bound(name: &str) -> bool {
    if name == "fmt" {
        // never the program's: the front end lowers every f-string to a
        // call of that name (the Python twin's rule)
        return false;
    }
    if scope_rebound(name) { return true; }
    if is_comp_dead(name) { return false; }
    if is_fn_local(name) || is_program_function(name) { return true; }
    is_py(name)
        || STR_SLOTS.with(|t| t.borrow().iter().any(|f| f == name))
        || LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == name))
        || DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == name))
        || JSON_SLOTS.with(|t| t.borrow().iter().any(|f| f == name))
        || F_SLOTS.with(|t| t.borrow().iter().any(|f| f == name))
        || global_ty_of(name).is_some()
        || is_declared(name)
}

/// A def of the module under this (source) name - the user main,
/// whose calls are renamed to __silu_user_main, is tabled as `main`
fn is_program_function(name: &str) -> bool {
    let key = if name == "__silu_user_main" { "main" } else { name };
    FN_SIGS.with(|s| s.borrow().iter().any(|(k, _, _)| k == key))
}

/// A function's source-level name for a message (the Python twin's
/// `_source_name`): the entry point is the user's `main`, a method is
/// tabled as Class__method.
fn source_name(name: &str) -> String {
    if name == "__silu_user_main" { return "main".into(); }
    if let Some(i) = name.find("__") {
        if i + 2 < name.len() {
            return format!("{}.{}", &name[..i], &name[i + 2..]);
        }
    }
    name.to_string()
}

/// CPython's name for what a slot of the function being converted
/// holds; None when the slot is dynamic (it may hold a function)
fn local_type_name(name: &str) -> Option<&'static str> {
    if is_local_i(name) { return Some("int"); }
    if is_local_f(name) { return Some("float"); }
    if is_local_b(name) { return Some("bool"); }
    if is_local_buf(name) { return Some("object"); }
    if is_local_s(name) { return Some("str"); }
    if FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == name)) {
        return Some("list");
    }
    if FN_D.with(|t| t.borrow().iter().any(|k| k == name)) {
        return Some("dict");
    }
    if fn_ty_of(name).is_some() { return Some("object"); }
    None
}

/// CPython's name for what a module-level variable holds; None when it
/// is dynamic (it may hold a function)
fn module_value_type_name(name: &str) -> Option<&'static str> {
    if STR_SLOTS.with(|t| t.borrow().iter().any(|f| f == name)) {
        return Some("str");
    }
    if LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == name)) {
        return Some("list");
    }
    if DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == name)) {
        return Some("dict");
    }
    if is_py(name) { return None; }
    match declared_global_ty(name).as_deref() {
        Some("i64") => Some("int"),
        Some("double") => Some("float"),
        Some("i1") => Some("bool"),
        Some(_) => Some("object"),
        None => None,
    }
}

/// A call of a name the program binds (`callee_is_bound`) - the Python
/// twin's `_call_program_name`. Through the function. A variable is
/// never called as the builtin of its name: this converter lowers no
/// call through a value (the Python planes call the function-value
/// dispatch), so a dynamic one is refused here, by name; one whose kind
/// holds no function is refused in the Python planes' own words (the
/// error is a fact at compile time).
fn call_program_name(b: &mut FnB, e: &Val, name: &str,
                     slot_i: &dyn Fn(&str) -> String,
                     slot_f: &dyn Fn(&str) -> String, fslots: &[String]) -> Typed {
    let own = scope_rebound(name) || is_fn_local(name);
    if !own && is_program_function(name) {
        return user_call(b, e, slot_i, slot_f, fslots);
    }
    let not_the_builtin = if BUILTIN_ARITY.iter().any(|(n, _, _)| *n == name) {
        ", not the builtin"
    } else {
        ""
    };
    if own {
        let fname = CUR_FN.with(|f| source_name(&f.borrow()));
        match local_type_name(name) {
            Some(t) => bail(&format!(
                "'{}' object is not callable: '{}' is a variable of the \
                 function '{}'{}", t, name, fname, not_the_builtin)),
            None => bail(&format!(
                "'{}' is a variable of the function '{}' and is called: a \
                 call through a function's own variable is not lowered here",
                name, fname)),
        }
    }
    match module_value_type_name(name) {
        Some(t) => bail(&format!(
            "'{}' object is not callable: '{}' is a module variable{}",
            t, name, not_the_builtin)),
        None => bail(&format!(
            "'{}' is a module variable and is called: a call through a \
             value is not lowered here", name)),
    }
}

/// Is `e` a call of the name `name`? (the callee a bare name)
fn calls_name(e: &Val, name: &str) -> bool {
    e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == name
}

/// The Python twin's `_binds_name`: does the program bind `name`
/// anywhere - a def, a parameter, an assignment, an unpack, a loop
/// target or a match capture of it, in the module's own code or in any
/// function, whatever scope the reader is in? The conservative form of
/// "is this the builtin": what is proved of a builtin's call (a `for`
/// over `range(3)` runs three times) is not proved while the program
/// may hand that name out for something else.
fn binds_name(node: &Val, name: &str) -> bool {
    let items = node.items();
    if items.is_empty() { return false; }
    let head = node.head();
    if !head.is_empty() {
        if head == "func_def" && items.len() >= 3 {
            if items[1].str_of() == name
                || items[2].items().iter().any(|p| p.str_of() == name) {
                return true;
            }
        } else if (head == "assign" || head == "ann_assign")
            && items.len() >= 2 {
            if let Val::Str(t) = &items[1] {
                if t == name { return true; }
            }
        } else if matches!(head, "tuple_assign" | "tuple_unpack"
                           | "aug_assign" | "for") && items.len() >= 2 {
            let mut bound = Vec::new();
            bound_names(&items[1], &mut bound);
            if bound.iter().any(|b| b == name) { return true; }
        } else if head == "match_as" {
            let mut caps = Vec::new();
            pattern_captures(node, &mut caps);
            if caps.iter().any(|c| c == name) { return true; }
        } else if head == "match_star" && items.len() >= 2
            && items[1].str_of() == name {
            return true;
        }
    }
    items.iter().any(|c| binds_name(c, name))
}

thread_local! {
    // the loop-head builtins the program binds somewhere (_binds_name):
    // a `for` or a comprehension over that name is the program's call
    static BOUND_LOOP_NAMES: RefCell<Vec<String>> =
        const { RefCell::new(Vec::new()) };
}

/// A `for` head - or a comprehension's iterable - that is a call of
/// `range` or `enumerate`: both are lowered as the builtins here. A
/// program that binds such a name anywhere makes the head a call of
/// the program's, which this converter does not lower.
fn refuse_bound_loop_head(iter: &Val) {
    if !calls_name(iter, "range") && !calls_name(iter, "enumerate") { return; }
    let name = iter.get(1).get(1).str_of();
    if BOUND_LOOP_NAMES.with(|b| b.borrow().iter().any(|n| *n == name)) {
        bail(&format!(
            "'{}' is bound by the program: a for head over it is not \
             lowered here", name));
    }
}

fn eval_expr(b: &mut FnB, e: &Val, slot_i: &dyn Fn(&str) -> String,
             slot_f: &dyn Fn(&str) -> String,
             fslots: &[String]) -> Typed {
    // the callee's name is the program's own (callee_is_bound): no
    // builtin arm below answers it
    if e.head() == "call" && e.get(1).head() == "name"
        && callee_is_bound(&e.get(1).get(1).str_of()) {
        let name = e.get(1).get(1).str_of();
        return call_program_name(b, e, &name, slot_i, slot_f, fslots);
    }
    // json_* builtins over the tagged-union Json representation
    // (jsonparse_json). Mirrors the eval_mod dispatch so that expr_i64
    // (aug-assign rhs, subscript indices) also reaches these builtins.
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "strbuf" {
        // strbuf(): empty buffer; strbuf(x): fresh copy of x's content
        let arg = e.get(2).items();
        if arg.is_empty() {
            let gname = add_str("");
            let g = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr [1 x i8], [1 x i8]* @\"{}\", i32 0, i32 0",
                g, gname));
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call i8* @\"rawstr_new_copy\"(i8* %\"{}\", i64 0)",
                c, g));
            return Typed::Str(format!("%\"{}\"", c));
        }
        if arg.len() == 1 && arg[0].head() == "const" {
            // const operand: box through create_str, then a FRESH gep +
            // rawstr_new_copy (probe make evidence)
            if let Val::Str(lit) = &arg[0].items()[1] {
                let gname = add_str(lit);
                let blen = lit.len();
                let g = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                    g, blen + 1, blen + 1, gname));
                let cs = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"create_str\"(i8* %\"{}\", i32 {})",
                    cs, g, blen));
                let g2 = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                    g2, blen + 1, blen + 1, gname));
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawstr_new_copy\"(i8* %\"{}\", i64 {})",
                    c, g2, blen));
                return Typed::Str(format!("%\"{}\"", c));
            }
            bail("strbuf ctor const");
        }
        if arg.len() == 1 {
            // BUF-domain args (a buf local or a strbuf(...) call) take a
            // single rawstr_copy - py: src_tv[0] == BUF -> copy, no
            // unpack. Non-const args convert ONCE and unpack from the
            // converted value (the old dead kind-check re-conversion
            // double-executed side-effecting args - x2's second pop
            // turned a hit into a KeyError)
            let is_buf_arg = (arg[0].head() == "name"
                && is_local_buf(&arg[0].get(1).str_of()))
                || (arg[0].head() == "call"
                    && arg[0].get(1).head() == "name"
                    && arg[0].get(1).get(1).str_of() == "strbuf");
            let av = eval_mod(b, &arg[0], fslots);
            if is_buf_arg {
                match av {
                    Typed::Str(r) | Typed::Inst(r) => {
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", c, r));
                        return Typed::Str(format!("%\"{}\"", c));
                    }
                    _ => bail("strbuf ctor arg"),
                }
            }
            // unpack from the converted value: a pystr-domain arg
            // coerces first and its temp frees after the copy; a raw
            // buffer unpacks directly
            let (raw, temp) = match &av {
                Typed::Str(r) | Typed::Inst(r) => (r.clone(), None),
                Typed::PStr(r) | Typed::Pyo(r) => {
                    let t = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* {})",
                        t, r));
                    (format!("%\"{}\"", t), Some(format!("%\"{}\"", t)))
                }
                _ => bail("strbuf ctor arg"),
            };
            let st = b.nx();
            b.line(format!(
                "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*", st, raw));
            let lp = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 0",
                lp, st));
            let lv = b.nx();
            b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", lv, lp));
            let dp = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
                dp, st));
            let dv = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", dv, dp));
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call i8* @\"rawstr_new_copy\"(i8* %\"{}\", i64 %\"{}\")",
                c, dv, lv));
            if let Some(t) = &temp {
                b.silent();
                b.line(format!(
                    "  call void @\"rawstr_free\"(i8* {})", t));
            }
            return Typed::Str(format!("%\"{}\"", c));
        }
        bail("strbuf args");
    }
    if e.head() == "call" && e.get(1).head() == "name" {
        let fname = e.get(1).get(1).str_of();
        let jargs = e.get(2).items();
        if jargs.len() == 1 && matches!(fname.as_str(),
            "json_tag" | "json_int" | "json_str" | "json_list" | "json_dict" | "json_free") {
            let av = eval_expr(b, &jargs[0], slot_i, slot_f, fslots);
            let jv = match av {
                Typed::Inst(r) | Typed::Str(r) => r,
                Typed::I64(r) if is_json_subscript(&jargs[0]) => {
                    let pt = b.nx();
                    b.line(format!("  %\"{}\" = inttoptr i64 {} to i8*", pt, r));
                    format!("%\"{}\"", pt)
                }
                _ => bail("json arg"),
            };
            match fname.as_str() {
                "json_tag" => {
                    let t = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i32 @\"tagged_tag\"(i8* {})", t, jv));
                    let sx = b.nx();
                    b.line(format!(
                        "  %\"{}\" = sext i32 %\"{}\" to i64", sx, t));
                    return Typed::I64(format!("%\"{}\"", sx));
                }
                "json_int" => {
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i64 @\"json_unwrap_int\"(i8* {})", c, jv));
                    return Typed::I64(format!("%\"{}\"", c));
                }
                "json_str" => {
                    let bw = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"json_unwrap_str\"(i8* {})", bw, jv));
                    let cp = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* %\"{}\")", cp, bw));
                    return Typed::Str(format!("%\"{}\"", cp));
                }
                "json_list" | "json_dict" => {
                    let f = if fname == "json_list" { "json_unwrap_list" }
                            else { "json_unwrap_dict" };
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"{}\"(i8* {})", c, f, jv));
                    return Typed::Inst(format!("%\"{}\"", c));
                }
                "json_free" => {
                    b.silent();
                    b.line(format!(
                        "  call void @\"tagged_free\"(i8* {}, i32 4, i32 5, i32 6)", jv));
                    return Typed::I64("0".into());
                }
                _ => {}
            }
        }
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "chr" {
        let ia = e.get(2).items();
        if ia.len() != 1 { bail("chr arity"); }
        let av = eval_expr(b, &ia[0], slot_i, slot_f, fslots);
        let Typed::I64(cp) = av else { bail("chr arg type") };
        let c = b.nx();
        b.line(format!("  %\"{}\" = call i8* @\"rawstr_chr\"(i64 {})", c, cp));
        return Typed::Str(format!("%\"{}\"", c));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "isinstance" {
        return eval_isinstance(b, e, slot_i, slot_f, fslots);
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "ord" {
        let ia = e.get(2).items();
        if ia.len() != 1 { bail("ord arity"); }
        if ia[0].head() == "subscript" && is_str_expr(&ia[0]) {
            PENDING_PAIR.with(|p| *p.borrow_mut() = Some(String::new()));
            COMPARE_VIEW.with(|c| *c.borrow_mut() = true);
            let _ = eval_expr(b, &ia[0], slot_i, slot_f, fslots);
            COMPARE_VIEW.with(|c| *c.borrow_mut() = false);
            let pair = PENDING_PAIR.with(|p| p.borrow_mut().take())
                .unwrap_or_else(|| bail("ord char view"));
            if !pair.is_empty() {
                let data = b.nx();
                b.line(format!(
                    "  %\"{}\" = extractvalue {{i8*, i64}} {}, 0", data, pair));
                let seq = b.nx();
                b.line(format!(
                    "  %\"{}\" = extractvalue {{i8*, i64}} {}, 1", seq, pair));
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i64 @\"view_ord\"(i8* %\"{}\", i64 %\"{}\")",
                    c, data, seq));
                return Typed::I64(format!("%\"{}\"", c));
            }
        }
        let av = eval_expr(b, &ia[0], slot_i, slot_f, fslots);
        let owned = matches!(av, Typed::PStr(_) | Typed::Pyo(_));
        let r = to_raw(b, av);
        let c = b.nx();
        b.line(format!("  %\"{}\" = call i64 @\"rawstr_ord\"(i8* {})", c, r));
        if owned {
            b.silent();
            b.line(format!("  call void @\"rawstr_free\"(i8* {})", r));
        }
        return Typed::I64(format!("%\"{}\"", c));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "read_stdin" {
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_read_stdin\"()", c));
        let rr = b.nx();
        b.line(format!(
            "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* %\"{}\")",
            rr, c));
        return Typed::Str(format!("%\"{}\"", rr));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "input" {
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_input\"()", c));
        let rr = b.nx();
        b.line(format!(
            "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* %\"{}\")",
            rr, c));
        return Typed::Str(format!("%\"{}\"", rr));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "file_exists" {
        let ia = e.get(2).items();
        if ia.len() != 1 { bail("file_exists arity"); }
        let av = eval_expr(b, &ia[0], slot_i, slot_f, fslots);
        let owned = matches!(av, Typed::PStr(_) | Typed::Pyo(_));
        let raw = to_raw(b, av);
        let bc = b.nx();
        b.line(format!(
            "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*", bc, raw));
        let gd = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
            gd, bc));
        let data = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", data, gd));
        let gl = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 0",
            gl, bc));
        let len = b.nx();
        b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", len, gl));
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call i1 @\"silu_path_exists\"(i8* %\"{}\", i64 %\"{}\")",
            c, data, len));
        if owned {
            b.silent();
            b.line(format!("  call void @\"rawstr_free\"(i8* {})", raw));
        }
        return Typed::Bool(format!("%\"{}\"", c));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "read_file" {
        let ia = e.get(2).items();
        if ia.len() != 1 { bail("read_file arity"); }
        let av = eval_expr(b, &ia[0], slot_i, slot_f, fslots);
        let owned = matches!(av, Typed::PStr(_) | Typed::Pyo(_));
        let raw = to_raw(b, av);
        let bc = b.nx();
        b.line(format!(
            "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*", bc, raw));
        let gl = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 0",
            gl, bc));
        let len = b.nx();
        b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", len, gl));
        let gd = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
            gd, bc));
        let data = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", data, gd));
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_read_file\"(i8* %\"{}\", i64 %\"{}\")",
            c, data, len));
        if owned {
            b.silent();
            b.line(format!("  call void @\"rawstr_free\"(i8* {})", raw));
        }
        return Typed::Pyo(format!("%\"{}\"", c));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "int" {
        let ia = e.get(2).items();
        if ia.len() != 1 && ia.len() != 2 { bail("int arity"); }
        refuse_none_operand(&ia[0], "int()");
        refuse_instance_operand(&ia[0], "int()");
        let v = eval_expr(b, &ia[0], slot_i, slot_f, fslots);
        if ia.len() == 1 {
            match v {
                Typed::I64(r) => return Typed::I64(r),
                Typed::Bool(r) => {
                    let c = b.nx();
                    b.line(format!("  %\"{}\" = zext i1 {} to i64", c, r));
                    return Typed::I64(format!("%\"{}\"", c));
                }
                Typed::F64(r) => {
                    let c = b.nx();
                    b.line(format!("  %\"{}\" = fptosi double {} to i64", c, r));
                    b.float_to_int_checks(&r);
                    return Typed::I64(format!("%\"{}\"", c));
                }
                _ => {}
            }
        }
        // Python's grammar through rawstr_parse_int (strtol stopped at
        // '_', knew no 0b/0o prefix and accepted trailing garbage)
        let base = if ia.len() == 2 {
            let bv = eval_expr(b, &ia[1], slot_i, slot_f, fslots);
            let Typed::I64(r) = bv else { bail("int base type") };
            r
        } else { "10".into() };
        // the arguments go left to right: the base is evaluated before
        // the first argument's pystr is unboxed
        let (raw, owned) = match v {
            Typed::Str(r) | Typed::Inst(r) => (r, false),
            Typed::PStr(rp) => {
                // a fresh rawstr, released as soon as the parser is done
                // with it (the typed planes' temp)
                let rr = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* {})", rr, rp));
                (format!("%\"{}\"", rr), true)
            }
            // a dynamic box may hold a number at run time: the typed
            // planes dispatch on its tag (_convert_obj_number), which
            // this converter does not mirror - refuse instead of
            // reading a number box as a string
            Typed::Pyo(_) => bail("int() of a dynamic value"),
            other => (to_raw(b, other), false),
        };
        let oname = entry_alloca(b, "ival", "int");
        b.silent();
        b.line(format!("  store i64 0, i64* %\"{}\"", oname));
        let status = b.nx();
        b.line(format!(
            "  %\"{}\" = call i32 @\"rawstr_parse_int\"(i8* {}, i64 {}, i64* %\"{}\")",
            status, raw, base, oname));
        // the parser's three refusals, in its order
        for (code, how, msg) in [
            (2, "eq", "ValueError: int() base must be >= 2 and <= 36, or 0"),
            (3, "eq", "OverflowError: int() out of i64 range"),
            (0, "ne", "ValueError: invalid literal for int()")] {
            let cnd = b.nx();
            b.line(format!(
                "  %\"{}\" = icmp {} i32 %\"{}\", {}", cnd, how, status, code));
            b.silent();
            let suffix = b.panic_suffix();
            b.line(format!(
                "  br i1 %\"{}\", label %\"panic_bad{}\", label %\"panic_ok{}\"",
                cnd, suffix.clone(), suffix));
            let bad = b.add_block(&format!("panic_bad{}", suffix));
            b.emit_panic_body(bad, msg);
            let ok = b.add_block(&format!("panic_ok{}", suffix));
            b.pos(ok);
        }
        if owned {
            b.silent();
            b.line(format!("  call void @\"rawstr_free\"(i8* {})", raw));
        }
        let parsed = b.nx();
        b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", parsed, oname));
        return Typed::I64(format!("%\"{}\"", parsed));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "float" {
        // float(str): Python's literal grammar through rawstr_parse_float
        // (strtod on the validated text, inside the runtime)
        let ia = e.get(2).items();
        if ia.len() != 1 { bail("float arity"); }
        refuse_none_operand(&ia[0], "float()");
        refuse_instance_operand(&ia[0], "float()");
        let v = eval_expr(b, &ia[0], slot_i, slot_f, fslots);
        let (r, owned) = match v {
            Typed::Str(r) | Typed::Inst(r) => (r, false),
            Typed::PStr(rp) => {
                // a fresh rawstr, released once the parser has read it
                let rr = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* {})", rr, rp));
                (format!("%\"{}\"", rr), true)
            }
            _ => bail("float arg type"),
        };
        let fname = entry_alloca(b, "fval", "float");
        b.silent();
        b.line(format!("  store double              0x0, double* %\"{}\"", fname));
        let status = b.nx();
        b.line(format!(
            "  %\"{}\" = call i32 @\"rawstr_parse_float\"(i8* {}, double* %\"{}\")",
            status, r, fname));
        let cnd = b.nx();
        b.line(format!(
            "  %\"{}\" = icmp ne i32 %\"{}\", 0", cnd, status));
        b.silent();
        let suffix = b.panic_suffix();
        b.line(format!(
            "  br i1 %\"{}\", label %\"panic_bad{}\", label %\"panic_ok{}\"",
            cnd, suffix.clone(), suffix));
        let bad = b.add_block(&format!("panic_bad{}", suffix));
        b.emit_panic_body(bad,
            "ValueError: invalid literal for float()");
        let ok = b.add_block(&format!("panic_ok{}", suffix));
        b.pos(ok);
        if owned {
            b.silent();
            b.line(format!("  call void @\"rawstr_free\"(i8* {})", r));
        }
        let sd = b.nx();
        b.line(format!("  %\"{}\" = load double, double* %\"{}\"", sd, fname));
        return Typed::F64(format!("%\"{}\"", sd));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "repr" {
        // repr(x) in expression position: pyobj_repr_value (the
        // quoted string), same runtime as the typed planes
        let ra = e.get(2).items();
        if ra.len() != 1 { bail("repr arity"); }
        let v = eval_expr(b, &ra[0], slot_i, slot_f, fslots);
        let obj = to_pyobj(b, v);
        let rv = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_repr_value\"({{i32, i8*}}* {})",
            rv, obj));
        return Typed::PStr(format!("%\"{}\"", rv));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "str" {
        // str(int) in expression position: create_int + conv
        let ia = e.get(2).items();
        if ia.is_empty() {
            // str() is the empty string box (the Python plane's shape)
            return Typed::PStr(empty_pystr(b));
        }
        if ia.len() != 1 { bail("str arity"); }
        refuse_instance_operand(&ia[0], "str()");
        let v = eval_expr(b, &ia[0], slot_i, slot_f, fslots);
        let obj = to_pyobj(b, v);
        let cv = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_str_conv\"({{i32, i8*}}* {})",
            cv, obj));
        return Typed::PStr(format!("%\"{}\"", cv));
    }
    if e.head() == "const" && matches!(e.get(1), Val::Str(_)) {
        // str constant in expression position -> pystr create_str chain
        let text = e.get(1).str_of();
        let gname = add_str(&text);
        let blen = text.len();
        let g = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
            g, blen + 1, blen + 1, gname));
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"create_str\"(i8* %\"{}\", i32 {})",
            c, g, blen));
        return Typed::PStr(format!("%\"{}\"", c));
    }
    match e.head() {
        "const" => match &e.items()[1] {
            Val::Int(v) => Typed::I64(v.to_string()),
            Val::Float(v) => Typed::F64(double_bits(*v)),
            Val::Null => Typed::Inst("null".into()),
            Val::Bool(v) => Typed::Bool(if *v { "true".into() } else { "false".into() }),
            _ => bail("const type"),
        },
        "name" => {
            let n = e.get(1).str_of();
            check_unassigned_read(&n);
            // a function-local name is answered by the local registries
            // only: the module registries below are skipped for it
            let local = has_fn_slot(&n);
            let l = b.nx();
            let _ = (slot_i, slot_f);
            if is_local_s(&n) || is_local_buf(&n) {
                b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", l, n));
                return Typed::Str(format!("%\"{}\"", l));
            }
            if FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == &n)) {
                b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", l, n));
                return Typed::Inst(format!("%\"{}\"", l));
            }
            if FN_D.with(|t| t.borrow().iter().any(|k| k == &n)) {
                b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", l, n));
                return Typed::Inst(format!("%\"{}\"", l));
            }
            if FN_PY.with(|t| t.borrow().iter().any(|x| x == &n)) {
                b.line(format!(
                    "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** %\"{}\"",
                    l, n));
                return Typed::Pyo(format!("%\"{}\"", l));
            }
            if FN_JSON.with(|t| t.borrow().iter().any(|x| x == &n)) {
                return load_fn_json(b, &l, &n);
            }
            if !local && JSON_SLOTS.with(|t| t.borrow().iter().any(|x| x == &n)) {
                b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", l, n));
                return Typed::Inst(format!("%\"{}\"", l));
            }
            if fn_ty_of(&n).is_some() {
                if n == "self" || inst_stor(&n).is_none() {
                    b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"",
                        l, n));
                    return Typed::Inst(format!("%\"{}\"", l));
                }
                match inst_stor(&n).as_deref() {
                    Some("i8*") => {
                        b.line(format!(
                            "  %\"{}\" = load i8*, i8** %\"{}\"", l, n));
                        return Typed::Inst(format!("%\"{}\"", l));
                    }
                    _ => {
                        b.line(format!(
                            "  %\"{}\" = load i64, i64* %\"{}\"", l, n));
                        return Typed::I64(format!("%\"{}\"", l));
                    }
                }
            }
            if is_local_f(&n) || (!local && fslots.iter().any(|f| f == &n)) {
                b.line(format!("  %\"{}\" = load double, double* {}",
                    l, if is_local_f(&n) { format!("%\"{}\"", n) }
                       else { format!("@\"{}\"", n) }));
                return Typed::F64(format!("%\"{}\"", l));
            }
            if is_local_b(&n) {
                b.line(format!("  %\"{}\" = load i1, i1* %\"{}\"", l, n));
                return Typed::Bool(format!("%\"{}\"", l));
            }
            if is_local_i(&n) {
                b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", l, n));
                return Typed::I64(format!("%\"{}\"", l));
            }
            if !local && STR_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n)) {
                b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", l, n));
                return Typed::Str(format!("%\"{}\"", l));
            }
            if !local && PY_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n)) {
                b.line(format!(
                    "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** @\"{}\"",
                    l, n));
                return Typed::Pyo(format!("%\"{}\"", l));
            }
            if !local
                && (LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n))
                || DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n))
                || global_ty_of(&n).is_some()) {
                // container/instance globals: the slot is an i8* - the
                // old i64 fallback load was a wrong-type read (g3/g2
                // probe evidence)
                b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", l, n));
                return Typed::Inst(format!("%\"{}\"", l));
            }
            if !is_declared(&n) {
                bail(&format!("unknown name: {}", n));
            }
            b.line(format!("  %\"{}\" = load i64, i64* @\"{}\"", l, n));
            Typed::I64(format!("%\"{}\"", l))
        }
        "-" if e.items().len() == 2 => {
            // unary minus: constants fold in the constant domain
            if e.get(1).head() == "const" {
                match &e.get(1).items()[1] {
                    Val::Float(v) =>
                        return Typed::F64(double_bits(-*v)),
                    Val::Int(v) => return Typed::I64((-v).to_string()),
                    _ => bail("unary minus const"),
                }
            }
            // names/exprs: multiply by -1.0 (fmul, not fneg)
            let v = eval_expr(b, &e.get(1), slot_i, slot_f, fslots);
            match v {
                Typed::F64(r) => {
                    let m = b.nx();
                    b.line(format!(
                        "  %\"{}\" = fmul double {}, 0xbff0000000000000",
                        m, r));
                    Typed::F64(format!("%\"{}\"", m))
                }
                Typed::I64(_) => bail("unary minus int"),
                Typed::Str(_) | Typed::PStr(_) | Typed::Pyo(_) =>
                    bail("unary minus non-num"),
                Typed::Inst(_) => bail("unary minus inst"),
                Typed::Bool(_) => bail("unary minus bool"),
            }
        }
        "list_comp" => eval_list_comp(b, e, slot_i, slot_f, fslots),
        "if_expr" => {
            let cond = emit_cond(b, &e.get(1));
            let then_lbl = b.uniq_label("iexpr_then");
            let then_b = b.add_block(&then_lbl);
            let else_lbl = b.uniq_label("iexpr_else");
            let else_b = b.add_block(&else_lbl);
            let merge_lbl = b.uniq_label("iexpr_merge");
            let merge_b = b.add_block(&merge_lbl);
            b.silent();
            b.line(format!(
                "  br i1 {}, label %\"{}\", label %\"{}\"", cond, then_lbl, else_lbl));
            b.pos(then_b);
            let tv = eval_expr(b, &e.get(2), slot_i, slot_f, fslots);
            let then_pred = b.cur;
            b.pos(else_b);
            let ev = eval_expr(b, &e.get(3), slot_i, slot_f, fslots);
            let else_pred = b.cur;
            let slot = b.uniq_label("iexpr_val");
            b.reg_names.push(slot.clone());
            if !IN_FN.with(|v| *v.borrow()) { bail("main if_expr"); }
            FN_ALLOCAS.with(|f| f.borrow_mut().push((slot.clone(), "pyobj".into())));
            let ts_lbl = b.uniq_label("iexpr_then_s");
            let ts_b = b.add_block(&ts_lbl);
            b.pos(then_pred);
            b.silent();
            b.line(format!("  br label %\"{}\"", ts_lbl));
            b.pos(ts_b);
            let tr = to_pyobj(b, tv);
            b.silent();
            b.line(format!(
                "  store {{i32, i8*}}* {}, {{i32, i8*}}** %\"{}\"", tr, slot));
            b.silent();
            b.line(format!("  br label %\"{}\"", merge_lbl));
            let es_lbl = b.uniq_label("iexpr_else_s");
            let es_b = b.add_block(&es_lbl);
            b.pos(else_pred);
            b.silent();
            b.line(format!("  br label %\"{}\"", es_lbl));
            b.pos(es_b);
            let er = to_pyobj(b, ev);
            b.silent();
            b.line(format!(
                "  store {{i32, i8*}}* {}, {{i32, i8*}}** %\"{}\"", er, slot));
            b.silent();
            b.line(format!("  br label %\"{}\"", merge_lbl));
            b.pos(merge_b);
            let ld = b.nx();
            b.line(format!(
                "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** %\"{}\"", ld, slot));
            Typed::Pyo(format!("%\"{}\"", ld))
        }
        "list" | "tuple" => {
            if e.head() == "list" && raw_str_list_expr(e) {
                return Typed::Inst(emit_raw_str_list_via_pylist(b, e));
            }
            // tuples are their own tag-9 box (list struct, tuple
            // semantics): the runtime reads the tag for print/repr/==,
            // so create_tuple is what keeps print((1, 2)) as (1, 2)
            let is_tuple = e.head() == "tuple";
            let ctor = if is_tuple { "create_tuple" } else { "create_list" };
            // a tuple is filled through the builders' primitive:
            // list_append is the `.append()` METHOD (the py twin's
            // method map), whose receiver gate admits lists only
            let push = if is_tuple { "pyobj_push" } else { "list_append" };
            let c = b.nx();
            b.line(format!("  %\"{}\" = call {{i32, i8*}}* @\"{}\"()", c, ctor));
            for el in e.get(1).items() {
                let ev = eval_expr(b, &el, slot_i, slot_f, fslots);
                let ev = to_pyobj_expr(b, &el, ev);
                let ap = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"{}\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {})",
                    ap, push, c, ev));
            }
            Typed::Pyo(format!("%\"{}\"", c))
        }
        "dict" if e.get(1).items().is_empty() => {
            let c = b.nx();
            b.line(format!("  %\"{}\" = call i8* @\"rawdict_new\"()", c));
            Typed::Inst(format!("%\"{}\"", c))
        }
        "and" | "or" => {
            if !IN_FN.with(|v| *v.borrow())
                || FN_RET.with(|r| r.borrow().as_str() == "pyobj"
                    || r.borrow().as_str() == "none") {
                Typed::Pyo(emit_sc_value(b, e))
            } else {
                Typed::Bool(emit_sc(b, e, false))
            }
        }
        "not" => Typed::Bool(eval_i1(b, e)),
        "dict" => {
            let c = b.nx();
            b.line(format!("  %\"{}\" = call {{i32, i8*}}* @\"create_dict\"()", c));
            for pair in e.get(1).items() {
                // an instance key/value was boxed as a string of its block
                refuse_instance_operand(&pair.get(0), "dict literal key");
                refuse_instance_operand(&pair.get(1), "dict literal value");
                let kv = eval_expr(b, &pair.get(0), slot_i, slot_f, fslots);
                let key = to_pyobj(b, kv);
                let vv = eval_expr(b, &pair.get(1), slot_i, slot_f, fslots);
                let val = to_pyobj(b, vv);
                b.silent();
                b.line(format!(
                    "  call void @\"dict_set\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {}, {{i32, i8*}}* {})",
                    c, key, val));
            }
            Typed::Pyo(format!("%\"{}\"", c))
        }
                "call" if e.get(1).head() == "attribute"
            && e.get(1).get(1).head() == "name"
            && is_local_buf(&e.get(1).get(1).get(1).str_of())
            && e.get(1).get(2).str_of() == "to_str" => {
            // b.to_str() in EXPRESSION context (if-guard, call arg):
            // load + rawstr_copy snapshot - same shape the statement
            // layer's arm emits (probe: lit.to_str() != "" -> .19 load,
            // .20 copy, no silence)
            let bn = e.get(1).get(1).get(1).str_of();
            let l = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", l, bn));
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* %\"{}\")", c, l));
            Typed::Str(format!("%\"{}\"", c))
        }
                "==" | "!=" | "<" | "<=" | ">" | ">="
            if e.get(1).head() == "name"
                && is_local_buf(&e.get(1).get(1).str_of())
                && e.get(2).head() == "const"
                && matches!(e.get(2).get(1), Val::Str(_)) => {
            // b == "lit": snapshot compare - buffer load FIRST, then
            // the const create_str, then pyobj_eq (probe order .124-)
            let bn = e.get(1).get(1).str_of();
            let lit = e.get(2).get(1).str_of();
            let blen = lit.len();
            let l = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", l, bn));
            let gname = add_str(&lit);
            let g = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                g, blen + 1, blen + 1, gname));
            let cs = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"create_str\"(i8* %\"{}\", i32 {})",
                cs, g, blen));
            let ps = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"rawstr_to_pystr\"(i8* %\"{}\")",
                ps, l));
            let r = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_eq\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* %\"{}\")",
                r, ps, cs));
            Typed::Pyo(format!("%\"{}\"", r))
        }
"==" | "!=" | "<" | "<=" | ">" | ">=" => {
            Typed::Bool(eval_i1(b, e))
        }
        "**" => {
            let lt = eval_expr(b, &e.get(1), slot_i, slot_f, fslots);
            let l = to_f64(b, lt);
            match &e.get(2).items()[1] {
                Val::Float(v) if *v == 0.5 => {
                    let is_neg = b.nx();
                    b.line(format!(
                        "  %\"{}\" = fcmp olt double {}, {}",
                        is_neg, l, double_bits(0.0)));
                    let pos_lbl = b.uniq_label("sqrt_pos");
                    let neg_lbl = b.uniq_label("sqrt_neg");
                    let end_lbl = b.uniq_label("sqrt_end");
                    b.silent();
                    b.line(format!(
                        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
                        is_neg, neg_lbl, pos_lbl));
                    let pb = b.add_block(&pos_lbl);
                    b.pos(pb);
                    let pres = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call double @\"llvm.sqrt.f64\"(double {})",
                        pres, l));
                    b.silent();
                    b.line(format!("  br label %\"{}\"", end_lbl));
                    let nb = b.add_block(&neg_lbl);
                    b.pos(nb);
                    let nres = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call double @\"float_pow_checked\"(double {}, double {})",
                        nres, l, double_bits(0.5)));
                    b.silent();
                    b.line(format!("  br label %\"{}\"", end_lbl));
                    let eb = b.add_block(&end_lbl);
                    b.pos(eb);
                    let phi = b.nx();
                    b.line(format!(
                        "  %\"{}\" = phi  double [%\"{}\", %\"{}\"], [%\"{}\", %\"{}\"]",
                        phi, pres, pos_lbl, nres, neg_lbl));
                    Typed::F64(format!("%\"{}\"", phi))
                }
                _ => bail("pow exponent"),
            }
        }
        "attribute" if e.get(1).head() != "name"
            && expr_class(&e.get(1)).is_some() => {
            let cls = expr_class(&e.get(1)).unwrap();
            let fields = class_fields(&cls)
                .unwrap_or_else(|| bail("call attr fields"));
            let fld = e.get(2).str_of();
            let (off, fty) = fields.iter().position(|(f, _)| f == &fld)
                .map(|i| ((i * 8) as i64, fields[i].1.clone()))
                .unwrap_or_else(|| bail("call attr field"));
            let bv = eval_expr(b, &e.get(1), slot_i, slot_f, fslots);
            let base = match bv {
                Typed::Inst(r) => r,
                Typed::I64(r) => {
                    let pt = b.nx();
                    b.line(format!("  %\"{}\" = inttoptr i64 {} to i8*", pt, r));
                    format!("%\"{}\"", pt)
                }
                _ => bail("call attr base"),
            };
            let gp = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr i8, i8* {}, i64 {}", gp, base, off));
            if is_enum(&fty) || fty == "int" {
                let bc = b.nx();
                b.line(format!("  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc, gp));
                let ld = b.nx();
                b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", ld, bc));
                Typed::I64(format!("%\"{}\"", ld))
            } else if fty == "bool" {
                let bc = b.nx();
                b.line(format!("  %\"{}\" = bitcast i8* %\"{}\" to i1*", bc, gp));
                let ld = b.nx();
                b.line(format!("  %\"{}\" = load i1, i1* %\"{}\"", ld, bc));
                Typed::Bool(format!("%\"{}\"", ld))
            } else if fty == "float" {
                let bc = b.nx();
                b.line(format!("  %\"{}\" = bitcast i8* %\"{}\" to double*", bc, gp));
                let ld = b.nx();
                b.line(format!("  %\"{}\" = load double, double* %\"{}\"", ld, bc));
                Typed::F64(format!("%\"{}\"", ld))
            } else {
                let bc = b.nx();
                b.line(format!("  %\"{}\" = bitcast i8* %\"{}\" to i8**", bc, gp));
                let ld = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", ld, bc));
                if fty == "str" {
                    let cp = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* %\"{}\")", cp, ld));
                    Typed::Str(format!("%\"{}\"", cp))
                } else if is_obj_annotation(&fty) {
                    let pd = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** %\"{}\"", pd, ld));
                    Typed::Pyo(format!("%\"{}\"", pd))
                } else {
                    Typed::Inst(format!("%\"{}\"", ld))
                }
            }
        }
        "attribute" if e.get(1).head() == "name" => {
            // enum value Tok.NUM or instance field self.toks / node.kind
            let base = e.get(1).get(1).str_of();
            let fld = e.get(2).str_of();
            let cls_m = fn_ty_of(&base).or_else(|| global_ty_of(&base));
            if let Some(cls) = cls_m {
                let fields = class_fields(&cls)
                    .unwrap_or_else(|| bail("class fields"));
                let (off, fty) = fields.iter().position(|(f, _)| f == &fld)
                    .map(|i| ((i * 8) as i64, fields[i].1.clone()))
                    .unwrap_or_else(|| bail("field"));
                // self/instance params: i8* pair; locals by storage
                let slot = if fn_ty_of(&base).is_some() {
                    format!("%\"{}\"", base)
                } else { format!("@\"{}\"", base) };
                let lv = if base == "self" || inst_stor(&base).is_none()
                    || inst_stor(&base).as_deref() == Some("i8*") {
                    let l = b.nx();
                    b.line(format!("  %\"{}\" = load i8*, i8** {}",
                        l, slot));
                    format!("%\"{}\"", l)
                } else {
                    let l = b.nx();
                    b.line(format!("  %\"{}\" = load i64, i64* {}",
                        l, slot));
                    let pt = b.nx();
                    b.line(format!(
                        "  %\"{}\" = inttoptr i64 %\"{}\" to i8*",
                        pt, l));
                    format!("%\"{}\"", pt)
                };
                let gp = b.nx();
                b.line(format!("  %\"{}\" = getelementptr i8, i8* {}, i64 {}",
                    gp, lv, off));
                match fty.as_str() {
                    t if is_enum(t) || t == "int" => {
                        let bc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc, gp));
                        let ld = b.nx();
                        b.line(format!(
                            "  %\"{}\" = load i64, i64* %\"{}\"", ld, bc));
                        Typed::I64(format!("%\"{}\"", ld))
                    }
                    "bool" => {
                        let bc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast i8* %\"{}\" to i1*", bc, gp));
                        let ld = b.nx();
                        b.line(format!(
                            "  %\"{}\" = load i1, i1* %\"{}\"", ld, bc));
                        Typed::Bool(format!("%\"{}\"", ld))
                    }
                    "float" => {
                        let bc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast i8* %\"{}\" to double*", bc, gp));
                        let ld = b.nx();
                        b.line(format!(
                            "  %\"{}\" = load double, double* %\"{}\"", ld, bc));
                        Typed::F64(format!("%\"{}\"", ld))
                    }
                    "int" => {
                        let bc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc, gp));
                        let ld = b.nx();
                        b.line(format!(
                            "  %\"{}\" = load i64, i64* %\"{}\"", ld, bc));
                        Typed::I64(format!("%\"{}\"", ld))
                    }
                    _ => { // str / instance fields load as i8*
                        let bc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast i8* %\"{}\" to {}", bc, gp,
                            if is_obj_annotation(&fty) { "{i32, i8*}**" } else { "i8**" }));
                        if is_obj_annotation(&fty) {
                            let ld = b.nx();
                            b.line(format!(
                                "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** %\"{}\"", ld, bc));
                            Typed::Pyo(format!("%\"{}\"", ld))
                        } else {
                            let ld = b.nx();
                            b.line(format!(
                                "  %\"{}\" = load i8*, i8** %\"{}\"", ld, bc));
                            if fty == "str" {
                                let cp = b.nx();
                                b.line(format!(
                                    "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* %\"{}\")", cp, ld));
                                Typed::Str(format!("%\"{}\"", cp))
                            } else {
                                Typed::Inst(format!("%\"{}\"", ld))
                            }
                        }
                    }
                }
            } else if is_enum(&base) {
                let k = enum_val(&base, &fld)
                    .unwrap_or_else(|| bail("enum variant"));
                Typed::I64(k.to_string())
            } else { bail(&format!("attribute base {} in {}: {:?}", base,
                CUR_FN.with(|f| f.borrow().clone()), e)) }
        }
        "subscript" if e.get(1).head() == "name"
            && is_local_buf(&e.get(1).get(1).str_of()) => {
            // b[i] snapshot view: box the buffer content, dynamic
            // subscript (probe shape: load -> rawstr_to_pystr ->
            // create_int -> pyobj_subscript)
            let bn = e.get(1).get(1).str_of();
            let l = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", l, bn));
            let ps = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"rawstr_to_pystr\"(i8* %\"{}\")",
                ps, l));
            let idx = e.get(2);
            check_seq_key_ast(&idx, "strbuf");
            let iv = if idx.head() == "const"
                && matches!(idx.get(1), Val::Int(_)) {
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 {})",
                    c, idx.get(1).int_of()));
                format!("%\"{}\"", c)
            } else {
                let v = eval_expr(b, &idx, slot_i, slot_f, fslots);
                check_seq_key_typed(&v, "strbuf");
                to_pyobj(b, v)
            };
            let r = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_subscript\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {})",
                r, ps, iv));
            Typed::Pyo(format!("%\"{}\"", r))
        }
        "subscript" if e.get(1).head() == "attribute" => {
            // self.toks[i]: field-resolved list read
            let base = e.get(1);
            let bn = base.get(1).get(1).str_of();
            let cls = fn_ty_of(&bn).or_else(|| global_ty_of(&bn))
                .unwrap_or_else(|| bail("attr subscript base"));
            let fields = class_fields(&cls)
                .unwrap_or_else(|| bail("class fields"));
            let fld = base.get(2).str_of();
            let fty = fields.iter().find(|(f, _)| f == &fld)
                .map(|(_, t)| t.clone())
                .unwrap_or_else(|| bail("field"));
            if fty == "str" {
                // self.src[...]: str field read. A slice index yields
                // rawstr_slice (field load + dead len + start + end);
                // a plain index yields the cv char machinery
                // (ir_interp Json__ws / Json__string evidence)
                let lv = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", lv, bn));
                let gp = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 {}", gp, lv, off_of(&fields, &fld)));
                let bc = b.nx();
                b.line(format!("  %\"{}\" = bitcast i8* %\"{}\" to i8**", bc, gp));
                let sp = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", sp, bc));
                let idxe = &e.get(2);
                if idxe.head() == "slice" {
                    if !slice_step_is_one(idxe) {
                        // a stepped field slice (self.src[1:4:2]): the
                        // field is boxed and sliced through
                        // pyobj_str_slice, as the reference's stepped
                        // path does. The step used to be ignored:
                        // self.src[1:4:2] answered self.src[1:4]
                        let sitems = idxe.items();
                        let ps = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call {{i32, i8*}}* @\"rawstr_to_pystr\"(i8* %\"{}\")",
                            ps, sp));
                        let sv = eval_expr(b, &idxe.get(1), slot_i, slot_f, fslots);
                        let Typed::I64(sr) = sv else { bail("field slice start") };
                        let ev = eval_expr(b, &idxe.get(2), slot_i, slot_f, fslots);
                        let Typed::I64(er) = ev else { bail("field slice end") };
                        let tr = slice_step_value(b, &sitems[3], slot_i, slot_f, fslots);
                        let pv = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_str_slice\"({{i32, i8*}}* %\"{}\", i64 {}, i64 {}, i64 {}, i1 true, i1 true)",
                            pv, ps, sr, er, tr));
                        // the box, as the reference's typed-str stepped
                        // path answers it (an OBJ value: a `-> str`
                        // return converts it with pystr_to_rawstr)
                        return Typed::Pyo(format!("%\"{}\"", pv));
                    }
                    // dead len read (str header field3), then start/end
                    let sc2 = b.nx();
                    b.line(format!(
                        "  %\"{}\" = bitcast i8* %\"{}\" to {{i64, i64, i8*, i64}}*", sc2, sp));
                    let g3 = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 3",
                        g3, sc2));
                    let dl = b.nx();
                    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", dl, g3));
                    let sv = eval_expr(b, &idxe.get(1), slot_i, slot_f, fslots);
                    let Typed::I64(sr) = sv else { bail("field slice start") };
                    let ev = eval_expr(b, &idxe.get(2), slot_i, slot_f, fslots);
                    let Typed::I64(er) = ev else { bail("field slice end") };
                    let sl = b.nx();
                    CONCAT_TEMPS.with(|t| t.borrow_mut().push(format!("%\"{}\"", sl)));
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"rawstr_slice\"(i8* %\"{}\", i64 {}, i64 {})",
                        sl, sp, sr, er));
                    return Typed::Str(format!("%\"{}\"", sl));
                }
                let kv = eval_expr(b, idxe, slot_i, slot_f, fslots);
                let Typed::I64(k) = kv else { bail("str field idx") };
                let r = b.str_char_at(&format!("%\"{}\"", sp), &k);
                if COMPARE_VIEW.with(|c| *c.borrow()) {
                    return Typed::Str(r);
                }
                let ps = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"rawstr_to_pystr\"(i8* {})",
                    ps, r));
                return Typed::Pyo(format!("%\"{}\"", ps));
            }
            if fty.starts_with("dict:str:") {
                let bv = eval_expr(b, &base, slot_i, slot_f, fslots);
                let d = match bv {
                    Typed::Inst(r) => r,
                    _ => bail("attr dict ref"),
                };
                let kv = eval_expr(b, &e.get(2), slot_i, slot_f, fslots);
                let k = to_raw(b, kv);
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i64 @\"rawdict_str_get\"(i8* {}, i8* {})",
                    c, d, k));
                return Typed::I64(format!("%\"{}\"", c));
            }
            let elty = fty.strip_prefix("list:")
                .unwrap_or_else(|| bail("not a list field"))
                .to_string();
            let bv = eval_expr(b, &base, slot_i, slot_f, fslots);
            let or_ = match bv {
                Typed::Inst(r) => r,
                _ => bail("attr list ref"),
            };
            let kr = eval_expr(b, &e.get(2), slot_i, slot_f, fslots);
            let Typed::I64(k) = kr else { bail("attr list key") };
            if elty == "str" {
                let c = b.nx();
                CONCAT_TEMPS.with(|t| t.borrow_mut().push(format!("%\"{}\"", c)));
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawlist_str_get\"(i8* {}, i64 {})",
                    c, or_, k));
                return Typed::Str(format!("%\"{}\"", c));
            }
            let r = b.list_get(&or_, &k, &elty);
            if elty == "float" { return Typed::F64(r); }
            Typed::I64(r)
        }
        "subscript" => {
            if e.get(1).head() != "name" {
                // a dynamic base of any expression - the answer of a
                // call, a nested subscript: the box is read through
                // pyobj_subscript, the receiver first and then the key
                // (CPython's order). A base of a raw kind (a str, a
                // typed list...) has its own lowering there
                let bv = eval_expr(b, &e.get(1), slot_i, slot_f, fslots);
                if !matches!(bv, Typed::Pyo(_)) { bail("subscript base"); }
                let base = to_pyobj(b, bv);
                let key_node = e.get(2);
                let kv = eval_expr(b, &key_node, slot_i, slot_f, fslots);
                refuse_instance_operand(&key_node, "dynamic subscript key");
                let ci = to_pyobj(b, kv);
                let c2 = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_subscript\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
                    c2, base, ci));
                return Typed::Pyo(format!("%\"{}\"", c2));
            }
            let n = e.get(1).get(1).str_of();
            let objref = if DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n)) {
                // dict read: key type dispatch (int: rawdict_get;
                // str: concat chain to raw, rawdict_str_get)
                let l = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** {}", l, dct_slot(&n)));
                if dct_key_ty(&n) == "str" {
                    // const str key: the checked key_str_ok/err + str_view
                    // unpack shape, then rawdict_str_get (o["id"] evidence)
                    if e.get(2).head() == "const"
                        && matches!(e.get(2).get(1), Val::Str(_)) {
                        let text = e.get(2).get(1).str_of();
                        let r = emit_const_key_direct(b,
                            &format!("%\"{}\"", l), &text);
                        if dct_val_ty(&n) == "str" {
                            let rp = b.nx();
                            b.line(format!(
                                "  %\"{}\" = inttoptr i64 {} to i8*",
                                rp, r));
                            return Typed::Str(format!("%\"{}\"", rp));
                        }
                        if dct_val_ty(&n) == "float" {
                            let rp = b.nx();
                            b.line(format!(
                                "  %\"{}\" = bitcast i64 {} to double",
                                rp, r));
                            return Typed::F64(format!("%\"{}\"", rp));
                        }
                        return Typed::I64(r);
                    }
                    // a bare slice key (`d[0:2]`) has no str base at all.
                    // The dict's own name used to stand in for it: the
                    // dict pointer was read as a string header (a SEGV
                    // at run time; CPython raises TypeError). The view is
                    // the UNSTEPPED slice: a step that is not the step 1
                    // is a key the general path converts (the step used
                    // to be ignored: d[dna[1:4:2]] read the key dna[1:4]
                    // and answered a value where CPython raises KeyError)
                    let slice_sub = as_slice_sub(&e.get(2))
                        .filter(|(_, sl)| slice_step_is_one(sl));
                    let kr = if let Some((bname, sl)) = slice_sub {
                        if bname.is_empty() { bail("slice key on a dict"); }
                        emit_slice_view(b, &bname, &sl)
                    } else {
                        // a statically known list, dict or set is no key
                        // (py's _refuse_unhashable_item)
                        refuse_unhashable_needle(&e.get(2));
                        let kv = eval_expr(b, &e.get(2), slot_i, slot_f, fslots);
                        // a None key is CPython's KeyError (the null box
                        // was read as a string header)
                        none_key_guard(b, &kv, "KeyError: None");
                        to_raw(b, kv)
                    };
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i64 @\"rawdict_str_get\"(i8* %\"{}\", i8* {})",
                        c, l, kr));
                    if dct_val_ty(&n) == "str" {
                        // str-valued dict: the bits ARE the rawstr
                        // pointer - inttoptr, not an int print (the
                        // pointer-as-decimal print was accepted wrong
                        // bytes; iron law)
                        let r = b.nx();
                        b.line(format!(
                            "  %\"{}\" = inttoptr i64 %\"{}\" to i8*", r, c));
                        return Typed::Str(format!("%\"{}\"", r));
                    }
                    if dct_val_ty(&n) == "float" {
                        let r = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast i64 %\"{}\" to double", r, c));
                        return Typed::F64(format!("%\"{}\"", r));
                    }
                    return Typed::I64(format!("%\"{}\"", c));
                }
                let k = eval_expr(b, &e.get(2), slot_i, slot_f, fslots);
                let Typed::I64(kr) = k else { bail("dict key type") };
                let c = b.nx();
                b.line(format!(
                        "  %\"{}\" = call i64 @\"rawdict_get\"(i8* %\"{}\", i64 {})", c, l, kr));
                if dct_val_ty(&n) == "float" {
                    let r = b.nx();
                    b.line(format!(
                        "  %\"{}\" = bitcast i64 %\"{}\" to double", r, c));
                    return Typed::F64(format!("%\"{}\"", r));
                }
                return Typed::I64(format!("%\"{}\"", c));
            } else if LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n))
                || FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == &n)) {
                // list read: load obj, key, bounds-checked get_ok
                let l = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** {}",
                    l, lst_slot(&n)));
                format!("%\"{}\"", l)
            } else if e.get(2).head() == "slice"
                && (STR_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n))
                    || is_local_s(&n)) {
                // stepped slice (s[1:5:2]): rawstr_slice is step-1
                // only - the reference boxes through pyobj_str_slice
                // (utf8_probe z: to_pystr, str_slice(step), to_rawstr,
                // NO dead len read on this path). A None step is the
                // step 1 (slice_step_is_one): the unstepped path
                let sitems = e.get(2).items();
                if !slice_step_is_one(&e.get(2)) {
                    let l = b.nx();
                    let slot0s = if is_local_s(&n) {
                        format!("%\"{}\"", n)
                    } else {
                        format!("@\"{}\"", n)
                    };
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** {}", l, slot0s));
                    let ps = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call {{i32, i8*}}* @\"rawstr_to_pystr\"(i8* %\"{}\")",
                        ps, l));
                    let sv = eval_expr(b, &e.get(2).get(1), slot_i, slot_f, fslots);
                    let Typed::I64(sr) = sv else { bail("slice start") };
                    let ev = eval_expr(b, &e.get(2).get(2), slot_i, slot_f, fslots);
                    let Typed::I64(er) = ev else { bail("slice end") };
                    let tr = slice_step_value(b, &sitems[3], slot_i, slot_f, fslots);
                    let pv = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_str_slice\"({{i32, i8*}}* %\"{}\", i64 {}, i64 {}, i64 {}, i1 true, i1 true)",
                        pv, ps, sr, er, tr));
                    let rr = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* %\"{}\")",
                        rr, pv));
                    return Typed::Str(format!("%\"{}\"", rr));
                }
                // str slice: (dead len read) + slice + copy (calc)
                let l = b.nx();
                let slot0 = if is_local_s(&n) { format!("%\"{}\"", n) }
                           else { format!("@\"{}\"", n) };
                b.line(format!("  %\"{}\" = load i8*, i8** {}",
                    l, slot0));
                let bc = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast i8* %\"{}\" to {{i64, i64, i8*, i64}}*",
                    bc, l));
                let g3 = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 3",
                    g3, bc));
                let dl = b.nx();
                b.line(format!(
                    "  %\"{}\" = load i64, i64* %\"{}\"", dl, g3));
                let sv = eval_expr(b, &e.get(2).get(1), slot_i, slot_f, fslots);
                let Typed::I64(sr) = sv else { bail("slice start") };
                let ev = eval_expr(b, &e.get(2).get(2), slot_i, slot_f, fslots);
                let Typed::I64(er) = ev else { bail("slice end") };
                let sl = b.nx();
                CONCAT_TEMPS.with(|t| t.borrow_mut().push(format!("%\"{}\"", sl)));
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawstr_slice\"(i8* %\"{}\", i64 {}, i64 {})",
                    sl, l, sr, er));
                return Typed::Str(format!("%\"{}\"", sl));
            } else if is_py(&n) {
                check_comp_dead(&n);
                let key_node = e.get(2);
                let seq_recv = is_py_seq(&n);
                if seq_recv { check_seq_key_ast(&key_node, "sequence"); }
                // dynamic subscript: create_int / create_str key +
                // pyobj_subscript -> pyobj
                let l = b.nx();
                b.line(format!(
                    "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}",
                    l, py_slot(&n)));
                if key_node.head() == "const"
                    && matches!(key_node.get(1), Val::Str(_)) {
                    let text = key_node.get(1).str_of();
                    let blen = text.len();
                    let gname = add_str(&text);
                    let g = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                        g, blen + 1, blen + 1, gname));
                    let cs = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call {{i32, i8*}}* @\"create_str\"(i8* %\"{}\", i32 {})",
                        cs, g, blen));
                    let c2 = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_subscript\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* %\"{}\")",
                        c2, l, cs));
                    return Typed::Pyo(format!("%\"{}\"", c2));
                }
                let kv = eval_expr(b, &key_node, slot_i, slot_f, fslots);
                refuse_instance_operand(&key_node, "dynamic subscript key");
                if seq_recv { check_seq_key_typed(&kv, "sequence"); }
                let ci = to_pyobj(b, kv);
                let c2 = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_subscript\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {})",
                    c2, l, ci));
                return Typed::Pyo(format!("%\"{}\"", c2));
            } else if STR_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n))
                || is_local_s(&n) {
                // str char read: cv machinery -> 1-char str
                let l = b.nx();
                let slot = if is_local_s(&n) { format!("%\"{}\"", n) }
                           else { format!("@\"{}\"", n) };
                b.line(format!("  %\"{}\" = load i8*, i8** {}", l, slot));
                let kr = eval_expr(b, &e.get(2), slot_i, slot_f, fslots);
                let Typed::I64(k) = kr else {
                    bail(&format!("str key type in {}: {:?}",
                        CUR_FN.with(|f| f.borrow().clone()), e)) };
                let r = b.str_char_at(&format!("%\"{}\"", l), &k);
                return Typed::Str(r);
            } else { bail("subscript read type"); };
            let kr = eval_expr(b, &e.get(2), slot_i, slot_f, fslots);
            let Typed::I64(k) = kr else { bail("list key type") };
            let elty = lst_elem_ty(&n);
            if elty == "str" {
                let c = b.nx();
                CONCAT_TEMPS.with(|t| t.borrow_mut().push(format!("%\"{}\"", c)));
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawlist_str_get\"(i8* {}, i64 {})",
                    c, objref, k));
                return Typed::Str(format!("%\"{}\"", c));
            }
            let r = b.list_get(&objref, &k, &elty);
            if elty == "float" { Typed::F64(r) } else { Typed::I64(r) }
        }
        "call" => {
            // len() reached from expression position: route through
            // eval_mod's builtin dispatch (list/dict/str/pyobj shapes)
            if e.get(1).head() == "name"
                && e.get(1).get(1).str_of() == "len" {
                return eval_mod(b, e, fslots);
            }
            // constructor: Class(args) -> inline malloc + field stores
            if e.get(1).head() == "name" && is_class(&e.get(1).get(1).str_of()) {
                let cls = e.get(1).get(1).str_of();
                if is_dyn_class(&cls) {
                    return emit_dyn_ctor(b, e, &cls,
                        slot_i, slot_f, fslots);
                }
                let fields = class_fields(&cls)
                    .unwrap_or_else(|| bail("class fields"));
                let args = e.get(2).items();
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"malloc\"(i64 {})",
                    c, (fields.len() * 8) as i64));
                if args.is_empty() && !fields.is_empty() {
                    // defaulted construction: every field must be a
                    // strbuf (strbuf() default) - emit the empty-buffer
                    // chain per field (probe Holder: malloc, gep @"str.",
                    // new_copy, gep off, bitcast i8**, store, store inst)
                    for (i, (_, fty)) in fields.iter().enumerate() {
                        if fty != "strbuf" {
                            bail("class default ctor: non-strbuf field");
                        }
                        let gname = add_str("");
                        let g = b.nx();
                        b.line(format!(
                            "  %\"{}\" = getelementptr [1 x i8], [1 x i8]* @\"{}\", i32 0, i32 0",
                            g, gname));
                        let nc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"rawstr_new_copy\"(i8* %\"{}\", i64 0)",
                            nc, g));
                        let gp = b.nx();
                        b.line(format!(
                            "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 {}",
                            gp, c, (i * 8) as i64));
                        let bc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast i8* %\"{}\" to i8**", bc, gp));
                        b.silent();
                        b.line(format!(
                            "  store i8* %\"{}\", i8** %\"{}\"", nc, bc));
                    }
                    return Typed::Inst(format!("%\"{}\"", c));
                }
                if args.len() != fields.len() {
                    // the typed planes refuse it in CPython's words
                    // (`C() missing required argument: 'y'`); indexing
                    // the argument that is not there panicked, and an
                    // extra one was dropped without a word
                    bail(&format!("class ctor {}: {} args for {} fields",
                                  cls, args.len(), fields.len()));
                }
                for (i, (_, fty)) in fields.iter().enumerate() {
                    let av = if args[i].head() == "list"
                        && fty.starts_with("list:") {
                        // field-typed list literal: raw build in the
                        // field's element context (the g1c probe) - the
                        // context-free eval would box it
                        let elty = fty.strip_prefix("list:")
                            .unwrap_or("int").to_string();
                        let c0 = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"rawlist_new\"(i64 8)", c0));
                        if let Val::List(vs) = &args[i].items().get(1)
                            .cloned().unwrap_or(Val::Null) {
                            for el in vs.iter() {
                                let ev = eval_expr(b, el, slot_i, slot_f, fslots);
                                match (&ev, elty.as_str()) {
                                    (Typed::I64(r), "int") => {
                                        let pu = b.nx();
                                        b.line(format!(
                                            "  %\"{}\" = call i64 @\"rawlist_push\"(i8* %\"{}\", i64 {})",
                                            pu, c0, r));
                                    }
                                    (Typed::F64(r), "float") => {
                                        let ib = b.nx();
                                        b.line(format!(
                                            "  %\"{}\" = bitcast double {} to i64", ib, r));
                                        let pu = b.nx();
                                        b.line(format!(
                                            "  %\"{}\" = call i64 @\"rawlist_push\"(i8* %\"{}\", i64 {})",
                                            pu, c0, ib));
                                    }
                                    (_, "str") => {
                                        let r = to_raw(b, ev);
                                        let pu = b.nx();
                                        b.line(format!(
                                            "  %\"{}\" = call i64 @\"rawlist_str_push\"(i8* %\"{}\", i8* {})",
                                            pu, c0, r));
                                    }
                                    _ => bail("ctor list arg elem"),
                                }
                            }
                        }
                        Typed::Inst(format!("%\"{}\"", c0))
                    } else {
                        eval_expr(b, &args[i], slot_i, slot_f, fslots)
                    };
                    // str fields: to_raw BEFORE the field gep (calc)
                    let av = match (&av, fty.as_str()) {
                        (Typed::Pyo(r), _) if is_obj_annotation(fty) => {
                            Typed::Pyo(r.clone())
                        }
                        (Typed::Pyo(r), _) if is_enum(fty) || fty == "int" => {
                            let u = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i64 @\"unbox_int\"({{i32, i8*}}* {})", u, r));
                            Typed::I64(format!("%\"{}\"", u))
                        }
                        (Typed::Pyo(r), "bool") => {
                            let u = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i1 @\"unbox_bool\"({{i32, i8*}}* {})", u, r));
                            Typed::Bool(format!("%\"{}\"", u))
                        }
                        (Typed::Pyo(_), "float") => {
                            let r = to_f64(b, av);
                            Typed::F64(r)
                        }
                        (Typed::Str(r), "str") | (Typed::Inst(r), "str") => {
                            none_as_str(&r);
                            let cp = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                            Typed::Str(format!("%\"{}\"", cp))
                        }
                        (Typed::PStr(_) | Typed::Pyo(_), _) if fty != "float" && fty != "int"
                            && fty != "bool" && !is_enum(fty) => {
                            let r = to_raw(b, av);
                            Typed::Str(r)
                        }
                        _ => av,
                    };
                    let gp = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 {}",
                        gp, c, (i * 8) as i64));
                    match (av, fty.as_str()) {
                        (Typed::I64(r), _) if is_enum(fty) || fty == "int" => {
                            let bc = b.nx();
                            b.line(format!(
                                "  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc, gp));
                            b.silent();
                            b.line(format!("  store i64 {}, i64* %\"{}\"", r, bc));
                        }
                        (Typed::Pyo(r), _) if is_enum(fty) || fty == "int" => {
                            let u = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i64 @\"unbox_int\"({{i32, i8*}}* {})", u, r));
                            let bc = b.nx();
                            b.line(format!(
                                "  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc, gp));
                            b.silent();
                            b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", u, bc));
                        }
                        (Typed::Bool(r), "bool") => {
                            let bc = b.nx();
                            b.line(format!(
                                "  %\"{}\" = bitcast i8* %\"{}\" to i1*", bc, gp));
                            b.silent();
                            b.line(format!("  store i1 {}, i1* %\"{}\"", r, bc));
                        }
                        (Typed::Pyo(r), "bool") => {
                            let u = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i1 @\"unbox_bool\"({{i32, i8*}}* {})", u, r));
                            let bc = b.nx();
                            b.line(format!(
                                "  %\"{}\" = bitcast i8* %\"{}\" to i1*", bc, gp));
                            b.silent();
                            b.line(format!("  store i1 %\"{}\", i1* %\"{}\"", u, bc));
                        }
                        (v, "float") => {
                            let r = to_f64(b, v);
                            let bc = b.nx();
                            b.line(format!(
                                "  %\"{}\" = bitcast i8* %\"{}\" to double*", bc, gp));
                            b.silent();
                            b.line(format!("  store double {}, double* %\"{}\"", r, bc));
                        }
                        (Typed::Pyo(r), _) if is_obj_annotation(fty) => {
                            let bc = b.nx();
                            b.line(format!(
                                "  %\"{}\" = bitcast i8* %\"{}\" to {{i32, i8*}}**", bc, gp));
                            b.silent();
                            b.line(format!(
                                "  store {{i32, i8*}}* {}, {{i32, i8*}}** %\"{}\"", r, bc));
                        }
                        (v, _) => { // str / instance / None -> i8* slot
                            let r = match v {
                                Typed::Inst(r) | Typed::Str(r) => r,
                                Typed::PStr(_) => to_raw(b, v),
                                Typed::I64(ir) => {
                                    let pt = b.nx();
                                    b.line(format!(
                                        "  %\"{}\" = inttoptr i64 {} to i8*",
                                        pt, ir));
                                    format!("%\"{}\"", pt)
                                }
                                _ => bail("ctor field type"),
                            };
                            let bc = b.nx();
                            b.line(format!(
                                "  %\"{}\" = bitcast i8* %\"{}\" to i8**", bc, gp));
                            b.silent();
                            b.line(format!("  store i8* {}, i8** %\"{}\"", r, bc));
                        }
                    }
                }
                return Typed::Inst(format!("%\"{}\"", c));
            }
            // method call: obj.method(a) -> Class__method(obj, a)
            if e.get(1).head() == "attribute" {
                let base = e.get(1).get(1);
                let mname = e.get(1).get(2).str_of();
                if mname == "join" && expr_class(&base).is_none() {
                    let args = e.get(2).items();
                    if args.len() != 1 { bail("join arity"); }
                    let sv = eval_expr(b, &base, slot_i, slot_f, fslots);
                    require_str_receiver(&sv, &mname);
                    let owned = matches!(sv, Typed::PStr(_) | Typed::Pyo(_));
                    let sv_keep = sv.clone();
                    let sep = to_raw(b, sv);
                    let pv = eval_expr(b, &args[0], slot_i, slot_f, fslots);
                    if matches!(pv, Typed::Str(_)) {
                        bail("str.join() of a str is not supported (join a list of str)");
                    }
                    let is_split_call = args[0].head() == "call"
                        && args[0].get(1).head() == "attribute"
                        && args[0].get(1).get(2).str_of() == "split"
                        && expr_class(&args[0].get(1).get(1)).is_none();
                    if let Typed::Inst(r) = &pv {
                        if raw_str_list_expr(&args[0]) || is_split_call {
                            let c = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i8* @\"rawlist_str_join\"(i8* {}, i8* {})",
                                c, r, sep));
                            if owned {
                                b.silent();
                                b.line(format!("  call void @\"rawstr_free\"(i8* {})", sep));
                            }
                            return Typed::Str(format!("%\"{}\"", c));
                        }
                    }
                    // Boxed fallback (single evaluation of args[0], matching
                    // silu/typed_call.py): free the raw sep temp if owned,
                    // box a raw sep, box parts, call str_join_boxed -> Pyo.
                    let sv_box = if owned {
                        b.silent();
                        b.line(format!("  call void @\"rawstr_free\"(i8* {})", sep));
                        to_pyobj(b, sv_keep)
                    } else {
                        to_pyobj(b, Typed::Str(sep))
                    };
                    let boxed_parts = match pv {
                        Typed::Inst(r) => box_container_expr(b, &args[0], &r)
                            .unwrap_or_else(|| bail(&format!(
                                "join list in {}", CUR_FN.with(|f| f.borrow().clone())))),
                        other => to_pyobj(b, other),
                    };
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call {{i32, i8*}}* @\"str_join_boxed\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
                        c, sv_box, boxed_parts));
                    return Typed::Pyo(format!("%\"{}\"", c));
                }
                // str strip/split/replace: the Python twin's raw
                // method family (the strv probe). Const args pass their
                // global gep + constant length; raw vars pass their
                // buffer; the receiver's coercion temp dies after the
                // call on both planes
                // typed int-list index/count: the Python twin's
                // _rawlist_elem_call - rawlist_index_bits / rawlist_count_bits
                // over the element's machine word, and a missed index is
                // the ValueError panic. A name receiver holding a typed
                // list, int elements, one argument; anything else bails.
                // (These two used to fall into the str family by name.)
                if base.head() == "name"
                    && (mname == "index" || mname == "count")
                    && e.get(2).items().len() == 1 {
                    let bn = base.get(1).str_of();
                    let is_list_slot =
                        FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == &bn))
                        || LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &bn));
                    if is_list_slot {
                        let elem = lst_elem_ty(&bn);
                        if elem != "int" {
                            bail(&format!("typed list {}() on {} elements in {}",
                                mname, elem,
                                CUR_FN.with(|f| f.borrow().clone())));
                        }
                        let l = b.nx();
                        b.line(format!("  %\"{}\" = load i8*, i8** {}",
                            l, lst_slot(&bn)));
                        let av = eval_expr(b, &e.get(2).items()[0],
                            slot_i, slot_f, fslots);
                        let Typed::I64(a) = av else {
                            bail(&format!("typed list {}() argument in {}: {:?}",
                                mname,
                                CUR_FN.with(|f| f.borrow().clone()), av));
                        };
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i64 @\"rawlist_{}_bits\"(i8* %\"{}\", i64 {})",
                            c, if mname == "index" { "index" } else { "count" },
                            l, a));
                        if mname == "count" {
                            return Typed::I64(format!("%\"{}\"", c));
                        }
                        // the Python twin's _panic_if shape
                        let neg = b.nx();
                        b.line(format!(
                            "  %\"{}\" = icmp slt i64 %\"{}\", 0", neg, c));
                        let err_lbl = b.uniq_label("panic_bad");
                        let ok_lbl = b.uniq_label("panic_ok");
                        b.silent();
                        b.line(format!(
                            "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
                            neg, err_lbl, ok_lbl));
                        let eb = b.add_block(&err_lbl);
                        b.emit_panic_body(eb,
                            "ValueError: list.index(x): x not in list");
                        let ob = b.add_block(&ok_lbl);
                        b.pos(ob);
                        return Typed::I64(format!("%\"{}\"", c));
                    }
                }
                // ...on a STR receiver only. By name alone this arm read a
                // list as a rawstr (`li.index(3)`: wrong bytes, a SIGSEGV
                // for a typed list). A user-class instance's own method of
                // the same name is the class's (the generic dispatch
                // below); anything else that is not a str bails here.
                let is_str_family = matches!(mname.as_str(), "strip" | "split"
                    | "replace" | "lower" | "upper" | "find" | "index"
                    | "rfind" | "startswith" | "endswith" | "isdigit"
                    | "isalpha" | "isspace")
                    && expr_class(&base).is_none();
                if is_str_family {

                let sv = eval_expr(b, &base, slot_i, slot_f, fslots);
                require_str_receiver(&sv, &mname);
                // .index() on a dynamic receiver is the twin's tag
                // dispatch (pyobj_index_dispatch: str -> substring, list
                // or tuple -> element, decided by the tag inside); the
                // str-only path below answered "TypeError: expected str"
                // for a dynamic list
                let dyn_index = mname == "index"
                    && e.get(2).items().len() == 1
                    && matches!(sv, Typed::Pyo(_));
                if dyn_index {
                    if let Typed::Pyo(o) = &sv {
                        let item = &e.get(2).items()[0];
                        let av = eval_expr(b, item, slot_i, slot_f, fslots);
                        let apy = to_pyobj_expr(b, item, av);
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_index_dispatch\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
                            c, o, apy));
                        return Typed::Pyo(format!("%\"{}\"", c));
                    }
                }
                // any other str method on a dynamic receiver carries the
                // twin's receiver gate (pyobj_require_tag, tag 2 = str)
                // BEFORE the unbox: None went through pystr_to_rawstr as
                // "" and printed an empty line, a list answered the
                // str unboxer's "expected str"
                if let Typed::Pyo(o) = &sv {
                    let gname = add_str(&mname);
                    let g = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                        g, mname.len() + 1, mname.len() + 1, gname));
                    b.silent();
                    b.line(format!(
                        "  call void @\"pyobj_require_tag\"({{i32, i8*}}* {}, i64 4, i8* %\"{}\")",
                        o, g));
                }
                let owned = matches!(sv, Typed::PStr(_) | Typed::Pyo(_));
                let sv_keep = sv.clone();
                let s_ptr = to_raw(b, sv);
                    let args = e.get(2).items();
                    if mname == "strip" && args.is_empty() {
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"rawstr_strip\"(i8* {})", c, s_ptr));
                        if owned {
                            b.silent();
                            b.line(format!(
                                "  call void @\"rawstr_free\"(i8* {})", s_ptr));
                        }
                        return Typed::Str(format!("%\"{}\"", c));
                    }
                    if mname == "split" {
                        if args.is_empty() {
                            let c = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i8* @\"rawstr_split_ws\"(i8* {})", c, s_ptr));
                            if owned {
                                b.silent();
                                b.line(format!(
                                    "  call void @\"rawstr_free\"(i8* {})", s_ptr));
                            }
                            return Typed::Inst(format!("%\"{}\"", c));
                        }
                        let (dtext, ltext) = emit_rawstr_append_data(
                            b, &args[0], slot_i, slot_f, fslots);
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"rawstr_split_sep\"(i8* {}, i8* {}, i64 {})",
                            c, s_ptr, dtext, ltext));
                        if owned {
                            b.silent();
                            b.line(format!(
                                "  call void @\"rawstr_free\"(i8* {})", s_ptr));
                        }
                        return Typed::Inst(format!("%\"{}\"", c));
                    }
                    if mname == "replace" && args.len() == 2 {
                        let (otext, olen) = emit_rawstr_append_data(
                            b, &args[0], slot_i, slot_f, fslots);
                        let (ntext, nlen) = emit_rawstr_append_data(
                            b, &args[1], slot_i, slot_f, fslots);
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"rawstr_replace\"(i8* {}, i8* {}, i64 {}, i8* {}, i64 {})",
                            c, s_ptr, otext, olen, ntext, nlen));
                        if owned {
                            b.silent();
                            b.line(format!(
                                "  call void @\"rawstr_free\"(i8* {})", s_ptr));
                        }
                        return Typed::Str(format!("%\"{}\"", c));
                    }
                    // str lower/upper: the boxed round-trip (to_pystr ->
                    // str_lower/upper -> pystr_to_rawstr; the g-lower probe)
                    if mname == "lower" || mname == "upper" {
                        let fn_name = if mname == "lower" { "str_lower" }
                                      else { "str_upper" };
                        let ps = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call {{i32, i8*}}* @\"rawstr_to_pystr\"(i8* {})",
                            ps, s_ptr));
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call {{i32, i8*}}* @\"{}\"({{i32, i8*}}* %\"{}\")",
                            c, fn_name, ps));
                        let pr = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* %\"{}\")",
                            pr, c));
                        if owned {
                            b.silent();
                            b.line(format!(
                                "  call void @\"rawstr_free\"(i8* {})", s_ptr));
                        }
                        return Typed::Str(format!("%\"{}\"", pr));
                    }
                    // str predicates/search: startswith/endswith via the
                    // append-operand (data+length); isdigit/isalpha/isspace
                    // raw; find/index in the BOXED domain (str_find/
                    // list_index - the Python twin's dispatch, the find probe)
                    if (mname == "find" || mname == "rfind"
                        || mname == "index" || mname == "startswith"
                        || mname == "endswith")
                        && args.len() >= 2 && args.len() <= 3
                    {
                        // CPython's start/end arguments: the call hands
                        // them to the range runtime as given, in CODE
                        // POINTS (an omitted end is the string's code
                        // point length) - the py twin's _emit_search_range.
                        // The clamp rules live in the runtime
                        // (rawstr_adjust_range), once for every caller: a
                        // copy of them here used to hand over byte
                        // offsets, which lost `start > end`
                        // ("hello".find("", 6) answered 5), and walked
                        // past the buffer on an end beyond the length
                        // (the uncapped end went to rawutf8_cp_offset).
                        let (dtext, ltext) = emit_rawstr_append_data(
                            b, &args[0], slot_i, slot_f, fslots);
                        let sv = eval_expr(b, &args[1], slot_i, slot_f, fslots);
                        let Typed::I64(sraw) = sv else { bail("find start type") };
                        let etext = if args.len() == 3 {
                            let ev = eval_expr(b, &args[2], slot_i, slot_f, fslots);
                            let Typed::I64(eraw) = ev else { bail("find end type") };
                            eraw
                        } else {
                            let st = b.nx();
                            b.line(format!(
                                "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*",
                                st, s_ptr));
                            let gc = b.nx();
                            b.line(format!(
                                "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 3",
                                gc, st));
                            let cpl = b.nx();
                            b.line(format!(
                                "  %\"{}\" = load i64, i64* %\"{}\"",
                                cpl, gc));
                            format!("%\"{}\"", cpl)
                        };
                        let fr = match mname.as_str() {
                            "find" => "rawstr_find_range",
                            "rfind" => "rawstr_rfind_range",
                            "index" => "rawstr_find_range",
                            "startswith" => "rawstr_starts_range",
                            _ => "rawstr_ends_range",
                        };
                        let rty = if mname == "startswith" || mname == "endswith" {
                            "i1"
                        } else {
                            "i64"
                        };
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call {} @\"{}\"(i8* {}, i8* {}, i64 {}, i64 {}, i64 {})",
                            c, rty, fr, s_ptr, dtext, ltext, sraw, etext));
                        if owned {
                            b.silent();
                            b.line(format!(
                                "  call void @\"rawstr_free\"(i8* {})", s_ptr));
                        }
                        if mname == "index" {
                            let neg = b.nx();
                            b.line(format!(
                                "  %\"{}\" = icmp slt i64 %\"{}\", 0", neg, c));
                            let err_lbl = b.uniq_label("panic_bad");
                            let ok_lbl = b.uniq_label("panic_ok");
                            b.silent();
                            b.line(format!(
                                "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
                                neg, err_lbl, ok_lbl));
                            let eb = b.add_block(&err_lbl);
                            b.emit_panic_body(eb, "ValueError: substring not found");
                            let ob = b.add_block(&ok_lbl);
                            b.pos(ob);
                            return Typed::I64(format!("%\"{}\"", c));
                        }
                        if mname == "startswith" || mname == "endswith" {
                            return Typed::Bool(format!("%\"{}\"", c));
                        }
                        return Typed::I64(format!("%\"{}\"", c));
                    }
                    if mname == "startswith" || mname == "endswith" {
                        if args.len() != 1 { bail("starts/ends arity"); }
                        let (dtext, ltext) = emit_rawstr_append_data(
                            b, &args[0], slot_i, slot_f, fslots);
                        let fn_name = if mname == "startswith" {
                            "rawstr_starts_with"
                        } else {
                            "rawstr_ends_with"
                        };
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i1 @\"{}\"(i8* {}, i8* {}, i64 {})",
                            c, fn_name, s_ptr, dtext, ltext));
                        return Typed::Bool(format!("%\"{}\"", c));
                    }
                    if mname == "isdigit" || mname == "isalpha"
                        || mname == "isspace" {
                        let fn_name = format!("rawstr_{}", mname);
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i1 @\"{}\"(i8* {})", c, fn_name, s_ptr));
                        if owned {
                            b.silent();
                            b.line(format!(
                                "  call void @\"rawstr_free\"(i8* {})", s_ptr));
                        }
                        return Typed::Bool(format!("%\"{}\"", c));
                    }
                    if mname == "find" && args.len() == 1 {
                        let ps = to_pyobj(b, sv_keep);
                        let av = eval_expr(b, &args[0], slot_i, slot_f, fslots);
                        let ap = to_pyobj(b, av);
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call {{i32, i8*}}* @\"str_find\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
                            c, ps, ap));
                        return Typed::Pyo(format!("%\"{}\"", c));
                    }
                    if mname == "index" && args.len() == 1 {
                        // str.index(sub): the boxed str_find (the cp
                        // position) + the ValueError panic on the miss - the
                        // old list_index dispatch's element loop never
                        // matched a str receiver (the silent -1)
                        let av = eval_expr(b, &args[0], slot_i, slot_f, fslots);
                        let ap = to_pyobj(b, av);
                        let ps = to_pyobj(b, sv_keep);
                        let f = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call {{i32, i8*}}* @\"str_find\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
                            f, ps, ap));
                        // the Python twin's _load_number_as_i64 shape:
                        // field1 payload -> bitcast i64* -> load
                        let g1 = b.nx();
                        b.line(format!(
                            "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* %\"{}\", i32 0, i32 1",
                            g1, f));
                        let pay = b.nx();
                        b.line(format!(
                            "  %\"{}\" = load i8*, i8** %\"{}\"", pay, g1));
                        let bc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc, pay));
                        let idx = b.nx();
                        b.line(format!(
                            "  %\"{}\" = load i64, i64* %\"{}\"", idx, bc));
                        let neg = b.nx();
                        b.line(format!(
                            "  %\"{}\" = icmp slt i64 %\"{}\", 0", neg, idx));
                        let err_lbl = b.uniq_label("panic_bad");
                        let ok_lbl = b.uniq_label("panic_ok");
                        b.silent();
                        b.line(format!(
                            "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
                            neg, err_lbl, ok_lbl));
                        let eb = b.add_block(&err_lbl);
                        b.emit_panic_body(eb, "ValueError: substring not found");
                        let ob = b.add_block(&ok_lbl);
                        b.pos(ob);
                        return Typed::I64(format!("%\"{}\"", idx));
                    }
                }
                // list pop/clear: the Python twin's rawlist_pop family
                // (g5 probe). pop yields the element (str elems via
                // rawlist_str_pop - the buffer moves to the consumer,
                // no copy); clear discards and returns the container
                if base.head() == "name" && (mname == "pop" || mname == "clear") {
                    let bn = base.get(1).str_of();
                    let is_list_slot =
                        FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == &bn))
                        || LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &bn));
                    if is_list_slot {
                        let l = b.nx();
                        b.line(format!("  %\"{}\" = load i8*, i8** {}",
                            l, lst_slot(&bn)));
                        // only the argument-less forms are lowered.
                        // `pop(i)` popped the LAST element regardless of
                        // `i` (the argument was never looked at:
                        // [10, 20, 30].pop(1) answered 30, and pop('ab')
                        // did not fail)
                        if mname == "pop" && !e.get(2).items().is_empty() {
                            bail("list.pop(index) on a typed list: only pop() without an argument is lowered here");
                        }
                        if mname == "clear" {
                            b.silent();
                            b.line(format!(
                                "  call void @\"rawlist_clear\"(i8* %\"{}\")", l));
                            return Typed::Inst(format!("%\"{}\"", l));
                        }
                        if lst_elem_ty(&bn) == "str" {
                            let c = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i8* @\"rawlist_str_pop\"(i8* %\"{}\")",
                                c, l));
                            return Typed::Str(format!("%\"{}\"", c));
                        }
                        let c = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i64 @\"rawlist_pop\"(i8* %\"{}\")",
                            c, l));
                        return Typed::I64(format!("%\"{}\"", c));
                    }
                }
                // dict method family: pop/clear/setdefault over the raw
                // dict slots - the Python twin's _rawdict_key_call
                // machinery (g6 probes). Const str keys take the checked
                // view shape; raw str keys pass their buffer directly;
                // int keys ride as i64. GLOBAL dicts only: local dict
                // slots carry no key/val type registrations yet
                if base.head() == "name"
                    && (mname == "pop" || mname == "clear"
                        || mname == "setdefault" || mname == "get") {
                    let bn = base.get(1).str_of();
                    let is_dict_slot = DCT_SLOTS.with(|t| t.borrow()
                        .iter().any(|f| f == &bn));
                    if is_dict_slot {
                        let l = b.nx();
                        b.line(format!("  %\"{}\" = load i8*, i8** {}",
                            l, dct_slot(&bn)));
                        let key_str = dct_key_ty(&bn) == "str";
                        let val_ty = dct_val_ty(&bn);
                        if mname == "clear" {
                            if !e.get(2).items().is_empty() {
                                bail("dict method arity");
                            }
                            if key_str {
                                b.silent();
                                b.line(format!(
                                    "  call void @\"rawdict_str_clear\"(i8* %\"{}\")", l));
                            } else {
                                b.silent();
                                b.line(format!(
                                    "  call void @\"rawdict_clear\"(i8* %\"{}\")", l));
                            }
                            return Typed::Inst(format!("%\"{}\"", l));
                        }
                        let args = e.get(2).items();
                        if mname == "get" && args.len() == 1 && val_ty == "str" {
                            bail("dict[str, str].get() requires an explicit default argument");
                        }
                        let kn: &str = match (key_str, mname.as_str(), args.len()) {
                            (true, "pop", 1) => "rawdict_str_del",
                            (true, "pop", 2) => "rawdict_str_pop_or",
                            (false, "pop", 1) => "rawdict_del",
                            (false, "pop", 2) => "rawdict_pop_or",
                            (true, "setdefault", 2) => "rawdict_str_setdefault",
                            (false, "setdefault", 2) => "rawdict_setdefault",
                            (true, "get", 2) => "rawdict_str_get_or",
                            (false, "get", 2) => "rawdict_get_or",
                            _ => bail("dict method arity"),
                        };
                        // py evaluation order: receiver -> key convert ->
                        // default convert+coerce -> key view -> call.
                        // The checked view materializes after the default
                        // so slot numbers match the Python twin
                        let kv = dict_key_convert(b, &args[0], key_str,
                            false, slot_i, slot_f, fslots);
                        let tail = if args.len() == 2 {
                            dict_value_bits(b, &args[1], &val_ty,
                                "dict method value", false, slot_i, slot_f, fslots)
                        } else {
                            String::new()
                        };
                        // a None key (py's _none_key_answer): pop(k)
                        // needs its key - KeyError: None; pop(k, def)
                        // answers the default; setdefault would store it
                        // - the refusal a key of the wrong kind gets
                        let the_call = |b: &mut FnB| -> String {
                            let karg = dict_key_view(b, &kv, key_str);
                            let c = b.nx();
                            if key_str {
                                b.line(format!(
                                    "  %\"{}\" = call i64 @\"{}\"(i8* %\"{}\", i8* {}{})",
                                    c, kn, l, karg, tail));
                            } else {
                                b.line(format!(
                                    "  %\"{}\" = call i64 @\"{}\"(i8* %\"{}\", i64 {}{})",
                                    c, kn, l, karg, tail));
                            }
                            c
                        };
                        let c = if args.len() == 2 && mname != "setdefault" {
                            none_key_default(b, &kv,
                                tail.trim_start_matches(", i64 "), &the_call)
                        } else {
                            none_key_guard(b, &kv, if mname == "setdefault" {
                                "TypeError: expected str key"
                            } else {
                                "KeyError: None"
                            });
                            the_call(b)
                        };
                        let c = c.as_str();
                        return match val_ty.as_str() {
                            "str" => {
                                // the popped bits are the rawstr pointer:
                                // inttoptr before the value rides (the
                                // discard-free and the store both expect
                                // a pointer, not i64 bits)
                                let r = b.nx();
                                b.line(format!(
                                    "  %\"{}\" = inttoptr i64 %\"{}\" to i8*",
                                    r, c));
                                Typed::Str(format!("%\"{}\"", r))
                            }
                            "float" => {
                                // float bits bitcast to double (v2/v5)
                                let r = b.nx();
                                b.line(format!(
                                    "  %\"{}\" = bitcast i64 %\"{}\" to double",
                                    r, c));
                                Typed::F64(format!("%\"{}\"", r))
                            }
                            _ => Typed::I64(format!("%\"{}\"", c)),
                        };
                    }
                }
                if base.head() != "name" {
                    bail(&format!("method base in {}: {:?}",
                        CUR_FN.with(|f| f.borrow().clone()), e));
                }
                let bn = base.get(1).str_of();
                let cls = fn_ty_of(&bn).or_else(|| global_ty_of(&bn))
                    .unwrap_or_else(|| bail("method base type"));
                let target = format!("{}__{}", cls, mname);
                // method dispatch: double-load the base (calc evidence)
                let _bv = eval_expr(b, &base, slot_i, slot_f, fslots);
                let is_ptr = bn == "self" || inst_stor(&bn).is_none()
                    || inst_stor(&bn).as_deref() == Some("i8*");
                // the receiver slot: local alloca %bn, module global @bn
                // (global instance method call, g2m probe)
                let rslot = if fn_ty_of(&bn).is_none()
                    && global_ty_of(&bn).is_some() {
                    format!("@\"{}\"", bn)
                } else {
                    format!("%\"{}\"", bn)
                };
                let or_ = {
                    let lv = b.nx();
                    if is_ptr {
                        b.line(format!("  %\"{}\" = load i8*, i8** {}",
                            lv, rslot));
                    } else {
                        b.line(format!("  %\"{}\" = load i64, i64* {}",
                            lv, rslot));
                        let pt = b.nx();
                        b.line(format!(
                            "  %\"{}\" = inttoptr i64 %\"{}\" to i8*",
                            pt, lv));
                    }
                    format!("%\"{}\"", lv)
                };
                let sig = FN_SIGS.with(|m| m.borrow().iter()
                    .find(|(k, _, _)| k == &target).cloned());
                let (_, atys, rty) = match sig {
                    Some(t) => t,
                    None => (String::new(), vec!["int".to_string(); 99],
                             "int".to_string()),
                };
                let args = e.get(2).items();
                let mut parts = vec![format!("i8* {}", or_)];
                // alias calls: which arguments are dynamic values (self
                // first), and the dynamic lists unboxed into a typed
                // parameter's copy
                let mut alias_fams: Vec<Option<String>> = vec![None];
                let mut alias_backs: Vec<(usize, String, String, String, String)> = Vec::new();
                // typed lists boxed into a dynamic parameter's copy
                let mut alias_t2d: Vec<(usize, String, String, String, String)> = Vec::new();
                for (i, a) in args.iter().enumerate() {
                    let ty = atys.get(i + 1).map(|s| s.as_str()).unwrap_or("int");
                    if ty == "pyobj" {
                        let av = eval_expr(b, a, slot_i, slot_f, fslots);
                        alias_fams.push(alias_arg_family(a, &av));
                        // a typed list or dict NAME is a copy inside
                        // the method (alias calls)
                        let t2d = match &av {
                            Typed::Inst(raw) | Typed::Str(raw)
                                if a.head() == "name" => {
                                alias_arg_family(a, &av)
                                    .filter(|f| alias_is_typed_family(f))
                                    .map(|f| (i + 1, a.get(1).str_of(), f,
                                              raw.clone()))
                            }
                            _ => None,
                        };
                        let r = to_pyobj_expr(b, a, av);
                        if let Some((index, nm, fam, raw)) = t2d {
                            alias_t2d.push((index, nm, fam, raw, r.clone()));
                        }
                        parts.push(format!("{{i32, i8*}}* {}", r));
                        continue;
                    }
                    if ty.starts_with("inst:") || ty == "str" {
                        let av = eval_expr(b, a, slot_i, slot_f, fslots);
                        alias_fams.push(alias_arg_family(a, &av));
                        match av {
                            Typed::Str(r) | Typed::Inst(r)
                                if ty == "str" && rty != "none" && rty != "pyobj" => {
                                let cp = b.nx();
                                b.line(format!(
                                    "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                                parts.push(format!("i8* %\"{}\"", cp));
                            }
                            Typed::Inst(r) | Typed::Str(r) => {
                                if ty == "str" { none_as_str(&r); }
                                parts.push(format!("i8* {}", r));
                            }
                            Typed::PStr(_) | Typed::Pyo(_) => {
                                let r = to_raw(b, av);
                                parts.push(format!("i8* {}", r));
                            }
                            _ => bail(&format!("method arg type {} arg#{}", ty, i + 1)),
                        }
                        continue;
                    }
                    if ty.starts_with("list:") {
                        // container arg to a METHOD: same packing as the
                        // user-call arm - name -> load the slot pointer
                        // (self.peek_cp(cps): cps is a list[int] param)
                        if a.head() == "name" {
                            let nm = a.get(1).str_of();
                            let (part, unboxed) = list_arg(b, &nm, ty);
                            if let Some((ref bx, ref raw)) = unboxed {
                                alias_backs.push(
                                    (i + 1, nm, ty.to_string(), bx.clone(), raw.clone()));
                            }
                            // an unboxed dynamic list is a dynamic value
                            alias_fams.push(alias_unboxed_family(a, unboxed.is_some()));
                            parts.push(part);
                            continue;
                        }
                        bail("method list arg");
                    }
                    let av = eval_expr(b, a, slot_i, slot_f, fslots);
                    alias_fams.push(alias_arg_family(a, &av));
                    match av {
                        Typed::Bool(r) if ty == "bool" =>
                            parts.push(format!("i1 {}", r)),
                        Typed::Pyo(r) if ty == "bool" => {
                            let u = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i1 @\"unbox_bool\"({{i32, i8*}}* {})", u, r));
                            parts.push(format!("i1 %\"{}\"", u));
                        }
                        Typed::Pyo(r) if ty == "int" => {
                            let u = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i64 @\"unbox_int\"({{i32, i8*}}* {})", u, r));
                            parts.push(format!("i64 %\"{}\"", u));
                        }
                        Typed::Pyo(r) if ty == "float" => {
                            let u = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call double @\"unbox_float\"({{i32, i8*}}* {})", u, r));
                            parts.push(format!("double %\"{}\"", u));
                        }
                        Typed::I64(r) => parts.push(format!("i64 {}", r)),
                        v => { let r = to_f64(b, v);
                               parts.push(format!("double {}", r)); }
                    }
                }
                let c = b.nx();
                let rll = rty_to_ll(&rty);
                b.line(format!("  %\"{}\" = call {} @\"{}\"({})",
                    c, rll, target, parts.join(", ")));
                alias_emit_backs(b, &target, &alias_backs, &alias_fams,
                    &args, 1);
                alias_emit_t2d(b, &target, &alias_t2d, &alias_fams, &args, 1);
                if rty == "float" { return Typed::F64(format!("%\"{}\"", c)); }
                if rty == "bool" { return Typed::Bool(format!("%\"{}\"", c)); }
                if rty.starts_with("inst:") || rty == "str"
                    || rty == "json" || rty.starts_with("list:") {
                    return Typed::Inst(format!("%\"{}\"", c));
                }
                if rty == "buf" {
                    return Typed::Str(format!("%\"{}\"", c));
                }
                if rty == "none" || rty == "pyobj" {
                    return Typed::Pyo(format!("%\"{}\"", c));
                }
                return Typed::I64(format!("%\"{}\"", c));
            }
            user_call(b, e, slot_i, slot_f, fslots)
        }
        "in" | "not in" => {
            // value-context membership: the eval_i1 arm's shape, the
            // result as Bool. CPython's order - the item, then the
            // container - and the probe itself are emit_membership's
            let iv = eval_expr(b, &e.get(1), slot_i, slot_f, fslots);
            let dv = eval_expr(b, &e.get(2), slot_i, slot_f, fslots);
            let c = emit_membership(b, e, iv, dv);
            if e.head() == "not in" {
                let x = b.nx();
                b.line(format!("  %\"{}\" = xor i1 {}, -1", x, c));
                return Typed::Bool(format!("%\"{}\"", x));
            }
            Typed::Bool(c)
        }
        "+" if is_str_expr(&e.get(1)) || is_str_expr(&e.get(2)) => {
            // str concat: eval both sides (pystr domain), to_rawstr each
            // in order, rawstr_concat (wordcount evidence)
            // an instance operand rode as a rawstr pointer: rawstr_concat
            // read the instance block as a string (SIGSEGV)
            refuse_instance_operand(&e.get(1), "str concatenation");
            refuse_instance_operand(&e.get(2), "str concatenation");
            // `s + None`: the literal rode as a null rawstr pointer
            refuse_none_operand(&e.get(1), "str concatenation");
            refuse_none_operand(&e.get(2), "str concatenation");
            let _ = slot_f;
            let pause_lhs = e.get(1).head() == "subscript"
                && is_str_expr(&e.get(1))
                && PENDING_PAIR.with(|p| p.borrow().is_none());
            if pause_lhs {
                PENDING_PAIR.with(|p| *p.borrow_mut() = Some(String::new()));
                COMPARE_VIEW.with(|c| *c.borrow_mut() = true);
            }
            let mut lt = eval_expr(b, &e.get(1),
                &|n: &str| format!("@\"{}\"", n),
                &|n: &str| format!("@\"{}\"", n), fslots);
            COMPARE_VIEW.with(|c| *c.borrow_mut() = false);
            let pause_rhs = !pause_lhs && e.get(2).head() == "subscript"
                && is_str_expr(&e.get(2))
                && PENDING_PAIR.with(|p| p.borrow().is_none());
            if pause_rhs {
                PENDING_PAIR.with(|p| *p.borrow_mut() = Some(String::new()));
                COMPARE_VIEW.with(|c| *c.borrow_mut() = true);
            }
            let mut rt = eval_expr(b, &e.get(2),
                &|n: &str| format!("@\"{}\"", n),
                &|n: &str| format!("@\"{}\"", n), fslots);
            COMPARE_VIEW.with(|c| *c.borrow_mut() = false);
            let (lref, lpy) = pystr_of(b, &lt);
            let mut lr = if lpy { to_raw(b, lt.clone()) } else { lref };
            let (rref, rpy) = pystr_of(b, &rt);
            let mut rr = if pause_rhs { String::new() }
                else if rpy { to_raw(b, rt.clone()) } else { rref };
            if pause_lhs {
                let pair = PENDING_PAIR.with(|p| p.borrow_mut().take())
                    .unwrap_or_else(|| bail("concat char pair"));
                if !pair.is_empty() {
                    let ev1 = b.nx();
                    b.line(format!(
                        "  %\"{}\" = extractvalue {{i8*, i64}} {}, 0", ev1, pair));
                    let ev2 = b.nx();
                    b.line(format!(
                        "  %\"{}\" = extractvalue {{i8*, i64}} {}, 1", ev2, pair));
                    let ch = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"rawstr_char1\"(i8* %\"{}\", i64 %\"{}\")",
                        ch, ev1, ev2));
                    TEMP_STRS.with(|t| t.borrow_mut().push(format!("%\"{}\"", ch)));
                    lt = Typed::Str(format!("%\"{}\"", ch));
                }
                lr = to_raw(b, lt.clone());
            }
            if pause_rhs {
                let pair = PENDING_PAIR.with(|p| p.borrow_mut().take())
                    .unwrap_or_else(|| bail("concat char pair"));
                if !pair.is_empty() {
                    let ev1 = b.nx();
                    b.line(format!(
                        "  %\"{}\" = extractvalue {{i8*, i64}} {}, 0", ev1, pair));
                    let ev2 = b.nx();
                    b.line(format!(
                        "  %\"{}\" = extractvalue {{i8*, i64}} {}, 1", ev2, pair));
                    let ch = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"rawstr_char1\"(i8* %\"{}\", i64 %\"{}\")",
                        ch, ev1, ev2));
                    TEMP_STRS.with(|t| t.borrow_mut().push(format!("%\"{}\"", ch)));
                    rt = Typed::Str(format!("%\"{}\"", ch));
                }
                rr = to_raw(b, rt.clone());
            }
            let cc = b.nx();
            b.line(format!(
                "  %\"{}\" = call i8* @\"rawstr_concat\"(i8* {}, i8* {})",
                cc, lr, rr));
            // P9: the lpy/rpy suppression is PER-SIDE - a paused operand
            // is the SSA view struct (not a heap temp, must not free),
            // but the OTHER side's coercion temp still dies here
            // (json_quote evidence: the const's pystr_to_rawstr leaked
            // under the old !pause_any gate)
            let ltemp = (lpy && !pause_lhs)
                || TEMP_STRS.with(|t| t.borrow().iter().any(|r| r == &lr));
            let rtemp = (rpy && !pause_rhs)
                || TEMP_STRS.with(|t| t.borrow().iter().any(|r| r == &rr));
            // P9: the Python twin frees in TWO passes inside the raw
            // arm (raw_arm: both-pyo shapes take the pyobj path
            // instead) - pass 1: coerced temps (the pystr coercions
            // and char1 views), operand order; pass 2: owned
            // expression temps (concat results / slices / str-gets
            // registered at their produce sites), operand order
            let raw_arm = !(matches!(lt, Typed::Pyo(_))
                && matches!(rt, Typed::Pyo(_)));
            for (r, is_temp) in [(&lr, ltemp), (&rr, rtemp)] {
                if raw_arm && is_temp {
                    CONCAT_TEMPS
                        .with(|t| t.borrow_mut().retain(|x| x != r));
                    b.silent();
                    b.line(format!("  call void @\"rawstr_free\"(i8* {})", r));
                }
            }
            TEMP_STRS.with(|t| t.borrow_mut().retain(|r| r != &lr && r != &rr));
            for ov in [&lr, &rr] {
                let ct = CONCAT_TEMPS
                    .with(|t| t.borrow().iter().any(|x| x == ov));
                if raw_arm && ct {
                    CONCAT_TEMPS
                        .with(|t| t.borrow_mut().retain(|x| x != ov));
                    b.silent();
                    b.line(format!(
                        "  call void @\"rawstr_free\"(i8* {})", ov));
                }
            }
            if raw_arm {
                CONCAT_TEMPS
                    .with(|t| t.borrow_mut().push(format!("%\"{}\"", cc)));
            }
            Typed::Str(format!("%\"{}\"", cc))
        }
        "+" | "-" | "*" | "/" | "//" | "%" => {
            // the None literal as either operand ('a' * None, s + None,
            // '%d' % None): to_pyobj answered a null box for it, and
            // the call read it (pyobj_mul, pyobj_mod)
            refuse_none_operand(&e.get(1), "a binary operand");
            refuse_none_operand(&e.get(2), "a binary operand");
            let lt = eval_expr(b, &e.get(1), slot_i, slot_f, fslots);
            let rt = eval_expr(b, &e.get(2), slot_i, slot_f, fslots);
            let op = e.head();
            if matches!(lt, Typed::Pyo(_) | Typed::PStr(_))
                || matches!(rt, Typed::Pyo(_) | Typed::PStr(_)) {
                // an instance operand was boxed as a string (to_pyobj):
                // `ys * c` crashed in pyobj_mul
                refuse_instance_operand(&e.get(1), "dynamic operand");
                refuse_instance_operand(&e.get(2), "dynamic operand");
                let l = to_pyobj(b, lt);
                let r = to_pyobj(b, rt);
                let f = match op {
                    "+" => "pyobj_add", "-" => "pyobj_sub", "*" => "pyobj_mul",
                    "/" => "pyobj_truediv", "//" => "pyobj_floordiv",
                    "%" => "pyobj_mod", _ => bail("dynamic op"),
                };
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"{}\"({{i32, i8*}}* {}, {{i32, i8*}}* {})",
                    c, f, l, r));
                return Typed::Pyo(format!("%\"{}\"", c));
            }
            // float plane: promote int side
            if matches!(lt, Typed::F64(_)) || matches!(rt, Typed::F64(_)) {
                let l = to_f64(b, lt);
                let r = to_f64(b, rt);
                if op == "/" {
                    let rtxt = r.clone();
                    b.fzero_check(&rtxt);
                    let d = b.nx();
                    b.line(format!("  %\"{}\" = fdiv double {}, {}", d, l, r));
                    return Typed::F64(format!("%\"{}\"", d));
                }
                let instr = match op { "+" => "fadd", "-" => "fsub",
                                       "*" => "fmul", _ => bail("float op") };
                let v = b.nx();
                b.line(format!("  %\"{}\" = {} double {}, {}", v, instr, l, r));
                return Typed::F64(format!("%\"{}\"", v));
            }
            let (l, r) = match (lt, rt) {
                (Typed::I64(a), Typed::I64(b)) => (a, b),
                _ => bail("mixed"),
            };
            match op {
                "+" => { let v = b.checked_addsub(&l, &r, "+"); Typed::I64(v) }
                "-" => { let v = b.checked_addsub(&l, &r, "-"); Typed::I64(v) }
                "*" => { let v = b.checked_mul(&l, &r); Typed::I64(v) }
                "%" => { let v = b.py_mod(&l, &r); Typed::I64(v) }
                "//" => { let v = b.py_floordiv(&l, &r); Typed::I64(v) }
                "/" => {
                    // int / int is Python float division: INT zero check
                    // (icmp eq), then sitofp both, fdiv (spectral evidence)
                    b.zero_check(&r);
                    let lf = to_f64_ref(b, &l);
                    let rf = to_f64_ref(b, &r);
                    let d = b.nx();
                    b.line(format!("  %\"{}\" = fdiv double {}, {}", d, lf, rf));
                    Typed::F64(format!("%\"{}\"", d))
                }
                _ => bail("op"),
            }
        }
        _ => bail(&format!("eval expr: {:?}", e)),
    }
}

fn to_f64(b: &mut FnB, t: Typed) -> String {
    match t {
        Typed::F64(s) => s,
        Typed::I64(s) => to_f64_ref(b, &s),
        Typed::Str(_) | Typed::PStr(_) => bail("str where float expected"),
        Typed::Pyo(r) => {
            let u = b.nx();
            b.line(format!(
                "  %\"{}\" = call double @\"unbox_float\"({{i32, i8*}}* {})", u, r));
            format!("%\"{}\"", u)
        }
        Typed::Inst(_) => bail("inst where float expected"),
        Typed::Bool(_) => bail(&format!("bool where float expected in {}",
            CUR_FN.with(|f| f.borrow().clone()))),
    }
}

// str operand -> (pystr ref or raw ref); consts build create_str,
// str(int) builds create_int + pyobj_str_conv (wordcount evidence)
// force a str-typed value to a raw i8* ref (to_rawstr when pystr)
fn eval_list_comp(b: &mut FnB, e: &Val, slot_i: &dyn Fn(&str) -> String,
                  slot_f: &dyn Fn(&str) -> String,
                  fslots: &[String]) -> Typed {
    let out = b.nx();
    b.line(format!("  %\"{}\" = call {{i32, i8*}}* @\"create_list\"()", out));
    // mirror of _push_comprehension_scope: a target shadowing a dynamic
    // slot keeps the enclosing value (loaded here, stored back below)
    let mut scope: Vec<(String, String)> = Vec::new();
    let mut fresh_targets: Vec<String> = Vec::new();
    let mut active_pushed: usize = 0;
    for gen in e.get(2).items() {
        for tname in comp_targets(&gen.get(0)) {
            let was_live = is_py(&tname) && !is_comp_dead(&tname);
            if !was_live && !fresh_targets.contains(&tname) {
                fresh_targets.push(tname.clone());
            }
            if scope.iter().any(|(n, _)| n == &tname) { continue; }
            if was_live {
                let sv = b.nx();
                b.line(format!(
                    "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}", sv, py_slot(&tname)));
                scope.push((tname, sv));
            } else if !is_py(&tname) && (is_declared(&tname) || global_ty_of(&tname).is_some()
                || target_slot_taken(&tname, "pyobj")) {
                // a module-level typed name too, inside a function: the
                // target used to be bound straight into the module slot
                // (`x = 5` and `[x for x in xs]` in a function answered
                // with the last element for x afterwards). Any other
                // slot of the function counts as well - a list / dict /
                // Json / buffer local used to get a second `"x"` alloca
                bail(&format!("comprehension target {} shadows a typed variable", tname));
            }
        }
    }
    for gen in e.get(2).items() {
        let target = gen.get(0);
        // one name, or a tuple target (`[n for n, s in rows]`): mirror
        // of _bind_comprehension_target, which binds each name from the
        // boxed element's fields
        let targets: Vec<String> = comp_targets(&target);
        let iter_node = gen.get(1);
        refuse_bound_loop_head(&iter_node);
        let conds = gen.get(2).items();
        let is_range = iter_node.head() == "call"
            && iter_node.get(1).head() == "name"
            && iter_node.get(1).get(1).str_of() == "range";
        let idxn = entry_alloca(b, "lc_i", "int");
        // a range walks its own counter: the constant step it advances
        // by (None = the implicit +1). The old copy read only the last
        // argument ([q for q in range(2, 10)] started at 0)
        let mut range_step: Option<i64> = None;
        // (keys ref, fixed bound, dict shape, iterated object). A range
        // iterates a fixed bound; anything else walks a key list whose
        // length is read every iteration under the dict shape watch
        // (mirror of _capture_dict_shape / _watch_dict_shape).
        let (keys, fixed_total, dc, du, de, src) = if is_range {
            let rargs = iter_node.get(2).items();
            if rargs.is_empty() || rargs.len() > 3 { bail("list comp range arity"); }
            let mut vals = Vec::new();
            for a in &rargs {
                let sv = eval_expr(b, a, slot_i, slot_f, fslots);
                let Typed::I64(v) = sv else { bail("list comp range") };
                vals.push(v);
            }
            let (start, total) = match vals.len() {
                1 => ("0".to_string(), vals[0].clone()),
                _ => (vals[0].clone(), vals[1].clone()),
            };
            if vals.len() == 3 {
                match vals[2].trim().parse::<i64>() {
                    Ok(0) => bail("range() arg 3 must not be zero"),
                    Ok(1) => {}
                    Ok(c) => range_step = Some(c),
                    Err(_) => bail("list comp range: run-time step"),
                }
            }
            b.silent();
            b.line(format!("  store i64 {}, i64* %\"{}\"", start, idxn));
            (String::new(), total, String::new(), String::new(), String::new(),
             String::new())
        } else {
            b.silent();
            b.line(format!("  store i64 0, i64* %\"{}\"", idxn));
            let iv = eval_expr(b, &iter_node, slot_i, slot_f, fslots);
            let iter = to_pyobj_expr(b, &iter_node, iv);
            let keys = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_iter_keys\"({{i32, i8*}}* {})",
                keys, iter));
            let dc = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"pyobj_dict_count\"({{i32, i8*}}* {})", dc, iter));
            let du = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"pyobj_dict_used\"({{i32, i8*}}* {})", du, iter));
            let de = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"pyobj_dict_entries_bits\"({{i32, i8*}}* {})", de, iter));
            (format!("%\"{}\"", keys), String::new(), dc, du, de, iter)
        };
        let cond_lbl = b.uniq_label("lc_cond");
        let cond_b = b.add_block(&cond_lbl);
        let body_lbl = b.uniq_label("lc_body");
        let body_b = b.add_block(&body_lbl);
        let done_lbl = b.uniq_label("lc_done");
        let done_b = b.add_block(&done_lbl);
        b.silent();
        b.line(format!("  br label %\"{}\"", cond_lbl));
        b.pos(cond_b);
        let total = if fixed_total.is_empty() {
            let dw = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"pyobj_dict_watch\"({{i32, i8*}}* {}, i64 %\"{}\", i64 %\"{}\", i64 %\"{}\")",
                dw, src, dc, du, de));
            let w_size = b.nx();
            b.line(format!("  %\"{}\" = icmp eq i64 %\"{}\", 1", w_size, dw));
            b.overflow_check(&format!("%\"{}\"", w_size),
                "RuntimeError: dictionary changed size during iteration");
            let w_churn = b.nx();
            b.line(format!("  %\"{}\" = icmp eq i64 %\"{}\", 2", w_churn, dw));
            b.overflow_check(&format!("%\"{}\"", w_churn),
                "RuntimeError: dictionary modified during iteration");
            let len = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"list_length\"({{i32, i8*}}* {})", len, keys));
            format!("%\"{}\"", len)
        } else { fixed_total };
        let cur = b.nx();
        b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", cur, idxn));
        let more = b.nx();
        // a negative constant step counts down (counter > stop)
        let cmp = if range_step.map(|c| c < 0).unwrap_or(false) { "sgt" } else { "slt" };
        b.line(format!("  %\"{}\" = icmp {} i64 %\"{}\", {}", more, cmp, cur, total));
        b.silent();
        b.line(format!(
            "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", more, body_lbl, done_lbl));
        b.pos(body_b);
        let elem = if keys.is_empty() {
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 %\"{}\")", c, cur));
            format!("%\"{}\"", c)
        } else {
            let key = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 %\"{}\")", key, cur));
            let el = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"list_get\"({{i32, i8*}}* {}, {{i32, i8*}}* %\"{}\")",
                el, keys, key));
            format!("%\"{}\"", el)
        };
        for tname in &targets {
            COMP_ACTIVE.with(|a| a.borrow_mut().push(tname.clone()));
            active_pushed += 1;
        }
        if target.head() == "name" {
            let tname = &targets[0];
            if !is_py(tname) {
                reg_py(tname);
            }
            b.silent();
            b.line(format!(
                "  store {{i32, i8*}}* {}, {{i32, i8*}}** {}", elem, py_slot(tname)));
        } else {
            // mirror of the comprehension's tuple target: the element
            // list of the generic iteration behind the unpack's own gate
            let elems = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_unpack_keys\"({{i32, i8*}}* {})",
                elems, elem));
            let actual_n = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"pyobj_len_raw\"({{i32, i8*}}* %\"{}\")",
                actual_n, elems));
            let ne = b.nx();
            b.line(format!(
                "  %\"{}\" = icmp ne i64 %\"{}\", {}", ne, actual_n, targets.len()));
            b.unpack_check(&format!("%\"{}\"", ne), &format!("{}", targets.len()), &format!("%\"{}\"", actual_n));
            for (t_idx, tname) in targets.iter().enumerate() {
                let idx_obj = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 {})", idx_obj, t_idx));
                let field = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_subscript\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* %\"{}\")",
                    field, elems, idx_obj));
                if !is_py(tname) {
                    reg_py(tname);
                }
                b.silent();
                b.line(format!(
                    "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", field, py_slot(tname)));
            }
        }
        let keep_b = b.cur;
        let skip_lbl = b.uniq_label("lc_skip");
        let skip_b = b.add_block(&skip_lbl);
        let emit_lbl = b.uniq_label("lc_emit");
        let emit_b = b.add_block(&emit_lbl);
        // each condition is evaluated in the block the previous one fell
        // through to (a second `if` is `if c1 and c2`, in order). The next
        // test's block is registered before the condition: the Python twin
        // appends it after converting the condition and before its
        // truthiness blocks.
        for (n, cond) in conds.iter().enumerate() {
            let last = n + 1 == conds.len();
            // the true edge goes on to the next test, or to the append
            let (next_lbl, next_b) = if last {
                (emit_lbl.clone(), None)
            } else {
                let l = b.uniq_label("lc_test");
                (l.clone(), Some(b.add_block(&l)))
            };
            let c = emit_cond(b, cond);
            b.silent();
            b.line(format!(
                "  br i1 {}, label %\"{}\", label %\"{}\"", c, next_lbl, skip_lbl));
            if let Some(nb) = next_b { b.pos(nb); }
        }
        if b.cur == keep_b {
            let term = b.blocks[b.cur].1.last().map(|l| {
                let l = l.trim_start();
                l.starts_with("br ") || l.starts_with("ret ") || l == "unreachable"
            }).unwrap_or(false);
            if !term {
                b.silent();
                b.line(format!("  br label %\"{}\"", emit_lbl));
            }
        }
        b.pos(emit_b);
        let rv = eval_expr(b, &e.get(1), slot_i, slot_f, fslots);
        let r = to_pyobj(b, rv);
        let ap = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"list_append\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {})",
            ap, out, r));
        b.silent();
        b.line(format!("  br label %\"{}\"", skip_lbl));
        b.pos(skip_b);
        let il = b.nx();
        b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", il, idxn));
        let next = b.nx();
        let step_txt = range_step.map(|c| c.to_string()).unwrap_or_else(|| "1".to_string());
        b.line(format!("  %\"{}\" = add i64 %\"{}\", {}", next, il, step_txt));
        b.silent();
        b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", next, idxn));
        b.silent();
        b.line(format!("  br label %\"{}\"", cond_lbl));
        b.pos(done_b);
    }
    // mirror of _pop_comprehension_scope
    for (tname, sv) in scope.iter() {
        b.silent();
        b.line(format!(
            "  store {{i32, i8*}}* %\"{}\", {{i32, i8*}}** {}", sv, py_slot(tname)));
    }
    COMP_ACTIVE.with(|a| {
        let mut v = a.borrow_mut();
        let keep = v.len().saturating_sub(active_pushed);
        v.truncate(keep);
    });
    let in_fn = IN_FN.with(|v| *v.borrow());
    for tname in fresh_targets {
        if in_fn {
            FN_COMP_DEAD.with(|d| {
                let mut v = d.borrow_mut();
                if !v.contains(&tname) { v.push(tname); }
            });
        } else {
            MOD_COMP_DEAD.with(|d| {
                let mut v = d.borrow_mut();
                if !v.contains(&tname) { v.push(tname); }
            });
        }
    }
    Typed::Pyo(format!("%\"{}\"", out))
}

// names bound by a comprehension generator: one, or the parts of a tuple
// target (mirror of _comp_target_names for one generator)
fn comp_targets(target: &Val) -> Vec<String> {
    if target.head() == "name" {
        vec![target.get(1).str_of()]
    } else if target.head() == "tuple" {
        target.get(1).items().iter().map(|v| v.get(1).str_of()).collect()
    } else { bail("list comp target"); }
}

fn eval_isinstance(b: &mut FnB, e: &Val, slot_i: &dyn Fn(&str) -> String,
                   slot_f: &dyn Fn(&str) -> String,
                   fslots: &[String]) -> Typed {
    let args = e.get(2).items();
    if args.len() != 2 { bail("isinstance arity"); }
    let type_node = &args[1];
    let names: Vec<String> = if type_node.head() == "name" {
        vec![type_node.get(1).str_of()]
    } else if type_node.head() == "tuple" {
        let mut out = Vec::new();
        for v in type_node.get(1).items() {
            if v.head() != "name" { bail("isinstance type tuple element"); }
            out.push(v.get(1).str_of());
        }
        out
    } else { bail("isinstance type") };
    let mut tags = std::collections::BTreeSet::new();
    let mut classes = Vec::new();
    for n in names {
        let ts: &[i32] = match n.as_str() {
            "int" => &[0, 3], "float" => &[1], "str" | "bytes" | "bytearray" => &[2],
            "bool" => &[3], "list" => &[4], "tuple" => &[9], "dict" => &[5],
            "set" => &[8], _ => &[],
        };
        if ts.is_empty() && !is_class(&n) { bail("isinstance unknown type"); }
        for t in ts { tags.insert(*t); }
        if is_class(&n) { classes.push(n); }
    }
    if tags.is_empty() && classes.is_empty() { bail("isinstance type names"); }
    let vv = eval_expr(b, &args[0], slot_i, slot_f, fslots);
    // an Inst ref is a typed instance or a raw container (dict, Json).
    // The twin answers for those statically; boxing the raw pointer here
    // read a builtin tag (or a class id) out of the object's first field
    // and answered False for every user class.
    if matches!(vv, Typed::Inst(_)) {
        bail("isinstance on a typed instance or a raw container");
    }
    let value = to_pyobj(b, vv);
    let pred = b.blocks[b.cur].0.clone();
    let nonnull = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp ne {{i32, i8*}}* {}, null", nonnull, value));
    let tags_lbl = b.uniq_label("isa_tags");
    let tags_b = b.add_block(&tags_lbl);
    let merge_lbl = b.uniq_label("isa_merge");
    let merge_b = b.add_block(&merge_lbl);
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", nonnull, tags_lbl, merge_lbl));
    b.pos(tags_b);
    let mut result = "0".to_string();
    for tag in tags {
        let gp = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* {}, i32 0, i32 0",
            gp, value));
        let tv = b.nx();
        b.line(format!("  %\"{}\" = load i32, i32* %\"{}\"", tv, gp));
        let m = b.nx();
        b.line(format!("  %\"{}\" = icmp eq i32 %\"{}\", {}", m, tv, tag));
        let or = b.nx();
        b.line(format!("  %\"{}\" = or i1 {}, %\"{}\"", or, result, m));
        result = format!("%\"{}\"", or);
    }
    for cls in classes {
        let cid = b.nx();
        b.line(format!(
            "  %\"{}\" = call i64 @\"pyobj_instance_cid\"({{i32, i8*}}* {})", cid, value));
        let m = b.nx();
        b.line(format!(
            "  %\"{}\" = icmp eq i64 %\"{}\", {}", m, cid, class_cid(&cls)));
        let or = b.nx();
        b.line(format!("  %\"{}\" = or i1 {}, %\"{}\"", or, result, m));
        result = format!("%\"{}\"", or);
    }
    b.silent();
    b.line(format!("  br label %\"{}\"", merge_lbl));
    b.pos(merge_b);
    let ph = b.nx();
    b.line(format!(
        "  %\"{}\" = phi  i1 [{}, %\"{}\"], [0, %\"{}\"]",
        ph, result, tags_lbl, pred));
    Typed::Bool(format!("%\"{}\"", ph))
}

fn raw_str_list_expr(e: &Val) -> bool {
    match e.head() {
        "name" => {
            let n = e.get(1).str_of();
            FN_L.with(|f| f.borrow().iter().any(|(k, t)| k == &n && t == "str"))
                || LST_SLOTS.with(|f| f.borrow().iter().any(|k| k == &n))
                    && lst_elem_ty(&n) == "str"
        }
        "attribute" if e.get(1).head() == "name" => {
            let bn = e.get(1).get(1).str_of();
            let fld = e.get(2).str_of();
            fn_ty_of(&bn).and_then(|c| class_fields(&c))
                .and_then(|fs| fs.into_iter().find(|(f, _)| f == &fld))
                .map(|(_, t)| t == "list:str").unwrap_or(false)
        }
        "list" => FN_RET.with(|r| r.borrow().as_str() == "list:str")
            && !e.get(1).items().is_empty()
            && e.get(1).items().iter().all(is_str_expr),
        "call" => {
            let target = if e.get(1).head() == "name" {
                e.get(1).get(1).str_of()
            } else if e.get(1).head() == "attribute"
                && e.get(1).get(1).head() == "name" {
                let bn = e.get(1).get(1).get(1).str_of();
                match fn_ty_of(&bn) {
                    Some(c) => format!("{}__{}", c, e.get(1).get(2).str_of()),
                    None => return false,
                }
            } else { return false; };
            FN_SIGS.with(|s| s.borrow().iter()
                .any(|(n, _, r)| n == &target && r == "list:str"))
        }
        _ => false,
    }
}

fn emit_raw_str_list(b: &mut FnB, e: &Val) -> String {
    let c = b.nx();
    b.line(format!("  %\"{}\" = call i8* @\"rawlist_new\"(i64 8)", c));
    let fs = F_SLOTS.with(|f| f.borrow().clone());
    for el in e.get(1).items() {
        let v = eval_mod(b, &el, &fs);
        let r = to_raw(b, v);
        let p = b.nx();
        b.line(format!(
            "  %\"{}\" = call i64 @\"rawlist_str_push\"(i8* %\"{}\", i8* {})",
            p, c, r));
    }
    format!("%\"{}\"", c)
}

fn emit_raw_str_list_via_pylist(b: &mut FnB, e: &Val) -> String {
    let c = b.nx();
    b.line(format!("  %\"{}\" = call {{i32, i8*}}* @\"create_list\"()", c));
    for el in e.get(1).items() {
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_mod(b, &el, &fs);
        let obj = to_pyobj_expr(b, &el, v);
        let ap = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"list_append\"({{i32, i8*}}* %\"{}\", {{i32, i8*}}* {})",
            ap, c, obj));
    }
    let r = b.nx();
    b.line(format!(
        "  %\"{}\" = call i8* @\"pylist_to_rawlist_str\"({{i32, i8*}}* %\"{}\")",
        r, c));
    format!("%\"{}\"", r)
}

// A typed list that is not a str list (those are raw_str_list_expr):
// the name holds one, so boxing it goes through the list converters like
// the Python twin's _box. Without this the raw pointer fell through to
// the rawstr converter and the list was read as a string.
fn raw_other_list_expr(e: &Val) -> Option<String> {
    if e.head() != "name" { return None; }
    let n = e.get(1).str_of();
    if raw_str_list_expr(e) { return None; }
    let local = FN_L.with(|f| f.borrow().iter()
        .find(|(k, _)| k == &n).map(|(_, t)| t.clone()));
    let module = LST_SLOTS.with(|s| s.borrow().iter().any(|k| k == &n))
        .then(|| lst_elem_ty(&n));
    local.or(module)
}

fn raw_dict_expr_tag(e: &Val) -> Option<&'static str> {
    if e.head() != "name" { return None; }
    let n = e.get(1).str_of();
    let is_local = FN_D.with(|d| d.borrow().iter().any(|k| k == &n));
    let is_mod = !has_fn_slot(&n)
        && DCT_SLOTS.with(|d| d.borrow().iter().any(|k| k == &n));
    if !is_local && !is_mod { return None; }
    if dct_val_is_json(&n) {
        bail("cannot box dict[str, Json] into a dynamic value");
    }
    match (dct_key_ty(&n).as_str(), dct_val_ty(&n).as_str()) {
        ("int", "int") => Some("rawdict_to_pydict_ii"),
        ("int", "float") => Some("rawdict_to_pydict_if"),
        ("str", "int") => Some("rawdict_to_pydict_si"),
        ("str", "float") => Some("rawdict_to_pydict_sf"),
        ("str", "str") => Some("rawdict_to_pydict_ss"),
        (k, v) => bail(&format!("cannot box typed dict[{}, {}]", k, v)),
    }
}

fn inst_cls_of_expr(e: &Val) -> Option<String> {
    match e.head() {
        "name" => {
            let n = e.get(1).str_of();
            fn_ty_of(&n).or_else(|| if has_fn_slot(&n) { None } else { global_ty_of(&n) })
        }
        "call" if e.get(1).head() == "name" => {
            let cn = e.get(1).get(1).str_of();
            if is_class(&cn) && !is_dyn_class(&cn) {
                return Some(cn);
            }
            FN_SIGS.with(|s| s.borrow().iter()
                .find(|(k, _, _)| k == &cn)
                .and_then(|(_, _, r)| r.strip_prefix("inst:").map(str::to_string)))
        }
        "call" if e.get(1).head() == "attribute" && e.get(1).get(1).head() == "name" => {
            let bn = e.get(1).get(1).get(1).str_of();
            let cls = fn_ty_of(&bn)
                .or_else(|| if has_fn_slot(&bn) { None } else { global_ty_of(&bn) })?;
            let target = format!("{}__{}", cls, e.get(1).get(2).str_of());
            FN_SIGS.with(|s| s.borrow().iter()
                .find(|(k, _, _)| k == &target)
                .and_then(|(_, _, r)| r.strip_prefix("inst:").map(str::to_string)))
        }
        _ => None,
    }
}

/// The class of a user-class INSTANCE expression, for the places a value
/// of another kind is required. An instance rides as a plain i8* - the
/// type a rawstr rides as too - so every arm that takes a `Typed::Inst`
/// as a string reads its block as one (`c + s`, `s = c`, `int(c)`,
/// `str(c)`: SIGSEGV). The typed value alone cannot tell them apart; the
/// node can. None for everything that is not an instance.
fn instance_class_of(e: &Val) -> Option<String> {
    if let Some(cls) = inst_cls_of_expr(e) {
        return Some(cls);
    }
    if e.head() == "attribute" {
        // a class-typed field read: a.inner
        let bn = e.get(1).get(1).str_of();
        let fld = e.get(2).str_of();
        return fn_ty_of(&bn)
            .or_else(|| if has_fn_slot(&bn) { None } else { global_ty_of(&bn) })
            .and_then(|c| class_fields(&c))
            .and_then(|fs| fs.into_iter().find(|(f, _)| f == &fld))
            .map(|(_, t)| t)
            .filter(|t| is_class(t));
    }
    None
}

/// The None literal in an operand position where the typed planes refuse
/// it at compile time (`len(None)`, `int(None)`, `'a' * None`,
/// `for x in None`: `_refuse_none_node` / `_refuse_none_binop`): refused
/// here instead of bytes that crash. It used to become a null box (or a
/// null i8*), and the call read it - rawstr_parse_float(i8* null),
/// pyobj_mul(box, null), pyobj_iter_keys(null). The typed planes answer
/// CPython's TypeError at compile time; this plane bails.
fn refuse_none_operand(e: &Val, what: &str) {
    if is_none_literal(e) {
        // at module level no function is current
        let scope = CUR_FN.with(|f| f.borrow().clone());
        let scope = if scope.is_empty() { "the module".to_string() } else { scope };
        bail(&format!("{} with the None literal in {}", what, scope));
    }
}

/// `None` written in the source (`_is_none_node` on the typed planes).
/// Tested on the IR node, as they test it: a value that merely answers
/// a null is not the literal.
fn is_none_literal(e: &Val) -> bool {
    e.head() == "const" && matches!(e.get(1), Val::Null)
}

/// An instance operand where the typed planes refuse one too (`'C' + 1`,
/// `int(c)`): refused here instead of bytes that crash. The typed planes
/// answer CPython's TypeError at compile time; this plane bails.
fn refuse_instance_operand(e: &Val, what: &str) {
    if let Some(cls) = instance_class_of(e) {
        bail(&format!("{} with a '{}' instance in {}", what, cls,
            CUR_FN.with(|f| f.borrow().clone())));
    }
}

fn is_json_expr(e: &Val) -> bool {
    match e.head() {
        "name" => {
            let n = e.get(1).str_of();
            FN_JSON.with(|j| j.borrow().iter().any(|k| k == &n))
                || (!has_fn_slot(&n)
                    && JSON_SLOTS.with(|j| j.borrow().iter().any(|k| k == &n)))
        }
        "call" if e.get(1).head() == "name" => {
            let cn = e.get(1).get(1).str_of();
            matches!(cn.as_str(), "json_list" | "json_dict")
                || FN_SIGS.with(|s| s.borrow().iter()
                    .any(|(k, _, r)| k == &cn && r == "json"))
        }
        _ => false,
    }
}

fn to_pyobj_expr(b: &mut FnB, e: &Val, v: Typed) -> String {
    if let Typed::Pyo(r) | Typed::PStr(r) = v {
        return r;
    }
    // an empty dict literal is an empty dict box (py: create_dict).
    // eval_expr answers it as a raw dict (Typed::Inst), which to_pyobj
    // boxes as a rawstr: `d[{}] = 2` printed {'': 2}, `[{}]` printed
    // [''], `f({})` printed an empty line, `{} in d` answered False
    if is_empty_dict_literal(e) {
        if let Typed::Inst(_) = v {
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"create_dict\"()", c));
            return format!("%\"{}\"", c);
        }
    }
    if raw_str_list_expr(e) {
        let r = match v {
            Typed::Inst(r) | Typed::Str(r) => r,
            other => bail(&format!("raw list object conversion in {}: {:?} / {:?}",
                CUR_FN.with(|f| f.borrow().clone()), e, other)),
        };
        let l = b.nx();
        b.line(format!("  %\"{}\" = call i64 @\"rawlist_len\"(i8* {})", l, r));
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"rawlist_str_to_pylist\"(i8* {}, i64 %\"{}\")",
            c, r, l));
        return format!("%\"{}\"", c);
    }
    if let Some(elem) = raw_other_list_expr(e) {
        if elem != "int" && elem != "float" {
            bail(&format!("boxing typed list[{}] into a dynamic value", elem));
        }
        let r = match v {
            Typed::Inst(r) | Typed::Str(r) => r,
            other => bail(&format!("typed list object conversion in {}: {:?} / {:?}",
                CUR_FN.with(|f| f.borrow().clone()), e, other)),
        };
        let l = b.nx();
        b.line(format!("  %\"{}\" = call i64 @\"rawlist_len\"(i8* {})", l, r));
        // float elements ride as bits: their own converter (as in _box)
        let conv = if elem == "float" { "rawlist_to_pylist_f64" } else { "rawlist_to_pylist" };
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"{}\"(i8* {}, i64 %\"{}\")",
            c, conv, r, l));
        return format!("%\"{}\"", c);
    }
    if let Some(conv) = raw_dict_expr_tag(e) {
        let r = match v {
            Typed::Inst(r) | Typed::Str(r) => r,
            other => bail(&format!("typed dict object conversion in {}: {:?} / {:?}",
                CUR_FN.with(|f| f.borrow().clone()), e, other)),
        };
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"{}\"(i8* {})", c, conv, r));
        return format!("%\"{}\"", c);
    }
    if let Some(cls) = inst_cls_of_expr(e) {
        let r = match v {
            Typed::Inst(r) | Typed::Str(r) => r,
            other => bail(&format!("instance object conversion in {}: {:?} / {:?}",
                CUR_FN.with(|f| f.borrow().clone()), e, other)),
        };
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_make_instance\"(i64 {}, i8* {})",
            c, class_cid(&cls), r));
        return format!("%\"{}\"", c);
    }
    if is_json_expr(e) {
        bail(&format!("cannot box Json value into a dynamic value in {}",
            CUR_FN.with(|f| f.borrow().clone())));
    }
    to_pyobj(b, v)
}

// the IR node of an empty dict literal (`{}`)
fn is_empty_dict_literal(e: &Val) -> bool {
    e.head() == "dict" && e.get(1).items().is_empty()
}

fn to_pyobj(b: &mut FnB, t: Typed) -> String {
    match t {
        Typed::Pyo(r) | Typed::PStr(r) => r,
        Typed::I64(r) => {
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 {})", c, r));
            format!("%\"{}\"", c)
        }
        Typed::Bool(r) => {
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"create_bool\"(i1 {})", c, r));
            format!("%\"{}\"", c)
        }
        Typed::F64(r) => {
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"create_float\"(double {})", c, r));
            format!("%\"{}\"", c)
        }
        Typed::Str(r) => {
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"rawstr_to_pystr\"(i8* {})", c, r));
            format!("%\"{}\"", c)
        }
        Typed::Inst(r) if r == "null" => r,
        Typed::Inst(r) => {
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call {{i32, i8*}}* @\"rawstr_to_pystr\"(i8* {})", c, r));
            format!("%\"{}\"", c)
        }
    }
}

// mirror of _mark_borrowed_str: these expression shapes hand back the
// DICT'S own entry of a str-valued dict - d[k], d.get(k, ...),
// d.setdefault(k, v). The dict keeps the buffer, so an assignment copies
// it (like a name) and a discarded statement result is never freed. Pop
// is not here: it hands over ownership of the removed entry.
fn borrows_dict_entry(e: &Val) -> bool {
    if e.head() == "subscript" && e.get(1).head() == "name" {
        return dct_val_ty(&e.get(1).get(1).str_of()) == "str";
    }
    if e.head() == "call" && e.get(1).head() == "attribute"
        && e.get(1).get(1).head() == "name" {
        let m = e.get(1).get(2).str_of();
        if m == "get" || m == "setdefault" {
            return dct_val_ty(&e.get(1).get(1).get(1).str_of()) == "str";
        }
    }
    false
}

fn to_raw_alias(b: &mut FnB, t: Typed, alias: bool) -> String {
    let r = to_raw(b, t);
    if !alias { return r; }
    let cp = b.nx();
    b.line(format!("  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
    format!("%\"{}\"", cp)
}

// The None literal rides as the ref "null". Where a str pointer is
// expected that is not a str but a null i8*: `return None` from a
// `-> str` function crashed and `g(None)` for `s: str` spun forever in
// rawstr_concat. The Python twin's _coerce refuses it at compile time.
fn none_as_str(r: &str) {
    if r == "null" { bail("None cannot be used as str"); }
}

#[track_caller]
/// The receiver of a str-method arm must be a str: a raw str, a pooled
/// str or a dynamic box (the latter is tag-checked at run time by
/// pystr_to_rawstr). A list or a scalar reaching here used to be read
/// as a rawstr - wrong bytes or a SIGSEGV - so it bails instead.
fn require_str_receiver(sv: &Typed, mname: &str) {
    if matches!(sv, Typed::Str(_) | Typed::PStr(_) | Typed::Pyo(_)) {
        return;
    }
    bail(&format!("str method '{}' on a non-str receiver in {}",
        mname, CUR_FN.with(|f| f.borrow().clone())));
}

fn to_raw(b: &mut FnB, t: Typed) -> String {
    // P9: an obj->rawstr coercion produces an owned fresh buffer; the
    // consuming concat frees it after copying. A PStr coercion stays
    // unregistered: Python kinds pystr values RAWSTR-with-pystr-value
    // and borrows them (STATUS P9 kind/vocabulary mapping)
    let is_obj = matches!(t, Typed::Pyo(_));
    // the None literal: a str slot is never None (its consumers read
    // the buffer) - the Python twin's _coerce refuses it at compile time
    if matches!(t, Typed::Str(ref r) | Typed::Inst(ref r)
                | Typed::PStr(ref r) | Typed::Pyo(ref r) if r == "null") {
        bail("None cannot be used as str");
    }
    match t {
        // the None literal rode on through here as a null i8* and the
        // rawstr shims dereferenced it ("abc".startswith(None):
        // SIGSEGV); the twin refuses the literal too. The wording is
        // the one the oracle's other None-as-str check uses.
        Typed::Inst(r) if r == "null" => bail(&format!(
            "None cannot be used as str in {}",
            CUR_FN.with(|f| f.borrow().clone()))),
        Typed::Str(r) | Typed::Inst(r) => r,
        Typed::PStr(r) | Typed::Pyo(r) => {
            let rr = b.nx();
            b.line(format!(
                "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* {})",
                rr, r));
            // P9: register only obj-domain coercions (see above)
            if is_obj {
                CONCAT_TEMPS.with(|t| {
                    t.borrow_mut().push(format!("%\"{}\"", rr))
                });
            }
            format!("%\"{}\"", rr)
        }
        other => bail(&format!("to_raw on non-str in {} at line {}: {:?}",
            CUR_FN.with(|f| f.borrow().clone()),
            std::panic::Location::caller().line(), other)),
    }
}

fn pystr_of(_b: &mut FnB, t: &Typed) -> (String, bool) {
    match t {
        Typed::PStr(r) | Typed::Pyo(r) => (r.clone(), true), // pystr: needs to_rawstr
        Typed::Str(r) | Typed::Inst(r) => (r.clone(), false), // already raw
        Typed::I64(_) => {
            // str(x) folded earlier; bare int -> create_int + conv
            bail(&format!("int in str expr in {}",
                CUR_FN.with(|f| f.borrow().clone())))
        }
        other => bail(&format!("str operand: {:?}", other)),
    }
}

fn to_f64_ref(b: &mut FnB, i64_ref: &str) -> String {
    let v = b.nx();
    b.line(format!("  %\"{}\" = sitofp i64 {} to double", v, i64_ref));
    format!("%\"{}\"", v)
}


// generic multi-arg print: per arg, eval then printf, " " between
// args, "\n" at the end; int -> %lld, float -> float_repr %s,
// str const -> %.*s with (len, gep) pair
fn conv_print(b: &mut FnB, st: &Val) {
    let fslots = F_SLOTS.with(|f| f.borrow().clone());
    let args = st.get(2).items();
    if args.is_empty() { bail("print arity"); }
    let n_args = args.len();
    for (ai, a) in args.iter().enumerate() {
        if a.head() == "const" && matches!(a.get(1), Val::Str(_)) {
            let text = a.get(1).str_of();
            let blen = text.len();
            let gname = add_str(&text);
            let g = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                g, blen + 1, blen + 1, gname));
            let fmt = add_str("%.*s");
            let fg = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr [5 x i8], [5 x i8]* @\"{}\", i32 0, i32 0",
                fg, fmt));
            let p = b.nx();
            b.line(format!(
                "  %\"{}\" = call i32 (i8*, ...) @\"printf\"(i8* %\"{}\", i64 {}, i8* %\"{}\")",
                p, fg, blen, g));
        } else {
            let v_typed = eval_mod(b, a, &fslots);
            let v_typed = match v_typed {
                // owned-read str exprs (attribute/slice heads) print via
                // a copy; a str-RETURNING CALL prints its temp directly,
                // no copy (probe p1: print(f("a")) bitcasts the call)
                Typed::Inst(r) if is_str_expr(a) && a.head() != "call" => {
                    let cp = b.nx();
                    b.line(format!("  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                    Typed::Str(format!("%\"{}\"", cp))
                }
                v => v,
            };
            match v_typed {
                Typed::I64(v) => {
                    let fmt = add_str("%lld");
                    let g = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr [5 x i8], [5 x i8]* @\"{}\", i32 0, i32 0",
                        g, fmt));
                    let p = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i32 (i8*, ...) @\"printf\"(i8* %\"{}\", i64 {})",
                        p, g, v));
                }
                Typed::F64(_) => {
                    let r = to_f64(b, v_typed);
                    let cr = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"float_repr\"(double {})", cr, r));
                    let fmt = add_str("%s");
                    let g = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr [3 x i8], [3 x i8]* @\"{}\", i32 0, i32 0",
                        g, fmt));
                    let p = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i32 (i8*, ...) @\"printf\"(i8* %\"{}\", i8* %\"{}\")",
                        p, g, cr));
                }
                Typed::PStr(_) => {
                    // pystr-typed arg: to_rawstr, then the %.*s shape
                    let r0 = match &v_typed { Typed::PStr(r) => r.clone(),
                                             _ => unreachable!() };
                    let rr = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* {})",
                        rr, r0));
                    let bc = b.nx();
                    b.line(format!(
                        "  %\"{}\" = bitcast i8* %\"{}\" to {{i64, i64, i8*, i64}}*", bc, rr));
                    let gl = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 0",
                        gl, bc));
                    let len = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i64, i64* %\"{}\"", len, gl));
                    let gd = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
                        gd, bc));
                    let data = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** %\"{}\"", data, gd));
                    let fmt = add_str("%.*s");
                    let fg = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr [5 x i8], [5 x i8]* @\"{}\", i32 0, i32 0",
                        fg, fmt));
                    let pr = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i32 (i8*, ...) @\"printf\"(i8* %\"{}\", i64 %\"{}\", i8* %\"{}\")",
                        pr, fg, len, data));
                }
                Typed::Inst(r) if is_str_expr(a) && a.head() == "call" => {
                    // a str-RETURNING METHOD call: its result is already
                    // a raw temp - print it directly, no copy (probe
                    // g11: .14 call -> .15 bitcast walk, mirror of the
                    // free-function shape p1)
                    let (len, data) = {
                        let bc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*",
                            bc, r));
                        let gl = b.nx();
                        b.line(format!(
                            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 0",
                            gl, bc));
                        let l2 = b.nx();
                        b.line(format!(
                            "  %\"{}\" = load i64, i64* %\"{}\"", l2, gl));
                        let gd = b.nx();
                        b.line(format!(
                            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
                            gd, bc));
                        let d2 = b.nx();
                        b.line(format!(
                            "  %\"{}\" = load i8*, i8** %\"{}\"", d2, gd));
                        (l2, d2)
                    };
                    let fmt = add_str("%.*s");
                    let fg = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr [5 x i8], [5 x i8]* @\"{}\", i32 0, i32 0",
                        fg, fmt));
                    let pr = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i32 (i8*, ...) @\"printf\"(i8* %\"{}\", i64 %\"{}\", i8* %\"{}\")",
                        pr, fg, len, data));
                }
                Typed::Inst(_) => bail("print instance"),
                Typed::Pyo(r) => {
                    // snapshot-view arguments arrive as boxed values
                    // (b[i] / b == s ride pyobj_subscript/pyobj_eq);
                    // Python prints them through pyobj_print
                    b.silent();
                    b.line(format!(
                        "  call void @\"pyobj_print\"({{i32, i8*}}* {})", r));
                }
                Typed::Bool(bv) => {
                    // Python prints True/False: the interned globals,
                    // selected on the i1, through printf %s
                    let tg = add_str("True");
                    let t = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr [5 x i8], [5 x i8]* @\"{}\", i32 0, i32 0",
                        t, tg));
                    let fg2 = add_str("False");
                    let f = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr [6 x i8], [6 x i8]* @\"{}\", i32 0, i32 0",
                        f, fg2));
                    let sel = b.nx();
                    b.line(format!(
                        "  %\"{}\" = select  i1 {}, i8* %\"{}\", i8* %\"{}\"",
                        sel, bv, t, f));
                    let fmt = add_str("%s");
                    let fg = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr [3 x i8], [3 x i8]* @\"{}\", i32 0, i32 0",
                        fg, fmt));
                    let pr = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i32 (i8*, ...) @\"printf\"(i8* %\"{}\", i8* %\"{}\")",
                        pr, fg, sel));
                }
                Typed::Str(r) => {
                    // str NAME arg: %.*s with (len field 0, data field 2)
                    let bc = b.nx();
                    b.line(format!(
                        "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*", bc, r));
                    let gl = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 0",
                        gl, bc));
                    let len = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i64, i64* %\"{}\"", len, gl));
                    let gd = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
                        gd, bc));
                    let data = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** %\"{}\"", data, gd));
                    let fmt = add_str("%.*s");
                    let fg = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr [5 x i8], [5 x i8]* @\"{}\", i32 0, i32 0",
                        fg, fmt));
                    let pr = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i32 (i8*, ...) @\"printf\"(i8* %\"{}\", i64 %\"{}\", i8* %\"{}\")",
                        pr, fg, len, data));
                }
            }
        }
        if ai + 1 < n_args {
            let sep = add_str(" ");
            let g = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr [2 x i8], [2 x i8]* @\"{}\", i32 0, i32 0",
                g, sep));
            let p = b.nx();
            b.line(format!(
                "  %\"{}\" = call i32 (i8*, ...) @\"printf\"(i8* %\"{}\")", p, g));
        }
    }
    // the end literal: "" prints nothing, any other literal is printed
    // byte for byte (every non-empty literal used to answer "\n": a
    // program printing `3!` printed `3`). With a '%' the text goes
    // through `%.*s` - the typed planes' _print_kw_literal: it is never
    // a format. Anything but a string literal is their refusal.
    let mut end_text = "\x0a".to_string();
    for kw in st.get(3).items().iter() {
        if kw.get(0).str_of() != "end" {
            continue;
        }
        if kw.get(1).head() != "const" || !matches!(kw.get(1).get(1), Val::Str(_)) {
            bail("print(end=...) takes a string literal");
        }
        end_text = kw.get(1).get(1).str_of();
    }
    if end_text.is_empty() {
        return;
    }
    let blen = end_text.len();
    let gname = add_str(&end_text);
    let g2 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
        g2, blen + 1, blen + 1, gname));
    if end_text.contains('%') {
        let fmt = add_str("%.*s");
        let fg = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr [5 x i8], [5 x i8]* @\"{}\", i32 0, i32 0",
            fg, fmt));
        let p2 = b.nx();
        b.line(format!(
            "  %\"{}\" = call i32 (i8*, ...) @\"printf\"(i8* %\"{}\", i64 {}, i8* %\"{}\")",
            p2, fg, blen, g2));
    } else {
        let p2 = b.nx();
        b.line(format!(
            "  %\"{}\" = call i32 (i8*, ...) @\"printf\"(i8* %\"{}\")", p2, g2));
    }
}

// dna[s:e] as a dict key: rawstr_slice_parts + a temp str_view
// struct (alloca hoisted to the function's entry) + bitcast to i8*
// dna[s:e] arrives as subscript(dna, slice(...)): unwrap to (base, slice)
// const str key in d.get("K", def): create_str, TAG CHECK pair
// (key_str_ok/key_str_err), unpack the pystr payload into a str_view,
// rawdict_str_get_or(dict, view, def)
// ---- pyobj boxed layer (jsonparse blueprint) ----

// classify a return expression's static type for untyped-ret inference
fn infer_ret_of(e: &Val, binds: &[(String, String)]) -> String {
    match e.head() {
        "const" => match &e.items()[1] {
            Val::Bool(_) => "bool".into(),
            Val::Int(_) => "int".into(),
            Val::Float(_) => "float".into(),
            Val::Str(_) => "str".into(),
            _ => "none".into(),
        },
        "name" => binds.iter().rev()
            .find(|(k, _)| k == &e.get(1).str_of())
            .map(|(_, t)| t.clone()).unwrap_or_else(|| "none".into()),
        "-" if e.items().len() == 2 => infer_ret_of(&e.get(1), binds),
        "+" | "-" | "*" | "**" | "/" | "//" | "%" => {
            let a = infer_ret_of(&e.get(1), binds);
            let b = infer_ret_of(&e.get(2), binds);
            if a == "pyobj" || b == "pyobj" { "pyobj".into() }
            else if a == "none" || b == "none" { "none".into() }
            else if e.head() == "/" { "float".into() }
            else if e.head() == "*"
                && ((a == "str" && (b == "int" || b == "bool"))
                    || (b == "str" && (a == "int" || a == "bool"))) {
                "str".into()
            } else if a == "str" || b == "str" {
                if a == b { "str".into() } else { "none".into() }
            } else if a == "float" || b == "float" { "float".into() }
            else { "int".into() }
        }
        "==" | "!=" | "<" | "<=" | ">" | ">=" | "not"
            | "in" | "not in" | "is" | "is not" => "bool".into(),
        "list" => {
            let items = e.get(1).items();
            let computed = items.iter().any(|el| el.head() != "const");
            if computed && !items.is_empty()
                && items.iter().all(|el| infer_ret_of(el, binds) == "str") {
                "list:str".into()
            } else { "pyobj".into() }
        }
        "dict" => "pyobj".into(),
        "call" => {
            let target = if e.get(1).head() == "name" {
                e.get(1).get(1).str_of()
            } else if e.get(1).head() == "attribute"
                && e.get(1).get(1).head() == "name" {
                let bn = e.get(1).get(1).get(1).str_of();
                let cls = binds.iter().rev()
                    .find(|(k, _)| k == &bn)
                    .map(|(_, t)| t.clone())
                    .filter(|t| is_class(t))
                    .or_else(|| fn_ty_of(&bn));
                match cls {
                    Some(c) => format!("{}__{}", c, e.get(1).get(2).str_of()),
                    None => String::new(),
                }
            } else { String::new() };
            if !target.is_empty() {
                let anno = ANNOTATED_RETS.with(|s| s.borrow().iter()
                    .find(|(n, _)| n == &target).map(|(_, r)| r.clone()));
                if let Some(r) = anno {
                    return if r.starts_with("inst:") { "inst".into() } else { r };
                }
            }
            if e.get(1).head() == "name" {
                let cn = e.get(1).get(1).str_of();
                if is_class(&cn) {
                    if is_dyn_class(&cn) { "pyobj".into() } else { "inst".into() }
                } else if PY_RETS.with(|r| r.borrow().iter().any(|x| x == &cn)) {
                    "pyobj".into()
                } else if cn == "len" {
                    "int".into()
                } else if matches!(cn.as_str(),
                    "chr" | "str" | "unescape" | "json_quote"
                    | "read_file" | "read_stdin" | "read_line" | "input") {
                    "str".into()
                } else {
                    "none".into()
                }
            } else if e.get(1).head() == "attribute"
                && matches!(e.get(1).get(2).str_of().as_str(), "to_str" | "join") {
                "str".into()
            } else {
                "none".into()
            }
        }
        _ => "none".into(),
    }
}

// pre-scan a function body for binding declarations + returns
fn infer_ret(body: &[Val], params: &[Val],
             annos: &[Val]) -> String {
    fn anno_to_bind(a: &Val) -> String {
        if matches!(a, Val::Null) { return "pyobj".into(); }
        if a.head() == "subscript" { return "list".into(); }
        let t = a.get(1).str_of();
        if t.is_empty() || is_obj_annotation(&t) { "pyobj".into() }
        else if t == "strbuf" { "buf".into() }
        else if t == "Json" { "json".into() }
        else if is_enum(&t) { "int".into() }
        else { t }
    }
    fn bind_var(binds: &mut Vec<(String, String)>, nm: String, ty: String) {
        if let Some((_, prev)) = binds.iter_mut().rev().find(|(k, _)| k == &nm) {
            if *prev != ty {
                *prev = "pyobj".into();
            }
        } else {
            binds.push((nm, ty));
        }
    }
    let mut binds: Vec<(String, String)> = Vec::new();
    for (p, a) in params.iter().zip(annos.iter()) {
        binds.push((p.str_of(), anno_to_bind(a)));
    }
    fn scan(stmts: &[Val], binds: &mut Vec<(String, String)>) -> Option<String> {
        fn merge(a: Option<String>, b: Option<String>) -> Option<String> {
            match (a, b) {
                (None, x) | (x, None) => x,
                (Some(x), Some(y)) => {
                    if x == "none" || y == "none" { Some("pyobj".into()) }
                    else if x == y { Some(x) }
                    else { Some("pyobj".into()) }
                }
            }
        }
        let mut found: Option<String> = None;
        for st in stmts.iter() {
            if !matches!(st, Val::List(_)) { continue; }
            match st.head() {
                "ann_assign" => {
                    if let Val::Str(nm) = st.get(1) {
                        binds.push((nm, anno_to_bind(&st.get(3))));
                    }
                }
                "assign" => {
                    if let Val::Str(nm) = st.get(1) {
                        let rh = st.get(2);
                        let t = match rh.head() {
                            "list" | "dict" => "pyobj".to_string(),
                            _ => infer_ret_of(&rh, binds),
                        };
                        if t != "none" {
                            bind_var(binds, nm, t);
                        } else if binds.iter().any(|(k, _)| k == &nm) {
                            bind_var(binds, nm, "pyobj".into());
                        }
                    }
                }
                "return" => {
                    let rt = if matches!(st.get(1), Val::Null) {
                        "none".into()
                    } else {
                        infer_ret_of(&st.get(1), binds)
                    };
                    found = merge(found, Some(rt));
                }
                "if" => {
                    let r = scan(&st.get(2).items(), binds);
                    found = merge(found, r);
                    let r2 = scan(&st.get(3).items(), binds);
                    found = merge(found, r2);
                }
                "while" => {
                    let r = scan(&st.get(2).items(), binds);
                    found = merge(found, r);
                }
                "for" => {
                    let r = scan(&st.get(3).items(), binds);
                    found = merge(found, r);
                }
                "match" => {
                    for c in st.get(2).items() {
                        if c.head() == "match_case" {
                            let r = scan(&c.get(3).items(), binds);
                            found = merge(found, r);
                        }
                    }
                }
                _ => {}
            }
        }
        found
    }
    let found = scan(body, &mut binds).unwrap_or_else(|| "none".into());
    if found != "none" && !definitely_returns(body) {
        return "pyobj".into();
    }
    found
}

// `break` at the loop's own nesting level in its body (a nested loop's
// break belongs to that loop) - the Python twin's _loop_can_break
fn loop_can_break(stmts: &[Val]) -> bool {
    for st in stmts {
        match st.head() {
            "break" => return true,
            "for" | "while" => {}
            "match" => {
                for case in st.get(2).items() {
                    if loop_can_break(&case.get(3).items()) { return true; }
                }
            }
            "if" => {
                if loop_can_break(&st.get(2).items())
                    || loop_can_break(&st.get(3).items()) {
                    return true;
                }
            }
            _ => {}
        }
    }
    false
}

// `while True:` / `while 1:` (the Python twin's _is_const_true)
fn is_const_true(e: &Val) -> bool {
    e.head() == "const"
        && (matches!(e.get(1), Val::Bool(true))
            || matches!(e.get(1), Val::Int(n) if n != 0))
}

// every case body returns/raises and one case is an unguarded wildcard
fn match_always_returns(cases: &[Val]) -> bool {
    if cases.is_empty() { return false; }
    let mut wildcard = false;
    for case in cases {
        if case.items().len() < 4 { return false; }
        if !definitely_returns(&case.get(3).items()) { return false; }
        let pat = case.get(1);
        if pat.head() == "match_as" && matches!(pat.get(1), Val::Null)
            && matches!(case.get(2), Val::Null) {
            wildcard = true;
        }
    }
    wildcard
}

// True when every path through the statements exits via return or raise
// (the Python twin's _definitely_returns): the statement itself, an
// if/else whose arms both do, a `while True:` loop no break leaves, a
// match behind a wildcard whose every case does. A function that can
// fall off the end yields None there.
// ---------------------------------------------------------------- bounds
// Definite assignment of the locals over the IR statement tree - the
// Python twin's _bind_checks without its marks. That plane lowers a flag
// and a run-time check for a local that may be read before any statement
// assigning it ran (UnboundLocalError, NameError for a module variable);
// this emitter has neither, so a program with such a read is refused by
// name. It printed whatever sat in the slot.

fn names_with(names: &[String], more: &[String]) -> Vec<String> {
    let mut out = names.to_vec();
    for n in more { if !out.contains(n) { out.push(n.clone()); } }
    out
}

fn names_both(a: &[String], b: &[String]) -> Vec<String> {
    // b through a set: scanning a list of names per name makes every
    // if-statement quadratic in the number of names
    let seen: std::collections::HashSet<&String> = b.iter().collect();
    a.iter().filter(|n| seen.contains(n)).cloned().collect()
}

// the names a binding target makes: a name (a string or a name node),
// or a tuple / list / tuple_assign / tuple_unpack of them
fn bound_names(target: &Val, out: &mut Vec<String>) {
    if let Val::Str(n) = target { out.push(n.clone()); return; }
    let t = target.items();
    if t.is_empty() { return; }
    if let Val::Str(tag) = &t[0] {
        match tag.as_str() {
            "name" if t.len() == 2 => {
                if let Some(Val::Str(n)) = t.get(1) { out.push(n.clone()); }
            }
            "tuple" | "list" => {
                for part in t.get(1).map(|v| v.items()).unwrap_or_default() {
                    bound_names(&part, out);
                }
            }
            "tuple_assign" | "tuple_unpack" => {
                for n in t.get(1).map(|v| v.items()).unwrap_or_default() {
                    if let Val::Str(s) = n { out.push(s.clone()); }
                }
            }
            _ => {}
        }
    }
}

// every name the body binds anywhere: its locals
fn locals_of(node: &Val, out: &mut Vec<String>) {
    let items = node.items();
    if items.is_empty() { return; }
    if let Val::Str(tag) = &items[0] {
        match tag.as_str() {
            "func_def" | "class_def" | "enum_def" => return,
            "assign" | "ann_assign" if items.len() >= 2 => {
                if let Val::Str(n) = &items[1] { out.push(n.clone()); }
            }
            "tuple_assign" | "tuple_unpack" if items.len() >= 2 => {
                bound_names(node, out)
            }
            "multi_assign" if items.len() >= 2 => {
                for sub in items[1].items() { locals_of(&sub, out); }
                return;
            }
            "aug_assign" if items.len() >= 2 => bound_names(&items[1], out),
            "for" if items.len() >= 2 => bound_names(&items[1], out),
            "match" if items.len() >= 3 => {
                for case in items[2].items() {
                    if case.head() == "match_case" {
                        let c = case.items();
                        if c.len() >= 4 {
                            pattern_captures(&c[1], out);
                            locals_of(&c[3], out);
                        }
                    }
                }
                return;
            }
            "match_as" if items.len() >= 3 => {
                if let Val::Str(n) = &items[2] { out.push(n.clone()); }
            }
            _ => {}
        }
    }
    for child in &items { locals_of(child, out); }
}

// the names an expression reads, in order. A call reads its callee (a
// function name is filtered out by the caller), its arguments and its
// keyword values. A comprehension's target belongs to its own scope:
// inside it, a read of such a name is not a read of the enclosing local
// (the iterable of a clause sees the targets of the clauses before it)
fn read_nodes(node: &Val, out: &mut Vec<String>, shadow: &[String]) {
    let items = node.items();
    if items.is_empty() { return; }
    let tagged = matches!(items[0], Val::Str(_));
    if !tagged {
        for child in &items { read_nodes(child, out, shadow); }
        return;
    }
    match node.head() {
        "name" => {
            if let Some(Val::Str(n)) = items.get(1) {
                if !shadow.contains(n) { out.push(n.clone()); }
            }
        }
        "const" | "funcref" => {}
        "call" => {
            read_nodes(&items[1], out, shadow);
            read_nodes(&items[2], out, shadow);
            for pair in items[3].items() {
                let p = pair.items();
                if p.len() >= 2 { read_nodes(&p[1], out, shadow); }
            }
        }
        "list_comp" | "dict_comp" | "set_comp" => {
            let mut inner = shadow.to_vec();
            for gen in items[2].items() {
                let g = gen.items();
                if g.len() < 3 { continue; }
                read_nodes(&g[1], out, &inner);
                let mut targets = Vec::new();
                bound_names(&g[0], &mut targets);
                inner = names_with(&inner, &targets);
                read_nodes(&g[2], out, &inner);
            }
            read_nodes(&items[1], out, &inner);
        }
        _ => { for child in &items[1..] { read_nodes(child, out, shadow); } }
    }
}

// note the reads of an expression: a watched name that is not
// definitely assigned here is read unbound
fn note_reads(node: &Val, assigned: &[String], watch: &[String],
              unbound: &mut Vec<String>) {
    let mut reads = Vec::new();
    read_nodes(node, &mut reads, &[]);
    for n in reads {
        if watch.contains(&n) && !assigned.contains(&n)
            && !unbound.contains(&n) {
            unbound.push(n);
        }
    }
}

// note expression reads inside a match pattern (e.g. `case c.v:`),
// never treating capture names (`match_as`) as reads
fn note_pattern_reads(pattern: &Val, assigned: &[String], watch: &[String],
                      unbound: &mut Vec<String>) {
    let items = pattern.items();
    if items.is_empty() { return; }
    match pattern.head() {
        "match_value" if items.len() > 1 => {
            note_reads(&items[1], assigned, watch, unbound);
        }
        "match_as" if items.len() > 1 && !matches!(items[1], Val::Null) => {
            note_pattern_reads(&items[1], assigned, watch, unbound);
        }
        "match_or" | "match_sequence" if items.len() > 1 => {
            for sub in items[1].items() {
                note_pattern_reads(&sub, assigned, watch, unbound);
            }
        }
        "match_mapping" if items.len() > 2 => {
            for key in items[1].items() {
                note_reads(&key, assigned, watch, unbound);
            }
            for sub in items[2].items() {
                note_pattern_reads(&sub, assigned, watch, unbound);
            }
        }
        "match_class" if items.len() > 2 => {
            note_reads(&items[1], assigned, watch, unbound);
            for sub in items[2].items() {
                note_pattern_reads(&sub, assigned, watch, unbound);
            }
            if items.len() > 4 {
                for sub in items[4].items() {
                    note_pattern_reads(&sub, assigned, watch, unbound);
                }
            }
        }
        _ => {}
    }
}

fn pattern_captures(pattern: &Val, out: &mut Vec<String>) {
    let items = pattern.items();
    if items.is_empty() { return; }
    if pattern.head() == "match_as" && items.len() >= 3 {
        if let Val::Str(n) = &items[2] { out.push(n.clone()); }
    }
    for child in &items { pattern_captures(child, out); }
}

fn is_nonempty_literal(value: &Val) -> bool {
    let items = value.items();
    if items.len() < 2 { return false; }
    match value.head() {
        "list" | "tuple" | "dict" => !items[1].items().is_empty(),
        "const" => matches!(&items[1], Val::Str(s) if !s.is_empty()),
        _ => false,
    }
}

fn is_mutable_literal(value: &Val) -> bool {
    let items = value.items();
    if items.len() < 2 { return false; }
    matches!(value.head(), "list" | "dict")
}

// note names used in a way that could mutate or alias a mutable container
fn note_escapes(node: &Val, escaped: &mut Vec<String>) {
    let items = node.items();
    if items.is_empty() { return; }
    if !matches!(items[0], Val::Str(_)) {
        for child in &items { note_escapes(child, escaped); }
        return;
    }
    match node.head() {
        "name" => {
            if let Some(Val::Str(n)) = items.get(1) { escaped.push(n.clone()); }
        }
        "const" | "funcref" => {}
        "call" => {
            let callee = items[1].items();
            let args = items[2].items();
            let kwargs = items[3].items();
            if callee.len() >= 2 && callee[0].str_of() == "name"
                && callee[1].str_of() == "len"
                && args.len() == 1 && kwargs.is_empty()
                && args[0].head() == "name" {
                return;
            }
            note_escapes(&items[1], escaped);
            note_escapes(&items[2], escaped);
            for pair in kwargs {
                let p = pair.items();
                if p.len() >= 2 { note_escapes(&p[1], escaped); }
            }
        }
        "subscript" if items.len() >= 3 => {
            if items[1].head() != "name" { note_escapes(&items[1], escaped); }
            note_escapes(&items[2], escaped);
        }
        "in" | "not in" if items.len() >= 3 => {
            note_escapes(&items[1], escaped);
            if items[2].head() != "name" { note_escapes(&items[2], escaped); }
        }
        "list_comp" | "dict_comp" | "set_comp" if items.len() >= 3 => {
            for gen in items[2].items() {
                let g = gen.items();
                if g.len() < 3 { continue; }
                if g[1].head() != "name" { note_escapes(&g[1], escaped); }
                note_escapes(&g[2], escaped);
            }
            note_escapes(&items[1], escaped);
        }
        _ => { for child in &items[1..] { note_escapes(child, escaped); } }
    }
}

// `once` gets a name bound by an assignment of a non-empty literal,
// `mutable` those that are lists or dicts, `again` every other binding,
// and `escaped` any name used in a way that could mutate or alias it
fn literal_bindings(node: &Val, once: &mut Vec<String>, mutable: &mut Vec<String>,
                    again: &mut Vec<String>, escaped: &mut Vec<String>) {
    let items = node.items();
    if items.is_empty() { return; }
    if let Val::Str(tag) = &items[0] {
        match tag.as_str() {
            "func_def" | "class_def" | "enum_def" => {
                if items.len() > 3 { note_escapes(&items[3], escaped); }
                return;
            }
            "list_comp" | "dict_comp" | "set_comp" => {
                note_escapes(node, escaped);
                return;
            }
            "assign" | "ann_assign" => {
                let value = items.get(2).unwrap_or(&Val::Null);
                if let Val::Str(n) = &items[1] {
                    if once.contains(n) {
                        again.push(n.clone());
                    } else if is_nonempty_literal(value) {
                        once.push(n.clone());
                        if is_mutable_literal(value) { mutable.push(n.clone()); }
                    } else {
                        again.push(n.clone());
                    }
                } else {
                    note_escapes(&items[1], escaped);
                }
                if !matches!(value, Val::Null) { note_escapes(value, escaped); }
                return;
            }
            "tuple_assign" | "tuple_unpack" => {
                bound_names(node, again);
                if items.len() > 2 { note_escapes(&items[2], escaped); }
                return;
            }
            "multi_assign" if items.len() >= 2 => {
                for sub in items[1].items() {
                    locals_of(&sub, again);
                    let s = sub.items();
                    if s.len() >= 2 {
                        if matches!(s[1], Val::Str(_)) {
                            if s.len() > 2 && !matches!(s[2], Val::Null) {
                                note_escapes(&s[2], escaped);
                            }
                        } else if sub.head() == "tuple_assign" {
                            if s.len() > 2 { note_escapes(&s[2], escaped); }
                        } else {
                            note_escapes(&sub, escaped);
                        }
                    }
                }
                return;
            }
            "aug_assign" if items.len() >= 2 => {
                bound_names(&items[1], again);
                note_escapes(&items[1], escaped);
                if items.len() > 3 { note_escapes(&items[3], escaped); }
                return;
            }
            "for" if items.len() >= 4 => {
                bound_names(&items[1], again);
                if items[2].head() != "name" { note_escapes(&items[2], escaped); }
                literal_bindings(&items[3], once, mutable, again, escaped);
                if items.len() > 4 {
                    literal_bindings(&items[4], once, mutable, again, escaped);
                }
                return;
            }
            "if" if items.len() >= 3 => {
                note_escapes(&items[1], escaped);
                literal_bindings(&items[2], once, mutable, again, escaped);
                if items.len() > 3 {
                    literal_bindings(&items[3], once, mutable, again, escaped);
                }
                return;
            }
            "while" if items.len() >= 3 => {
                note_escapes(&items[1], escaped);
                literal_bindings(&items[2], once, mutable, again, escaped);
                return;
            }
            "match" if items.len() >= 3 => {
                note_escapes(&items[1], escaped);
                for case in items[2].items() {
                    if case.head() == "match_case" {
                        let c = case.items();
                        if c.len() >= 4 {
                            pattern_captures(&c[1], again);
                            note_escapes(&c[1], escaped);
                            if !matches!(c[2], Val::Null) { note_escapes(&c[2], escaped); }
                            literal_bindings(&c[3], once, mutable, again, escaped);
                        }
                    }
                }
                return;
            }
            "line" | "pass" | "break" | "continue" | "mark_bound" => return,
            _ => {
                note_escapes(node, escaped);
                return;
            }
        }
    }
    for child in &items { literal_bindings(child, once, mutable, again, escaped); }
}

// the names of a body that exactly one statement binds - with a
// non-empty literal that is never mutated or aliased. A loop over one
// of them provably runs
fn literal_bound_names(body: &[Val], params: &[String]) -> Vec<String> {
    let mut once = Vec::new();
    let mut mutable = Vec::new();
    let mut again = params.to_vec();
    let mut escaped = Vec::new();
    for st in body {
        literal_bindings(st, &mut once, &mut mutable, &mut again, &mut escaped);
    }
    once.into_iter()
        .filter(|n| !again.contains(n) && !(mutable.contains(n) && escaped.contains(n)))
        .collect()
}

// True when `stmts` contains a `break` or `continue` at this loop's own
// level (inner loops and nested defs own theirs)
fn has_break(stmts: &[Val]) -> bool {
    for st in stmts {
        match st.head() {
            "break" | "continue" => return true,
            "for" | "while" | "func_def" | "class_def" | "enum_def" => {}
            "if" => {
                let items = st.items();
                if items.len() >= 3 && has_break(&items[2].items()) { return true; }
                if items.len() > 3 && has_break(&items[3].items()) { return true; }
            }
            "match" => {
                for case in st.get(2).items() {
                    let c = case.items();
                    if c.len() > 3 && has_break(&c[3].items()) { return true; }
                }
            }
            _ => {}
        }
    }
    false
}

// does this loop provably run at least once?
fn loop_runs(iter_node: &Val, literals: &[String]) -> bool {
    let items = iter_node.items();
    if items.len() < 2 { return false; }
    match iter_node.head() {
        "name" => {
            if let Some(Val::Str(n)) = items.get(1) { return literals.contains(n); }
            false
        }
        "call" => {
            let callee = items[1].items();
            if !(callee.len() == 2 && callee[0].str_of() == "name"
                 && callee[1].str_of() == "range") {
                return false;
            }
            let mut vals = Vec::new();
            for arg in items[2].items() {
                let a = arg.items();
                if a.len() >= 2 && a[0].str_of() == "const" {
                    match &a[1] {
                        Val::Int(v) => vals.push(*v),
                        _ => return false,
                    }
                } else { return false; }
            }
            match vals.len() {
                1 => vals[0] >= 1,
                2 => vals[1] > vals[0],
                3 => if vals[2] > 0 { vals[1] > vals[0] }
                     else if vals[2] < 0 { vals[1] < vals[0] }
                     else { false },
                _ => false,
            }
        }
        "list" | "tuple" | "dict" => !items[1].items().is_empty(),
        "const" => matches!(&items[1], Val::Str(s) if !s.is_empty()),
        _ => false,
    }
}

// (does control reach the end of the list, the names definitely
// assigned there), noting the unbound reads on the way
fn flow_stmts(stmts: &[Val], assigned: &[String], watch: &[String],
              literals: &[String], unbound: &mut Vec<String>)
    -> (bool, Vec<String>) {
    let mut assigned = assigned.to_vec();
    for st in stmts {
        let (reaches, after) = flow_stmt(st, &assigned, watch, literals, unbound);
        assigned = after;
        if !reaches { return (false, assigned); }
    }
    (true, assigned)
}

fn flow_stmt(st: &Val, assigned: &[String], watch: &[String],
             literals: &[String], unbound: &mut Vec<String>)
    -> (bool, Vec<String>) {
    let items = st.items();
    if items.is_empty() || !matches!(items[0], Val::Str(_)) {
        return (true, assigned.to_vec());
    }
    match st.head() {
        "line" | "pass" | "mark_bound" => (true, assigned.to_vec()),
        "if" => {
            note_reads(&items[1], assigned, watch, unbound);
            let (then_reaches, then_set) =
                flow_stmts(&items[2].items(), assigned, watch, literals, unbound);
            let else_part = items.get(3).cloned().unwrap_or(Val::Null).items();
            let (else_reaches, else_set) = if items.len() > 3 {
                flow_stmts(&else_part, assigned, watch, literals, unbound)
            } else { (true, assigned.to_vec()) };
            if then_reaches && else_reaches {
                (true, names_both(&then_set, &else_set))
            } else if then_reaches { (true, then_set) }
            else if else_reaches { (true, else_set) }
            else { (false, assigned.to_vec()) }
        }
        // the body may not run, and a later turn starts with whatever an
        // earlier one left: only what was bound before the loop is sure
        "while" => {
            note_reads(&items[1], assigned, watch, unbound);
            flow_stmts(&items[2].items(), assigned, watch, literals, unbound);
            (true, assigned.to_vec())
        }
        "for" => {
            note_reads(&items[2], assigned, watch, unbound);
            let mut targets = Vec::new();
            bound_names(&items[1], &mut targets);
            let body_set = names_with(assigned, &targets);
            let (body_reaches, body_out) =
                flow_stmts(&items[3].items(), &body_set, watch, literals, unbound);
            if items.len() > 4 {
                flow_stmts(&items[4].items(), &body_set, watch, literals, unbound);
            }
            // it runs: loop targets are bound, and body assignments too
            // only when no break/continue can exit before them
            if loop_runs(&items[2], literals) {
                if body_reaches && !has_break(&items[3].items()) {
                    (true, body_out)
                } else { (true, body_set) }
            } else { (true, assigned.to_vec()) }
        }
        "assign" | "ann_assign" => {
            let value = items.get(2).unwrap_or(&Val::Null);
            if let Val::Str(target) = &items[1] {
                if matches!(value, Val::Null) {
                    // `x: int` declares the local and binds nothing
                    return (true, assigned.to_vec());
                }
                note_reads(value, assigned, watch, unbound);
                return (true, names_with(assigned, &[target.clone()]));
            }
            // a subscript / attribute target reads its own operands
            note_reads(&items[1], assigned, watch, unbound);
            if !matches!(value, Val::Null) { note_reads(value, assigned, watch, unbound); }
            (true, assigned.to_vec())
        }
        "tuple_assign" | "tuple_unpack" => {
            if items.len() > 2 { note_reads(&items[2], assigned, watch, unbound); }
            let mut names = Vec::new();
            bound_names(st, &mut names);
            (true, names_with(assigned, &names))
        }
        "multi_assign" => flow_stmts(&items[1].items(), assigned, watch, literals, unbound),
        "aug_assign" => {
            let target = &items[1];
            note_reads(target, assigned, watch, unbound);
            if items.len() > 3 { note_reads(&items[3], assigned, watch, unbound); }
            if target.head() == "name" {
                let n = target.get(1).str_of();
                return (true, names_with(assigned, &[n]));
            }
            (true, assigned.to_vec())
        }
        "return" | "raise" => {
            for value in &items[1..] { note_reads(value, assigned, watch, unbound); }
            (false, assigned.to_vec())
        }
        "break" | "continue" => (false, assigned.to_vec()),
        "match" => {
            note_reads(&items[1], assigned, watch, unbound);
            // no case needs to match: what was bound before still is
            let mut result = assigned.to_vec();
            for case in items[2].items() {
                if case.head() != "match_case" { continue; }
                let c = case.items();
                note_pattern_reads(c.get(1).unwrap_or(&Val::Null), assigned, watch, unbound);
                let mut captures = Vec::new();
                pattern_captures(c.get(1).unwrap_or(&Val::Null), &mut captures);
                let case_set = names_with(assigned, &captures);
                if c.len() > 2 && !matches!(c[2], Val::Null) {
                    // the captures are bound before the guard runs
                    note_reads(&c[2], &case_set, watch, unbound);
                }
                if c.len() > 3 {
                    let (case_reaches, case_out) =
                        flow_stmts(&c[3].items(), &case_set, watch, literals, unbound);
                    if case_reaches { result = names_both(&result, &case_out); }
                }
            }
            (true, result)
        }
        "func_def" | "class_def" | "enum_def" => (true, assigned.to_vec()),
        _ => { note_reads(st, assigned, watch, unbound); (true, assigned.to_vec()) }
    }
}

// the locals of a function body that may be read before any statement
// assigning them has run (the Python plane's _bind_checks, first pass)
fn maybe_unbound(body: &[Val], params: &[String]) -> Vec<String> {
    let mut locals = params.to_vec();
    for st in body { locals_of(st, &mut locals); }
    let literals = literal_bound_names(body, params);
    let mut unbound = Vec::new();
    flow_stmts(body, params, &locals, &literals, &mut unbound);
    unbound
}

// the builtins a call may name: their bodies read no name of the module
// (the Python plane's _BUILTIN_CALLEES, itself the nested-hoist list;
// `fmt` is the f-string lowering's target)
const BUILTIN_CALLEES: &[&str] = &[
    "len", "range", "str", "int", "float", "bool", "print", "fmt",
    "min", "max", "abs", "input", "enumerate", "isinstance",
    "read_stdin", "read_file", "ord", "chr", "repr", "tuple", "list",
    "dict", "set", "type", "sorted", "zip", "map", "sum", "any", "all",
    "getattr", "setattr", "hasattr", "bytes", "bytearray", "id",
];

// every call node of a tree (a nested def/class body is its own scope)
fn call_nodes(node: &Val, out: &mut Vec<Val>) {
    let items = node.items();
    if items.is_empty() { return; }
    if let Val::Str(tag) = &items[0] {
        if tag == "call" { out.push(node.clone()); }
        if matches!(tag.as_str(), "func_def" | "class_def" | "enum_def") { return; }
    }
    for child in &items { call_nodes(child, out); }
}

// what a call node reads of the module: Some("") for a builtin, Some(the
// callee's name) for one of the module's functions or a class (its
// constructor runs the class's __init__), None for a callee this walk
// cannot follow - a method, a name the scope itself binds (a function
// value), a name with no body here - which may read any of them
fn callee_reads(call: &Val, shadow: &[String], fns: &[String],
                classes: &[String]) -> Option<String> {
    let callee = call.get(1);
    if callee.head() == "name" {
        let name = callee.get(1).str_of();
        if shadow.contains(&name) { return None; }
        if fns.contains(&name) || classes.contains(&name) { return Some(name); }
        if BUILTIN_CALLEES.contains(&name.as_str()) { return Some(String::new()); }
    }
    None
}

// [reads, callees, unknown] for one function body: the free names it
// reads itself, the calls this walk follows (its own name left out), and
// whether one of its calls cannot be followed
fn func_call_reads(fd: &Val, fns: &[String], classes: &[String],
                   bound: &[String]) -> (Vec<String>, Vec<String>, bool) {
    let mut locals: Vec<String> =
        fd.get(2).items().iter().map(|p| p.str_of()).collect();
    locals_of(&fd.get(3), &mut locals);
    let mut shadow = locals.clone();
    for name in bound {
        if !shadow.contains(name) { shadow.push(name.clone()); }
    }
    let mut nodes = Vec::new();
    read_nodes(&fd.get(3), &mut nodes, &[]);
    let mut reads: Vec<String> = Vec::new();
    for read in nodes {
        if !locals.contains(&read) && !reads.contains(&read) {
            reads.push(read);
        }
    }
    let mut calls = Vec::new();
    call_nodes(&fd.get(3), &mut calls);
    let mut callees: Vec<String> = Vec::new();
    let mut unknown = false;
    let own = fd.get(1).str_of();
    for call in &calls {
        match callee_reads(call, &shadow, fns, classes) {
            None => unknown = true,
            Some(name) => {
                if !name.is_empty() && name != own && !callees.contains(&name) {
                    callees.push(name);
                }
            }
        }
    }
    (reads, callees, unknown)
}

// for every module-level function and class, the free names its calls
// read - directly or through the functions it calls - and whether one of
// its calls cannot be followed: (name, [reads, callees, unknown]). A
// class reads what its __init__ reads (a constructor call runs it). The
// calls are closed over the module's own functions to a fixed point, so
// a function calling another (or itself, or a cycle) reads what that one
// reads. A method call, a call through a name the function itself binds
// (a function value) and a name with no body here are unknown: anything
// may be read back
fn module_call_reads(body: &[Val], fns: &[String], classes: &[String],
                     bound: &[String]) -> Vec<(String, Vec<String>, Vec<String>, bool)> {
    let mut table: Vec<(String, Vec<String>, Vec<String>, bool)> = Vec::new();
    for st in body {
        if st.head() == "func_def" {
            let (reads, callees, unknown) = func_call_reads(st, fns, classes, bound);
            table.push((st.get(1).str_of(), reads, callees, unknown));
            continue;
        }
        if st.head() != "class_def" { continue; }
        let mut entry: (String, Vec<String>, Vec<String>, bool) =
            (st.get(1).str_of(), Vec::new(), Vec::new(), false);
        for member in st.get(3).items() {
            if member.head() != "func_def" || member.get(1).str_of() != "__init__" {
                continue;
            }
            let (reads, callees, unknown) =
                func_call_reads(&member, fns, classes, bound);
            for read in reads {
                if !entry.1.contains(&read) { entry.1.push(read); }
            }
            for callee in callees {
                if !entry.2.contains(&callee) { entry.2.push(callee); }
            }
            if unknown { entry.3 = true; }
        }
        table.push(entry);
    }
    for i in 0..table.len() {
        // a callee with no body here may read anything
        for callee in table[i].2.clone() {
            if !table.iter().any(|e| e.0 == callee) { table[i].3 = true; }
        }
    }
    let mut changed = true;
    while changed {
        changed = false;
        for i in 0..table.len() {
            for callee in table[i].2.clone() {
                let mut got: Option<(Vec<String>, bool)> = None;
                for e in table.iter() {
                    if e.0 == callee { got = Some((e.1.clone(), e.3)); break; }
                }
                let (reads, unknown) = match got { Some(g) => g, None => continue };
                for read in reads {
                    if !table[i].1.contains(&read) {
                        table[i].1.push(read);
                        changed = true;
                    }
                }
                if unknown && !table[i].3 {
                    table[i].3 = true;
                    changed = true;
                }
            }
        }
    }
    table
}

// the free names the calls of one statement read: [] for none, None when
// a callee cannot be followed (see callee_reads) - it may read any of them
fn statement_call_reads(st: &Val, table: &[(String, Vec<String>, Vec<String>, bool)],
                        shadow: &[String], fns: &[String],
                        classes: &[String]) -> Option<Vec<String>> {
    let mut calls = Vec::new();
    call_nodes(st, &mut calls);
    let mut out: Vec<String> = Vec::new();
    for call in &calls {
        let name = match callee_reads(call, shadow, fns, classes) {
            None => return None,
            Some(n) => n,
        };
        if name.is_empty() { continue; }
        let mut found: Option<&(String, Vec<String>, Vec<String>, bool)> = None;
        for e in table {
            if e.0 == name { found = Some(e); break; }
        }
        let entry = match found { Some(e) => e, None => return None };
        if entry.3 { return None; }
        for read in &entry.1 {
            if !out.contains(read) { out.push(read.clone()); }
        }
    }
    Some(out)
}

// The module's own variables that a function reads although no assignment
// is guaranteed to have reached them at some module statement whose
// running calls that function: read there, the function finds them
// unbound (NameError). A call only counts when the callee reads one of
// them (through the functions it calls): `b = f()` with an f that reads
// no `b` binds `b` before anything reads it (module_call_reads); a callee
// this walk cannot follow still counts for all of them. Every statement
// is scanned (a name read unbound at a later call is as late as one read
// at the first), and the names come back in the order the functions read
// them - the Python plane's _late_module_names
fn late_module_names(body: &[Val], fns: &[String]) -> Vec<String> {
    let mut bound = Vec::new();
    for st in body {
        if matches!(st.head(), "func_def" | "class_def" | "enum_def") { continue; }
        locals_of(st, &mut bound);
    }
    let mut read = Vec::new();
    names_functions_read(body, &mut read);
    let mut late: Vec<String> = Vec::new();
    for name in read {
        if bound.contains(&name) && !late.contains(&name) { late.push(name); }
    }
    if late.is_empty() { return late; }
    let mut classes: Vec<String> = Vec::new();
    for st in body {
        if st.head() == "class_def" && !classes.contains(&st.get(1).str_of()) {
            classes.push(st.get(1).str_of());
        }
    }
    let table = module_call_reads(body, fns, &classes, &bound);
    let literals = literal_bound_names(body, &[]);
    let mut assigned: Vec<String> = Vec::new();
    let mut out: Vec<String> = Vec::new();
    for st in body {
        if matches!(st.head(), "func_def" | "class_def" | "enum_def") { continue; }
        let reads = statement_call_reads(st, &table, &bound, fns, &classes);
        for name in &late {
            if assigned.contains(name) || out.contains(name) { continue; }
            let hit = match &reads {
                None => true,
                Some(names) => names.contains(name),
            };
            if hit { out.push(name.clone()); }
        }
        let mut unbound = Vec::new();
        let (reaches, after) = flow_stmt(st, &assigned, &[], &literals, &mut unbound);
        assigned = after;
        if !reaches { break; }
    }
    out
}

// the module-level names the module's functions read as free names
// (not a parameter, not a local of theirs)
fn names_functions_read(body: &[Val], out: &mut Vec<String>) {
    for st in body {
        if st.head() == "class_def" {
            names_functions_read(&st.get(3).items(), out);
            continue;
        }
        if st.head() != "func_def" { continue; }
        let mut locals: Vec<String> =
            st.get(2).items().iter().map(|p| p.str_of()).collect();
        locals_of(&st.get(3), &mut locals);
        let mut reads = Vec::new();
        read_nodes(&st.get(3), &mut reads, &[]);
        for n in reads {
            if !locals.contains(&n) && !out.contains(&n) { out.push(n); }
        }
    }
}

fn definitely_returns(stmts: &[Val]) -> bool {
    for st in stmts {
        match st.head() {
            "return" | "raise" => return true,
            "if" => {
                let el = st.get(3).items();
                if !el.is_empty()
                    && definitely_returns(&st.get(2).items())
                    && definitely_returns(&el) {
                    return true;
                }
            }
            "while" => {
                if is_const_true(&st.get(1)) && !loop_can_break(&st.get(2).items()) {
                    return true;
                }
            }
            "match" => {
                if match_always_returns(&st.get(2).items()) { return true; }
            }
            _ => {}
        }
    }
    false
}

// source spelling of an annotation for the fall-off-the-end refusal:
// int, list[int], dict[str, int]
fn annotation_text(a: &Val) -> String {
    if a.head() == "name" { return a.get(1).str_of(); }
    if a.head() == "subscript" {
        let inner = a.get(2);
        let parts: Vec<Val> = if inner.head() == "tuple" {
            inner.get(1).items()
        } else {
            vec![inner]
        };
        let texts: Vec<String> = parts.iter()
            .map(|p| annotation_text(p)).collect();
        return format!("{}[{}]", annotation_text(&a.get(1)), texts.join(", "));
    }
    "?".into()
}

// dynamic-class ctor: malloc + typed field stores + make_instance(CID)
fn emit_dyn_ctor(b: &mut FnB, e: &Val, cls: &str,
                 slot_i: &dyn Fn(&str) -> String,
                 slot_f: &dyn Fn(&str) -> String,
                 fslots: &[String]) -> Typed {
    let fields = class_fields(cls)
        .unwrap_or_else(|| bail("class fields"));
    let args = e.get(2).items();
    let c = b.nx();
    b.line(format!(
        "  %\"{}\" = call i8* @\"malloc\"(i64 {})",
        c, (fields.len() * 8) as i64));
    for (i, (_, fty)) in fields.iter().enumerate() {
        let av = eval_expr(b, &args[i], slot_i, slot_f, fslots);
        // per-field conversion lands BETWEEN the arg eval and the gep
        // (JStr copy / float to_f64 / raw-able to_raw evidence)
        enum Fv { Py(String), Str(String), Raw(String), F64(String),
                  I64(String) }
        let v = match (av, fty.as_str()) {
            (Typed::Pyo(r), _) => Fv::Py(r),
            (Typed::Str(r), "str") | (Typed::Inst(r), "str") => {
                // str fields store a COPY (JStr evidence)
                let cp = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                Fv::Str(format!("%\"{}\"", cp))
            }
            (v, "float") => Fv::F64(to_f64(b, v)),
            (Typed::I64(r), _) => Fv::I64(r),
            (v, _) => Fv::Raw(to_raw(b, v)),
        };
        let gp = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 {}",
            gp, c, (i * 8) as i64));
        match v {
            Fv::Py(r) => {
                let bc = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast i8* %\"{}\" to {{i32, i8*}}**",
                    bc, gp));
                b.silent();
                b.line(format!(
                    "  store {{i32, i8*}}* {}, {{i32, i8*}}** %\"{}\"",
                    r, bc));
            }
            Fv::Str(r) | Fv::Raw(r) => {
                let bc = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast i8* %\"{}\" to i8**", bc, gp));
                b.silent();
                b.line(format!("  store i8* {}, i8** %\"{}\"", r, bc));
            }
            Fv::F64(r) => {
                let bc = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast i8* %\"{}\" to double*", bc, gp));
                b.silent();
                b.line(format!(
                    "  store double {}, double* %\"{}\"", r, bc));
            }
            Fv::I64(r) => {
                let bc = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast i8* %\"{}\" to i64*", bc, gp));
                b.silent();
                b.line(format!("  store i64 {}, i64* %\"{}\"", r, bc));
            }
        }
    }
    let m = b.nx();
    b.line(format!(
        "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_make_instance\"(i64 {}, i8* %\"{}\")",
        m, class_cid(cls), c));
    Typed::Pyo(format!("%\"{}\"", m))
}

fn emit_const_key_get(b: &mut FnB, dl: &str, text: &str, def: i64) -> String {
    emit_const_key_get_mode(b, dl, text, Some(def))
}

// py _dict_value_bits: convert the node in the dispatcher's own domain,
// then coerce to the dict's value kind - str values ride as i64 bits
// (PStr/Pyo unbox via pystr_to_rawstr, fresh buffer; an already-raw Str
// copies - the alias rule, u3/u10), int values pass through
fn dict_value_bits(b: &mut FnB, node: &Val, val_ty: &str, msg: &str,
                   use_mod: bool,
                   slot_i: &dyn Fn(&str) -> String,
                   slot_f: &dyn Fn(&str) -> String,
                   fslots: &[String]) -> String {
    let dv = if use_mod {
        eval_mod(b, node, fslots)
    } else {
        eval_expr(b, node, slot_i, slot_f, fslots)
    };
    if val_ty == "str" {
        match &dv {
            Typed::Inst(r) => {
                // only a str-returning user call rides as a raw buffer
                // (py treats the call result as RAWSTR and copies - u17);
                // other Inst producers (lists, instances) bail
                let is_str_call = node.head() == "call"
                    && node.get(1).head() == "name"
                    && FN_SIGS.with(|m| m.borrow().iter()
                        .find(|(k, _, _rty)| {
                            k == &node.get(1).get(1).str_of()
                        })
                        .map(|(_, _, rty)| rty == "str")
                        .unwrap_or(false));
                if !is_str_call { bail(msg); }
                let cp = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                let pi = b.nx();
                b.line(format!(
                    "  %\"{}\" = ptrtoint i8* %\"{}\" to i64", pi, cp));
                format!(", i64 %\"{}\"", pi)
            }
            Typed::Str(r) => {
                let cp = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                let pi = b.nx();
                b.line(format!(
                    "  %\"{}\" = ptrtoint i8* %\"{}\" to i64", pi, cp));
                format!(", i64 %\"{}\"", pi)
            }
            Typed::PStr(r) | Typed::Pyo(r) => {
                let rr = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* {})",
                    rr, r));
                let pi = b.nx();
                b.line(format!(
                    "  %\"{}\" = ptrtoint i8* %\"{}\" to i64", pi, rr));
                format!(", i64 %\"{}\"", pi)
            }
            _ => bail(msg),
        }
    } else if val_ty == "float" {
        let fref = match &dv {
            Typed::F64(r) => r.clone(),
            Typed::I64(r) => to_f64_ref(b, r),
            _ => bail(msg),
        };
        let bt = b.nx();
        b.line(format!(
            "  %\"{}\" = bitcast double {} to i64", bt, fref));
        format!(", i64 %\"{}\"", bt)
    } else if val_ty == "Json" {
        match &dv {
            Typed::Inst(r) if is_json_expr(node) => {
                let pt = b.nx();
                b.line(format!(
                    "  %\"{}\" = ptrtoint i8* {} to i64", pt, r));
                format!(", i64 %\"{}\"", pt)
            }
            _ => bail(msg),
        }
    } else {
        match &dv {
            Typed::I64(r) => format!(", i64 {}", r),
            _ => bail(msg),
        }
    }
}

// py key conversion for the rawdict method family: const str keys build
// their pystr here (gep + create_str); everything else rides the
// dispatcher's own eval (checked view materializes later, after the
// default's convert+coerce - the py statement order). A statically
// known list, dict or set is no key of a typed dict (py's
// _refuse_unhashable_item at the key entry, _rawdict_key_call_tv): the
// tag check used to say "expected str key" at run time
fn dict_key_convert(b: &mut FnB, node: &Val, key_str: bool,
                    use_mod: bool,
                    slot_i: &dyn Fn(&str) -> String,
                    slot_f: &dyn Fn(&str) -> String,
                    fslots: &[String]) -> Typed {
    refuse_unhashable_needle(node);
    if key_str && node.head() == "const"
        && matches!(node.get(1), Val::Str(_)) {
        let text = node.get(1).str_of();
        let gname = add_str(&text);
        let blen = text.len();
        let g = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
            g, blen + 1, blen + 1, gname));
        let cs = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"create_str\"(i8* %\"{}\", i32 {})",
            cs, g, blen));
        Typed::PStr(format!("%\"{}\"", cs))
    } else {
        let kv = if use_mod {
            eval_mod(b, node, fslots)
        } else {
            eval_expr(b, node, slot_i, slot_f, fslots)
        };
        if key_str {
            if let Typed::Inst(ref r) = kv {
                let is_str_call = node.head() == "call"
                    && node.get(1).head() == "name"
                    && FN_SIGS.with(|m| m.borrow().iter()
                        .find(|(k, _, _rty)| {
                            k == &node.get(1).get(1).str_of()
                        })
                        .map(|(_, _, rty)| rty == "str")
                        .unwrap_or(false));
                if is_str_call {
                    return Typed::Str(r.clone());
                }
            }
        }
        kv
    }
}

// py's _none_key_branch / _none_key_answer for a typed-dict operation
// with no None answer of its own. A dynamic key (a Pyo box) can be a
// None box at run time; its tag word was read anyway (a trap: `d.pop(n)`
// with n = None, `d[n] = 5`). The guard branches on the null box: the
// dk_none block panics with `msg` (KeyError: None for a read whose key
// must be present, CPython's text; the wrong-kind refusal for an
// operation that would store the key), dk_have continues - the builder
// is left there. Nothing is emitted for a key that cannot be None (a
// const str key's create_str box, a typed str).
fn none_key_guard(b: &mut FnB, kv: &Typed, msg: &str) {
    let py = match kv {
        Typed::Pyo(r) => r.clone(),
        _ => return,
    };
    let none_lbl = b.uniq_label("dk_none");
    let have_lbl = b.uniq_label("dk_have");
    let c = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp eq {{i32, i8*}}* {}, null", c, py));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", c, none_lbl, have_lbl));
    let nb = b.add_block(&none_lbl);
    b.emit_panic_body(nb, msg);
    let hb = b.add_block(&have_lbl);
    b.pos(hb);
}

// py's _none_key_branch for an operation whose None key is simply an
// absent key: the null test is emitted and the builder left in dk_have;
// answers the dk_none block, which the caller sends where an absent key
// goes (None when the key cannot be None)
fn none_key_branch(b: &mut FnB, kv: &Typed) -> Option<usize> {
    let py = match kv {
        Typed::Pyo(r) => r.clone(),
        _ => return None,
    };
    let none_lbl = b.uniq_label("dk_none");
    let have_lbl = b.uniq_label("dk_have");
    let c = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp eq {{i32, i8*}}* {}, null", c, py));
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", c, none_lbl, have_lbl));
    let nb = b.add_block(&none_lbl);
    let hb = b.add_block(&have_lbl);
    b.pos(hb);
    Some(nb)
}

// py's ("answer", default): the None key of a get(k, def) / pop(k, def)
// is an absent key - the operation answers its default. `tail` is the
// default's i64 operand without the argument list's leading ", i64 "
// (converted before the key view, py's order); `call` emits the
// operation itself in the dk_have block and answers its value ref.
// Returns the value ref: a phi over the two paths, or the call's own
// answer when the key cannot be None.
fn none_key_default(b: &mut FnB, kv: &Typed, tail: &str,
                    call: &dyn Fn(&mut FnB) -> String) -> String {
    if let Typed::Pyo(py) = kv {
        let none_lbl = b.uniq_label("dk_none");
        let have_lbl = b.uniq_label("dk_have");
        let merge_lbl = b.uniq_label("dk_merge");
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = icmp eq {{i32, i8*}}* {}, null", c, py));
        b.silent();
        b.line(format!(
            "  br i1 %\"{}\", label %\"{}\", label %\"{}\"", c, none_lbl, have_lbl));
        let nb = b.add_block(&none_lbl);
        let hb = b.add_block(&have_lbl);
        b.pos(hb);
        let hit = call(b);
        // the call ends wherever the key view left the builder (its own
        // tag-check block), not in dk_have itself
        let end_lbl = b.blocks[b.cur].0.clone();
        b.silent();
        b.line(format!("  br label %\"{}\"", merge_lbl));
        // the None path makes no call: straight to the merge
        b.blocks[nb].1.push(format!("  br label %\"{}\"", merge_lbl));
        let mb = b.add_block(&merge_lbl);
        b.pos(mb);
        let phi = b.nx();
        b.line(format!(
            "  %\"{}\" = phi  i64 [{}, %\"{}\"], [%\"{}\", %\"{}\"]",
            phi, tail, none_lbl, hit, end_lbl));
        return phi;
    }
    call(b)
}

// the key view shared by both dispatchers' 2-arg arms: raw str rides
// direct; pystr-domain keys take the checked tag+view shape
fn dict_key_view(b: &mut FnB, kv: &Typed, key_str: bool) -> String {
    if key_str {
        match kv {
            Typed::Str(r) => r.clone(),
            Typed::PStr(_) | Typed::Pyo(_) => {
                let py = to_pyobj(b, kv.clone());
                emit_pyobj_key_view(b, &py)
            }
            _ => bail("dict key type"),
        }
    } else {
        match kv {
            Typed::I64(r) => r.clone(),
            _ => bail("dict key type"),
        }
    }
}

// one dict-literal entry: py order is key convert -> VALUE convert ->
// view -> set (const int values emit nothing, so t9 looks key-only).
// str values ptrtoint to i64 slot bits for the set (the plain-store
// convention - llvmlite's verifier rejects the raw pointer arg):
// PStr/Pyo unbox fresh via pystr_to_rawstr, raw Str copies (u26); int
// values ride i64 bits
fn emit_dict_literal_entry(b: &mut FnB, pair: &Val, c: &str, key_str: bool,
                           val_ty: &str, use_mod: bool,
                           slot_i: &dyn Fn(&str) -> String,
                           slot_f: &dyn Fn(&str) -> String,
                           fslots: &[String]) {
    let kv = dict_key_convert(b, &pair.get(0), key_str, use_mod,
        slot_i, slot_f, fslots);
    let vnode = pair.get(1);
    let vt = if use_mod {
        eval_mod(b, &vnode, fslots)
    } else {
        eval_expr(b, &vnode, slot_i, slot_f, fslots)
    };
    let vref = if val_ty == "str" {
        let ptr = match &vt {
            Typed::Str(r) => {
                let cp = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                format!("%\"{}\"", cp)
            }
            Typed::Inst(r) => {
                let is_str_call = vnode.head() == "call"
                    && vnode.get(1).head() == "name"
                    && FN_SIGS.with(|m| m.borrow().iter()
                        .find(|(k, _, _rty)| {
                            k == &vnode.get(1).get(1).str_of()
                        })
                        .map(|(_, _, rty)| rty == "str")
                        .unwrap_or(false));
                if !is_str_call { bail("dict literal value"); }
                let cp = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", cp, r));
                format!("%\"{}\"", cp)
            }
            Typed::PStr(r) | Typed::Pyo(r) => {
                let t = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"pystr_to_rawstr\"({{i32, i8*}}* {})",
                    t, r));
                format!("%\"{}\"", t)
            }
            _ => bail("dict literal value"),
        };
        let pi = b.nx();
        b.line(format!(
            "  %\"{}\" = ptrtoint i8* {} to i64", pi, ptr));
        format!("%\"{}\"", pi)
    } else if val_ty == "float" {
        let fref = match &vt {
            Typed::F64(r) => r.clone(),
            Typed::I64(r) => to_f64_ref(b, r),
            _ => bail("dict literal value"),
        };
        let bt = b.nx();
        b.line(format!(
            "  %\"{}\" = bitcast double {} to i64", bt, fref));
        format!("%\"{}\"", bt)
    } else if val_ty == "Json" {
        match &vt {
            Typed::Inst(r) if is_json_expr(&vnode) => {
                let pt = b.nx();
                b.line(format!(
                    "  %\"{}\" = ptrtoint i8* {} to i64", pt, r));
                format!("%\"{}\"", pt)
            }
            _ => bail("dict[str, Json] literal value must be Json"),
        }
    } else {
        match &vt {
            Typed::I64(r) => r.clone(),
            _ => bail("dict literal value"),
        }
    };
    // a None key cannot be stored in a typed dict: the refusal a key
    // of the wrong kind gets (py's "insert")
    none_key_guard(b, &kv, "TypeError: expected str key");
    let karg = dict_key_view(b, &kv, key_str);
    b.silent();
    if key_str {
        b.line(format!(
            "  call void @\"rawdict_str_set\"(i8* {}, i8* {}, i64 {})",
            c, karg, vref));
    } else {
        b.line(format!(
            "  call void @\"rawdict_set\"(i8* {}, i64 {}, i64 {})",
            c, karg, vref));
    }
}

// direct subscript (o["id"]): rawdict_str_get, no default; the key
// type-check + str_view unpack shape is shared with d.get(key, def)
// the Python twin's _rawstr_append_operand: a const str arg passes its
// global gep + the constant length; a var passes its buffer's data and
// length loads (the split/replace sep shapes)
fn emit_rawstr_append_data(b: &mut FnB, an: &Val,
    slot_i: &dyn Fn(&str) -> String, slot_f: &dyn Fn(&str) -> String,
    fslots: &[String]) -> (String, String) {
    if an.head() == "const" && matches!(an.get(1), Val::Str(_)) {
        let text = an.get(1).str_of();
        let gname = add_str(&text);
        let g = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
            g, text.len() + 1, text.len() + 1, gname));
        return (format!("%\"{}\"", g), format!("{}", text.len()));
    }
    let kv = eval_expr(b, an, slot_i, slot_f, fslots);
    let raw = to_raw(b, kv);
    let st = b.nx();
    b.line(format!(
        "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*", st, raw));
    let lp = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 0",
        lp, st));
    let lv = b.nx();
    b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", lv, lp));
    let dp = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
        dp, st));
    let dv = b.nx();
    b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", dv, dp));
    (format!("%\"{}\"", dv), format!("%\"{}\"", lv))
}

fn emit_const_key_direct(b: &mut FnB, dl: &str, text: &str) -> String {
    emit_const_key_get_mode(b, dl, text, None)
}

fn emit_const_key_get_mode(b: &mut FnB, dl: &str, text: &str,
                           def: Option<i64>) -> String {
    let vbc = emit_const_key_view(b, text);
    let res = b.nx();
    match def {
        Some(d) => b.line(format!(
            "  %\"{}\" = call i64 @\"rawdict_str_get_or\"(i8* {}, i8* {}, i64 {})",
            res, dl, vbc, d)),
        None => b.line(format!(
            "  %\"{}\" = call i64 @\"rawdict_str_get\"(i8* {}, i8* {})",
            res, dl, vbc)),
    }
    format!("%\"{}\"", res)
}

// const str key -> create_str + the pyobj key view; returns the view
// pointer (shared by the dict read and the method family)
fn emit_const_key_view(b: &mut FnB, text: &str) -> String {
    let gname = add_str(text);
    let blen = text.len();
    let g = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
        g, blen + 1, blen + 1, gname));
    let cs = b.nx();
    b.line(format!(
        "  %\"{}\" = call {{i32, i8*}}* @\"create_str\"(i8* %\"{}\", i32 {})",
        cs, g, blen));
    emit_pyobj_key_view(b, &format!("%\"{}\"", cs))
}

// evaluated pyobj key -> tag check (str) + unpack + borrowed str_view;
// returns the view pointer. The Python twin runs this validation for
// EVERY pystr-domain dict key (the store/reads/method family)
fn emit_pyobj_key_view(b: &mut FnB, py: &str) -> String {
    let gp0 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* {}, i32 0, i32 0",
        gp0, py));
    let tg = b.nx();
    b.line(format!(
        "  %\"{}\" = load i32, i32* %\"{}\"", tg, gp0));
    let eq = b.nx();
    b.line(format!(
        "  %\"{}\" = icmp eq i32 %\"{}\", 2", eq, tg));
    let ok_lbl = b.uniq_label("key_str_ok");
    let err_lbl = b.uniq_label("key_str_err");
    b.silent();
    b.line(format!(
        "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
        eq, ok_lbl, err_lbl));
    let ob = b.add_block(&ok_lbl);
    b.pos(ob);
    let eb = b.add_block(&err_lbl);
    b.emit_panic_body(eb, "TypeError: expected str key");
    b.pos(ob);
    // unpack: field1 -> payload {i32,i8*}*, its field1 = chars, field0 = len
    let gp1 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* {}, i32 0, i32 1",
        gp1, py));
    let pay = b.nx();
    b.line(format!(
        "  %\"{}\" = load i8*, i8** %\"{}\"", pay, gp1));
    let pbc = b.nx();
    b.line(format!(
        "  %\"{}\" = bitcast i8* %\"{}\" to {{i32, i8*}}*", pbc, pay));
    let pc1 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* %\"{}\", i32 0, i32 1",
        pc1, pbc));
    let chars = b.nx();
    b.line(format!(
        "  %\"{}\" = load i8*, i8** %\"{}\"", chars, pc1));
    let pc0 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i32, i8*}}, {{i32, i8*}}* %\"{}\", i32 0, i32 0",
        pc0, pbc));
    let len32 = b.nx();
    b.line(format!(
        "  %\"{}\" = load i32, i32* %\"{}\"", len32, pc0));
    let sx = b.nx();
    b.line(format!(
        "  %\"{}\" = sext i32 %\"{}\" to i64", sx, len32));
    // str_view build
    let vn = entry_alloca(b, "str_view", "view");
    for fld in [0u32, 1, 3] {
        let g = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 {}",
            g, vn, fld));
        b.silent();
        b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", sx, g));
    }
    let g2 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
        g2, vn));
    b.silent();
    b.line(format!("  store i8* %\"{}\", i8** %\"{}\"", chars, g2));
    let vbc = b.nx();
    b.line(format!(
        "  %\"{}\" = bitcast {{i64, i64, i8*, i64}}* %\"{}\" to i8*",
        vbc, vn));
    format!("%\"{}\"", vbc)
}

fn as_slice_sub(v: &Val) -> Option<(String, Val)> {
    if v.head() == "subscript" && v.get(1).head() == "name"
        && v.get(2).head() == "slice" {
        Some((v.get(1).get(1).str_of(), v.get(2).clone()))
    } else if v.head() == "slice" {
        Some((String::new(), v.clone())) // base decided by caller
    } else { None }
}

// py's _step_is_one: a slice's step is the step 1 by its node alone -
// omitted, the None literal (a None step is the step 1 in CPython:
// `xs[::None]` is `xs[::1]`) or the int literal 1. Such a slice IS the
// unstepped one (rawstr_slice, the key view); any other step has to be
// honoured - a path that cannot, bails or takes its general form.
fn slice_step_is_one(sl: &Val) -> bool {
    let items = sl.items();
    items.len() <= 3
        || matches!(items[3], Val::Null)
        || (items[3].head() == "const"
            && matches!(items[3].get(1), Val::Int(1) | Val::Bool(true) | Val::Null))
}

// The i64 step of a stepped slice, for pyobj_str_slice: an int, or a
// dynamic box read by the slice-index rule at run time (py's
// _index_argument -> pyobj_index_arg: a None box is the step 1, a
// non-index kind is CPython's TypeError).
fn slice_step_value(b: &mut FnB, step: &Val, slot_i: &dyn Fn(&str) -> String,
                    slot_f: &dyn Fn(&str) -> String, fslots: &[String]) -> String {
    match eval_expr(b, step, slot_i, slot_f, fslots) {
        Typed::I64(t) => t,
        Typed::Pyo(p) | Typed::PStr(p) => {
            let r = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"pyobj_index_arg\"({{i32, i8*}}* {}, i64 1)", r, p));
            format!("%\"{}\"", r)
        }
        _ => bail("slice step"),
    }
}

// the slot of a str NAME the way a name read resolves it: a
// function-local str (a parameter or a local) is %"s", a module-level
// str global is @"s". Refused when the name holds no str slot at all.
// (Several emitters hardcoded the module form; inside a function that
// named a global which does not exist - `use of undefined value '@s'`.)
fn str_name_slot(base: &str) -> String {
    if base.is_empty() { bail("slice key without a str base"); }
    if is_local_s(base) { return format!("%\"{}\"", base); }
    if !has_fn_slot(base)
        && STR_SLOTS.with(|s| s.borrow().iter().any(|f| f == base)) {
        return format!("@\"{}\"", base);
    }
    bail(&format!("slice base '{}' is not a str slot in {}",
        base, CUR_FN.with(|f| f.borrow().clone())));
}

fn emit_slice_view(b: &mut FnB, base: &str, sl: &Val) -> String {
    let fs = F_SLOTS.with(|f| f.borrow().clone());
    let slot = str_name_slot(base);
    let l = b.nx();
    b.line(format!("  %\"{}\" = load i8*, i8** {}", l, slot));
    let sv = eval_expr(b, &sl.get(1), &global_slot, &global_slot, &fs);
    let Typed::I64(sref) = sv else { bail("slice start") };
    let ev = eval_expr(b, &sl.get(2), &global_slot, &global_slot, &fs);
    let Typed::I64(eref) = ev else { bail("slice end") };
    let sp = b.nx();
    b.line(format!(
        "  %\"{}\" = call {{i8*, i64}} @\"rawstr_slice_parts\"(i8* %\"{}\", i64 {}, i64 {})",
        sp, l, sref, eref));
    let d = b.nx();
    b.line(format!(
        "  %\"{}\" = extractvalue {{i8*, i64}} %\"{}\", 0", d, sp));
    let ln = b.nx();
    b.line(format!(
        "  %\"{}\" = extractvalue {{i8*, i64}} %\"{}\", 1", ln, sp));
    let vn = entry_alloca(b, "str_view", "view");
    for fld in [0u32, 1, 3] {
        let g = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 {}",
            g, vn, fld));
        b.silent();
        b.line(format!("  store i64 %\"{}\", i64* %\"{}\"", ln, g));
    }
    let g2 = b.nx();
    b.line(format!(
        "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
        g2, vn));
    b.silent();
    b.line(format!("  store i8* %\"{}\", i8** %\"{}\"", d, g2));
    let bc = b.nx();
    b.line(format!(
        "  %\"{}\" = bitcast {{i64, i64, i8*, i64}}* %\"{}\" to i8*",
        bc, vn));
    format!("%\"{}\"", bc)
}

fn eval_mod(b: &mut FnB, e: &Val, fslots: &[String]) -> Typed {
    // the callee's name is the program's own (callee_is_bound): no
    // builtin arm below answers it
    if e.head() == "call" && e.get(1).head() == "name"
        && callee_is_bound(&e.get(1).get(1).str_of()) {
        let name = e.get(1).get(1).str_of();
        return call_program_name(b, e, &name,
            &|n: &str| format!("@\"{}\"", n),
            &|n: &str| format!("@\"{}\"", n), fslots);
    }
    // json_* builtins over the tagged-union Json representation
    // (jsonparse_json). The Json value is an i8* tagged block pointer.
    if e.head() == "call" && e.get(1).head() == "name" {
        let fname = e.get(1).get(1).str_of();
        let jargs = e.get(2).items();
        if jargs.len() == 1 && matches!(fname.as_str(),
            "json_tag" | "json_int" | "json_str" | "json_list" | "json_dict" | "json_free") {
            let av = eval_mod(b, &jargs[0], fslots);
            let jv = match av {
                Typed::Inst(r) | Typed::Str(r) => r,
                Typed::I64(r) if is_json_subscript(&jargs[0]) => {
                    let pt = b.nx();
                    b.line(format!("  %\"{}\" = inttoptr i64 {} to i8*", pt, r));
                    format!("%\"{}\"", pt)
                }
                _ => bail("json arg"),
            };
            match fname.as_str() {
                "json_tag" => {
                    let t = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i32 @\"tagged_tag\"(i8* {})", t, jv));
                    let sx = b.nx();
                    b.line(format!(
                        "  %\"{}\" = sext i32 %\"{}\" to i64", sx, t));
                    return Typed::I64(format!("%\"{}\"", sx));
                }
                "json_int" => {
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i64 @\"json_unwrap_int\"(i8* {})", c, jv));
                    return Typed::I64(format!("%\"{}\"", c));
                }
                "json_str" => {
                    // borrowed str payload, then copy into a raw str
                    let bw = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"json_unwrap_str\"(i8* {})", bw, jv));
                    let cp = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* %\"{}\")", cp, bw));
                    return Typed::Str(format!("%\"{}\"", cp));
                }
                "json_list" | "json_dict" => {
                    let f = if fname == "json_list" { "json_unwrap_list" }
                            else { "json_unwrap_dict" };
                    let c = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"{}\"(i8* {})", c, f, jv));
                    return Typed::Inst(format!("%\"{}\"", c));
                }
                "json_free" => {
                    b.silent();
                    b.line(format!(
                        "  call void @\"tagged_free\"(i8* {}, i32 4, i32 5, i32 6)", jv));
                    return Typed::I64("0".into());
                }
                _ => {}
            }
        }
    }
    if e.head() == "name" {
        let n = e.get(1).str_of();
        check_unassigned_read(&n);
        // a function-local name is answered by the local registries
        // only: the module registries below are skipped for it
        let local = has_fn_slot(&n);
        let l = b.nx();
        if is_local_s(&n) || is_local_buf(&n) {
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", l, n));
            return Typed::Str(format!("%\"{}\"", l));
        }
        if FN_L.with(|t| t.borrow().iter().any(|(k, _)| k == &n)) {
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", l, n));
            return Typed::Inst(format!("%\"{}\"", l));
        }
        if FN_D.with(|t| t.borrow().iter().any(|k| k == &n)) {
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", l, n));
            return Typed::Inst(format!("%\"{}\"", l));
        }
        if is_py(&n) {
            b.line(format!(
                "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}",
                l, py_slot(&n)));
            return Typed::Pyo(format!("%\"{}\"", l));
        }
        if FN_JSON.with(|t| t.borrow().iter().any(|x| x == &n)) {
            return load_fn_json(b, &l, &n);
        }
        if !local && JSON_SLOTS.with(|t| t.borrow().iter().any(|x| x == &n)) {
            b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", l, n));
            return Typed::Inst(format!("%\"{}\"", l));
        }
        if fn_ty_of(&n).is_some() {
            if n == "self" || inst_stor(&n).is_none() {
                b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"",
                    l, n));
                return Typed::Inst(format!("%\"{}\"", l));
            }
            match inst_stor(&n).as_deref() {
                Some("i8*") => {
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** %\"{}\"", l, n));
                    return Typed::Inst(format!("%\"{}\"", l));
                }
                _ => {
                    b.line(format!(
                        "  %\"{}\" = load i64, i64* %\"{}\"", l, n));
                    return Typed::I64(format!("%\"{}\"", l));
                }
            }
        }
        if is_local_f(&n) {
            b.line(format!("  %\"{}\" = load double, double* %\"{}\"", l, n));
            return Typed::F64(format!("%\"{}\"", l));
        }
        if !local && STR_SLOTS.with(|s| s.borrow().iter().any(|f| f == &n)) {
            b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", l, n));
            return Typed::Str(format!("%\"{}\"", l));
        }
        if !local && fslots.iter().any(|f| f == &n) {
            b.line(format!("  %\"{}\" = load double, double* @\"{}\"", l, n));
            return Typed::F64(format!("%\"{}\"", l));
        }
        if is_local_i(&n) {
            b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", l, n));
            return Typed::I64(format!("%\"{}\"", l));
        }
        if !local
            && (LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n))
            || DCT_SLOTS.with(|t| t.borrow().iter().any(|f| f == &n))
            || global_ty_of(&n).is_some()) {
            // container/instance globals: i8* slot (same as the eval_expr
            // arm; the i64 fallback was a wrong-type read)
            b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", l, n));
            return Typed::Inst(format!("%\"{}\"", l));
        }
        if !is_declared(&n) {
            bail(&format!("unknown name: {}", n));
        }
        b.line(format!("  %\"{}\" = load i64, i64* @\"{}\"", l, n));
        return Typed::I64(format!("%\"{}\"", l));
    }
    if e.head() == "call" && e.get(1).head() == "attribute"
        && e.get(1).get(1).head() == "name"
        && is_local_buf(&e.get(1).get(1).get(1).str_of())
        && e.get(1).get(2).str_of() == "push" {
        // strbuf.push: rawstr_append in place (probe shape: load buf,
        // gep const, call - no slot silence)
        let bn = e.get(1).get(1).get(1).str_of();
        let ld = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", ld, bn));
        let arg = e.get(2).items();
        if arg.len() != 1 { bail("push args"); }
        if arg[0].head() == "const" {
            if let Val::Str(lit) = &arg[0].items()[1] {
                let gname = add_str(lit);
                let g = b.nx();
                let blen = lit.len();
                b.line(format!(
                    "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                    g, blen + 1, blen + 1, gname));
                // a strbuf owns a private buffer, so the append's answer
                // is the pointer passed in. The numbered call is the one
                // slot the void call used to take; the statement layer's
                // null-result slot follows on its own
                let gr = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i8* @\"rawstr_append\"(i8* %\"{}\", i8* %\"{}\", i64 {})",
                    gr, ld, g, blen));
                return Typed::Pyo("null".into());
            }
            bail("push const");
        }
        let rv = eval_mod(b, &arg[0], fslots);
        let r = to_raw(b, rv);
        let bc = b.nx();
        b.line(format!(
            "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*", bc, r));
        let gl = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 0",
            gl, bc));
        let len = b.nx();
        b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", len, gl));
        let gd = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 2",
            gd, bc));
        let data = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", data, gd));
        let gr = b.nx();
        b.line(format!(
            "  %\"{}\" = call i8* @\"rawstr_append\"(i8* %\"{}\", i8* %\"{}\", i64 %\"{}\")",
            gr, ld, data, len));
        return Typed::Pyo("null".into());
    }
    if e.head() == "call" && e.get(1).head() == "attribute"
        && e.get(1).get(2).str_of() == "to_str"
        && e.get(1).get(1).head() == "call"
        && e.get(1).get(1).get(1).head() == "name"
        && e.get(1).get(1).get(1).get(1).str_of() == "strbuf" {
        // chained strbuf(x).to_str(): the ctor arm evaluates the base
        // (boxed const shape), then the snapshot copy
        let bv = eval_mod(b, &e.get(1).get(1), fslots);
        let r = match bv {
            Typed::Str(r) | Typed::Inst(r) => r,
            _ => bail("chained to_str base"),
        };
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* {})", c, r));
        return Typed::Str(format!("%\"{}\"", c));
    }
    if e.head() == "call" && e.get(1).head() == "attribute"
        && e.get(1).get(1).head() == "attribute"
        && e.get(1).get(1).get(1).head() == "name"
        && e.get(1).get(2).str_of() == "push" {
                // h.buf.push("lit"): instance strbuf field, in-place append
        // (probe: load base, gep off, bitcast, load buf, gep const, append)
        let bn = e.get(1).get(1).get(1).get(1).str_of();
        let fld = e.get(1).get(1).get(2);
        if let Some(cls) = fn_ty_of(&bn) {
            if let Some(fs2) = class_fields(&cls) {
                if let Some((k, _)) = fs2.iter()
                    .enumerate().find(|(_, (f, t))|
                        f == &fld.str_of() && t == "strbuf") {
                    let off = (k * 8) as i64;
                    let lb = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** %\"{}\"", lb, bn));
                    let gp = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 {}",
                        gp, lb, off));
                    let bc = b.nx();
                    b.line(format!(
                        "  %\"{}\" = bitcast i8* %\"{}\" to i8**", bc, gp));
                    let ld = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** %\"{}\"", ld, bc));
                    let arg = e.get(2).items();
                    if arg.len() != 1
                        || arg[0].head() != "const"
                        || !matches!(arg[0].get(1), Val::Str(_)) {
                        bail("field push const");
                    }
                    if let Val::Str(lit) = &arg[0].items()[1] {
                        let gname = add_str(lit);
                        let g = b.nx();
                        let blen = lit.len();
                        b.line(format!(
                            "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                            g, blen + 1, blen + 1, gname));
                        let gr = b.nx();
                        b.line(format!(
                            "  %\"{}\" = call i8* @\"rawstr_append\"(i8* %\"{}\", i8* %\"{}\", i64 {})",
                            gr, ld, g, blen));
                        return Typed::Pyo("null".into());
                    }
                    bail("field push lit");
                }
            }
        }
        // fall through to the generic method path below
    }
    if e.head() == "call" && e.get(1).head() == "attribute"
        && e.get(1).get(1).head() == "attribute"
        && e.get(1).get(1).get(1).head() == "name"
        && e.get(1).get(2).str_of() == "to_str" {
        // h.buf.to_str(): snapshot copy of the field buffer
        let bn = e.get(1).get(1).get(1).get(1).str_of();
        let fld = e.get(1).get(1).get(2);
        if let Some(cls) = fn_ty_of(&bn) {
            if let Some(fs2) = class_fields(&cls) {
                if let Some((k, _)) = fs2.iter()
                    .enumerate().find(|(_, (f, t))|
                        f == &fld.str_of() && t == "strbuf") {
                    let off = (k * 8) as i64;
                    let lb = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** %\"{}\"", lb, bn));
                    let gp = b.nx();
                    b.line(format!(
                        "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 {}",
                        gp, lb, off));
                    let bc = b.nx();
                    b.line(format!(
                        "  %\"{}\" = bitcast i8* %\"{}\" to i8**", bc, gp));
                    let ld = b.nx();
                    b.line(format!(
                        "  %\"{}\" = load i8*, i8** %\"{}\"", ld, bc));
                    let c2 = b.nx();
                    b.line(format!(
                        "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* %\"{}\")",
                        c2, ld));
                    return Typed::Str(format!("%\"{}\"", c2));
                }
            }
        }
        // fall through
    }
    if e.head() == "call" && e.get(1).head() == "attribute"
        && e.get(1).get(1).head() == "name"
        && is_local_buf(&e.get(1).get(1).get(1).str_of())
        && e.get(1).get(2).str_of() == "to_str" {
        // strbuf.to_str: rawstr_copy snapshot (rebuild marker)
        let bn = e.get(1).get(1).get(1).str_of();
        let ld = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", ld, bn));
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call i8* @\"rawstr_copy\"(i8* %\"{}\")", c, ld));
        return Typed::Str(format!("%\"{}\"", c));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "len" {
        let ia = e.get(2).items();
        if ia.len() != 1 { bail("len arg"); }
        refuse_none_operand(&ia[0], "len()");
        if ia[0].head() == "attribute" && ia[0].get(1).head() == "name" {
            // len(h.buf): strbuf field - load chain then field 3
            let bn = ia[0].get(1).get(1).str_of();
            let fld = ia[0].get(2).str_of();
            if let Some(cls) = fn_ty_of(&bn) {
                if let Some(fs2) = class_fields(&cls) {
                    if let Some((k, _)) = fs2.iter()
                        .enumerate().find(|(_, (f, t))|
                            f == &fld && t == "strbuf") {
                        let off = (k * 8) as i64;
                        let lb = b.nx();
                        b.line(format!(
                            "  %\"{}\" = load i8*, i8** %\"{}\"", lb, bn));
                        let gp = b.nx();
                        b.line(format!(
                            "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 {}",
                            gp, lb, off));
                        let bc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast i8* %\"{}\" to i8**", bc, gp));
                        let ld = b.nx();
                        b.line(format!(
                            "  %\"{}\" = load i8*, i8** %\"{}\"", ld, bc));
                        let sc = b.nx();
                        b.line(format!(
                            "  %\"{}\" = bitcast i8* %\"{}\" to {{i64, i64, i8*, i64}}*",
                            sc, ld));
                        let gl = b.nx();
                        b.line(format!(
                            "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 3",
                            gl, sc));
                        let lv = b.nx();
                        b.line(format!(
                            "  %\"{}\" = load i64, i64* %\"{}\"", lv, gl));
                        return Typed::I64(format!("%\"{}\"", lv));
                    }
                }
            }
        }
        if ia[0].head() == "name" && is_local_buf(&ia[0].get(1).str_of()) {
            // len(buf): code-point field 3, same load shape as str
            let bn = ia[0].get(1).str_of();
            let l = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", l, bn));
            let bc = b.nx();
            b.line(format!(
                "  %\"{}\" = bitcast i8* %\"{}\" to {{i64, i64, i8*, i64}}*",
                bc, l));
            let gl = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 3",
                gl, bc));
            let ld = b.nx();
            b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", ld, gl));
            return Typed::I64(format!("%\"{}\"", ld));
        }
        // len(subscript): list-element str read then header len load
        if ia[0].head() == "subscript" && ia[0].get(1).head() == "name" {
            let bn = ia[0].get(1).get(1).str_of();
            if LST_SLOTS.with(|t| t.borrow().iter().any(|f| f == &bn))
                && lst_elem_ty(&bn) == "str" {
                let l = b.nx();
                b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", l, bn));
                let k = b.expr_i64(&ia[0].get(2), &global_slot);
                let d = b.nx();
                b.line(format!("  %\"{}\" = call i8* @\"rawlist_str_get\"(i8* %\"{}\", i64 {})",
                    d, l, k));
                let bc = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast i8* %\"{}\" to {{i64, i64, i8*, i64}}*", bc, d));
                let gl = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 3",
                    gl, bc));
                let ld = b.nx();
                b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", ld, gl));
                return Typed::I64(format!("%\"{}\"", ld));
            }
        }
        if ia[0].head() == "attribute" && ia[0].get(1).head() == "name" {
            // len(self.src) / len(stmts.arr): instance field, then the
            // kind-appropriate length load (str header field3 / rawlist_len)
            let bn = ia[0].get(1).get(1).str_of();
            let fld = ia[0].get(2).str_of();
            let cls = fn_ty_of(&bn).unwrap_or_else(|| bail("len attr base"));
            let fields = class_fields(&cls)
                .unwrap_or_else(|| bail("len attr fields"));
            let (off, fty) = fields.iter().position(|(f, _)| f == &fld)
                .map(|i| ((i * 8) as i64, fields[i].1.clone()))
                .unwrap_or_else(|| bail("len attr field"));
            let lv = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", lv, bn));
            let gp = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr i8, i8* %\"{}\", i64 {}", gp, lv, off));
            let bc = b.nx();
            b.line(format!("  %\"{}\" = bitcast i8* %\"{}\" to i8**", bc, gp));
            let fldp = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** %\"{}\"", fldp, bc));
            if fty == "str" {
                let sc2 = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast i8* %\"{}\" to {{i64, i64, i8*, i64}}*", sc2, fldp));
                let gl = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 3",
                    gl, sc2));
                let ld = b.nx();
                b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", ld, gl));
                return Typed::I64(format!("%\"{}\"", ld));
            }
            // list field: rawlist_len
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"rawlist_len\"(i8* %\"{}\")", c, fldp));
            return Typed::I64(format!("%\"{}\"", c));
        }
        if ia[0].head() != "name" {
            // a call whose answer is a list: read the rawlist header
            // (rawlist_len), not the char view a str-like i8* gets -
            // `len(g())` for a `-> list[int]` g read a rawlist where a
            // str header belongs and answered 0, while the Python plane
            // calls rawlist_len there
            if ia[0].head() == "call" && ia[0].get(1).head() == "name" {
                let f = ia[0].get(1).get(1).str_of();
                let key = if f == "__silu_user_main" {
                    "main".to_string()
                } else {
                    f
                };
                let rty = FN_SIGS.with(|m| m.borrow().iter()
                    .find(|(k, _, _)| k == &key)
                    .map(|(_, _, r)| r.clone()));
                if let Some(r) = rty {
                    if r.starts_with("list:") {
                        let av = eval_mod(b, &ia[0], &[]);
                        if let Typed::Inst(v) = av {
                            let c = b.nx();
                            b.line(format!(
                                "  %\"{}\" = call i64 @\"rawlist_len\"(i8* {})",
                                c, v));
                            return Typed::I64(format!("%\"{}\"", c));
                        }
                        bail("len call list");
                    }
                }
            }
            // non-name arg: generic str-expression fallback (probe
            // t2/utf8_probe: len(LIT[0:14]) - evaluate, then the
            // rawstr field-3 cp load); anything else is unsupported
            let av = eval_mod(b, &ia[0], &[]);
            if let Typed::Str(r) | Typed::Inst(r) = av {
                let bc = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast i8* {} to {{i64, i64, i8*, i64}}*",
                    bc, r));
                let gl = b.nx();
                b.line(format!(
                    "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 3",
                    gl, bc));
                let ld = b.nx();
                b.line(format!(
                    "  %\"{}\" = load i64, i64* %\"{}\"", ld, gl));
                return Typed::I64(format!("%\"{}\"", ld));
            }
            if let Typed::PStr(r) | Typed::Pyo(r) = av {
                let c = b.nx();
                b.line(format!(
                    "  %\"{}\" = call i64 @\"pyobj_len_raw\"({{i32, i8*}}* {})",
                    c, r));
                return Typed::I64(format!("%\"{}\"", c));
            }
            bail("len arg");
        }
        let n = ia[0].get(1).str_of();
        if is_py(&n) {
            check_comp_dead(&n);
            let l = b.nx();
            b.line(format!(
                "  %\"{}\" = load {{i32, i8*}}*, {{i32, i8*}}** {}",
                l, py_slot(&n)));
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"pyobj_len_raw\"({{i32, i8*}}* %\"{}\")",
                c, l));
            return Typed::I64(format!("%\"{}\"", c));
        }
        if FN_L.with(|s| s.borrow().iter().any(|(k, _)| k == &n)) {
            let l = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** {}", l, lst_slot(&n)));
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"rawlist_len\"(i8* %\"{}\")", c, l));
            return Typed::I64(format!("%\"{}\"", c));
        }
        if LST_SLOTS.with(|s| s.borrow().iter().any(|f| f == &n)) {
            let l = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** @\"{}\"", l, n));
            let c = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"rawlist_len\"(i8* %\"{}\")", c, l));
            return Typed::I64(format!("%\"{}\"", c));
        }
        if DCT_SLOTS.with(|s| s.borrow().iter().any(|f| f == &n)) {
            let l = b.nx();
            b.line(format!("  %\"{}\" = load i8*, i8** {}", l, dct_slot(&n)));
            let bc = b.nx();
            b.line(format!(
                "  %\"{}\" = bitcast i8* %\"{}\" to {{i64, i64, i64, i64, i64*, i64*, i64*}}*",
                bc, l));
            let gp = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr {{i64, i64, i64, i64, i64*, i64*, i64*}}, {{i64, i64, i64, i64, i64*, i64*, i64*}}* %\"{}\", i32 0, i32 0",
                gp, bc));
            let ld = b.nx();
            b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", ld, gp));
            return Typed::I64(format!("%\"{}\"", ld));
        }
        if STR_SLOTS.with(|s| s.borrow().iter().any(|f| f == &n))
            || is_local_s(&n) {
            let l = b.nx();
            let slot = if is_local_s(&n) { format!("%\"{}\"", n) }
                       else { format!("@\"{}\"", n) };
            b.line(format!("  %\"{}\" = load i8*, i8** {}", l, slot));
            let bc = b.nx();
            b.line(format!(
                "  %\"{}\" = bitcast i8* %\"{}\" to {{i64, i64, i8*, i64}}*", bc, l));
            let gp = b.nx();
            b.line(format!(
                "  %\"{}\" = getelementptr {{i64, i64, i8*, i64}}, {{i64, i64, i8*, i64}}* %\"{}\", i32 0, i32 3",
                gp, bc));
            let ld = b.nx();
            b.line(format!("  %\"{}\" = load i64, i64* %\"{}\"", ld, gp));
            return Typed::I64(format!("%\"{}\"", ld));
        }
        bail(&format!("len target in {}: {:?}",
            CUR_FN.with(|f| f.borrow().clone()), e));
    }
    if e.head() == "const" && matches!(e.get(1), Val::Str(_)) {
        // str constant -> pystr (create_str chain); concat/to_rawstr later
        let text = e.get(1).str_of();
        let gname = add_str(&text);
        let blen = text.len();
        let g = b.nx();
        b.line(format!(
            "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
            g, blen + 1, blen + 1, gname));
        let c = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"create_str\"(i8* %\"{}\", i32 {})",
            c, g, blen));
        return Typed::PStr(format!("%\"{}\"", c));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "repr" {
        // repr(x) as a VALUE: pyobj_repr_value (the quoted string),
        // the same runtime the typed planes call - the old "ucall
        // fail f=repr" bail kept the alphabet gap loud; now the
        // builtin exists on all planes
        let ra = e.get(2).items();
        if ra.len() != 1 { bail("repr arity"); }
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_expr(b, &ra[0],
            &|n: &str| format!("@\"{}\"", n),
            &|n: &str| format!("@\"{}\"", n), &fs);
        let obj = to_pyobj(b, v);
        let rv = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_repr_value\"({{i32, i8*}}* {})",
            rv, obj));
        return Typed::PStr(format!("%\"{}\"", rv));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() == "str" {
        // str(int): create_int + pyobj_str_conv -> pystr
        let ia = e.get(2).items();
        if ia.is_empty() {
            // str() is the empty string box (the Python plane's shape)
            return Typed::PStr(empty_pystr(b));
        }
        if ia.len() != 1 { bail("str arity"); }
        refuse_instance_operand(&ia[0], "str()");
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        let v = eval_expr(b, &ia[0],
            &|n: &str| format!("@\"{}\"", n),
            &|n: &str| format!("@\"{}\"", n), &fs);
        let obj = to_pyobj(b, v);
        let cv = b.nx();
        b.line(format!(
            "  %\"{}\" = call {{i32, i8*}}* @\"pyobj_str_conv\"({{i32, i8*}}* {})",
            cv, obj));
        return Typed::PStr(format!("%\"{}\"", cv));
    }
    if e.head() == "call" && e.get(1).head() == "attribute"
        && e.get(1).get(2).str_of() == "get"
        && e.get(1).get(1).head() == "name"
        && DCT_SLOTS.with(|t| t.borrow().iter()
            .any(|f| f == &e.get(1).get(1).get(1).str_of())) {
        // d.get(key, default) on a str-keyed dict: rawdict_str_entry,
        // bitcast, load value (wordcount print arg evidence)
        let d = e.get(1).get(1).get(1).str_of();
        let args = e.get(2).items();
        if args.len() != 1 && args.len() != 2 { bail("get arity"); }
        let dl = b.nx();
        b.line(format!("  %\"{}\" = load i8*, i8** {}", dl, dct_slot(&d)));
        let fs = F_SLOTS.with(|f| f.borrow().clone());
        // 1-arg get: the boxed phi (present -> pint(value), missing ->
        // null; the g7c probe). The key view materializes BEFORE the
        // branch so both arms share it
        if args.len() == 1 {
            // a str-key lookup: on a dict with int keys rawdict_str_has
            // read the int key array as string pointers (a SEGV on
            // `d.get('ab')`, where CPython answers None)
            if dct_key_ty(&d) != "str" {
                bail(&format!(
                    "dict.get(key) without a default on a dict with {} keys",
                    dct_key_ty(&d)));
            }
            // a statically known list, dict or set is no key (py's
            // _refuse_unhashable_item at this get arm too)
            refuse_unhashable_needle(&args[0]);
            // a None key is an absent key: its dk_none block goes to
            // the miss (py's _none_key_branch, "miss")
            let mut none_b: Option<usize> = None;
            let karg = if args[0].head() == "const"
                && matches!(args[0].get(1), Val::Str(_)) {
                emit_const_key_view(b, &args[0].get(1).str_of())
            } else {
                let kv = eval_mod(b, &args[0], fslots);
                match &kv {
                    Typed::Str(r) => r.clone(),
                    Typed::PStr(_) | Typed::Pyo(_) => {
                        none_b = none_key_branch(b, &kv);
                        let py = to_pyobj(b, kv);
                        emit_pyobj_key_view(b, &py)
                    }
                    _ => bail("dict key type"),
                }
            };
            if dct_val_ty(&d) == "str" {
                bail("dict[str, str].get() requires an explicit default argument");
            }
            let h = b.nx();
            b.line(format!(
                "  %\"{}\" = call i1 @\"rawdict_str_has\"(i8* %\"{}\", i8* {})",
                h, dl, karg));
            let hit_lbl = b.uniq_label("get_hit");
            let miss_lbl = b.uniq_label("get_miss");
            b.silent();
            b.line(format!(
                "  br i1 %\"{}\", label %\"{}\", label %\"{}\"",
                h, hit_lbl, miss_lbl));
            let hb = b.add_block(&hit_lbl);
            b.pos(hb);
            let g = b.nx();
            b.line(format!(
                "  %\"{}\" = call i64 @\"rawdict_str_get\"(i8* %\"{}\", i8* {})",
                g, dl, karg));
            // float values ride the same boxed phi - the bits bitcast
            // to double BEFORE create_float's register (v5 order)
            let (bi, _freg) = if dct_val_ty(&d) == "float" {
                let bt = b.nx();
                b.line(format!(
                    "  %\"{}\" = bitcast i64 %\"{}\" to double", bt, g));
                let cf = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"create_float\"(double %\"{}\")",
                    cf, bt));
                (cf, true)
            } else {
                let ci = b.nx();
                b.line(format!(
                    "  %\"{}\" = call {{i32, i8*}}* @\"create_int\"(i64 %\"{}\")",
                    ci, g));
                (ci, false)
            };
            let mg_lbl = b.uniq_label("get_merge");
            b.silent();
            b.line(format!("  br label %\"{}\"", mg_lbl));
            let mb = b.add_block(&miss_lbl);
            b.pos(mb);
            b.silent();
            b.line(format!("  br label %\"{}\"", mg_lbl));
            if let Some(nb) = none_b {
                // the None key never reaches the probe
                b.blocks[nb].1.push(format!("  br label %\"{}\"", miss_lbl));
            }
            let mg = b.add_block(&mg_lbl);
            b.pos(mg);
            let phi = b.nx();
            b.line(format!(
                "  %\"{}\" = phi  {{i32, i8*}}* [%\"{}\", %\"{}\"], [null, %\"{}\"]",
                phi, bi, hit_lbl, miss_lbl));
            return Typed::Pyo(format!("%\"{}\"", phi));
        }
        // 2-arg get (py _rawdict_key_call_tv + _dict_bits_to_value):
        // (const str key, const int default, int values) keeps the pinned
        // emit_const_key_get fast path; every other shape takes the
        // general key-convert -> default-coerce -> key-view -> get_or
        // order (u12/u14/u15 probes - the old entry+bitcast+load shape
        // was accepted-but-wrong bytes AND inserts the default key on
        // miss, silently diverging from get_or's read-only miss). Slice
        // keys ride the dispatcher's own generic slice conversion (the
        // rawstr_slice direct shape, NOT the aug-idiom's str_view alloca)
        if args[0].head() == "const" && matches!(args[0].get(1), Val::Str(_))
            && matches!(args[1].get(1), Val::Int(_)) && dct_val_ty(&d) == "int" {
            let text = args[0].get(1).str_of();
            let def = args[1].get(1).int_of();
            let r = emit_const_key_get(b, &format!("%\"{}\"", dl), &text, def);
            return Typed::I64(r);
        }
        let val_ty = dct_val_ty(&d);
        let key_str = dct_key_ty(&d) == "str";
        let n_at = |n: &str| format!("@\"{}\"", n);
        let kv = dict_key_convert(b, &args[0], key_str,
            true, &n_at, &n_at, &fs);
        let tail = dict_value_bits(b, &args[1], &val_ty, "get default",
            true, &n_at, &n_at, &fs);
        // a None key is an absent key: the default (py's ("answer", ...))
        let c = none_key_default(b, &kv, tail.trim_start_matches(", i64 "), &|b: &mut FnB| {
            let karg = dict_key_view(b, &kv, key_str);
            let c = b.nx();
            let gfn = if key_str { "rawdict_str_get_or" } else { "rawdict_get_or" };
            let arg_ty = if key_str { "i8*" } else { "i64" };
            b.line(format!(
                "  %\"{}\" = call i64 @\"{}\"(i8* %\"{}\", {} {}{})",
                c, gfn, dl, arg_ty, karg, tail));
            c
        });
        if val_ty == "str" {
            let r = b.nx();
            b.line(format!(
                "  %\"{}\" = inttoptr i64 %\"{}\" to i8*", r, c));
            return Typed::Str(format!("%\"{}\"", r));
        }
        if val_ty == "float" {
            let r = b.nx();
            b.line(format!(
                "  %\"{}\" = bitcast i64 %\"{}\" to double", r, c));
            return Typed::F64(format!("%\"{}\"", r));
        }
        return Typed::I64(format!("%\"{}\"", c));
    }
    if e.head() == "call" && e.get(1).head() == "name"
        && e.get(1).get(1).str_of() != "len" {
        // typed user call (signatures collected before conversion)
        return eval_expr(b, e,
            &|n: &str| format!("@\"{}\"", n),
            &|n: &str| format!("@\"{}\"", n), fslots);
    }
    eval_expr(b, e,
        &|n: &str| format!("@\"{}\"", n),
        &|n: &str| format!("@\"{}\"", n), fslots)
}

// ---- alias calls ----------------------------------------------------------
// What a function does to a container parameter: the mirror of the Python
// plane's `_alias_*` walk (silu/typed_codegen.py, "alias calls"). A
// container that crosses between the typed and the dynamic world at a
// call is COPIED there (`list_arg` unboxes a dynamic list into a fresh raw
// one); a callee that changes the copy in place needs the copy put back
// into the caller's object after the call, and a callee that gives the
// copy out of the call - or that may reach the caller's object a second
// time, to change it or to read it after the change, through another
// parameter, a module-level name, an instance field or an object this
// walk cannot place - is refused. The second-time rules do not apply to
// an OWN argument, one nobody else can reach (an expression that built
// it, or a name bound only to such expressions that never gave its
// object away). The walk is the same one with the same answers on both
// planes: a call site either carries the copy-back on both or on neither
// (the battery compares their bytes), and a refusal names the same thing
// in the same words.

#[derive(Clone, PartialEq, Eq, Hash, Debug)]
enum ATag {
    P(usize),   // the object of parameter number n
    G(String),  // the object of a module-level name
    K(String),  // a typed instance field of this kind
    U,          // an object this walk cannot place
}

// what the walk met in a function body, in its order: objects changed
// in place, objects read, a call of a function of the module with the
// provenance of its arguments
#[derive(Clone)]
enum AEvent {
    M(Vec<ATag>),
    T(Vec<ATag>),
    C(String, Vec<(usize, Vec<ATag>)>),
}

#[derive(Clone, Default)]
struct AliasRec {
    mutp: Vec<usize>, // parameters changed in place
    escp: Vec<usize>, // parameters given out of the call
    // ...and KEPT by somebody else: stored where it lives on past the
    // call (`keep.append(v)`, `o.items = v`), directly or by a function
    // this one calls. `escp` without `keptp` means the copy leaves the
    // function in its answer only (the Python planes' `kpt`)
    keptp: Vec<usize>,
    fg: Vec<ATag>,    // other objects changed in place, or stored
                      // somewhere (somebody may change them from there)
    // ...the module-level names among them the function CHANGES IN
    // PLACE, itself or through a function it calls: `fg` holds a name it
    // only gives out or stores as well, which is no change
    mchg: Vec<String>,
    fu: bool,         // ...one this walk cannot place
    unk: bool,        // a construct this walk cannot read is in the body
    ev: Vec<AEvent>,  // the body's events, for alias_close to replay
    tg: Vec<ATag>,    // every object the function touches
    hz: Vec<(usize, ATag)>, // (parameter, object) read after the
                     // parameter's copy was (possibly) changed
}

// (name, parameters, what it does to them)
type AliasFn = (String, Vec<String>, AliasRec);
// (class, [(field, type)], [(method, function name)])
type AliasClass = (String, Vec<(String, String)>, Vec<(String, String)>);

thread_local! {
    static ALIAS_FNS: RefCell<Vec<AliasFn>> = RefCell::new(Vec::new());
    static ALIAS_CLASSES: RefCell<Vec<AliasClass>> = RefCell::new(Vec::new());
    // every function of the module with its parameters (the summaries
    // are complete only once alias_build has walked them all)
    static ALIAS_PARAMS: RefCell<Vec<(String, Vec<String>)>> =
        RefCell::new(Vec::new());
    // the module-level registries as they stand between functions (set
    // when the first function is converted; a function's own locals are
    // registered in the same tables while it is converted)
    static ALIAS_MODULE: RefCell<Option<ModuleNames>> = RefCell::new(None);
    // the module's own statements
    static ALIAS_MODULE_BODY: RefCell<Vec<Val>> = RefCell::new(Vec::new());
    // every function of the module with its definition and, for a
    // method, its class (methods under Class__method): the own-name walk
    // reads bodies here, and a function's summary is walked from here at
    // its first use
    static ALIAS_DEFS: RefCell<Vec<(String, Option<String>, Val)>> =
        RefCell::new(Vec::new());
    // own[name] per scope ("" is the module's own code)
    static ALIAS_OWN: RefCell<Vec<(String, Vec<(String, bool)>)>> =
        RefCell::new(Vec::new());
}

// builtins the call compiler knows whose arguments are only read
const ALIAS_READ_CALLEES: &[&str] = &[
    "print", "len", "sum", "str", "repr", "fmt", "bool", "all", "sorted",
    "zip", "list", "tuple", "set", "dict", "isinstance", "require", "int",
    "float", "ord", "chr", "range", "input", "read_stdin", "file_exists",
    "read_file", "strbuf", "json_tag", "json_int", "json_float", "json_bool",
    "json_str", "json_list", "json_dict", "json_free", "enumerate",
    // the planes refuse these three by name (they are not compiled yet):
    // that refusal must not be masked by an alias one
    "min", "max", "any",
];
// builtins whose answer is a NEW container
const ALIAS_FRESH_CALLS: &[&str] =
    &["list", "tuple", "set", "dict", "sorted", "zip"];
// builtin methods that only read their receiver (a method of any other
// name may change it; so may one of these when a class of the module
// defines a method of that name)
const ALIAS_READ_METHODS: &[&str] = &[
    "index", "count", "get", "keys", "values", "items", "copy", "len",
    "find", "rfind", "startswith", "endswith", "split", "strip",
    "replace", "join", "upper", "lower", "isdigit", "isalpha", "isspace",
    "to_str", "__getitem__",
];
// methods that only read their ARGUMENTS (the receiver may change)
const ALIAS_READ_ARG_METHODS: &[&str] = &[
    "index", "count", "join", "startswith", "endswith", "find", "rfind",
    "remove", "extend", "update", "get", "pop", "copy", "keys", "values",
    "items", "len", "split", "strip", "replace", "upper", "lower",
    "isdigit", "isalpha", "isspace", "to_str", "__getitem__", "__delitem__",
    "discard", "push",
];
// methods that store their ARGUMENT in the receiver
const ALIAS_STORE_ARG_METHODS: &[&str] = &[
    "append", "insert", "add", "setdefault", "update", "extend", "push",
    "__setitem__",
];
// methods that answer an element of their receiver
const ALIAS_ELEM_METHODS: &[&str] =
    &["get", "pop", "setdefault", "__getitem__"];
// methods that answer a new object (a copy of the receiver, or a view)
const ALIAS_FRESH_METHODS: &[&str] = &["copy", "keys", "values", "items"];

static A_NULL: Val = Val::Null;

// the children of an IR node (none for a leaf), by reference
fn a_kids(node: &Val) -> &[Val] {
    match node { Val::List(v) => v, _ => &[] }
}
fn a_at<'a>(node: &'a Val, k: usize) -> &'a Val {
    a_kids(node).get(k).unwrap_or(&A_NULL)
}
fn a_text(node: &Val) -> String { node.str_of() }
fn a_null(node: &Val) -> bool { matches!(node, Val::Null) }
fn a_name(node: &Val) -> bool {
    node.head() == "name" && matches!(a_at(node, 1), Val::Str(_))
}
fn a_has(list: &[&str], s: &str) -> bool { list.contains(&s) }
fn a_push<T: PartialEq>(v: &mut Vec<T>, x: T) {
    if !v.contains(&x) { v.push(x); }
}
// ...answers whether `x` was new
fn a_add<T: PartialEq>(v: &mut Vec<T>, x: T) -> bool {
    if v.contains(&x) { return false; }
    v.push(x);
    true
}
// is `node` a field read (`base.field`)?
fn is_attribute(node: &Val) -> bool {
    node.head() == "attribute" && a_kids(node).len() >= 3
}
fn a_name_node(n: &str) -> Val {
    Val::List(vec![Val::Str("name".into()), Val::Str(n.to_string())])
}

fn alias_is_function(name: &str) -> bool {
    ALIAS_PARAMS.with(|p| p.borrow().iter().any(|(k, _)| k == name))
}
fn alias_params(name: &str) -> Vec<String> {
    ALIAS_PARAMS.with(|p| p.borrow().iter().find(|(k, _)| k == name)
        .map(|(_, v)| v.clone()).unwrap_or_default())
}
// the summary of a function. Walked at its first use - the Python
// plane's rule - and the closure over the summaries walked so far is run
// again: a module-level name has its kind only once the module's own
// statement that binds it was converted, and the walk needs the kind to
// tell a typed container's scalar elements from objects anyone may hold
fn alias_fn(name: &str) -> Option<AliasFn> {
    ALIAS_FNS.with(|f| {
        let mut fns = f.borrow_mut();
        if !fns.iter().any(|(k, _, _)| k == name) {
            match alias_scan_named(name) {
                Some(new) => fns.push(new),
                None => return None,
            }
            alias_close(&mut fns);
        }
        fns.iter().find(|(k, _, _)| k == name).cloned()
    })
}
fn alias_class(cls: &str) -> Option<AliasClass> {
    ALIAS_CLASSES.with(|c| c.borrow().iter().find(|(k, _, _)| k == cls).cloned())
}
fn alias_method_of(cls: &str, m: &str) -> Option<String> {
    alias_class(cls).and_then(|(_, _, ms)| {
        ms.into_iter().find(|(n, _)| n == m).map(|(_, f)| f)
    })
}
// does a class of this module define a method called `m`? Then a call of
// that name may reach it, whatever the receiver
fn alias_user_method(m: &str) -> bool {
    ALIAS_CLASSES.with(|c| c.borrow().iter()
        .any(|(_, _, ms)| ms.iter().any(|(n, _)| n == m)))
}

// the kind of a class field, in the Python plane's kind names: "" for a
// scalar or an instance (never a container), "obj" for a dynamic field
fn alias_field_kind(t: &str) -> String {
    let c: String = t.chars().filter(|ch| *ch != ' ').collect();
    if matches!(c.as_str(), "int" | "float" | "bool" | "str" | "strbuf" | "Json")
        || alias_class(&c).is_some()
    {
        return String::new();
    }
    if is_obj_annotation(&c) { return "obj".into(); }
    match c.as_str() {
        "list[int]" => "rawlist_i64",
        "list[str]" => "rawlist_str",
        "list[float]" => "rawlist_f64",
        "list[Json]" => "rawlist_json",
        "dict[int,int]" => "rawdict_ii",
        "dict[int,float]" => "rawdict_if",
        "dict[str,int]" => "rawdict_si",
        "dict[str,float]" => "rawdict_sf",
        "dict[str,Json]" => "rawdict_sj",
        "dict[str,str]" => "rawdict_ss",
        _ => "obj",
    }
    .to_string()
}

// the class id of the elements of a list[Class] parameter, 0 for scalars
fn alias_elem_cid(ty: &str) -> i64 {
    if ty.starts_with("list:") {
        let el = &ty[5..];
        if !matches!(el, "int" | "float" | "str" | "json") {
            return class_cid(el);
        }
    }
    0
}

// the class of parameter number `index`: the method's own class for
// self, else a class written in the annotation
fn alias_param_class(info: &AliasInfo, index: usize) -> Option<String> {
    if index == 0 {
        if let Some(c) = &info.cls { return Some(c.clone()); }
    }
    if let Some(ann) = info.anns.get(index) {
        if ann.head() == "name" {
            let c = a_at(ann, 1).str_of();
            if alias_class(&c).is_some() { return Some(c); }
        }
    }
    None
}

// the provenance of `<base>.field` for each provenance of the base
fn alias_field_tags(info: &AliasInfo, base_tags: &[ATag], field: &str) -> Vec<ATag> {
    let mut out = Vec::new();
    for tag in base_tags {
        let i = match tag {
            ATag::P(i) => *i,
            _ => { out.push(ATag::U); continue; }
        };
        let mut kind: Option<String> = None;
        if let Some(cls) = alias_param_class(info, i) {
            if let Some((_, fields, _)) = alias_class(&cls) {
                if let Some((_, t)) = fields.into_iter().find(|(f, _)| f == field) {
                    kind = Some(alias_field_kind(&t));
                }
            }
        }
        match kind {
            None => out.push(ATag::U),
            Some(k) if k.is_empty() => {}
            Some(k) if k == "obj" => out.push(ATag::U),
            Some(k) => out.push(ATag::K(k)),
        }
    }
    out
}

// is the object behind `tag` a typed container? Its elements are scalars
// (a number, a str, an instance), never an object of the program
fn alias_typed_container(info: &AliasInfo, tag: &ATag) -> bool {
    match tag {
        ATag::P(i) => info.kinds.get(*i)
            .map(|k| k.starts_with("list:")).unwrap_or(false),
        ATag::K(_) => true,
        ATag::G(n) => alias_module_kind(n)
            .map(|k| alias_is_typed_family(&k)).unwrap_or(false),
        ATag::U => false,
    }
}

// is this exactly one parameter of a builtin kind (not a dynamic value,
// not an instance)?
fn alias_is_builtin_receiver(info: &AliasInfo, tags: &[ATag]) -> bool {
    if tags.len() != 1 { return false; }
    match &tags[0] {
        ATag::P(i) => match info.kinds.get(*i) {
            None => false,
            Some(k) => {
                !(k.is_empty() || k == "pyobj" || k == "none"
                    || k.starts_with("inst:"))
            }
        },
        _ => false,
    }
}

// does `x += v` store a NEW object in x? So it is for a str, a number,
// an instance or a dynamic value on every plane (the value is
// concatenated / added and the result stored); only a typed container
// extends in place
fn alias_aug_rebinds(s: &mut AliasCtx, info: &AliasInfo, target: &Val) -> bool {
    if !a_name(target) { return false; }
    let tags = s.tags_of(info, &a_text(a_at(target, 1)));
    if tags.is_empty() { return true; }
    if tags.len() != 1 { return false; }
    let kind: Option<String> = match &tags[0] {
        ATag::P(i) => info.kinds.get(*i).cloned(),
        ATag::G(n) => alias_module_kind(n),
        ATag::K(k) => Some(k.clone()),
        ATag::U => None,
    };
    match kind {
        None => false,
        Some(k) => {
            matches!(k.as_str(), "obj" | "str" | "buf" | "int" | "float" | "bool")
                || k.starts_with("inst:")
        }
    }
}

// does `case name:` capture the whole subject?
fn alias_whole_capture(pattern: &Val, name: &str) -> bool {
    pattern.head() == "match_as" && a_null(a_at(pattern, 1))
        && a_at(pattern, 2).str_of() == name
}

struct AliasInfo {
    params: Vec<String>,
    local: Vec<String>,
    anns: Vec<Val>,
    cls: Option<String>,
    kinds: Vec<String>, // parameter kinds, from the signatures
}

// the walk of one function body: `src` is what each name refers to at
// this point of the body (a nested block starts from a copy of it)
struct AliasCtx<'a> {
    src: Vec<(String, Vec<ATag>)>,
    rec: &'a mut AliasRec,
}

impl<'a> AliasCtx<'a> {
    fn find(&self, name: &str) -> Option<Vec<ATag>> {
        self.src.iter().find(|(n, _)| n == name).map(|(_, t)| t.clone())
    }
    fn put(&mut self, name: &str, tags: Vec<ATag>) {
        match self.src.iter_mut().find(|(n, _)| n == name) {
            Some(slot) => slot.1 = tags,
            None => self.src.push((name.to_string(), tags)),
        }
    }
    fn add_tags(&mut self, name: &str, tags: &[ATag]) {
        if tags.is_empty() { return; }
        let mut have = self.find(name).unwrap_or_default();
        for t in tags { a_push(&mut have, t.clone()); }
        self.put(name, have);
    }
    // a binding gives its target names exactly these provenances (an
    // empty list is a provenance too: a parameter rebound to a new object
    // is no longer the parameter)
    fn set_tags(&mut self, info: &AliasInfo, target: &Val, tags: &[ATag]) {
        let mut names = Vec::new();
        bound_names(target, &mut names);
        for n in names {
            if tags.is_empty() {
                if info.params.contains(&n) {
                    self.put(&n, vec![]);
                } else {
                    self.src.retain(|(k, _)| *k != n);
                }
            } else {
                self.put(&n, tags.to_vec());
            }
        }
    }
    // a nested statement list: it starts from a copy of the
    // provenances, and a new alias it creates is one after it too
    fn nested(&mut self, f: impl FnOnce(&mut Self)) {
        let outer = std::mem::take(&mut self.src);
        self.src = outer.clone();
        f(self);
        let inner = std::mem::replace(&mut self.src, outer);
        for (n, t) in inner { self.add_tags(&n, &t); }
    }
    fn scan(&mut self, info: &AliasInfo, stmts: &[Val]) {
        for st in stmts { self.stmt(info, st); }
    }
    fn block(&mut self, info: &AliasInfo, stmts: &[Val]) {
        self.nested(|s| s.scan(info, stmts));
    }
    // what a name refers to at this point of the body. Looking it up is
    // a read of that object: it goes into the function's events
    fn tags_of(&mut self, info: &AliasInfo, name: &str) -> Vec<ATag> {
        let t = self.find(name).unwrap_or_else(|| {
            if let Some(i) = info.params.iter().position(|p| p == name) {
                vec![ATag::P(i)]
            } else if info.local.iter().any(|l| l == name) {
                vec![]
            } else {
                // never bound here: a module-level name
                vec![ATag::G(name.to_string())]
            }
        });
        if !t.is_empty() { self.rec.ev.push(AEvent::T(t.clone())); }
        t
    }
    // the objects behind these provenances are changed in place
    fn mutate_tags(&mut self, tags: &[ATag]) {
        self.change_tags(tags, true);
    }
    // ...are stored somewhere or handed to a callee that may keep them.
    // `kept`: by somebody other than the answer (`keep.append(v)`), as
    // against a plain `return v`, whose copy comes back in the answer.
    // An object reached some other way than through a parameter is the
    // same hazard as a change of it (somebody may change it from where
    // it is stored) - but no change THIS function makes
    fn stored_tags(&mut self, tags: &[ATag], kept: bool) {
        for tag in tags {
            match tag {
                ATag::P(i) => {
                    a_push(&mut self.rec.escp, *i);
                    if kept { a_push(&mut self.rec.keptp, *i); }
                }
                _ => self.change_tags(std::slice::from_ref(tag), false),
            }
        }
    }
    fn change_tags(&mut self, tags: &[ATag], made_here: bool) {
        if !tags.is_empty() { self.rec.ev.push(AEvent::M(tags.to_vec())); }
        for tag in tags {
            match tag {
                ATag::P(i) => a_push(&mut self.rec.mutp, *i),
                ATag::U => self.rec.fu = true,
                ATag::G(n) => {
                    a_push(&mut self.rec.fg, tag.clone());
                    if made_here { a_push(&mut self.rec.mchg, n.clone()); }
                }
                _ => a_push(&mut self.rec.fg, tag.clone()),
            }
        }
    }
    // an expression whose VALUE is kept by someone else
    fn stored_arg(&mut self, info: &AliasInfo, node: &Val, kept: bool) {
        if a_name(node) {
            let t = self.tags_of(info, &a_text(a_at(node, 1)));
            self.stored_tags(&t, kept);
            return;
        }
        self.expr(info, node);
    }
    // a construct this walk cannot read (a nested function, a lambda,
    // try, with): every tracked name in it may be anything
    fn unknown_node(&mut self, info: &AliasInfo, node: &Val) {
        self.rec.unk = true;
        let mut reads = Vec::new();
        read_nodes(node, &mut reads, &[]);
        for n in reads {
            let t = self.tags_of(info, &n);
            self.stored_tags(&t, true);
        }
    }
    // the provenance of an element of `base`
    fn element_tags(&mut self, info: &AliasInfo, base: &Val) -> Vec<ATag> {
        if base.head() == "call" {
            let func = a_at(base, 1);
            let args = a_at(base, 2);
            if a_name(func) {
                let f = a_text(a_at(func, 1));
                if f == "range" && !alias_is_function(&f) { return vec![]; }
                if a_has(ALIAS_FRESH_CALLS, &f) || f == "enumerate" {
                    if !alias_is_function(&f) && !a_kids(args).is_empty() {
                        return self.element_tags(info, &a_kids(args)[0]);
                    }
                }
                return vec![ATag::U];
            }
            if func.head() == "attribute"
                && matches!(a_text(a_at(func, 2)).as_str(),
                    "keys" | "values" | "items" | "copy")
            {
                return self.element_tags(info, a_at(func, 1));
            }
            return vec![ATag::U];
        }
        let tags = if a_name(base) {
            self.tags_of(info, &a_text(a_at(base, 1)))
        } else if is_attribute(base) {
            let bt = self.value_tags(info, a_at(base, 1));
            alias_field_tags(info, &bt, &a_text(a_at(base, 2)))
        } else {
            return vec![ATag::U];
        };
        if tags.is_empty() {
            // a fresh container holds a tracked object only after a
            // store, and that store was noted as an escape
            return vec![];
        }
        if tags.len() == 1 && matches!(tags[0], ATag::P(_)) {
            // an element of a parameter is never the object of another
            // parameter: a typed container's elements are scalars, and a
            // dynamic container that reaches a callee as a typed copy
            // had scalar elements too
            return vec![];
        }
        if tags.iter().all(|t| alias_typed_container(info, t)) {
            // an element of a typed container is a scalar: nobody's object
            return vec![];
        }
        vec![ATag::U]
    }
    // the provenance of the VALUE of an expression (its reads were
    // scanned by the caller)
    fn value_tags(&mut self, info: &AliasInfo, node: &Val) -> Vec<ATag> {
        if !matches!(node, Val::List(_)) || a_kids(node).is_empty() {
            return vec![];
        }
        match node.head() {
            "name" => self.tags_of(info, &a_text(a_at(node, 1))),
            "attribute" => alias_field_tags(info,
                &self.value_tags(info, a_at(node, 1)), &a_text(a_at(node, 2))),
            "subscript" => self.element_tags(info, a_at(node, 1)),
            "if_expr" if a_kids(node).len() >= 4 => {
                let mut out = self.value_tags(info, a_at(node, 2));
                for m in self.value_tags(info, a_at(node, 3)) {
                    if !out.contains(&m) { out.push(m); }
                }
                out
            }
            "call" => self.result_tags(info, node),
            _ => vec![],
        }
    }
    // the provenance of a call's answer
    fn result_tags(&mut self, info: &AliasInfo, node: &Val) -> Vec<ATag> {
        let func = a_at(node, 1);
        if a_name(func) {
            let f = a_text(a_at(func, 1));
            if a_has(ALIAS_READ_CALLEES, &f) && !alias_is_function(&f)
                && !info.local.iter().any(|l| l == &f)
            {
                return vec![];
            }
            return vec![ATag::U];
        }
        if func.head() == "attribute" {
            let name = a_text(a_at(func, 2));
            if a_has(ALIAS_ELEM_METHODS, &name) {
                return self.element_tags(info, a_at(func, 1));
            }
            if a_has(ALIAS_FRESH_METHODS, &name) {
                // a copy of the receiver, or a view of it: a new object
                return vec![];
            }
            if a_has(ALIAS_READ_METHODS, &name) && !alias_user_method(&name) {
                // a builtin method (no class of the module defines one of
                // that name) answers a new value or a scalar, never an
                // object anyone else holds
                return vec![];
            }
            let recv_tags = self.value_tags(info, a_at(func, 1));
            if recv_tags.is_empty() {
                // an object this function made itself, or a scalar
                return vec![];
            }
            if alias_is_builtin_receiver(info, &recv_tags) {
                // a method of a str, a number or a typed container is a
                // builtin one: it answers a new value or a scalar (a
                // method of a dynamic value or of an instance may answer
                // an object someone else holds)
                return vec![];
            }
        }
        vec![ATag::U]
    }
    // `target = value`: the value's reads first, then the target refers
    // to what the value refers to
    fn bind(&mut self, info: &AliasInfo, target: &Val, value: &Val) {
        if a_name(value) {
            let t = self.tags_of(info, &a_text(a_at(value, 1)));
            self.set_tags(info, target, &t);
            return;
        }
        self.expr(info, value);
        let t = self.value_tags(info, value);
        self.set_tags(info, target, &t);
    }
    // the container written by `node[i] = v`, `del node[i]`,
    // `node.mutating_method()`
    fn mutate_target(&mut self, info: &AliasInfo, node: &Val) {
        if a_name(node) {
            let t = self.tags_of(info, &a_text(a_at(node, 1)));
            self.mutate_tags(&t);
            return;
        }
        if node.head() == "attribute" {
            let bt = self.value_tags(info, a_at(node, 1));
            let ft = alias_field_tags(info, &bt, &a_text(a_at(node, 2)));
            self.mutate_tags(&ft);
            if !a_name(a_at(node, 1)) { self.expr(info, a_at(node, 1)); }
            return;
        }
        if node.head() == "subscript" {
            // xs[i] = v / xs[i] += v changes the container behind the
            // base; the element it addresses is only read, so is the key
            let bt = self.value_tags(info, a_at(node, 1));
            self.mutate_tags(&bt);
            if !a_name(a_at(node, 1)) { self.expr(info, a_at(node, 1)); }
            self.expr(info, a_at(node, 2));
            return;
        }
        // a target this walk cannot place (a call's answer, an element):
        // whatever it changes, it cannot say
        self.rec.unk = true;
        self.expr(info, node);
    }
    // a comprehension: its targets are its own (they shadow)
    fn comp(&mut self, info: &AliasInfo, node: &Val) {
        self.nested(|s| {
            for gen in a_kids(a_at(node, 2)) {
                let iterable = a_at(gen, 1);
                if !a_name(iterable) { s.expr(info, iterable); }
                let mut names = Vec::new();
                bound_names(a_at(gen, 0), &mut names);
                let et = s.element_tags(info, iterable);
                for n in names { s.put(&n, et.clone()); }
                for cond in a_kids(a_at(gen, 2)) { s.expr(info, cond); }
            }
            if node.head() == "dict_comp" {
                for p in a_kids(a_at(node, 1)) { s.stored_arg(info, p, true); }
            } else {
                s.stored_arg(info, a_at(node, 1), true);
            }
        });
    }
    // argument `index` of a call to a user function: its reads, and
    // what its value refers to
    fn pass_arg(&mut self, info: &AliasInfo, arg: &Val, index: usize,
        entries: &mut Vec<(usize, Vec<ATag>)>) {
        let tags = if a_name(arg) {
            self.tags_of(info, &a_text(a_at(arg, 1)))
        } else {
            self.expr(info, arg);
            self.value_tags(info, arg)
        };
        entries.push((index, tags));
    }
    fn pass_kwargs(&mut self, info: &AliasInfo, params: &[String],
        kwargs: &Val, entries: &mut Vec<(usize, Vec<ATag>)>) {
        for pair in a_kids(kwargs) {
            if a_kids(pair).len() < 2 { continue; }
            let key = a_at(pair, 0).str_of();
            match params.iter().position(|p| *p == key) {
                Some(p) => self.pass_arg(info, a_at(pair, 1), p, entries),
                None => self.stored_arg(info, a_at(pair, 1), true),
            }
        }
    }
    // a call of a function defined in the module: one site for the
    // closure. `skip` is 1 for a method (its self is passed separately)
    fn user_call(&mut self, info: &AliasInfo, callee: &str, args: &Val,
        kwargs: &Val, skip: usize) {
        let params = alias_params(callee);
        let mut entries = Vec::new();
        for (i, a) in a_kids(args).iter().enumerate() {
            self.pass_arg(info, a, i + skip, &mut entries);
        }
        self.pass_kwargs(info, &params, kwargs, &mut entries);
        self.rec.ev.push(AEvent::C(callee.to_string(), entries));
    }
    // a callee this walk cannot look into (a function value, a method of
    // a receiver whose class is unknown): every tracked argument may be
    // kept and changed, and so may anything else
    fn unknown_call(&mut self, info: &AliasInfo, args: &Val, kwargs: &Val) {
        self.rec.unk = true;
        for a in a_kids(args) { self.stored_arg(info, a, true); }
        for pair in a_kids(kwargs) {
            if a_kids(pair).len() >= 2 { self.stored_arg(info, a_at(pair, 1), true); }
        }
    }
    // a record constructor: the arguments land in the fields of a fresh
    // instance. A parameter stored there is not an escape this walk
    // refuses: a typed field cannot hold a dynamic object, so the copy
    // is the conversion every such field makes, the function changed
    // nothing, and what the program does later to either of the two is
    // the field's own detachment. Anything else an argument refers to
    // may be changed through the instance
    fn ctor_call(&mut self, info: &AliasInfo, args: &Val, kwargs: &Val) {
        for a in a_kids(args) { self.ctor_arg(info, a); }
        for pair in a_kids(kwargs) {
            if a_kids(pair).len() >= 2 { self.ctor_arg(info, a_at(pair, 1)); }
        }
    }
    fn ctor_arg(&mut self, info: &AliasInfo, node: &Val) {
        if a_name(node) {
            let tags = self.tags_of(info, &a_text(a_at(node, 1)));
            for tag in tags {
                if !matches!(tag, ATag::P(_)) { self.mutate_tags(&[tag]); }
            }
            return;
        }
        self.expr(info, node);
    }
    // `recv.m(args)`: a method of a class this walk can name is a user
    // call; otherwise a builtin method (or one of a class it cannot name
    // here), which may change its receiver and keeps an argument unless
    // the method only reads it
    fn method(&mut self, info: &AliasInfo, func: &Val, args: &Val, kwargs: &Val) {
        let recv = a_at(func, 1);
        let name = a_text(a_at(func, 2));
        let mut recv_tags: Option<Vec<ATag>> = None;
        if a_name(recv) {
            recv_tags = Some(self.tags_of(info, &a_text(a_at(recv, 1))));
        }
        let mut target: Option<String> = None;
        if let Some(rt) = &recv_tags {
            if let [ATag::P(i)] = rt[..] {
                if let Some(cls) = alias_param_class(info, i) {
                    target = alias_method_of(&cls, &name);
                }
            }
        }
        if let Some(t) = target.clone().filter(|t| alias_is_function(t)) {
            let mut entries = vec![(0usize, recv_tags.clone().unwrap_or_default())];
            for (i, a) in a_kids(args).iter().enumerate() {
                self.pass_arg(info, a, i + 1, &mut entries);
            }
            let params = alias_params(&t);
            self.pass_kwargs(info, &params, kwargs, &mut entries);
            self.rec.ev.push(AEvent::C(t, entries));
            return;
        }
        let user_named = alias_user_method(&name);
        let reads_recv = a_has(ALIAS_READ_METHODS, &name) && !user_named;
        match &recv_tags {
            Some(rt) => {
                if !reads_recv { self.mutate_tags(rt); }
            }
            None if reads_recv => self.expr(info, recv),
            None => self.mutate_target(info, recv),
        }
        let reads_args = a_has(ALIAS_READ_ARG_METHODS, &name) && !user_named;
        for a in a_kids(args) {
            if reads_args { self.expr(info, a); } else { self.stored_arg(info, a, true); }
        }
        for pair in a_kids(kwargs) {
            if a_kids(pair).len() < 2 { continue; }
            if reads_args { self.expr(info, a_at(pair, 1)); }
            else { self.stored_arg(info, a_at(pair, 1), true); }
        }
    }
    // a call expression
    fn call(&mut self, info: &AliasInfo, node: &Val) {
        let func = a_at(node, 1);
        let args = a_at(node, 2);
        let kwargs = a_at(node, 3);
        if a_name(func) {
            let f = a_text(a_at(func, 1));
            let is_local = info.local.iter().any(|l| l == &f);
            if alias_is_function(&f) && !is_local {
                self.user_call(info, &f, args, kwargs, 0);
                return;
            }
            let is_class = alias_class(&f).is_some();
            if a_has(ALIAS_READ_CALLEES, &f) && !is_local && !is_class {
                for a in a_kids(args) { self.expr(info, a); }
                for pair in a_kids(kwargs) {
                    if a_kids(pair).len() >= 2 { self.expr(info, a_at(pair, 1)); }
                }
                return;
            }
            if is_class { self.ctor_call(info, args, kwargs); return; }
            self.unknown_call(info, args, kwargs);
            return;
        }
        if func.head() == "attribute" {
            self.method(info, func, args, kwargs);
            return;
        }
        self.expr(info, func);
        self.unknown_call(info, args, kwargs);
    }
    // an expression evaluated for its value: every tracked name in it is
    // read, unless the node stores the value or passes it on
    fn expr(&mut self, info: &AliasInfo, node: &Val) {
        let items = a_kids(node);
        if items.is_empty() { return; }
        let tag = match &items[0] {
            Val::Str(s) => s.as_str(),
            _ => {
                for child in items { self.expr(info, child); }
                return;
            }
        };
        match tag {
            "name" => {
                self.tags_of(info, &a_text(a_at(node, 1)));
            }
            "const" | "const_b" | "funcref" | "line" | "mark_bound"
            | "pass" | "break" | "continue" => {}
            "call" => self.call(info, node),
            "attribute" if items.len() >= 3 => {
                // a field read for its value: an object of a typed field
                // kind, or one this walk cannot place
                let held: Vec<ATag> = self.value_tags(info, node).into_iter()
                    .filter(|t| matches!(t, ATag::U | ATag::K(_))).collect();
                self.log_touch(&held);
                for child in items.iter().skip(1) { self.expr(info, child); }
            }
            "subscript" if items.len() >= 3 => {
                // an element read for its value. A name or a field as the
                // base tells what it holds in its own arm (an element of a
                // typed container is a scalar, nobody's object); anything
                // else - a call's answer, an element - may hold anything
                let base = a_at(node, 1);
                if !a_name(base) && !is_attribute(base) {
                    let held: Vec<ATag> = self.element_tags(info, base)
                        .into_iter().filter(|t| matches!(t, ATag::U)).collect();
                    self.log_touch(&held);
                }
                for child in items.iter().skip(1) { self.expr(info, child); }
            }
            "list" | "tuple" | "set" => {
                for el in a_kids(a_at(node, 1)) { self.stored_arg(info, el, true); }
            }
            "dict" => {
                for pair in a_kids(a_at(node, 1)) {
                    self.stored_arg(info, a_at(pair, 0), true);
                    self.stored_arg(info, a_at(pair, 1), true);
                }
            }
            "list_comp" | "dict_comp" | "set_comp" => self.comp(info, node),
            "lambda" | "func_def" | "yield" | "yield_from" | "starred" | "try"
            | "with" | "except" => self.unknown_node(info, node),
            _ => {
                for child in items.iter().skip(1) { self.expr(info, child); }
            }
        }
    }
    // objects read through something that is not a name of their own (a
    // field, an element): read here, in the walk's order
    fn log_touch(&mut self, tags: &[ATag]) {
        if !tags.is_empty() { self.rec.ev.push(AEvent::T(tags.to_vec())); }
    }
    // the expressions inside a match pattern (case c.v:)
    fn pattern(&mut self, info: &AliasInfo, p: &Val) {
        let items = a_kids(p);
        if items.is_empty() { return; }
        let tag = match &items[0] { Val::Str(s) => s.as_str(), _ => return };
        match tag {
            "match_value" if items.len() > 1 => self.expr(info, a_at(p, 1)),
            "match_as" if items.len() > 1 && !a_null(a_at(p, 1)) => {
                self.pattern(info, a_at(p, 1))
            }
            "match_or" | "match_sequence" if items.len() > 1 => {
                for sub in a_kids(a_at(p, 1)) { self.pattern(info, sub); }
            }
            "match_mapping" if items.len() > 2 => {
                for key in a_kids(a_at(p, 1)) { self.expr(info, key); }
                for sub in a_kids(a_at(p, 2)) { self.pattern(info, sub); }
            }
            "match_class" if items.len() > 2 => {
                self.expr(info, a_at(p, 1));
                for sub in a_kids(a_at(p, 2)) { self.pattern(info, sub); }
                if items.len() > 4 {
                    for sub in a_kids(a_at(p, 4)) { self.pattern(info, sub); }
                }
            }
            _ => {}
        }
    }
    // one statement, in its position of the body
    fn stmt(&mut self, info: &AliasInfo, st: &Val) {
        let items = a_kids(st);
        if items.is_empty() { return; }
        let op = match &items[0] {
            Val::Str(s) => s.as_str(),
            _ => {
                for child in items { self.stmt(info, child); }
                return;
            }
        };
        let n = items.len();
        match op {
            "assign" => {
                let target = a_at(st, 1);
                if let Val::Str(name) = target {
                    let tn = a_name_node(name);
                    self.bind(info, &tn, a_at(st, 2));
                } else if target.head() == "attribute" {
                    // obj.f = value rebinds the field (no container
                    // changes in place); the value is kept by the instance
                    self.expr(info, target);
                    self.stored_arg(info, a_at(st, 2), true);
                } else {
                    self.expr(info, st);
                }
            }
            "ann_assign" => {
                if n >= 3 {
                    if let Val::Str(name) = a_at(st, 1) {
                        let tn = a_name_node(name);
                        self.bind(info, &tn, a_at(st, 2));
                    }
                }
            }
            "aug_assign" => {
                if n >= 4 { self.expr(info, a_at(st, 3)); }
                if n >= 2 {
                    if alias_aug_rebinds(self, info, a_at(st, 1)) {
                        // x += v stores a NEW object in x: from here on x
                        // is no more what it was
                        self.set_tags(info, a_at(st, 1), &[]);
                    } else {
                        // xs += [x] extends a typed list in place
                        self.mutate_target(info, a_at(st, 1));
                    }
                }
            }
            "attribute_aug_assign" => {
                if n >= 5 { self.expr(info, a_at(st, 4)); }
                if n >= 4 {
                    let t = Val::List(vec![Val::Str("attribute".into()),
                        a_at(st, 1).clone(), a_at(st, 2).clone()]);
                    self.mutate_target(info, &t);
                }
            }
            // CPython's order: the value, the container, the key
            "subscript_assign" => {
                if n >= 4 {
                    self.stored_arg(info, a_at(st, 3), true);
                    self.mutate_target(info, a_at(st, 1));
                    self.expr(info, a_at(st, 2));
                }
            }
            "subscript_aug_assign" => {
                if n >= 5 {
                    self.mutate_target(info, a_at(st, 1));
                    self.expr(info, a_at(st, 2));
                    self.expr(info, a_at(st, 4));
                }
            }
            "delete" => {
                if n >= 3 {
                    self.mutate_target(info, a_at(st, 1));
                    self.expr(info, a_at(st, 2));
                }
            }
            "tuple_assign" => self.unpack(info, a_at(st, 1), a_at(st, 2)),
            "multi_assign" => {
                if n >= 2 {
                    for sub in a_kids(a_at(st, 1)) { self.stmt(info, sub); }
                }
            }
            "if" => {
                if n >= 4 {
                    self.expr(info, a_at(st, 1));
                    self.block(info, a_kids(a_at(st, 2)));
                    self.block(info, a_kids(a_at(st, 3)));
                }
            }
            "while" => {
                if n >= 3 {
                    // the body twice: a read before a change in it comes
                    // after that change in the next round
                    self.expr(info, a_at(st, 1));
                    self.block(info, a_kids(a_at(st, 2)));
                    self.expr(info, a_at(st, 1));
                    self.block(info, a_kids(a_at(st, 2)));
                }
            }
            "for" => {
                if n >= 4 { self.for_(info, st); }
            }
            "match" => {
                if n >= 3 { self.match_(info, st); }
            }
            "return" => {
                if n > 1 && !a_null(a_at(st, 1)) {
                    // the answer: a copy that comes back to the caller,
                    // not one somebody keeps
                    self.stored_arg(info, a_at(st, 1), false);
                }
            }
            "raise" => {
                // the exception's arguments are printed, nothing keeps them
                if n > 1 && !a_null(a_at(st, 1)) { self.raise_(info, a_at(st, 1)); }
            }
            "line" | "mark_bound" | "pass" | "break" | "continue" | "class_def"
            | "enum_def" => {}
            "func_def" => self.unknown_node(info, st),
            _ => self.expr(info, st),
        }
    }
    // a, b = value: a tuple literal hands each target what its element
    // refers to; anything else unpacks into unknown elements
    fn unpack(&mut self, info: &AliasInfo, targets: &Val, value: &Val) {
        let elems = a_kids(a_at(value, 1));
        let mut per: Option<Vec<Vec<ATag>>> = None;
        if value.head() == "tuple" && elems.len() == a_kids(targets).len() {
            let mut v = Vec::new();
            for el in elems {
                if a_name(el) {
                    v.push(self.tags_of(info, &a_text(a_at(el, 1))));
                } else {
                    self.expr(info, el);
                    v.push(vec![ATag::U]);
                }
            }
            per = Some(v);
        } else {
            self.expr(info, value);
        }
        for (i, t) in a_kids(targets).iter().enumerate() {
            match &per {
                None => self.set_tags(info, t, &[ATag::U]),
                Some(p) => self.set_tags(info, t, &p[i]),
            }
        }
    }
    // for target in iterable: the target names are the elements inside
    // the body, and after it (the last one)
    fn for_(&mut self, info: &AliasInfo, st: &Val) {
        let iterable = a_at(st, 2);
        if !a_name(iterable) { self.expr(info, iterable); }
        let mut names = Vec::new();
        bound_names(a_at(st, 1), &mut names);
        let et = self.element_tags(info, iterable);
        self.nested(|s| {
            for n in &names { s.put(n, et.clone()); }
            // the body twice: a read before a change in it comes after
            // that change in the next round
            s.scan(info, a_kids(a_at(st, 3)));
            s.scan(info, a_kids(a_at(st, 3)));
            if a_kids(st).len() > 4 { s.scan(info, a_kids(a_at(st, 4))); }
        });
    }
    // match subject: the patterns' expressions, then each case with its
    // captures (`case y:` binds the subject, a capture inside a larger
    // pattern binds a part of it)
    fn match_(&mut self, info: &AliasInfo, st: &Val) {
        self.expr(info, a_at(st, 1));
        let subj = a_at(st, 1);
        let subject_tags: Option<Vec<ATag>> = if a_name(subj) {
            Some(self.tags_of(info, &a_text(a_at(subj, 1))))
        } else {
            None
        };
        for case in a_kids(a_at(st, 2)) {
            if !(case.head() == "match_case" && a_kids(case).len() >= 4) {
                continue;
            }
            self.pattern(info, a_at(case, 1));
            let mut captures = Vec::new();
            pattern_captures(a_at(case, 1), &mut captures);
            self.nested(|s| {
                for n in &captures {
                    match &subject_tags {
                        Some(t) if !t.is_empty() => {
                            if alias_whole_capture(a_at(case, 1), n) {
                                s.put(n, t.clone());
                            } else {
                                s.put(n, vec![ATag::U]);
                            }
                        }
                        _ => s.put(n, vec![]),
                    }
                }
                if !a_null(a_at(case, 2)) { s.expr(info, a_at(case, 2)); }
                s.scan(info, a_kids(a_at(case, 3)));
            });
        }
    }
    // raise X(...): X is not a function of the program, its arguments
    // are evaluated (they may call) and printed
    fn raise_(&mut self, info: &AliasInfo, value: &Val) {
        if value.head() == "call" && a_name(a_at(value, 1))
            && !alias_is_function(&a_text(a_at(a_at(value, 1), 1)))
        {
            for arg in a_kids(a_at(value, 2)) {
                if !a_name(arg) { self.expr(info, arg); }
            }
            return;
        }
        self.expr(info, value);
    }
}

// the summary of one function: its own statements are walked here (no
// recursion into callees: each call is recorded with the provenance of
// its arguments); alias_close adds what the callees do
fn alias_scan_function(name: &str, cls: Option<&str>, fd: &Val) -> AliasFn {
    let params: Vec<String> = a_kids(a_at(fd, 2)).iter().map(|p| p.str_of()).collect();
    let mut local = Vec::new();
    for st in a_kids(a_at(fd, 3)) { locals_of(st, &mut local); }
    let info = AliasInfo {
        params: params.clone(),
        local,
        anns: a_kids(a_at(fd, 4)).to_vec(),
        cls: cls.map(|c| c.to_string()),
        kinds: FN_SIGS.with(|s| s.borrow().iter().find(|(k, _, _)| k == name)
            .map(|(_, a, _)| a.clone()).unwrap_or_default()),
    };
    let mut rec = AliasRec::default();
    let mut ctx = AliasCtx {
        src: params.iter().enumerate()
            .map(|(i, p)| (p.clone(), vec![ATag::P(i)])).collect(),
        rec: &mut rec,
    };
    ctx.scan(&info, a_kids(a_at(fd, 3)));
    (name.to_string(), params, rec)
}

// the function reads the object behind `tag`: it is one of the objects it
// reads at all, and one it reads after changing the copy of every
// parameter in `live`
fn alias_touch(rec: &mut AliasRec, tag: ATag, live: &[usize]) -> bool {
    let mut changed = a_add(&mut rec.tg, tag.clone());
    for index in live {
        if a_add(&mut rec.hz, (*index, tag.clone())) { changed = true; }
    }
    changed
}

// everything the argument of parameter `index` refers to
fn alias_entry_tags(entries: &[(usize, Vec<ATag>)], index: usize) -> Vec<ATag> {
    let mut out = Vec::new();
    for (i, tags) in entries {
        if *i != index { continue; }
        for t in tags {
            if !out.contains(t) { out.push(t.clone()); }
        }
    }
    out
}

// a tag of the callee's, in the caller's terms: the object of its
// parameter j is what the caller passed for j
fn alias_map_tags(tag: &ATag, entries: &[(usize, Vec<ATag>)]) -> Vec<ATag> {
    match tag {
        ATag::P(j) => alias_entry_tags(entries, *j),
        _ => vec![tag.clone()],
    }
}

// One pass over the function `this`'s events, in order. `live` is the
// set of parameters whose copy has (possibly) been changed so far:
// whatever is read after that is a hazard with them. Answers whether
// anything new was recorded. The other summaries are read as they stand
// in `fns` (the order of the updates changes nothing but the number of
// rounds: the sets only grow); a function met here for the first time is
// walked at once, and its callers see it in the next round.
fn alias_replay(rec: &mut AliasRec, this: &str, fns: &mut Vec<AliasFn>) -> bool {
    let mut changed = false;
    let mut live: Vec<usize> = Vec::new();
    let events = rec.ev.clone();
    for event in &events {
        match event {
            AEvent::M(tags) => {
                for tag in tags {
                    if let ATag::P(i) = tag { a_push(&mut live, *i); }
                }
            }
            AEvent::T(tags) => {
                for tag in tags {
                    if alias_touch(rec, tag.clone(), &live) { changed = true; }
                }
            }
            AEvent::C(callee, entries) => {
                if !fns.iter().any(|(k, _, _)| k == callee) {
                    // not walked yet: walk it now (its callers see it in
                    // the next round)
                    if let Some(f) = alias_scan_named(callee) { fns.push(f); }
                    changed = true;
                }
                // the function's own summary as it stands at this point
                // of the pass (a recursive call), else the callee's
                let (ctg, chz, cmut, cesc, ckpt, cfg, cmchg, cfu, cunk) = if callee == this {
                    (rec.tg.clone(), rec.hz.clone(), rec.mutp.clone(),
                     rec.escp.clone(), rec.keptp.clone(), rec.fg.clone(),
                     rec.mchg.clone(), rec.fu, rec.unk)
                } else {
                    match fns.iter().find(|(k, _, _)| k == callee) {
                        Some((_, _, c)) => (c.tg.clone(), c.hz.clone(),
                            c.mutp.clone(), c.escp.clone(), c.keptp.clone(),
                            c.fg.clone(), c.mchg.clone(), c.fu, c.unk),
                        None => continue,
                    }
                };
                // everything the callee reads, it reads here
                for tag in &ctg {
                    for mapped in alias_map_tags(tag, entries) {
                        if alias_touch(rec, mapped, &live) { changed = true; }
                    }
                }
                // and what it reads after changing one of the copies it
                // was given is read after the caller's own change of that
                // same object
                for (cindex, ctag) in &chz {
                    for here in alias_entry_tags(entries, *cindex) {
                        let ATag::P(p) = here else { continue; };
                        for mapped in alias_map_tags(ctag, entries) {
                            if a_add(&mut rec.hz, (p, mapped)) { changed = true; }
                        }
                    }
                }
                for (index, tags) in entries {
                    let km = cmut.contains(index);
                    let ke = cesc.contains(index);
                    let kk = ckpt.contains(index);
                    for tag in tags {
                        match tag {
                            ATag::P(p) => {
                                if km {
                                    a_push(&mut live, *p);
                                    if a_add(&mut rec.mutp, *p) { changed = true; }
                                }
                                if ke && a_add(&mut rec.escp, *p) { changed = true; }
                                if kk && a_add(&mut rec.keptp, *p) { changed = true; }
                            }
                            _ if km => {
                                // the callee changes an object this
                                // function reached some other way
                                if matches!(tag, ATag::U) {
                                    if !rec.fu { rec.fu = true; changed = true; }
                                } else {
                                    if a_add(&mut rec.fg, tag.clone()) { changed = true; }
                                    if let ATag::G(n) = tag {
                                        if a_add(&mut rec.mchg, n.clone()) { changed = true; }
                                    }
                                }
                            }
                            _ => {}
                        }
                    }
                }
                // what the callee changes anywhere it runs
                for tag in &cfg {
                    if a_add(&mut rec.fg, tag.clone()) { changed = true; }
                }
                for n in &cmchg {
                    if a_add(&mut rec.mchg, n.clone()) { changed = true; }
                }
                if cfu && !rec.fu { rec.fu = true; changed = true; }
                if cunk && !rec.unk { rec.unk = true; changed = true; }
            }
        }
    }
    changed
}

// Replay every function's events in order, round after round, until
// nothing changes. Optimistic, like every dataflow closure: the sets only
// grow, and they stop at the least solution - a group of functions that
// only read what they hand around stays read-only.
fn alias_close(fns: &mut Vec<AliasFn>) {
    let mut changed = true;
    while changed {
        changed = false;
        let mut i = 0;
        while i < fns.len() {
            let this = fns[i].0.clone();
            let mut rec = std::mem::take(&mut fns[i].2);
            if alias_replay(&mut rec, &this, fns) { changed = true; }
            fns[i].2 = rec;
            i += 1;
        }
    }
}

// the summary of the function the converter converts under `name`:
// its own statements walked (alias_close adds what its callees do)
fn alias_scan_named(name: &str) -> Option<AliasFn> {
    let key = if name == "__silu_user_main" { "main" } else { name };
    ALIAS_DEFS.with(|d| d.borrow().iter().find(|(k, _, _)| k == key)
        .map(|(_, c, fd)| alias_scan_function(key, c.as_deref(), fd)))
}

// the tables the copy-back decisions read: the classes of the module,
// every function's parameters, and the definitions the own-name walk and
// the summaries come from (a summary is walked at its first use)
fn alias_build(stmts: &[Val]) {
    let mut classes: Vec<AliasClass> = Vec::new();
    for st in stmts {
        if st.head() != "class_def" { continue; }
        let cname = a_text(a_at(st, 1));
        let mut fields = Vec::new();
        let mut methods = Vec::new();
        for b in a_kids(a_at(st, 3)) {
            match b.head() {
                "ann_assign" => {
                    let f = a_at(b, 1).str_of();
                    if !f.is_empty() {
                        fields.push((f, annotation_text(a_at(b, 3))));
                    }
                }
                "func_def" => {
                    let m = a_text(a_at(b, 1));
                    methods.push((m.clone(), format!("{}__{}", cname, m)));
                }
                _ => {}
            }
        }
        classes.push((cname, fields, methods));
    }
    let param_names = |fd: &Val| -> Vec<String> {
        a_kids(a_at(fd, 2)).iter().map(|p| p.str_of()).collect()
    };
    let mut names: Vec<(String, Vec<String>)> = Vec::new();
    for st in stmts {
        if st.head() == "func_def" {
            names.push((a_text(a_at(st, 1)), param_names(st)));
        }
    }
    for (cname, _, methods) in &classes {
        if methods.is_empty() { continue; }
        for st in stmts {
            if st.head() != "class_def" || a_text(a_at(st, 1)) != *cname { continue; }
            for b in a_kids(a_at(st, 3)) {
                if b.head() == "func_def" {
                    names.push((format!("{}__{}", cname, a_text(a_at(b, 1))),
                        param_names(b)));
                }
            }
        }
    }
    ALIAS_PARAMS.with(|n| *n.borrow_mut() = names);
    ALIAS_CLASSES.with(|c| *c.borrow_mut() = classes);
    // the module's own code and every function's definition, for the
    // own-name walk (methods by the name they are converted under)
    ALIAS_MODULE_BODY.with(|m| *m.borrow_mut() = stmts.to_vec());
    let mut defs: Vec<(String, Option<String>, Val)> = Vec::new();
    for st in stmts {
        if st.head() == "func_def" {
            defs.push((a_text(a_at(st, 1)), None, st.clone()));
        }
    }
    for st in stmts {
        if st.head() != "class_def" { continue; }
        let cname = a_text(a_at(st, 1));
        for b in a_kids(a_at(st, 3)) {
            if b.head() == "func_def" {
                defs.push((format!("{}__{}", cname, a_text(a_at(b, 1))),
                    Some(cname.clone()), b.clone()));
            }
        }
    }
    ALIAS_DEFS.with(|d| *d.borrow_mut() = defs);
    // no summary is walked here: alias_fn walks a function at its first
    // use (the module's own statements are converted first, and a
    // module-level name's kind is known from then on)
    ALIAS_FNS.with(|f| *f.borrow_mut() = Vec::new());
}


// the module-level registries as they stand between functions
fn alias_modules() -> ModuleNames {
    ALIAS_MODULE.with(|m| m.borrow().clone()).unwrap_or_else(module_names)
}

// the kind of a module-level name, in the Python plane's kind names
// (None: no module variable of that name)
fn alias_module_kind(name: &str) -> Option<String> {
    let m = alias_modules();
    if m.pyobjs.iter().any(|n| n == name) { return Some("obj".into()); }
    if m.strs.iter().any(|n| n == name) { return Some("str".into()); }
    if m.floats.iter().any(|n| n == name) { return Some("float".into()); }
    if m.jsons.iter().any(|n| n == name) { return Some("json".into()); }
    if m.lists.iter().any(|n| n == name) {
        let el = m.list_elem.iter().find(|(n, _)| n == name)
            .map(|(_, e)| e.clone()).unwrap_or_else(|| "int".into());
        return Some(alias_list_family_of(&el));
    }
    if m.dicts.iter().any(|n| n == name) {
        let key = m.dict_keys.iter().find(|(n, _)| n == name)
            .map(|(_, t)| t.clone()).unwrap_or_else(|| "int".into());
        let val = m.dict_vals.iter().find(|(n, _)| n == name)
            .map(|(_, t)| t.clone()).unwrap_or_else(|| "int".into());
        return Some(format!("rawdict_{}_{}", alias_family_letter(&key),
            alias_family_letter(&val)));
    }
    if m.global_ty.iter().any(|(n, _)| n == name) { return Some("inst".into()); }
    None
}

// the family of a typed dict NAME (None for any other expression)
fn alias_dict_family(a: &Val) -> Option<String> {
    let conv = raw_dict_expr_tag(a)?;
    Some(format!("rawdict_{}", &conv["rawdict_to_pydict_".len()..]))
}

fn alias_family_letter(ty: &str) -> char {
    match ty {
        "int" => 'i',
        "float" => 'f',
        "str" => 's',
        _ => '?',
    }
}

fn alias_list_family_of(elem: &str) -> String {
    match elem {
        "int" => "rawlist_i64",
        "float" => "rawlist_f64",
        "str" => "rawlist_str",
        _ => "?",
    }
    .to_string()
}

// what an argument of the call is (None: a scalar or a fresh literal;
// "obj": a dynamic value): two arguments of one family may be the same
// object. A typed value that is not a name ("?") may be any typed one
fn alias_arg_family(a: &Val, av: &Typed) -> Option<String> {
    match av {
        Typed::Pyo(_) => Some("obj".into()),
        Typed::Inst(_) | Typed::Str(_) => {
            if a.head() != "name" {
                // an instance an expression builds (a constructor call, a
                // function's or a method's answer) is never a typed
                // container: it is nobody's argument of this call
                if inst_cls_of_expr(a).is_some() { return None; }
                return Some("?".into());
            }
            if let Some(f) = alias_dict_family(a) { return Some(f); }
            if raw_str_list_expr(a) { return Some("rawlist_str".into()); }
            match raw_other_list_expr(a) {
                Some(el) => Some(alias_list_family_of(&el)),
                None => Some("str".into()),
            }
        }
        _ => None,
    }
}

// the family of a list NAME handed to a typed list parameter: the
// dynamic kind when it was unboxed into a copy, else its typed one
fn alias_is_typed_family(f: &str) -> bool {
    f.starts_with("rawlist_") || f.starts_with("rawdict_")
}

fn alias_unboxed_family(a: &Val, dynamic: bool) -> Option<String> {
    if dynamic {
        Some("obj".into())
    } else {
        alias_arg_family(a, &Typed::Inst(String::new()))
    }
}

// may an object of kind `other` be the very object of family `fam`?
fn alias_may_alias(other: &Option<String>, fam: &str) -> bool {
    match other {
        None => false,
        Some(o) => o == fam || (o == "?" && fam != "obj"),
    }
}

// does the function only READ the object of its parameter number
// `index`? A function that changes something this walk cannot place may
// have reached the parameter that way, so it does not count as a reader.
fn alias_reads(fname: &str, index: usize) -> bool {
    match alias_fn(fname) {
        Some((_, _, rec)) => {
            !rec.mutp.contains(&index) && !rec.escp.contains(&index) && !rec.fu
                && !rec.unk
        }
        None => true,
    }
}

// are two arguments of a call two objects? They are when they are not
// the same name (`one`, with its node) and each of them is own
// (`one_own` for the first; `two` may be a position the call does not
// pass)
fn alias_two_objects(one: &str, two: Option<&Val>, one_own: bool) -> bool {
    if let Some(t) = two {
        if a_name(t) && a_text(a_at(t, 1)) == one { return false; }
    }
    if !one_own { return false; }
    two.map(alias_arg_is_own).unwrap_or(false)
}

// of the module-level names among `tags` that may be the object the
// argument `arg` named, the first by name (None when there is none, and
// never the very name the argument is when it is own: such an argument
// is nobody else's object)
fn alias_pick_module<'a>(tags: impl Iterator<Item = &'a ATag>, arg: &str,
    own: bool, fam: &str) -> Option<String> {
    let mut best: Option<String> = None;
    for tag in tags {
        let ATag::G(n) = tag else { continue; };
        if !alias_may_alias(&alias_module_kind(n), fam) { continue; }
        if own && n != arg { continue; }
        if best.as_deref().map_or(true, |b| n.as_str() < b) {
            best = Some(n.clone());
        }
    }
    best
}

// the same for the instance fields of a typed container kind among
// `tags`: the first by kind; None when there is none, and always for an
// own argument (no field holds an own object)
fn alias_pick_field<'a>(tags: impl Iterator<Item = &'a ATag>, own: bool,
    fam: &str) -> Option<String> {
    if own { return None; }
    let mut best: Option<String> = None;
    for tag in tags {
        let ATag::K(k) = tag else { continue; };
        if !alias_may_alias(&Some(k.clone()), fam) { continue; }
        if best.as_deref().map_or(true, |b| k.as_str() < b) {
            best = Some(k.clone());
        }
    }
    best
}

// Does the answer of `fname` name its parameter `index` among what the
// copy it answers may be of? (The Python planes' `_detach_answer` terms;
// here the oracle's own `answer_sources`.)
fn alias_answer_names_param(fname: &str, index: usize) -> bool {
    match answer_sources(fname) {
        Some((srcs, _)) => srcs.iter().any(|s| *s == ASrc::Param(index)),
        None => false,
    }
}

// A container NAME crossed between the typed and the dynamic world at
// this call: the callee received a copy of it. Answers whether the
// function changes that copy (it has to go back into the caller's object
// after the call). `fams` says what each argument of the call is, `fam`
// this one; `args` are the call's argument nodes and `skip` the number
// of leading parameters they do not cover (a method's self). Refused
// first, loudly: a callee that gives the copy out of the call, or that
// may reach the caller's object a second time (to change it again, or to
// read it once it has changed its copy) through another parameter, a
// module-level name, an instance field of the same kind, an object this
// walk cannot place - its two views of one object could not be merged,
// and one of them would answer stale values. None of the second-time
// rules applies to an OWN argument (nobody else can reach it), but the
// very module-level name the function changes. Of several applicable
// refusals the first in a fixed order is taken (a parameter by position,
// a module-level name by name, a field kind by kind): the planes close
// the call graph in different orders, and must still name the same one.
fn alias_needs_back(fname: &str, index: usize, arg: &str, args: &[Val],
    skip: usize, fams: &[Option<String>], fam: &str,
    noun_override: Option<&str>, answer_only: bool) -> bool {
    let Some((_, params, rec)) = alias_fn(fname) else { return false; };
    if !rec.mutp.contains(&index) && !rec.escp.contains(&index) && !rec.fu
        && !rec.unk {
        return false;
    }
    let noun = noun_override.unwrap_or(
        if fam.starts_with("rawdict_") { "dict" } else { "list" });
    let pname = params.get(index).cloned()
        .unwrap_or_else(|| format!("{}", index + 1));
    let arg_desc = if arg.is_empty() {
        format!("argument {}", index + 1)
    } else {
        format!("the argument '{}'", arg)
    };
    let head = format!(
        "cannot compile the call of '{}' with {} (a {} of another representation inside '{}', where its parameter '{}' is a copy): ",
        fname, arg_desc, noun, fname, pname);
    let own = index.checked_sub(skip).and_then(|i| args.get(i))
        .map(alias_arg_is_own).unwrap_or(false);
    // the node of the argument at position `other`, if the call passes one
    let node = |other: usize| other.checked_sub(skip).and_then(|i| args.get(i));
    if rec.escp.contains(&index) {
        // the copy may leave the callee in its answer, which nobody else
        // keeps: the Python planes follow that copy from the call site
        // (their `_alias_answer_only`, the detached-alias check) and
        // compile the program where nothing sees the copy and its source
        // apart. This oracle does not follow an answer out of a call.
        if answer_only && !rec.keptp.contains(&index)
            && alias_answer_names_param(fname, index) {
            bail(&format!(
                "cannot compile the call of '{}' with {} (a {} of another representation inside '{}', where its parameter '{}' is a copy): the function gives that copy out of the call in its answer only, and this oracle does not follow an answer out of a call - the Python planes follow it and refuse only where the program would see the copy and its source apart",
                fname, arg_desc, noun, fname, pname));
        }
        bail(&format!("{}the function gives that copy out of the call - it is returned or stored - and a copy that outlives the call would detach from the original", head));
    }
    if rec.unk {
        bail(&format!("{}the function has a construct this analysis cannot read (a nested function, a call through a function value), and that may reach the same {}", head, noun));
    }
    for other in 0..fams.len() {
        if other == index || !rec.mutp.contains(&other) { continue; }
        if !alias_may_alias(&fams[other], fam) { continue; }
        if alias_two_objects(arg, node(other), own) { continue; }
        let other_name = params.get(other).cloned()
            .unwrap_or_else(|| format!("number {}", other + 1));
        bail(&format!(
            "{}the function changes its parameter '{}' in place as well, and that may be the same {}",
            head, other_name, noun));
    }
    if let Some(n) = alias_pick_module(rec.fg.iter(), arg, own, fam) {
        bail(&format!(
            "{}the function changes the module-level name '{}' in place, and that may be the same {}",
            head, n, noun));
    }
    if let Some(k) = alias_pick_field(rec.fg.iter(), own, fam) {
        bail(&format!(
            "{}the function changes an instance field of kind '{}' in place, and that may be the same {}",
            head, k, noun));
    }
    if rec.fu && !own {
        bail(&format!("{}the function changes in place a container this analysis cannot place (a call result, an element, a field of unknown type), and that may be the same {}", head, noun));
    }
    // what the function reads after changing its copy of this parameter
    for other in 0..fams.len() {
        if other == index || !rec.hz.contains(&(index, ATag::P(other))) {
            continue;
        }
        if !alias_may_alias(&fams[other], fam) { continue; }
        if alias_two_objects(arg, node(other), own) { continue; }
        let other_name = params.get(other).cloned()
            .unwrap_or_else(|| format!("number {}", other + 1));
        bail(&format!(
            "{}the function reads its parameter '{}' after changing its copy, and that may be the same {}",
            head, other_name, noun));
    }
    let hazards = || rec.hz.iter().filter(|(i, _)| *i == index).map(|(_, t)| t);
    if let Some(n) = alias_pick_module(hazards(), arg, own, fam) {
        bail(&format!(
            "{}the function reads the module-level name '{}' after changing its copy, and that may be the same {}",
            head, n, noun));
    }
    if let Some(k) = alias_pick_field(hazards(), own, fam) {
        bail(&format!(
            "{}the function reads an instance field of kind '{}' after changing its copy, and that may be the same {}",
            head, k, noun));
    }
    if !own && rec.hz.contains(&(index, ATag::U)) {
        bail(&format!("{}the function reads a container this analysis cannot place (a call result, an element, a field of unknown type) after changing its copy, and that may be the same {}", head, noun));
    }
    true
}

// ---- own names -------------------------------------------------------------
// (the mirror of the Python plane's `_alias_own_*` walk) An argument is
// OWN when nobody else can reach its object: an expression that built it,
// or a name of the scope that is bound only to such expressions and never
// gave its object away (it is nobody's right-hand side, argument of a
// call that may keep it, element, stored value or result). A parameter is
// never own. The module's table also follows its names through every
// function of the module, where they are read (and can be handed on)
// without being rebound.
//
// The walk of one scope. `shadow` is the set of names of another scope
// (the scope's parameters; inside a function of the module, that
// function's own names), `foreign` is set inside those functions, and
// `fn_scope` says the scope classified is a function's (in the module's
// scope a nested function is walked for the module's names; in a
// function's it is a construct of its own).

#[derive(Default)]
struct OwnWalk {
    own: Vec<String>,  // names bound to objects an expression of their own built
    bad: Vec<String>,  // ...or, some time, to one that came from elsewhere
    flow: Vec<String>, // names that gave their object away
    shadow: Vec<String>,
    foreign: bool,
    fn_scope: bool,
}

fn own_has(v: &[String], n: &str) -> bool { v.iter().any(|x| x == n) }
fn own_push(v: &mut Vec<String>, n: &str) {
    if !own_has(v, n) { v.push(n.to_string()); }
}

impl OwnWalk {
    fn stmts(&mut self, stmts: &[Val]) {
        for st in stmts { self.stmt(st); }
    }
    // the name gave its object away
    fn flow(&mut self, name: &str) {
        if !own_has(&self.shadow, name) { own_push(&mut self.flow, name); }
    }
    // a binding in the scope classified: to an object an expression built
    // (fresh), or to one that came from somewhere else. Inside a function
    // of the module's scope a name it does not bind itself cannot be
    // rebound (there is no `global`); should the walk see one, it counts
    // as handed on
    fn bound(&mut self, name: &str, fresh: bool) {
        if own_has(&self.shadow, name) { return; }
        if self.foreign {
            own_push(&mut self.flow, name);
            return;
        }
        own_push(&mut self.own, name);
        if !fresh { own_push(&mut self.bad, name); }
    }
    // `name = value`: the value is kept by the name
    fn bind(&mut self, name: &str, value: &Val) {
        self.expr(value, true);
        let fresh = alias_arg_is_fresh(value);
        self.bound(name, fresh);
    }
    // a construct this walk does not follow (a nested function, a
    // lambda, try, with): every name of the scope it reads, it may keep
    fn unknown(&mut self, node: &Val) {
        let mut reads = Vec::new();
        read_nodes(node, &mut reads, &[]);
        for n in reads { self.flow(&n); }
    }
    // a function defined in the scope classified. In a function's scope
    // it is a construct of its own. In the module's scope its own names
    // are its: the walk goes on inside it for the module's names, in
    // foreign mode
    fn nested(&mut self, st: &Val) {
        if self.fn_scope && !self.foreign {
            self.unknown(st);
            return;
        }
        let saved = std::mem::take(&mut self.shadow);
        self.shadow = saved.clone();
        for p in a_kids(a_at(st, 2)) { own_push(&mut self.shadow, &p.str_of()); }
        let mut local = Vec::new();
        locals_of(a_at(st, 3), &mut local);
        for n in &local { own_push(&mut self.shadow, n); }
        self.foreign = true;
        self.fn_scope = true;
        self.stmts(a_kids(a_at(st, 3)));
        self.foreign = false;
        self.fn_scope = false;
        self.shadow = saved;
    }
    // one statement of the scope classified
    fn stmt(&mut self, st: &Val) {
        let items = a_kids(st);
        if items.is_empty() { return; }
        let op = match &items[0] {
            Val::Str(s) => s.as_str(),
            _ => {
                for child in items { self.stmt(child); }
                return;
            }
        };
        let n = items.len();
        match op {
            "assign" => {
                let target = a_at(st, 1);
                let value = a_at(st, 2);
                if let Val::Str(name) = target {
                    self.bind(name, value);
                    return;
                }
                if a_name(target) {
                    let name = a_text(a_at(target, 1));
                    self.bind(&name, value);
                    return;
                }
                // a field or an element is bound: the value is kept by
                // the object that holds it
                self.expr(target, false);
                self.expr(value, true);
            }
            "ann_assign" => {
                if let Val::Str(name) = a_at(st, 1) {
                    if n >= 3 && !a_null(a_at(st, 2)) {
                        self.bind(name, a_at(st, 2));
                    }
                }
            }
            // xs += v extends a typed container in place: nothing is
            // bound, and v is read
            "aug_assign" => {
                if n > 3 { self.expr(a_at(st, 3), false); }
            }
            "subscript_assign" => {
                if n >= 4 {
                    self.expr(a_at(st, 1), false);
                    self.expr(a_at(st, 2), false);
                    self.expr(a_at(st, 3), true);
                }
            }
            "tuple_assign" => {
                if n >= 3 { self.unpack(a_at(st, 1), a_at(st, 2)); }
            }
            "multi_assign" => {
                if n >= 2 {
                    for sub in a_kids(a_at(st, 1)) { self.stmt(sub); }
                }
            }
            "if" => {
                if n >= 4 {
                    self.expr(a_at(st, 1), false);
                    self.stmts(a_kids(a_at(st, 2)));
                    self.stmts(a_kids(a_at(st, 3)));
                }
            }
            "while" => {
                if n >= 3 {
                    self.expr(a_at(st, 1), false);
                    self.stmts(a_kids(a_at(st, 2)));
                }
            }
            "for" => {
                if n >= 4 {
                    self.expr(a_at(st, 2), false);
                    let mut names = Vec::new();
                    bound_names(a_at(st, 1), &mut names);
                    // the target names are bound to elements of the
                    // iterable: objects that came from somewhere else
                    for name in &names { self.bound(name, false); }
                    self.stmts(a_kids(a_at(st, 3)));
                    if n > 4 { self.stmts(a_kids(a_at(st, 4))); }
                }
            }
            "match" => self.match_(st),
            "return" => {
                if n > 1 && !a_null(a_at(st, 1)) { self.expr(a_at(st, 1), true); }
            }
            "raise" => {
                // the exception's arguments are evaluated and printed
                if n > 1 && !a_null(a_at(st, 1)) { self.raise_(a_at(st, 1)); }
            }
            "line" | "mark_bound" | "pass" | "break" | "continue" | "enum_def" => {}
            "class_def" => {
                // the methods of a class of the module's scope are
                // functions of it (a class inside a function is a
                // construct of its own)
                if self.fn_scope && !self.foreign {
                    self.unknown(st);
                    return;
                }
                for sub in a_kids(a_at(st, 3)) { self.stmt(sub); }
            }
            "func_def" => self.nested(st),
            // an element or a field is changed in place; its base and the
            // value are read
            "delete" | "subscript_aug_assign" | "attribute_aug_assign" => {
                for child in items.iter().skip(1) { self.expr(child, false); }
            }
            _ => self.expr(st, false),
        }
    }
    // a, b = value: a tuple literal of as many elements hands each
    // target what its element refers to; anything else hands it an
    // element of an object that came from somewhere else
    fn unpack(&mut self, targets: &Val, value: &Val) {
        let tel = a_kids(targets);
        let vel = a_kids(value);
        let mut per: Option<&[Val]> = None;
        if value.head() == "tuple" && vel.len() == tel.len() {
            for el in vel { self.expr(el, true); }
            per = Some(vel);
        } else {
            self.expr(value, true);
        }
        for (i, t) in tel.iter().enumerate() {
            let fresh = match per {
                Some(p) => !a_name(&p[i]) && alias_arg_is_fresh(&p[i]),
                None => false,
            };
            let mut names = Vec::new();
            bound_names(t, &mut names);
            for name in &names { self.bound(name, fresh); }
        }
    }
    // match subject: the patterns' expressions, then each case with its
    // captures. A capture is bound to the subject or to a part of it;
    // one of the whole subject hands it over
    fn match_(&mut self, st: &Val) {
        self.expr(a_at(st, 1), false);
        for case in a_kids(a_at(st, 2)) {
            if !(case.head() == "match_case" && a_kids(case).len() >= 4) {
                continue;
            }
            self.pattern(a_at(case, 1));
            let mut captures = Vec::new();
            pattern_captures(a_at(case, 1), &mut captures);
            for name in &captures {
                self.bound(name, false);
                if a_name(a_at(st, 1))
                    && alias_whole_capture(a_at(case, 1), name) {
                    let subj = a_text(a_at(a_at(st, 1), 1));
                    self.flow(&subj);
                }
            }
            if !a_null(a_at(case, 2)) { self.expr(a_at(case, 2), false); }
            self.stmts(a_kids(a_at(case, 3)));
        }
    }
    // the expressions inside a match pattern (case c.v:)
    fn pattern(&mut self, p: &Val) {
        let items = a_kids(p);
        if items.is_empty() { return; }
        let tag = match &items[0] { Val::Str(s) => s.as_str(), _ => return };
        match tag {
            "match_value" if items.len() > 1 => self.expr(a_at(p, 1), false),
            "match_as" if items.len() > 1 && !a_null(a_at(p, 1)) => {
                self.pattern(a_at(p, 1))
            }
            "match_or" | "match_sequence" if items.len() > 1 => {
                for sub in a_kids(a_at(p, 1)) { self.pattern(sub); }
            }
            "match_mapping" if items.len() > 2 => {
                for key in a_kids(a_at(p, 1)) { self.expr(key, false); }
                for sub in a_kids(a_at(p, 2)) { self.pattern(sub); }
            }
            "match_class" if items.len() > 2 => {
                self.expr(a_at(p, 1), false);
                for sub in a_kids(a_at(p, 2)) { self.pattern(sub); }
                if items.len() > 4 {
                    for sub in a_kids(a_at(p, 4)) { self.pattern(sub); }
                }
            }
            _ => {}
        }
    }
    // raise X(...): X is not a function of the program, its arguments
    // are evaluated (they may call) and printed
    fn raise_(&mut self, value: &Val) {
        if value.head() == "call" && a_name(a_at(value, 1))
            && !alias_is_function(&a_text(a_at(a_at(value, 1), 1))) {
            for arg in a_kids(a_at(value, 2)) { self.expr(arg, false); }
            return;
        }
        self.expr(value, false);
    }
    // an expression evaluated for a value that somebody keeps (`kept`: a
    // name of the scope hands its object over) or for one that is only
    // used
    fn expr(&mut self, node: &Val, kept: bool) {
        let items = a_kids(node);
        if items.is_empty() { return; }
        let tag = match &items[0] {
            Val::Str(s) => s.as_str(),
            _ => {
                for child in items { self.expr(child, false); }
                return;
            }
        };
        match tag {
            "name" => {
                if kept { self.flow(&a_text(a_at(node, 1))); }
            }
            "const" | "const_b" | "funcref" | "line" | "mark_bound"
            | "pass" | "break" | "continue" => {}
            "call" => self.call(node),
            "list" | "tuple" | "set" => {
                for el in a_kids(a_at(node, 1)) { self.expr(el, true); }
            }
            "dict" => {
                for pair in a_kids(a_at(node, 1)) {
                    self.expr(a_at(pair, 0), true);
                    self.expr(a_at(pair, 1), true);
                }
            }
            "list_comp" | "dict_comp" | "set_comp" => self.comp(node),
            "if_expr" if items.len() >= 4 => {
                self.expr(a_at(node, 1), false);
                self.expr(a_at(node, 2), kept);
                self.expr(a_at(node, 3), kept);
            }
            "and" | "or" => {
                // the value is one of the operands
                for child in items.iter().skip(1) { self.expr(child, kept); }
            }
            "lambda" | "func_def" | "yield" | "yield_from" | "starred" | "try"
            | "with" | "except" => self.unknown(node),
            _ => {
                for child in items.iter().skip(1) { self.expr(child, false); }
            }
        }
    }
    // a comprehension: its targets are its own, its element is kept by
    // the container it builds, its iterables and conditions are read
    fn comp(&mut self, node: &Val) {
        let outer = std::mem::take(&mut self.shadow);
        self.shadow = outer.clone();
        for gen in a_kids(a_at(node, 2)) {
            let mut names = Vec::new();
            bound_names(a_at(gen, 0), &mut names);
            for n in names { own_push(&mut self.shadow, &n); }
        }
        for gen in a_kids(a_at(node, 2)) {
            self.expr(a_at(gen, 1), false);
            for cond in a_kids(a_at(gen, 2)) { self.expr(cond, false); }
        }
        if node.head() == "dict_comp" {
            self.expr(a_at(a_at(node, 1), 0), true);
            self.expr(a_at(a_at(node, 1), 1), true);
        } else {
            self.expr(a_at(node, 1), true);
        }
        self.shadow = outer;
    }
    // a call: an argument is handed to the callee. A function of the
    // module that gives that parameter out of its call keeps it, one
    // that only reads or changes it does not; a builtin this converter
    // knows only reads; a constructor stores its arguments in the
    // fields, and a callee this walk cannot name may keep them
    fn call(&mut self, node: &Val) {
        let func = a_at(node, 1);
        let args = a_kids(a_at(node, 2));
        let kwargs = a_kids(a_at(node, 3));
        if a_name(func) {
            let fname = a_text(a_at(func, 1));
            if alias_is_function(&fname) && !own_has(&self.shadow, &fname) {
                let params = alias_params(&fname);
                let escp = alias_fn(&fname).map(|(_, _, r)| r.escp)
                    .unwrap_or_default();
                for (i, a) in args.iter().enumerate() {
                    self.expr(a, escp.contains(&i));
                }
                for pair in kwargs {
                    if a_kids(pair).len() < 2 { continue; }
                    let key = a_at(pair, 0).str_of();
                    match params.iter().position(|p| *p == key) {
                        Some(p) => self.expr(a_at(pair, 1), escp.contains(&p)),
                        None => self.expr(a_at(pair, 1), true),
                    }
                }
                return;
            }
            let reads = a_has(ALIAS_READ_CALLEES, &fname)
                && !own_has(&self.shadow, &fname)
                && alias_class(&fname).is_none();
            for a in args { self.expr(a, !reads); }
            for pair in kwargs {
                if a_kids(pair).len() >= 2 { self.expr(a_at(pair, 1), !reads); }
            }
            return;
        }
        if is_attribute(func) {
            // recv.m(args): the receiver is where the method runs (it
            // stays with its name). A builtin method keeps an argument
            // unless it only reads its arguments, and one that stores its
            // argument keeps it even when a class of the module defines a
            // method of the same name (either may run). A method of a
            // name no storing builtin has keeps an argument when one of
            // the module's methods of that name gives that parameter out
            // of its call. An unknown name may keep everything
            self.expr(a_at(func, 1), false);
            let name = a_text(a_at(func, 2));
            let targets: Vec<String> = ALIAS_CLASSES.with(|c| {
                let mut out = Vec::new();
                for (_, _, ms) in c.borrow().iter() {
                    if let Some((_, f)) = ms.iter().find(|(m, _)| m == &name) {
                        if !out.contains(f) { out.push(f.clone()); }
                    }
                }
                out
            });
            let builtin_reads = a_has(ALIAS_READ_ARG_METHODS, &name);
            let user_named = !targets.is_empty()
                && !a_has(ALIAS_STORE_ARG_METHODS, &name);
            for (i, a) in args.iter().enumerate() {
                let mut kept = !builtin_reads;
                if builtin_reads || user_named {
                    kept = false;
                    for t in &targets {
                        if alias_fn(t).map(|(_, _, r)| r.escp.contains(&(i + 1)))
                            .unwrap_or(false) {
                            kept = true;
                        }
                    }
                }
                self.expr(a, kept);
            }
            for pair in kwargs {
                if a_kids(pair).len() >= 2 { self.expr(a_at(pair, 1), true); }
            }
            return;
        }
        self.expr(func, false);
        for a in args { self.expr(a, true); }
        for pair in kwargs {
            if a_kids(pair).len() >= 2 { self.expr(a_at(pair, 1), true); }
        }
    }
}

// an argument expression that builds its own container: a literal, a
// comprehension, an operator's answer (a concatenation, a repetition),
// or the copy a constructor builtin answers. A name is not fresh, nor is
// anything loaded out of another object (an element, a field, a user
// function's answer) - those are the caller's own objects
fn alias_arg_is_fresh(node: &Val) -> bool {
    let items = a_kids(node);
    let tag = match items.first() {
        Some(Val::Str(s)) => s.as_str(),
        _ => return false,
    };
    if a_has(&["list", "tuple", "set", "dict", "list_comp", "dict_comp",
        "set_comp", "+", "-", "*", "/", "//", "%", "**", "|", "&", "^",
        "<<", ">>", "==", "!=", "<", "<=", ">", ">=", "in", "not in",
        "is", "is not", "not", "and", "or", "chained_compare", "fmt"], tag) {
        return true;
    }
    if tag == "subscript" && a_at(node, 2).head() == "slice" { return true; }
    if tag == "call" {
        let func = a_at(node, 1);
        if is_attribute(func)
            && a_has(&["copy", "keys", "values", "items"], &a_text(a_at(func, 2))) {
            return true;
        }
        if a_name(func) {
            let f = a_text(a_at(func, 1));
            return a_has(ALIAS_FRESH_CALLS, &f) && !alias_is_function(&f)
                && alias_class(&f).is_none();
        }
    }
    false
}

// the definition of the function the converter converts under `name`
fn alias_def(name: &str) -> Option<Val> {
    let key = if name == "__silu_user_main" { "main" } else { name };
    ALIAS_DEFS.with(|d| d.borrow().iter().find(|(k, _, _)| k == key)
        .map(|(_, _, v)| v.clone()))
}

// ---- the dynamic value an unbox copies -------------------------------------
// A dynamic value bound into a typed dict is COPIED (pydict_to_rawdict_*:
// a fresh rawdict walked out of the box). The copy answers the same as the
// original only while it is read; once either is changed in place the two
// are two views of what was one object. It cannot be seen apart from the
// original when nobody else holds the box's dict: a container the
// expression builds itself, or the answer of a function that builds its
// answer out of such values. A NAME is never that (the box may be the very
// object the name holds), nor a field, an element, or a construct this
// walk does not read. The Python planes follow the copy with the
// detached-copy analysis; this oracle has no such tracker, so where the
// box may be somebody else's object it says so and stops - a loud bail,
// never bytes a copy could make wrong.
#[derive(Clone, PartialEq)]
enum DynSrc { Fresh, Param(usize), Unknown }

fn dyn_combine(a: DynSrc, b: DynSrc) -> DynSrc {
    match (a, b) {
        (DynSrc::Fresh, x) | (x, DynSrc::Fresh) => x,
        (DynSrc::Param(i), DynSrc::Param(j)) =>
            if i == j { DynSrc::Param(i) } else { DynSrc::Unknown },
        _ => DynSrc::Unknown,
    }
}

// where the answers of `fname` may come from, over every return of its
// body: a value it built (Fresh), one of its own parameters (Param), or
// something this walk does not read (Unknown: a global name, a field, a
// local, a cycle through the answer of a function being read)
fn dyn_answers(fname: &str, depth: usize, seen: &mut Vec<String>) -> DynSrc {
    if depth > 6 || seen.iter().any(|s| s == fname) { return DynSrc::Unknown; }
    let fd = match alias_def(fname) { Some(fd) => fd, None => return DynSrc::Unknown };
    let params: Vec<String> = a_kids(a_at(&fd, 2)).iter()
        .map(|p| p.str_of()).collect();
    let mut lists: Vec<Vec<Val>> = Vec::new();
    answer_lists(a_kids(a_at(&fd, 3)), &mut lists);
    let returns: Vec<Val> = lists.iter().flatten()
        .filter(|st| st.head() == "return").map(|st| st.get(1)).collect();
    if returns.is_empty() { return DynSrc::Unknown; }
    seen.push(fname.to_string());
    let mut out: Option<DynSrc> = None;
    for v in &returns {
        let k = dyn_value(v, &params, depth + 1, seen);
        out = Some(match out { None => k, Some(o) => dyn_combine(o, k) });
    }
    seen.pop();
    out.unwrap_or(DynSrc::Unknown)
}

// where the value of one expression of a function whose parameters are
// `params` may come from
fn dyn_value(value: &Val, params: &[String], depth: usize,
             seen: &mut Vec<String>) -> DynSrc {
    if depth > 8 { return DynSrc::Unknown; }
    let head = value.head();
    if matches!(head, "const" | "const_b" | "list" | "tuple" | "set" | "dict"
        | "list_comp" | "dict_comp" | "set_comp" | "fmt") {
        return DynSrc::Fresh;
    }
    if head == "subscript" && a_kids(value).len() >= 3
        && a_at(value, 2).head() == "slice" {
        // a[:] answers a container the slice builds
        return DynSrc::Fresh;
    }
    if head == "name" {
        let n = a_text(a_at(value, 1));
        return match params.iter().position(|p| *p == n) {
            Some(i) => DynSrc::Param(i),
            None => DynSrc::Unknown,   // a local, a global, or another scope
        };
    }
    if head == "if_expr" && a_kids(value).len() >= 4 {
        let a = dyn_value(a_at(value, 2), params, depth, seen);
        let b = dyn_value(a_at(value, 3), params, depth, seen);
        return dyn_combine(a, b);
    }
    if head == "and" || head == "or" {
        // the value is one of the operands
        let mut out = DynSrc::Fresh;
        for br in a_kids(value).into_iter().skip(1) {
            out = dyn_combine(out, dyn_value(br, params, depth, seen));
        }
        return out;
    }
    if head == "call" {
        let func = a_at(value, 1);
        // a method's answer is not read here (its receiver, a field, the
        // function of a class the module may hold: anything)
        if !a_name(&func) { return DynSrc::Unknown; }
        let f = a_text(a_at(&func, 1));
        if !alias_is_function(&f) || alias_class(&f).is_some() {
            return DynSrc::Unknown;
        }
        return match dyn_answers(&f, depth + 1, seen) {
            DynSrc::Fresh => DynSrc::Fresh,
            DynSrc::Param(i) => match a_kids(a_at(value, 2)).get(i) {
                Some(arg) => dyn_value(arg, params, depth + 1, seen),
                None => DynSrc::Unknown,
            },
            DynSrc::Unknown => DynSrc::Unknown,
        };
    }
    DynSrc::Unknown
}

// is the dynamic value of an unbox a container nobody else holds?
fn dyn_unbox_is_fresh(expr: &Val) -> bool {
    let fname = CUR_FN.with(|f| f.borrow().clone());
    let params: Vec<String> = if fname.is_empty() { Vec::new() } else {
        alias_def(&fname).map(|fd| a_kids(a_at(&fd, 2)).iter()
            .map(|p| p.str_of()).collect()).unwrap_or_default()
    };
    let mut seen: Vec<String> = Vec::new();
    matches!(dyn_value(expr, &params, 0, &mut seen), DynSrc::Fresh)
}

// the internal kind "dict:si" as the runtime function's family name
fn dict_family_name(kind: &str) -> String {
    format!("rawdict_{}", kind.strip_prefix("dict:").unwrap_or(kind))
}

// own[name] in the scope being converted ("" is the module's own code):
// `name` is bound only to objects an expression of its own built and
// never gave one to anybody else. Memoized per scope.
fn alias_own_table(scope: &str) -> Vec<(String, bool)> {
    let have = ALIAS_OWN.with(|o| o.borrow().iter()
        .find(|(s, _)| s == scope).map(|(_, t)| t.clone()));
    if let Some(t) = have { return t; }
    let mut w = OwnWalk::default();
    if scope.is_empty() {
        let body = ALIAS_MODULE_BODY.with(|m| m.borrow().clone());
        w.stmts(&body);
    } else if let Some(fd) = alias_def(scope) {
        for p in a_kids(a_at(&fd, 2)) { own_push(&mut w.shadow, &p.str_of()); }
        w.fn_scope = true;
        w.stmts(a_kids(a_at(&fd, 3)));
    }
    let table: Vec<(String, bool)> = w.own.iter()
        .map(|n| (n.clone(), !own_has(&w.bad, n) && !own_has(&w.flow, n)))
        .collect();
    ALIAS_OWN.with(|o| o.borrow_mut().push((scope.to_string(), table.clone())));
    table
}

// is the argument an object nobody else can reach? An expression that
// built it is; a name is when its scope says so; a parameter, an
// element, a field and a call's answer are not
fn alias_arg_is_own(node: &Val) -> bool {
    if !a_name(node) { return alias_arg_is_fresh(node); }
    let name = a_text(a_at(node, 1));
    let scope = CUR_FN.with(|f| f.borrow().clone());
    if !scope.is_empty() {
        if let Some(fd) = alias_def(&scope) {
            if a_kids(a_at(&fd, 2)).iter().any(|p| p.str_of() == name) {
                return false;
            }
            let mut local = Vec::new();
            locals_of(a_at(&fd, 3), &mut local);
            if local.iter().any(|l| *l == name) {
                return alias_own_table(&scope).iter()
                    .any(|(n, o)| *n == name && *o);
            }
        }
    }
    alias_own_table("").iter().any(|(n, o)| *n == name && *o)
}

// dynamic -> typed, after the call: the typed copy goes back into the
// caller's box (`backs`: parameter, argument, parameter type, box, copy)
fn alias_emit_backs(b: &mut FnB, fname: &str,
    backs: &[(usize, String, String, String, String)],
    fams: &[Option<String>], args: &[Val], skip: usize) {
    for (index, arg, ty, bx, raw) in backs {
        if !alias_needs_back(fname, *index, arg, args, skip, fams, "obj", None, false) {
            continue;
        }
        let cid = alias_elem_cid(ty);
        let f = if ty == "list:str" {
            "pylist_replace_from_rawlist_str"
        } else if ty == "list:int" || cid != 0 {
            "pylist_replace_from_rawlist"
        } else {
            bail(&format!(
                "cannot compile the call of '{}' with the argument '{}' (a list of another representation inside '{}'): a {} parameter has no copy-back here",
                fname, arg, fname, ty));
        };
        b.nx();
        b.line(format!(
            "  call void @\"{}\"({}, {}, i64 {})", f, bx, raw, cid));
    }
}

// typed -> dynamic, after the call: the dynamic copy goes back into the
// caller's typed list or dict, in place (`t2d`: parameter, argument,
// family, typed object, boxed copy)
fn alias_emit_t2d(b: &mut FnB, fname: &str,
    t2d: &[(usize, String, String, String, String)],
    fams: &[Option<String>], args: &[Val], skip: usize) {
    for (index, arg, fam, typed, boxed) in t2d {
        if !alias_needs_back(fname, *index, arg, args, skip, fams, fam, None, true) {
            continue;
        }
        // (runtime function, trailing argument): a list[int]'s are the
        // elements' class id (0) and the text of its refusal; a dict's
        // is the value mode its set functions take. A list of another
        // element type - the instances of a class ride as words the
        // oracle's box does not make - has no copy-back here.
        let (f, mode, elem) = match fam.as_str() {
            "rawlist_i64" => {
                let e = lst_elem_ty(arg);
                if e != "int" {
                    bail(&format!(
                        "cannot compile the call of '{}' with the argument '{}' (a typed list of '{}' has no copy-back here)",
                        fname, arg, e));
                }
                ("rawlist_replace_from_pylist", None, true)
            }
            "rawlist_str" => ("rawlist_replace_from_pylist_str", None, false),
            "rawlist_f64" => ("rawlist_replace_from_pylist_f64", None, false),
            "rawdict_ii" => ("rawdict_replace_from_pydict_int", Some(0), false),
            "rawdict_if" => ("rawdict_replace_from_pydict_int", Some(1), false),
            "rawdict_si" => ("rawdict_replace_from_pydict_str", Some(0), false),
            "rawdict_sf" => ("rawdict_replace_from_pydict_str", Some(1), false),
            "rawdict_ss" => ("rawdict_replace_from_pydict_str", Some(2), false),
            _ => bail(&format!(
                "cannot compile the call of '{}' with the argument '{}' (a typed container of kind '{}' has no copy-back here)",
                fname, arg, fam)),
        };
        let g = b.nx();
        if elem {
            const MSG: &str = "TypeError: expected an int value";
            let name = add_str(MSG);
            let len = MSG.len() + 1;
            b.line(format!(
                "  %\"{}\" = getelementptr [{} x i8], [{} x i8]* @\"{}\", i32 0, i32 0",
                g, len, len, name));
            b.line(format!(
                "  call void @\"{}\"(i8* {}, {{i32, i8*}}* {}, i64 0, i8* %\"{}\")",
                f, typed, boxed, g));
            b.silent(); // the void call's slot
            continue;
        }
        match mode {
            None => b.line(format!(
                "  call void @\"{}\"(i8* {}, {{i32, i8*}}* {})", f, typed, boxed)),
            Some(m) => b.line(format!(
                "  call void @\"{}\"(i8* {}, {{i32, i8*}}* {}, i64 {})", f, typed, boxed, m)),
        }
    }
}

fn main() {
    // P6: the embedded runtime prefixes already define string globals;
    // their names occupy the namespace exactly like the Python side's
    // module.globals contents, so every @"str..." mentioned in the
    // prefixes (definitions and references alike - they are the same
    // names) is seeded into STR_NAMES before any user string is named.
    for src in [CONST_PREFIX, TAGGED_PREFIX] {
        let mut from = 0;
        while let Some(hit) = src[from..].find("@\"str.") {
            let start = from + hit + 2;
            if let Some(end) = src[start..].find('"') {
                STR_NAMES.with(|s| {
                    s.borrow_mut()
                        .insert(src[start..start + end].to_string());
                });
            }
            from = start;
        }
    }
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        eprintln!("usage: silu-conv <file.si>");
        std::process::exit(2);
    }
    let path = &args[1];
    let exe = env::current_exe().unwrap();
    let fe = exe.parent().unwrap().join("silu-fe");
    let ir = Command::new(fe).arg(path).output().expect("silu-fe missing");
    if !ir.status.success() {
        std::io::stderr().write_all(&ir.stderr).unwrap();
        std::process::exit(1);
    }
    let module = parse_json(&String::from_utf8_lossy(&ir.stdout));
    let mut stmts = module.get(1).items();
    // a module-level binding of a function name, a module variable
    // `main`: refused / renamed before anything reads the tree (the py
    // twin does the same first)
    module_name_clashes(&mut stmts);
    BOUND_LOOP_NAMES.with(|b| {
        let mut v = b.borrow_mut();
        for n in ["range", "enumerate"] {
            if binds_name(&Val::List(stmts.clone()), n) { v.push(n.to_string()); }
        }
    });

    // Json / tagged-union detection: any annotation mentioning the Json
    // type (return, param, local, list/dict element) pulls in the tagged
    // runtime block and shifts the global-slot base
    fn annotation_json(v: &Val) -> bool {
        if let Val::List(items) = v {
            for it in items.iter() {
                if matches!(it, Val::Str(s) if s == "Json") { return true; }
                if annotation_json(it) { return true; }
            }
        }
        false
    }
    fn uses_json(v: &Val) -> bool {
        if let Val::List(items) = v {
            if v.head() == "ann_assign" && annotation_json(&v.get(3)) {
                return true;
            }
            if v.head() == "func_def"
                && (annotation_json(&v.get(4)) || annotation_json(&v.get(5))) {
                return true;
            }
            for it in items.iter() {
                if uses_json(it) { return true; }
            }
        }
        false
    }
    let tagged = uses_json(&Val::List(stmts.clone()))
        && !stmts.iter().any(|st| st.head() == "class_def"
            && st.get(1).str_of() == "Json");
    TAGGED.with(|t| *t.borrow_mut() = tagged);
    // dynamic classes: consumed via match_class -> pyobj instances
    fn scan_match(v: &Val) {
        if let Val::List(items) = v {
            if v.head() == "match_class" {
                let cn = v.get(1).get(1).str_of();
                if !DYN_CLASSES.with(|d| d.borrow().contains(&cn)) {
                    DYN_CLASSES.with(|d| d.borrow_mut().push(cn));
                }
            }
            for i in items { scan_match(i); }
        }
    }
    for st in stmts.iter() { scan_match(st); }
    // registries first: classes/enums must exist before signature typing
    for st in stmts.iter() {
        if st.head() == "enum_def" {
            let variants: Vec<String> = st.get(2).items().iter()
                .map(|v| v.get(0).str_of()).collect();
            let ename = st.get(1).str_of();
            if !ENUMS.with(|m| m.borrow().iter()
                    .any(|(k, _)| *k == ename)) {
                ENUMS.with(|m| m.borrow_mut().push((ename, variants)));
            }
        }
        if st.head() == "class_def" {
            let cname = st.get(1).str_of();
            if !CLASSES.with(|c| c.borrow().iter()
                    .any(|(k, _)| *k == cname)) {
                let body = st.get(3).items();
                let mut fields: Vec<(String, String)> = Vec::new();
                for b in body.iter() {
                    if b.head() == "ann_assign" {
                        // strbuf-typed fields with a strbuf() default:
                        // the empty ctor builds them inline (probe H)
                        let an_d = b.get(3);
                        let has_dflt = an_d.head() == "name"
                            && an_d.get(1).str_of() == "strbuf";
                        let _ = has_dflt; // marker only; ctor reads ty
                        
                        let an = b.get(3);
                        let t = if an.head() == "subscript"
                            && an.get(1).get(1).str_of() == "list" {
                            format!("list:{}", an.get(2).get(1).str_of())
                        } else if an.head() == "subscript"
                            && an.get(1).get(1).str_of() == "dict" {
                            let kv = an.get(2).get(1).items();
                            format!("dict:{}:{}",
                                kv.first().map(|v| v.get(1).str_of())
                                    .unwrap_or_else(|| "int".into()),
                                kv.get(1).map(|v| v.get(1).str_of())
                                    .unwrap_or_else(|| "int".into()))
                        } else { an.get(1).str_of() };
                        fields.push((b.get(1).str_of(), t));
                    }
                }
                CLASSES.with(|c| c.borrow_mut()
                    .push((cname.clone(), fields)));
                for b in body.iter() {
                    if b.head() == "func_def" {
                        let mname = format!("{}__{}",
                            cname, b.get(1).str_of());
                        let mut items = b.items();
                        items[1] = Val::Str(mname);
                        if let Val::List(annos) = &mut items[4] {
                            if !annos.is_empty() {
                                annos[0] = Val::List(vec![
                                    Val::Str("name".into()),
                                    Val::Str(cname.clone())]);
                            }
                        }
                        FUNC_DEFS.with(|f| f.borrow_mut()
                            .push(Val::List(items)));
                    }
                }
            }
        }
    }
    // explicit return annotations first (mirrors py's annotated_ret)
    for st in stmts.iter() {
        if st.head() == "func_def" {
            if let Some(r) = explicit_ret_anno(&st.get(5)) {
                ANNOTATED_RETS.with(|m| m.borrow_mut().push((st.get(1).str_of(), r)));
            }
        }
        if st.head() == "class_def" {
            let cname = st.get(1).str_of();
            for b2 in st.get(3).items().iter() {
                if b2.head() == "func_def" {
                    if let Some(r) = explicit_ret_anno(&b2.get(5)) {
                        let nm = format!("{}__{}", cname, b2.get(1).str_of());
                        ANNOTATED_RETS.with(|m| m.borrow_mut().push((nm, r)));
                    }
                }
            }
        }
    }
    // pyobj-returning functions: fixpoint (ctor returns, then callers)
    {
        let fdefs: Vec<&Val> = stmts.iter()
            .filter(|st| st.head() == "func_def"
                && explicit_ret_anno(&st.get(5)).is_none()).collect();
        loop {
            let mut added = false;
            for fd in fdefs.iter() {
                let nm = fd.get(1).str_of();
                if PY_RETS.with(|r| r.borrow().contains(&nm)) {
                    continue;
                }
                let is_py_ret = infer_ret(&fd.get(3).items(),
                    &fd.get(2).items(), &fd.get(4).items()) == "pyobj";
                if is_py_ret {
                    PY_RETS.with(|r| r.borrow_mut().push(nm.clone()));
                    added = true;
                }
            }
            // propagate: bodies whose returns call PY_RETS functions
            for fd in fdefs.iter() {
                let nm = fd.get(1).str_of();
                if PY_RETS.with(|r| r.borrow().contains(&nm)) {
                    continue;
                }
                fn walk_ret(v: &Val, py: &[String]) -> bool {
                    if let Val::List(items) = v {
                        if v.head() == "return" {
                            let r = v.get(1);
                            if r.head() == "call" && r.get(1).head() == "name"
                                && py.iter()
                                    .any(|p| *p == r.get(1).get(1).str_of()) {
                                return true;
                            }
                        }
                        for i in items { if walk_ret(i, py) { return true; } }
                    }
                    false
                }
                let pys = PY_RETS.with(|r| r.borrow().clone());
                let hits_py_call = walk_ret(fd, &pys);
                if hits_py_call {
                    PY_RETS.with(|r| r.borrow_mut().push(nm.clone()));
                    added = true;
                }
            }
            if !added { break; }
        }
    }
    // signatures first: main may call functions defined later
    let sig_of = |fd: &Val, prefix: Option<&str>| {
        let mut annos = fd.get(4).items().to_vec();
        if let Some(cls) = prefix {
            if !annos.is_empty() {
                annos[0] = Val::List(vec![Val::Str("name".into()), Val::Str(cls.into())]);
            }
        }
        let atys: Vec<String> = annos.iter()
            .map(|a| {
                if matches!(a, Val::Null) {
                    return "pyobj".into();
                }
                if a.head() == "subscript"
                    && a.get(1).get(1).str_of() == "list" {
                    let el = a.get(2).get(1).str_of();
                    format!("list:{}", if el == "Json" { "json".into() } else { el })
                } else if a.head() == "subscript"
                    && a.get(1).get(1).str_of() == "dict" {
                    match dict_rty(a) {
                        Some(t) => t,
                        None => bail(&format!("param type: {:?}", a)),
                    }
                } else {
                    let t = a.get(1).str_of();
                    if t == "Json" { "json".into() }
                    else if is_obj_annotation(&t) { "pyobj".into() }
                    else if is_class(&t) { format!("inst:{}", t) }
                    else if is_enum(&t) { "int".into() }
                    else if t == "strbuf" { "buf".into() }
                    else { t }
                }
            }).collect();
        let name = match prefix {
            Some(c) => format!("{}__{}", c, fd.get(1).str_of()),
            None => fd.get(1).str_of(),
        };
        let rt = resolve_fn_rty(&name, &fd.get(3).items(), &fd.get(2).items(),
            &annos, &fd.get(5), &atys);
        FN_SIGS.with(|m| m.borrow_mut().push((name, atys, rt)));
    };
    for st in stmts.iter() {
        if st.head() == "func_def" { sig_of(st, None); }
        if st.head() == "class_def" {
            let cname = st.get(1).str_of();
            for b2 in st.get(3).items().iter() {
                if b2.head() == "func_def" { sig_of(b2, Some(&cname)); }
            }
        }
    }
    // keyword arguments and call arity: shapes the python plane now
    // binds by name / rejects, outside the pinned subset. Refuse them
    // instead of emitting the old silent drop (f(b=3, a=4) became a
    // zero-argument call). After sig_of so FN_SIGS is complete.
    for st in stmts.iter() { reject_unbound_calls(st); }
    // what every function does to its container parameters (the
    // copy-back decisions at the call sites read this)
    alias_build(&stmts);
    {
        // the module level: a variable the module reads where no
        // assignment is guaranteed to have run, or one its functions
        // read that the module binds only after its first call - the
        // Python plane checks a flag and raises NameError
        let fns: Vec<String> = FN_SIGS.with(|m| m.borrow().iter()
            .map(|(k, _, _)| k.clone()).collect());
        let late = late_module_names(&stmts, &fns);
        let mut unbound = maybe_unbound(&stmts, &[]);
        if !late.is_empty() || !unbound.is_empty() {
            for n in late { if !unbound.contains(&n) { unbound.push(n); } }
            bail(&format!("a module variable may be read before any statement that assigns it has run ({}) - definite assignment is not lowered here",
                unbound.join(", ")));
        }
    }
    let func_defs = walk_module(&stmts);

    let mut out = String::new();
    out.push_str(CONST_PREFIX);
    if TAGGED.with(|t| *t.borrow()) {
        // the CONST tail ends with a single newline: the inter-function
        // blank before the tagged runtime is ours to emit
        out.push('\n');
        out.push_str(TAGGED_PREFIX);
        out.push('\n'); // the tagged -> first user fn boundary
    } else {
        // the same boundary for the non-tagged path: the blank before
        // the first user function (jsonparse evidence)
        out.push('\n');
    }
    MOD_PY_MIXED.with(|mx| {
        let mixed = mx.borrow();
        MOD_PY_KIND.with(|mk| mk.borrow_mut().retain(|(n, _)| !mixed.contains(n)));
    });
    // A name defined twice by one and the same definition (the front
    // ends refuse two different ones): the Python plane's function_defs
    // is a dict keyed by the name, so the LAST def is the one converted
    // and the others are dropped. Emitting every def made clang fail on
    // a duplicate symbol (the flattened converter repeats its five
    // _builtin_ helpers).
    let mut kept: Vec<&Val> = Vec::new();
    for fd in func_defs.iter().rev() {
        let name = fd.get(1).str_of();
        if !kept.iter().any(|k| k.get(1).str_of() == name) {
            kept.push(fd);
        }
    }
    kept.reverse();
    // the Python plane renames the user main by popping it from
    // function_defs and inserting it again as __silu_user_main: its
    // body is generated last whatever the source position of the def
    // (`def main` followed by `def g` that calls it: py emits g, then
    // main). The corpus never defines a function after main, so the
    // corpus order is unchanged.
    let (mains, others): (Vec<&Val>, Vec<&Val>) = kept.iter().copied()
        .partition(|fd| fd.get(1).str_of() == "main");
    for fd in others.iter().chain(mains.iter()) {
        // the tagged runtime's tail ends without a blank: the first
        // user fn's preceding blank is ours (the jsonparse probe)
        out.push_str(&convert_func(fd));
    }
    // the last user fn's trailing blank covers the fn->main boundary
    // for multi-fn modules; fn-less modules need ours (the CONST tail
    // ends with a single newline)
    let mo = MAIN_OUT.with(|m| m.borrow().clone()).unwrap();
    out.push_str(&mo);
    // tail globals: strict creation order (strings and vars interleaved)
    let tail_len = TAIL.with(|t| t.borrow().len());
    TAIL.with(|t| {
        let all = t.borrow();
        let last = all.len();
        for (i, line) in all.iter().enumerate() {
            out.push_str(line);
            if i + 1 < last { out.push('\n'); }
        }
    });
    if tail_len == 0 {
        // main's trailing blank covers the main->tail boundary only
        // when the tail exists; an empty tail would leave a dangling
        // EOF blank (y4 - a file with no module-level names)
        if out.ends_with("\n\n") {
            out.pop();
        }
    }
    let so = std::io::stdout();
    let mut lock = so.lock();
    let _ = lock.write_all(out.as_bytes());
}
