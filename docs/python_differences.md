# Silu 与 CPython 的差异清单

本文是用户侧的 Silu 与 CPython 差异及支持边界入口。条目记录已知差异、响亮拒绝与经探针确认的行为；具体接受面随目标后端而异，不能把某一层“能解析/能解释”理解为所有后端都能编译。未关闭的事项见 `reference/STATUS.md`，历史工作明细在 `reference/log/`；语义和内存模型见 `docs/semantics.md`。

**先区分执行面**：

| 执行面 | 定位 | 支持边界 |
|---|---|---|
| `silu interpret` | 参考解释器 / 语义 Oracle | 能解释的子集通常按 CPython 语义执行；不代表编译器接受。 |
| Python 前端 → LLVM（`silu build`） | 主编译器 | Python AST 经 Silu IR 和 typed/dynamic LLVM codegen；不支持项应在编译期拒绝。 |
| 自举前端 `siluc1` → LLVM | 自举主编译器 | 以 Silu lexer/parser 生成 IR，再用自举转换器发射 LLVM IR；与 Python 前端由 parity 门禁对拍。 |
| `ir2c`（`selfhost/ir2c.si`） | C 后端 | IR 的另一消费者，支持范围不等同于 LLVM；未实现形状应响亮拒绝。 |
| WASM 后端 | WebAssembly 目标 | 独立后端，支持范围和运行时边界另有差异；见 `docs/wasm_plan.md` 与本文件对应条目。 |
| Rust reference | 独立校准 Oracle | 钉住 Silu 1.26.0 的独立参考实现，不是当前产品后端，也不承诺跟随主线。 |

这里的“支持”指目标后端有定义行为并通过对应门禁；“拒绝”指编译期给出诊断；“差异”指文档化但不等同 CPython；运行期 trap、实例化失败或静默默认值不应视作正常支持。`silu check FILE` 让参考解释器运行该文件；`silu check --build FILE` 问 LLVM 编译平面（在 clang 之前停下，不执行程序）。两者都不替代 ir2c 与 wasm 各自的编译检查。

任何平面都过不去的：`while/else`、分号、默认参数、`try`、
`with`、`yield`、`async`、星号与双星解包。只被编译平面拒绝的，除了
**内建与表达式**（lambda、生成器表达式、`sorted`、全部 str 方法），
还有上面那批语法（`for/else`、`x **= n`、多 `for` 推导式、单行块、
带 `in`/`is` 的比较链……）——它们在解释器里按 CPython 运行，`silu
verify` 会把这类分歧当成对拍差异报出来。

## 1. 数值

| 方面 | CPython | Silu 编译平面 | Silu 解释器 |
|---|---|---|---|
| 整数 | 任意精度 bigint | 有符号 i64 | 与 CPython 一致（bigint） |
| 超范围运算 | 正确结果 | panic（默认）/回绕（`SILU_CHECKS=0`）；C 后端 ir2c 的 `+` `-` `*`、一元负号、`abs`、装箱整数 2026-12-10 起 panic（文案同 `.ll` 平面，没有 `SILU_CHECKS=0` 开关；此前静默回绕），`<<` / `>>` 在 ir2c 上响亮拒绝 | 正确的 bigint 结果 |
| `2 ** -1` | `0.5` | panic `int pow with negative exponent`（`bool` 即 int：`True ** n` 的 `n` 是运行期负数时同样 panic；常量 `True ** -1` 得 `1.0`） | `0.5` |
| 动态值的 `**`（`x: object = 3; x ** 37`） | 精确整数 / float | 两个操作数都是 int/bool 盒且指数非负时精确计算（2026-12-09 起），结果超出 i64 panic `OverflowError: integer overflow in mul`；任一侧是 float 盒或指数为负时答 float（`x ** -1` 得 `0.5`） | 与 CPython 一致 |
| `INT64_MIN // -1` / `INT64_MIN % -1` | `9223372036854775808` / `0` | `//` panic `OverflowError: integer overflow in floordiv`；`%` 得 `0`（2026-12-06 起） | 与 CPython 一致 |
| 超出 i64 的整数字面量 | 正确的 bigint | 前端报错 `integer literal out of i64 range`（三个前端同一文案，2026-12-07 起） | 与 CPython 一致 |
| `round` / `divmod` | 有 | 无（响亮拒绝） | 无（运行期 `NameError`） |
| `abs` / `min` / `max` / `any` / `all` | 有 | 无（响亮拒绝） | 有 |
| `sum` | 有 | 有 | 有 |
| `map` / `filter` / `enumerate` / `zip` / `reversed` | 有 | 无（响亮拒绝） | map/enumerate/zip 有，filter/reversed 无 |
| 布尔算术 | `True + True == 2` | 一致 | 一致 |
| 浮点格式 | 最短往返表示（阈值 `1e-4` / `1e16`） | 一致（2026-12-04 起含次正规数与 `1e15` 边界） | 一致 |
| 浮点乘方 `**` | 溢出 `OverflowError`、`0.0**-1` `ZeroDivisionError`、负数非整次幂得复数 | 溢出与 `0.0**-1` 一致 panic；负数非整次幂响亮 `ValueError`（无复数类型） | 一致 |
| `int(s)` / `int(s, base)` / `float(s)` | Python 字面量语法 | 一致（仅 ASCII，见下） | 一致 |
| 数字字面量 | 含下划线、`0o`/`0b`/`0x`、`.5` | 一致（2026-12-03 起） | 一致 |
| 链式比较 / 三元 | 有 | 一致（2026-12-07 起：每个操作数求值一次，在第一个为假的链接处停止；此前所有平面都把全部操作数先求值）；链中带 `in`/`is` 响亮拒绝；Rust 神谕转换器没有降级，响亮拒绝 | 一致 |

解释器与编译平面在整数溢出上的分歧是**有意保留**的：解释器是参考
语义（Python 精确），编译平面按硬件整数 panic/回绕。`silu verify`
对这类程序会报告差异。

`int()` / `float()` 解析字符串与 Python 的字面量语法一致：两侧空白、
正负号、数字间的单个下划线、`0x`/`0o`/`0b` 前缀（进制 0 自动识别，
其余进制必须与前缀匹配）、`inf`/`infinity`/`nan`（大小写不敏感）。
非法字面量是 panic `ValueError`，进制越界是 panic `ValueError: int()
base must be >= 2 and <= 36, or 0`。**两条已文档化的边界**：只认
ASCII——Python 还认 Unicode 空白与 Unicode 数字（`int("٣")`），这里
是 `ValueError`；整数仍是 i64——`int("9223372036854775808")` 是 panic
`OverflowError: int() out of i64 range`。

```python
print(int("1_000"), int("0o17", 8), int("0x_1F", 16), int("0b1_0", 0))
print(float("1_000.5"), float("1e1_0"), float(".5_5"), float("-Infinity"))
# 1000 15 31 2
# 1000.5 10000000000.0 0.55 -inf
print(int("12abc"))        # ValueError: invalid literal for int()
print(int("0x1F", 10))     # ValueError: invalid literal for int()
```

## 2. 字符串

码点语义（`len` / `s[i]` / 切片 / 迭代 / `find` 系返回值）与 CPython
**完全一致**，多字节文本已逐字节对拍。差异在方法面与少数边界：

- **`upper()` / `lower()` 只映射 ASCII 字母**（`"é".upper()` 仍是
  `"é"`，CPython 得 `"É"`）。当前语言边界，Unicode 简单大小写映射表
  待裁决（STATUS §四）；`"ß".upper()` 的多字符展开 CPython 也与简单
  映射不同。
- **`strip()` / `lstrip()` / `rstrip()` 只剥 ASCII 空白**；编译平面
  还不支持 `strip(chars)` 带参与独立的 `lstrip`/`rstrip`（响亮拒绝；
  解释器全部支持）。
- **`isalpha()` / `isspace()` / `isdigit()` 只对 ASCII 准确**，非 ASCII
  文本的答案还随路径不同（编译平面内部就不一致）：typed `str` 槽把非
  ASCII 一律当"字母"（`"é".isalpha()` 对，但 `"٥".isdigit()`、
  `"\u00a0".isspace()` 答 False、`"·".isalpha()` 答 True）；动态值
  （`object` 槽、未注解形参）与 C 后端（ir2c）一律答 False
  （`"é".isalpha()` 也答 False），C 后端还不支持 `isspace`（响亮拒绝）；
  wasm 后端与 typed `str` 槽同一规则（2026-12-10 起；此前三个谓词在
  wasm 平面都是响亮 trap）；解释器按 CPython（完整 Unicode）。Unicode
  字符类别表待裁决，同
  `upper()`/`lower()`。空串一律答 False（2026-12-10 起；此前编译平面上
  动态值的 `"".isalpha()` / `"".isspace()` / `"".isdigit()` 答 True）。
- **`replace("", x)`**：四平面均与 CPython 一致在每个码点边界交错插入
  （2026-11-28 起修复）。
- f-string：基本插值 `f"hi {name} {1 + 2}"` 及容器插值三平面一致；**格式
  spec（`{x:.2f}`）、调试（`{x=}`）与 `!r` 转换**：三平面一致响亮拒绝
  （2026-11-28 起，措辞同源）。`repr(x)` 作为**值**（返回带引号与转义
  的字符串，含容器递归）与 CPython 一致（ir2c C 后端 2026-12-07 重写
  起一致）。
- **名字 `fmt` 归编译器**（2026-12-23 起）：每个 f-string 编译成一次
  `fmt(…)` 调用，前端之后没有哪一层能把它与程序自己叫 `fmt` 的函数、
  参数、变量的调用分开。三个前端在解析期拒绝三种会分叉的形状，文案相同
  并带行号：①模块绑定了这个名字、程序又在某处调用它（`def fmt(n): …;
  print(fmt(7))` 此前打印 7，CPython 是 14）；②函数调用这个名字，而它
  有同名的参数或变量（含推导式目标，含 f-string 花括号里的调用——此前
  一律调到内建）；③声明了同名嵌套函数的函数里有 f-string（那个 f-string
  会调到嵌套函数：此前答案错，嵌套函数自己体内有 f-string 时死循环）。
  **没人调用的绑定、没人调用的同名参数或局部量、叫 `fmt` 的方法、没有
  f-string 的同名嵌套函数照旧合法**；参考解释器照 CPython 运行全部形状。
  门禁 `tests/test_reserved_fmt.py`。
- `%` 格式化与 `str.format`：解释器支持 `%`（与 CPython 一致），
  编译平面响亮拒绝；`.format` 两边都不支持。
- 编译平面不支持的 str 方法（响亮拒绝，解释器全部支持）：
  `title` `capitalize` `swapcase` `center` `ljust` `rjust` `zfill`
  `partition` `rpartition` `splitlines` `expandtabs` `casefold`
  `removeprefix` `removesuffix` `encode` `rsplit`、`split` 的
  `maxsplit` 参数、`index`/`find` 的 start 参数、`isalnum`
  `isdecimal` `isidentifier` `istitle`。
- **`find` / `rfind` / `index` / `startswith` / `endswith` 的
  `start`/`end` 参数（2026-11-28 起四平面实现）**：负数从尾部数、
  超界钳制、答案为绝对码点下标——与 CPython 一致（此前编译平面
  静默截断多余参数）。ir2c 的 C 后端同样支持（typed 与动态接收者；
  2026-12-07 重写起）；动态接收者上的 `count` / `index`（str、list、
  tuple）2026-12-10 起支持（此前 `.count` 响亮拒绝）。
  - 钳制规则自 2026-12-10 起是 CPython 的全部规则（规则只写在运行时
    `rawstr_adjust_range` 一处）：`end` 钳进 `[0, len]`、`start` 只钳
    下限，**`start > end` 找不到**（`find`/`rfind` 答 `-1`、`index`
    抛 `ValueError: substring not found`、两个 affix 答 `False`）；空针
    答 `start`（`find`）或 `end`（`rfind`）——`"hello".find("", 5)` 是
    `5`、`"hello".find("", 6)` 是 `-1`、`"hello".rfind("", 0, 100)` 是
    `5`。此前两个转换器把 `start` 封顶到长度、把空针答成字节偏移
    （`"aéb".find("", 3)` 答 `4`），`index` 在这些窗口里不抛。C 后端
    ir2c 同日起同规则（此前把 `start` 也钳到末尾，`"hello".find("", 6)`
    答 `5`）；
    list/tuple 上的 `.index(x, start[, end])` 在编译平面被派进 str
    路径而响亮拒绝。
- 支持的核心面（三平面与 CPython 一致）：`split(sep)`（字面分隔、
  保留空字段）、`split()` 空白合并、`join`、`count`、`replace`（非空
  针）、1 参 `find`/`rfind`/`index`、1 参 `startswith`/`endswith`、
  `isdigit`/`isalpha`/`isspace`/`isupper`/`islower`、比较与 `in`、
  `ord`/`chr`、`*` 重复、`+` 拼接、切片（含步长与负下标）。
- `str(实例)` 得 `"None"`（不是类名）；实例打印 `print(p)` 编译平面
  直接拒绝——打印字段即可。

## 3. 容器

- **list / dict / 实例是引用语义**（`b = a` 共享），与 CPython 一致；
  rawstr 槽是 Rust-String 式所有权（`t = s` 拷贝，观测上与 CPython 的
  不可变 str 一致）。
  - 编译平面上带类型的容器（`a: list[int]`、`dict[str, int]`…）绑定到
    未注解名字也是同一个对象（2026-12-10 起）：`b = a; b[0] = 9` 让 `a`
    也变，函数的答案（`b = make()`）、元组赋值、链式赋值同理。动态列表
    的元素位置放不下带类型容器的引用（`for b in [a]`、`xs = [a]`），
    一个既拿过 typed 容器又拿过别的种类的名字也只能存副本：这种副本
    被程序看见时（副本或它的源被原地改、之后另一边又被读）编译期点名
    拒绝，不答一个陈旧的副本；只读的照常编译。实例的 typed 容器字段
    直接存进动态位置（`xs.append(c.v)`）同样点名拒绝；先接进带类型的
    名字（`t: list[int] = c.v`）是同一个对象。
  - 未注解的函数按名字答出带类型的容器（`def f(): return a`）时，答案
    也是这样一个副本，规则相同（2026-12-10 起）：只读的用法
    （`print(f())`、`f()[0]`、`len(f())`、`for k in f():`、传给只读的
    函数、接进名字后只读）照常编译；副本或它的源被原地改、之后另一边
    又被读（`f()[0] = 9; print(a[0])`、`f().append(3); print(a)`）编译期
    点名拒绝。返回注解是带类型容器的函数（`def f() -> list[int]: return
    a`）答的就是容器本身。
  - 带类型的局部量/形参作实参传给一个把形参交出去的未注解函数
    （`def get(v): return v` 下的 `r = get(t)`）时，调用边界上的副本
    由同一条规则跟随（2026-12-11 起）：只被读的答案（`print(get(t))`、
    `get(t)[0]`、`len`、迭代、绑进名字后只读、`r, z = get(t), 5` 的元组
    目标）照常编译，副本或它的源被原地改、之后另一边又被读
    （`r[0] = 9; print(t[0])`、`t[0] = 9; print(r[0])`、答案被动态容器
    留住再改）编译期点名拒绝。此前这类调用在调用点一律拒绝。函数把
    形参**存**起来（`keep.append(v)`）或反方向（动态容器传 `list[int]`
    形参）不变：调用点拒绝。在答案上 `x += [...]` 是重绑（全平面一致的
    语言决定，见下面 `ir2c` 一条）。
  - 答案的副本经程序自己造的值跟随（2026-12-12 起）：拼接
    `x = [get()] + []`、重复 `x = [get()] * 2`、取元素 `x = y[0]` /
    `x = [y][0]`、切片 `x = y[0:]`、别名 `x = y`、经 keeper 的推导式
    `x = [v for v in y]`、派生值上的元组目标
    `r, z = get() if c else (None, 0)`——一边改、另一边读就编译期点名拒绝
    （`x = [get()]; x[0].append(7); print(len(a))` 拒绝，主线曾答 1 应 2）。
    keeper 自身的结构/存储变更不算改副本：`x = [get()]; x.append(7)`、
    `del x[1]`、`x[0] = v`、`d.update(...)`、`y = x; y.append(7)` 照常编译
    （CPython 相同答案）；经元素路径的变更
    （`x[0].append(7)`、`x[0][0] = 9`、`y = x; y[0][0] = 9`）则拒绝。
  - 答案的副本被程序自己造的容器留下时（`x = [get()]`、
    `x = [get() for _ in r]`、`x = [get()] if n else []`、`x = n and
    [get()]`、`r, z = get(), 5`、`x = [len(get())]`）规则相同
    （2026-12-12 起）：留下它的名字就是持有者——只读的用法照常编译；
    副本或它的源被原地改、之后另一边又被读（`x[0][0] = 9; print(a2[0])`、
    `a2[0] = 5; print(x[0][0])`）编译期点名拒绝。条件表达式不折叠：
    两支里有一支会留下副本，就按"会留下"算（与 `if` 块一致）。
  - 返回注解是带类型容器的函数答出这样一个副本（`def g() -> list[int]:
    return f()`）时编译期点名拒绝——它的调用方会把副本当成容器本身，而
    源在别处还活着；副本已经陈旧（做副本之后源又被原地改）同样拒绝。
    实参是函数里自己造、没交给别人的容器时（`return f([7])`、
    `return f(t)`（`t = [7]`）、`return f([x for x in a])`、`return f(a[:])`）
    没有别人持有源，照常编译。
  - **动态值 → 带类型的 dict**（2026-12-11 起）：`dict[str, int]`、
    `dict[int, int]`、`dict[int, float]`、`dict[str, float]`、
    `dict[str, str]` 从动态值接进带类型的槽时，按盒子里的条目逐个解箱
    成一份**新的** rawdict（与 `list[int]` 从动态值接进来同样是副本）：
    带注解的返回（`def g() -> dict[str, int]: return get({"k": 7})`）、
    `ann_assign`、带类型的形参、字段走同一条路。键或值的种类不符、或
    盒子根本不是 dict 时是运行期 TypeError（`expected an int value` /
    `expected str` / `expected an int dict key` / `expected a dict`，
    与动态被调方把副本倒回来的文案同一份）；CPython 不检查注解，
    `dict[str, int]` 里放一个 `True` 读出来是 `1`（同 `list[int]`），
    `dict[str, float]` 里放一个整数读出来是 `2.0`（注解在 typed 平面就是
    转换——`x: float = 2` 打印 `2.0` 同样）。
    `dict[str, Json]` 没有边界转换器，仍是编译期的
    `cannot unbox into rawdict_sj`。此前这些形状一律编译期拒绝
    （`cannot unbox into rawdict_si`）。
  - **C 后端 ir2c**（2026-12-10 起）：带类型的标量列表（int / float /
    bool / str 元素）作为动态值交出时是**同一个列表的视图**——
    `d: object = xs; d.append(3)` 让 `xs` 也变，函数的答案、字面量元素、
    `append` 的实参、`[row] * n`、切片都不拷贝（此前拷贝进盒子，typed
    名字看不到改动）。往这种视图里放别的元素种类运行期 `TypeError`；
    元素不是标量的 typed 列表（记录、列表的列表）与 JSON 节点的数组只被
    只读地包装，通过动态值读写其元素响亮拒绝。
    `d: object = xs; d += [7]` 原地扩展（同 CPython；解释器重绑）。
- **dict 键序是插入序**，与 CPython 一致（`.items()` / `.keys()` /
  `.values()` / `print(d)` 同序）。
- **动态 dict 的数值键（2026-12-10 起，与 CPython 一致）**：数值相等
  的键是同一个键——`{1: "a"} == {1.0: "a"}`，`1.0 in d`、`d[True]`、
  `d.get(1.0)`、`d.pop(1.0, ...)` 都找到 int `1` 那一项（保留先插入
  的键对象）；整数值的 float 按其整数哈希。`nan` 靠同一性：
  `nan in [nan]`、`{nan: 1}[nan]` 为真/找到，而 `nan == nan` 仍是
  `False`、另一个 `nan` 是另一个键。带 `dict[int, int]` 这类注解的
  typed dict 的键种类检查不变（非整数值的 float 键是类型错误）。
  `KeyError` 的文案与 CPython 不同（`KeyError: key not found`，
  不带键）。
- **循环中改容器**（2026-11-26 起，行为与 CPython 3.12 实测对齐）：
  - 循环体对正在迭代的 dict 插入/删除/`pop`/`clear`，下一步循环头
    panic `RuntimeError`。**设计决定（2026-11-27 用户确认保留）**：
    CPython 3.12 实测对"先删后插、大小不变"同样 raise
    （`dictionary keys changed during iteration`），Silu 同样 panic
    （消息为 `dictionary modified during iteration`）——行为一致，仅
    消息不同。只改值（`d[k] = v * 10`）永远合法，后续迭代读到新值。
    大小变了（插入、删除、`pop`、`clear`）时消息是 `dictionary changed
    size during iteration`。C 后端 ir2c 2026-12-10 起按这两条执行（此前
    只比大小：先删后插、大小不变的 churn 照跑到底；只改值在 16 / 32 / 64
    键的表上重建了表，循环只访问到 9 个键）。
  - list 循环按活动长度走（循环体 `append` 的元素会被访问到，
    `pop` 缩短循环），与 CPython 的 list 迭代器一致。
  - str 循环迭代进入循环时的内容（快照），与 CPython 一致。
- **`del xs[i]`** 尾部左移、负下标、越界 panic——一致。
- **tuple**（2026-11-28 起与 CPython 完全对齐）：构造、索引、`len`、
  `in`、`==`、`!=`、字典序比较、拼接（`(1,) + (2,)`）、重复、切片、
  迭代、嵌套（元组进 list/dict 的 repr）、`isinstance(t, tuple)` /
  `isinstance(t, list)` 全部一致——`print((1, 2))` 输出 `(1, 2)`，
  `(1, 2) == [1, 2]` 为 `False`。此前 tuple 与 list 共用 tag-4 盒，
  repr 打 `[...]`、跨类型相等误答 True。`str(t)` 与 `repr(t)` 均与
  CPython 一致；残余：rs 神谕对 tuple 的下标/切片响亮 bail。
  `t.count(x)` / `t.index(x)`（2026-12-10 起；未命中
  `ValueError: tuple.index(x): x not in tuple`）一致；list 的其余方法
  与下标赋值、`del t[i]` 在 tuple 上是 CPython 同文案的运行期错误
  （`AttributeError: 'tuple' object has no attribute 'append'`、
  `TypeError: 'tuple' object does not support item assignment`、
  `TypeError: 'tuple' object doesn't support item deletion`；此前
  `t.append(3)` 静默把元组当 list 追加，`count`/`index` 被拒）。C 后端
  ir2c 同日起：`t.pop()` 是 `AttributeError: 'tuple' object has no
  attribute 'pop'`（此前它把元组改成 `(1,)` 并退出 0）。
  `extend` / `remove` / `sort` 对任何动态值仍是编译期拒绝（见下）。
- **set**：`len` / `in` / `add` / `discard` / 并交差可用（配
  `sorted(list(s))` 比较）；`print(s)` / `str(s)` / `repr(s)` 输出
  `set()`（空集）与 `{a, b}`（2026-12-04 起与 CPython 格式一致）。
  **元素序与 CPython 不同**——元素序取决于各自内部布局，无法复刻
  CPython 的哈希序，这是永久边界，不是 bug。
- **`str(容器)` 与 `f"{容器}"`**（2026-12-04 起）：list / tuple / dict /
  set 的 `str()` 与 f-string 插值与 CPython 一致走 `repr()`；`repr(x)`
  作为值（含引号选择、`\xXX` 控制字节转义与 UTF-8 透传）与 CPython 一致。
- **`d.get(k)` 一参在 `dict[str, str]` 上**：typed `str` 槽不可为 `None`，
  编译平面自 2026-12-04 起在编译期响亮拒绝（要求显式默认值
  `d.get(k, "")`），不再静默返回空串；二参形式及 `dict[str, int]` 等的
  一参形式与 CPython 一致。
- 编译平面不支持的容器方法（响亮拒绝；解释器支持）：
  list 的 `extend` / `remove` / `sort`（动态与 typed 都不支持；
  `insert` 动态可用、typed 不支持）、dict 的 `popitem`、
  `update(kw 形式)`。支持的：list 的 `append` / `insert`(动态) /
  `pop` / `clear` / `index` / `count` / `reverse` / `copy`，dict 的
  `get` / `setdefault` / `pop` / `keys` / `values` / `items` /
  `update(字典)` / `copy` / `del`。
- dict/set 推导式与 list 推导式：单生成器形式三平面一致（含 if 过滤、
  元组目标、目标作用域）；**多生成器**（`for x in a for y in b`）支持
  面不一致——避免使用。

## 4. 类（record 类型）

- dataclass 语义：`P(a, b)` 按声明顺序位置构造；`self.x` 读写；
  方法可互调——与使用 `@dataclass` 的 CPython 一致（探针：构造、
  字段写、方法链、容器字段每实例独立、str 字段）。
- **继承、类变量、用户 `__init__` 响亮拒绝**（编译错误，解释器
  TypeError）。
- 容器字段默认值**每实例独立**（CPython 的共享可变默认值陷阱不
  存在）；参数默认值整体不支持（见下）。
- 实例允许自由别名、不 drop（内存随进程）；嵌套实例字段暂不支持；
  实例不可装箱。

## 5. 函数与作用域

- **一个名字一种类型**：同一作用域一个名字只能有一种表示（`x = 5`
  后 `x = "a"` 编译错误）。
- **`x /= y` 让整型名字变成 float**（2026-12-06 起，与 `x = x / y`
  一致）；`x: int = 10; x /= 4` 仍 panic `float cannot be used as int`。
- **None 永不是 str**（2026-12-06 起）：源码里可见的 None 进 str 槽
  （`x: str = None`、`-> str` 函数 `return None`、str 形参、str 字段、
  list/dict 字面量与存储）是编译期错误 `None cannot be used as str`；
  运行期才出现的 None 是四个编译平面同一文案的
  `TypeError: None cannot be used as str`。
- **None 上的属性读写**：`x.attr` / `x.attr = v` →
  `AttributeError: 'NoneType' object has no attribute 'attr'`（2026-12-06
  起）。None 上的方法调用、`len(None)`、`None + 1`、`None < 1`、`1 in None`、
  `for x in None`、`None[0]` 都是编译期错误，文案同 CPython（2026-12-09 起）。
  **None 只在运行期出现**（经未注解的形参、变量、容器元素、缺键的返回值）
  也是 CPython 文案的 `TypeError`（2026-12-24 起，此前是段错误）：算术与
  `**`、一元 `-` 报 `unsupported operand type(s) for +: 'NoneType' and
  'int'`；`<` `>` `<=` `>=` 报 `'<' not supported between instances of
  'int' and 'NoneType'`（此前静默答 `False`）；`None[0]`、`None[0] = 1`、
  `1 in None`、`None()`、`for x in None`、`list(None)`、`sum(None)` 同理
  （`'NoneType' object is not subscriptable` / `does not support item
  assignment` / `argument of type 'NoneType' is not iterable` / `'NoneType'
  object is not callable` / `'NoneType' object is not iterable`）。
  `==`/`!=` 与 None 比较照常。
  **C 后端 ir2c 同日跟上**（此前 `for x in n` 零次循环、`[x for x in n]` 答
  `[]`、`len(n)` 答 `0`、`int(n)` / `float(n)` 答 `0` / `0.0`，n 到运行期是
  None 或一个数）：现在是同样文案的 `TypeError`，`len(None)` 是 `object of
  type 'NoneType' has no len()`，`int(None)` / `float(None)` 是 CPython 的两句；
  ir2c 上双目、比较、一目与 `in` 的失败文案自此带类型名（此前是
  `unsupported operand type(s) for +` 这类不带类型的短句）。
  **文案**（2026-12-23 核对，410 个 None 字面量操作数形状与 CPython 逐个比）：
  上面列的形状与 CPython 逐字相同；数值运算也是（`None + 1` →
  `unsupported operand type(s) for +: 'NoneType' and 'int'`）。另一个操作数是
  序列时是通用形状，不是 CPython 给序列的专门文案——`'a' * None` 编译期说
  `unsupported operand type(s) for *: 'str' and 'NoneType'`，CPython 运行期说
  `can't multiply sequence by non-int of type 'NoneType'`；`[1] + None` 编译期说
  `… for +: 'object' and 'NoneType'`，CPython 说
  `can only concatenate list (not "NoneType") to list`。动态值（未注解形参、
  `object` 名字）的类型名写作 `'object'`，编译期不知道它运行期是什么。
  `'%s' % None` 也按"None 字面量作操作数"编译期拒绝（CPython 能运行，打印
  `None`）：同一件事经变量或形参带进来的 None 作 `%` 的右值，编译平面在运行期
  报上面那句通用文案（CPython 打印 `None`）。
- **`**` 的操作数必须是 int/float/bool**：`[1, 2] ** [1, 2]`、`"a" ** 2` 在
  运行期都是
  `TypeError: unsupported operand type(s) for ** or pow(): 'list' and 'list'`；
  一元 `-` 作用于非数同样是 CPython 文案的
  `TypeError: bad operand type for unary -: 'list'`（2026-12-09 起）。
- **带返回注解的函数每条路径都必须 return**（注解不是 `object` 时）：
  可能落空的函数编译期拒绝（`function 'f' can fall off the end without
  returning ...`，2026-12-06 起）；`while True:` 无 break、通配符之后的
  `match` 视为不会落空。无注解函数落空返回 None。
- **实参数量在编译期检查**（2026-12-06 起，文案同 CPython）：
  `xs.append(2, 3)` → `list.append() takes exactly one argument (2 given)`，
  `d.get()`、`"-".join(xs, ys)`、`xs.insert(0)`、`len(1, 2)`、`set.add(3, 4)`
  一律拒绝；`d.update()` 不带参数是空操作（与 CPython 3.12 一致）。
- **接收者种类**：方法调用的接收者种类静态可知且不对 → 编译期拒绝
  （`xs.startswith(1)`、`None.upper()`）；动态值 → 运行期
  `AttributeError: '<type>' object has no attribute '<name>'`（此前段错误）。
  `len(5)` / `len(None)` → `TypeError: object of type 'int' has no len()`。
- **str 方法的参数**：查找的子串必须是 str（`s.find(1)` →
  `TypeError: must be str, not int`），start/end 必须是 int 或 None。
- **关键字参数重复**：`print("a", sep="-", sep="+")` → `SyntaxError:
  keyword argument repeated: sep`（此前静默取最后一个）。
- **装饰器**：仅支持函数上的 `@export`（C ABI 外链）；其余装饰器（含
  类装饰器）全部平面语法期响亮拒绝（`only @export is supported`，
  2026-12-04 起对齐共享解析关卡）。
- **无默认参数**（每个参数必填）、无 `*args`、无 `**kwargs`、无
  `f(*[1,2,3])` 星号调用——全部响亮拒绝（三个平面一致）。lambda 只在
  **函数体内**支持（提升为模块级函数，不能有默认参数、不能捕获）；
  模块级 lambda、作实参的 lambda、立即调用的 lambda 一律响亮拒绝。
  关键字实参 `f(b=3, a=1)` 不支持。
- **`global` / `nonlocal` 语句**：全部平面响亮拒绝（解释器曾静默忽略，
  2026-11-28 起在共享解析关卡拒绝，与编译平面对齐）。
- 闭包（内层函数捕获外层局部量）拒绝；无捕获嵌套函数支持。
  2026-12-06 起：**模块里恰有同名全局也算捕获**（`n = 1` 下嵌套函数
  读外层函数的局部 `n` 此前静默读成全局）；嵌套函数按外层函数链
  命名（`outer__a__b`），所以并列的嵌套函数可以各有同名的内层函数、
  嵌套函数可以与外层函数同名、兄弟嵌套函数可以先调用后定义；
  **同一函数里同名嵌套函数只能定义一次**（含 if/else 两支各定义一次）；
  嵌套函数可以作为值传递；类不能定义在函数里（响亮拒绝）。
  2026-12-23 起：**嵌套函数不得与声明它的函数的参数或变量同名**
  （`nested function 'x' shares its name with a parameter or a variable
  of the function that declares it`）。此前 `def outer(x): def x(k): …;
  return x(x)` 打印 2（CPython 抛 `TypeError`）——按名字调用到的是嵌套
  函数，把名字当值读到的却是参数。同一条规则：中间一层函数绑定了某个
  名字，它更里层对这个名字的使用是那个局部量或对它的捕获，绝不是更外层
  的嵌套函数；推导式目标同理（`[a for a in xs]` 里读到的 `a` 是元素）。
- 推导式目标只属于推导式（Python 3 作用域）；函数里后赋值的名字是
  整函数局部量（UnboundLocalError 规则）。直线代码里先读后赋是编译期报错；
  赋值在可能没执行到的分支或循环里时，2026-12-08 起编译平面
  （`siluc` / `pybuild` / `siluc1` / `ir2c`）运行期抛 `UnboundLocalError`
  （此前读到槽里的残留值：int 是一个来历不明的数，str 段错误）。模块变量同理：
  模块层可能未绑定就读、或函数读了模块在第一次调用之后才绑定的变量，抛
  `NameError`（此前打 0）。
- **函数局部量遮蔽模块全局**（与 CPython 一致）：函数里任何赋值都让
  名字成为局部量，与模块同名全局无关；局部量有自己的槽位，种类取自
  本函数自己的赋值。2026-12-05 起局部量不再继承全局的种类——修前
  `n = 1` 下的函数局部 `n = "x"` 使 `len(n)` 得 0、`n = 2.5` 运行期
  错报类型错、`ws = ["a"]` 下的局部 `ws = [1, 2]` 编译期错拒。
- `sorted`：编译平面无 `sorted` 内建（响亮拒绝）；解释器的 `sorted`
  就是 Python 的 sorted（`key=`/`reverse=` 完全支持）。
- **海象 `:=`**：全部平面响亮拒绝（解释器曾误解析为 None 再报运行
  时错，2026-11-28 起语法期拒绝）。
- `__name__` / `if __name__ == "__main__"`：解释器可用；编译平面
  `__name__` 未定义（响亮 NameError）——2026-12-07 起它是一个普通 if
  （Python 前端与 C 后端曾把它编译成 `pass`，受保护的代码块静默消失）。
  解释器上 `__name__` **只在入口文件里**是 `__main__`：`import` 把被导入
  的文件内联进同一个全局环境，被导入的文件里读 `__name__` 得到的也是
  `__main__`（CPython 是模块名），它写的 `if __name__ == "__main__":`
  守卫因此在解释器上会执行。
- **程序入口 `main` 与退出码**（2026-12-10 起三个 typed 平面与 Rust 神谕
  一致；规则以 `silu interpret` 为准，CPython 不会自己调用 main）：模块
  语句按顺序执行完，入口再**无参调用** `main()`，返回值是进程退出码——
  int 取低 8 位（`return -1` 是 255、`return 300` 是 44），`True` 是 1
  （bool 是 int），`None` / `False` / float / str / 容器 / 实例 / 函数都是 0。
  模块代码自己写的 `main()` 调用照常执行，入口的那一次仍会再调用一遍
  （模块层显式调用 `main()` 的程序，`main` 运行两次）。
  编译平面按**运行期的值**作答：`def main(): return fib(7)` 退出码 13
  （此前无注解 main 的装箱返回值与 `-> bool` 一律答 0）。
  - `def main(n)`：编译期拒绝
    `main() takes 1 argument(s); the program entry calls it with none`
    （入口只能无参调用它；此前 Python 平面构建时崩、siluc1 的二进制打印
    None）。解释器在运行期报错。
  - **模块变量叫 `main`**（没有 `def main`）：`main = 5`、`main = [1, 2]`、
    `main = "hello"`、`main = 1.5` 之后 `print(main)` 打印值、退出 0，入口
    什么也不调用。编译平面在 IR 里把这个变量改名为 `__silu_main_var`
    （入口符号 `main` 留给程序入口，与用户函数 `main` 改名为
    `__silu_user_main` 同一类处理；此前 pybuild 拒绝且文案只有 `main`，
    siluc 的二进制 SIGBUS）。函数里的同名局部量、同名形参/关键字、同名
    字段与方法都不受影响（记录类构造器的关键字实参是字段名，也不改名）。
    因此它只能由**字面量的普通赋值**（含容器
    字面量、负数字面量）与增强赋值绑定；其它绑定形式编译期拒绝
    `the module variable 'main' can only be bound by a plain assignment of
    a literal here: ...`——`main = x`、`main = g`、`main = g()`，以及
    for 目标、推导式目标、元组解包（解释器会调用 `main` 当时持有的
    可调用值，这些平面只调用 `def main`）。已知瑕疵：可能未绑定就读的
    报错文案里出现的是改名后的名字
    （`name '__silu_main_var' is not defined`）。
  - **模块级赋值重绑定函数名**（`def f() -> int: ...` 之后 `f = 5`）：
    编译期拒绝
    `a function name cannot be rebound by an assignment: 'f'`（含 `def main`
    之后再 `main = 5`；赋值在 def 之前或之后、带注解、增强赋值、for
    目标、元组解包都算）。CPython 在调用处抛
    `TypeError: 'int' object is not callable`，解释器答 5。函数内的同名
    局部量、与**方法**同名的模块变量不受影响。wasm 后端同样编译期拒绝
    （同一句文案，`wasm_backend refuse:` 前缀）；模块级同名函数定义两次
    在 wasm 后端也是编译期拒绝。
  - **模块层取了生成代码自己的符号名**（2026-12-11 起，两个 typed 平面与
    Rust 神谕一致）：模块变量或模块级 `def` 的名字与运行时定义/声明的
    符号相同（libc 的 `printf`、`malloc`、`free`、`exit`、`pow`、
    `getchar`、`snprintf`、`strlen`…，运行时函数 `rawstr_append`、
    `pyobj_eq`、`silu_panic`、`create_int`、`list_append`…，运行时全局
    `silu_true`、`silu_false`、`char1_pool`、`cpoff_tab`、`pyoff_tab`、
    `__silu_line`…，或转换器私有的入口名 `__silu_user_main`、
    `__silu_main_var`、`silu_fn_table`）→ 编译期拒绝
    `'printf' is a name the generated code already uses (a runtime, C, or
    entry symbol): choose another name for the module-level binding`
    （三个平面同一句文案；神谕输出带它自己的 `silu-conv:` 前缀）。此前
    `printf = 5` + `print(printf)` 让 siluc1 的二进制把模块变量并进被调
    符号、SIGBUS 死掉（`malloc = 5` 这类不被打印的静默接受，二进制是
    地雷；`__silu_line = 5` 在 siluc1 上打出 2——运行时的行号计数器——
    静默错答案）；pybuild 以 clang 报错的碎片（光一个符号名）拒绝；
    神谕的 .ll 被 clang 拒绝。保留名全集**从发射的运行时文本推导**
    （Python 平面读模块符号表——就是 .ll 渲染器打印的那张表；神谕扫它
    内嵌的前缀快照），不是手维护的表。`main` 不在内：模块变量 `main`
    仍改名（见上），`def main` 是入口。同名作**函数局部量/形参、嵌套
    `def`、for 目标**照常编译 = CPython（局部量是 alloca，嵌套函数提升
    为 `go__pow`，都不是模块符号）；**类名不进符号表**，`class printf`
    照常编译；运行时文本里没有的名字（`abs`、`memcpy`、floor 返回 int
    一类的其它原型、`atan2`/`fmod`/`hypot` 两参名）从来就没坏，照常编译
    = CPython。**例外（clang 见名就折叠的 C 数学函数）**：模块级
    `def` 取了 `_RESERVED_LIBM_1ARG`/`_RESERVED_LIBM_2ARG` 里的名字、
    参数个数匹配、且**没有任何注解证明其它表示**（一元：
    `sqrt`、`exp`、`log`、`log2`、`log10`、`exp2`、`log1p`、`logb`、
    `sin`、`cos`、`tan`、`asin`、`acos`、`atan`、`sinh`、`cosh`、
    `tanh`、`erf`、`floor`、`ceil`、`round`、`trunc`、`nearbyint`、
    `rint`、`fabs`；二元：`atan2`、`fmod`、`remainder`）→ 同一句文案
    拒绝：clang 会把对内部函数的调用整个换成真 libc 调用、函数体
    从不运行——修前 `def sqrt(x: float) -> float: return 1.5` +
    `print(sqrt(2.0))` 在三个平面都静默打出 `1.4142135623730951`
    （函数体改成 2.8 也打 libc 答案；.ll 在 -O1 下被换、-O0 下按体
    答——名字+原型就触发，与 alwaysinline 无关；**全无注解的 def
    也折叠**——`def sqrt(x): return 42.5` 打 1.414，种类是从函数体
    与调用点推断的）。有注解证明其它表示的照常编译 = CPython：
    `def floor(x: float) -> int` 答 9、`def abs(n: int) -> int` 答
    42、三参的 `def fma`、参数个数不符的 `def atan2(x: float)`。
    这两张名单是**经验钉**（本工具链 clang -O1/-O2 实测会折叠的
    名字，逐名探针验证），新门禁 2b 节把名单里每个名字在其可折叠
    原型上于两个平面钉到拒绝。解释器不拒：它按 CPython 跑这些程序
    （参考平面）。
    新门禁 `tests/test_wave10_cnames.py` 从发射的 .ll 推导全集、
    278 个合法标识符名逐个钉拒绝。
  - 仍开着（同族但不同一位置）：C 后端 ir2c 与 wasm 后端对同一族形状
    未做同样拒绝（不在本轮范围）；类方法改名的碰撞（类 `C` 的方法 `m`
    发射 `C__m`，模块级 `def C__m` 会覆盖它——手写 `C__get` 的探针上
    CPython 本就因注解 NameError，两平面按用户定义答 9）；
    C 后端 ir2c 对 `-> object: return 7` / `return True` 仍答 0，并拒绝
    `def main(): return None`。
  - **C 后端 ir2c 的入口与 `SystemExit`**（2026-12-10 起）：`main()` 的
    实参、`main` 既是函数又是模块变量，编译期点名拒绝（`.ll` 平面见上，
    文案不同）。`-> object` 的 main 返回 int / bool 时退出码取其值
    （此前一律 0），`return None` 可编译（此前拒绝）。
    `raise SystemExit(x)` 与解释器、CPython 一致：x 是 int / bool 时是
    退出码；其它值打到 **stderr** 并退出 1（str 原样，两个实参按元组）；
    无实参、`None`、裸 `raise SystemExit` 退出 0。`.ll` 平面对非 int
    实参 panic `TypeError: expected an int value`，裸 `raise SystemExit`
    编译期拒绝。`raise X(msg)` 在 ir2c 上仍是"X: msg"打到 **stdout**、
    退出 1（与其它编译平面同一形状，`tests/test_raise.py`）。
  - **ir2c 上被调名按词法解析**（2026-12-10 起，与 CPython 的查找顺序
    一致）：先找所在函数的形参/局部量，再找模块级绑定，最后才是程序
    的函数、类与内建。命中的值不是函数时在调用处 `TypeError`
    （`len = 5; len([1])`、`def g(len): return len([1, 2])`、形参叫
    `Node`）——能在编译期证明的（值的一种已知、且所在函数被调用）
    编译期点名拒绝，动态值运行期抛，没人调用的函数里编译成一次不会
    执行的抛错。此前 ir2c 直接去调同名内建/函数/构造器（答 2）。
    `def str(n: int) -> int` 这类程序自己定义的同名函数照常被调用。
- **调用点的名字解析**（2026-12-10 起，两个 typed 平面与 Rust 神谕一致）：
  调用 `name(args)` 的 `name` 按**读它**的规则解析——先是所在函数的
  形参/局部量，再是模块级绑定（该名字的 `def`，或模块任何位置对它的
  赋值），以上都没有才是内建。`def len(x: int) -> int: return 42` 之后
  `print(len(7))` 打印 42（此前三个编译平面都答内建的答案；`def sum` 段错误）。
  - 被调名字的槽装不下函数（int/float/str/list）→ 编译期拒绝，文案是
    CPython 的 `TypeError` 加上这个名字是什么：`len = 5` 之后
    `print(len("abc"))` → `'int' object is not callable: 'len' is a module
    variable, not the builtin`；函数里的局部量或被注解为 int 的形参 →
    `... 'len' is a variable of the function 'g', not the builtin`。
  - 槽是动态值 → 运行期检查：`TypeError: 'int' object is not callable
    (line N)`，退出码 1。经形参/局部量/模块变量调用函数（含零参）照常支持；
    实参数量不对也是运行期报错（`g = inc; g()` → `TypeError: inc() takes
    exactly one argument (0 given)`，此前编译期拒绝 `call to unknown
    function 'g'`）。
    wasm 后端对同一形状（被调名绑到非函数的值）给同一句运行期文案与退出码
    （`TypeError: 'int' object is not callable (line N)`，此前是裸 `unreachable`）；
    静态可知的槽两个 typed 平面仍是编译期拒绝——wasm 后端的模块绑定是运行期
    事实（`$def.<name>`），所以它总在运行期回答。
  - 模块层的调用按**该语句之前**的绑定解析：`print(sum([1, 2]))` 写在
    模块的 `sum = 5` 之上时仍是内建。
  - 已知边界：函数体里按名字调用一个模块在**其后**才赋值的内建名
    （`def g(): return len("ab")`，模块先 `print(g())` 再 `len = 5`）——
    CPython 在那里用的是内建，编译平面拒绝整个程序（读与调用都解析到
    模块变量）。`fmt` 是 f-string 的降级目标——程序自己的 `fmt` 与它会
    分叉的形状由三个前端拒绝（见上文「名字 `fmt` 归编译器」）；
    用户 `def pow` 是模块层取了生成代码自己的符号名（2026-12-11 起按名
    响亮拒绝，见上一节）。
  - Rust 神谕不降级"经函数自己的变量"与"经动态模块变量"的调用，按它
    自己的理由拒绝（`'f' is a variable of the function 'g' and is called:
    a call through a function's own variable is not lowered here`）；模块
    变量的拒绝文案与 typed 平面逐字相同。

- **内建拿到吃不了的种类**（2026-12-11 起，两个 typed 平面；此前
  `print(sum("ab"))` / `sum(5)` / `sum({"a": 1})` 在两个 typed 平面
  段错误）：实参种类静态可知且一定错 → **编译期拒绝，文案 = CPython
  的 TypeError**（去掉异常类名前缀，报在 `Error building`）：
  `sum(5)` → `'int' object is not iterable`、`sum("ab")` →
  `unsupported operand type(s) for +: 'int' and 'str'`（list[str] 与
  str 键的 dict 同文案）、`sum([1, 2], "a")` →
  `sum() can't sum strings [use ''.join(seq) instead]`（CPython 先查
  start 的类型，任何 str start 都拒）、`chr("a")` →
  `'str' object cannot be interpreted as an integer`、`ord(5)` →
  `ord() expected string of length 1, but int found`、`list(5)` /
  `tuple(5)` / `set(5)` / `dict(5)` → `'int' object is not iterable`
  （此前 `list(5)` 会先建一只空盒再拒绝）。`None` 字面量同样编译期拒
  （`sum(None)` → `'NoneType' object is not iterable`）。
  - 值是**动态的**（`o: object = ...`、未注解形参）→ 判定住在共享
    运行时里（两个 typed 平面与 Rust 神谕的前缀同一段字节，ll parity
    不受影响）：`sum(o)` 经 `pyobj_iter_keys` 取元素——int/float/bool
    盒 → `'int' object is not iterable`（带类型名），str 盒 → 迭代
    字符后 `+: 'int' and 'str'`，dict 盒 → 迭代键后同一文案；
    `list(o)` / `tuple(o)` / `set(o)` / `dict(o)` / 泛型 `for` 同走
    `pyobj_iter_keys`（此前是 `object is not iterable` 无类型名）；
    `len(o)` → `object of type '%s' has no len()`（此前
    `object of this type has no len()`）；`sum(xs, start)` 的 start
    是 str 盒 → `sum() can't sum strings [...]`（调用点一次标签
    测试；Rust 神谕整体拒绝 sum，语料无 sum 调用，parity 不受影响）。
  - `chr(o)` / `ord(o)` / `int(o)` / `float(o)` 的动态实参保持原有的
    受检解箱（响亮 TypeError、绝不段错误），文案仍是平面自己的
    `expected an int value` / `expected str`——这两个发射形状是 Rust
    神谕逐字节镜像的，调用点换文案会破坏语料 parity；静态可知的
    种类已在上面的编译期拒绝里拿到 CPython 文案。None 字面量实参
    编译期拒绝（见上）。
  - `sum` 现在按 CPython 的折叠语义吃一切可迭代盒：list/set/tuple 盒
    （同一结构）直接折叠，dict 折叠**键**（`sum({1: 2})` 得 `1`），
    str 折叠字符（对 int start 抛 CPython 的 `+` 文案）——此前只吃
    list 盒。空表加 start：`sum([], 5)` 得 `5`。
  - CPython 合法但编译平面不服务的形状**如实拒绝**（解释器照 CPython
    跑）：`sum(d: dict[int, int])`（CPython 折叠 int 键）→
    `sum() over a dict is not supported in compiled code`。
  - 动态算术操作数（`+`、`-`、`*`、`//`、`%`、位与移位）的类型错
    panic 现在带两个操作数的类型名，与 CPython 逐字一致（`1 - "a"` →
    `unsupported operand type(s) for -: 'int' and 'str'`；此前
    `unsupported operand types for -`）。两条已知残差：CPython 对
    "list/str 拼接对象"有专属文案（`[1] + 1` → `can only concatenate
    list (not "int") to list`），这里仍是通用 `+` 文案；实例盒在
    运行期没有类名，报 `instance`。
  - 运行期才出现的 None 仍是用户裁决项，未动：`sum(f())`（f 返回
    None）在 `pyobj_add` 读空指针段错误，与本轮之前一致。

## 6. 语句与控制流

| 构造 | CPython | Silu 解释器 | Silu 编译平面 |
|---|---|---|---|
| `for/else` | 有 | 按 CPython 运行（参考平面，2026-12-07 起） | 响亮拒绝（入口文件与被导入的文件同一规则） |
| `while/else` | 有 | 响亮拒绝 | 响亮拒绝 |
| `x **= n` | 有 | 按 CPython 运行 | 响亮拒绝（`the operator '**=' is not part of Silu`；C 后端曾当成普通赋值答 5） |
| 多 `for` 子句的推导式 | 有 | 按 CPython 运行 | 响亮拒绝（`a comprehension with more than one 'for' clause is not part of Silu`；pybuild 曾答错） |
| `for xs[0] in ...` 这类非名字的 for 目标 | 有 | 响亮拒绝 | 响亮拒绝（同一文案；pybuild 与 C 后端曾答 `[9, 9]`） |
| `...`、复数字面量、`def f[T]` 类型参数 | 有 | 按 CPython 运行 | 响亮拒绝 |
| `try/except` / `finally` / `try/except*` | 有 | 响亮拒绝（执行前） | 响亮拒绝 |
| `with` | 有 | 响亮拒绝（执行前） | 响亮拒绝 |
| `async def` / `await` / `async for` | 有 | 响亮拒绝（执行前） | 响亮拒绝 |
| `yield` / `yield from` | 有 | 响亮拒绝（执行前） | 响亮拒绝 |
| 生成器表达式 `(x for x in xs)` | 有 | 支持 | 响亮拒绝 |
| `*xs` 星号解包、`**d` 双星解包 | 有 | 响亮拒绝（执行前） | 响亮拒绝；字典/列表显示里的 `{**a}`、`dict(**a)`、`f(**d)`、`[*a]`、`f(*xs)` 2026-12-06 起三个前端一致拒绝（此前 Python 平面对 `{**a}` 打 `{}`） |
| `type X = int`、仅位置参数 `/` | 有 | 响亮拒绝（执行前） | 响亮拒绝 |
| 分号 `;` 复合行 | 有 | 响亮拒绝 | 响亮拒绝 |
| 反斜杠续行 | 有 | 支持 | 响亮拒绝 |
| `raise` | 有 | 支持 | **支持**（运行时响亮 panic，退出码非 0，无捕获） |
| `assert` | 有 | 支持 | 响亮拒绝 |
| `import` | 有 | 支持；没有对应 `.si` 的模块在执行到 import 时抛 `ModuleNotFoundError`（与 CPython 同） | 只认两种：同目录的 `<m>.si`（内联）与 `from c import ...`；`from __future__ import ...` 惰性保留。其余——`import math` 这类标准库、带点的名字、相对导入、裸 `import c`——三个前端在 import 处同文案拒绝（`import of 'x': there is no x.si next to the importing file ...`；2026-12-23 起。此前原样留下：用到名字时才报 `NameError`，没用到的照常跑完，程序少了模块还继续） |
| `lambda` | 有 | 支持 | 仅函数体内（提升为模块级函数；无默认参数、无捕获；零参 `lambda: e` 2026-12-06 起三个前端一致）；模块级 / 作实参 / 立即调用响亮拒绝 |
| 海象 `:=` | 有 | 响亮拒绝 | 响亮拒绝 |
| `match` | 完整模式匹配 | 值 / 或 / 捕获 / 通配 / 单例 / 序列 / 类模式 + 守卫，按 CPython 运行（序列模式至多一个星号项，星号绑定其余项组成的新列表——2026-12-10 起；此前星号项按 1 个计，长度不同就不匹配）；映射模式响亮拒绝 | 字面量 case、捕获、通配、类模式；动态主题不支持序列模式（响亮拒绝）；或模式与负数字面量 case 自举前端在解析期拒绝（Python 前端与解释器按 CPython 运行）；全 int 字面量降 switch |
| 三元 / 短路 / `is` / `isinstance` | 有 | 一致 | 一致 |
| `print(sep=, end=)` | 有 | 一致 | 一致 |
| 增强赋值的求值顺序 | 先读目标（对象、下标、当前值），再求右值，最后存储 | 一致 | 一致（`siluc`/`pybuild`/`siluc1` 2026-12-05 起；ir2c 2026-12-07 重写起——下标曾求值两次） |
| `input()` | 有 | 一致 | 一致 |
| 文档字符串 / pass / 三引号 | 有 | 一致 | 一致 |
| 单行块 `if x: print(1)` | 有 | 按 CPython 运行 | 响亮拒绝（三个前端一致，`one-line suites are not part of Silu`；2026-12-07 起 Python 前端也拒绝） |
| 括号嵌套：同时打开的 `(` `[` `{`（调用、字面量、下标、推导式都算） | 200 层；第 201 层 `SyntaxError: too many nested parentheses` | 一致（CPython 的解析器） | 一致（2026-12-23 起三个前端同文案、同行号；此前两个手写前端不限深度——神谕前端 3,000 层栈溢出崩溃，自举前端照单全收） |
| 缩进层级：嵌套块 | 99 层；第 100 层 `IndentationError: too many levels of indentation` | 一致 | 一致（2026-12-23 起；此前手写前端不限——神谕前端 5,000 层栈溢出崩溃） |
| 不带括号也不带缩进的嵌套：一元 `-` `+`、`**`、`not`、三元表达式、`elif` 链、lambda 体 | CPython 的解析器在约 6,000 层报 `MemoryError`（嵌套 lambda 约 3,000 层；数字随机器的栈变化，是资源上限不是语言规则） | 同 CPython | 两个手写前端按解析器帧计数，超过 12,000 帧响亮拒绝（lambda 体计 24 帧，即嵌套 lambda 500 层）：`too deeply nested: more than 12000 levels of unary operators, 'not', conditional expressions, 'elif' arms and lambda bodies ...`（2026-12-23 起；此前栈溢出崩溃）。所以约 6,000–12,000 层之间只有自举编译器编译；嵌套 lambda 第 501 层起 CPython 编译而自举编译器拒绝。Python 平面的编译器（`silu build`）与参考解释器同深（见下文"编译期的嵌套深度"） |
| 递归深度（运行期） | 默认上限 1,000 帧：更深抛 `RecursionError: maximum recursion depth exceeded`（3.12 实测：模块层调用的函数递归 998 层可运行，999 层抛；差一两帧随版本） | **1,000 帧，同 CPython**：第 1,001 帧抛 `Runtime Error: maximum recursion depth exceeded`，与 CPython 同处（实测同为 `f(998)` 可运行、`f(999)` 报；函数、lambda、方法、作回调的函数都算）。2026-12-23 起如此；此前受 Python 自身的递归上限所限，约 139 层就报 | **不检查**。尾调用编译成循环，任意深度照跑（一千万层实测约 1 秒）；非尾递归每帧约占 48 字节栈，8 MB 的主线程栈上约 17.4 万层可运行（实测 173,827 层可、175,585 层崩），再深是段错误（SIGSEGV，shell 里退出码 139）而不是 `RecursionError`。帧的大小随局部变量变，这个数字不是语言规则 |
| 模块级控制流里的 `def`（if/elif/else/while/for/match 的体内，含嵌套与 `@export`） | 有（执行到才绑定） | 按 CPython 运行（参考平面） | 响亮拒绝（三个前端一致，2026-12-10 起：`a def inside a control-flow statement at module level is not compiled: define it on the module's top level`；此前编译平面把两支的 def 都收下，答后一支的） |
| 模块级同名的 `def` / `class` 定义两次（两次定义不同） | 有（后一个覆盖前一个） | 按 CPython 运行 | 响亮拒绝（`a function 'f' is defined twice at module level`、`a class 'C' is ...`，def 与 class 同名同理；此前调用点一律答后一个定义）。**逐节点相同的重复定义不拒**（压平器生成的转换器自己重复了五个 `_builtin_` 辅助函数），编译时取后一个 |
| 模块层在 `def` 之前读函数名（调用或作值；含模块级 if/for 体内的语句与推导式） | 运行到时 `NameError` | 按 CPython 运行 | 响亮拒绝（`'g' is used at module level before its def statement: CPython raises NameError there`；入口文件与被导入的文件同一规则；此前编译平面照常运行该函数）。只管模块层的直接读：函数体里读后定义的名字不在其内 |
| `import m as a` | 有 | 支持 | 支持 |
| `from m import x as y` | 有 | 响亮拒绝 | 响亮拒绝（内联导入无法绑定别名；`from c import fn as f` 这一种受支持） |

**编译期的嵌套深度**：`silu interpret` 与 `silu build` 的前端、IR 生成器、转换器
都是 Python 里的递归程序，与 CPython 的解析器同深——CPython 编得了的程序，参考
平面就编译得了（实测 5,000 层一元运算符 / 三元表达式 / `not`、9,000 项链、5,200 支
`elif`；更深处由 CPython 的解析器先拒）。2026-12-23 起如此：此前它们受 Python
默认的递归上限（1,000 帧）所限，约 490 项链、245 支 `elif` 就报 `maximum
recursion depth exceeded`。

**源码文本**（三个前端一致，2026-12-05 起）：缩进按 CPython 的规则
校验——块的第一条语句必须在该块表头的右侧并确定这一块的列，其余语句
必须与它同列，模块层语句必须在第 0 列；不满足即是语法错误（此前自举
与 Rust 前端不校验，少缩两格的方法会静默变成带 `self` 的顶层函数）。
换行按通用换行处理（CRLF 与单独的 CR 都是一个换行）。未终止的字符串
字面量（单引号、三引号、bytes、f-string）、f-string 里单个的 `}` 与
未闭合的 `{` 都是语法错误。反斜杠加换行在字符串字面量里是行续接
（两个字符都不保留）。相邻字符串拼接（`"a" "b"`）与反斜杠语句续行
在自举与 Rust 前端被拒绝。空文件：三个前端一致拒绝（2026-12-07 起；
自举与 Rust 前端曾得到空模块）。

**导入的内联模型**（三个前端一致，2026-12-07 起；模块名只属于导入它的
文件——2026-12-13 起）：`a.X` 只在 `a` 是模块的地方改写成 `X`——`a` 没有
被函数绑定（形参、局部量、循环/推导式/lambda 目标），并且 `a` 是**本
文件**的 import 语句绑定的名字（`import a` 绑定 `a`，`import a as f`
只绑定 `f`，`from a import x` 不绑定模块名）。别的文件导入的模块在这里
不是名字：那里的 `d.X` 是对未绑定名字的属性读，与 Python 一样
NameError（编译平面编译期拒绝，解释器运行期抛出；此前别名表是整个
程序的，a.si 里的 `import d` 让主文件的 `print(d.v)` 读到了模块）。
函数体内的 import 提升到模块级，所以它的名字算作整个文件的。
`import leafx` 之后的 `def h(leafx: Q)` 里 `leafx.SCALE` 读的是自己的
参数（此前三个平面都读成模块的全局）。两个文件绑定同一个模块级名字
（`import collision: the name 'X' is bound at module level in both ...`）、
导入模块的名字在模块级再次被绑定（`import alias reused`）是编译期错误：
内联成同一个模块保不住两个名字。

**没有 `.si` 的 import**（2026-12-23）：Silu 没有 Python 标准库。`import m` 找的是导入方文件旁边的 `m.si`，找不到就不是 Silu 的模块——三个前端在 import 处拒绝，文案点名那个模块并指出行号（`import of 'm': there is no m.si next to the importing file, and Silu has no module of that name`），函数体内的 import 同样（它被提升到模块级）。已知的不用文件的 import 只有`from c import ...` 与 `from __future__ import ...`。参考解释器照 CPython：执行到那一行才抛。

**拒绝带行号**（2026-12-23）：编译平面的拒绝报出出错的那一行。三个前端的拒绝
（语法错误、子集外的构造）本来就带行号；转换器的拒绝——翻译一条语句时才判得出
的那一类：`len() takes exactly one argument (2 given)`、`None cannot be used as
str`、`'int' object has no attribute 'upper'`、`call to 'f' with 3 args (expected
2)`——现在也带：`Error building p.si: TypeError: len() takes exactly one argument
(2 given) (line 3)`，`siluc` 报同一句（`siluc1 failed on the input: TypeError:
... (line 3)`）。行号取被拒语句的**首行**（跨多行的语句、换行写的关键字实参都是）。
不带行号的只有整模块的预检在转换任何语句之前作出的拒绝（例如程序定义了与生成
代码同名的函数：`... is a name the generated code already uses`）——宁可不报行号，
也不报一个靠不住的。

**裸名共享**：被导入文件的模块级名字（函数、类、变量）并入导入方的
模块——`import silu_fe` 之后可以直接裸名调用 `fe_compile(...)`（`siluc.si`、
`silu_fe_main.si`、`silu_conv_main.si` 就是这个写法）。所以主文件里裸名读到
另一个文件的模块级变量是合法的 Silu，而 CPython 会抛 NameError；这与
`import collision`（两个文件绑定同一个名字要拒绝）是同一个模型的两面。
与 Python 不同的只有**模块对象**：内联后没有模块对象这个值，`d.v` 里的 `d`
若不是本文件 import 的模块名，就是一个没绑定的名字（见上）。

## 7. 输出时机（编译平面）

`print(a, b, c)` 编译产物**逐个求值、逐个输出**；CPython 先求值全部
参数再统一格式化。后面的参数修改了前面的可变参数时输出不同：

```python
d = {"b": 2}
print(d, d.pop("b"))      # CPython: {} 2   Silu 编译: {'b': 2} 2
```

这里求值顺序本身一致（从左到右）；`silu interpret` 与 CPython 一致。
需要一致输出时，把变更与打印分开写。增强赋值的目标（对象、下标、
当前值）先于右值求值，与 CPython 一致（见 §6 的表）。

## 8. 差异背后的纪律

1. **宁报 ERROR 不出错误字节**：编译平面遇到不支持的构造一律响亮
   拒绝（编译期 NotImplementedError / 语法错误，或运行时响亮
   panic / wasm `unreachable`），绝不静默给近似结果。本文标"响亮
   拒绝"的条目都是这个纪律的产物。
2. **每一版与 CPython 对拍**：语义门禁的期望值由真 CPython 现场产生；
   探针电池（数值 / 字符串 / 容器 / 类 / 控制流 / 内建矩阵）持续
   扩充，新分歧先对拍再定性（bug 修复，边界文档化）。
3. 已知 bug 与待裁决项跟踪在 `reference/STATUS.md` §四。
