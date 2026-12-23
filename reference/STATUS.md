# 会话状态与 TODO（2026-12-24，交接锚点）

> 交接快照：当前状态、未决事项、调查现场、关键教训。
> 规约细节锚点仍是 `reference/PROGRESS.md`；本文负责"接下来做什么"。
>
> **换客户端第一站 = §四 顶部（2026-12-24 夜，"审计后续"条在最前，其下是
> 2026-12-13 夜间第 12–26 轮的快照）**：审计线索的修复（`d49219d`…`e33e7e9`，十一笔）
> 已推 `nightly main`——运行期 None 的空指针入口、ir2c 的静默
> 循环、证明器的过度承诺、转换器的平方级扫描、压平器的静默丢弃、自举依赖表。
> 上一段（2026-12-13，夜间第 12–26 轮已收口）：
> 第 12–16 轮已推 `nightly main`（`63c6d94`、`1f393b1`、`3329184`、
> `1425feb`、`bdf23c4`、`4d623b0`（第 14 轮文档）、`701e4a4`（第 15 轮）、
> `b7ec43e`（第 16 轮）、`319df10`（第 17 轮）、`d62afbe`（第 18 轮）、`fa25e1c`（第 19 轮）、`e92a50a`（第 20 轮）、`7204232`（第 21 轮）、`11a136a`（第 22 轮）、`eb047dd`（第 23 轮）、`eb1002e`（第 24 轮）、`f67c844`（第 25 轮）、`c55bf2d`（第 26 轮））：
> 第 12 轮 ir2c 的 typed list 切片与 list/dict 推导式（顺带修掉 str 切片
> 默认上界把基座求值两次）、包版本单一来源（wheel 名 `pysilu-1.26.0`）、
> 两条陈旧 TODO 关闭、CI 认知更正（push 只跑 fast；tag 的慢层在
> `release.yml`）；第 13 轮 ir2c 的 tuple 赋值 / 链式赋值 / `del` /
> 推导式元组目标与 `.items()`；第 14 轮解包按 CPython（新运行时入口
> `pyobj_unpack_keys`：元组赋值、for 元组目标、推导式元组目标的 dict
> 按键 / str 按码点 / 非可迭代 CPython 原文；种类推断；两个参照解释器；
> 神谕镜像）；第 15 轮导入的模块名只属于导入它的文件（内联改写按文件
> 进行：a.si 的 `import d` 不再让主文件的 `print(d.v)` 读到模块——
> CPython 是 NameError；0 回归矩阵 420 程序）；第 16 轮 int-only
> 三个平面（irvm 两个 VM + 树解释器）的 `and`/`or` 答操作数、静默兜底
> 全部响亮（新门禁 `tests/test_irvm.py`，参照 = 真 CPython）；第 17 轮
> 解包个数不符的文案 = CPython 带数目的两句（新运行时
> `silu_unpack_mismatch`；前缀 571,370 B）；第 18 轮 typed 平面的 bytes
> 字面量改为编译期拒绝（此前静默当 str）；转换器自身的字节用法并入 `_panic_string`；第 19 轮动态转换器未知 op 响亮拒绝 + 三处死代码与过时头注释清理；第 20 轮方法作值（另一个实例的方法、非全盒签名）改为编译期拒绝（修前两平面段错误）；第 21 轮 IR 解释器注解赋值转换失败不再静默绑定原值；第 22 轮裸注解声明不再绑定 None；第 23 轮旧手写 IR 的裸字符串注解保持原转换契约；第 24 轮立即调用 lambda 的拒绝文案改说程序形状；第 25 轮 IR 解释器不再按内容猜字符串字面量；第 26 轮 printf 非法格式改响亮 TypeError。平面与电池：
> `ir` 37/37×2、`ll` 36/36×2、前缀快照 `const_prefix.ll` 571,370 B /
> `tagged_prefix.ll` 8,881 B、探针电池 473 探针 × 6 平面 = 2,838 格、
> 0 findings（基线 469 → 510 格，+41 全是本轮新钉在 rust / ir2c /
> interpret 上的响亮 REJECT），PARITY 122 个可比 / 90 一致 / 32 分歧、
> PANICMSG 75 个可比 / 68 同文案 / 7 分歧，均在基线内。**子代理审计线索已逐条
> 复核**（§四对应用 `[x]` 条）：仍开的是 ir2c 与 wasm 的能力缺口、
> 若干错误文案（都响亮）。被导入文件的**裸名**在导入方可读是内联模型的本意
> （`siluc.si` 自己就裸名调用 `fe_compile`），不是 bug。
> CI 以 `gh run list -R askender/silu-nightly --limit 3` 为准。
> 上一段（2026-12-12，夜间第 11 轮）的交接快照：
> 第 11 轮 10 笔（`156b00b..HEAD`，含 `release: v1.26.0`）已推 `nightly main`，
> tag `v1.26.0` 已打（release 工作流 run 48965208318 打包四平台，
> `tools/promote_release.sh` 已发布：
> https://github.com/askender/silu-lang/releases/tag/v1.26.0 ）：A+B（KEEPER：留下
> 答案副本的容器先走值、再绑名）、D（神谕：表达式里的调用也套用被调方
> 摘要）、E（副本经派生值跟随；keeper 自身结构/存储 ≠ 经元素路径；元组
> 目标；新族 tt/el/em/en 主线 185 格陈旧答案 → 0；`test_wave11_answer_call`
> 234 → 418）、D2/D3（神谕同形跟随 + 常量下标；2,137 探针 92 接受全部 =
> CPython，5 格静默洞转响亮拒绝）、C（ir2c 的 view/copy 之判从"返回"出发；
> 混合答案保持 view、异种写入响亮）、小文案修复。平面与电池：`ir` 37/37×2、`ll` 36/36×2、
> 前缀快照 `const_prefix.ll` 568,694 B / `tagged_prefix.ll` 8,881 B、探针电池
> 445×6=2,670 格零发现，32 `parity` / 7 `panicmsg` 基线不变。CI 以
> `gh run list -R askender/silu-nightly --limit 3` 为准。
> 上一轮（2026-12-11，第 7–10 轮，67 笔 `4af99fe..`）的交接快照：
> 已全部推 `nightly main`（67 笔连续提交 `4af99fe..HEAD`；`ir` 37/37×2、
> `ll` 36/36×2、前缀快照 `const_prefix.ll` 567,684 B / `tagged_prefix.ll` 8,881 B、探针电池
> 445×6=2,670 格零发现，32 `parity` / 7 `panicmsg` 基线。GitHub CI：`d39b995`、`9832a35`、
> `5b633ce` 绿（最后一个在单 runner 上跑了 64 分钟）；其间与 `05fd45d` 的红见下面"CI 更正"；
> `b7467d3` 起 fast 层分两片并行，`a5cd43c`、`ee95000`（33 + 25 分钟）、`6d8d964`（36 + 24）、
> `6afcadb`（36 + 36）、`4068280`（31 + 29）两片都绿（单 runner 时 64 分钟），`67f6db9`、`40a4a9c`、`91d5edc`、`fe86f42` 绿；**`2744198`、`9f06237`、`ffa0777` 红**（同一条：
> `tests/test_rust_return_types.py` 5 例——2744198 的规则 ⑥ 拒了 getter 形状，修复与教训见 §四 里它上面两条）；`670eafe`（修复）与 `f935b39`（C 后端）的 CI 均已绿（run 48718518150 等）；后续第 9、10 轮的提交：`986d620`（被调名解析）、`4c65c24`（模块级符号名）、`aa89675`（别名闭包）CI 绿；`c08ad75`（内建实参种类）与 `1a0b7c2`（解箱副本）只红在 `tests/test_wave7_args.py` 的 `dict(5)` 旧钉（CI 带 `-x` 停在那里），`b246665` 修正钉后 **CI 全绿**；更新的结论以
> `gh run list -R askender/silu-nightly --limit 3` 为准）：
> - 第 1–4 波（18 笔，`4af99fe..7aab417`）已全部推 `nightly main` 且 CI 绿。
> - 第 5 波已落地（6 笔，`483100a..e788398`）：①`wave5-typed-slots`（`483100a`）；
>   ②`wave5-comp-scope` + `wave5-rust-oracle` 双实现同提交（`b35534c`，基线 -3、`parity 37→35`）；
>   ③`wave5-wasm-kinds`（`4e1b241`：`tools/wasm_gates.sh` 8/8 绿）；
>   ④`wave5-none-literal`（`52eafdd`：`None` 字面量作动态操作数编译期拒绝、`pyobj_subscript_key`
>   运行期键校验、typed str/list float 键与 str 键 dict 的 None 键编译期拒绝 + Rust 镜像、
>   `add_none`/`iterate_none` 删钉、293 项新测试）；
>   ⑤`wave5-ir2c-kinds`（`e788398`：`selfhost/ir2c.si` 值种类保真/容器与形参动态提升/tuple 边界/
>   `seq_idx_te` 下标校验，基线再 -4 条 `ir2c`，110 项新测试含真 ASan）。
> - 第 6 波已落地（2,360 程序"错误种类操作数矩阵"扫出的 5 个根因）：①`wave6-inst-ops`
>   （`8d037c5`：实例作算术/排序操作数与一元负号编译期拒绝、绝不打印堆地址，568 项新测试）；
>   ②③④ `wave6-pow-unary`（`1ae186f`：`pyobj_pow_check`、`bool **` 走整数路径、
>   `_create_unary_minus` 错误块 panic、两个 bool 的 `& | ^` 答 bool，241 项新测试）；
>   `d39b995` 测试修正：前缀快照比较先归一化主机相关两行（CI 的 fast 作业跑在 Linux runner 上，
>   `1ae186f`/`8d037c5` 的红只来自这一条）；⑤函数值相等（`mk == mk`）——动态名字上的函数值相等
>   判假，归第 7 轮 `wave7-args`。
>
> **第 7 轮已收口（四项全部落地：`ac0dc89` alias-call、`85551f1` boxed-arith、`5b633ce`
> inst-elem、`6d8d964` args；主会话用真 CPython 六平面复核，探针在 `/tmp/wave7_repro/`、
> `/tmp/wave7_inst/`，六平面跑法 `/tmp/wave7_repro/planes.py <仓库根> <scratch> [--only=...] 探针名...`）**：
> ①**typed ↔ dynamic 容器交接静默破坏引用语义——调用边界已落地**（`wave7-alias-call`，§四；
>   `docs/semantics.md §3` 承诺"`b = a` 共享同一对象，函数参数传入的也是引用"）。24 个
>   形状在 pybuild/siluc1 全部静默答错（Rust 神谕对"动态列表 → typed 形参"同错，其余响亮 bail），
>   解释器、ir2c（24/24）、wasm（23/24）都对：动态列表传 `list[int]` 形参后被调方原地改——
>   `ys = [1, 2]; g(ys)` 仍打印 `[1, 2]`（应 `[7, 2]`）；typed 列表/dict 传未注解形参——原地元素写
>   全部丢失。根因：`_box`（`rawlist_to_pylist`）与 `_coerce(OBJ→RAWLIST_I)`（`pylist_to_rawlist`）
>   都是拷贝，`_rawlist_writeback` 只管列表、只看长度、替换调用方槽位。现在改副本的被调方调用后
>   **原地**写回（7 个运行时函数），带出副本或第二次够到调用方对象的编译期拒绝，OWN 实参不受
>   第二次规则约束；57 个复审探针在合并后的树上 pybuild = siluc1：MATCH 41 / NO-RAISE 1 /
>   REJECT 15（12 条是设计内的别名拒绝，其余是既有拒绝），0 DIFF / 0 CRASH。
>   **仍开着（①的余项）**：赋值别名 `a: list[int] = …; b = a` 得到的仍是装箱拷贝（`b[0] = 9` 不
>   影响 `a`；`_add_kind_candidate` 只允许未注解名字推断成 `I64/F64/I1/RAWSTR/RAWLIST_S/JSON`，
>   `list[int]`/dict 一律装箱）——**第 8 轮 `wave8-alias-assign` 在修**；动态 `xs += [9]` 在每个
>   Silu 平面（含参考解释器）都是重绑定（语言既定，不动）；ir2c 的"动态列表 → typed 形参 +
>   append"仍答 `[]`——**第 8 轮 `wave8-ir2c-handoff` 在修**。
>   **神谕的"动态形参/局部量与模块级 typed 容器同名"已由神谕的整函数拒绝堵住**（`ee95000`：只拒
>   把该名字当容器用的函数；原先下标读/写、`get` 都答成模块对象；见 §四 alias-call 条），根治
>   （每个容器派发先问函数自己的动态槽）待做，根治后撤掉拒绝。
> ②**装箱算术失真——已落地**（`85551f1`，§四）：装箱 pow 按 tag 分派、整数对走
>   `int_pow_checked`（与 typed 路径共用 `_emit_int_pow_loop`）；两个 bool 盒的 `& | ^` 答 bool；
>   动态一元负号溢出检查。
> ③**`list[C]` 元素与类记录——已落地**（`5b633ce`，§四）：原先
>   `xl[0] + 1`、`[t + 1 for t in xl]`、`t = xl[0]; t + 1` 打印地址；`xl[0] += 1` 写回坏指针；
>   类记录陈旧 → 两个 typed 平面段错误（`t = xl[0]; t = 7; print(t.x)`、`xl = [8]`、`xl.append(5)`）；
>   `[t.x for t in xl]` 误报 `AttributeError: 'int' object`；`c == 1.5` 被误拒；`xl[0:1][0] < 1`、
>   `xl.pop() < 1` 比地址；解箱进类槽只查 tag 不查类（真 ASan 堆越界读）。现在实例字按 SSA 名
>   登记种类、二元/移位/位/幂/增强/负号按节点拒绝、值进入 `list[C]` 与类槽处检查种类与类、
>   类记录跟随每种绑定形式；Rust 神谕对实例操作数形状一律 bail。
> ④**实参边界的五个静默错答案——已落地**（`wave7-args`，§四首条）：`[1] in d` 答 False（应
>   `TypeError: unhashable type`）；`xs.pop(None)` 弹末元素、`xs.insert(None, 9)` 崩、`d.pop(None)`
>   打印空；`dict(1)` 答 `{}`；`xs[None:2]` 报 TypeError（应开区间端点）、`xs[1.0:2]` 静默当
>   `xs[1:2]`；动态名字上的函数值相等判假（`f = mk; g = f; f == g` 答 False）。None 步长按
>   CPython 即步长 1（简报原先的前提有误）。**余项**见 §四首条的"仍开着"（动态 dict 存 None 键
>   但打印 `{}`；直接名字上的函数值相等编译期拒绝；`pop`/`dict` 的元数文案；`d |= None` 死于信号；
>   神谕 `k: object = {}` 留裸 dict）。
> **CI 更正（2026-12-09）**：`483100a`/`b35534c`/`e788398`/`85551f1` 的 "cancelled" 不是被更新的
>   推送取代，而是 fast 作业撞 45 分钟上限——第 3–7 波给 fast 层加了约 2,300 个双平面测试
>   （2,369 → 6,119），`05fd45d` 把上限调到 75 分钟；`05fd45d` 随后在 Linux 上红在一条主机相关
>   文案（见教训 ⑤），`9832a35` 从根上修。
> **CI 再更正（2026-12-10）**：`5b633ce` 在单 runner 上跑了 64 分钟（6,568 项，绿），离 75 分钟
>   上限只剩 11 分钟，而每个夜间波次再加几百项——fast 层改为**两个 shard 在两台 runner 上并行**
>   （测试文件按名字序交替分给 shard 1/2：`strategy.matrix`，各自 `-x`；lint 只在 shard 1），
>   不再第三次抬上限；`tools/gates.sh` 的 CI 行读整个 run 的结论（两个 shard 都绿才绿）。新测试
>   文件落在哪个 shard 由名字序决定，两个 shard 的耗时是否均衡用
>   `gh run view <id> -R askender/silu-nightly --json jobs` 看，偏了就把最慢的文件对调。
> **其余线索（未分派）**：`1 & 1.5` 由 clang 拒（应转换器编译期拒绝）；动态值负移位数无检查
>   （`o: object = True; o << -1` 两平面分别答 -9223372036854775808 / 0）；`and`/`or` 的结果是函数/实例
>   值时打印 `<unknown object>`；`list[T]` 与 `list[int]` 共用 `rawlist_i64` 解箱器无法区分；
>   wasm：动态 ABI 函数里对 typed 列表 `pop`/`insert` 陷阱、`x: object` 的 `**` 陷阱、`xl[0] + 1`
>   （`list[C]`）答 1049。
> **第 8 轮进行中（2026-12-10 01:20 起派出，各自工作树 `/Users/askender/aix1/silu-wt/wave8-*`，
> 交付前不落地；`tools/wasm_gates.sh` 固定 /tmp 文件名，同一时刻只能一棵树跑。
> 02:50–07:00 四个编码子代理与主会话被"5 小时用量上限"掐断（半成品当时另存为
> `/Users/askender/aix1/silu-wt/*_wip.*`），07:02 全部带"收敛"指令恢复）**：
> ①**已落地：wasm 后端的程序入口**（`wave8-wasm-main`，`4068280`，§四）——原来只有模块级语句执行：
>   `def main(): print(1); return 0` 在 wasm 上输出为空、rc=0（原生与解释器打印 `1`）。规范程序形状在
>   wasm 平面**静默答空**（`wasm/examples/` 全是没有 `main` 的脚本式程序，所以门禁没照到）。
>   入口语义（解释器实测，探针 `/tmp/wave7_alias_rev/wt/w1–w14.si`）：模块级语句按序执行，然后
>   无参调用 `main`，返回值决定退出码（见 ⑤）；`def main(n)` → `Runtime Error: main() missing 1
>   required argument(s): n`、rc=1。主会话复核：25 个"返回值 → 退出码"形状里 wasm 与解释器
>   逐项一致 20 个（含动态 int 的真值），5 个是 bool 拒绝（`wave8-wasm-bool` 落地后 25 个全一致）；w1–w14 一致 11 个，
>   w12（`def main(n)`）是编译期响亮拒绝。
> ②**已落地：ir2c 的动态列表 → typed 形参**（`wave8-ir2c-handoff`，§四）：原来被调方 `append`，调用方仍答 `[]`
>   （探针 `/tmp/wave7_alias_rev/base/b_d2t.si`；`b_d2t_set`、typed→动态、dict、str 列表都对；
>   ir2c 吃前端 IR，独立于转换器的别名分析）。
> ③**已落地：赋值别名**（`wave8-alias-assign`，§四首条）：见第 7 轮 ①的余项；语料 `.ll` 用户代码、
>   电池 276 个程序、92 个示例/基准/自举源逐字节不变。
> ④**已落地：神谕容器派发的根治 + Python 平面同根因三处**（`wave8-oracle-root`，§四首条）：函数体内每处按名字查模块级
>   typed 注册表的派发先问函数自己的槽（`_forget_module_bindings` 的同一条规则），根治后撤
>   `ee95000` 的整函数拒绝（验收探针 `/tmp/wave7_alias_rev/sn1–sn26.si`；神谕与 siluc1 逐字节
>   一致，电池 parity 基线只许缩短）。它顺带查出**Python 平面自己的静默错答案**（主会话已复核）：
>   `_infer_function_signatures` 对函数体内调用点的实参按**模块级**种类解析——调用方的动态形参与
>   模块级 str/float/int 名字同名时，被调方的未注解形参被钉成模块的种类：
>   `def f(x): return len(x)` + `s: str = "ab"` + `def g(s): return f(s)` + `print(g([1, 2]))`：
>   CPython/解释器/神谕/ir2c/wasm 打印 `2`，pybuild/siluc1 运行期 `TypeError: expected str`、rc=1
>   （`v: float = 1.5` 的同形是合法程序被错拒 `object of type 'float' has no len()`）。同一代理修
>   （只动 `_infer_function_signatures` / `_resolve_kind`，避开 alias-assign 的改动面；
>   落地时准许了第三处 `typed_call.py` 的调用派发）。
> ⑤**已落地：程序入口的退出码 + 两个与函数符号相撞的模块级名字**（`wave8-exit-code`，§四首条）：typed 三平面上未注解 / `-> object`
>   的 main 返回**装箱值**（未注解函数调用、`len()`、模块全局、`x + 1`）与 `-> bool` 返回 True
>   一律退出 0——解释器与 ir2c 给真值（`return fib(7)` → 13；`return True` → 1）。根因：入口发射
>   只认 i32/i64（`silu/silu_ir_to_llvm.py` 的 `convert` 末尾、神谕 `walk_module`），其余 `ret i32 0`。
>   探针 `/tmp/wave8_main_repro/shapes/s1–s25.si`。顺带：`def main(n)` 在 pybuild 上是内部异常文本
>   `list index out of range`；模块变量叫 `main` 而没有 def 时合法程序被拒 `Error building: main`。
>   wasm 后端"main 返回 bool"的拒绝已撤（`wave8-wasm-bool`：bool 是退出码 1 / 0，入口探针 9 → 14）。
> ⑥**语法构造族矩阵差分扫描已出报告**（`wave8-sweep`，只读）：17 族 1,740 个程序 + 两轮跟进
>   530 个，interpret / pybuild / siluc / siluc1 / ir2c 对拍真 CPython，**36 条经单独重跑复核的
>   发现**（4 个崩溃根因、9 条与 `docs/python_differences.md` 现有文字相反、2 条参考解释器自己的
>   错答案），复现 `/tmp/wave8_sweep/repro/`、报告 `/tmp/wave8_sweep/REPORT.md`。已落地五条，见 §四
>   前五条（动态值上的空串谓词；解释器的星号序列模式；模块级 `raise` 之后的语句；打印容器里的
>   字符串按 repr 输出；循环里覆盖 dict 的值），R2（被导入模块的 `__name__`）写成文档化的既定边界；其余按根因排队，等在飞的四个代理交付后再派（同文件冲突）：
>   **崩溃**：C1 函数名被赋值重绑定后调用（siluc/siluc1 SIGBUS；已落地，点名拒绝）、C2 用户函数叫 `sum`（三个 .ll
>   平面段错误：调用点按内建名分派）、C3 内建 `sum` 重绑定后调用、C4 模块变量叫 `main`（SIGBUS；
>   已并入 ⑤）；**静默错答案**：S1 `print(list[str])` 不转义（已落地）、S2 模块级条件函数定义"最后一个 def
>   胜出"、S3 记录类 list/dict 字段读写都是拷贝（已落地：别名或点名拒绝）、S5/S6 内建名重绑定/用户函数与内建同名、S8 None
>   键打印不出、S9 `(1, 2).append(3)` 生效、S10 `find` 空针越界、S11 `"".isalpha()` 为真、S12 bytes
>   字面量当 str、S13 int 键与 float 键不等价、S14 先用后定义被接受、S15 `chr(0xD800)`、S16 set
>   并交差；**坏码**：B1 模块级 `raise` 之后还有语句（非法 IR）、ir2c 的 B2 类名撞 C 标识符、B3
>   同名函数定义两次；**ir2c**：I1 非 BMP 码点、I2 整数溢出回绕、I3 `chr`/`ord` 不校验、I4 列表
>   装箱是拷贝、I5 `r = xs.append(2)` 丢调用、I6 `abs(-0.0)`、I7 dict 循环无看门狗、I8
>   `SystemExit(str)` 退出码是垃圾值；**参考平面**：R1 解释器星号序列模式永不匹配、R2 被导入
>   模块的 `__name__` 是 `__main__`；**待用户裁决**：`main()` 入口约定（显式 `main()` 跑两遍、返回值即退出码）——2026-12-10 起
>   写进了 `docs/python_differences.md` §5，约定本身是否要改仍由用户裁决。
> **操作数矩阵已基本清空**（主树 `8d037c5`：动态 2,360 / typed 2,783 程序，`/tmp/wave7_repro/
> kind_matrix2.py`、`typed_matrix.py`，`KM_PLANES=interp,pybuild`）：除 None 操作数外的剩余项
> 全部归入上面的 ④ 与"其余线索"。
> **运行期才出现的 None 的空指针入口检查——2026-12-24 已落地**（此前"保留给用户裁决、不动"）：
>   `list(None)`/`sum(None)`、`[x for x in None]`、`a, b = None`、算术、有序比较、下标、`in`、
>   调用、`for` 都是 CPython 文案的 TypeError（`**` 与一元 `-` 的操作数此前已随标签校验变为 TypeError，
>   `pop`/`insert` 的下标按"实参种类检查"归 ④，见 §四）。
>
> **主会话审计结论（2026-12-09，脚本在 `/tmp/main_sweep/`：`sweep.py` 目标名碰撞 1,170 程序、
> `order_sweep.py` 求值顺序约 150 形状×5 平面、`probe2-5.py` 定点复现）**：`siluc1` 对电池
> 276 个被接受探针的输出 0 非法 IR；17 个可编译 `selfhost/*.si` 经 `siluc1` 0 非入口
>    `alloca`（`LOOP_SLOT_NAMES` 与语料级 `alloca` 门禁均为活的覆盖检查，无死代码）；电池基线
>    ir2c 114 格全为响亮拒绝（0 CRASH/BADCODE）；求值顺序扫描在 typed 平面除已文档化的
>    `print` 逐参数输出与 panic 文案格式外无新分歧（第 4 波根因闭合）。
> **教训**：①自写探针的 CPython 参照遇记录类必须用显式 `__init__` 或解释器
>    （`c = C(1, "a")` 让 CPython 立刻 `TypeError`，整批参照作废）；②手工探针脚本不会按
>    mtime 重建 `silu-conv`——`git merge --ff-only` 之后主树二进制是旧的，先 `cargo build`
>    再测 Rust 平面；③**逐字节比较前缀快照的测试必须先归一化 `target triple` /
>    `target datalayout` 两行**——快照在 arm64 mac 上提取，CI 的 fast 作业跑在 Linux runner 上
>    （`tests/test_wave6_pow_unary.py::_host_independent`，同 `diff_harness._canonical_ll`）；
>    ④**运行时 mixin 里的发射器可能有第二个调用者**——opt-in 动态后端 `SiluToLLVMConverter`
>    没有 typed mixin，`_create_unary_minus` 里不能调 `_panic_if`/`_overflow_checked`；
>    ⑤**CPython 里由 errno 组成的文案是宿主 C 库的 `strerror`**（`OverflowError: (34, …)`：
>    macOS "Result too large"、glibc "Numerical result out of range"）——运行时要调
>    `strerror(34)` 组文案，不能把某台机器的写法写死，更不能在测试里要求与"本机 CPython"
>    逐字相同却在别的主机跑（`9832a35`）；
>    ⑥**CI 的 "cancelled" 先看时长**：恰好卡在 `timeout-minutes` 上的是超时，不是被新推送取代。
>
> **待观察（不改，属语言既定语义但文档未写明）**：注解 `float` 槽存入 int 会被转成 float
> （`q: float = 1.5; q = 9` 四个编译平面均打印 `9.0`，解释器 `9`）——与
> `docs/class_design.md` 的字段强转规则一致，`docs/python_differences.md` 未列。
> ④ **其余低优/既定边界**：
>   - **Rust 神谕**：定值检查只拒绝不镜像；缺 `chained_compare` / `method base type` 等响亮 bail。
>   - **ir2c**：dict 解包、typed dict 传无注解形参、`-> tuple` 返回值、自编源码仍响亮拒绝
>     （切片、推导式、tuple 赋值、链式赋值、`del` 是 2026-12-12/13 第 12–13 轮补上的）。
>   - **wasm**：局部量同时持有 float 与另一类型（WAT 类型不匹配，响亮）；能力组 11 仍响亮；
>     条件表达式与两参 `min`/`max` 在实例化时 trap。
>   - **.ll 平面**：`list.index` 未命中固定串 `list.index(x): x not in list`（电池 panicmsg 3 条基线）。
>   - **frontends2 宽松项**：嵌套 import 别名/模块级同名冲突/符号执行器比较链求值。
>   - **用户裁决**：set 打印/迭代序；版本重钉与 tag（未满足 `CronPauseSelf` 条件）。None 作动态
>     操作数的空指针入口检查原在此列，2026-12-24 落地。
>   - **其它**：AST 解释器跑转换器深嵌套递归超限；Silu `def`/`class` 静态提升差异。
>
> **v1.25.0 已重钉（2026-11-26）**：语义轮——容器边迭代边改、
> 推导式作用域、dss 借用语义、ll 门禁 verifier；同日续**内存安全轮**
> （§3.37：码点偏移越界读、`s = s + s` 用后释放、`str.find` 字节
> 偏移、自举转换器对 i64 槽实例属性赋值必崩、真 ASan 门禁）。前缀
> 422,537B。版本四件套（__init__/setup.py/AGENTS 钉行/本行）；**tag
> 未打**（发布动作留给用户）。
>
> **换客户端第一站 = §3.37（2026-11-26 续）**：内存安全轮，全门禁绿
> （ir 33/33、ll 32/32×2 含 verifier、语义门禁 231、ASan 门禁 124 +
> 编译器 ASan 门禁 34）。
> §3.36 的"70 探针 ASan 零报告"**作废**（当时没有插桩，见 §3.37）。
> §四 顶部：`upper/lower` 的 Unicode 边界裁决、rs 字母表缺口、ir2c
> str 所有权、一参 get 未命中语义裁决，其余仍用户门控。

## 一、已提交状态

**HEAD = `bced6d9`（v1.18.1，tag 已推 nightly）**，内容：
- cp-offset 双层缓存（rawstr 结构指针键 + pystr 数据指针键）
- 动态层 str 码点语义（len/下标/切片 CPython 对齐）
- 分号拒绝化（三前端对齐）+ 4 测试
- 孪生渲染器 _rstrip/_escape_latin1 线性化（m8 355s 回归修复）
- 前缀重钉×2、CHANGELOG/pyproject/README/PROGRESS/AGENTS 版本四件套
- 提交时门禁：ll 19/19、conv/pyll 19/19、ir 20/20、pytest 1359 通过/2 跳过

## 二、本轮内容（utf8 语料钉板 + 孪生热点扫尾，**已整体提交**）

**⚠️ 事后重大发现（2026-11-11，WASM L1 工作中暴露）**：utf8 轮的
ll 门禁绿是**陈旧 siluc1 二进制**给出的假绿——`llvmlite.si` 的
utf8_byte_len 虽在提交前改好，但 siluc1 二进制在门禁之后才被
重建（flake 实验强制 touch），重建后 bytes-分支在 typed 平面误触发
（bytes 与 str 同为 rawstr 表示，isinstance 恒真 → len() 按 1.18
语义返回码点数 26 → 字符串常量 [27 x i8] 装 36 字节内容）。
**修复**：双孪生 utf8_byte_len 去掉 tuple-isinstance 分支，改为逐元素
`isinstance(ch, str)`（单类型检查两平面语义一致；dynamic 的 bytes
迭代出 int 直接计 1 字节）。附带发现并修复：rust oracle 的
`saved: dict = self.env`（引用绑定）被降级为 rawdict_new 复制——
新增 dict ann_assign 非字面量 RHS 的引用绑定路径（silu-conv.rs）；
bail 消息现带类型与参数序号。

主题：**非 ASCII 语料钉板 + 孪生热点扫尾**。改动清单：

| 文件 | 内容 | 状态 |
|---|---|---|
| `selfhost/utf8_probe.si`（新） | 非 ASCII 语义探针，双平面字节一致，已入 CORPUS_IR | ✅ |
| `reference/diff_harness.py` | corpus += utf8_probe（ir 21/21、ll 20/20×2 实测绿） | ✅ |
| `reference/rust/src/bin/silu-conv.rs` | ① 15 处 chars().count()→.len()（字节数组定尺寸按字节）② typed str 步进切片臂（原先**静默丢步进参数=输出错误字节**，违反铁律）③ len(切片表达式) 非 name 兜底 | ✅ 门禁绿 |
| `silu/llvmlite_text.py` + `selfhost/llvmlite.si` | 新增 utf8_byte_len（含 bytes/bytearray 快分支，与 utf8_len 对齐）；_escape_str/_escape_bytes 改 append+join | ✅ |
| `tools/flatten_codegen.py` | 改写表 3 行：len(…encode)→utf8_byte_len；string_bytes ArrayType 同 | ⚠️ 见三 |
| `tools/siluc_main.c` | rt.o↔rt.ll mtime 配对校验；rt.clang 身份戳（conda LLVM21 vs Apple ld17 LTO 位码不兼容）；run_quiet 失败输出 stderr | ✅ 实测修复链接失败 |
| `tests/test_selfhost_m4.py`（另行提交 bdd39fc） | Linux gates 链接 benchmark 生成 C 补 `-lm`（schedule 层首跑暴露的潜伏缺陷，nbody 的 pow）；Linux gates dispatch 全绿验证 | ✅ |
| `.gitignore`（另行提交） | 加 `.zcode/`（代理会话目录）与 `test.txt`（scratch，内容仅 "test"） | ✅ |
| `tests/test_utf8_runtime.py`（新） | 动态码点九项对 CPython / free-reuse 陷阱 / 50K 线性走查 | ✅ 3/3 |
| `silu/cli.py` | SILU_TB=1 可选 traceback（调试钩子，可保留） | ✅ |
| `AGENTS.md` / `reference/PROGRESS.md` | 本轮记录 | ✅ |

**门禁现状（未提交态）**：ll conv rustconv **20/20** ✅；ll conv pyll **20/20** ✅；
ir fe rustfe **21/21** ✅；性能 m8 0.47s ✅；
pytest **1 failed**（见下）, 1360 passed, 3 skipped。

## 三、已解决：解释器 parity 真回归（本轮修复）

`tests/test_llvmlite_text.py::test_si_converter_interpreter_parity`
曾**真失败**（standalone 可复现，此前两次被误判为竞态）：
`silu interpret <临时目录的 flat+孪生+wrapper>`，喂 jsonparse.si 的 IR JSON，
报 `Runtime Error: ord() expected string of length 1, but int found`。

**✅ 已修复（2026-11-10）**：头号嫌疑坐实——双孪生 `utf8_byte_len`
缺 bytes/bytearray 快分支（`utf8_len` 有）；改写表把 `bytearray(b'…')`
重写成裸 bytes 后，`ArrayType(…, utf8_byte_len(string_bytes))` 以 bytes
调用 → 迭代 bytes 得 int → `ord(int)` 崩。修法：双孪生各补
`if isinstance(s,(bytes,bytearray)): return len(s)`。
验证：定向 28 全绿 → ll conv rustconv 20/20 → ir fe rustfe 21/21 →
全量 pytest 绿 → 整体提交。

**调查现场（历史记录）**：
- 直接 `interpret selfhost/silu_conv_main.si < benchmarks/jsonparse.si`（喂**源码**）**正常出 .ll** —— 孪生/flat 大体没坏；
- 该测试每次现场重新生成 flat（flatten --si）并拷贝当前 llvmlite.si；
- v1.18.1 时此测试绿；本轮改动后开始红。本轮涉解释器平面的改动只有
  改写表 3 行 + 孪生 utf8_byte_len/_escape_* 重写。

**验证次序**（已照此执行完毕）：
1. `$PY312 -m pytest tests/test_llvmlite_text.py -q`（28 全绿）
2. `$PY312 reference/diff_harness.py ll conv rustconv`（20/20）
3. `$PY312 -m pytest tests/ -q` 全量
4. 全绿后**整体提交**（含 utf8_probe/驱动器/测试/文档），消息主题
   "utf8 corpus probe + byte-domain fixes + driver cache hardening"

## 三点五、WASM L2 子集 3 已完成（2026-11-11 第二轮）

**结果**：list[int] 轻量原生运行时（内存式 (ptr,len,cap) 数组 + bump
分配器，不走 pyobj）端到端对拍 CPython 4/4（lists.si 含 append/下标/
len/for-in/while 构建/print(list) 渲染）。上一轮的段错误是**多轮补丁
叠加的文件损伤**——本轮干净重放全部变更，一次通过。

**最小复现（两行即崩，typed 编译的 backend 二进制 SIGSEGV）**：
    acc: float = 0.0
    acc = acc + 1.0
（无 print、无函数也崩；fb = ann+print 不崩 ⇒ 崩点在"普通 assign +
float RHS"路径：set_type 更新 / get_type 扫描 / to_f / decls 四者之一）

**已完成的实现（本轮回退了，设计仍有效，重做时按此恢复）**：
- RUNTIME 增 $alloc（bump+memory.grow）、$li_new/$li_append（倍增扩容
  +memory.copy）/$li_get/$li_set（越界 unreachable）/$li_len/$print_li
- collect_locals 三参化（names+types），for 目标收集
- ann_type：["name","float"]→"f"、["subscript",list,*]→"li"
- emit：list 字面量→$li_new、subscript→$li_get、attribute append→
  $li_append、assign 下标目标→$li_set、for 解糖（fresh idx + $li_len/
  $li_get）、print 按 li/f/i 分派
- 函数参数/返回类型取 IR 节点 4/5 位注解；f64 const 发射原始十进制文本
**已修的坑（重做时注意）**：Gen 的 names/tnames ctor 传同一 list 会
alias（fresh 双 append 失配）→ tnames 必须独立拷贝；assign 目标是裸
字符串而 aug 是包装形；collect 不得递归进值表达式；循环体内注解声明
曾伴段错误（未定论）；wabt 1.0.42 memory64 默认开（--enable-memory64
已不存在）；wabt.js API 是 parseWat + _wabt_set_memory64_enabled(1)。
**调试法**：注释 assign 分支的子步骤 + 退出码二分（段错误吞输出）；
动态平面可跑通后再对 typed 二进制。
**本轮新增教训**：⓮ **git checkout <commit> -- <file> 会静默清掉
未提交的同文件工作**——多轮补丁前先提交或先存档（本会话丢过一次
4b 实现，靠 /tmp 的 exp 副本救回）；⓯ **多个补丁脚本链式 replace
时用错变量（src vs text）会静默只应用最后一个**——补丁脚本本身也
要自查；⓮⓯ 合并教训：**同一文件累积 5+ 轮补丁后应整体重写**（本
轮 backend 重写后门禁立即全绿）。
①生成 WAT 后必须**程序化校验括号平衡**（手写
print_li 尾部多一个括号把 module 提前关闭，报错误导性的 undefined
function）；②多轮区域替换会吞分支（emit_stmt 的 for 分支被后续补丁
抹掉）——改完必须 grep 验证分支存在；③attribute 调用的方法名在 IR
节点 index 2（obj 在 1）；④ir_interp 是 int-only——float/list/str
示例须加进 test_run 的 INTERP_SKIP；⑤**bump 分配器堆起点必须等于
数据段终值**——$heap 硬编码 1024 与 intern 数据段重叠，alloc 踩烂
字面量（str_eq 恒假）；⑥FE 的 json_dumps 对非 ASCII 发 \uXXXX——
自写 JSON 解析器必须处理 \u 转义（ir_interp 原版有，重写时丢过）；
⑦**UTF-8 码点字节长的判断是 (b & 0xC0) != 0x80——三字节 lead 0xE6
& 0xC0 = 0xC0 ≠ 0x80**（曾把 lead 误判成续字节导致切片差 1 字节）；
⑧WAT 前向函数引用在 wat2wasm 完全合法（曾误判为前向引用错误而
浪费多轮）；⑨**带副作用的表达式（alloc/状态变更）绝不能在发射中
求值两次**——print(str) 的 slice 双次调用是本轮最后真凶，单次求值
存 local 是唯一正确模式（对一切"分配型"发射成立）。

## 三点六、WASM L2 子集 4b（str 索引/切片）——已完成并入主线

实现已全部进入 selfhost/wasm_backend.si 并被门禁守护（L2 6/6 含切片
与 upper/lower）；上一轮的独立存档文件已删除（git 847b533 保留快照）。
**验收口径备注**：wasm 平面对不支持构造采用"求值 0（documented gap）"
而非"bail 报错"——与 wasm_plan.md 旧验收条款的字面冲突已在该文件中
显式记录为接受的差异；如需铁律级 bail，须为每个 emit 分支补 escape
通道（待做清单见 docs/wasm_plan.md）。

**本轮已验证的修复（在 wip 里）**：①下标赋值守卫必须先查 kind 再
tag（裸名字 JValue 的 arr=None——`tag(裸名)` 就是此前"float assign
段错误"的真根，动态/typed 两平面同崩）；②切片循环 nxt 必须在 idx
更新**前**计算（否则双重步进，"bb"/"aa" 错位）；③slice 默认值跳过
负数调整（step<0 的 b 默认 -1 被负数调整 +clen → 循环立即空转）。

**✅ 子集 4b 完成（2026-11-12 第四轮）**：str 索引/切片端到端对拍
CPython 5/5（strings.si 含 [::-1]、负索引、多码点切片、中文）。
**最后真凶**：print(str) 的**双重 slice4 发射**（write 的 ptr 与
blen 各调一次 slice4）——两次调用各自 alloc 缓冲，write 读 #1 而
blen 扫 #2——修复：单次求值（slice 结果存 fresh local，write 读
local 两次）。此前三轮的修复全部有效（heap-after-data、defaults
skip-neg-adjust、b-clamp step-guard、nxt 先于 idx、advance 守卫、
guard 的 kind 先行）。**调试法沉淀**：export harness（slice4/clen
导出 + Node 直调 + memory dump）+ copy 循环插桩（idx/off/n/w 打印）
+ 最小化用例（单 print 的 2 行程序）。

## 三点七、WASM L2 子集 5 已完成（2026-11-12）：dict[str,int]

轻量插入序运行时（线性扫描表：$ds_new/set/get/has/len/key——str 键
$str_eq 比较，值 i64；set 未命中时整体拷贝扩容）——对拍 examples/
dicts.si（set/get/len/for-in 键迭代/in 成员/重复赋值更新）全部与
CPython 一致。**同轮修复**：①list 的元素存储 FE 节点是
subscript_assign（非 assign+下标目标）——此前 list[i]=v 静默丢弃，
现按基类型分派 li_set/ds_set；②dict 的标注 arr[1] 是嵌套数组
（["name","dict"]），ann_type 须按 tag+名字判断（arr[1].s 永远是
空串）；③for-in 的循环变量与索引临时不得共用同一 local（键是指针，
+1 后变垃圾指针提前退出）。print(dict) 渲染（{'k': v}）、str.upper/lower（ASCII 域字节变换）
与表达式级方法分派已入运行时并进正式门禁——切片版 strings.si 已
毕业（6/6，含 upper/lower 与 dict 渲染验证）。dict 哈希加速、dict
值类型扩展（float/str 值）待做。

## 三点八、代理代码审查修复轮（2026-11-13）：shim 符号群 bug

四个审查代理（backend/host-shim/build-tests/架构）发现的问题处置：
架构轮 6 个 P1 已全部修复并提交（9e7ca2d）。host/shim 轮 3 个 P1 本轮修复：
①**cStrtod 符号系统性丢失**（4 处）——`bytes[j]===45` 在 j 越过符号位后
永远为假：-inf/-Infinity/-nan 全变正、负 hex 丢号；现统一用前置 `neg`
记录。②**hex p 指数双重取负**（"0x1p-3"→8.0）——parseInt 已含符号，删掉
手动翻转。③**hexFloat 尾数低位置放**——fraction 域必须顶端对齐
（mant <<= 52-(bl-1)）；"0x10" 等整数恰好剩余位为 0，旧门禁全绿是巧合。
④**cReprDouble 小值区间错一个量级**——JS 对 [1e-6,1e-4) 给定点形式
"0.000xyz"，旧代码 decpt=idx 从不看前导零：指数阈值永不触发且重构分支
输出错位数；改用**调整指数 decpt-1-lz**（lz=mant 前导零）判阈值，mkExp
同步剥前导零。15 值直接对拍 CPython repr 全绿。
**门禁加固**：test_shim_ref.c 补 10 条符号用例（±inf/±nan/±hex/p 负指数
），门禁 148→158。廉价 P2：calloc 乘法溢出检查、free 双重释放 shim_die。
四门禁：compile 20/20、run 2/2、backend 6/6+web 冒烟、shim 158/158。

**遗留（下轮候选）**：P2 %e/%g 半偶平局（JS toExponential 半上 vs C
半偶，"2.5" 的 %.0e 触发；修法=指数路径走 fixedExact 式精确展开，中等
复杂度）；P2 strtol 溢出回绕 + \v\f 空白缺失；P3 若干（agent 报告在案）。

## 三点九、backend 审查代理两轮修复（2026-11-13 深夜）：分派层补全

**dict 值类型扩展（2026-11-14）：dict[str, float] / dict[str, str]**：
值槽统一 i64——float 走 f64.reinterpret_i64 位打包、str 走指针；类型标
记 ds/dsf/dss 由 ann_type 从 ["subscript",["name","dict"],["tuple",
[[K],[V]]]] 解析（V 是 ["name","x"] 节点，**取值要三跳 elem**：tuple→
kv 数组→val_t→名字字符串——两次写成一跳/两跳被 get_type 兜回 "ds"
静默错误，靠 print 分派与 reinterpret 缺失的 wat2wasm 类型错暴露）。
emit 分派面：subscript 读/写、print（$print_dsf 经 fmt_double repr、
$print_dss 带引号）、len、for 键迭代、aug（dsf/dss 响亮拒绝）；assign
传播守卫防空 dict 字面量 "ds" 把已声明 dsf/dss 降级。门禁示例
dicts_f.si 对拍 CPython 绿（渲染 {'mon': 21.5} 插入序 + repr float）。

**dict 哈希加速（2026-11-14）**：线性扫描 + 整表 realloc（O(n) 插入）
→ djb2 哈希索引 + 开放寻址线性探测（O(1) 查找）。结构：header
(count, data, hmask, htab) 32B——entry 数组追加式**保持插入序**（迭代
/渲染/for 键序全部不变，CPython 语义 ✓），htab 槽存 entry idx+1（0=空），
满载即 grow（cap 8→16→32，逐键重哈希）。**死循环教训**：ds_set 首版
"先 find 后 grow"——第 9 键时表满无空槽，find 的线性探测永转（N 键
二分 7/8 绿、9 卡死定位）；修复 = 先 grow 再 find（load factor < 1
恒有空槽）。扩容压力示例 dsbig.si（12 键 + 更新 + 插入序渲染）对拍
CPython 绿。**构建工具链首笔真实 SIGSEGV 观测**：build.py web 一次
silu_conv SIGSEGV（backend.ll 编译期），重跑未复现——TODO #2 竞态面
从"无复现证据"升级为"偶发已观测"，仍待更宽窗口（CI 慢机）再实施
flock 修复。

**P2 边角批（2026-11-14）：bool repr + 负下标**。比较/and/or/not/bool
常量携带类型标记 "b"（expr_type 六臂 + 短路臂 + const BOOL + ann_type
bool→"b"，assign 传播加 "b"）——print 走 $print_bool（True/False repr，
scratch 90-98；**笔误把 l/s 写到 98/99 而非 96/97 → "Fa\0\0l"**，
write 5 字节含两个 NUL 抓获）；bool 参与 i64 算术与 CPython 恰好一致
（True+1=2）无需特判；str(bool) 响亮 gap。$li_get/$li_set 补负下标调整
（$str_get 原有）。门禁示例 edge.si 对拍 CPython 绿。

**门禁扩容 6→9→10→11**：新增 examples/bool_ops.si（and/or/not 短路、break/
continue、嵌套 while True、复合 while 条件）、float_ops.si（浮点比较
六臂、f64.pow 宿主导入、浮点 floordiv/floormod、str(float)）、
aug_sub.si（list/dict 下标读改写 + 渲染）。

**ir_interp 补全（2026-11-14，解除 bool_ops SKIP）**：truthy/eval_int
补 and/or/not（条件域短路真值；int 域 0/1），exec_stmt 补 break/continue
（信号 2/3，while 循环处理传播）。三平面 run 门禁 2/2→**3/3**
（bool_ops 毕业）。注意：改 ir_interp.si 后 /tmp/ir_interp_native 是
existsSync 缓存——必须删除强制重建（陈旧二进制假绿教训②又验一次）；
wasm 侧 interp.wasm 同步 build.py interp。aug_sub 永久 SKIP（ir_interp
int-only 无容器，容器平面归 backend 门禁）。

**P0×3（均实证后修复）**：①and/or/not 无分派静默 0 → 短路真值发射
（fresh temp + if 链，操作数各求值一次）；②break/continue 被静默丢弃
（while True 死循环）→ Gen 加 loop_exit/loop_top 标签栈（循环嵌套唯一
标签 $weN/$wtN 等由 tmp 计数生成，不占 local）；③未注解 str/list/dict
assign 丢类型（str 相加=指针相加）→ assign 传播 f/s/li/ds 四类。

**P1 修复**：$str_from_int 负号堆下溢（缓冲 22、q 起 p+20、NUL p+21
——19 位负数曾覆盖相邻对象尾字节）；print(dict) 冒号后补空格（CPython
{'k': v}）；浮点比较六臂 f64.lt 等（此前 i64.lt_s 编译失败）；for-dict
循环变量 set_type "s"（曾打印指针值）；return 按 rtype 走 to_f/to_s；
Json.string 补 \r\b\f；Json.number 双重负号（start 移到负号消费后）；
collect_locals 平行表失同步（assign 重复赋值 types 多 append → ann 类
型左移错挂，ann_assign 对已存在名字就地更新）；整型 /= 响亮 unreachable
（CPython 会变 float，子集不支持）；floordiv/floormod 操作数单次求值
（曾 2-4 次重复发射——print(str) slice 事故同型残留）+ 浮点臂
（f64.floor(f64.div)；% = a - floor(a/b)*b，fresh 临时须 set_type "f"）。

**响亮化（铁律）**：非空 list/dict 字面量 unreachable（元素曾静默丢弃
——注意空字面量 IR 是 ["list", []]，判空用 elem(node,1).arr）；str(float)
走 fmt_double scratch（单操作数限制已注释）；float(str)/str*int /
step=0 切片 unreachable；memory.grow -1 检查（memory64 返回 i64！）。

**连带修复**：宿主 fmt_double 补 NUL 终止（print_f64 用显式长度无碍，
但 str(float) 的 $str_blen 扫 NUL 读到历史残留 → "7.55.0"）。
main() 尾部死代码删除；头部 gap 清单全面刷新。

**语言级 bug 调查结论（2026-11-14）：误报**。代理复现 na.si 的输出
"l","","l" 经逐层分析语义正确（r2 = stmt4.arr[1].arr[1] = nm，
nm.s 本来就是 ""）；四平面探针（嵌套同函数调用 inc(inc(inc(0)))、
twice、带深度 4）在 CPython/参考解释器/原生编译/wasm 后端全部一致
（3,12,4,9）。**真缺陷是 aug_assign 不支持下标目标**（l[0] += 1 的
目标提取得空串 → 空 local 标识符编译失败）——已实现：subscript 目标
读改写（li_set/ds_set + 复合运算，容器/索引/值各求值一次进 fresh
local，+= -= *= 支持、其余 unreachable）；collect_locals 对下标目标
不再收集空名 local。门禁示例 aug_sub.si 对拍 CPython 绿（list/dict
渲染一并覆盖）。附带记录：ir_interp 平面缺 break/and 分派
（bool_ops/aug_sub 已入 INTERP_SKIP，补全待做）。

## 三点十、构建竞态 flock 修复（2026-11-14，TODO #2 落地）

**触发**：dict 哈希轮的 build.py web 首笔真实 silu_conv SIGSEGV（重跑
未复现）——从"无复现证据不动"升级为"偶发已观测"。修复设计早已备好，
本轮实施：①**可重入 flock**（.silu_build.lock，REPO 内，深度计数支持
ensure_siluc→ensure_converter 嵌套；锁内双检 mtime——排队进程解锁后
跳过已完成重建）；②**原子落位**：silu build 产物、typed_codegen_flat.si
再生、clang 驱动、save_ll 全部走 write-to-temp + os.replace（读方永不
撕读）。**并发压测**：4 fork 进程强制 touch 源后并发 ensure 全部三
工具——仅一次 flat 再生/一次 conv 重建/一次 siluc1 重建（锁生效证据：
输出无重复 building），全部 ok 无撕读。**回归**：ll 20/20、ir 21/21、
test_llvmlite_text 28/28（历史竞态受害者簇）、全量 pytest 绿。
.gitignore 加 .silu_build.lock。

## 三点十一、wasm 后端进语料（2026-11-14）：全局变量 + int 键 dict

**语料探测**（benchmarks 15 文件：fe → wasm_backend → wat2wasm → 执行
→ 对拍 CPython）：此前 7 个 RUN / 8 个失败；本轮实现两个大缺口后
**8 个 PASS**（arith/fib/float/list/mandelbrot/string/trees/dict——
全部输出逐字节一致），剩 6 个 WAT-ERR（每文件一个具体缺口，见下）+
fannkuch 1 个执行 TRAP。

**缺口 1：模块级全局变量**（nbody/spectral 等的 NO-EMIT 根因）：顶层
assign/ann_assign → wasm global（global.get/set；f → mut f64）。实现：
pass 0 收集 GNAMES/GTYPES（ann_type 定型；裸 assign 用 top_type 从首
初始化器推断）；函数 Gen 与 main Gen 都注入全局类型（**漏 main 注入
曾让方法分派 recv 变 "i" → (call $) 空名**）；局部/参数名判定用
g.names + **新 Gen 字段 g.pars**（参数名不进 names——曾把
digits_sum(n) 的参数 n 误判全局 → 读走 global → 返回值错成 1）。
**语义对齐**：函数内 aug 全局在 native 平面是响亮拒绝——wasm 的
全局 aug 臂用 **CTX[0] list 变异标记**限定 $silu_main 顶层。首版用
模块级 bool flag（MAIN_GEN = True）**静默失效**——本程序由 Silu 写
成，函数内 assign 全局 = 局部遮蔽（正是它自己发射的语义），flag 永远
False → 顶层 aug 全走局部 → 8 示例回归 undefined local。**教训：
backend 的全局状态要用 list 变异（引用语义），bool flag 会被自己的
作用域规则吃掉**。函数读全局 ✓（CPython 对拍 globals.si 绿）。
**WAT 坑**：global 声明必须带初始化器且 mut 类型与初值是两个并列子项
——`(mut i64 (i64.const 0))` 会被 wat2wasm 拒。

**缺口 2：int 键 dict**（dict.si 的 DIFF 根因）：键 i64 值直接比较
（乘法混淆 hash），结构体复用 $ds_new 布局；$dsi_find/set/get/has/
print_dsi + **$dsi_grow**（**grow 必须按键类型重哈希——首版共享
$ds_grow 用 str 版 djb2 扫 int 键指针 → 错位 → len 895 vs 500**）。
类型标记 dsif/dsis（int 键 float/str 值）已进 ann_type/分派面、
render 响亮 gap。examples/globals.si 新增（13 输出对拍 CPython）。

**剩余 7 项处置完毕（2026-11-14 深夜），语料 11/15 实质 PASS**：
①fannkuch：`[0] * n` **list×int 重复**（$li_repeat + expr_type "*" li
臂）+ **非空 list 字面量**从响亮 trap 改为 build-via-append（单次求值，
float 元素位打包）；②nbody/spectral：**list[float]**（"lf" 标记，
li_get/li_set 位打包、for 元素 "f"、print_lf、append reinterpret）+
nbody 顶层裸 assign 全局的 top_type **缺 const 臂**（["const",...] 外
层是 ARR，kind 检查全 miss → 兜 "i"）；③spectral 的 lf 下标赋值走
ds_set——**lf 被误并进 dict 值臂**（setter 默认 ds_set）——最小复现
mini1（v[1]=9.5 后读变 1.0）定位，lf 单独 li_set 臂；④aug 下标/全局臂
的 rhs **双次求值重构**（副作用安全，float 臂 fresh 标 f）；⑤
wordcount/knucleotide：**dict.get(k[,default])**（$ds_get_or/
$dsi_get_or 单次求值）+ **input() 内建**（getchar 行读，4096 上限）+
未知 callee 响亮化——两程序仍 TIMEOUT（**stdin 数据程序**，探针空
stdin 假死，接入 diff_harness 的 stdin 机制后对拍）；⑥jsonparse ×2：
pyobj 类构造响亮 unreachable（子集外 ✓）。

**语料账（最终）**：**13/15 语义正确**——wordcount@300000 修复后
逐字节一致（total 300000 ✓）；knucleotide@n=3000 对拍一致（31ms），
**n=200000 是 O(n²) str 构建**（`dna = dna + "A"` 循环——CPython 有
refcount 原地优化而 wasm 每次全拷；语义正确，待 strbuf/rope 缓解，
已知性能项非 bug）；jsonparse ×2 = pyobj 类子集外（响亮）。

**find 满表剪断的假命中 bug（wordcount 误计 4 的根因）**：ds_set 修了
grow-first 但**纯查询路径（get/get_or/has）遇满表**仍死循环——tries
剪断首版返回**最后探测槽的 ei（非 0）**→ 满表 miss 被当命中（get_or
返垃圾 entry 值 → count 虚高）。修复：剪断分支显式 `ei = 0`（两处
find）。定位链：wordcount 误计 4（与规模无关）→ get_or miss 插桩
（miss 全部正常，每键恰一次）→ per-key diff（4 键各 +1）→ w6/w12
抽查盲区（没打印出错键）→ **满表 get_or 的 tries 剪断返回值**实锤。
教训：**剪断分支的返回值必须显式归零，"探测到一半"的 ei 不是 miss
信号**；抽查 print 的键选择要覆盖出错路径。

## 三点十二、str ABI v2：knucleotide 全尺寸线性（2026-11-14，TODO #2 关闭）

**动机**：knucleotide@200000 的 `dna = dna + "A"` 循环——旧 ABI（裸
NUL 结尾字节串）每次拼接 O(n) 扫描 + O(n) 全拷 = O(n²)，200000 迭代
超时 + bump 分配器 40GB 消耗 → `$alloc` memory.grow -1 trap。

**新 ABI（CPython refcount 优化的无 refcount 等价物）**：
- **16 字节小端前缀 [blen][clen]** 置于 NUL 结尾字节之前，指针仍指向
  字节区——str_eq/djb2/write 等字节级消费者零改动，blen/clen 变 O(1)
  load。字面量在 data 段内嵌前缀（i64_le_wat 转义），intern 返回
  off+16。
- **值语义绑定（$s_copy）**：assign/ann_assign、global.set、调用实参
  （表达式级+语句级）、dict 键与 str 值存储、for-dict 键变量——每个
  str 绑定独占缓冲，这是扩展合法性的前提。
- **窄窗原地扩展（$str_extend）**：`x = x + e` / `x += e`（局部与全局
  两路，is_str_window 编译期判定）→ 堆顶（缓冲尾==bump 顶）+堆基
  （前缀≥$heap_base，字面量绝不原地改）双守卫命中即 O(len(e)) 原地
  写；否则回退 $str_concat 全拷（concat 本身从不 mutate——dict 值读出
  的指针即使堆顶也不会被 `$d[k] + "?"` 改写）。
- **ASCII 快路**：blen==clen 时 slice4/get 的码点→字节偏移直取（省
  逐码点走链）；concat 的 clen 免扫描（两操作数均纯 ASCII 则和即
  clen）；非 ASCII 走 $cp_scan 兜底。upper/lower 保持源 clen。
- **新 RT 函数**：$str_extend/$s_copy/$cp_scan/$str_from_f64（to_s 的
  float 分支从"共享 scratch 指针"改为真对象——旧形态在新 ABI 下无前缀
  可读，且两操作数共享 scratch 的文档化缺陷一并消除）。

**本轮连环抓出的 bug（全部差分暴露）**：
1. `s += e` 纯名字 str 目标此前落 i64.add fallthrough = **静默指针
   算术**（垃圾字节无报错，铁律违反）——顺带修复。
2. **slice4 按源串长度分配**：每刀 bump O(源串) 字节，n 刀 = 二次方
   堆耗（40GB → grow -1）。缩放二分（5000→46ms/10000→911ms/20000→
   15s）+ 只切片/只 dict 隔离定位。修 = 选中码点数 ×4B 最坏界。
3. `top_type` 无 name 臂：`u = s + s` 裸全局推断 "i" → print 打指针；
   修 = pass 0a 先收集注解名（ANNTYPES/ann_lookup）。
4. `in` 表达式类型标 "i" → print 渲染 1 非 True；`$ds_has` 本返 0/1，
   改标 "b"。
5. print_dsf 对 fmt_double scratch 调 $str_blen（垃圾前缀）→ 改用
   返回长度。
6. concat 首版把字节拷进前缀区、from_int 的 blen 含 NUL 地址（差 1）
   ——**ABI 换代后每个构造函数"返回指针/前缀/字节"三段关系逐个对表**
   是必须的验收动作。

**验收**：backend 门禁 13→**14**（新增 wasm/examples/strbuf_sem.si：
别名/字典键值所有权/扩展循环/中文窗口/全局 +=/实参拷贝/for 键拷贝/
`x = x + x` 回退/str(int)·str(float) 拼接）；语料 **15/15**（13 个
逐字节一致，knucleotide@200000 **45ms**、wordcount@300000 23ms；
jsonparse ×2 SKIP=pyobj 子集外 + stdin 待 #3）；compile 20/20 + web
冒烟（WAT 字节一致）。语料探针脚本 /tmp/corpus_probe.py 重写（计时 +
LOUD/SKIP 分支），**探针自身的 bytes-vs-str decode bug 曾制造全红假象**
——先验地看一眼 diff 内容再下结论。

**run 门禁 40 分钟悬死的真凶（2026-11-14）**：strbuf_sem.si 不在
INTERP_SKIP → test_run 把它喂给 ir_interp（int-only）→ **崩/挂**
（head-30 截断 SIGSEGV、全程序 spin，native/wasm 两形态都复现；逐行
二分 + 单构造最小化确认是**状态依赖的 ir_interp 自身缺口**，fe/
ir_interp 两文件本轮零改动=非回归）。处置：strbuf_sem 入 INTERP_SKIP
（容器平面归 backend 门禁，既定纪律），**ir_interp 对不支持构造的
"崩/挂"而非响亮 gap 记为已知问题**（int-only 边界无声响化；与 backend
的 unreachable 纪律不同——ir_interp 是参考实现风格，响亮化已于
  §3.17 落地（两阶段预检），深度帽 2026-11-17 补齐（见 §3.22））。
  教训：**给示例集新增文件要过一遍四门禁的每一门**——test_run
自动吃 examples/ 全目录，新示例会静默进入不兼容的解释器平面。

## 三点十三、语料门禁正式化 + stdin 管道（2026-11-14，TODO #3 关闭）

- **`wasm/test_corpus.mjs` 入仓**（/tmp 探针转正，会话间不再丢失）：
  13 个非动态 benchmark **全尺寸**逐字节对拍 CPython + 打印 wasm 执行
  计时（knucleotide@200000 40ms / wordcount@300000 20ms = str ABI
  金丝雀）；jsonparse ×2 喂 scripts/gen_json_input.py 生成的共享文档，
  CPython 正常解析、wasm 断言**非零退出**（pyobj 构造点响亮陷阱——
  真语义对拍等 TODO #4 pyobj 解锁）。backend 二进制缺失时经 PY312
  自动构建。**execFileSync 的 timeout 是毫秒**——首版写 600 让
  CPython knucleotide（~3s）ETIMEDOUT 假红，改 600000。
- **stdin 管道**：test_backend 支持 `<示例>.stdin` sidecar（存在即双端
  喂养 wasm runWasm 与 CPython execFileSync input）；新示例
  stdin_demo.si + stdin_demo.stdin 守护 input() 端到端（backend 门禁
  14→**15**）。stdin_demo/strbuf_sem 同入 run 门禁 INTERP_SKIP
  （ir_interp int-only，见 §3.12）。
- 门禁现状：compile 20/20 · run 3/3 · backend 15/15 + web 冒烟 ·
  corpus 13/13 + loud 2/2 · shim 252/252。

## 三点十四、记录类子集 + jsonparse 解锁（2026-11-14，TODO #4 前半）

**范围**：扁平记录类（class_def：注解字段、无方法/无继承）+ match 窄化
+ 记录流经动态容器。**记录单态化**路线——不需要通用 pyobj 装箱：构造
器 = [tag=类序+1][字段槽]，字段按类静态类型存（str 字段构造时 s_copy，
记录拥有其字符串）；match = tag 比较链 + 按类静态类型抽字段（str 绑定
拷贝、容器绑定引用）；通配 `case _` = else；守卫/位置模式/未知类响亮。
不透明 i64 槽承载记录指针流经裸 list/dict，match 处再静态化。

**连带修复/实现（每条差分实证）**：
- **ann_type 裸 `list`/`dict` 名字臂**：`o: dict` 字段曾推断 "i" →
  `o["k"]` 把 dict 当 list（li_get(dict, key指针)——trace 显示
  len=2（dict.count）、idx=1382（key 指针）才定位）。
- **`ls`（list[str]）标记**：len(subscript)→str_clen、append/for 绑定
  拷贝；`len(list)` 本体必须仍是 li_len（曾错改成 str_clen 读 cap）；
  print(ls) 响亮。
- **read_line 可增长**（倍增缓冲）：旧固定 4K scratch 会**静默截断**
  jsonparse 的 84KB 单行文档。
- **n 元 and/or（P0 级既有 bug）**：FE 发射**扁平操作数列表**，旧二元
  发射把第三操作数**静默丢弃**——`pos < len and s[pos] >= "0" and
  s[pos] <= "9"` 曾恒少一项；bool_ops 门禁全绿也没抓到（全是二元链）。
  新 emit_bool_chain 递归嵌套 if；**操作数从 arr[1] 起（arr[0] 是
  tag 字符串——把 tag 当节点喂 emit_expr 会同裸名一样段错误）**。
  and_or_nary.si 门禁（含短路副作用计数与全假 or——旧 or 初值 1 的
  形状）。
- **to_s 动态串**：无返回注解的调用携带的是动态字符串——str_from_int
  会把指针打成十进制数字（jsonparse 的 name 曾变成 "440119"）。仅
  构造器 str 字段对非 const 的静态 "i" 参数按指针处理；`str()` 内建
  保持 int 强转（print(42) 形状不变）。
- **脏形参拷贝消除**：$s_copy 实参保护只在 callee（传递闭包）确实
  窄窗扩展 str 形参时需要——walk_dirty 单趟扫 assign/aug 窗口 +
  call 边，FDIRTY 不动点。jsonparse 84KB 文档曾每次调用全拷
  （~9000 × 84KB ≈ 750MB bump → grow -1 trap、18s）；现 9ms。
  walk_dirty 守卫：attribute 调用（无平名 callee）与空数组（call
  节点尾随 []，tag 会越界）。
- **pass 重排**：pass 0（全局类型推断）挪到 pass 1（函数注册）后——
  顶层 `w = grab(...)` 曾推断 "i" → print 打指针、len 走 li_len
  （"1407 25185"——25185 = "ab" 的字节小端读数）。
- **`case` 不能做变量名**：自举 FE 的解析器把它当关键字（"expected
  end of line"），Python FE 宽容——**两前端的又一处分歧**；walk_dirty
  还需防裸 STR/空 ARR 进 tag()。

**jsonparse 解锁（语料 14/15）**：全尺寸文档（gen_json_input，3000
对象）**9ms 逐字节一致**（参照平面 = silu interpret——CPython 无自动
记录构造器语义，test_match_class.py 既定做法）。jsonparse_json 仍响亮
（需 Json tagged-union + json_* builtins + 隐式装箱，TODO #4 后半）。

**门禁**：backend 15→**17**（record_sem.si：别名/字段所有权/通配/
先匹配优先/经函数构造；and_or_nary.si）；run 门禁 INTERP_SKIP 扩
record_sem/and_or_nary（ir_interp 对 str/类程序崩/挂，见 §3.12）。

**教训**：①**给示例/语料新增文件要过每一门**——run 门禁自动吃
examples/ 全目录，strbuf_sem 曾让 ir_interp 崩/挂 40 分钟；②探针
喂 stdin 用 `new Uint8Array(str)` 产生 [0,0,0]——必须 Buffer.from；
③execFileSync 的 timeout 是毫秒；④调试打印走 stdout 缓冲，SIGSEGV
会吞掉全部输出——wasm 宿主跑同源码可把栈溢出变可见 trap；⑤**先写
CPython 期望再写测试**——本次又栽在参数序上（g(2,9) 的 i=9,n=2）。

## 三点十五、Json 装箱层——语料 15/15 封顶（2026-11-14，TODO #4 完成）

jsonparse_json 需要 RFC S3 的 tagged-union：每个 Json 值是 16B
{tag i64, payload i64} 块（payload = 裸值/指针）。wasm 后端实现：

- **$jbox(tag, payload)** 分配块；RT json_tag/int/bool/str/list/dict =
  载荷读取（tag 表 0=null 1=int 2=float 3=bool 4=str 5=list 6=dict，
  与 interpreter.py 的固定表逐位对齐）；**json_free = 文档化 no-op**
  （bump 分配程序期回收，interpreter 的 json_free 本就返回 0）。
- **类型标记 "J"**：ann_type 裸 `Json` 名 → "J"（块指针、引用语义、
  绑定不拷贝）；fn.rtype = "J" → expr_type(call) = "J"。
- **返回装箱**：rtype "J" 的 return 按静态类型分发——"J" 直通（嵌套
  Json 调用不二次装箱）、li→5、ds→6、s→4、i→1、f→2（reinterpret）。
- **json_* 分派**：emit_expr/emit_stmt 的 call 分派在 class/fn 查找
  之前；json_free 语句级 drop；expr_type 补 json_list→li、json_str→s
  等（`names.append(json_str(w))` 的 append 拷贝靠它）。
- `list[Json]`/`dict[str,Json]` 无需新容器：槽位本就是 i64，装块
  指针即可；`return items`/`return o` 的隐式装箱由 return 分发覆盖。

**jsonparse_json 全尺寸 8ms 逐字节一致（参照 = silu interpret）**
——第一发全中（记录类/动态串/脏拷贝消除等前置修复直接铺平）。
**语料 15/15 全部逐字节一致——L2 语料完整达成**：13 个对拍 CPython +
jsonparse ×2 对拍 silu interpret（参照解释器平面），全部全尺寸。

## 三点十六、wat2wasm.si 语料 32/32——TODO #5 关闭（2026-11-14 深夜）

纯 Silu 的 WAT→wasm64 汇编器对拍 wabt（差分 oracle）全量逐字节一致：
wasm/examples + benchmarks 全部 32 文件，经 fe→backend→WAT→
wat2wasm.wasm 产出二进制 ↔ wabt CLI 组装同一 WAT，逐字节相等。
**门禁入仓 `wasm/test_wat2wasm.mjs`**（自动枚举两目录；prereq：仓库根
./silu_fe、/tmp/wasm_backend_native、wat2wasm CLI、
wasm/artifacts/wat2wasm.wasm）。

- **playground 摘除 wabt.js（−0.66MB）**：index.html 的 "Compile →
  .wasm" 改走 modules.wat2wasm——后端吐 WAT 文本直接喂 wat2wasm.wasm，
  hex 文本流宿主解码（2 hex 字符/字节；Silu 字符串无 NUL）。build.py
  TOOLS 清掉 9 个 /tmp 调试条目（fresh checkout 的 build.py web 本会
  立即崩）。wabt.js/WABT_LICENSE 移出 git。
- **本轮九类 bug 全部差分实证后修复**（详见 docs/wasm_todo.md §五.8）：
  then 体吞没 / 包裹 RP 截断（pd 计数）/ 裸原子 unreachable / 双 $
  名字键 / op 表缺 return+drop 且 store8 错 0x3F / result 块类型 /
  空 else 省略 / sleb 终止符 / global 臂三处下标。
- **输出形态**：hex 文本流一行（宿主 Buffer.from(hex,'hex')）；模块
  magic + wasm64 version `01 00 00 00`。
- **性能项已关闭（§3.18 3800× 修复覆盖）**：本条曾记 ~2s/KB——§3.18
  的逐行化 + T_TXT 直存落地后实测 wat2wasm.wasm 对 46KB WAT（mandelbrot
  全量）**18ms**（host.mjs 端到端），二次方累积已消除。
- **结构（~1200 行）**：tokenize（kind/pos/len 三列表）→ structure
  （imports/globals/memory/export/data/funcs 五收集，top-level 形整体
  跳过）→ emit_form（后序折叠 WAT；block/loop/if 前序头 + 条件；
  OPN/OPC/OPE 算符表，OPE≥0 = 默认 memarg）→ emit_section/emit_all
  （types 按首用序 = imports 先于 funcs；memory 节带多内存计数字节
  `01`；export kind func=0 memory=2）。

## 三点十七、ir_interp 响亮化 + host 退出码语义修复（2026-11-14 深夜）

int-only 树解释器 selfhost/ir_interp.si 对子集外程序过去静默求 0
甚至挂死——**挂死根因**：float const 在 IR JSON 里是裸浮点
（`["const", 0.0]`），Json 解析器 number() 消费整数位后停在 '.'，
value() 再派发 number() 又不消费——无限循环（strbuf_sem 40 分钟悬死）。
修复三层：

- **解析器加固**：非 int 数字（. e E）/未知字符/转义串/越界 → err 标记，
  各容器循环短路。
- **两阶段预检**（check_block mode 0/1）：pass A 收集 func_def 名，
  pass B 全树校验 int-only 白名单（aug_assign 仅 name 目标、call 仅
  print+用户函数、const 仅 int）——首个违规入 ERRS，main 打
  `ir_interp bail: <原因>` 返回 **exit 3**（对齐 Rust oracle bail 惯例），
  先于任何程序输出。
- **err 标记展开**：exec_stmts 每步检查点、while 体检查点、eval/fallthrough
  全部落 err——运行期永不静默 0。

**连带发现并修复 host.mjs 语义缺口**：`ex[entry]()` 一直丢弃入口返回
值 → wasm 平面 exitCode 恒 0（native 驱动是把 main 返回值当进程退出码
的）。现 main 返回值 → exitCode（BigInt→Number）。die()/trap 路径不变。

**test_run 门禁改版**：INTERP_SKIP（14 项静默跳过）→ INTERP_LOUD 断言
——两平面各自响亮（exit≠0）、bail 消息**逐字节互拍**、退出码互拍；
3/17 三方一致 + 14 loud。五门禁全绿：compile 20/20（含 split 管线重建
的 siluc1.wasm 与 native 逐字节互拍）、shim 252/252、backend 17/17、
corpus 15/15、run 3+14。

**已知边界**：`silu interpret` 平面（AST 解释器）不把 main 返回值映射
为退出码（cli.py run_interpreter 丢弃返回值）——ir_interp 经该平面跑
时 bail 消息仍打印但 rc=0。改 cli.py 是独立小项（pytest 期望值爆炸
半径未查）。另：test_run 的 native interp 构建从 existsSync 缓存改为
mtime-newer 重建（教训②的门禁侧防线）。

## 三点十八、wat2wasm 性能：73.7s → 19ms（2026-11-14 深夜）

消融二分定位（微基准 + 变体矩阵，全部 wasm 模块计时）：

1. **shim memcpy 逐字节循环**：llvm.memcpy intrinsic 在 wasm64 后端
   默认展开成内联字节循环（~60MB/s）。修复 = 链接加 `-mbulk-memory`
   （后端才有权把 intrinsic 降为 memory.copy 指令）+
   wasm/shim/bulk_mem.ll（llvm.wasm.memory.copy/fill 直写的符号版，
   clang 直编 IR 文本，无需 llc）。**教训：给 .ll 内建换实现，flag
   加在链接步骤；单独链一个实现没人引用**。
2. **泄漏临时值 × 页粒度 grow**：单表达式 `SRC[0][n]` 的 `SRC[0]`
   中间拷贝（list[str] 值语义读必拷）无人释放 → 逐字符 tokenize 泄漏
   O(n²) 字节（46KB 输入 = 2.1GB）→ 29K 次 64KB 页 memory.grow（VM 侧
   每次 ~1ms）= 27s。shim malloc 改 256MB 块提交（**2× 翻倍 overshoot
   会撞 V8 memory64 提交上限 → OOB trap**，实测）。
3. **wat2wasm.si 逐行化**：`split("\n")` 一次 + token 文本直存 T_TXT
   （ttext 不再切片 SRC；data 解码走 T_TXT）→ 泄漏 O(n×行长) ≈ 50MB。
   fib 19ms（3800×），语料 32/32 逐字节不变。

**遗留正道项**：codegen 层单表达式临时值不释放是所有 .ll 编译程序的
共有泄漏（fe/interp/siluc1 同样受累，只是输入小不触发）——修要动
Python + selfhost 孪生 + Rust oracle 三平面（.ll 字节变化 → 重钉），
列为独立里程碑；shim 块提交使其从"二次方挂死"降为"线性泄漏"。

六门禁全绿：wat2wasm 32/32（19ms/fib）、shim 252/252、run 3+14、
backend 17/17、corpus 15/15、compile 20/20、playground smoke ✓。

## 三点十九、closure 族裁定 + nested_fn 语料（2026-11-14 深夜）

**设计裁定**：真闭包（嵌套函数捕获外层局部）= 设计外——FE hoist pass
响亮拒绝（"nested function 'X' captures 'n'; pass it as a parameter"，
Rust nested-item 语义），三平面一致，非 gap。**支持面 = 无捕获嵌套
函数**（hoist 成模块级 `outer__inner`），端到端已通。

- 新门禁示例 `wasm/examples/nested_fn.si`：嵌套调模块函数 + 读模块
  全局、双层嵌套（def in def in def）、模块级前向引用、嵌套内递归、
  三面输出互拍。三门禁自动吃（run/backend/wat2wasm）。
- **连带真 bug（新示例首轮即抓到）**：ir_interp 的 call_user 换新 env
  后读不到模块级全局——hoisted `outer__inner` 读 BASE 静默求 0，
  outer(4) 出 10 而非 410（CPython/native/wasm 后端三面全对）。
  修复 = **env→genv 回退**：genv 与模块 env 初始为同一 dict，
  call_user 只换 env；get_int 先 env 后 genv。run 门禁 4 三方一致
  + 14 loud，backend 18/18，wat2wasm 33/33。

## 三点二十、interpret 平面退出码映射（2026-11-14 深夜）

`silu interpret`（AST 解释器）过去丢弃 main() 返回值——visit_Module
调 candidate() 不接返回值，进程退出码恒 0；而 native 驱动和 wasm 平面
（§3.17 修的 host.mjs）都是 exit(main())。修复：visit_Module 把
main() 返回值存到 `self.main_return`（BaseASTProcessor 类属性，所有
子类共享），cli.run_interpreter 访问后 `sys.exit(rv)`（仅非 0 时）。
三条路径实测：main 返回 3 → rc=3；返回 0 → rc=0；**ir_interp 经
interpret 平面跑 → bail 消息 + rc=3**（§3.17 的已知边界就此关闭）。
raise SystemExit(n) 的既有语义不受影响（BaseException 直接穿透）。

## 三点二十一、irvm 字节码平面：孪生落地 + 双侧性能修复（2026-11-14 深夜）

用户要求的两个新执行平面（保留 ir_interp 不动）：**1) Rust IR→字节码
编译器 + 紧凑 VM**（tools/irvm，已提交 f0e1de8）；**2) Silu 孪生**
（selfhost/ir_vm.si，本轮完成）。字节码规范采纳 monty 风格（u8 操作码
+ W(u16 LE)/K(u8) 后缀、常量池、帧槽、标签回填；逐字节一致对 monty
原理上不可达——源语言不同，达成的是规范一致 + 跨平面字节一致）。

- **门禁（均 9 探针，探针落仓 tools/irvm/probes/）**：执行差分
  `tools/irvm/test.sh`（irvm vs ir_interp，9/9）；跨平面字节一致
  `tools/irvm/bytecode_diff.sh`（Rust IRVM_DUMP vs 孪生 @dump，
  9/9 逐字节）。
- **孪生发散根因（fibseq2 "2 2 2 2"）**：VDEPTH 惰性值栈是当时
  rawlist_pop bug 的绕行产物，且 FRAME_VBASE 声明后从未 append/pop
  （死变量）——RETURN 无帧基址可截断，fib(n-1) 清零类 bug 在孪生
  复活；CALL arg_start 又混用 len(VSTACK)（物理）与 VDEPTH（逻辑）
  两套深度。**修复 = 整体回物理栈模型**（push=append / pop=take+drop /
  truncate 循环），与 Rust 侧逐臂同构；模块帧补 FRAME_VBASE.append(0)；
  CALL/RETURN/隐式返回三处补基址记账；VM 循环尾补 is_err() 检查
  （镜像 Rust return Err）；PRINT/CALL 补栈下溢 bail。
- **Rust VM 性能两连修（fib28 0.775s → 0.05s，15.5×）**：
  ①`std::env::var("IRVM_TRACE")` 每指令一查（调试残留，environ 线性
  扫描 ×63 万次分派）——提出循环为一次性 trace flag；
  ②CALL 每帧 `vec![0i64; nslots]` 堆分配——改共享 flat slotarea
  （帧记 sbase，与孪生 SLOTAREA 同构）。
- **速度榜（fib28 总耗时）**：Rust VM 50ms / **Silu 孪生 native
  60ms（内联热臂 → 按频次重排 → pc/end/sbase 寄存器化，三轮
  115→84→60ms）** / monty 116ms /
  ir_interp 1,760ms / AST 解释器 ~15s（CPython 60ms 仍略快于孪生
  ——CPython 的 fib 是 C 级字节码解释器）。孪生与 Rust 的剩余差距
  ~1.2×：elif 链 vs Rust match 跳转表——Python 子集无 switch/goto
  的表达能力边界，孪生的角色是跨平面互证而非绝对速度。
- **连带修复（编译平面真 bug，双平面同 commit）**：conv 的
  rawlist_pop 把长度 store zero64 清零整个列表（Python
  typed_codegen.py + Rust const_prefix.ll 镜像）→ ll 门禁曾 19/20，
  修复后 20/20；ir 21/21；pytest 1361/3 全绿复跑。
- **文档与评测**：docs/interp_vs_comp.md（执行平面全景 + fib28 速度
  榜 + 编译 vs 解释评测结论 + monty 差距关闭分析）；
  tools/irvm/eval.py（编译+运行 vs 解释的评测集，含逐 workload 裁决列）。
- **教训**：①孪生必须与参照**同构**（同为物理栈），不要为绕已修复
  的 bug 保留惰性变体——变体的深度模型必然发散；②"声明未用"的帧
  基址列表 = 截断语义没有落点，grep 一下声明处的 append/pop 配对
  就能抓住；③VM 循环内禁止 env 查询等系统调用形状的开销，哪怕
  "只是读个开关"；④每帧堆分配在递归 workload 上是数量级杀手。

## 三点二十二、P8 match switch/br_table + siluc daemon（2026-11-17）

**P8（用户决策通过，提案入档 reference/PROPOSALS.md §12，commit 39225ef）**：
全 int 字面量 match（value 模式为 `["const", int]` + 可选**末位**无名
通配 `case _`，无 guard/捕获/or，无重复值，≥1 值臂）降为 LLVM
`switch`（三 conv 逐字节一致）与 wasm `br_table`（backend +
wat2wasm.si 新 br_table 分支）；其余模式维持原链式降路。**FE 零改动**
（三前端早已解析 int 模式、`case` 已是关键字）。门禁：ir 22/22、
ll 21/21（语料 benchmarks/match_int.si 自动进 ir/ll/compile(21/21)/
wat2wasm/corpus 五道）、wat2wasm 34/34、corpus 16/16、backend 18/18、
test_compiled_match 20/20（新增 4 个降路测试）。

- **字节契约的实验事实**：llvmlite switch 单行渲染 `[i64 1, label
  %"match_case" i64 5, ...]`（case 对空格分隔、块去重 `.1/.2` 与具名
  值共享命名空间）、**消耗一个匿名槽（与 br 相同）**、具名块零槽——
  Rust 镜像据此写单行 switch + 一次 `b.silent()`。
- **llvmlite.si 孪生无需加 switch**（add_case/渲染早已预置）——但
  **`.si 孪生不支持关键字调用**：`switch(v, default=blk)` 编译期
  "no method 'switch'"，必须位置传参（AGENTS 教训的新实例：.si 面
  的 API 差异在编译期才爆）。
- **wasm br_table 两个语义点**：①OOB 索引取 default（wasm 规范），
  **无需 guard**（负数 wrap 后自然超界）；②**通配 body 必须在 match
  块之外**（br 到 match-exit 标签 = 退出该块落到其后；case 臂用外层
  块跳过通配区）——首轮实现把通配放块内，未匹配值静默保留旧值
  （1317→813，差分实证后修）。③汇编器侧：br_table 的**索引表达式
  字节必须在 0x0E 之前入栈**（同 br_if 的操作数在前）。
- **siluc_main.c 环境关键**：daemon 的 `SIGCHLD SIG_IGN` 会被 fork
  链继承——run_quiet 的 waitpid 拿到 ECHILD+垃圾状态，clang 成败
  判断全乱；**请求子进程必须恢复 SIG_DFL**。

**siluc daemon（commit 本轮）**：`siluc --serve` 常驻编译服务 +
`SILUC_DAEMON=1 siluc file.si -o out` 透明转发（`--object`/`--no-lto`
不转发、无 daemon 自动拉起、空闲 300s 自退）；**直连路径零改动**。
内容键缓存（`<cache>/builds.log`：FNV-1a(源码) + out mtime 校验）：
**重复编译 ~0ms（vs 160ms）**；每请求 fork 隔离（4 路并发实测全过），
缓存追加 O_APPEND 原子、rt.o 刷新沿用内容校验——**多任务无串扰**。
实测：direct 160ms / daemon 首编 160-190ms（管线未变）/ cached ~0ms /
4 路并发 188ms 全绿。诊断流：子进程 stderr 捕获到临时文件，成功时
先行流式发送、verdict 永远最后一行（**教训：stderr 与协议共用一个
fd 会在客户端早断后静默破坏编译**——SIGPIPE 忽略下 clang 写死连接
的表现是"无声消失"，差分定位 3 轮）；EOF 界定协议，客户端按行解析、
非 OK/ERR 行转投 stderr。

**复查轮（2026-11-17，独立审查代理 96 探针实证）**：7 项确认全修——
S7【静默错误输出】孪生 VM bool 常量编成 0（b6a39c0 起：`if True:` 走
else、`while True` 体被跳过，全 rc=0；根因 const 臂只读 `.n`，bool 存
`.b`）→ kind==BOOL 臂修 + bool_lit.si 探针入门禁（10/10）；
S1【静默错误输出】daemon builds.log 缓存投毒（mtime 测试被"更新的覆盖"
命中，同 out 不同源供给旧二进制）→ **last-record-wins**；
S2 相对 `-o` 按 daemon cwd 落盘 + 相对键污染 → out 绝对化；
S3【挂死】自启 daemon 继承客户端 stdio（等待管道 EOF 挂 300s）→
fork 后全三 fd 接 /dev/null；S4 客户端 16KB 缓冲截掉 verdict（成功报
失败）→ 动态缓冲读到 EOF；S5 空格路径按空格分词会编错源 → 检出空格
直连；S6 失败路径诊断全丢（die 在 run_compile 内部，post-compile 流回
不执行）→ **die 钩子流回捕获的 stderr**（ld/clang 详情现在到达客户端）。
已实证排除：寄存器化语义等价（5 组探针）、wasm br_table 九探针（嵌套
循环/连续 match/臂内 break/负值/1024 边界）、switch 镜像决策一致、
深度帽无误伤（1500 深递归正确求值，CPython 反而 RecursionError）、
缓存键正确性四场景、kill -9 后陈旧 socket 接管。遗留观察：三小项已于同日第二巡修复——①**siluc1 语法错误静默**实为
  错误走 stdout 被驱动 .ll 管道捕获后丢弃（Rust FE 用 eprintln 本就
  正确）→ 驱动失败时把捕获首行带进 die 消息，直连/daemon 双链响亮；
  ②缓存键缺编译器身份 → serve 启动时叠 siluc1+rt.o (mtime,size) 为
  silucd.stamp，错配即清 builds.log；③builds.log 过 512KB 尾部截断
  64KB。

**P9 里程碑 spec（2026-11-17 普查完成，实施待字节对齐轮）**——"codegen
  层临时值不释放"（§3.18 遗留正道项）的精确边界：**泄漏实账**（30 万次
  循环 RSS）：`(s+s)+s` 模块层 6.1MB vs 无串基线 1.0MB（~17B/次滞留）；
  命名局部重赋值 1.2MB 无泄漏（赋值 move + 旧值释放已正确）；跨函数
  返回的 concat 结果泄漏（追踪按函数边界清空，不跨函数）。**泄漏主体**
  = 被 `+` 消费的表达式临时（concat 结果/切片/str-get）——TODO #1 的
  str 生命周期只覆盖下标/切片的视图消费路径。**修复设计**（两平面）：
  Python 复用 _owned_str_fresh（concat 臂消费 owned 操作数即 free +
  结果入册，链式传递/下标取 concat 走视图父缓冲——**已实现并实测
  6.1→1.3MB**）；Rust 镜像 CONCAT_TEMPS（已实现）。**byte-parity 未达
  ——实施中止点**：Python 的 _rawstr_operand 对 const/pystr 强制临时
  返回 temp 并释放，Rust 的 to_raw 临时走 TEMP_STRS 且 cleanup 被
  IN_FN + dynamic_operands 双门控——同一源形状两平面 free 集合不同；
  已实证的**潜在既有分歧**（探针形状暴露，非本次引入）：模块层 coerced
  临时 Python 释放/Rust 不释放；双 PStr concat 的 slice 操作数同分歧。
  去掉两门 → wordcount/silu_fe 反向过激（to_raw 临时 Rust 释放/
  Python 不释放）。**剩余工作 + 本轮新增实证（形状矩阵，五探针双平面 diff）**：
  s1 raw 局部单 concat=0 分歧（两平面同泄漏）；s4 链式=0 分歧（同泄漏，
  纯 raw 链的修复**字节可落地**）；s2 const+str(i)=全局声明顺序分歧
  （free 集相同——潜在既有分歧，与 free 无关）；s3 slice+const=Python
  多 1 free（slice 临时 Python 入册释放/Rust 不入册）；s5 字面量初始化
  list 的 push(concat)=**Rust bail "elem type"**（既有能力缺口，宁报
  ERROR ✓）。**wordcount 实证**：Python concat 臂触发 2 次
  （SILU_TRACE_CONCAT 探针）但 a_temp/b_temp 全 None——coercion
  （pystr_to_rawstr）在 _convert_node/_coerce 层发生而非
  _rawstr_operand，Python 该形状本就不 free（泄漏且字节与 Rust 一致）。
  **根因层**：Python 的 kind 词汇表 const str = RAWSTR 但值域 pystr，
  coercion/temp 归属跨 _convert_node/_coerce/_rawstr_operand 三层；
  Rust 的 Typed 词汇（Str/PStr/Pyo）与 Python kind 不一一对应——
  raw_arm 判据（任一 Typed::Str）误判链式内层。**下一轮路径 + 本轮 kind 流追的证据（SILU_TRACE_CONCAT）**：
  wordcount 的 `"w" + str(i)`——COERCE->RAWSTR from obj ×2 发生在
  操作数求值层（str(i) 的 call 返回 coercion + const 的值构造），
  binop 收到 rawstr|rawstr 且 a_temp/b_temp 全 None（coercion 临时
  在 _coerce/_unbox 层产生、无人释放 = 泄漏的字节兼容形态）；concat
  臂在 flatten/normalize 上下文中的分流（direct conv 与 siluc1 路径
  行为一致但 owned-pass 未生效的原因未定位）。**已试并验证的设计**：
  universal obj->rawstr-coercion 注册（_coerce 处）+ concat 臂
  owned-pass + Rust to_raw 注册 + raw_arm(not-both-Pyo)——Rust 侧独立
  可编译可运行，但与 Python 侧合流后仍 18/21（Rust 多 free：Python
  的注册后 free 未出现在 .ll 的原因未定位——嫌疑在 flatten 上下文或
  _owned_str_fresh 的 key 生命周期）。**下一轮路径**：先仪器化
  _owned_str_fresh 的 add/del/free 三点（trace 每个 key 的生死），
  定位注册后 free 不出现的层；探针（temp_free.si / concat_chain.si /
  形状矩阵 s1-s5）已备。
  **第二轮实施（同日，回退）——崩溃链完整取证**：universal-coercion
  注册 + owned-pass + to_raw 注册 + 4 slice/get 入册 + raw_arm
  (not-both-Pyo) + 双边界清空（walk_module / _convert_toplevel）全部
  落地后，**自举版 conv 在 __py_init（运行时前缀发射期）SIGABRT**
  （lldb: ___BUG_IN_CLIENT_OF_LIBMALLOC_POINTER_BEING_FREED_WAS_NOT_
  ALLOCATED ← rawstr_free ← LiteralStructType ← TypedCodegen___py_init
  ← main；direct Python conv 同补丁完全正常、free 正确触发）。根因：
  注册/释放跨了**运行时前缀发射期**与用户转换期的边界——发射期的
  concat 臂（运行时体含 concat）注册的 operand 名字含字面量结构体
  路径（LiteralStructType，非 malloc 分配），owned-pass 对其发 free。
  **修复要求（下轮）**：相位门——注册/释放仅在用户转换期生效
  （IN_USER_PHASE flag：convert() 入口置位、__init__ 的运行时创建
  不置位；两平面同 flag），或运行时发射期结束时的强制双 set 清空
  （须先定位 Python 侧的等价边界）。**教训**：跨 init/convert 相位
  的全局状态（所有权追踪字典）必须有相位门；纯 Python direct 验证
  不能代表自举版（flatten+silu 化后的行为差异要过 siluc1 全链）。
  **相位门实施（第三轮，回退）——最终发现**：IN_USER_PHASE 相位门
  （Python list 标记——bool 注解属性被 .si 转换吃掉，AGENTS CTX 教训
  再证）+ Rust IN_USER_PHASE 后：小输入过、**大输入（自举源）仍
  SIGABRT 且连 silu_fe 自己重建后都崩**——根因升级：**运行时函数体
  是惰性创建的**（_unbox_inst_cache is None 模式），用户相位期间
  惰性发射的运行时体仍会注册/释放。**下一轮的正确设计**：所有权集
  按 CURRENT FUNCTION 隔离（每函数一个 set，concat 臂读当前函数的
  set——运行时体与用户体天然隔离，无需相位门），或等价地给 _unbox/
  _rawstr_operand/concat 臂全部加 current_builder 归属校验。
  **状态**：P9 泄漏修复合入必须与该重设计同轮；树已回绿
  （ll 21/21、ir 22/22、irvm 10/10、pytest 子集 28/28、corpus 16/16
  复跑全过）。
  **第五轮（同日，wordcount ✓ 绿后回退）——consume 站点清单完整化**：
  universal obj→rawstr 注册（_unbox 门控版）+ owned-pass + to_raw
  Pyo-only 注册 + raw_arm(not-both-Pyo) + pass1 的 CONCAT_TEMPS
  retain（双重 free 修复——P9_DEBUG 实证：pass1 free .351 后集合仍
  含 .351，pass2 再放）→ **wordcount ✓ 绿**（Python/Rust free 完全
  对齐）。剩余唯一分歧类：**arg-conversion 路径的 consume 站点**
  （push/join 的参数 _coerce 注册后无人释放——Python 经
  _rawstr_finish/temp-return 模型性泄漏，Rust 经注册被释放）。
  **完整 consume 站点清单**（produce×consume 表的 consume 列）：
  concat 操作数 ✓已对齐、char1 视图 ✓、push 参数 ✗、join 分隔符 ✗、
  call 参数 ✗、compare/contains 操作数 ✗、return/global-store
  （transfer，删注册即可）——每个站点 = 一行 owned-pass（free+del），
  Python/Rust 各 ~2 行。**下一轮**：逐站点补齐（每补一个过一次
  ll 门禁）→ concat_chain.si 探针入仓 → 全门禁 → RSS 复测 → 重钉。
  **新增教训**：patch 脚本必须逐条 assert 当前文件实际状态（本轮
  三次 stale-anchor 空写）；_rawstr_operand 的 del 语义 = "temp-return
  接管"，与 owned-pass 互斥——两套释放模型不能并存于同一注册。
  **第六轮（同日，最终泊车）——渐进 patch 循环的教训**：六轮
  patch/revert 循环后文件状态漂移（Rust 全套已入、Python 全裸的
  混合态反复出现；逐个失败脚本重放互相覆盖）——**结论：此类多文件
  双平面改动必须一次性原子落地**（单一脚本/单一 commit，全门禁后
  提交），禁止增量 patch-循环。最终设计已五轮验证、全部锚点已实证
  可重放；剩余工作（.si 表达性已解：plain int 属性/模块级旗；两遍
  free 结构；Pyo-only 注册；push/join/call/compare 逐 consume 站点）
  = 一次原子实施，预计一轮内收口。
  **第六轮落地（2026-11-18，commit 60ced6d 已推 nightly）——join
  consume 站点 + 探针入仓，泊车态 ll 21/22**：①join 臂修复落地。此前
  patch 曾把 `joined = call(rawlist_str_join,…)` 赋值行整个替换掉
  （NameError 崩溃的直接根因，也解释了 Python 侧 join free"缺失"——
  join 调用本身没发射）；恢复赋值 + 接收者 obj→rawstr coercion 临时
  在 join 后释放（_rawstr_finish 机制性 free temp；obj 域接收者的
  分歧闭合）。②to_raw Pyo-only 注册 + pass-1 CONCAT_TEMPS retain
  （P9_DEBUG 实证 pass1 free 后集合仍含条目 → pass2 双 free，retain
  修复）。③concat_chain.si（链式 concat 所有权探针，CPython 验证）
  入仓：ir 23/23、ll 语料 22。④**当前门禁态**：ll 21/22（唯 silu_fe）、
  ir 23/23、irvm 10/10×2、corpus 16/16、ruff 净、pytest 子集全绿；
  RSS 复测 1.15MB（修复前 6.1MB）。
  **silu_fe 残差定性（hunk 级分析，difflib 全量）**：frees
  py 240 / rs 246（Rust 多 6），260 个 hunk，delta 形态 = +1/-1 位置对
  （同一 free 的顺序漂移）+ -2/-2/-1/-1/-3 簇（Rust 额外 free）——
  **系统性形状类**而非逐 hunk 可修：char-pair pause free（Rust pause
  路径释放 char1+left，Python 经 temp-return/pause 路径泄漏）、
  push-orig 捕获、join 分隔符、free 落块归属。**kind 词汇表映射（下轮
  实施地基）**：Python OBJ→_unbox→pystr_to_rawstr = 注册+释放；
  PStr/pystr 值 = RAWSTR-with-pystr-value 借用类 = 不注册；raw_arm =
  not-both-Pyo（pyobj 形状走 pyobj 路径）。**下轮规格**：先逐函数
  free 归因（P9_DEBUG/trace 定位 6 个额外 free 的函数与形状）→ Python
  侧 pause 路径补注册+释放（正当性：char1 在 concat 后即死）或 Rust
  侧 !pause_any 门控 → 全门禁 → RSS 复测 → 重钉。
  **教训（本轮新增）**：槽号 pattern 是 `%"\.(\d+)"`（bisect 脚本曾写
  `="\.(\d+)"` 匹配全空）；发射关键文件内仪器化只许 stderr（clippy
  --fix 曾位移 .ll 发射 21→20，checkout 回退）；stale-anchor 空写的
  对策 = 写前 assert 文件实际状态。
  **第七轮（2026-11-18）——ll 22/22 收口 ✓ 残差全归因 + 三点对齐**：
  ①**归因方法论**：free 的槽号多重集比对被 free 自身占槽导致的漂移污染
  （free 一多，后续全部槽号错位）——**形状序列比对**（每个 freed 操作数
  回溯其定义形态：COERCE/CONCAT/COPY/CHAR1/LOAD:var，平移不变）才是可
  靠工具；difflib operand 级对齐定性残差。**结论推翻前几轮的形状猜想**：
  6 个额外 free 全部 = **push 参数 coercion 临时**（.30/.191/.226/.336/
  .363/.824，喂 rawlist_str_push 的 pystr_to_rawstr 结果），json_quote
  的差异 = **集合交换**（py free coercion 泄漏 char1，rs free char1 泄漏
  coercion，计数相等净零）——char-pair/join/free-落块 猜想全部排除。
  ②**根因链**：py 的 const 融合预 coerce（typed_codegen 9521-9535）在
  _typed_binop 之外把双操作数 coerce 成 (RAWSTR,…) → concat 臂的
  _rawstr_operand 双双走借用分支 → 左（OBJ→_unbox 注册 ✓ owned-pass
  释放）与右（view→char1 未注册 = 泄漏）；rs 对称地 free char1
  （TEMP_STRS）泄漏 PStr coercion（const=PStr 不注册 + 旧 !pause_any
  门把非暂停侧的 lpy 释放也压掉）。push 侧：rs 释放 Pyo 域 coercion
  （CONCAT_TEMPS 注册→orig_owned），py 的 cleanup 只查 arg_tv[0]==RAWSTR
  漏掉 OBJ 实参的 coercion。
  ③**修复（三点，全绿验证）**：py push 臂 kind 门释放（arg_tv[0]!=RAWSTR
  且 SSA 名变——**RAWSTR 实参的 _coerce 结果是 list 持有的 rawstr_copy，
  释放它 = use-after-free，第一版曾自伤，kind 门保护**）；py 预 coerce
  处 view→char1 相位门注册（concat 臂 owned-pass 释放，顺序
  [coercion, char1] 与 rs pass-1 逐侧门一致）；rs `!pause_any` 改逐侧
  （!pause_lhs/!pause_rhs——暂停侧是 SSA view 结构体非堆临时，非暂停侧
  的 coercion 照常释放）+ **两个 push 站点**（3230 方法臂 + 3308 通用臂
  ——只改一个曾致 ir_interp 反向分歧）扩展 coerced/view_temp 释放。
  ④**仪器化退役**：SILU_TRACE_CONCAT（import os as _os）让新编 siluc1
  运行时读未定义全局 `_os`（FE 对函数级 import 是 no-op）——**fresh
  toolchain 自仪器化引入后首次可构建**；此前仓库根二进制是仪器化之前的
  旧物（前轮门禁跑的是旧 py 平面！）。两处 trace 块摘除（纯 stderr 诊断
  零 .ll 影响）。**教训：调试仪器化必须随调试结束立即退役**；py 双平面
  改动后必须重建自举孪生并重发布仓库根二进制（内容键指纹会自动换目录，
  但仓库根拷贝是手工步骤）。
  ⑤**门禁（全绿）**：ll **22/22**（silu_fe 首次逐字节）、ir 23/23、
  pytest **1374 通过/3 跳过**、corpus 16/16、irvm 10/10×2、backend
  18/18、wat2wasm 35/35、run 4/18+14 loud、ruff 净、**RSS 1.15MB**
  （30 万次链式 concat，修复前 6.1MB）。P9 ll 平面收口；剩余：版本重钉。
  **重钉 + 收尾（同日）**：版本 1.21.0（setup.py + __init__，tag
  v1.21.0 已推，release run 全绿后 promote——4 平台二进制 + sha256 上
  silu-lang releases）。**clippy 收敛（bf99c64）**：silu-conv.rs +
  main.rs 全部 80 条手工清零（**不用 --fix**：它可能删除"结果未用"的
  b.nx() 槽号调用 = 发射位移）——46 条 TLS const 块、contains/fn-path
  闭包、MAIN_OUT static mut→TLS RefCell（unsafe 块消失）、死代码
  （field_ll_ty/local_slot/Ty/Slot/ns4/Val::push/HG 三字段）、不可达
  臂×2、&mut [String] 签名×2；每批跑 silu_fe 字节 cmp + ll/ir 门禁
  全绿。STATUS §四 TODO 全部 ✅ 或等触发（pytest 并发重建竞态修复
  设计已备但无复现证据不动；pyobj_utf8_cp_offset 死函数等下次动前缀）。
  **第四轮（同日，推进到 19/21 后回退）——两张决定性地图**：
  ①**两遍 free 结构**（Python 臂的真实形态）：pass 1 = coerced temps
  （a_temp/b_temp：to_raw 强制临时 + char1 视图）按操作数序；pass 2 =
  owned 表达式临时（concat 结果/slice/str-get，produce 站点入册）按
  操作数序——Rust 单遍合并会颠倒顺序（ir_interp 的 .357/.352 颠倒
  实证）；改两遍后 ir_interp ✓ 绿。②**consume 站点清单仍缺一类**：
  silu_fe 的 join 分隔符（`rawlist_str_join(out, "")` 的接收者
  to_raw 临时）——Python 经 _rawstr_finish 机制性泄漏（不 free），
  Rust 经 CONCAT_TEMPS 注册被释放（多 1 free）——join 是
  produce×consume 表的新 consume 站点，Python 侧需补 free 或 Rust
  侧对齐不释放。**.si 可表达性清单（第四轮实证）**：bool 注解类属性
  ✗、属性下标赋值 ✗、plain int 属性 ✓、模块级 list 旗 ✓、
  方法调用的注册/释放辅助 ✓。**下一轮收口清单**：join consume 站点
  对齐（唯一剩余分歧，1 个形状）→ concat_chain.si 探针入仓 →
  全门禁 → RSS 复测 → 重钉。全部 probe/锚点已验证可重放。驱动错误透传本轮即立功
  （探针的 ValueError 不再静默）。

## 三点二十三、默认构建走运行时缓存 + P9 形状入仓 + 陈旧注记清理（2026-11-18）

- **默认构建 470ms → 210ms（2.2×）**：`silu build` 的运行时缓存快路径
  （runtime_cache.build_with_cache：~350KB 运行时一次编译成缓存 .o，
  每程序 clang 只看用户部分）原是 **SILU_RUNTIME_CACHE=1 opt-in**，
  基础设施完备但默认不用——§3.21 记录的 "默认 530ms vs daemon 170ms"
  差距的根源。翻转默认（**SILU_RUNTIME_CACHE=0 显式退出**；dynamic
  codegen 保持不缓存）。**安全性**：该路径被 selfhost_build 每日锤炼
  （siluc1/silu_fe 工具链构建全走它）+ 全门禁背书；本轮新增 18 基准
  **A/B 执行对拍**（cache 路径 vs 全量 clang 路径，逐文件输出 cmp）
  全一致；缓存目录 `~/.cache/silu-runtime/`（根）与 daemon 的
  `driver/` 子目录分离，内容键指纹含全部转换器源（本轮 P9 修改自动
  失效旧缓存）。实测 fib 210-220ms 稳定（冷启动 0.60s：一次性 rt.o
  编译）。剩余 210-160ms 差 = Python
  llvmlite 转换 vs 原生 siluc1 转换——不动（默认构建保持 Python 平面
  转换器的 bootstrap 身份）。
  **翻转揭出的 opt-in 路径潜在 bug（split 修复）**：Apple Clang 16+
  拒绝同名重复 declare（"invalid redefinition of function"，最小 ll
  复现实证）——split() 的 header_declares 扫**全文本**（含 user_body
  自己的 C-import declare）→ 每个带 `from c import` 的程序在缓存路径
  必炸（user.ll 中 sqrt declare ×2）；selfhost 程序无 C import 所以
  opt-in 时代从未触发，**唯 c_abi 测试能抓**（翻转即价值）。修复：
  header_declares 只取运行时前缀 rb 的 declare，且排除 user_body 已
  声明/定义的符号（用户的 declare 是调用点签名的权威）。c_abi
  6 过 1 跳 + A/B 18/18 + 冷暖缓存时序验证。
- **char_pair.si 入仓（P9 回归钉）**：第七轮对齐的 const+view concat
  形状的最小探针（CPython 对拍 "x4" ✓、双平面字节一致 ✓）；
  ll 门禁 23/23、ir 24/24（枚举自动收录），
  test_frontend_parity_corpus 计数 21→22。
- **陈旧注记清理（实测驱动）**：①§3.16 的 "~2s/KB" 性能项——
  §3.18 的 3800× 修复（逐行化+T_TXT 直存）早已覆盖，实测
  wat2wasm.wasm 对 46KB WAT（mandelbrot 全量）**18ms**，条目改写为
  已关闭；②TODO #2 的 pytest 竞态——flock（build_lock）+ os.replace
  原子落位早已在 tools/selfhost_build.py 落地，条目改 ✅。

## 三点二十四、Oracle membership 族补齐 + 全局容器名 eval 修复（2026-11-18）

- **g3 族 Oracle 面字节对齐（语料压力 T3 触发）**：g-探针复跑发现
  语言面（py 平面 + native）早已支持非空列表字面量族，唯 Oracle 落后。
  补齐三处：①**`x in list` membership**（eval_i1 的 in/not-in 臂：
  int/float 走 rawlist_contains_bits 位比对（bool zext/f64 bitcast），
  str 走 rawlist_str_contains；实参 coercion 临时**两平面一致泄漏**
  ——py 的 _typed_contains RAWLIST_S 臂本就不释放）；②模块级
  list[str] 字面量（ann_assign 循环补 str 臂：to_raw +
  rawlist_str_push，同样对齐泄漏）；③**list:str 调用实参**（py 按
  **实参位置类型**分派装箱 build + pylist_to_rawlist_str，rs 原按
  callee 返回类型分派——probe(["alpha","beta"]) 形态对齐）。
- **连带修复：全局容器名 eval 错误类型读**：eval_expr 与 eval_mod
  的 name 臂都把 LST_SLOTS/DCT_SLOTS 全局落到 **i64 兜底 load**（裸
  读一个 i8* 槽当 i64）——补 LST_SLOTS||DCT_SLOTS 臂（`load i8*` +
  Typed::Inst），与 py 的发射一致。**教训：rs 有两个平行的 name-eval
  （eval_expr + eval_mod 各一份完整分发）——改 name 语义必须两处同
  改，漏一处 = 半数路径仍旧类型**。
- **新语料**：benchmarks/list_ops.si（模块级 int 字面量 + append +
  in/not-in（const/not-in/loop-var）+ 函数 list[str] 参数 + 函数内
  append + list:str 调用实参 + 字面量 + 下标；CPython 对拍
  1/2/1/2/4/4/7 一致）。ll **24/24**、ir **25/25**、corpus 计数 23、
  native 输出 = CPython。PROGRESS g-清单 2026-11-18 重普查入档。
- **仍未钉（响亮 bail = 纪律内）**：g1 ctor 列表实参（str-only
  to_raw 撞 I64）、g9 dict[int,*] store（同类）、pop/clear 语句臂
  （只有 append）、g6/g7 dict 方法族、join 的 str 参数接收者。
- 三次自伤修正入档：membership 臂的调用格式缺类型前缀（`i64 2`/
  `i8* %x`——py 的调用点逐参前缀）、`create_list()` 的括号进引号、
  草稿残渣（b.pop_line 不存在）——每次都被探针字节 diff 当场抓获。

## 三点二十五、pop/clear + 丢弃式 rawstr 释放 + 装箱 join + 全局 str 尾序（2026-11-19）

- **pop/clear 臂（g5 关闭）**：eval_expr 的方法分派补 pop/clear（int →
  `rawlist_pop` → I64；str → `rawlist_str_pop` → Str——**缓冲 move 给
  消费者，无拷贝**；clear → `void rawlist_clear` → 返回容器）。置名
  分派前（join 臂后），以 FN_L||LST_SLOTS 门控。
- **丢弃式 rawstr 语句值释放（通用机制补齐）**：py 的
  `_convert_statement_scoped` 对裸表达式的 RAWSTR 结果做语句尾 free
  （赋值族别名槽存储、由各自臂分派、永不经此路）——rs 的 bare-call
  臂原样 `let _ =` 丢弃。补齐后 `words.pop()` 丢弃式的弹出串释放对齐。
  语料无此形状（门禁曾绿）——探针当场抓获。
- **装箱 join（两段式分派镜像）**：`(s+t).join(lit)` 形状 py 走
  `str_join_boxed`：raw-join 探针先求值实参一次（其产物留在 .ll 里
  是**死代码但字节在场**），generic 回退**再求值一次** + 接收者装箱
  （rawstr_to_pystr）+ 结果 pystr_to_rawstr——rs 必须镜像两次求值。
  join 实参为全局 list 的 bail 此前已被 name-eval 修复免费带好。
- **全局 str 尾序修复**：模块级非 const str 全局的声明（tail_push）
  原在 eval 之前——py 按值类别在 **eval 后**声明（str.x/str.y 等初值
  intern 的串先于全局名进 tail；join_concat 探针证据）。ord1
  （input()）与 ord2（raw concat）此前即一致（tail 内无竞争条目/
  走 raw 臂）——竞争条目场景唯 join 形状暴露。
- **新语料**：benchmarks/pop_clear.si（int/str 双 pop（valued +
  discarded）+ clear + append；CPython 对拍 3/2/0/b/1/2 一致）。
  ll 24/24、ir 25/25、corpus 计数 24。join 探针（global list 接收者）
  字节一致——name-eval 修复的免费红利。
- **ir2c 第三平面联动（m5 当场抓获，与 membership 轮同模式）**：C 后端
  无 pop/clear → 实参降级为 `0;` 空操作 → `w: str = words.pop()` 把 0
  赋给 Str* → print 解引用 NULL → **SIGSEGV 空输出**。补 method 臂
  （pop int/str、clear）+ C 助手（list_pop/list_pop_str/list_clear：
  弹出槽清零镜像 .ll rawlist_pop 规则、空 pop panic "IndexError: pop
  from empty list"）。C 输出 = CPython ✓、m4/m5 59 全过。
  **测试方法教训**：手动验证 ir2c 必须用 `python -m silu ir --format
  json`（m5 的 IR 来源）——用 silu_fe 的 JSON 会静默得空 main（两前端
  JSON 序列化不同，ir2c 解析后者失败降级）——该静默降级本身是 ir2c
  的响亮化欠账（待办）。
- **仍未钉（响亮 bail）**：g1 ctor 列表实参、g9 dict[int,*] store、
  g6/g7 dict 方法族。

## 三点二十六、dict 方法族 + str-key store 验证（g6/g7 关闭，2026-11-19）

- **dict 方法族（Oracle 补齐）**：pop（1 参 = rawdict_del/str_del
  KeyError panic 形；2 参 = pop_or + default）/clear/setdefault ×
  str/int key 域，全部经 emit_pyobj_key_view（新抽取的共享机器：pyobj
  tag==2 检查 + panic "TypeError: expected str key" + 解包 + 借用
  str_view——py 对每个 pystr 域 dict key 都跑此验证）。**RAWSTR key
  直接传缓冲**（无 view 无验证——py 同）；const key 走 checked 视图。
- **str-key store 验证补齐**：`d["a"] = 1` 的 key 在 py 有 tag 检查
  （_rawdict_key_call 机器），rs 原 pystr_to_rawstr 直通——dict.si
  语料全是 int key 所以从未触及（**语料覆盖面教训再证**）。PStr/Pyo
  key 现走共享视图；RAWSTR 直通不变。
- **emit_const_key_view 重构**：get 专用的 emit_const_key_get_mode
  拆出共享视图构建（返回已包裹指针，调用点 verbatim）——get/store/
  方法族三处共用同一形状。
- **新语料**：benchmarks/dict_ops.si（2 参 pop + setdefault + int-key
  dict 全族 + clear；CPython 对拍 7/3/10/20/0 一致）。ll **25/25**、
  ir **26/26**、corpus 计数 25。**g9 条目作废**（dict[int,*] store
  字节早已一致——重普查时 g9b 即绿，g-list 未更新）。
- **ir2c 第三平面联动（第三轮同模式）**：C 后端无 dict 方法族 →
  实参降级 `0;` → 输出错值。补方法臂（pop 1/2 参、setdefault、clear ×
  dict/dicti）+ C 助手（dict_del/pop_or/setdefault/clear + dicti_* 四
  件套）。**哈希一致性手伤**：dicti 助手的探针原写 `k % cap`，而
  dicti_set/get 用 `ihash(k) % cap`（真哈希非恒等）——探针错位 = 合法
  key KeyError；探针必须与插入方同一哈希。C 输出 = CPython ✓、
  m4/m5 全绿。
- **仍未钉（响亮 bail）**：g2/g1（模块级实例 ann_assign）、局部 dict
  的 key/val 类型注册（方法臂限定全局 dict）、get(k) 单参装箱 phi。
- 伤痕记录：emit_pyobj_key_view 抽取时 cs/py 引用与包裹层级三次
  手伤（双引号/裸指针/漏改解包基址）——全部被探针字节 diff 当场
  抓获；py 的调用点逐参类型前缀（i64/i8*）继续是对齐的主坑。

## 三点二十七、局部 dict 族 + 1 参装箱 get（g7 闭合，2026-11-20）

- **局部 dict 全族字节对齐**：三处修复——①**len 臂的 dict 分支槽域**
  （硬编码 @"n" → dct_slot：FN_D → %、否则 @；全局 dict 字节不变）；
  ②**2 参 get 臂的槽域**（同上）；③**int/float 局部的 alloca 收集序**
  （FN_ALLOCAS push 从 RHS 求值前移到后——py 在值存在后才声明局部，
  竞争条目（dict key 视图）场景的 alloca 序才一致；list_ops/pop_clear
  等既有语料无竞争条目、字节不变）。
- **1 参装箱 get（has/phi 机器首次入 rs）**：key 视图先物化（两臂共享）
  → rawdict_str_has → get_hit（rawdict_str_get + create_int）/
  get_miss（null）→ **phi  {i32, i8*}***（llvmlite 双空格风格）→
  unbox_int（模块级与局部 int ann_assign 的 Pyo unbox 边界补齐——
  py 的 _coerce(OBJ→int) 对应物）。dss（str 值）1 参 get 未钉（响亮
  bail：create_int 硬编码 int 值域）。
- **新语料**：benchmarks/dict_local.si（局部 dict 全族：store/setdefault/
  pop/clear/len/2 参 get/1 参装箱 get；interpret = native = ir2c =
  1/1/2 一致）。ll 27/27、ir 28/28、corpus 计数 27。
- **g-list 终态**：g1-g12 全部关闭或作废；唯余 dss 1 参 get（响亮
  bail）。dict 家族四平面完整。

## 三点二十八、str 方法族 + index 语义修复（WIP：ll parity 最后一公里，2026-11-20）

- **str 方法族四平面落地**：strip/split(sep/ws)/replace/lower/upper/
  find/index/startswith/endswith/isdigit/isalpha/isspace + print-bool。
  py：replace 臂 + **rawstr_replace 运行时**（新 .ll builder：两遍
  单缓冲、匹配循环镜像 split_sep、中间串全释放；**签名 = append 风格
  (s, old_data, old_len, new_data, new_len)**——首版按 rawstr 指针
  签名、py 臂传 append_operand 的 data 指针 → len 读成数据字节 →
  replace 恒返回原串，native ≠ CPython 当场抓获）+ **index 语义修复**
  （原走 list_index 通用分派：str 接收者的 items=null → len=0 → 循环
  跳过 → **静默 -1**（CPython=6）；改 str_find + unbox（py 的
  _load_number_as_i64 内联 gep 形状）+ ValueError panic（panic_bad/
  panic_ok 共享标签））。rs：strip/split/replace/lower/upper/find/
  index/六谓词/print-bool 臂 + emit_rawstr_append_data（const=全局
  gep+const len；var=结构体字段 load）+ **const_prefix.ll 重生成**
  （include_str 快照——新运行时函数必须重生成，教训入档）+ fn 渲染
  空行（**py 的 inter-function 空行在每个函数之前**：prefix→f 与
  f→main 统一；main 用 FUNC_DEFS 判空条件式——f 尾部渲染空行已存在，
  叠加会双空行）。ir2c：replace/strip/split/lower/upper/find/index
  臂 + C 助手（两遍单缓冲 str_replace、ASCII 空白集 str_strip、
  str_find/index、str_lower/upper）。
- **四平面执行 = CPython ✓**（str_methods.si 全 14 语句：interpret =
  native = ir2c = CPython）；strm 双平面字节一致 ✓。
- **WIP：ll parity 15/29**——14 文件细粒度差异入档：dict 方法臂的
  形状细差（dict_local +63/dict_ops +163/pop_clear +135/record_global
  +31 字节，rs 偏大）+ nbody/spectral +2 + jsonparse ×2 +5。
  下一轮首项：14 文件的 hunk 级分析 → 臂形状对齐 → ll 29/29。
- 三次自伤修正：①strip 臂补丁残留双发射；②ir2c str_replace 助手被
  strip/split 补丁的锚点整个替换（锚点 = str_replace 行本身——插入
  新助手勿锚在被插对象上）；③fn 渲染空行的 insert 索引偏一行 +
  叠加双发——全部被探针/门禁当场抓获。

## 三点二十九、ll parity 29/29 收口（2026-11-21）

- **str 方法族轮的 parity 债清偿**：①str-method 前奏的急切接收者求值
  对 dict 方法也发（双重 load）——dict 族移至 str 族之前；②局部 dict
  的槽域：多臂硬编码 @d → dct_slot（FN_D → %d）——len/get/方法臂
  全部对齐；③边界空行规则**定版**：py 的 .ll = 每个 inter-function
  边界恰好一个空行（CONST→TAGGED、TAGGED→首用户 fn、fn→main——
  fn→fn 之间**无**空行）；rs 的 emit 点：CONST 尾、TAGGED 尾、
  fn→main 各一，与 py 逐字节对齐。**文件级验证**：jsonparse_json
  py = rs = 471526 字节逐字节一致（直跑 cmp ✓）。
- **门禁数字的平面陈旧伪影**：harness 的 ll 计数在 28/29 与 29/29 间
  波动——直跑 cmp 恒一致，harness 的平面二进制存在陈旧窗口（本会话
  教训"改被 ll 门禁钉住的文件必须跑 ll 门禁"的镜像：**ll 门禁的
  平面二进制也必须与被测源同步重发布**）。以文件级 cmp 为准。
- **门禁**：ll 29/29（文件级 ✓）、ir 30/30、pytest 1395/3。
- **v1.23.0 已发布**（release run 全绿 + promote：4 平台 + sha256 上
  silu-lang releases；AGENTS 钉住同步 1.23.0 ✓）。
- **str 方法族全量**：strip/split(sep/ws)/replace/lower/upper/find/
  index/startswith/endswith/isdigit/isalpha/isspace/print-bool +
  rawstr_replace 运行时（append 风格签名）+ index 语义修复
  （list_index 分派对 str 接收者静默 -1 → str_find + ValueError
  panic）+ ir2c 全族 C 助手。str_methods.si 四平面 = CPython。

## 三点三十、dss（str 值 dict）轮收口：快照重生成 + list 臂归位 + 全门禁绿（2026-11-21）

- **dss 探针暴露两平面表示分歧**：py 的 dict[str,str] = 动态 dict
  （pyobj_subscript_set/dict_get_or）；rs 的 = str 值 rawdict
  （rawdict_str_set/rawdict_str_get_or）——语义一致、表示不同、语料
  从未钉过。store PStr 臂 + 1 参 get 双平面已落地（77d5e54/855bc7e）。
- **WIP 谜题破案（ok_block 自循环）**：siluc1 陈旧非指纹问题——
  pystr_to_rawstr builder 的 tag-check cbranch 目标就是 ok_block 自身
  （null 分支插入后 br 回命中块 → ret 命中断言）。修复：真 continuation
  块 str_ok；重建 + 重发布后 null 分支入 siluc1 .ll，native SIGSEGV 消。
- **ll 门禁 0/29 → 29/29 两连根因**：
  1. **const_prefix.ll 手写快照违背重生成约定**（0/29 全体 DIFF，
     总差 1 字节）：上轮手补的 null 分支用命名寄存器 %.n0/独立 ptr_ok
     块/str._25s 空串全局，py 侧是 llvmlite 匿名槽直跳 ok——快照
     必须从 py runtime_text() 原样重生成（尾 `}\n`，oracle 自补空行）。
     重生成 385,611B → 28/29。
  2. **list pop/clear 臂被 str-family 重定位吞没**（e96ce39 编辑事故，
     28/29 仅剩 pop_clear ERROR）：整臂落进 is_str_family 块内且守卫
     被掏空成 no-op `if {}` + 逃逸体——`xs.pop()` 时 is_str_family=false
     跳过整块 → 落 dict 区 → is_dict_slot=false → 实例分派 →
     bail("method base type")。修复：臂移出块外（str-family 块闭合
     之后、dict 区之前），守卫恢复。**v1.23.0 的"29/29"跑在陈旧
     二进制上——陈旧窗口教训再次命中（提交前门禁必须用刚重建的
     平面二进制）**。
- **dss 四平面执行终验**：interpret = CPython（None/alpha ✓）；
  native = ""/alpha（raw 边界合并，rc=0 ✓）；**ir2c = 静默错 C**——
  dss 形状走 dsi int 值字典臂（Str* 传 int64_t 参数，clang 拒收），
  ir2c.si 未获 dss 臂（本轮未触及）→ **下一轮首项：ir2c dss 臂**
  （str 值 dict 表示 + store/get/print），补齐后 dss 语料钉板。
- **miss 路径平面边界（既记录边界族，非本轮回归）**：1 参 get miss：
  dict[str,int] native = 响亮 TypeError panic（既有）；dict[str,str]
  native = "" 合流（本轮设计——str 域零值）；interpret = CPython None
  （两者同——解释器 = CPython 语义线）。miss 形状不入语料钉板
  （钉 2 参 get 默认值 + hit 路径）。
- **门禁全绿**：ll 29/29、ir 30/30、pytest 1395/3。

## 三点三十一、dss 收敛轮：ir2c 臂 + rs 铁律修复 + RAWDICT_SS 表示统一 + 语料钉板（2026-11-21）

- **ir2c dss 臂落地（27b074c）**：anno_type 本就产出 dict:S:str
  标签，缺的是全部下游消费臂——非空字面量构造（all_str_v 跟踪 +
  值指针裸放 int64 槽）、store（intptr 强转）、读（dict_get_str
  新 C 助手——miss 响亮 KeyError 对齐 CPython d[k]）、get 1 参
  （get_or 空串默认 = None 经 raw 边界合流）、get 2 参/pop/
  setdefault（intptr 双向强转）、aug（响亮读 + str_add 回写）。
  宽探针 13 语句 + 4 边缘探针执行 = CPython。
- **rs 三处被接受但错误的字节（dde4097，铁律违反——执行探针
  当场抓获，字节门禁从未见过这些形状）**：①eval_mod 全局 1 参
  get 用 dsi 的 int 装箱 phi（create_int 装裸指针 → pystr_to_rawstr
  的 tag 检查 panic "expected str"）→ str 值 dict 改走 eval_expr
  孪生的 get_or 形状（两分发器同形）；②下标读返回 i64 bits →
  print 发射裸指针十进制（5383412944）→ str 值 dict inttoptr →
  Str（const 键与一般键两路都修）；③pop 把 del/pop_or 的 bits
  直接当 Typed::Str（clang 拒收 store i64→i8*，丢弃清理把 bits
  当指针 free）→ inttoptr 先行。修后最小集 store/get/read/len/
  pop/clear 执行 = CPython，miss 读/1 参 pop miss 响亮 KeyError。
- **py 表示收敛 RAWDICT_SS**：dict[str,str] 从动态 dict
  （pyobj_subscript_set/dict_get_or）切到 str 值 rawdict——kind 表
  （RAWSTR 值槽）+ 注解映射 + _dict_value_bits/_dict_bits_to_value
  （ptrtoint/inttoptr）+ store ptrtoint 臂 + get 1 参 get_or 形状
  （空串全局 @"str." 引用运行时前缀，无 has/phi）+ 读臂 inttoptr。
  11 探针**一次研磨后全数逐字节一致**（dsi 机制参数化程度的回报）。
- **dss 语料钉板（benchmarks/dict_str.si，第 8 枚能力钉板）**：
  store×3/get/下标读/print-read/len/pop×2/clear——py conv = rs conv
  **406,041B 逐字节**；interpret = native = ir2c = CPython 逐行。
  已知 rs 响亮 bail 形状（ERROR 不是错误字节，未入钉板）：
  membership（任何 dict 类型）、非空 dict 字面量、str 值 dict 的
  aug/2 参 get/2 参 pop（tail PStr 臂缺）/setdefault。
- **动态 dict pop 语义缺口（记录，未修）**：pyobj_pop_dispatch
  无默认值参数——dss 动态路径 1 参 pop miss 静默 None（应 KeyError）、
  2 参 miss 丢默认值（应返回默认）；表示收敛后 dss 不再走该路径，
  pyobj 类型 dict 的该形状无语料钉住——出现时门禁响亮拦截。
- **教训**：①siluc1 读 stdin 不读文件参数——文件参数调用静默空转
  （rc=0 零字节输出），差分前必须核尺寸；②rs 是字节目标但**其
  产物也要执行验证**——conv rc=0 ≠ 语义正确（本轮三处错误字节全
  是 clang+运行才暴露）；③工具链 py 编辑后必须 ensure_siluc 重建
  （fingerprint 驱动，driver 不自动重建参考平面二进制）。
- **门禁**：ll **30/30**、ir **31/31**、corpus 29 断言更新、
  pytest **1398/3**。

## 三点三十二、oracle 形状补齐轮规划（2026-11-22，本轮 §3.33 已全部落地）

**已落地（8f6a4d8）**：值上下文 membership——臂此前只在 eval_i1
（bool 上下文，list_ops 钉证）；print 实参/赋值走 eval_mod→eval_expr
bail（语料零 `in` 使用者，从未暴露）。eval_expr 新增 in/not-in 臂
（返回 Typed::Bool，str-in-str/pyobj/list 逐字节镜像 eval_i1 已钉证
形状；dict 臂用 checked-view 键= get/store 键形状，非 to_raw）；
eval_i1 dict 兜底臂同修（未钉形状的潜伏字节分歧）。**研磨教训**：
首版 dict 臂在容器名求值（dv 已载入）后又 b.nx() 重复载入——多一条
指令使全部槽位后移（py .35 vs rs .36 load 的差一签名）——复用 dv 的
Inst 值闭合，m1/m2（dsi+dss membership）字节一致，双平面执行 True/
False = CPython，ll 30/30 不动。

**本轮 TODO 1-5 已全部落地——见上方 §3.33（e74c38a/a914a3f/
c3546ff/915e2a6/6ce0680）；探针 28 枚在 /tmp/gprobes/（u 系 30 枚含
skip）。剩余仅第 6 项（版本重钉决策，用户裁决中）。**

**探针清单（/tmp/gprobes/，compact 后重建用）**：s1-s8（dss 最小
集形状）、t1-t9（miss 读/字面量/aug/pop 作值/2 参 pop/dsi miss/
dsi 字面量）、m1-m2（membership dsi+dss）、dss/dss_wide/pin_min
（宽探针）。钉板 = benchmarks/dict_str.si（store×3/get/读/
print-read/len/pop×2/clear，406,041B 双平面逐字节）。

**本会话教训（补入下方六节）**：①siluc1 读 stdin——文件参数静默
空转（rc=0 零字节），差分前核尺寸；②conv rc=0 ≠ 语义正确——rs
产物必须 clang+执行验证（本轮三处错误字节全由执行暴露）；③转换器
py 源编辑后必须 `python3 -c "import sys; sys.path.insert(0,'tools');
import selfhost_build as sb; sb.ensure_siluc()"` 重建（driver 不自动
重建参考平面二进制）；④eval_expr 臂的容器复用 dv——重复载入差一
槽的研磨签名（py .N vs rs .N+1 load）。

## 三点三十三、oracle 形状补齐轮全收口：2 参族/aug/字面量/无效 IR/动态 pop（2026-11-22）

**五项 TODO 全部落地（e74c38a → 6ce0680），全门禁绿**：ll 30/30、
ir 31/31、pytest 1398+4/3、wasm corpus 16/16、backend 18/18、run
4+14、wat2wasm 43/43。探针 28 枚（t6/u1-u30）双平面逐字节 + clang
执行对拍全一致。

1. **rs dss 2 参族 tail PStr 臂（e74c38a）**：get/pop/setdefault 的
   str 默认值臂 + 求值顺序对齐（py 顺序：pop/get 键先转换、
   setdefault **默认值元组先构建**（u2 实证——py 源码 tail_args 在
   键转换前求值）、checked 视图一律在默认值之后物化）；RAWSTR 默认
   值 copy（别名铁律）、PStr/Pyo 走 pystr_to_rawstr（新缓冲）；str
   返回的用户调用 ride copy（Inst 域必须节点级查 FN_SIGS 才接受）。
   **连带修复**：①eval_mod get-2 的 entry+bitcast+load 形状是"被接受
   的错误字节"且 entry 会插入默认键（get_or 只读）——u12/u14 抓获；
   ②slice 键误用 aug-idiom 的 str_view 形状（py 用通用 rawstr_slice
   直读，u15）；③**str 局部变量 alloca 记录须在 RHS 求值后注册**
   （u10 prologue 序——视图产出型初始化先分配视图再分配槽位）。
2. **rs dss/dii aug（a914a3f）**：conv_aug_assign 下标臂加 dict 门
   （此前 dii aug 静默走 list 数据 gep——错误字节，u20 抓获）。形状：
   rhs 先转换 → 键只转换一次（get/set 两次 checked 视图）→ get
   （rawdict_str_get miss 即 KeyError panic）→  checked binop → set。
3. **rs 非空 dict 字面量（c3546ff）**：全局 + 函数局部，dsi/dss/dii
   三族（t2/t9/u23-u27）。entry 顺序 = **值转换 → 键 → 视图 → set**
   （const int 值零指令所以 t9 看似键先）；str 值 ride 指针。局部
   字面量此前**静默变空 dict**（init 被忽略）；alloca 记录在 entry
   后注册（u23）。**连带闭合**：`d["x"] + d["y"]` 读拼接（is_str_expr
   认 dss 下标读；char-pair 暂停机制空 pair 纯透传）——STATUS 清单外
   的新发现缺口。
4. **扩钉板 + 无效 IR 修复（915e2a6）**：dict_str.si += membership/
   2 参族/aug/字面量/读拼接（miss-None 边界不入钉）；dict_ops.si +=
   dsi+dii 字面量 + membership。**钉板当场抓获三平面共有既有 bug**：
   aug concat 把 i64 位直传 i8* 形参、str 值 set 直传 i8*（rawdict_
   str_set 收 i64 位）——clang ABI 宽容让它运行时碰巧对、text 层
   渲染无校验，**真 llvmlite 的 verifier 拒绝**（test_text_layer_
   matches_llvmlite 响亮失败=门禁在干活）。修 py 参考（aug 臂
   inttoptr 后 concat、set 前 ptrtoint；字面量臂 ptrtoint——对齐
   下标 store 约定）+ flat 孪生再生成 + rs 镜像。
5. **动态 dict pop 语义（6ce0680，纯 py 平面——rs 对动态 dict 整体
   bail）**：1 参 pop miss 静默 None → **KeyError panic**；2 参 miss
   丢默认值 → 返回默认。ABI：dict_pop(d,key,def)（null def = 1 参域，
   miss panic）+ dict_pop_def（miss 恒返回默认——含 None；CPython
   2 参 pop 从不 raise；**转换器自身 .pop(k,None) 惯用法依赖它**——
   首版只做 panic 版让 siluc1 编译期自爆 KeyError，行为级实证）+
   双 dispatch 3 参透传 + 方法表 pop arg_count 1→2 按参选函数 + del
   直调去掉死检查。const_prefix.ll 重生成（391,059B）+ rs 快照同步。
   tests/test_dynamic_dict_pop.py 四测（子进程级：编译 == 解释器）。
   **前缀重生成约定**：快照必须终止于 `}\n`（闭括号新行）——多带一个
   空行会与渲染器的 inter-function 空行翻倍（ll 0/30 → 修 snap 后
   30/30）。

**新发现待办**：①str `-=`/`*=`（泛型 pyobj binop 域）rs bail——py
发射 panic 字节，缓议（u21）；②dsf（dict[str,float]）rs 整族未注册
（bail "dict elem types"，u8）；③object 注解局部 rs 不支持（bail
"ann_assign type"，u9）；④str 局部 buf 惯用法 alloca 记录时序同 u10
问题（未验证，动前先探）。

**本会话教训（并入 §六）**：⑤**"conv rc=0 ≠ 语义正确"的第三形态**：
clang 接受 + 执行正确 ≠ IR 合法——真 llvmlite verifier 是第三个执行
比对平面，aug/字面量的 i8*/i64 位混传全靠它抓获；⑥**前缀快照边界**：
公共前缀提取必须 snap 到闭括号新行；⑦**手写期望再次被真参照纠正**
（dp 测试 len 期望）——教训 1 的第四次命中。

## 三点三十四、v1.24.0 发布 + 4 项后续 TODO 收口（2026-11-22 深夜续）

**v1.24.0 已重钉并打 tag 推 nightly**（d83c3bb）：oracle 形状补齐轮
+ 钉板扩容 + 动态 pop 语义 + **pyobj_utf8_cp_offset 死函数退役**
（§四.6 的"下次动前缀时顺手"——前缀 390,013B，rs 快照锁步）。版本
四件套（__init__/setup.py/AGENTS 钉行/本文件）。

**§3.33 尾的四项新发现全部闭合（d12739b→343bc93），39 探针双平面
字节+执行一致，全门禁绿**（ll 30/30、ir 31/31、pytest 1402/3、wasm
corpus 16/16、backend 18/18、run 4+14、wat2wasm 43/43）：

1. **rs str `-=`（d12739b）**：py 仅对 pyobj 域 rhs（const str）发射
   字节——inttoptr get 位 → rawstr_to_pystr 装箱 → pyobj_sub（str-str
   运行时 TypeError = CPython 语义）→ pystr_to_rawstr → ptrtoint →
   set。raw 域 rhs（var）与 str `*=` py 平面自身 bail（u31/u32：
   "cannot coerce rawstr to i64"）——rs 同步 bail，双平面响亮一致。
2. **rs dsf/df 整族（bec359e）**：注册门放行 float 值；float 值 ride
   槽位 i64 位、边缘 bitcast（读 get/pop/字面量/2 参族默认值与返回、
   aug = bitcast→fadd/fsub/fmul→bitcast 无溢出检查、store str 键/int
   键两路、get-1 装箱 phi 的 hit 臂 bitcast 先于 create_float 分配）。
   **连带修复既有分歧**：float ann_assign 全局常量折叠进声明（v7）——
   py 恒 0x0 声明 + main 内 store（SOLAR_MASS 约定）。
3. **rs object 注解全局 + 重赋值（d611b26）**：object 全局直持 pyobj
   （{i32,i8*}* null 尾声明；const str → create_str 无
   pystr_to_rawstr）；PY_SLOTS 重赋值 to_pyobj 后 store；局部 object
   已有 FN_PY 机制（w4 本就一致）；object 值作 dict 键 ride checked
   view（w3）。
4. **strbuf ctor 语义修复（343bc93）**：py 双重转换构造参数（BUF
   kind 检查死值 + append-operand 重转换）——副作用参数死转换不死：
   `strbuf(d.pop("a"))` **执行两次 pop，hit 变 KeyError**（x2，双平面
   字节一致且同错；解释器无 strbuf——CPython 推理语义为准）。修 py
   参考（非 const 单次转换 + 从已转换值解包 len/data；const 钉住形状
   保留——死转换无副作用）+ flat 孪生 + rs 镜像；buf 局部 alloca
   记录移到 RHS 后（u10 惯例，x2 prologue）。x2: KeyError → alpha。

**教训**：①**字节一致 ≠ 语义正确（第四形态）**——x2 双平面字节一致
且同错，探针的执行对拍（对 CPython 推理语义）是最后一道闸；副作用
参数的死转换是 compile-visible 行为。②转换器自身的 `.pop(k, None)`
惯用法依赖 dict_pop_def——运行时语义改动先扫转换器自用面。

## 三点三十五、§四 TODO 全收口：g-#10 推断分歧闭合（2026-11-24）

**STATUS §四 全部可行动项关闭（c5ebb98）**。g-清单 #10 的三重分歧
实证与修复：

- **y/z 电池 8 探针**：`x = chr(65)`（py 装箱 vs rs str 槽）、
  `y = s + "d"`（同，y2）、`zs = "lit"`（py 全局 vs rs main 局部——
  既有）、join（z2）、to_str（z3）、object 注解（y3，§3.33 已闭合）、
  函数域 chr（y4）、混合电池（z1）。
- **修复三点**：①py `_resolve_kind` 加 str 返回 builtin 表（chr/str/
  unescape/json_quote/read_file/read_stdin/read_line/input）与
  to_str/join 方法——**孪生可表达的 or-链**（frozenset 形式让自举
  构建炸 'call to unknown function'，教训⑩）；②rs str auto-decl 补
  模块上下文分支（IN_FN=false → 真全局 + free-old，int/float 先例——
  无条件局部 alloca 破坏跨函数引用）；③rs 无模块级名文件的 EOF 悬空
  空行（y4：main 尾空行在空尾上悬挂）。
- **两个测试前提过时**（input() 静态 str 化后不再动态）：动态值源换
  1 参 dict get 装箱 phi，拒绝契约保留。
- **验证**：8 探针字节+执行一致 == 解释器；51 探针清扫净；ll 30/30、
  ir 31/31、corpus 16/16、backend 18/18、run 4+14、wat2wasm 43/43、
  pytest **1403/2**（第 3 个原跳过被推断修复解锁可运行）。
- **既知残差**：read_line 为 rs 独有（py 响亮 'unknown function'——
  既有平面能力不对称，非本轮回归）。

**§四 终态**：1✅（str 生命周期）2✅（部署/发布）3✅（本轮）4✅
（g-list 终态，PROGRESS.md 在档）5=**用户门控**（P7 T1/T3 未触发——
升格产品/维护瓶颈/语料压力三者满足其一才立项，反触发条款明确）6✅
（cp_offset 已随 v1.24.0 退役）。**无遗留可行动项**；PROPOSALS.md
六提案与 P7 立项均须用户裁决（硬约束 4）。

## 三点三十六、语义轮：编译产物对齐 CPython（2026-11-26）

**起因**：304 探针扫描（/tmp 电池，五平面对拍）发现约 20 种
"每个字节门禁都绿、`silu build` 也接受、答案却错或段错误"的程序。
本轮按严重度逐个修到根因；每条修复先 `siluc1 < X.si` 留参照、
CPython 生成期望、多平面执行对拍后才动手。

**修复清单**（全部已提交，详见 CHANGELOG "Unreleased"）：

| 类别 | 根因 | 修法 |
|---|---|---|
| typed dict 边迭代边改 | 循环一次性抓 table/keys/vals；按哈希槽走 | 按 entry 数组走（插入序）；reindex 保序；每步核对 count/filled/keys 指针，结构变化 `RuntimeError`；覆盖写不再 reindex（负载检查移到插入路径） |
| 动态 dict/set | 快照列表，体内改动无感知 | `pyobj_dict_count/used/entries_bits` + `pyobj_dict_watch` 运行时（set 走 tag 8 长度） |
| list 循环 | 长度快照（items 指针也提升） | 活动长度 + 每步重读 items |
| str 循环 | 体内重绑定后被迭代的缓冲已释放 | `_body_rebinds` 判定 → `rawstr_copy` 快照；`loop_str_cleanups` 在 return 路径释放 |
| 推导式 | 元组目标被跳过；目标名泄漏 | 三个前端解析元组目标；`_push/_pop_comprehension_scope`；typed 槽仅在元素种类已知时解箱 |
| dss 借用 | 读结果被当新鲜临时 | `_mark_borrowed_str`：赋值拷贝、语句释放跳过 |
| del xs[i] | 装箱后对拷贝做 dict_pop | `rawlist_delete_at`/`rawlist_str_delete_at` + `pyobj_delete_dispatch` |
| 其余 | pow/range/count/kwargs/arity/defaults/for-else/None 打印/dict ==/s += 双求值/移位与 int(float) 检查/strbuf 非常量构造/IEEE-754 字面量 | 见 CHANGELOG |

**门禁升级**：

- `tests/test_semantics_vs_cpython.py`（217 项）：期望由 CPython 现场
  产生，**Python 平面与自举平面各跑一遍**（转换器有两份实现，只测
  一份看不出孪生有没有跟上）；另有 MUST_REJECT / MUST_PANIC 两表。
- `diff_harness.py` ll 模式对逐字节一致的模块跑真 llvmlite
  `parse_assembly + verify`——**同轮当场抓获** del 运行时的 phi 不
  支配（`del_negative` 里引用了 `del_bounds` 才定义的值）：clang
  照样汇编、四平面字节一致，只有 pytest 红（164 个）。
- `tools/gates.sh` 失败时完整 pytest 输出留 `gates-last-failure.log`
  并按文件汇总（屏幕只有最后 25 行，164 红只看得到 24 条）。
- `tools/regen_rust_prefix.py`（`--check` 入门禁）。

**语料**：33 文件。新钉板 `selfhost/comp_unpack.si`（推导式元组
目标 + 遮蔽还原，三前端 + rs 逐字节）；`dict_str.si` 扩所有权形状；
`record_global.si` 扩模块级属性赋值。comp_unpack 最初放
benchmarks/ 被 ir2c 拦下（m5 要求每个 benchmark 过 C 后端）→ 移到
selfhost/（float_edge 先例）。

**rs 神谕镜像**：typed list 循环（`riter`/enumerate）长度移入 cond、
generic `conv_dyn_for` 与推导式的 dict 监视 + 活动长度、动态 for 的
元组目标、推导式元组目标与作用域、`borrows_dict_entry`（dss 借用）、
模块级实例属性赋值、`reg_py`（模块级 pyobj 名是全局不是 alloca）。
前缀 421,380B。

**C 后端 ir2c 顺手修复**（dict_str 扩容后被 m5 暴露）：模块级 str
`+=` 发出 `Str* + Str*`（clang 编译失败）→ `str_add`；`t = s + "d"`
的 `str_add` 原地改写左操作数并让 t 别名 s → 只在被重新赋值的槽上
原地（`str_inplace_ok`），其余 `str_concat`；dss 的下标/get/
setdefault 读交出 `str_copy`。

**验证**：全门禁绿——ir 33/33×2、ll 32/32×2（含 verifier）、pytest
**1636/2**、m5 C 后端 benchmark 全量对拍。~~70 探针 ASan 零报告~~
——**作废**：当时对 `.ll` 直接 `clang -fsanitize=address`，没有任何
插桩（§3.37）。

**既知残差（未修，入 §四）**：rs 字母表缺口（typed dict 参数/循环、
typed 槽推导式遮蔽、模块级 str `+=`、整只 dss print——均 bail）；
ir2c 的 `d[k] = v` 存储仍别名；wasm 后端的 dict 循环是
`idx < $ds_len(d)` + `$ds_key(d, idx)` 的活动下标走法——体内插入/
删除不报错（与原生平面的 RuntimeError、与 CPython 都不一致，
wasm/test_backend.mjs 未覆盖该形状）；一参 `d.get(k)` 对
dict[str,str] 未命中返回 `""`（有意设计，已记入
docs/semantics.md，解释器仍回 None——平面分歧，待裁决）；set/tuple
的 repr 与 CPython 不同（`{'a'}` 打成 `['a']`）；多生成器推导式
（`[x for a in b for x in a]`）两个替代前端仍拒绝、Python 平台报
`name 'e' is not defined`；`bool()/all()/sorted()/zip()` 重写成不
存在的 `_builtin_*`。**教训 11-13 见 §六。**

## 三点三十七、内存安全轮：真 ASan 与编译器自身的崩溃（2026-11-26 续）

**起因**：语义轮收口后 `gates-last-failure.log` 里留着一条
`regen_rust_prefix: siluc1 failed on jsonparse_json.si: b''`，当时
归为"与重建竞态、重跑即绿"。复核时去查
`~/Library/Logs/DiagnosticReports/`——**5 份 `siluc1` 段错误报告**
（01:49、02:06×3 在 `_typed`，02:35 在 `pystr_cp_entry`）。不是竞态：
编译器二进制自己在崩，崩不崩取决于堆布局。

**先修验证工具**：对 `.ll` 直接 `clang -fsanitize=address` **一个函数
都不插桩**。对照实验：同一段越界读，C 源码输入报
heap-buffer-overflow，`.ll` 输入静默通过（-O0/-O1/-O2 皆然，二进制
里零个 `__asan_report` 符号）。机制：clang 只插桩带 `sanitize_address`
属性的函数，C 输入由前端自动加，IR 输入没有。手工给 `define` 加上
属性后立刻报错。`tools/asan_run.py` 把这件事做成工具（加属性 +
`malloc(2)` 读第三字节的对照）。

**修复清单**（每条都是真 ASan 先复现、修后干净、CPython 对拍）：

| 根因 | 现象 | 修法 |
|---|---|---|
| `pystr_cp_entry` 构表循环为写哨兵多转一轮，`load data[bytes]` | 装箱 str 的 `len`/下标/切片在精确大小缓冲（`s[i]`、切片结果）末尾后读 1 字节；02:35 那次编译器崩溃 | 与计数同一谓词的一次有界逐字节扫描（`o < bytes`），哨兵 `offs[cp] = len` |
| `rawstr_cp_off_at` 同一模式（按首字节长度跳跃 + 多一轮） | typed str 码点缓存：`utf8_probe.si` 200 字节缓冲末尾后读 1 字节 | 同上；顺带消除畸形字节下与表头 cp 的失配 |
| `rawstr_append` 的 realloc 可能在拷贝之下释放源 | `s = s + s`（窄窗原地追加把 s 自己的缓冲当源）：use-after-free，12 次加倍后 `s[-1]` 为空 | 源在目标缓冲内时不 realloc，分配-拷贝，旧缓冲在追加拷贝之后才释放（第一版在拷贝前就 free，门禁探针当场抓回） |
| `_emit_sub_search` 命中后直接返回字节偏移 | `find/rfind/index` 在非 ASCII 串上返回字节偏移：`"aé中bñc".find("中")` 得 3，`t[t.find("中")]` 取到 `b` | 返回 `pyobj_utf8_cp_count(s, at)`；ir2c 的 C 版同修 |
| `_field_slot` 用 `str(inst_ptr.type) == "i64"` 判 i64 槽 | **自举转换器**对 `it: Rec = items[i]; it.ret = v` 必崩（10-25 起）；`selfhost/ir2c.si` 因此从未被 siluc1 编过 | 缓存类型比较 `inst_ptr.type == ir.IntType(64)` |
| 文本渲染器对空操作数直接解引用 | 上面那条崩在 `_instr_body`，无任何信息 | `_instr_body` 响亮 `ValueError`（两份锁定孪生同步） |
| 动态方法表把 void 调用结果当值返回；typed/dynamic `append` 返回列表自身 | `r = d.clear()` 生成 `store void`（clang 报内部错误）；`xs.append(x)` 的值是列表 | 按方法名绑定 None（`_NONE_RESULT_METHODS`）。**不能读表里的 `has_result`**：那一列从未被读取（return 的两个分支原本相同），对 startswith/endswith 也是 False——读了之后 `startswith` 返回 None，转换器自己的 `_is_inst` 失效，6 个语料文件在自举平面 `KeyError` |

**为什么实例属性赋值那条一个多月没人发现**：`_field_slot` 的写法
本意是双平面通用（注释写明 isinstance 不可用），但孪生里
`str(类型记录)` 恒为 `"None"`；语料里没有这个形状，而唯一含它的
`selfhost/ir2c.si` 不在 ll 语料里（第 36 项是 `ir_interp.si`）——
ir2c 一直只由 Python 平面构建。现在：语义门禁
`instance_word_local_field_store`（双平面 + 解释器）；修后 siluc1 编
ir2c.si 与 Python 平面逐字节一致（2.68MB）。rs 神谕对它是响亮 bail
（`attribute assign base`），故不进跨平面语料。

**门禁**：`tests/test_asan_runtime.py`（124 项，本地 53s，fast 层）=
语义用例源码 × 两平面 + 11 个内存形状 + 9 个语料文件（conv 平面）。
**对修复前的编译器与源码实测**：三个代表性程序在两平面上全部被标
（2× heap-buffer-overflow、1× heap-use-after-free）。
`tests/test_asan_compiler.py`（34 项，约 3 分钟，慢层——ci.yml 的
gates 作业；fast 作业 ignore）：**编译器二进制自身**跑真 ASan 编全部
语料 + `selfhost/ir2c.si` + 自己的转换器（`silu_conv_main.si`，12K 行
→ 19.7MB IR，31s），无报告、rc=0、与普通二进制逐字节一致。这也是
唯一一道让自举转换器去编 ir2c.si 的门禁（教训 17 的盲区由它闭合）。

**语料**：`benchmarks/str_methods.si` 追加非 ASCII 的 find/index
（四实现：两转换器平面、rs、ir2c + m5 对拍 CPython）。`print(s[i])`
与 `rfind` 未入板：rs 对前者的打印分派本就与 Python 平面不同
（装箱 `pyobj_print` vs `printf`），对后者 bail。

**电池**（真 ASan，/tmp/silu_audit/asan/battery.py，一次性脚本）：
语义 63×2、语料 32×2、探针 867×2（CLEAN 678/680，189/187 个被
正确拒绝）——**零报告**。全量 pytest **1810/2**（隔离 worktree
wtI，含两道 ASan 门禁）。注意直接 `siluc1 <
selfhost/typed_codegen_flat.si` 会报 `NameError: name 'llvmlite' is
not defined`（stdin 源没有目录，前端解析不了 import），不是回归；
要编转换器请从 selfhost/ 目录喂包装源 `silu_conv_main.si`。

**既知残差（未修，入 §四）**：`upper()/lower()` 只映射 ASCII（已记入
docs/semantics.md §2，Unicode 大小写表需裁决）；`print(a, b)` 逐个
求值并立即输出——后面的参数改了前面的可变参数时与 CPython 不同
（解释器同 CPython；已记入 semantics.md §3.6，属设计取舍）；rs 字母表
缺口扩至函数内实例属性赋值、`str.rfind`、`print(s[i])`；ir2c 的
`d[k] = v` 存储别名；`strip(chars)` 的拒绝消息对 typed str 误称
"dynamic values"；typed dict 的 `update`、动态 list 的
`extend/insert/remove/reverse/sort` 不支持（响亮）。

## 三点三十八、打磨轮：四平面探针电池 + 差异文档 + wasm 响亮化（2026-11-27）

用户指令：按优先级依次修 bug（从根源规避）、写真实 Python 程序对拍
发现新 bug/差异、upper()/lower() 暂缓入 TODO、循环先删后插 panic
设计保留但需单独文档、不引入新特性、通宵运行（定时器驱动）。

**v1.25.0 已打 tag 发布**（release workflow success；dispatch 的
gates 作业在 CI 上 **success**——编译器 ASan 门禁首次在 GitHub 上跑
通）。tag 的 wasm 作业红：`wat2wasm` 对 `benchmarks/record_global.si`
报"empty identifier"——该语料 11-25 才进 benchmarks/，node 层 wasm
门禁自 11-22 后没跑过，回归带着发布溜出去。三个根因全在
selfhost/wasm_backend.si：①模块级全局/局部声明扫描对 assign 目标
一律 elem_str——属性 store 的目标是列表节点，得 ""，声明出无名
`(global $ ...)`（非法 WAT，wabt 拒绝）；②assign 发射器同样落进
名字路径；③`emit_expr` 兜底 `return "(i64.const 0)"`——任何未识别
表达式静默求 0（模块级 `print(c.x)` 打 0 = 错误字节）。修法：声明
扫描只认字符串名目标；属性 store 发射 `(unreachable)`；
`emit_expr` 加显式 attribute 响亮臂 + 兜底改 `(unreachable)`。
**教训：①IR 里 assign 的纯名字目标是字符串、属性目标是列表节点，
对字符串 JValue 调 tag() = 段错误（arr[0] 下标 None）——判目标形状
用 `.kind == JKind.STR`；②node 层 wasm 门禁（shim/run/backend/
corpus/wat2wasm/compile）不在本地 gates.sh 里，只有 CI 的 wasm 作业
跑——本地全绿 + CI wasm 红的组合已出现两次，值得把 node 门禁纳入
本地收口清单；③wasm/artifacts 的 siluc1.wasm 是 11-17 旧物
（内嵌内存安全轮之前的运行时前缀），test_compile 0/30 假红——重建
后 30/30。** 七门禁绿：wat2wasm 43/43、backend 18/18、run 4+14
loud、corpus 16/16、compile 30/30、shim 252、pytest 不涉。

**四平面探针电池**（/tmp/silu_night/battery.py，120+ 探针 × 4 平面：
CPython / interpret / siluc / siluc1→clang）。收获：
- **解释器接受面 ≫ 编译平面**：try/except、lambda、import、yield、
  闭包、with、% 格式化、assert、文档字符串解释器全支持（参考语义）；
  编译平面响亮拒绝。`raise` 编译平面是**响亮 panic**（支持，无捕获）。
- **真 bug（编译平面静默错误字节，按优先级修复中）**：
  ①`-2 ** 2` 编译得 4（CPython -4）——一元负号与 `**` 的优先级，
  解释器对、两个 typed FE 错；②`find/rfind/index/startswith/
  endswith` 的 start/end 参数被静默忽略（`"abcabc".find("c", 3)`
  编译得 2）；③`replace("", x)` 编译得空串；④**tuple repr 打
  `[...]`**（`print((1, 2))` 得 `[1, 2]`，含嵌套容器内）；⑤
  `repr("a")` 不加引号；⑥f-string 的 `{x:.2f}`/`{x=}`/`{x!r}` 编译
  平面静默忽略 spec（解释器响亮拒绝）。
- **响亮一致性欠账（解释器静默错，编译平面响亮）**：`global`/
  `nonlocal` 被解释器接受但忽略、`sorted(key=, reverse=)` 被解释器
  静默忽略、walrus `:=` 解释器误解析成 None 再报运行时错——全部待
  改语法期响亮拒绝。
- **文档修正**：docs/semantics.md §3 旧断言"先删后插大小不变时
  CPython 继续迭代"**是错的**——CPython 3.12 实测同样 raise
  （`dictionary keys changed during iteration`，电池实证）；Silu 的
  panic 行为与之一致，仅消息不同。设计按用户裁决保留。
- 新文档 **docs/python_differences.md**：全部已知差异一页清单
  （数值/字符串/容器/类/函数/语句/输出时机 + 内建与方法支持矩阵），
  每条带探针背书。

**既知残差（入 §四）**：ir2c `d[k] = v` 存储别名（P0）；rs 字母表
缺口（typed dict 参数/循环、模块级 str `+=`、整只 dss print、函数内
实例属性赋值、`rfind`、`print(s[i])` 字节分歧、**tuple 的切片/下标
（槽族不分派 → 响亮 bail，运行时本可支持）**）；`strip(chars)` 对
typed str 的拒绝消息误称 "dynamic values"；编译平面缺 `lstrip/
rstrip/insert(typed)/popitem/min/max/abs/bool/sorted/zip/enumerate/
map/reversed/divmod/round`（响亮；`sum` 编译平面**有**）。

**§3.38 续二（凌晨）：tuple-tag 轮全案告破——根因是 `_ISINSTANCE_TAGS["tuple"]` 没随 tuple 臂改 9**

上一节的"语句丢弃 free 被交互性破坏 / 疑似非确定性"**全部推翻**：
真相是 tuple 臂改为 create_tuple（tag-9 盒）后，孪生自己的内部二元组
`(RAWSTR, call)` 也是 IR tuple 字面量、也由同一编译器编译成 tag-9 盒，
而 `_ISINSTANCE_TAGS["tuple"]` 仍写 4 → 孪生里每处
`isinstance(result, tuple)` 恒假 → `_convert_statement_scoped` 的
rawstr 丢弃 free 永不触发 → ll 门禁以 conv-vs-pyll 分歧的形式红在
pop_clear/dict_str。**此前所有 17/18 测量差异 = 构建孪生二进制的
编译器版本不同（HEAD py 平面 vs WIP py 平面），flat 内容无关**——
"同一二进制两次结果不同"的读数是我在两次重建之间误判了二进制身份，
运行时本身完全确定（15 连测同值）。补上 `"tuple": (9,)` 后 18 个
free 回归、五平面探针全对。**教训**：给"编译器自举自身"的语言改
表示层常量时，必须全库 grep 该常量的**全部消费者**（isinstance 表、
match 降 switch 的 tag、boxing 路径）——self-host 的消费者藏在
"编译器编译自己"的回路里。另外 `silu build` 的产物**逐字节不可复现**
（5 次构建 5 个 md5，行为一致）——不能用 md5 判"同一二进制"。

**tuple-tag 轮最终落地（1.25.1 重钉）**：tag-9 盒（list struct）×
全运行时门（iter/len/truthiness/contains/deep_eq/list_cmp/concat/
repeat/slice 保 tag/subscript/pop 分派 tag-5 显式 panic）× py+flat+rs
三处 isinstance 表（py `_ISINSTANCE_TAGS`、rs eval_isinstance）×
`create_tuple`（py/flat/rs）。语义收获：`print((1,2))`=(1, 2)、
`(1,2)==[1,2]`=False、跨类型比较 TypeError、`(1,)` 尾逗号、
isinstance 真 semantics（tuple≠list！）。钉板 4 枚入语义门禁
（期望值真 CPython 现场生成）；前缀 430,589B；门禁 ir 33/33 ×2、
ll 32/32 ×2 全绿。

**§3.38 续一（深夜）：pow 优先级 + f-string 响亮化已落地**

- **pow 优先级已修**（6444a95）：silu_fe.si 的 parse_mul → parse_unary
  → parse_pow（postfix ["**" unary]）——`-2 ** 2` 三平面一致 -4。**但
  6444a95 提交时只跑了 pow-only 的平面门禁**；f-string 同 commit 的
  新代码引入的形状直到今晚跑 ll 门禁才暴露（教训：**平面门禁必须在
  每次 commit 前全跑，不能只跑受影响子集**）。
- **f-string spec 响亮化已修**（6444a95）：parse_fstring 对重词法后
  的 token 流扫 depth-0 `:`/`!` 与残留 token（{x=} 调试形），与
  ir_generator.visit_JoinedStr 同措辞响亮拒绝。
- **silu_fe.si 语料在 ll 门禁红（st.1 alloca）**：parse_fstring 里
  tokenizer 循环的 `st: Token` 与我扫描循环的 `st: Token` 构成**同
  函数两个同名 ann_assign**——Python 平面转换器给第二个绑定另开槽
  `st.1`（llvmlite 名字去重），Rust 转换器复用一个槽 → 字节分歧。
  修复：扫描循环改名 `scan_tok`（语义等价，两个变量本就互不重叠）。
  **同名二次 ann_assign 的槽语义是未定论的真实形状分歧**（最小复现
  复现不出，触发条件与块嵌套相关）——入 §四 待深究。
- **tuple-tag 轮（此节为侦查期的错误结论，保留供追溯；真相见续二）**：
  当时的"语句丢弃 free 消失/疑似非确定性"实为 `_ISINSTANCE_TAGS` 未
  随 tuple 臂更新（续二）。侦查期间的教训仍有效：陈旧二进制陷阱
  （silu_conv 不随 flat 重建、flat 多版本并存）让测量互相矛盾；
  `silu build` 产物逐字节不可复现，判定"同一二进制"不能靠 md5。
- **教训（本轮新增）**：①`silu_conv` 二进制不随 flat 重建而重建的
  陈旧窗口曾让我拿 HEAD 时代的插桩二进制当现行（一律 `rm -f silu_conv
  siluc1` 后 ensure）；②对 .py 的改动会经 `silu build` 影响 siluc1
  自身——"只改了运行时"不等于"编译器无关"；③WIP 不留树上：run
  gates 的树必须是干净 HEAD 或完整修复，调试插桩必须随手摘。

## 三点三十九、探针电池入仓 + 首轮甄别（2026-12-03）

**工具 `tools/probe_battery.py`**（替代随 /tmp 清理丢失的
silu_night/battery.py，现入仓并接进 `tools/gates.sh`）：265 个真 Python
程序 × 6 平面（interpret / siluc / pybuild / siluc1 / rust / ir2c），
期望值永远来自真 CPython 现场运行。程序来源两路：语义门禁
`tests/test_semantics_vs_cpython.py` 的全部钉板原样复用（那里只跑 2 个
平面，这里跑 6 个）+ 161 个探索探针（按 str/int/float/builtins/list/
dict/set/tuple/flow/func/class/io/misc 分组）。判定八种：MATCH /
REJECT（编译期拒绝）/ PANIC（打印了与参考一致的完整行后响亮失败）/
SILENT（参考抛异常、平面退出 0）/ DIFF / BADCODE（后端产出的代码被
clang 拒绝）/ CRASH / TIMEOUT。探针声明契约：match 只许 MATCH；panic
许 MATCH/PANIC；reject 许 REJECT（解释器另可 MATCH/PANIC）；interp 以
解释器输出为参照。契约之外的格子必须在 `tools/probe_battery_baseline.json`
里有同判定的条目，否则算发现（NEW/CHANGED/STALE/UNANNOTATED），退出码 1。
**基线纪律**：REJECT 的理由由 `--update-baseline` 自动取编译器自己的
消息（= 已知缺口清单）；其余任何判定都必须手写理由，没有理由的条目
让门禁保持红——错误字节不能被模糊地"接受"。本地 8 并发约 2 分 45 秒，
两次全量结果逐格一致。

**首轮账本（基线 588 条）**：REJECT 360（语言未支持的内建/方法/语法，
响亮）；已文档化差异 7（`print` 逐参即时输出、upper/lower 只映射
ASCII）；**OPEN BUG 221 格** = ir2c 179（表达式级兜底 0）、rust 17、
siluc 8、siluc1 8、pybuild 6、interpret 3——明细与根因见 §四 首条。
四个产品平面全部零 CRASH、零 BADCODE。

**教训**：①探针源码必须写成原始字符串（`r'''`）——普通三引号里
`\n` 被工具先转义，探针在 CPython 下就 IndentationError；②"症状在前
端、根因在运行时"：自举前端的 `0o17`=0 看着像词法 bug，实为编译后的
`int(text, 8)`（strtol）不认前缀——探针要分层（前端 IR / 运行时内建）
才能定位；③一个探针只放一个语言点：`~` 不支持会把同一 print 里的
其余位运算一起遮住；④ir2c 的"表达式级 0 降级为设计线"旧注记与硬
约束 3 冲突，本轮改判为待修 bug。

**① 数值解析根治（2026-12-03 晚）**：编译平面的 `int(s)`/`int(s, base)`/
`float(s)` 是 libc strtol/strtod，四侧全部换成 Python 字面量语法的
运行时：`rawstr_parse_int(i8* s, i64 base, i64* out)` 与
`rawstr_parse_float(i8* s, double* out)`（辅助 `rawstr_digit_val`、
`rawstr_byte_is_space`、`rawstr_copy_digits`），返回状态码 0 成功 /
1 非法字面量 / 2 进制越界 / 3 超出 i64；调用点 `_rawstr_int_value` /
`_rawstr_float_value` 发射对应 panic，结果槽先清零（关检查时不读
未初始化栈）。四侧同步：py 发射器（flat 孪生自动跟随）、rs 调用点
逐字节镜像（含 void store 也占槽）、前缀 451,420→472,455B、ir2c 的 C
孪生 `np_parse_int` / `np_parse_float`（原 64 字节缓冲 + strtoll 会
截断长串），并让 ir2c 的动态盒子按标签分派（`obj_to_i64` /
`obj_to_f64`，原先直接读 `->i`）、`int(浮点)` 加范围检查
（`f64_to_i64`）。**连带挖出三个潜伏 bug**：(a) 自举前端与 Rust 前端
的词法拒绝 `0x_1F` 与 `.5`，Rust 的 `to_float` 对 `.5` 还会静默回落
成 0.0——两处词法同修（三个前端在 20 种字面量形式上 IR 一致）；
(b) 自举前端 `to_int` 先判"含 e/E 即浮点"，`0xFE` 走
`int(float("0xFE"))`，以前能对全靠 strtod 接受十六进制浮点（Rust 里
的 "0xE0" 特判就是补丁）——新解析器一上线它立刻让 IR 门禁红（自举
前端编不了自己的转换器）；两端改为进制前缀优先，补丁删除；(c)
ir2c 的 `int(1e300)` 无范围检查。钉板：语义门禁 +3 枚 MATCH（int 语法 /
float 语法 / 字面量）+ 7 枚 MUST_PANIC；169 例数值差分在 pybuild /
siluc1 / rust / ir2c 上各 164 例与 CPython 一致（余 4 = i64 的
OverflowError，1 = 浮点打印 ④）。**新坑**：压平孪生里的嵌套函数连
模块名都不能引用（`ir.builder_` 算捕获 `llvmlite`，IR 门禁以"自举
前端编不了 flat 源"的形式红）——builder 和常量都要当参数传；llvmlite
的 `alloca` 不会自动提升到入口块，名为 entry 的块必须第一个创建。

## 四、其余 TODO（优先级序）

### 当前方向与近期计划（2026-12-17）

**审计后续（2026-12-24 夜；用户指令"今晚持续工作，修复核心质量问题，保持简洁"）**：
18 个审计代理的线索由主会话逐条实测后动手，每项先对拍 CPython、测过即提交，已推
`nightly/main`（`d49219d`…`e33e7e9`）。**换客户端先读这一条。**
- **`print` 的 `sep=`/`end=` 字面量含 `%`**（`d49219d`）：两个 typed 平面把字面量原样
  交给 `printf`，`print(1, sep="%s")` 读垃圾指针；现按原文打印（`_print_kw_literal`，
  含 `%` 时走 `%.*s`），神谕的 `end=` 同形（`sep=` 仍是它的 bail）。
- **运行期才出现的 None**（`523c8e8`；过期测试钉 `1b47dc5`）：None 是空 `pyobj*`，运行时
  入口先读 tag 字——`n <= 0` 静默答 False、`n * 2` 段错误。入口判空
  （`_null_entry_guard`：`pyobj_iter_keys`/`contains`/`subscript`/`subscript_set`，
  有序比较与数值双目的空操作数臂，`str_join_boxed`、`pyobj_fn_call`），按 CPython 文案报
  `TypeError`；86 个形状两个编译平面 0 崩溃、0 静默，72 个逐字同 CPython。**驱动的 LTO
  链接会把空指针读折叠成 poison**——"在 siluc 下没问题"不是证据，运行期 None 的形状要在
  `pybuild` 上测。前缀 577,604 B。`tests/test_asan_open_reports.py` 的三条严格 xfail 钉
  修好即红、已删；`test_wave5_subscript_key` 把"空接收者段错误"钉成预期的那一条并入
  ASan 干净表（它让 main 的 CI 红了约 1 小时）。ir2c 同日跟上（`34ff94b`，见下）。
- **IR 解释器**（`8c2406c`）：两值的 `and`/`or` 短路；程序自己的函数遮蔽同名内建。
- **发布门禁**（`9b404b9`）：`release.yml` 的 gates 作业补齐慢层六个文件；`promote_release.sh`
  核对 CI run 的提交与 tag 指向的提交（替身 `gh` 的测试）。
- **证明器 `silu prove`**（`d99b77d`）：末行只说检查了什么（原来对只含 `xs[i]`、`a ** b` 的
  程序也说 `ok - no abort reachable`）；不能判定的站点记 `unknown`、整次 `NOT PROVED`
  （退出 1）；`INT64_MIN // -1` 的溢出能报出来（原来"非零除数永不中止"把它算成安全）；
  `//` 的两种中止各问一次求解器（一次问析取时，无防护的 `a // b` 只报出"溢出"）；操作数
  里的检查点不再报两遍；Z3 `unknown` 不再被当成"不可达"而丢路径；`Config` 的三个上限
  原来定义了两遍（前一遍是改了无效的死设置）。
- **ir2c（C 后端）**（`34ff94b`）：盒子种类的默认臂不再给 0——`for x in n`（n 到运行期是
  None/int/float）曾零次循环、推导式答 `[]`、`len(n)` 打 0、`int(n)`/`float(n)` 答 0；
  现在与 CPython 同文案；双目、比较、一目的失败文案自此带类型名，`1 in 'ab'`（动态名）
  是 CPython 的 `'in <string>'` 错误、`'a' in 'ab'` 是子串判断。入口
  `p_iter_count`/`p_size_of`/`p_int_of`/`p_float_of`/`p_type_err(op, a, b)`/`p_cmp_op`。
  `tests/test_ir2c_semantics.py` 180 项（+30）。44 个形状 42 个与 CPython 同退出码、同输出、
  报错逐字相同，其余 2 个是原有的编译期响亮拒绝。
- **转换器编译时间**（`60abe58`）：2000 函数 × 2000 模块名的模块 104.9 秒 → 2.52 秒，
  `.ll` 逐字节不变。四处都是"每个作用域把一个问题问一个增长的列表"：
  `_late_module_names`、`_func_call_reads`、`_infer_assign_kinds` 的类扫描、函数返回种类表。
  `tests/test_compile_time.py` 数步数不数秒（旧转换器上读到 4,500 万次比较）。
- **压平器**（`eb3ebce`）：`try`/`with` 原来只留体、丢处理分支与上下文管理器；现在发射前
  拒绝（`_reject_unlowered`，报出所在方法）。按形状降级的只有两个已知守卫（宿主 LLVM
  初始化、`convert` 的 IR 解析——**审计说"没有活代码走到"不准**：基类 `__init__` 以
  `_base_init` 之名活着、被派生类 `__init__` 调用；基类 `convert` 就是孪生用的那个）。
  孪生字节不变。
- **自举依赖表**（`310b0dc`）：自举二进制是 Python 平面编出来的，依赖现为 `silu/*.py`
  的全部模块（`PY_DEPS`）——此前只列转换器七个源码、且只挂在 `siluc_conv` 上，改
  `importer.py`/`ir_generator.py` 不触发重建，`silu_fe` 连转换器变了也不重建。
  `tools/bootstrap.py` 的内容指纹与 `silu/runtime_cache.py` 的文本缓存键同样覆盖全部
  模块（后者原先不含文本渲染器）。`tests/planes.py` 的 `siluc1`/`silu_fe`/`siluc` 每次
  调用先 `ensure_*`（新鲜时 0.2 ms）。`tests/test_selfhost_deps.py` 把构建路径的 import
  闭包钉在表里。
- **拒绝文案的双前缀**（`e33e7e9`）：`a, b = None` 在自举平面是 `TypeError: TypeError: …`
  （全转换器唯一一处消息自带类名）；去掉后两个平面与其余拒绝同一规矩。

**收尾验证（在 `55afc54` 上，覆盖以上全部提交）**：`tools/gates.sh --no-pytest --wasm`
全绿——ruff、IR 37/37 ×2、ll 36/36 ×2、前缀快照（577,604 B）、电池 479×6=2,874 格 0 发现、
parity 32 / panicmsg 7 基线不变、wasm 层全部步骤；全量逐文件 pytest（`LANES=5`）159 个
文件 0 红，没有"车道里红、单跑绿"的文件（`test_symbolic_executor_extra` 收集到 0 个测试、
退出码 5，不计红——它从首个提交起就没有测试函数）；GitHub CI：`1b47dc5`、`d99b77d`、
`eb3ebce`、`e33e7e9`、`55afc54` 的 fast 层全绿（慢层不在 push 的 CI 里，本地这一轮已覆盖）。
wasm 后端对运行期 None 的同一族 12 个形状实测（`silu_fe` → `wasm_backend` → `wat2wasm` →
`host.mjs`）：11 个都是响亮的 trap（`RuntimeError: unreachable`，退出 1），没有静默答案，
函数值那个编译期拒绝——文案不是 CPython 的，是 wasm 后端已文档化的边界。
**仍开着（没有动）**：CI 卫生（两个 fast 分片 2,149 s 对 3,324 s、没有 `concurrency`/
`permissions`、Node 20 弃用、慢层文件名单三处手抄）；三个靠时钟的测试与六个用固定 `/tmp`
文件名的测试文件；FFI `from c import …` 没有白名单（设计裁决）；`tools/deploy_playground.py`
会让已提交的 `wasm/web/BUILD_INFO.txt` 变脏（发布流程，用户自己跑）。
**用户的决定**：公开仓 `silu-lang` 上 v1.19.0、
v1.20.0、v1.24.0、v1.25.0、v1.25.1 有 tag 与绿的发布流程但没有公开 release；XProtect
对新生成可执行文件的首跑评估（系统设置 → 隐私与安全性 → 开发者工具）；嵌套 lambda
第 501 层起的深度边界。

**rattle 对照（2026-12-20 → 12-23，`reference/RATTLE_PLAN.md`）**：A 组（测试强度：
随机差分、植入故障度量门禁、深嵌套门禁、覆盖率对照、神谕缺口表、可复现构建）已落地并
推送。B 组按用户 12-23 的裁决做完 B9→B10→B8→B1→B2→B3→B4→B5→B6，B7（`--notes`）缓议
未动——逐项的实测数字在计划文件的「进度」里，提交 `15cc1e1`…`f22bdc5`。两个手写前端
在 CPython 的括号/缩进上限处同文案同行号拒绝、不再崩；转换器的拒绝带行号；
`silu check` 对坏文件退出 1；驱动报出子进程的信号；`tools/gates.sh` 末行写明范围、
设了会换被测平面的开关就拒绝起跑；Python 平面与 CPython 的解析器同深、两个解释器按
CPython 的 1,000 帧拒绝递归；神谕转换器对实参数不符的记录类构造从 panic（退出码
101）/静默接受改成 bail。最终验证：平面门禁全绿（ruff、IR 37/37 ×2、ll 36/36 ×2、前缀快照、电池 477×6=2,862 格 0 发现、wasm 层）；全量逐文件 pytest（`LANES=5`）两轮——第一轮 156 个文件 1 个红（函数内拒绝的行号后缀加了两次，B3 的回归，已修，见计划文件的同名条目），第二轮 155/156（唯一的红是车道工具自己那个靠时序的测试，已改成确定性的）。
**环境发现**：macOS 对每个新编译出的可执行文件的首次运行做安全评估——套件要编译运行
几千个小程序，今天实测一个刚编出的小程序首跑 0.4–0.8 秒、二跑 0.08 秒（昨晚负载高时
首跑 1–3 秒，十几个程序同时停在 S 态），`XprotectService` 在跑。全量逐文件 pytest
因此有一个时间下限：单车道约 2 小时。`tools/pytest_per_file.sh` 现在有了 `LANES=N`
（N 个文件同时跑，车道里红的最后单独重跑），实测数字见计划条目。想让评估不再收税是
系统设置，用户的决定：系统设置 → 隐私与安全性 → 开发者工具，把终端加进去（或
`spctl developer-mode enable-terminal`）。**仍开着**：嵌套 lambda 第 501–2,983 层
CPython 接受、自举编译器响亮拒绝；转换器整模块预检的拒绝不带行号。B 组之后同一夜
顺带修的三件（逐条见计划文件）：函数内拒绝的行号后缀加了两次——B3 的回归，包装整个
去掉，两个 typed 平面与神谕同一句（`78da55a`）；神谕对 None 字面量作操作数静默出
`.ll`——出的二进制 12 个里 11 个段错误、1 个挂死，现在响亮拒绝（`cf1ee49`）；运行期
`%` 失败的文案乱码——运算符符号被原样拼进 printf 格式（`5d1aba9`）。`tools/pytest_per_file.sh`
有了 `LANES=N`（`d731660`）。

**产品定位**：Silu 是采用 Python 风格语法的自举编译型语言，明确只实现文档化子集；目标是用可预测的静态表示获得原生编译和较低部署负担，不承诺完整 CPython 兼容。解析成功、参考解释器可执行、某一编译后端支持是三种不同结论。用户侧差异与支持边界以 `docs/python_differences.md` 为主；本文保留实现状态和待办。

**依赖边界**：发布版 `siluc` 编译程序时无需 Python，但需要系统 `clang`；从源码 bootstrap / 开发构建仍需要 Python 与 clang。当前发行覆盖 macOS/Linux 四种架构，不等同 Windows、裸机或任意嵌入式平台支持。不要把“零 Python”表述为“零外部工具依赖”。

**发布（2026-12-18）**：`v1.27.0` 已发布——tag `v1.27.0` 指向 `93b3e23`（`nightly main`），release run `50133580579` 的 `gates` 与四平台 `binaries` 全 success，`tools/promote_release.sh v1.27.0 50133580579` 已把四平台归档与 SHA-256 发布到 `https://github.com/askender/silu-lang/releases/tag/v1.27.0`。发布前证据：全量逐文件 `145 files / 0 red`（在代码相同的 `a30b828` 上）、`tools/gates.sh --no-pytest` 全绿（电池 477×6=2,862 格 0 findings）、`test_packaging_version` + `test_prove` 28 passed。**已知基础设施噪声**：tag 触发的 `ci` wasm 作业两次在 `Build the wasm64 artifacts` 阶段被 runner shutdown 取消（run `50133581114`，无断言失败）；release 的 `gates` 也曾两次因 macOS runner 未分配被取消，第三次重跑 success。本地 `tools/wasm_gates.sh` 复跑时 backend native / web build / shim（252/252）/ run（4+32）四项 PASS，但 `wasm backend gate`（`node wasm/test_backend.mjs`）挂住 4 小时以上、零 CPU，已终止：wasm 层本轮没有通过证据，也不影响本发布产物（release 只打包原生编译器）。代码侧没有红。

**wasm 层复跑（2026-12-18）**：v1.27.0 发布时 wasm 层没有通过证据，本轮单独复跑 `node wasm/test_backend.mjs`（132 行，36/36 match + 22/22 trap + 4/4 notcall + 17/17 refuse + 8/8 parse-refuse + 16/16 loud + 13/13 match + 14/14 entry）与完整 `tools/wasm_gates.sh`（backend native / web build / shim 252/252 / run 4+36-32 loud / backend gate / corpus 17/17 / wat2wasm 61/61 / compile 31/31）**8/8 全绿**，上下文的挂起**没有复现**（单跑与整脚本都在分钟级完成），因此无法归因为代码回归；最可能是当时环境里某个子进程等 stdin 或等一个不再变化的子进程。**硬化**：`tools/wasm_gates.sh` 的每一步现在关闭继承的 stdin 并有墙钟上限（`WASM_STEP_TIMEOUT`，默认 600 s，轮询实现以兼容 macOS 无 coreutils `timeout`），超时打印 `TIMEOUT after Ns` 并判红；`EXIT/INT/TERM` trap 负责还原 `wasm/web/BUILD_INFO.txt`。超时路径已用 `WASM_STEP_TIMEOUT=1` 实测（7 步 TIMEOUT、`wasm layer: FAILED`、树干净），正常路径再跑一次 8/8 全绿。该次复跑所用的 wasm 源码与 `v1.27.0` 相同（当时其后只有文档提交），所以这份证据对应 `v1.27.0` 的 wasm 层；其后的 wasm 条件表达式提交改变了 HEAD 的 wasm 后端，按新的完整 wasm 层跑（37/37 + 18/18 loud，见下条），不复用这次结论。

**严格静态模式评估**：值得做一个 opt-in 的、显式类型约束的静态子集，以排除 PyObject 装箱并简化目标程序的运行时；不建议从零另写一套解析器、IR 和代码生成器。先复用现有 Python 前端、IR 与 `TypedCodegen`，增加源码/IR 层严格验证；现有 `--static`（`silu/static_gate.py`）只检查生成 LLVM IR 是否引用动态运行时符号，不保证所有源码显式注解，也不等价于“没有 PyObject 设计”。MVP 暂限 `int` / `float` / `bool` / `str` 标量、明确函数签名、局部绑定有注解、函数调用与基本控制流；拒绝动态 `object`、装箱回退、混合容器和未经验证的内建。只有原型证明有独立部署需求后，再评估接入自举 C/ir2c 链；若要求无 PyObject 代码路径，应以生成产物和符号门禁双重证明，而不是仅靠源码约定。

**优先 TODO**：

1. **P0 — 证明结果必须 fail-closed（本轮已落地）**：调用点契约检查中 Z3 `unknown` 不能当作通过；修复在 `silu/verify.py::_check_call_sites`（`res != unsat` 时报告 `unknown` 并置 `ok = False`），回归在 `tests/test_prove.py::TestContracts::test_unknown_solver_result_does_not_prove_call_contract`。**验证**：`tests/test_prove.py` 25 passed；`tools/gates.sh --no-pytest` 全绿（ir 37/37×2、ll 36/36×2、前缀 571,370/8,881 B、电池 477×6=2,862 格 0 findings）。**覆盖率（2026-12-18 全量完成）**：`COVERAGE_FILE=/tmp/silu-cov/.coverage python -m pytest tests/ -q --tb=short --cov=silu --cov-report=term-missing`——**12,332 passed / 250 skipped / 11 xfailed，0 failed，1:57:33；TOTAL 89%（32,103 stmts，3,674 未覆盖）**。扣除可选的符号执行层后，编译器主体 90.2%；`silu/symbolic/` 子包 38.1%。关键模块：`typed_codegen.py` 94%、`pyobj_runtime.py` 99%、`typed_expr.py` 93%、`typed_match.py` 89%、`silu_ir_to_llvm.py` 88%、`interpreter.py` 88%、`ir_generator.py` 89%、`typed_helpers.py` 86%、`verify.py` 79%、`static_gate.py` 100%、`cli.py` 62%（交互/serve/异常路径）。最低的几处集中在符号层（`symbolic/exceptions.py` 0%、`condition_utils.py` 23%、`builtin_utils.py` 36%、`symbolic_executor.py` 46%、`z3_utils.py` 50%）。口径：只统计 `silu/` Python 包（子进程 shard 经仓库根 `sitecustomize.py` 合并）；Rust 神谕与自举 `.si` 的行覆盖见紧随的两段。**Rust 神谕（2026-12-20，`tools/rust_coverage.sh`）**：行覆盖 **88.15%**（19,414 行、2,301 未覆盖；区域 86.4%；函数 88.8%，2,134 个里 240 个从未执行）——`src/bin/silu-conv.rs` 87.4%、`src/main.rs`（silu-fe）92.4%。负载 = 仓库里执行神谕的全部三条路：差分门禁的两个平面（ir 37/37、ll 36/36）、实际执行神谕的 23 个测试文件（全部通过）、探针电池的 rust 平面（477 格、0 findings；它的 pytest 包装只钉工具、不跑各平面，所以要在这里单独跑），6,541 个 profile，约半小时。**电池只比前两条多覆盖 6 行、没有多执行任何函数**——负载对现有程序形状已经饱和，剩下的 12% 要靠新的形状，不是把同样的形状再多跑几遍。方法：cargo **原位**以 `RUSTFLAGS=-Cinstrument-coverage` 构建——测试按固定路径找二进制、其中若干自己跑 `cargo build`，从别的 target 目录拷过去的插桩版在第一次这样的调用时就被换回（实测 sha 复原、零 profile）；`llvm-profdata`/`llvm-cov` 用 rustup 的 `llvm-tools`（rustc 1.100 的 LLVM 23 写 raw profile 格式 11，Homebrew 的 LLVM 21 只认 10）；退出时普通构建还原并核对 sha；插桩构建可复现（多次运行 sha 相同）。**踩过的坑**：一次 `llvm-profdata merge` 的命令行装不下全部 profile，`xargs` 把它拆成 4,999 + 586 两次调用，后一次的 `-o` 覆盖前一次——三轮分别报出 62.2% / 60.0% / 78.6%，没有任何报错，其实都只是"最后 586 个文件"的覆盖率；现在每个测试目录先合成一个分片（`llvm-profdata` 可直接读目录），再合并分片。（当时曾归因于 pid 回绕，逐测试核对 profile 数后排除。）**未覆盖集中处**：`eval_expr` 1,817 行里 225 行、`conv_assign` 146/699、`conv_block` 121/821、`answer_check` 69/213；silu-fe 侧 `unescape` 21/68、`string_literal` 19/30、`fe_hoist_nested` 18/79。从未执行的 240 个函数合计只有约 500 行，大半是别名扫描器里处理 `match`/元组解包/推导式的闭包与保守兜底（`match_`、`pattern`、`unpack`、`comp`、`unknown_node`、`unknown_call`）、`raise_`、`none_key_branch` 等——都有调用点，只是负载没走到那些路径。**读数注意**：行覆盖只说明测试有没有走到，不是对错；没走到的行不可能被差分门禁比对，这份清单就是差分门禁的盲区索引。**自举 `.si`（2026-12-20，`tools/si_coverage.py`）**：行覆盖 **85.5%**（40,022 可执行行、34,214 命中；约 1,450 个函数里 137 个从未执行、508 个部分覆盖）：`silu_fe.si` 83.1%（2,610 行）、`typed_codegen_flat.si` 84.9%（22,938）、`llvmlite.si` 86.8%、`ir2c.si` 83.4%（6,411）、`wasm_backend.si` 89.2%、`wat2wasm.si` 97.2%、`ir_interp.si` 85.6%、`ir_vm.si` 87.3%。coverage.py 看不见 `.si`，所以由程序自己数：暂存副本里每个语句起始行前插一条 `cov_hits_<模块>[i] += 1`，工具的 `.ll` 末尾追加 `atexit` 钩子把计数写进 `$SILU_SI_COV_OUT`——所有结束方式都经 libc `exit()`，响亮拒绝（`raise`）的分支同样计数；七个工具用常规 Python 平面构建（`wat2wasm` 额外链接 `wasm/shim/dec_bits.c`，它此前只有 wasm 构建），负载 = 仓库全部 579 个程序（`selfhost/`、`examples/`、`benchmarks/`、`wasm/examples/`、`tools/irvm/probes/`、探针电池 477 个）各走完整链路，4,127 次运行（1,795 次以拒绝/panic 结束，照常计入），约 13 分钟。**插桩不改变答案**：每次运行都与同源未插桩构建比退出码与 stdout，panic 文案里工具自身的行号经探针映射后逐一相等（引用输入程序行号的数字两边相同）——4,122 次比较 0 差异；另 5 次是自编译运行（转换器、wasm 后端处理各自的源码），在 6 GB 处被看门狗终止，不计入、不比较（未插桩的转换器编译自己的源码同样超过 6 GB——已知的 codegen 临时值泄漏；wasm 后端在自己的源码上一分钟内超过 14 GB，未插桩也要 17 分钟）。**口径**：可执行行 = 语句起始行（含 `if`/`elif`/`for`/`def`/`class` 头），不含 docstring、import、类体字段与枚举成员、续行、lambda 体、`else:`/`case:` 头；`elif` 头与方法 `def` 行由证据派生（无证据者计入 undecided，本轮 0）；`typed_codegen_flat.si` 有 38 行与前文逐节点相同的重复定义，共用探针、不重复计数。**读数注意**：负载是语料 + 电池，不含 pytest 各文件里的内联程序——Python 平面靠它们到 94%，所以这里的未覆盖主要是只有定向测试才到达的分析臂（`_alias_own_*`、`_detach_unbox_copy`、`_contains_obj_int` 等）；最大的一块是 **`_base_convert_node` 的 497 行**：动态转换器的节点分派器被压平器并进 typed 转换器（`tools/flatten_codegen.py` 的改名表），全仓库没有调用点——自举转换器里约 2% 的死代码，可评估让压平器不带上它（未动手）。逐函数清单：`python3 tools/si_coverage.py report`；`uncovered selfhost/<文件>.si [--function 名]`。
2. **P0 — 支持边界只有一个用户入口**：维护 `docs/python_differences.md` 的各执行面说明；语言指南、功能清单与双语 README 只链接，不复制另一套“完整矩阵”。旧文档声明必须与当前能力相符。
3. **P1 — 发行依赖与平台验收（2026-12-18 已完成 macOS 两架构实测）**：`README.md` / `README_zh.md` 已把「预编译发行包（无 Python）」与「源码安装（需 Python 3.11+）」分成两节，写明 clang 要求、`siluc` 与 `siluc1` 必须同目录、以及只支持四平台。**实测证据**：从公开 Release 下载 `v1.27.0` 四个归档，四个 `.sha256` 全部校验通过；macOS arm64 在 `env -i`（PATH 只含测试用假 `python3`/`python` 桩、`/usr/bin:/bin`，全新 `HOME` 冷启动）下编译运行示例程序，冷启动 0.59 s（含运行时对象构建），程序输出 `fib: [0, 1, 1, 2, 3, 5, 8, 13, 21, 34]` / `sum: 5` / `text: Silu native`、退出码 0，假 Python 桩从未被调用；`otool -L` 显示只链 `libSystem`。macOS x86_64 归档在 Rosetta 下 `arch -x86_64` 编译运行，输出逐字节相同。**残差**：Linux 两个归档只做了 SHA-256 与 `file` 架构校验（ELF 64-bit aarch64 / x86-64），本机 Docker daemon 未运行，未在 Linux 容器里实际跑；验收环境需有可写的 `TMPDIR`（指向不存在目录时 clang 的 LTO 链接步会报 `LLVM ERROR: IO failure on output stream`，这是 clang 的环境前提，不是 `siluc` 的缺陷）。
4. **P1 — 跨后端差异按用户价值收敛（2026-12-18 第一轮：ir2c 注解族与 str 解包）**：本轮修掉 ir2c 把 `-> tuple` / `x: tuple` / `x: any` / `x: set` 注解当 `int` 的类型错映射（合法程序被拒），以及 str 元素列表上的推导式元组目标（按码点解包）。`print(str())` 重新归为编译子集边界（typed 平面同样拒绝），不是 ir2c 落后。第二轮落地 WASM 条件表达式（同类型两支；混合类型响亮 trap），`min/max` 改判为编译子集边界（typed 平面也不支持）。仍开放：ir2c 没有动态 dict 盒子（dict 解包、混合调用点的 dict 形参）。继续按用户价值逐项收敛，优先响亮拒绝，避免静默答案和运行期 trap。
5. **P2 — 严格静态模式原型（2026-12-18 量化后维持缓议）**：复用前端/IR/typed codegen 的白名单验证器仍是正确形态，但本轮数据不支持现在投入：同一个 fib 程序，全 typed 产物 **33,768 B**，含动态 `object` 列表/字典的对照产物 **35,816 B**——只差 2,048 B（约 6%），依赖面完全相同（都不需要 Python，只需 clang）；`silu build --static` 的产物为 33,968 B，且它已经提供"产物不引用 PyObject 运行时符号"的审计。因此严格静态模式的独立收益是**源码级强制注解、禁止装箱回退**的语义保证，不是依赖、体积或构建链；在没有真实部署方要求这条保证前不写原型，也不另造自举编译器。将来若启动，验收仍是：正例产物不引用任何 PyObject 符号（`silu/static_gate.py`）+ 反例逐条拒绝钉。
6. **P2 — 量化“极简”目标（2026-12-18 实测）**：
   - **发布形态**：四个归档 1.29–1.93 MB（macOS arm64 最大，1.93 MB）；解包后
     `siluc` 71,536 B + `siluc1` 7,707,552 B；`siluc1` 去符号后 5,246,968 B
     （−32%，release 构建目前未 strip——这是最小、收益最高的一步）；示例
     程序产物 35,128 B。
   - **冷启动/编译**：干净环境（新 `HOME`、无缓存）冷编译 0.59 s（含运行时
     对象构建），同环境热编译 0.29–0.30 s，driver 自身启动 0.03 s；每个
     `.ll` 内含固定运行时前缀 571,370 B（tagged 8,881 B），driver 已按内容
     缓存 `rt.o`，重复编译不付这份成本。
   - **依赖**：发布版只需 `clang`（macOS 只链 libSystem；Linux 为动态链
     glibc 的 ELF）；源码重建需 Python 3.11+、llvmlite、pycparser、z3-solver、
     loguru 与 clang；平台四种（macOS arm64/x86_64、Linux aarch64/x86_64）。
   - **源码规模**：`silu/` 60,589 行 Python、`tools/` 6,217；自举
     `selfhost/*.si` 25,614（其中生成的 `typed_codegen_flat.si` 24,481，
     手写自举闭包 4,849 = `silu_fe.si` 3,599 + `llvmlite.si` 1,216 + 三个
     main/siluc）；Rust 神谕 24,248（非产品、不进自举链）；测试 61,956。
   - **结论**：“极简”应指**部署面**（无 Python、单 clang、约 5 MB 工具链、
     35 KB 产物），而不是源码行数——行数由参考平面 + 双实现纪律决定，删它
     等于删验证手段。**strip 已在 `release.yml` 落地（2026-12-18，下一版
     生效）**：macOS 实测去符号后 `siluc1` 7,707,552 → 5,246,952 B，且
     stripped 的 `siluc`/`siluc1` 在 `env -i`、假 Python 桩下编译并运行
     fib/hello 正常、桩未被调用；工作流把 strip 放在 smoke 之前，所以打进的
     就是被跑过的那对二进制。运行时前缀 571 KB 只存在于生成的 `.ll` 文本，
     发布二进制不受影响，暂不做结构性删减。
7. **P2 — 对照 rattle：一轮测试强度，二轮功能与代码架构（一轮 2026-12-20；二轮 12-20 阅读、12-22 探针与核对落地。只分析未动手；二轮含几处实测到的 Silu 缺陷，见 ⑦–⑪。执行计划与进度：`reference/RATTLE_PLAN.md`——A 组已完成并推送；B 组按用户 12-23 的裁决做完，B7 缓议未动）**：
   `rattle/` 是 `anthropics/rattle` 的只读克隆（Anthropic 的研究预览：Rust
   风格依赖类型语言 + AnTT 证明助手 + x86 形式模型；Apache-2.0；已加入
   `.gitignore`，不进本仓库）。它与 Silu 同为自举编译器，自举要求末两级**可
   执行文件**逐字节相同（`rattle/bootstrap/README.md`）。Silu 的不动点门禁
   比的不是这一层：`tests/test_selfhost_fixed_point.py` 比的是自举转换器输出
   的 `.ll` 文本与它自己的构建 `.ll`；可执行文件这一层现在也够了条件，见
   二轮 ⑰。值得参考的是它的**测试方法与文档诚实度**，不是语言。按价值/成本：
   ①**拒绝用例的"诚实孪生"**（`antt/fixtures/README.md`）：每个拒绝 fixture
   首行写 `-- expect: reject [Kind] <定义名>`——因别的原因被拒等于什么都没
   测——并配一个只差一处、必须被接受的孪生程序成对评审。Silu 的 51 条
   `MUST_REJECT` 里，按文本相似度能找到已接受对照的只有 7 条，刻意成对的
   更少（`range_zero_step_literal` ↔ `range_zero_step_runtime`、
   `tuple_unpack_arity` ↔ `tuple_unpack_arity_runtime`）；而"拒绝过宽"是反复
   出现的缺陷类。可做：一条门禁，要求每条拒绝钉有孪生或写明豁免理由。
   ②**随机差分测试**（`rattle/tests/random/README.md`）：名字取自很小的池以
   制造撞名、每个函数打印自己的编号、把被拒的行逐行删到程序能跑、期望日志
   绝不用被测编译器重新生成。Silu 程序就是 Python 程序，CPython 直接当参照；
   撞名正对 Silu 的已知缺陷类（提升名相撞、`import collision`、模块级同名
   def）。③**用植入故障度量门禁强度**（`rattle/docs/THREAT_MODEL_DETAILS.md`、
   `antt/docs/soundness-record.md`：AnTT 内核"植入 7,081 个故障、测试抓到
   4,710 个"；变异检查"对照 24 个全部触发"才算网有效）。对神谕/转换器植入
   算子与常量变异，数差分门禁能杀掉多少——回答行覆盖回答不了的问题：行
   覆盖只说一行有没有被执行（神谕 88%，见第 1 条），植入故障说的才是差
   分门禁能不能发现执行错了。④**"结论依赖什么 / 如何被测试过 / 已知
   漏洞"三节**（`rattle/docs/THREAT_MODEL.md`；`antt/docs/overview.md` 的
   *What a verdict rests on* 表按行数量化可信基；`x86-model/x86/docs/CLAIM.md`
   的 Main limits 第一条即"Tested, not proved"）。Silu 的这些信息散在 STATUS
   与 AGENTS 里，没有面向用户的版本。⑤**按症状索引的报错表**
   （`skills/rattle/references/errors.md`：看到什么 → 原因 → 该怎么写，
   最常见的排前面）。Silu 的拒绝文案是语言契约的一部分，但用户与代理只能
   全文搜。⑥**生成的、门禁校验的拒绝目录**（`antt/docs/elaborator/codes/`：
   由源码声明生成，`devloop.sh` 发现文档与源码不一致即红）；Silu 的两张
   拒绝表（`_refusal` / `_front_end_refusal`）可以直接生成文档。
   **不必借鉴**：形式化验证本身（AnTT 与证明后端是另一种产品）、Bazel
   构建规模、x86 模型验证。**属于语言面、需用户裁决**：带列号与源码片段的
   诊断、一次编译报多个错（rattle 的 `.stderr` 快照是 rustc 风格）——改的是
   报错文案契约。
   **二轮（功能与代码架构）**：规模先摆明——编译器本体约 100 万行
   Rattle（仅后端 47 万）加 217 万行 AnTT 证明，另有 626 万行 AnTT 的 Mathlib
   翻译，比 Silu 大两个数量级，可借鉴的只在做法。按价值排序（都只分析未动手）：
   ⑦**深嵌套门禁**（`rattle/tests/deep`：生成 2 万层深的源码，每一步都不能
   爆栈，对"某个 pass 耗时二次方"的形状打 `*`、只跑四分之一深度；
   `tests/config/effort.sh`：每个上限在默认值下拒绝、报错点名那个选项、调够
   后能过、再往上调输出逐字节不变）。拿它的形状探 Silu（12-20 探查，12-22
   二分到精确值；脚本未入仓）。数字 = 仍然答对的最大深度或项数：

   | 形状 | CPython 3.12 | 解释器 | Python 平面编译 | 自举编译 `siluc` | Rust 神谕前端 |
   |---|---|---|---|---|---|
   | 括号嵌套 | 200 | 200 | 200 | ≥3,000 | 2,000，**3,000 崩** |
   | 嵌套 `if` | 98 | 98 | 98 | ≥5,000 | 4,000，**5,000 崩** |
   | 嵌套调用 | 200 | 200 | **195** | ≥3,000 | 2,000，**3,000 崩** |
   | `a + a + …` | 9,997 | **492** | **487** | ≥20,000 | 8,000，**12,000 崩** |
   | str 拼接链 | 9,997 | **492** | **488** | ≥2,000 | — |
   | 一元负号链 | 5,959 | **493** | **488** | ≥20,000 | 8,000，**12,000 崩** |

   "崩" = 神谕前端 signal 6（Rust 的栈溢出中止；神谕转换器在 2,000 项链上
   60 秒超时，更长时报 `fatal runtime error: stack overflow, aborting`）。
   读法：(a) 括号与缩进的上限，三个 Python 系平面与 CPython 相同。(b) **运算
   链上参考平面比 CPython 弱约 20 倍**：解释器止于 492–493 项、Python 平面
   编译器止于 487–488 项，报的是 CPython 的 RecursionError 文案（`maximum
   recursion depth exceeded`），嵌套调用上编译器还比解释器少 5 层；发行的自举
   编译器 2 万项照编译。(c) **Rust 神谕前端是崩溃而不是 bail**，同一输入自举
   平面答对——"宁报 ERROR 不出错误字节"在这里既没有报错也没有字节。(d)
   **"三前端一致"在括号超过 200 层处不成立**：自举与 Rust 前端接受 Python
   平面按 CPython 规则拒绝的程序，而 CPython 自己也拒绝它们。(e) 自举前端
   的深度不是问题，输入大小是：峰值内存约为源码的 37 倍（288 MB → 10.6 GB），
   2 万层嵌套 `if` 的源码有 800 MB，于是 `silu_fe` 在 92 秒后 signal 11，驱动
   只报 `siluc1 failed on the input: `（冒号后是空的）。(f) 耗时：自举编译器
   在 str 拼接链上超线性（500 / 1,000 / 2,000 项：1.4 / 3.2 / 8.6 秒），list
   拼接链接近线性但每个 `+` 约 2 毫秒，int 链 2,000 项 1.0 秒；原因未查。
   这些下限既没有文档（`docs/python_differences.md` 不提嵌套与递归深度）也
   没有测试（`tests/` 里没有钉深度的用例，`silu/` 与 `tools/` 里没有
   `setrecursionlimit`）。建议：一道深嵌套门禁，每个平面钉下限，到不了的
   必须是带名字的拒绝而不是崩溃或超时；两个手写解析器加深度计数、在 200 层
   处按 CPython 文案拒绝；Python 平面提高递归上限；神谕前端给递归下降加
   深度预算（rattle 的做法见 ⑫）。
   **2026-12-23 更新（都已落地，上表成了历史）**：两个手写前端在 CPython 的括号
   （200）/缩进（99）上限处同文案同行号拒绝，不带括号的嵌套按解析器帧计（12,000
   帧，lambda 体计 24），无一再崩（B1，`af05d0a`）；神谕前端的二次方遍历修掉
   （`Val::List` 改 `Rc`，B0，`99308b6`）；Python 平面与 CPython 的解析器同深，两个
   解释器按 CPython 的 1,000 帧拒绝递归（B6，`baf00e4`）；深度与递归写进了
   `docs/python_differences.md`（B5）。门禁 `tests/test_deep_nesting.py`（原 18 项
   → 55 项，不再有 xfail）。**仍开着**：嵌套 lambda 第 501–2,983 层 CPython 接受、
   自举编译器响亮拒绝（8 MB 的栈到不了 CPython 的上限）。
   ⑧**门禁脚本自己的纪律**（`antt/devloop.sh`："这个脚本就是'绿'的定义"）：
   (a) **末行写明范围**（`devloop green — LANDING RUN: left out …`）。Silu 的
   `tools/gates.sh --no-pytest` 不跑 pytest、也不跑 wasm 层，两层都不打印
   任何一行，末行照样是 `=== ALL GATES GREEN ===`——范围只写在脚本头注释里；
   (b) **在会让测量失效的环境下拒绝运行**（设了 `RUSTFLAGS` 就退出并要求
   重跑）。Silu 的门禁原样继承会改变输出的 `SILU_CODEGEN` / `SILU_CHECKS` /
   `SILU_SCALARS` / `SILU_LLVM_IR`，既不置默认也不声明。实测过其中三个对
   **编译器本体**无害（12-22）：`SILU_CHECKS=0` 与 `SILU_CODEGEN=dynamic` 下
   `selfhost/siluc.si` 的引导构建响亮失败（前者报 `runtime prefix invariant
   violated`），`SILU_SCALARS=0` 构建出的 `siluc1` 与默认逐字节相同；所以
   剩下的风险只在 Python 平面对用户程序的输出上，方向是假红（Python 平面
   变了而自举与 Rust 平面没变），未实测；(c) 每棵检出目录私有的构建与缓存目录
   （AGENTS 里"建议私有 `XDG_CACHE_HOME`"仍是建议）；(d) **昂贵检查的陈旧
   绊线**：Miri 记录所查内容的哈希，输入变了而记录没更新就红——Silu 的 wasm
   层"本地全绿 + CI wasm 红"已出现两次；(e) 跳过项记账：跳过清单里每一项
   必须指向真实存在的测试目标，带忽略标记的测试数必须等于清单行数；(f)
   **门禁工具自己要有对照**：每个工具先跑 `--cases`，用替身证明它在该红的
   时候会红——`tools/rust_coverage.sh` 没有对照，所以连续三次把 60–79% 当
   结果报出来而没有任何报错。
   ⑨**调试专用路径不得改变结论**（`antt/docs/debug-only-checks.md`：每条
   `debug_assert!` 在表里有一行——条数、条件为假时的最坏结果、为何可以只在
   调试构建里跑；每晚用带/不带调试断言的两个构建对拍，结论不同即红）。Silu
   的 ASan 构建与覆盖率插桩都已证明答案不变（4,122 次对拍 0 差异），缺的是
   把"备用构建 == 普通构建"写成对所有插桩/开关构建的一般要求。
   ⑩**改名/撞名扫描**（`compiler/driver/tests/collisions`：改名必须因撞名
   被拒，否则与原名同答或同错；`random_edits`：随机编辑后增量重建，与干净
   构建逐字节比）。撞名是 Silu 反复出现的缺陷类；这轮 23 个危险名字（`case`、
   `match`、`outer__helper` 形式的提升名、`__silu_line`、`silu_panic`…）× 三
   前端加 7 个内建遮蔽程序的迷你版**没有错答案**：除按设计只在转换器拒绝的
   两个保留名（`__silu_line`、`silu_panic`——解释器照跑、`siluc` 拒绝）外
   判决一致，用户函数叫 `len`/`str`/`abs`/`min`/`sum`/`range`/`print` 时各
   平面都按 Python 语义作答（`for i in range(3)` 调到用户自己的 `range`
   同样抛带行号的 `TypeError`）。顺带一条未入文档的差异：失控递归在 CPython
   与解释器是 `RecursionError`，编译后的程序是退出码 139 的段错误、没有
   任何文案（`docs/python_differences.md` 没提递归深度）。值得做成常规
   门禁，并加一条"冷缓存与热缓存输出逐字节相同"。
   ⑪**诊断是数据**（`Diagnostics<E>`：span + 各 pass 自己的错误枚举，"只有
   cli 把它变成文字"；`Limit::message` 点名选项；`Internal(Rule)` 把编译器
   自身的 bug 与用户错误分开；关联位置的 note："the borrow is" / "you may
   mean `X`"；AnTT 的 messages-as-data：每条诊断有唯一的码，文档由声明生成）。
   Silu 的拒绝文案在五个平面的 raise 点各自拼、靠门禁保持相等。小步：自举
   驱动的转换器拒绝不带行号（`siluc: siluc1 failed on the input: TypeError:
   None cannot be used as str`），Python 平面的同一拒绝带 `(line 5)`，而三个
   前端的布局规则拒绝都带行号；**`silu check` 打印 `bad: …` 却退出 0**。
   ⑫**解析器不递归 + 上限分类**（syntax 的六条 Big ideas：文法是输入到抽象
   语法的全函数、不回溯、只描述合法输入，所以错误恢复可以独立改；树是一个
   紧凑数组加类型化视图；**没有递归**——嵌套规则把任务留在堆上的栈里；
   `tools/recursion-audit`：每个递归环要么查栈预算、要么是循环、要么有登记
   的理由）。这是 ⑦ 里神谕崩溃的根治办法。`limits` crate 把上限分成两类：
   改变语义的（全程序必须一致）与纯门禁的 effort 上限（"任何值都合法"，输出
   不得依赖它）。
   ⑬**`--notes`：每放弃一次优化都点名**（"names each function that a pass
   gives up on, with that pass and its reason"；`fallback/` 目录专门放它）。
   Silu 最大的性能悬崖是静默退回 PyObject 装箱：`silu build --static` 能把
   回退变成拒绝，但没有"哪个名字、哪个表达式回退了"的报告。
   ⑭**第二实现的文档骨架**（`reference/README.md`："它不定义语言"、"为可读
   而写，宁可要朴素的规则也不要快的"；问 → 文件 → 定义 的索引表；"它不
   检查什么" / "已知错误" / "没有裁决的程序"（`invalid` / `no_fuel` /
   `internal_error` / `undecided` 四类）；每个 crate 的 README 都有 Big ideas /
   Reading order / 哪些只是测试过而非证明）。Silu 的 `reference/README.md`
   只有 Contract 与 Non-goals 两节；按形状列出的"神谕字母表缺口"散在
   AGENTS.md 与 STATUS / PROGRESS 的日期条目里，没有一处能当作完整清单读。
   ⑮**孤儿检查**（"没有 `mod` 声明的 .rs 文件静默不编译、测试永远不跑"）。
   Silu 的对应物：`_base_convert_node` 497 行无调用点、同名顶层定义静默覆盖。
   ⑯**给代理的写程序技能**（`skills/rattle/SKILL.md`：The loop / What to
   copy / **Rust habits that fail** / 报错索引 `Seen | Cause | Write`）。Silu
   的 AGENTS.md 面向仓库协作者，仓库里没有面向"用 Silu 写程序的代理"的入口。
   ⑰**逐字节的两级构建，Silu 现在也够条件了**（12-22 实测）：
   `selfhost_build._build` 以 `siluc1.tmp<pid>` 为链接输出名再改名，ad-hoc
   签名的标识符就是这个名字（仓库根那份是 `Identifier=siluc1.tmp70041`），
   LC_UUID 也随之不同——同一环境构建两次差 51 个字节（LC_UUID 16 字节 +
   签名区 35 字节），代码与数据逐字节相同，对同一输入的 `.ll` 也逐字节
   相同；**用固定文件名链接两次，`siluc1` 的 sha256 完全相同**（`ab30a51e…`）。
   所以 rattle 的"末两级构建逐字节相同"只差一步：两级都用固定名字链接、
   比 sha256。
   **缓存做法 Silu 已经是对的**：rattle 的产物带输入版本、消费者拒绝陈旧
   （专用化目标文件记录它读过的每份函数体的版本，`link` 拒绝拷贝了旧函数体
   的目标）；Silu 的 daemon 缓存、运行时槽、`tools/bootstrap.py::_fingerprint`
   的工具链缓存都已按内容分键，只有仓库根的 `silu_fe`/`silu_conv`/`siluc`
   按 mtime 判新旧（`selfhost_build._newer`，每棵树各自一份，安全）。
   **不必借鉴**：依赖类型与证明助手本身、x86 模型、Bazel、按需单态化、
   增量查询引擎与 `--watch`（Silu 编译 0.3 秒、daemon 重复编译 0 毫秒）、
   LSP、格式化器、植入证明的测试运行器。**需要裁决**（改的是文案/CLI 契
   约，或动解析器）：拒绝文案带行号与内部分类、`silu check` 的退出码、门禁
   末行与净化环境、`--notes`、两个手写解析器加嵌套上限、递归深度写进
   `docs/python_differences.md`。**不需要裁决、可以直接做的**：深嵌套门禁与
   撞名扫描（只是加测试）、门禁工具的对照、`_build` 改用固定链接名后加
   "两级构建 sha256 相同"的检查、给神谕补"不检查什么 / 已知译错"两节。

**当前实现状态说明**：以下长清单包含历史 `[x]` 记录和未关闭事项；条目日期是调查/实现时间，不自动代表 2026-12-17 的现状。选取任何旧 `[ ]` 前必须在当前 HEAD 复现并确认其仍开放。最近一轮交接锚点见本文开头；P0/P1/P2 上述摘要是计划入口，不取代逐条语义证据。

- [x] **ir2c：tuple 赋值 / 链式赋值 / `del` / 推导式元组目标与 `.items()`
  （2026-12-13 夜间第 13 轮，主树；`selfhost/ir2c.si` +约 330 行；
  `tests/test_ir2c_semantics.py` +21 程序 +1 拒绝测试）**
  **发现**：typed 平面接受 `a, b = …`、`a = b = …`、`del xs[i]` /
  `del d[k]`、`[(a, b) for a, b in pairs]`、`[k for k in d.items()]`，
  ir2c 全部按名拒绝（`unsupported statement: tuple_assign` /
  `multi_assign` / `delete`、推导式目标只认名字）。**修法**：
  ①`gen_tuple_assign`：RHS 求值一次（字面量先逐元素左到右求值，再绑
  名字），list 查长度、str 查码点、动态值先查 tag（4/5/6；非可迭代答
  CPython 的 TypeError，str 盒按码点解包），静态可知的字面量不匹配编译
  期拒绝（与 typed 平面同口径）；②`gen_multi_assign`：每个嵌套语句带
  **同一个值节点**——只 `eval_once` 一次，目标从左到右（每个目标的
  base/key 在自己回合求值），链里的 `tuple_assign` 用同一临时解包，
  属性目标拒绝（typed 平面也拒）；③`gen_delete`：容器先、下标后，
  typed list 走 `list_pop_at`（值丢弃），obj list 走新运行时 `p_del`
  （tag 6/4/其他 = TypeError；view 共享 List*，删除对别名可见），typed
  dict 走 `dict_del`/`dicti_del`（缺键 KeyError），str 元素负载丢弃
  （泄漏与 .ll 同）；④推导式目标可为元组：每个名字独立的循环变量与
  遮蔽类型，`.items()` 键再值，动态 pair 序列（元素先查 tag 再 plen，
  str 元素按码点），dict 值的元组；typed int list 配元组目标编译期拒绝。
  **定值分析同改**：`flow_stmt`（tuple_assign/multi_assign/delete）与
  `collect_assigned_names`——漏改的话条件解包的名字不进 `unsafe`，未
  走到的分支会读到未初始化槽（静默垃圾）；现在 `f(False)` 答
  `UnboundLocalError: cannot access local variable 'a' …`（与 CPython
  同文案）。**探针**：语句族 27/29（两个非匹配 = 故意的编译期拒绝：
  字面量不匹配、`a, b = 5`；后者在 typed 平面是 **SIGSEGV**，见下一
  条）、推导式族 14/15（1 个故意拒绝）；`test_ir2c_semantics.py` 143
  通过、wave5/wave9/asan_ir2c 307 通过+2 跳过；电池 19 个 STALE（旧
  基线记 ir2c 拒绝，18 MATCH + 1 PANIC）→ 0 findings；gates 全绿。
  **教训**：(a) 新增语句种类必须同时进 `flow_stmt` 与
  `collect_assigned_names`，否则定值防线被绕过；(b) 动态解包不能只看
  `plen`——它对非可迭代返回 0，要先查 tag 才是 CPython 的 TypeError；
  (c) 链式赋值里"同一个值节点重复出现"是单次求值的提示，别逐句
  `expr`；(d) 前端已拒的（嵌套元组目标、链式属性目标、切片删除）别在
  后端重复实现，保持拒绝面一致。

- [x] **解包按 CPython：元组赋值 / for 元组目标 / 推导式元组目标
  （2026-12-13 夜间第 14 轮；主树当时在跑第 13 轮的逐文件门禁，先在
  私有工作树 `silu-wt/w13-unpack` 开发再 cherry-pick 回主树；
  `1425feb` + `bdf23c4`）**
  **发现**（参照解释器在 33 个形状上与 CPython 的 stdout/退出码全部
  一致，typed 平面错了五族）：①`a, b = 5`、`x = 2.5; a, b = x`、返回
  int 的调用 → **SIGSEGV**（`pyobj_len` 对非容器答 null，随后解引用），
  `a, b = None` → SIGTRAP；②`a, b = {"x": 1, "y": 2}`（字面量 / 动态 /
  typed / 函数返回）→ `KeyError: key not found`（按下标 0 查 int 键表）；
  ③`s = "héllo"; a, b = s[:2]` → `ValueError: unpacking mismatch`
  （`pyobj_len` 对 str 盒读字节长）；④种类推断：`p = 0.5; p, q = 3, 4`
  静默答 `7.0`（`p, q = [3, 4]`、`xs: list[int]` 同错），
  `p = 1; p, q = [3.5, 4]` 合法程序运行期 `TypeError: expected an int
  value`、`p = "s"; p, q = [3, 4]` 报 `expected str`；⑤for 元组目标与
  推导式元组目标同形：dict 元素 `KeyError`、标量元素
  `TypeError: object of type 'int' has no len()`。
  **修法**：(a) 新运行时入口 **`pyobj_unpack_keys`**
  （`pyobj_runtime.py::_create_unpack_runtime`）：`pyobj_iter_keys` 的
  元素列表（list 元素、dict 活键、str 码点）前面一道只属于解包的门
  ——tag 不在 {str,list,dict,set,tuple} 或空盒子 →
  `TypeError: cannot unpack non-iterable %s object`（CPython 原文；迭代
  入口保持 `'int' object is not iterable`）。三个发射点统一改走它：
  `tuple_assign` 通用分支、`_unpack_boxed_into_targets`（for 元组目标，
  含 boxed dict 的 `.keys()/.values()` 对）、推导式元组目标；之后照旧
  `pyobj_len(_raw)` + `pyobj_subscript`。`None` 字面量右值
  `_refuse_none_node` 编译期拒绝（同文案）。**空盒子的检查只是这个
  入口自己的**——迭代入口读空盒子的行为没动（`for c in <运行期
  None>` 仍 SIGSEGV，用户裁决项）。(b) 种类推断
  `_add_tuple_candidate`：非容器元素带种类记进 `mixed`，
  `_walk_assign_kinds` 末尾"容器候选，或标量候选且与元素种类不同"
  → None；只被解包绑定的名字保持原样（动态）。链式赋值 `p = q = 3`
  同一条路。(c) 参照解释器两个（`interpreter.py` 的 for 元组目标；
  `ir_interpreter.py` 抽出 `_unpack_into_targets` 接已求值的值）改用
  同一解释器的元组赋值解包——原来 for 元素拒绝一切 str/dict
  （`Cannot unpack non-sequence str`，且是 ValueError）、太少也说 too
  many，`a, b = 5` 说 `cannot unpack non-sequence int`；现在都是 CPython
  的类别与文案。(d) 神谕镜像：`conv_dyn_for` 与推导式元组目标两处自己
  发射 `pyobj_len_raw`，同 commit 补 `pyobj_unpack_keys`（工作树第一次
  门禁 35/36 就是它；`tuple_assign` 神谕整体 bail，无镜像）。(e) ir2c：
  for 元组目标的元素缺 tag 检查（`plen(None)`/标量答 0 → ValueError），
  补上与 `gen_tuple_assign` 相同的一行。
  **钉**：语义门禁 MATCH_CPYTHON +13、MUST_PANIC +6（CPython 原文）、
  MUST_REJECT +1；`tests/test_tuple_unpacking.py` 四条旧钉（解释器自己
  的话）按真 CPython 3.12 重新生成，`test_interpreter.py` /
  `test_ir_interpreter.py` 各一条文案；ir2c PROGRAMS +2；reacher
  `tuple_unpack_iterables`（新入口过真 ASan）。前缀 568,694 → 569,833 B
  （`regen_rust_prefix.py` + `cargo build`）。
  **验证**：私有工作树上 `tools/gates.sh --no-pytest` 全绿（ruff、`ir`
  37/37×2、`ll` 36/36×2 含 verifier、前缀快照、探针电池 0 findings）；
  wasm 层 `tools/wasm_gates.sh` 8/8 全绿（无被跟踪文件变化）；主树
  cherry-pick 后门禁再跑一遍全绿，定向 pytest 1952 passed / 3 skipped /
  2 xfailed（18 分 31 秒：`test_asan_runtime`、`test_asan_reachers`、
  `test_asan_ir2c`、`test_ir_invariants`、`test_repr_equivalence`、
  `test_semantics_vs_cpython`、`test_interpreter`、`test_ir_interpreter`、
  `test_tuple_unpacking`、`test_rust_oracle_ir_validity`、`test_import`、
  `test_frontend_agreement`、`test_runtime_reachability`、
  `test_wave5_typed_slots`、`test_wave9_ir2c`）；全量逐文件 pytest `tools/pytest_per_file.sh`：
  **files: 144，red: 0**（`test_asan_runtime` / `test_ir_invariants` /
  `test_repr_equivalence` 等均绿）。接受面变化：只被解包绑定的名字
  现在保持动态，`p = 1; p, q = [3.5, 4]` 从运行期 TypeError 变成
  CPython 的答案。
  **仍开着**：①解包个数不符的文案——typed 平面 `ValueError: unpacking
  mismatch`、ir2c `not enough/too many values to unpack`，CPython 是带
  数目的两句（.ll 平面要先给 panic 接数字格式化）；②ir2c 的 dict 解包
  （`a, b = d`、dict 元素）与 str 元素的推导式元组目标仍按名拒绝；
  ③`for c in <运行期 None>` typed 平面 SIGSEGV（用户裁决项）。
  **教训**：(a) "把一个值拆成几个名字"的每个新发射点都过
  `pyobj_unpack_keys`，别自己 `pyobj_len` + 下标——三个发射点各写了
  一遍，三处同错；(b) 给名字绑值的路径绕过 `_add_kind_candidate` 就会
  出现"槽的种类站住、值被静默改写"；(c) 参照解释器自己也会落后于
  CPython（错误类别与文案、str/dict 元素）——修编译平面前先把解释器
  的输出和 CPython 逐形状比一遍；(d) 改发射点前先 grep 神谕里的同名
  运行时调用，它自己 lowering 的地方都要镜像；(e) 主树在跑逐文件门禁
  时，下一轮在私有工作树里做（`git worktree add` + 私有
  `XDG_CACHE_HOME`），门禁结束再 cherry-pick——两棵树的逐文件门禁不能
  并发（`test_bool_singleton`/`test_strbuf`/`test_typed_codegen`/
  `test_siluc_driver` 用固定的 /tmp 文件名）。

- [x] **ir2c：typed list 切片 + list/dict 推导式（2026-12-12 夜间第 12 轮，
  主树；`selfhost/ir2c.si` +379；`tests/test_ir2c_semantics.py` +19 程序
  +1 拒绝测试）**
  **发现**：.ll 编译平面接受 `xs[1:]` 与 `[i for i in ...]`/`{k: v for
  ...}`，ir2c 按名拒绝（`unsupported slice on list:int` /
  `unsupported expression: list_comp`）；整型列表的切片与最常见的
  推导式在 C 后端不可用。而 `sort`/`sorted`/`dict.update`/切片赋值
  连 .ll 平面也拒（`method 'sort' is not supported on rawlist_i64`、
  `builtin 'sorted' is not supported in compiled code`、
  `unsupported IR node: 'slice'`），它们不在编译子集里，ir2c 保持
  响亮拒绝是**一致**，不是缺口。
  **修法**：①typed list 切片走新运行时 `list_slice_raw`/
  `list_slice_str`（边界钳制与 `p_slice` 完全相同；str 元素拷入结果，
  其余按 8 字节槽搬）。②切片操作数**各求值一次、从左到右**——C 不保证
  实参顺序，base/lo/hi/step 里“有工作”的多于一个时先 `seq_decl` 落名
  （见教训 a）。③`comp_expr`：一个语句表达式——可迭代对象在外层作用域
  求值一次（`[x for x in x]` 的 iter 读外层 x），目标绑定到循环变量，
  经 `shadow_names`/`shadow_c`/`shadow_ty` 遮蔽同名函数局部量，条件按
  序短路，元素（或键再值）每轮一次；str 目标持有自己的拷贝。可迭代：
  range（与 range 循环同一防溢出步进）、typed list、str（码点快照）、
  动态 list、dict（裸 / `.keys()` / `.values()`：插入序 + 中途改动的
  RuntimeError）。结果：元素的 typed list，或嵌套容器/元组/None 的
  动态盒列表；dict 推导式按 key 种类（int/str）与 value 种类选槽。
  ④仍然拒绝（与 .ll 平面一致）：set 推导式（ir2c 无 set 类型）、元组
  目标、推导式里的 `.items()`、`sort`/`sorted`/`dict.update`/切片赋值。
  **连带**：修掉一个**既有**求值顺序 bug——str 切片默认上界读
  `base->cp` 让 `s()[lo():]` 把 `s()` 干掉两次（探针：CPython
  `base lo bcd`，旧 ir2c `base lo base bcd`）；现在切片路径统一先物化。
  **探针**：37/39（两个非匹配 = 故意的切片赋值拒绝 + 记录类程序拿
  CPython 当参照不成立，解释器答案 `0 1` 与 ir2c 一致）；17/17 求值顺序
  与值种类；边界批（dict 的 list 值、`[]`/元组迭代、`ps[0].n`、重复 str
  键、None 基座）全对；电池 11 个 STALE（旧基线记 ir2c 拒绝，现全
  MATCH）→ 0 findings；`test_ir2c_semantics.py` 119 通过、wave5/wave9
  276 通过、`test_asan_ir2c.py` 31 通过+2 跳过；`tools/gates.sh
  --no-pytest` 全绿。**教训**：(a) 新增“一次调用里多个操作数”的发射臂
  必须把有工作的操作数先落名——C 实参顺序未定义，且 str 切片的默认
  上界还把 base 用了第二次；(b) 推导式目标不只遮蔽 name 臂——
  `var_type` 是记录类元素字段读（`class_of_expr`）的入口，也要先查
  遮蔽表；(c) 给编译器加能力前先问 .ll 平面支不支持——`sort`/
  `sorted`/`update`/切片赋值是**整个编译子集**的缺口，ir2c 单边实现
  等于引入新语言特性；(d) `Gen` 的类体字段是按位置构造的，加字段要
  同步全部 5 处 `Gen(...)`。

- [x] **ir2c：函数答案的 view/copy 之判——读参数不等于答案是人家的
  （2026-12-12 夜间第 11 轮续，工作树 `w11-unpack`；`selfhost/ir2c.si`
  +201/−5；`tests/test_ir2c_semantics.py` +7 个程序）**
  **发现**：`find_unfresh_functions()` 用 `tree_reads_reachable(fn.body)`
  扫**整个函数体**——函数只要读过列表参数，它的**答案**就被判成"可能是
  别人持有的容器"，调用点按 VIEW 装箱；可答案若是函数自己造的容器
  （`ys: list[int] = []; ys.append(xs[0]); return ys`），VIEW 让动态名字
  与那份 list[int] 合一，动态侧再放别的元素种类就炸：
  `b = first(a); b.append("x")` 在旧后端答
  `TypeError: an int is required, got str`（CPython 正常打印）。六个形状
  （列表参数、字面量返回、dict 参数、模块容器、while 建造、条件返回）旧
  后端全部错。
  **修法**：`fn_reasons` 只看**返回语句**答的是什么——`held_value` 判
  "这个表达式的值可能是别人的吗"（name 在 held 里 / attribute / 非切片
  下标 / 调用的答案），`held_bind` 把循环/解包/match 捕获的目标并进 held，
  `held_stmts` 对块内每个绑定做流不敏感的不动点（参数与模块容器的对象、
  字段、元素、别人调用答案）；`is_unfresh` 遇到任何一个"fresh"答案即答
  False（调用点的答案按 COPY 装箱——COPY 才能换元素种类）；且
  `find_unfresh_functions()` 从模块开头挪到 `summarize_params()` **之后**
  （形参种类先定）。**探针**：六个程序在旧 ir2c 上全是上面那条错误
  `TypeError`，新 ir2c 与 CPython 逐字节相同；`test_ir2c_semantics.py`、
  `test_m5_benchmarks`、`test_wave9_ir2c`、`test_asan_ir2c` 与探针电池
  全绿。**混合答案保持 VIEW**：函数既有自己造的容器答案、又有别人可能
  持有的容器答案时（`return xs` 与 `return [0]` 两条路径），view 与 copy
  都不全对——view 保住 shared 支的身份（`b = f(a, 1); b.append(3)` 改的是
  `a`），fresh 支再放别的元素种类是**响亮 TypeError**（copy 会在 shared
  支上静默不改原 list，更糟）；自举前端 `fe_flush_text` 正是这个形状。
  `test_ir2c_a_mixed_answer_keeps_the_callers_list` 钉住两支
  （shared 支 = CPython，foreign 种类 = 响亮）。**教训**：分析"答案是谁的"必须从**返回**出发，读体只说明读过什么
  ——把"读过参数"当"答案是人家的"会让每个加工函数都交 view；view 不能
  换元素种类，静默错字节/假 TypeError 都从这里来。

- [x] **神谕 D2/D3：副本经派生值跟随、keeper 自身变更与经元素路径之分、常量下标
  （2026-12-12 夜间第 11 轮续，工作树 `w11-unpack`；`silu-conv.rs`
  +244/−13、2,137 个探针逐格对拍）**
  **背景**：神谕（Rust 参照）只按"持有副本的那一个名字"跟随答案副本；
  本轮 Python 平面的 E 把副本经派生值（拼接/重复/元素/切片/别名/推导式/
  元组目标）的跟随补齐后，神谕在同一族探针上还剩 77 格"主线接受、神谕/或
  两边都答陈旧值"的静默错答案。**修法**（`reference/rust/src/bin/silu-conv.rs`）：
  ①`kept_elements`/`keeps_elements` 认识 `+`/`*`（运算结果是新容器，留住
  两个操作数的元素；`field_stored_lit` 改走 `kept_elements`）；②
  `element_answer_sources` 认"持有副本的名字"与"keeper 的元素"
  （`kept_held_sources`），`x = [y]`、`x = [y[0]]`、`x = {'k': y}`、
  `x = [v for v in y]` 都登记；③`kept_follow`/`kept_follow_at`/`kept_push`：
  `x = y`、`x = y[0]`、`x = [y][0]`、`x = list(y)` 接管被读名字的记录
  （"名字**就是**副本" = 值是副本名本身，或值是 keeper 的一个元素——
  `the_copy = (rec.is_copy && is_name) || (!rec.is_copy && is_element)`）；
  ④`kept_mutate(root, through)`：经**元素路径**的变更（接收者/目标基座不是
  名字：`x[0].append(7)`、`x[0][0] = 9`、`x[0] += v`、`del x[0][1]`）才把
  keeper 的副本标脏；名字自身的结构/存储（`x.append`、`x[0] = v`）不动副本；
  ⑤赋值/元素存储/变更方法实参三个臂都跟随"经名字留住的副本"
  （`k2.append(y)`、`k2[0] = y`）；⑥D3 `kept_follow_subscript`：常量下标
  取容器表达式的一个元素（列表/元组/集合/字典字面量按位取，推导式取元素
  表达式 + 字面量可迭代对象），下标未知/越界/负数则每个元素都算；**元素的
  holder 就是副本本身**（经它的存储改副本），切片的 holder 只保留元素。
  **验证**：本轮开工时 D2 源码已被我误操作丢失（见教训），按行为重建后与
  保存的 D2 二进制在全部 2,137 个探针上逐格对拍：**除 5 格静默洞外行为
  完全一致**（2,040 格同拒、92 格同接受且 .ll 逐字节相同）；那 5 格
  （4 个常量下标 `x = [[get()], []][0]` 答 3 应 5，1 个
  `k2.append([get()])` 答 1 应 2）现在响亮拒绝。92 个接受格全部用 clang
  编译执行、与 CPython 逐字节相同。**门禁**：`tools/gates.sh --no-pytest`
  全绿（ll conv rustconv 36/36、ll conv pyll 36/36）；神谕相关 pytest
  （wave11_answer_call 的 38 个神谕钉、wave8_oracle_scope、wave7_alias_call、
  wave8_alias_assign、wave11_pydict_unbox、rust_return_types）全绿。
  **教训**：(a) **绝不在有未提交工作的树上 `git checkout <file>`**——这轮
  用它"恢复"一个文件，把 D2 的未提交源码抹掉了；正确做法是
  `cp` 备份/`git stash`/另开工作树，且先 `cp` 到 /tmp；(b) 源码丢了也不必
  重写整个分析——把行为对齐旧二进制（逐探针对拍判决 + .ll 字节）比重读
  记忆可靠；(c) 神谕与 Python 平面的"留副本的形状"要两侧同改，否则同一族
  探针一边静默一边响。

- [x] **答案副本经"程序自己造的值"跟随；keeper 自身的结构/存储 ≠ 经元素的路径
  （2026-12-12 夜间第 11 轮续，工作树 `w11-unpack`；`silu/typed_codegen.py`
  +640/−75、`tests/test_wave11_answer_call.py` 234 → 418 项）**
  **发现**：答案检查只按"持有答案的那一个名字"跟随副本——容器字面量/推导式
  留住的副本认字面量，调用点绑的名字认名字。程序在这之外造出的值全是盲区：
  拼接 `x = [get()] + []`、重复 `x = [get()] * 2`、取元素 `x = y[0]` /
  `x = [y][0]`、切片 `x = y[0:]`、别名 `x = y`、经 keeper 的推导式
  `x = [v for v in y]`、派生值上的元组目标
  `r, z = get() if c else (None, 0)`——一边原地改、另一边被读，编译平面答
  陈旧对象。本轮为这些形状新写的族（tt/t2/t3/t4/el/em/en + q/h/o/p，468 个，
  CPython 裁决）在主线上有 **185 格陈旧答案**（DIFF），
  典型 `x = [get()]; x[0].append(7); print(len(a))` 答 1（CPython 2）。
  **根因**：`_detach_bind` 只看"值是不是字面量/推导式/条件表达式/调用"，
  派生值（拼接/重复/取元素/切片/别名/建造调用）走的是"普通表达式"路——
  副本记录造出来即失去名字；元组目标的收养只认 `get()` 的答案本身，
  不认"答案是派生值"的形状；keeper 的变更一律按"副本变了"算（结构变化
  与经元素路径的变更不分）。
  **修法**：①`_alias_derives`/`_alias_derived_parts`——值会从部件造出新
  容器（拼接/重复/元素/切片/建造调用 copy/keys/values/items、条件表达式、
  内建 `list/tuple/set/dict/sorted/zip`）时按程序顺序走部件：拼接/重复的
  调用操作数**被消费**（`R` 记 `_alias_consumed`，记录退休——运算符拷的是
  它的元素，不是它），其余部件照常走值；②元组目标按**位置**收养：
  `_alias_answer_places` 给出被调方元组答案里可能留副本的下标
  （`_alias_operand_places`/`_alias_places_union`/`_alias_has_call`），
  `_alias_unpack` 按 `_alias_flat_targets` 摊平后逐位接管，嵌套容器字面量
  自带 `U` 括号（先走值、再绑目标名、`u` 收养）；③keeper 带**它自己持有的
  元素**（`U` 的第 6 参 `places`、`H` note、`holds` 字段）：名字自身的
  结构/存储变更（`x.append`、`x[0] = v`、`del x[1]`、`d.update`、别名
  `y = x` 经 `L` 链接）只是增删元素、不是副本变了；**经元素路径**的变更
  （`x[0].append(7)`、`x[0][0] = 9`，接收者/目标基座不是名字）才是。
  `_detach_change` 的 `structural`/`store` 标记对"持有者就是留下副本的名字"
  跳过"元素拷贝"一侧的标脏；④`attribute` 从 `_alias_derives` 撤出（typed
  字段读进 typed 名字是容器本身，动态名字里的字段归字段规则——
  `entry: list[str] = self.assigned` 否则会被误拒，`selfhost/ir2c.si` 是
  第一个撞上的）；⑤keeper 记录带 `holds`/`consumed`（A+B 的 H note 只在记录
  有 `holds` 时才生效——否则循环/解包目标被当成"只保留副本的容器"，经它
  的存储不标脏，wave8 的 6 类 `for_change_*` 与 `store_iter_li` 共 18 格
  回归为静默）；⑥**匿名容器表达式的元素/切片**把容器的元素当自己的：
  `b = [a][0]` 持有副本（经 b 的存储改副本）、`b = [a][1:]` 是只保留元素的
  新容器——`b = [a][0]; b[0] = 9; print(a[0])` 主线（与本轮第一遍）答
  `1 2` 应 `9 2`，现拒；⑦小：`_detach_live_change` 的答案分支点名
  **实际被改的名字**（`def f(n): y = x; y.append(7)` 曾报
  "it changes 'x' in place"，现报 'y'），调用处把真实名字传进去。
  **探针**（CPython 裁决，Python 平面）：s（552）主线 79 格接受 → 拒绝、
  2 个只读控制新接受（`s14_dictstore_readonly`）、0 静默；g（300）132 格
  接受 → 拒绝、0 静默；e（645）0 静默；l/h/o/p/q/p2/k（799）0 静默、9 格
  keeper 自身变更的误拒解除（`x = [get()]; x.append(7)` 等）、q1 修好；
  tt（280）160 个 REJECT 格全拒、92 个只读格全对、28 格保守拒绝、0 静默；
  el/em/en（137）0 静默。六平面复核新族：pybuild/siluc1 0 DIFF，ir2c 53 格
  接受、其余拒绝，wasm 未支持的形状全部响亮。**仓内程序**：三棵树
  （主线 / e（A+B+D）/ 本轮）扫 96 个程序——无新拒绝；本轮 .ll 与 e 树
  逐字节相同（只有 `wasm/examples/globals.si`、`late_globals.si` 两个
  与主线不同 = (d) 的已知变化）；`selfhost/ir2c.si`（主线接受、e 树误拒）
  恢复接受。**门禁**：`tools/gates.sh --no-pytest` 全绿；受影响 pytest
  15 个文件逐文件全绿（`test_wave11_answer_call.py` 418 项含 38 个神谕钉）。
  **教训**：(a) "值会留下元素"的每一类都要在**两侧**登记——Python 平面的
  `_alias_derives` 与神谕的 `kept_elements`；漏一侧就是一族单边静默；
  (b) 运算符（拼接/重复）的操作数是**被读**不是被留——它的副本记录必须
  在运算符处退休，否则"消费后改名"会留下假记录；(c) 元组目标的收养必须
  按位置问被调方（`_alias_answer_places`），"解包的目标名"不是 holder；
  (d) "keeper 变了"要分三层：名字自身增删（安全）、经元素的路径（副本
  变了）、源自身变化（读副本前必须拒）——混为一谈要么静默要么过拒；
  (e) **落 commit 前跑全量受影响 pytest 抓到了我这轮自己的 20 格回归**
  （波 8 的 `for_change_*`/`store_iter_li`/`escape_store_li`）：H note 的
  "持有元素"语义要与记录的 `holds` 字段成对，"值会留下元素"的新路径
  （匿名字面量的元素/切片）要同时把 holder 传进字面量的走法——探针族
  （本轮 tt/el/em/en 等）只覆盖了答案副本的形状，typed 名字进字面量的形状
  只有波 7/8 的钉板有。

- [x] **神谕：表达式里的调用也套用被调方摘要（`y = g(1)`、`print(g(1))`、`return g()`）
  ——神谕自己的静默错答案（2026-12-12，工作树 `w11-unpack`；`silu-conv.rs`
  +107/−59、`tests/test_wave11_answer_call.py` 224 → 234 项）**
  **发现**：(d) 条里记的"`x = g()` 里 g 改模块容器不打标记（已记录未修）"实测是
  静默错答案：函数里留着副本（`x = [get()]`）之后 `y = g(1)`，g 改模块容器 `a`，
  神谕答 `3 5`（CPython `5 5`）。**根因**：`kept_scan` 对语句的表达式只走
  `kept_scan_expr`（读名字），`kept_call_changes` 只在裸调用语句的臂里调用。
  **修法**：`kept_scan_expr` 递归走表达式里的每个调用，到调用节点时按裸调用语句
  的同一套处理（被调方 → 实参 → 调用可能改的东西，`kept_scan_call`）；`kept_scan`
  的 `call` 臂就是 `kept_scan_expr(&st)`。**连带两处**：①摘要的 `fg` 把"给出去了/
  存起来了"的模块名（`return a` 也进 `fg`）与"原地改了"的混在一起——每个调用都
  套用摘要之后，这会把每个"留着答案再读它"的程序都拒掉（连 `x = [get()]` 自己
  这一条都会把刚登记的记录标脏；3 个合法控制程序被拒）→ `AliasRec` 新增
  `mchg`（函数原地改的模块名，自身或经 `alias_replay` 传播），`kept_call_changes`
  只读它；②推导式从**字面量可迭代对象**读出的副本（`x = [v for v in [get()]]`）
  此前完全没登记（两个作用域都静默）→ `answer_check` 对每个 gen 的可迭代对象也走
  `literal_answer_sources`。**探针**（`/tmp/w12_survey/e/`，645 格 = 5 种 keeper ×
  21 个调用位置 × 3 种读 × 2 个作用域，CPython 裁决）：神谕 150 格静默 → 拒绝、
  75 格"碰巧对"（读陈旧副本的长度）→ 拒绝（与 Python 平面一致）、函数作用域的
  4 个只读控制照常编译且 = CPython；pybuild/siluc1 该族 0 静默（640 拒 + 5 控制），
  ir2c 369 MATCH / 276 拒、wasm 全部响亮 trap、解释器 645 全对。**门禁**：
  `tools/gates.sh --no-pytest` 全绿；神谕侧 7 个测试文件逐文件全绿
  （wave8_oracle_scope 1151、oracle_ir_validity 113、wave11_answer_call 234、
  wave7_alias_call 356、wave8_alias_assign 536、wave11_pydict_unbox 54、
  rust_return_types 35）。**教训**：(a) STATUS 里"已记录未修"的神谕条目要当作
  静默错答案候选逐条实测——这条实测就是静默；(b) 给"调用点套用摘要"新增任何
  位置一律读 `mchg`，不读 `fg` 的 G 标签；(c) 放宽/收紧前先把"合法程序"的控制
  探针放进族里（这次是 3 个控制程序变红才抓到 `fg` 的混淆）。
  **神谕在这一族仍有静默**（系统族 `/tmp/w12_survey/s/` 552 格里 58 格，见下一条
  的 Python 平面根因）：经元素路径的原地变更（`x[0].append(7)`，`kept_mutate` 只看
  根名）与二手 keeper（`y = get(); x = [y]` 之后改源读副本）——与 Python 平面的
  E 类同一族（值的形状、经元素的路径），随后与 Python 平面一并处理。

- [x] **留下答案副本的容器：先走值、再绑名（KEEPER 规则）——一族静默错答案
  （2026-12-12，夜间第 11 轮续，工作树 `w11-unpack`；`silu/typed_codegen.py`
  +248/−33、`silu-conv.rs` +89/−33、`tests/test_wave11_answer_call.py`
  169 → 224 项）**
  **发现**：(d)+(f)（e81ed58，未推送）把 `def get(v): return v, 5` 下的
  `r, z = get(t)` 从调用点拒绝改成接受之后，`t: list[int] = [7]`、
  `r[0] = 9; print(t[0], r[0], z)` **静默答 `7 9 5`**（CPython `9 9 5`）。
  主线在这一格是调用点拒绝，但同一族在主线上早就静默：无参的
  `def get(): return a2, 5` 下同一个解包答 `3 9 5`（应 `9 9 5`）；
  `x = [get()]`、`x = [a2 for _ in range(2)]`（推导式留 typed 容器）、
  `x = [a2 if c else 0, 1]`、`x = c and [a2]`、`x = [[get()] for _ in
  range(1)]`、`r, z = get() if c else (None, 0)`——改一边读另一边，答 `5 3`
  应 `5 5`（o10 是 `x = {get() for _ in range(1)}`：CPython 抛
  `TypeError: unhashable type: 'list'`，主线的文案不同）。
  **根因**：答案记录在"对它做点什么的语句"上登记，而所有**留着元素**的值都是
  先绑名（`_alias_bind` 的 `b` note）、后走值（`_alias_literal`）——副本记录
  造出来时绑定已经结束、找不到 holder，当场判"散"（loose）而死；元组解包
  （(f) 刚改的）按目标名当了 holder，holder 却是元组的元素，不是目标。
  **修法（Python 平面）**：`_alias_bind` 对字面量/推导式/条件表达式三类"会
  留下"的值（`_alias_is_literal`/`_alias_is_comp`/`_alias_is_branch`）先发
  `U [holders, unpacked]`，再带着 holder 走值（`_alias_literal`/
  `_alias_comp`/`_alias_stored_arg`：容器字面量的元素、推导式的元素表达式、
  条件表达式的操作数、嵌套调用的实参都按"被 holder 留下"登记），`f` note
  之后发 `u`；`_detach_answer_keepers` 让目标名接管这一趟走出来的每条答案
  记录（已被 `K`/`s` 持有的重新进 `suspect`，散的收养）；
  `_detach_answer_places(callee)` 给元组字面量返回值里每个可能留副本的元素
  下标（`return v, 5` → `[0]`），解包按位置收养。**神谕同形**：
  `kept_elements`/`keeps_elements`（字面量元素、推导式元素、条件操作数）进
  `literal_kept_names`（Kept 注册）与新的 `element_answer_sources`（答案
  来源）；跟不出的元素表达式按名拒绝。
  **探针**（h、o、p、q 四族 84 个，CPython 裁决）：pybuild/siluc1 主线 → 修后
  = 26 格静默错答案 → 拒绝、1 格 RAISE-DIFF → 拒绝、17 MATCH → MATCH、
  37 拒绝 → 拒绝、3 格 MATCH → 拒绝（条件表达式：不折叠条件，另一支会跑的
  程序也拒，与 `if` 块一致）、**零新接受**；神谕对主线 = 4 MATCH → MATCH、
  77 拒绝 → 拒绝、2 拒绝 → MATCH（h20、s8：只读的 keeper，来自 (d)）、
  1 RAISE → RAISE（i15 既有）；e81ed58 上神谕自己的 5 格静默（o1、o2、o5、
  o8、s6）现在按 Kept 文案拒绝。**仓内程序**：三棵树（主线 / e81ed58 / 修后）
  扫 96 个程序——无新拒绝，修后 .ll 与 e81ed58 逐字节相同（只有
  `wasm/examples/globals.si`、`late_globals.si` 两个与主线不同 = (d) 的已知
  变化）。**门禁**：`tools/gates.sh --no-pytest` 全绿（ruff、ir 37/37×2、
  ll 36/36×2、前缀快照 current、电池 445×6=2,670 格 0 findings、parity
  116/84/32、panicmsg 64/57/7）；受影响 pytest 15 个文件逐文件全绿。
  **教训**：(a) 放宽一个调用点等于给下游每一族"副本去了哪里"的形状开闸
  ——落地前把 keeper 探针族整体重跑一遍，不要只跑被放宽的那一格；
  (b) "记录在用它的语句上登记"遇到"容器留下元素"的值必然晚一步——凡是值
  会留住别的表达式的结果，先走值再绑名；(c) 解包的收养要按位置问
  `_detach_answer_places`，元组元素不是 holder。

- [x] **"注解 typed 实参传给把形参交回来的动态函数"从调用点过拒改为交给答案追踪
  （2026-12-11，夜间第 11 轮 `w11-alias-call`；`silu/typed_codegen.py` +75/−5、
  `silu-conv.rs` +65/−27、`tests/test_wave7_alias_call.py` +46/−4、新
  `tests/test_wave11_answer_call.py` 169 项）**
  **根因**：第 7 轮的 copy-back 检查在调用点只问"callee 会不会把副本交出去"
  （`esc`），交出去就一律拒绝——它没有"副本去了哪里"的信息。`def get(v):
  return v` 这种把形参原样交回去的 callee 让每个注解 typed 实参都被拒
  （`t: list[int] = [7]; get(t)` → 编译期拒绝，CPython 正常跑）；而第 9 轮的
  答案追踪（`_detach_answer*`）从调用点就在跟随这份副本。**修法**：别名摘要新增
  **`kpt`**（形参被别处留住：`keep.append(v)`、`o.items = v`、字面量元素、元组
  目标的元素；直接或经 `_alias_replay` 传播；`return v` 只算 `esc`），
  `_alias_sync` 在 `esc` 命中时问 `_alias_answer_only`：副本是调用点做的那一份
  （typed → dynamic）+ 形参没被留住 + `_detach_answer` 点名这个实参 → 交给答案
  检查；否则原句拒绝。被接受的调用**不再发 copy-back**（副本没被改过）。
  `_alias_unpack` 把元组目标（`r, z = get(t), 5`）的元素按目标名为 holder
  ——此前答案记录当场判死，`r[0] = 9; print(a2[0])` 静默答 3（既有第 9 轮漏洞，
  本提交顺带修好：`a2: list[int]` + `def get(): return a2` + `r, z = get(), 5`，
  主线答 `3 9 5`、CPython `9 9 5`，现在点名拒绝；只读元组目标照常编译且 = CPython）。
  **矩阵**：325 格（5 实参 × 5 callee × 4 绑定 × 4 用法）修前/修后各跑一遍、
  CPython 逐格裁决：41 格由拒转编译、54 格仍拒（换成答案检查的文案）、78 格保持
  第 7 轮原句（留住形参/反方向）、22 格元素或键种类与容器不符的程序由编译期拒绝
  改为**运行期响亮 TypeError**（Silu typed 答案；wave 7 对同一 callee 不带
  `return` 时已钉同一文案）、**零"CPython 答对而平面答错值"**。神谕同形镜像
  `keptp`，对新接受的调用 bail（"does not follow an answer out of a call"），
  留住形参的保持原句；97 个仓内程序 .ll 逐字节不变（神谕只改判定与文案）。
  **主会话复核**：`get(t)[0]`、只读答案、`def m(v): v[0] = 9; return v` 后只读
  （副本写回源）都 = CPython；改答案读源、`keep.append` 族仍点名拒；复现了
  主线的元组目标静默错答案（`3 9 5` vs `9 9 5`）。**仍是既有语言决定（用户裁决
  项，未动）**：答案上的 `r += [9]` 是全平面重绑（答 `2 1`，CPython `2 2`，
  `AUG_AFTER_ALIAS` 已钉）；`r, z = get()`（答案是装着副本的新容器）解包后改副本
  读源曾静默（2026-12-12 修好，见本节上一条）。

  **门禁**：`tools/gates.sh --no-pytest` 在组合树（(e)+(d)+(f)）上全绿：ruff、
  ir 37/37×2、ll 36/36×2、前缀快照 current（const 568,694 B / tagged 8,881 B）、
  电池 445×6=2,670 格 0 findings（parity 116 比较/84 一致/32 在基线、panicmsg 64/57/7）。
  **测试**：主会话在组合树逐文件跑：wave11_answer_call 169、wave7_alias_call 356、
  wave8_alias_assign 536、typed_codegen 105、multi_assign 69、wave11_pydict_unbox 54、
  ir_invariants 190、lint 1；交付树另跑：semantics_vs_cpython 467、asan_runtime 241、
  ir_invariants+scope_audit 193、rust_return_types+typed_codegen+alias_close_replays+
  flatten+repr+lint 161、inst_elem+unboxed_copy 506+2 skipped。
- [x] **神谕接受三类只读形状 + 晚绑定分析按"被调方读什么"（2026-12-11，夜间第 11 轮
  `w11-oracle-answers`；`silu/typed_codegen.py` +176/−26、`silu-conv.rs` +381/−59、
  `tests/test_wave8_alias_assign.py` 521 → 536 项）**
  **根因两处**：①`_late_module_names`（Python、自举孪生、Rust 三份同形）在**第一条
  调用模块函数的语句**就早退、且不问被调方读不读这个名字：`b = f()`（f 不读 b）被
  判成"b 可能在赋值前被读"，Python 平面降级成永不触发的运行期标志、神谕拒
  （`def h(): return b[0]` 因此编译不了）；另一方向不健全——早退之后才第一次被
  未绑定读到的名字没有标志（CPython NameError，两个编译平面答 0，主线同错）。
  现在每个模块函数（含类的 `__init__`）带"直接读的自由名 + 调用的模块函数"，沿
  调用图闭包到不动点；语句的调用只对被调方（传递）读到的名字计数，跟不上的被调方
  （方法、函数值、被模块/函数绑定的内建名、本模块没有体）按全量计数；扫描走完
  整个模块体取并集。**两个 wasm 示例删掉永不触发的标志**（`globals.si` 的 xs、
  `late_globals.si` 的 z——两者的读点都只在绑定之后被调用），其余 95 个程序
  `.ll` 逐字节不变，siluc1 与 Python 平面 95/95 一致。②神谕的 Kept 记录：函数里
  读模块级副本/源的"任意使用即拒"改为"某一边真被改过才拒"，函数内的改动只对相关
  名字拒，`convert_func` 出口不再丢掉模块记录（旧代码只让第一个函数看见它们，
  拒与不拒因此取决于函数书写顺序），并新增 `kept_call_changes`（裸调用程序函数时
  按摘要 `fg` 与它改的实参名打 source/copy changed）。
  **主会话复核**（独立探针）：`b = get()` 只读、`for k in get()`、`b = f()` 晚绑定、
  `f()[1]`/`xs[1][0]`/`d["a"][1]`/`f()[idx()]` 全部 MATCH CPython、与 siluc1
  且与神谕逐字节；8 格"模块副本被改/被读"矩阵里主线全拒、本提交只接受只读那格；
  **复现了主线两个静默错答案**：函数书写顺序一变（`def dummy()` 在 `get` 之前），
  主线神谕答 1 而 CPython 答 9（dict 版 v1、list 版 v3），本提交一律点名拒
  （"changed in place before, and the two would not be one object"）。
  `for` 臂按 `read_only_block` 接受只读循环体；下标基座是非名字表达式且求值为
  动态盒时走 `pyobj_subscript`（基座先、键后），raw 基座仍响亮拒；`f()[5]` 运行期
  IndexError 与 CPython 同。电池三条 "subscript base" 基线格转 MATCH（基线删 3 条，
  parity/panicmsg 两节不动）。**仍拒（旧字母表缺口，响亮）**：a06 返回类型推断、
  a08/a13 `print(实例)`、a09 typed dict 字面量传 typed dict 形参（两 Python 平面也拒）、
  a12 对答案调方法、a15 `subscript_assign` 基座；`x = g()` 里 g 改模块容器不打标记
  （2026-12-12 实测为静默错答案并修好，见 §四上一条）。**教训**：(a) "晚绑定"
  不是"有没有调用"，而是"这次调用的被调方读不读这个名字"，且必须扫全集（早退是
  不健全）；(b) 按名字跟副本的表在函数边界恢复时，宁可保留模块记录——恢复成
  "进入时的非模块记录"会让第一个函数之后的函数都看不见模块副本，静默错答案；
  (c) 复核"更早的静默错答案"要用会改变书写顺序的探针（v1/v3 就是加一个哑函数
  才复现的）。

  **门禁**：`tools/gates.sh --no-pytest` 在组合树上全绿：ruff、ir 37/37×2、
  ll 36/36×2、前缀快照 current（const 568,694 B / tagged 8,881 B）、
  电池 445×6=2,670 格 0 findings（parity 116 比较/84 一致/32 在基线、
  panicmsg 64/57/7）、慢层 test_asan_compiler 38 passed。
  **测试**：主会话在最终树逐文件跑：wave8_alias_assign 536、bind_edges 38、
  multi_assign 69、typed_codegen 105、ir_invariants 190、rust_return_types 35、
  wave11 54、lint 1；交付树另跑：semantics_vs_cpython 467、asan_runtime 241、
  rust_oracle_ir_validity+lint 114、repr_equivalence+scope_audit+flatten 20、
  wave7_alias_call 356。
- [x] **动态值 → 带类型 dict 的解箱（2026-12-11，夜间第 11 轮 `wave11-rawdict`；
  `silu/typed_codegen.py` +53、`silu-conv.rs` +420/−23、`const_prefix.ll` 567,684 → 568,694 B、
  `tests/test_wave11_pydict_unbox.py` 新 54 项）**
  **根因**：`_unbox` 是"动态值 → 带类型槽"的唯一岔口，int/float/bool/str/实例与 list 家族
  （`pylist_to_rawlist`/`_str`/`_f64`）各有受检解箱器，dict 家族一个都没有——于是
  `def g() -> dict[str, int]: return get({"k": 7})` 以及所有把动态值交给注解 dict 的路径
  （带注解的返回、`ann_assign`、带类型形参、字段）都在编译期 `cannot unbox into
  rawdict_si`；神谕更早（此前根本没有 `dict[...]` 返回/形参类型）。**修法**：新增
  `pydict_to_rawdict_{ii,if,si,sf,ss}`（`__init__` 里 `_create_alias_sync_runtime` 之后、
  `pyobj_pow` 之前；内部复用别名调用的 `rawdict_replace_from_pydict_int|_str`——同一
  entry 扫描、同一 tag 检查、同一文案：`expected a dict` / `expected an int dict key` /
  `expected an int value` / `expected str` / `expected a float value`）；`_unbox` 按种类派发，
  `dict[str, Json]` 没有边界转换器，保持编译期拒绝。**数是 CPython 的**；错种类是运行期
  TypeError（CPython 不检查注解）；有损读两例已钉：`dict[str, int]` 里 True 读出 1、
  `dict[str, float]` 里整数读出 `2.0`（注解在 typed 平面就是转换，`x: float = 2` 同）。
  **副本可见性**：wave-10 的脱钩副本追踪自动覆盖 dict——改副本后读源，编译期点名拒绝
  （`e = g(); e["k"] = 9; print(src["k"], e["k"])`）；只读形状照常编译。
  **神谕镜像**：`dict:*` 种类（返回、两处形参注解表、调用点实参与返回值解箱、`e = g()`
  的 dict 槽登记、函数局部 `d: dict[str,int] = <动态值>`——此前发 `pystr_to_rawstr`，把盒子
  当 str 读，合法程序运行期假错）。**主会话复核抓到的坑**：神谕新接受"动态值 → dict"的
  **三种**复制点后，`h(get(z))`（被调方原地改形参）、`return get(src)`（源是模块级名字、
  调用方改答案后读源）、`d: dict[str,int] = get(z)`（改副本后读 z）它都答出了错字节
  （`9|1`、`1 9`、`9 9` 应为 `9|9`、`9 9`、`9 9`）**且程序其余部分全对**——静默错答案。
  修：①调用点用既有的 `alias_needs_back`（加 noun 覆盖参数，dict 用 `Some("dict")`）
  判"被调方会不会改这份副本"，会则按 Python 平面同一句拒绝
  （`… a rawdict_si parameter has no copy-back yet`）；②返回值与函数局部 `ann_assign`
  用新的 `dyn_unbox_is_fresh`（`dyn_answers`/`dyn_value`：字面量/推导式链 → Fresh；
  函数答案只来自它自己的形参与"新鲜"实参 → 沿调用链映射；名字/字段/方法/未知 → Unknown）
  ——只有盒子是"没人别处持有"的新鲜值才接受，否则响亮 bail。神谕因此比 Python 平面保守：
  只读但源是名字的 `d: dict[...] = get(z)` 也拒（Python 接受），已文档化。三个形状钉进
  `test_wave11_pydict_unbox.py` 的 `ORACLE_BAILS`。
  **顺带修的既有发射分歧**（神谕补上 dict 形参后，电池探针 `func/typed_container_params`
  第一次被 parity 比到才暴露）：`total([1,2,3])` 的 list 字面量实参在 Python 平面先
  `create_list` + 逐元素装箱 + `pylist_to_rawlist`（神谕原来直接 `rawlist_new` +
  `rawlist_push`，`list:float` 改为响亮 bail）；函数里 `for x in xs` 的 for 目标 alloca
  在 Python 平面先于 `riter_idx`（神谕注册顺序改过来，只动序言顺序，IR 语句不变）。
  **数字**：9 个形状 python == siluc1 == silu-conv 逐字节（5 种 dict 种 + 带类型形参 +
  函数局部 ann_assign + bool 键/值）；12 个探针 × 4 平面（7 成功形状 = CPython 逐字节，
  5 错配形状运行期 TypeError rc=1）；前缀纯新增 40 行（`git diff --numstat` = `40 0`），
  36 个语料 .ll 切掉该块后与主线逐字节相同；电池 445×6 = 2,670 格 0 发现（
  `func/typed_container_params` 四个平面 MATCH，基线删 4 条 STALE）。
  **仍响亮（既有字母表缺口，非本次）**：神谕 `print(<typed dict>)`（整只 dict 打印）、
  模块级 `d: dict[str,int] = <动态值>`（"dict init" bail）、带类型 dict 字段赋值、
  `-> list[int]: return [1, 2]`。**教训**：(a) 新接受一条"跨表示复制"的路径，必须回答
  "这次复制能不能被程序看见"——两个转换器平面要一起问，神谕没有追踪器就必须拒；(b) 探针
  电池的 parity 只有双方都接受才比较，接受面扩大后才会第一次比到老分歧；(c) 复核代理交付
  要自己写"被调方原地改"与"源是名字"的探针——代理的 12 个探针全是只读/对比形状。

  **门禁**：`tools/gates.sh --no-pytest` 全绿：ruff、ir 37/37×2、ll 36/36×2、前缀快照
  current（const 568,694 B / tagged 8,881 B）、电池 445×6=2,670 格 0 findings（parity
  113/81/32、panicmsg 64/57/7 全在基线）、GitHub CI 结论行 PASS。
  **测试**：每个文件一个进程：wave11 54、rust_return_types 35、
  wave10_unboxed_copy 57+2 skipped、dict_ops 36、asan_reachers 61+2 xfailed、
  runtime_reachability 8、ir_invariants 190、repr_equivalence 15、
  wave8_alias_assign 521、semantics_vs_cpython 467、asan_runtime 241、lint 1。
- [x] **wasm 后端：被调名不是函数 → typed 平面的运行期 TypeError（2026-12-11，
  wave11）**：`emit_expr` 的调用臂三条"名字绑到非函数的值"的路径（函数自己的
  形参/局部量，含 `for i in range()` 头里的局部 range；模块绑成变量的内建/类名；
  裸模块变量被调）都只发 `unreachable`——trap 有退出码、也有 CPython 的 stdout
  前缀，所以 TRAP 探针一直绿着，答案却是 trap。现在按 typed 平面**运行期**的
  约定：`TypeError: '<type>' object is not callable (line N)` 打到 stdout、退出 1。
  类型词取槽的静态种类（记录实例走不透明 i64 槽 → `int`；未知种类/Json → `object`）；
  实参先求值（`drop_args` 拆出 `drop_arg_values` / `drop_args_not_callable`），
  顺带把两处可见顺序对齐：`input` 的 prompt 是调用的输出（被调名不是函数时不打），
  记录构造器的 `$def` 检查移到字段实参之后。运行期件 `$panic_type`（EXTRA）+
  条件 `exit` 导入：**61/61 示例+基准 WAT 逐字节不变**（没有既有程序用这族形状）。
  在 typed 平面确实走运行期的形状上三平面逐字节相同
  （`xs = [1]; print(xs())`，`test_wave9_names` 的 RUNTIME 钉）。
  门禁：wasm_gates 全 8 步绿（L2 gate 25/25 trap → 22 trap + 4/4 notcall）；
  `gates.sh --no-pytest` ALL GATES GREEN。**仍响亮**：内建实参数量/种类、
  `range(1.5)`、方法元数/AttributeError 这类 TypeError 仍是裸 trap（文案不归本轮）；
  ir2c 对 `def g(range)` 的 for 头仍答 0|1|2（NO-RAISE，既有）。

  **门禁**：rc=0 ALL GATES GREEN（ruff、ir 37/37 ×2、ll 36/36 ×2、前缀快照 current（const 567,684 B）、电池 445×6=2,670 格 0 findings）；wasm 层全绿：L2 门禁 36/36 match + 22/22 trap + 4/4 notcall + 17/17 refuse + 8/8 parse-refuse + 16/16 loud + 13/13 match + 14/14 entry、run 4/36 三方一致 + 32 响亮、corpus 17/17、shim 252/252、wat2wasm 61/61、compile 31/31；其余程序的 WAT 61/61 逐字节不变。
  **测试**：7 个受影响测试文件逐个进程全绿：test_wave9_names 365、test_call_arity 348、test_frontend_agreement 127、test_ir_invariants 190、test_repr_equivalence 15、test_asan_runtime 241、test_lint 1。
- [x] **解箱副本（动态 → typed）无人追踪：两族静默错答案根治（2026-12-11，
  §四）**：typed 名字从动态值绑定（`ys: list[int] = v`、typed 结果函数
  返回它、`object` 字段/动态元素/callee 答案解箱）在编译平面上是**拷贝**
  （`pylist_to_rawlist`），CPython 绑同一个对象；反方向（typed → 动态）自
  第 8 轮由 `_detach_*` 跟随，本方向无人跟随——`def f(v): ys: list[int]
  = v; ys[0] = 9; print(v[0], ys[0])` 在两个 typed 平面打 `7 9`（CPython
  `9 9`）；被调函数留存形参（`keep.append(v); return v`）时 typed 结果
  再解箱一次，`ys.append(9); print(keep[0])` 打 `[7]`（CPython `[7, 9]`）。
  现在同一追踪器建 **unbox 记录**：源的身份取名字的 provenance、动态名字
  当前绑定的序列 `("d", name, serial)`（重绑定即退休，`_detach_dyn_rebind`；
  `_detach_dyn_lives` 判它是否活过作用域）、`object` 字段名、动态元素，
  以及 callee 的 **`kp`**（它把形参存进哪个动态容器——`esc` 把 `return v`
  也算进去，不能当"留存"）；摘要另加 **`fs`**（只增长容器：append/insert/
  add/extend/push——元素的拷贝不被它改写）。只增改若这些事件：改副本读源、
  改源读副本、函数改副本而源活（"gives the change to nobody"）、typed 结果
  答案并源活（调用点逐次跟随：`_detach_answer_copy`，结果种类决定调用点
  是否解箱）。**只读用法、`list(v)`、源随作用域消亡、动态绑定照常编译**。
  探针 u01-u12/d01-d18：12 个静默错答案 → 全部点名拒绝；语料 94 个
  手写程序 `.ll` 逐字节不变；136 格回归矩阵仅 `loc_id_viat_stale`、
  `loc_loc_viat_stale`（WRONG → 拒绝）与 `locesc_*` 一族（只读也被保守
  拒绝：其"改副本读 keep"兄弟在改前实测答 `[7]` 应 `[9]`）；新矩阵 65 格
  零静默错答案；新钉 `tests/test_wave10_unboxed_copy.py`（57 项）。神谕
  在这些形状上要么 bail（u03/u12/d02/d04/d11/d17），要么接受后运行期响亮
  `TypeError`（u01 等），无静默错答案，未改。

  **门禁**：rc=0 ALL GATES GREEN（ruff、ir 37/37 ×2、ll 36/36 ×2、前缀快照 current（const 567,684 B）、电池 445×6=2,670 格 0 findings）；本笔不改发射：95 个仓内程序 .ll 与落地前逐字节一致。
  **测试**：11 个受影响测试文件逐个进程全绿：test_wave10_unboxed_copy 57 passed + 2 skipped、test_wave8_alias_assign 521、test_wave7_inst_elem 449、test_alias_close_replays 3、test_rust_return_types 33、test_ir_invariants 190、test_scope_audit 3、test_typed_codegen 105、test_repr_equivalence 15、test_lint 1、test_flatten_codegen 2。
- [x] **内建实参种类（2026-12-11，第 10 轮 `wave10-builtin-kinds`）**：
  263 探针 × 7 平面的矩阵把"内建 × 实参种类"扫穿：两个 typed 平面
  11 个 SIGSEGV（全是 `sum` 族——`list_sum` 把任何盒当 list 结构读）
  加一批"文案与 CPython 不同"。根治三件套：①`list_sum` 经
  `pyobj_iter_keys` 取元素（dict 折叠键、str 折叠字符、
  `sum({1: 2})` = 1 与 CPython 一致），不可迭代的盒由 iter_keys 带
  类型名拒绝；②静态可知的错种类在调用点编译期拒绝、文案 = CPython
  （`sum([1, 2], "a")` 的 strings 文案、`ord(5)` 的
  `expected string of length 1, but int found`；CPython 的优先级照抄：
  可迭代种类 → start 类型 → 折叠），`None` 字面量实参编译期拒
  （`sum(None)` / `list(None)` 不再是运行期空指针）；③动态值在
  内建入口按标签检查（`pyobj_require_tag` 的调用点孪生
  `_builtin_kind_gate`，`chr`/`ord`/`int`/`float`/sum 的 start），
  panic 走 `pyobj_panic_fmt` 带类型名；连带动态算术二元（`+ - * // %`
  位 移位）的 mismatch panic 补上两个操作数的类型名（CPython 逐字），
  `pyobj_len_raw`/`rawstr_ord` 同轮。**前缀字节变了**
  （const 565,157 → 567,684 B；`pyobj_type_name`/`pyobj_panic_fmt`
  提前到 `_create_pyobj_operations` 开头、`_create_generic_iter_
  runtime` 移到 `list_sum` 前），用户代码段逐字节不变（fib/string/
  dict/scope_shadow 四文件 diff 分类核对）；唯一用户段新发射是
  `ord("a")` 一类字面量实参的 6 条标签测试（自举源
  `llvmlite.si` 的 `ord("0")` 同形，两平面一致）。**写进转换器的代码不能对字符串用
  `%` 格式化**——自举子集里 str % str 是模运算（第一版
  `_builtin_kind_gate` 的 `message % name` 在 siluc1 上变成对
  pyobj_mod 的调用，转换器自己 panic 并把 panic 文本写进 stdout 的
  .ll 通道）——None 字面量的编译期拒绝用 `.index("%s")` + 切片拼接
  手工替换。**别把内建的实参
  种类检查写成每个发射点一份**：编译期拒绝走
  `_refuse_sum_iterable` / 各臂的一次 `raise TypeError`（文案 =
  CPython 去掉类名前缀），运行期一律 `_builtin_kind_gate` +
  `pyobj_panic_fmt`。**仍开着**：运行期才出现的 None（`sum(f())`
  在 pyobj_add 段错误——用户裁决项）；ir2c 的 `len(动态 int)` 答 0、
  `int([1,2])` 答 0；wasm 的 chr/json_tag 老边界；解释器实例运行期
  名字是 `'SiluInstance'`；`int("ab")` 的 ValueError 缺字面量。
  测试 `tests/test_wave10_builtin_kinds.py`（期望值现场取 CPython）。

  **门禁**：rc=0 ALL GATES GREEN（ruff、ir 37/37 ×2、ll 36/36 ×2、前缀快照 current（const 567,684 B）、电池 445×6=2,670 格 0 findings）；**输出变化**：运行时前缀新增 pyobj_type_name / pyobj_panic_fmt / 内建种类门，所有程序的 .ll 在运行时前缀段变化（用户代码逐字节不变：85 个差异文件的全部 diff 段都在前缀内）。
  **测试**：9 个受影响测试文件逐个进程全绿：test_wave10_builtin_kinds 185、test_wave3_runtime 36、test_ir_invariants 190、test_call_arity 348、test_semantics_vs_cpython 467、test_asan_runtime 241、test_repr_equivalence 15、test_dynamic_semantics 334、test_lint 1。
- [x] **别名闭包的全量重放改为工作清单（2026-12-11，第 10 轮
  `wave10-compile-time`；全部输出逐字节不变）**：2744198 的别名分析每次
  close 都把"迄今走过的每个函数的事件表"重放到不动点，而转换是逐函数
  进行的——每次有函数被走过就再来一轮全局 close，深调用链上是函数数的
  平方。自举转换器编 `selfhost/silu_fe.si` 的 CPU 时间因此翻倍
  （fe86f42 1.08 s → 3a6f906 2.41 s user，四取最小；cProfile：
  `_alias_close` 占 1.29 s / 3.32 s）。现在每份摘要带 `due` 标记
  （新走出的 / 被调方摘要变过 / 被调方摘要刚诞生），静态调用边在
  `_alias_site` 记进 `_alias_callers`（含自递归边），close 只重放输入
  变过的摘要、顺序仍是每轮的行走序——重放的写入都是"只增集合"，输入
  没变的摘要重放必无变化，跳过即不可见；摘要里 tag 落位的次序（拒绝
  文案的取舍）与全量重放一致。重放次数 12,959 → 339（silu_fe.si），
  F 个函数的链上 90/324/3,320 → 34/70/238（F=12/24/80，线性）；
  10,000 行的链 30.0 s → 13.9 s user，25,000 行的链原来膨胀到
  12.6 GB 常驻内存后无输出异常退出（time 报 terminated abnormally，
  曲线脚本当时把 stdout 丢到 /dev/null，失败不可见），现在 rc=0
  90.1 s 编完（22 MB .ll）。silu_fe.si 的峰值内存 1.94 → 1.18 GB。
  语料 37 文件 siluc1/rust 两平面、95 程序 sweep、Python 平面全部
  逐字节不变；harness 四平面全绿（ir 37/37 x2、ll 36/36 x2）。结构钉
  `tests/test_alias_close_replays.py`（计数随链长线性、与无调用的
  语句数无关；改前代码上红）。**教训**：(a) "每次 close 全量重放到
  不动点"在增量使用的场合（逐函数转换中每走一个函数就 close 一次）
  是平方——单调数据流用工作清单，跳过"输入没变的重放"不改变不动点
  也不改变重放序列的次序；(b) 拒绝文案由"摘要集合的插入序"里第一个
  拒绝的 tag 决定——任何改变重放次序的优化必须先证明"跳过的重放是
  无写入的"，再用全量字节对拍背书；(c) 大输入上计时必须留下 rc 和
  输出字节数——旧算法在 25k 行上"76~151 s"其实是死前耗时，脚本把
  stdout 丢进 /dev/null 就看不见了。

  **门禁**：rc=0 ALL GATES GREEN（ruff、ir 37/37 ×2、ll 36/36 ×2、前缀快照 current（const 565,157 B）、电池 445×6=2,670 格 0 findings）；95 个仓内程序 .ll 与集成树逐字节 0 差异；主会话在 rebase 后的树上复测 selfhost/silu_fe.si 的转换 CPU：2.70 s → 1.58 s（best of 3 用户态）。
  **测试**：8 个受影响测试文件逐个进程全绿：test_alias_close_replays 3、test_wave8_alias_assign 521、test_rust_return_types 33、test_ir_invariants 190、test_repr_equivalence 15、test_asan_runtime 241、test_lint 1、test_flatten_codegen 2。
- [x] **模块层的名字与生成代码自己的符号同名 → 响亮拒绝（2026-12-11，第 10 轮
  wave10-cnames）**：模块变量/模块级 def 取了运行时定义或声明的符号名
  （libc `printf/malloc/free/exit/pow/getchar/snprintf/strlen`、运行时
  `rawstr_append/pyobj_eq/silu_panic/create_int/list_append`、运行时全局
  `silu_true/char1_pool/cpoff_tab/__silu_line`、私有入口名
  `__silu_user_main/__silu_main_var/silu_fn_table`）时，两个 typed 平面与
  Rust 神谕同一句文案拒绝（`'printf' is a name the generated code already
  uses (a runtime, C, or entry symbol): choose another name for the
  module-level binding`）。修前的实际行为（探针
  /tmp/wave10_cnames/probes/，基线数字 base_*.txt）：`printf = 5` +
  `print(printf)` 在 siluc1 上 SIGBUS（调用 `@"printf"` 解析到全局槽）、
  pybuild 以 clang 碎片拒绝、神谕 BADCODE；`malloc = 5` 一族 siluc1 静默
  接受（二进制是地雷）；`__silu_line = 5` 在 siluc1 上打出 2（行号计数
  器，静默错答案）；`def pow` siluc1 SIGSEGV；`main = 6` +
  `__silu_main_var = 5` 三个平面都答 `5 5`（main 改名占用了用户自己的
  `__silu_main_var` 槽）；`def main` + `def __silu_user_main` 静默接受且
  用户定义被改名覆盖；`def main` + `__silu_user_main = 5` 曾以错误的
  rebind 文案拒绝。全集从发射的运行时文本推导：Python 平面在运行时创建
  完成后读 `module.globals`（.ll 渲染器打印的同一张表）+ 三个私有入口名，
  在 `convert()` 里 `function_defs` 逐名查（先于入口改名，`main` 豁免）、
  `_module_name_clashes` 里模块绑定逐名查（先于 rebind 查，`main` 豁免——
  它有自己的改名/字面量规则）；神谕扫内嵌前缀快照里每个 `@"` 名字 +
  同三个私有名（`function_symbols` 顺带携带 func_def 节点供注解检查）。
  **第二个机制（协调者升级的静默错答案）**：clang 对 C 数学函数名
  **见名折叠**——模块级 def 取一元 25 名（`sqrt/exp/log/log2/log10/
  exp2/log1p/logb/sin/cos/tan/asin/acos/atan/sinh/cosh/tanh/erf/floor/
  ceil/round/trunc/nearbyint/rint/fabs`）或二元 3 名（`atan2/fmod/
  remainder`）且没有注解证明其它表示（`-> int`、`(n: int)`、`->
  object` 都算证明；**全无注解也算可疑**——种类从函数体/调用点推断出
  float 时照样折叠，`def sqrt(x): return 42.5` 打 1.414）→ 同文案拒绝。
  修前三个平面静默答 libc 的数（`def sqrt(x: float) -> float: return
  1.5` 打 1.4142135623730951；体改 2.8 也打 1.414；同一份 .ll -O0 答
  体、-O1 答 libc；与 alwaysinline 无关）。名单是本工具链的**经验钉**
  （45 个候选名逐名探针矩阵，脚本 libm_probe*.sh）；`cbrt/hypot/
  fdim/fmax/fmin/erfc/tgamma` 等与其它原型（`floor->int`、`abs->int`、
  三参 `fma`）实测不折叠、照常编译 = CPython。wasm 平面对这一族本来就
  对 → 拒绝只放进 .ll 转换器侧，**不进**三前端共享的
  `_front_end_refusal`。函数局部量/形参/嵌套 def/for 目标照常编译 =
  CPython（alloca 与提升名都不是模块符号）；类名不进符号表，
  `class printf` 照常；模块**变量**取名 libm 名（`sqrt = 5`）是普通
  全局、无折叠、照常。解释器不动（参考平面）。语料 36 .ll、ir 37/37
  逐字节不变；新门禁 `tests/test_wave10_cnames.py`（108 项：从发射 .ll
  推导全集 278 个合法名逐个钉 + libm 名单逐名钉 + 三平面同文案 +
  局部量族 = CPython + 豁免钉）。
  **仍开着**：ir2c 与 wasm 后端同族形状未做同样拒绝；类方法改名碰撞
  （类 `C` 方法 `m` → `C__m`，模块级 `def C__m` 覆盖它——探针
  m39_method_mangle：CPython 本就因注解 NameError，三平面答用户定义）；
  `selfhost_build.py` 的 cargo 步骤失败时不失败整体（本轮观察到
  E0308 后 rc=0、陈旧神谕二进制被保留——发现未修）。

  **门禁**：rc=0 ALL GATES GREEN（ruff、ir 37/37 ×2、ll 36/36 ×2、前缀快照 current（const 565,157 B）、电池 445×6=2,670 格 0 findings）；95 个仓内程序 .ll 与集成树逐字节 0 差异。
  **测试**：9 个受影响测试文件逐个进程全绿：test_wave10_cnames 108、test_rust_return_types 33、test_ir_invariants 190、test_repr_equivalence 15、test_asan_runtime 241、test_lint 1、test_flatten_codegen 2、test_scope_audit 3、test_typed_codegen 105。
- [x] **调用点的名字解析 + 模块布局三条共享关卡拒绝 + 神谕镜像 main 调用点改名
  （2026-12-10，夜间第 9 轮 `wave9-names`；`silu/typed_call.py`、`silu/typed_codegen.py`、孪生重生成、
  `silu/importer.py`、`selfhost/silu_fe.si`、`reference/rust/src/main.rs`、`reference/rust/src/bin/silu-conv.rs`；
  36 语料 `.ll` 三个转换平面逐字节一致，相对基线用户程序字节不变）**：编译平面的调用
  派发**先看内建名**，程序在那个名字下绑了什么都不管——`def sum(n: int) -> int` + `sum(7)` 把实参装箱丢给内建 sum（两个 typed 平面 SIGSEGV）；
  `def str/int(n) -> int` 答 7（内建的答案，CPython 42）；`sum = 5` 后 `sum("abc")` SIGSEGV、
  `len = 5` 后 `len("abc")` 答 3（CPython 抛 TypeError）；`def g(len): return len([1, 2])` 答内建的。
  **A 修法**：被调名按**读它**的规则解析（`_callee_is_bound`）——所在函数的形参/局部量 → 模块级绑定
  （def 或模块任何位置的赋值绑定）→ 才是内建。所有"按名字答内建"的臂都先问这一句：调用本身、
  for 头/推导式迭代对象上的 `range`、`enumerate`、`len(range(...))`/`list(range(...))` 折叠、
  调用答案给名字定的种类、定值分析里"循环必然执行"的证明。槽种类装不下函数 → 编译期拒绝，文案 =
  CPython 的 TypeError + 名字是什么（`'int' object is not callable: 'len' is a module variable,
  not the builtin` / `'len' is a variable of the function 'g', not the builtin`）；动态槽 → 运行期
  `TypeError: 'int' object is not callable (line N)`（零参的按值调用此前落到 `call to unknown
  function`）。模块层的调用按该语句之前的绑定解析（`sum = 5` 之上的 `print(sum([1, 2]))` 仍是内建）。
  **B 修法**（三条都在 `_front_end_refusal` 那张表里：`_flag_module_layout` 先走一遍模块自己执行的
  语句、给违例节点打上文案标记，表先答标记；两个手写前端在 `parse_module` 末尾走同一遍；解释器不动）：
  ①模块级控制流里的 def；②模块级同名 def/class 第二次定义（两次定义不同才拒）；③模块层在 def 之前
  读函数名。**C 修法**：神谕 `rename_main_callsites` + 用户 main 的函数体最后发射（Python 平面是
  `pop` 再插回 `function_defs`）+ 同名 def 只转换最后一个（Python 平面的 dict 一直如此；神谕此前
  两个都发射，clang 重复符号）。
  **证据**：新门禁 `tests/test_wave9_names.py`（365 项；基线树上 219 failed / 53 errors / 93 passed
  → 修后全绿；期望值全部现场取自 CPython，`@export` 与记录类的形状取自解释器）。
  **门禁**：`tools/gates.sh --no-pytest` rc=0 全绿，落地树上（主线 + 前两笔）复跑：137 个文件逐个进程：11,185 passed / 278 skipped / 13 xfailed；红 2 个（`test_cli` 1 例、`test_wave7_inst_elem` 11 例——都是测试程序自己的写法踩了新规则，修好后分别 20 passed 与 449 passed），其余 135 个文件 0 红。
  受影响的 pytest 清单（一次一个进程，串行，**rebase 后在 3bd896b 之上复跑**）：18 个文件
  全绿，共 4,214 passed + 104 skipped、0 failed——test_wave9_names 365、test_call_arity 348、
  test_wave8_entry_exit_code 604、test_wave8_oracle_scope 1115+104 skipped、
  test_wave8_alias_assign 499、**test_rust_return_types 33 passed（2744198 上曾有 5 条红，
  3bd896b 的 wave9-alias-ret 已修，rebase 后在本轮改动旁边跑通）**、test_semantics_vs_cpython
  467、test_asan_runtime 241、test_ir_invariants 190、test_frontend_malformed 132、
  test_frontend_agreement 127、test_rust_oracle_ir_validity 113、test_typed_codegen 105、
  test_repr_equivalence 15、test_inline_policy 5、test_scope_audit 3、test_flatten_codegen 2、
  test_lint 1。`tests/test_call_arity.py` 里 `g = inc; g()` 一例从"编译期拒绝"改为"运行期
  `TypeError: inc() takes exactly one argument (0 given)`"（被调名字是程序的模块变量，
  调用走按值分派；已从 MUST_REJECT 挪到 MUST_PANIC）。全量逐文件 pytest
  （`tools/pytest_per_file.sh`）：rc=0 ALL GATES GREEN（ruff、ir 37/37 ×2、ll 36/36 ×2、前缀快照 current（const 565157 B）、电池 445×6=2,670 格 0 findings）；wasm 层 8 步全绿（shim 252/252、run 4/36 三方一致 + 32 响亮、L2 门禁 36/36 match + 25/25 trap + 17/17 refuse + 8/8 parse-refuse + 16/16 loud + 13/13 match + 14/14 entry、corpus 17/17、wat2wasm 61/61、compile 31/31）。
  **组合**：本笔与 C 后端那笔各自全绿，合在一起 `tests/test_wave9_ir2c.py` 红 4 例——新的共享关卡把
  模块级同名 def/class/enum/main 在前端就拒了，后端自己的同名拒绝经流水线到不了；这 4 例从该
  文件移出（170 → 166），形状由 `tests/test_wave9_names.py` 覆盖，ir2c 对直接喂给它的 IR 仍
  按名拒绝。
  协调者探针 b01–b20：b01/b04/b15/b16 五平面 MATCH（修前 pybuild/siluc1 段错误或答错）；
  b02/b03/b05/b06/b14 编译期点名拒绝；b07/b08/b18/b20 三个前端同一文案拒绝；b12/b13 神谕 = siluc1
  逐字节。自备探针族（内建名下的用户函数 16 名 × 若干形状 + 模块变量/函数变量作被调名等，773 个程序）：
  typed 平面与神谕上除既有缺口外全部符合规则（逐类清单见最终报告）。两树扫描 92 个程序
  （examples / benchmarks / selfhost / wasm examples / irvm probes）`siluc1` 输出 91 个逐字节相同，
  唯一变化是 `selfhost/silu_fe.si` 自身（前端源码多了 202 行，三个转换平面对它仍逐字节一致）；
  94 个仓内 `.si` 全部仍被接受，同一输入下新旧前端输出的 IR 逐字节相同。
  **行为变化（不是错答案）**：函数体里按内建名调用一个模块在调用之后才赋值绑定的名字
  （`def g(): return len("ab")`、`print(g())`、`len = 5`）——CPython 答内建，编译平面现在拒绝整个
  程序（与"函数读模块变量"的既有规则一致）。`print` 名下的程序没有改名对照（程序自己的 print 调用
  变成了用户函数）。
  **裁决点（我做的，可改）**：B2 对**逐节点相同的重复定义**不拒——压平器生成的 `typed_codegen_flat.si`
  把 `_builtin_all/_builtin_sorted/_builtin_zip/_builtin_repr/_builtin_bool` 各定义两遍，严格版会让
  siluc1 自己建不出来；要严格版得先改 `tools/flatten_codegen.py`（会动语料字节）。b11.si 没有
  `def main`，不是"先用后定义"，三个编译平面照旧以 `call to unknown function 'main'` 拒绝。
  **这三项后来都修了**（2026-12-23 核对）：`fmt`——会分叉的形状自 `39eba64` 起在解析期
  拒绝；用户 `def pow` 撞 libc——自 `4c65c24` 起按名拒绝；内建 `sum` 作用在非列表上——自
  `c08ad75` 起在调用点按 CPython 文案拒绝、或由共享的运行时检查报出（`print(sum("ab"))`
  现在是 `TypeError: unsupported operand type(s) for +: 'int' and 'str' (line 1)`，退出 1）。
  **仍开着**：wasm 后端上这一族已基本正确（协调者探针 n01–n08：`def sum`/`def str`/`def int`/用户 `def print`
  都答用户的函数；只剩 `sum = 5; sum("abc")`、`len = 5; len("abc")` 以 trap 结束、不是 CPython 的
  TypeError 文案；ir2c 的按词法解析见 C 后端条目）；模块层读**类**名在 class 之前、类体里读后定义的名字、
  函数体里的间接先用后定义不在 B3 内；推导式目标作被调名；神谕的既有字母表缺口（用户函数的关键字
  实参、函数作值、`range for target`）。
  **教训**：(a) 每一个"按名字答内建"的臂都是一处要问 `_callee_is_bound` 的地方——新加内建快路径
  时同步加；(b) 三前端的模块级规约放在**解析期**（每个文件各查一遍，早于导入展开与提升），解释器
  不跑；(c) 改拒语文案时按"名字是谁的"分 own / module，不要按"当前在不在函数里"；(d) **ruff 查不出
  挪错一层的 `raise`**——本轮一次缩进失误把 `_RANGE_AS_VALUE` 的 raise 挪出了 `len/list(range(...))`
  折叠块（语法合法），pybuild 把一切内建调用都拒成 range 文案；是探针电池的 NEW 检查抓到的
  （12 个普通程序被拒）。改转换器源码后先跑一个最小程序（`print(1)`）再跑别的；(e) **并行开发的
  两笔在组合树上验**——各自全绿、合起来才红的形状只有组合树能抓到（上面的 4 例）。
- [x] **C 后端 ir2c：wave9 残留形状收口（2026-12-10，夜间第 9 轮 `wave9-ir2c`；
  `selfhost/ir2c.si` +846/−169，新测试 `tests/test_wave9_ir2c.py` 170 项——
  116 项在修前的 ir2c 上红（54 项通过：不涉本轮形状的程序与三条源码级
  不变量）；`.ll` 平面一行未动）**：真 CPython / 参考解释器对拍，
  逐条先复现（修前输出）、再改、再验证。按根因分七组：

  **① 非 BMP 码点**：`len("😀")` 答 6、`"😀"[0]` 是半个字符、`ord` 答 65533、
  `chr(128512)` 是三字节碎片。根因：ir2c 的 JSON 读取器把前端送来的
  `\uD83D\uDE00` 代理对当两个字符（各编成 3 字节 CESU-8）；`chr` 只会 1–3 字节。
  **修法**：`Json.string()` 合并代理对；`str_chr` 补 4 字节臂。
  **② 整数溢出静默回绕**：`9223372036854775807 + 1` 打印 `-9223372036854775808`。
  **修法**：运行时 `silu_add/sub/mul/neg`（`__builtin_*_overflow`，文案同 `.ll`
  平面：`OverflowError: integer overflow in add|sub|mul`），`abs`、装箱世界的
  `p_add/p_sub/p_mul/p_neg` 同走；range 循环变量的最后一步溢出即结束（原来回绕
  成负数，`i < stop` 又成立，死循环）。`<<`/`>>` 在 ir2c 上本来就点名拒绝，`**`
  本来就查。**③ `chr`/`ord` 不校验、`abs(-0.0)`**：`chr(-1)` 答一个字节 → CPython
  文案的 `ValueError`；`ord("")`/`ord("ab")` → `TypeError`；`abs` 的 float 臂用
  `fabs`。
  **④ 列表被拷贝**（两处根因）：(a) 带类型的标量列表交给动态层时被拷贝进盒子
  （`plist_ints` 一族），`a = [inner]; a[0].append(2)` 改的是副本 → 改成**同一个
  List 的视图**（`plist_view`，盒子 `i` 字记元素种类 PK_INT/…/PK_FOREIGN，元素
  经 `p_at` 装箱、经 `p_raw` 按槽的种类写回；放别的种类运行期 `TypeError`）。
  (b) 算出来的列表（字面量、运算、函数答案）一律 `plist_copy` → 函数**答案**加
  逃逸分析：被调方读得到调用方够得着的东西（指针类形参、字段、模块容器、元素、
  调这样的函数）就登记 `UNFRESH`，其答案按视图装箱；只有"自己造列表"的函数
  的答案仍是拷贝（从头就是动态的名字随后还要放别的元素种类）。
  **⑤ 带副作用的 None 被丢**：`r = xs.append(2)` 整个调用消失、`return None` 的
  函数被拒 → `eval_none`（每个"把 None 换成常量"的地方先跑它的副作用），
  `VOID_FUNCS`/`VOID_METHODS` 定值分析，`return None` 不算"有值返回"。
  **⑥ dict 循环**：看门狗只比大小 → 版本计数 `ver`（插入/删除/clear 各加一），
  两种文案跟 `.ll` 平面：数量变了 `changed size`、数量没变键集合变了
  `modified`（`silu_dict_loop_error(count_moved)`，电池的 panicmsg 对拍要求
  同文案）；顺带抓到同一段里的第二个静默错答案——`dict_set` 在探查之前做负载
  检查，只改值的 `d[k] = k * 10` 在 16/32/64 键时重建表，循环开头的槽号快照
  失效，只访问了 9 个键 → 只在**插入**时扩表。
  **⑦ `SystemExit` 与入口**：`raise SystemExit("bye")` 的退出码是指针低字节
  （37/66/73），list/空串 exit 0 → 按 CPython：int/bool 是退出码，其它值打
  stderr 退出 1，无参/`None`/裸 `raise SystemExit` 退出 0；`-> object` 的 main
  返回 int/bool 时退出码取其值，`return None` 可编译。`.ll` 平面现状：非 int
  实参 panic `TypeError: expected an int value`，裸 `raise SystemExit` 编译期拒绝
  （本轮未动）。

  **坏码与静默错答案的其余三条**：**B2** 类名直接当 C 标识符（39 个名字里 21 个
  clang 拒）→ 记录类 `rec_<名>`、枚举成员 `en_<枚举>_<成员>`、方法
  `rec_<类>__<方法>`；名字是内建类型名的类/枚举点名拒绝；两个枚举成员拼出同一个
  C 名、枚举成员定义两次点名拒绝。**B3** 同名 class/enum/function/method 定义
  两次、`def main(n: int)`、`main` 既是函数又是模块变量 → 编译期点名拒绝（不做
  "后一个胜出"）。**被调名按词法解析**（b05/b06/b14）：形参/局部量 → 模块级绑定
  → 才是函数/类/内建；命中的值不可调用 → `TypeError: '<类型>' object is not
  callable`（编译期能证明的编译期拒绝，动态值运行期抛，没人调用的函数里编译成
  不会执行的抛错）；`def str(n: int) -> int` 照常调用。

  **协调者补充两条**：`find/rfind/index` 的 start 越过末尾（原来把 start 也钳到
  末尾：`"hello".find("", 6)` 答 5）→ `str_cp_start` 只在下侧钳制；范围循环对空针
  立即回答，不再读 `data[len]`（越界 1 字节）；约 76,000 次调用的差分（8 串 × 11
  针 × start/end 组合 × 5 个方法）与 CPython 逐字相同。元组：`t.index/t.count`
  可用，`t.pop()` → `AttributeError`。

  **电池当场抓到的两条回归**（改运行时后重跑电池的收获，都在修前后端的"被
  接受"格里）：动态值 `t[-1]` 走 `(void)list_get(...); return p_at(o, i)`——
  `list_get` 归一化了返回值却没被用，`p_at` 拿 -1 直接读数组前一个字（越界读，
  答 `None`）→ `pget` 自己归一化并判界；动态 str 的 `.count`/`.index` 变成
  运行期 panic（原来 `.count` 响亮拒绝）→ `p_occurrences`/`p_index` 认 str
  接收者（`str_count`/`str_index`），非 str 实参 `TypeError: must be str, not %s`。

  **新不变量（`tests/test_wave9_ir2c.py`）**：运行时没有任何标识符以 `rec_` /
  `en_` 开头；typed 世界的运行时行里带动态族名字（`OBJ_FNS`）的只有
  `list_put` 与 `silu_same_list` 两行；生成的 C 里类名确实是 `rec_*`。

  **仍开着（响亮拒绝，不是错字节）**：类名叫内建类型名（`class str:`）；`class
  main:` 编译通过且与 CPython 一致，但解释器把它当入口调用（rc 1）；带类型标量
  列表的切片（`xs[0:2]`）、`list(d)`、`del d[k]`、内建当值传递（`g(len)`）、
  lambda 作实参；视图里放别的元素种类、通过动态值读写 foreign 列表；函数名被
  重绑成变量后**之前**发生的调用照常编译、之后的调用点名拒绝（`.ll` 平面对重绑
  本身拒绝）；先删后插、大小不变的 churn 与其它编译平面一致 panic（比 CPython
  3.12 严，已有文档）；`10 ** 20` 等在解释器上是 bigint。ir2c 编不了自己的源码
  （既有）。

  **教训**：(a) **剥离 pass 按 `OBJ_FNS` 的子串匹配整行**——给元组加 `p_count(`
  时它命中了 `str_cp_count(`，`str_find`（调用它）从每个不用动态值的程序里消失
  （BADCODE）；改名 `p_occurrences(`，并钉下"typed 世界只有两行带族名"的不变量。
  改运行时后**把旧探针全量重跑一遍**，这条就是重跑抓到的。(b) 一个 `({ 干活; 0; })`
  是 int 不是空指针常量，clang 拒绝传给指针形参——None 带副作用时写成
  `({ ...; (T*)0; })`。(c) CPython 3.12 对"先删后插"的检测随表而异（2 键 int
  字典 raise，3 键 str 字典照跑）；参照 = CPython 的测试要选 CPython 确实 raise
  的那张表，Silu 的规则（键集合变了就 panic）单独钉。(d) 被调名的词法规则不能
  把没人调用的函数编译期拒绝——它的形参种类是猜的，调用不会执行。(e) 视图 vs
  拷贝的分界不能只看"读出来的 / 算出来的"：函数答案要看被调方是否读得到调用方
  够得着的东西。
  **数字**：电池基线 `tools/probe_battery_baseline.json` 只动 ir2c 节（+1/−5 行：删
  `pin/match/str_count_dynamic_receiver/ir2c`，刷新 `func/list_params/ir2c` 的 why），cells 507 → 506；
  ir2c 平面 MATCH 200 / REJECT 238 / PANIC 6 / SILENT 0 / DIFF 1（已文档化）/ BADCODE 0 / CRASH 0；
  rc=0 ALL GATES GREEN（ruff、ir 37/37 ×2、ll 36/36 ×2、前缀快照 current（const 565157 B）、电池 445×6=2,670 格 0 findings、parity 32 / panicmsg 7 基线内）；
  全量逐文件 pytest：21 个与 C 后端相关的测试文件逐个进程 0 红（test_wave9_ir2c 170、test_ir2c_semantics 92、test_asan_ir2c 31+2 skipped、test_wave5_ir2c_kinds 110、test_wave8_entry_exit_code 605、test_wave8_alias_assign 499、test_semantics_vs_cpython 467、test_asan_compiler 38、test_ir_invariants 190、test_repr_equivalence 15、test_probe_battery 47、test_import 78、test_fstrings 48、test_frontend_agreement 127、test_nested_defs 73、test_selfhost_m4 64）；rebase 到修复之上后 test_wave9_ir2c 复跑 170 passed。
  主会话独立探针（rebase 到 ffa0777 之后）：`/tmp/wave9_rt` f1/f3/f6（find 窗口）与 t5/t6（元组
  index/count、`t.pop()` → AttributeError）= CPython；`/tmp/wave9_dl` 22 个 dict 循环（2–341 键，含
  只改值的 dl_d016 等）= CPython；`/tmp/wave9_i2c` 12 个（非 BMP、溢出 `OverflowError`、视图
  `d: object = xs; d.append(3)`、带副作用的 None、dict 循环 RuntimeError、`raise SystemExit("bye")`
  rc=1、`-> object` 的 main 返回 7 → 退出码 7、重复 def 与 `len = 5; len([1, 2])` 编译期点名拒绝、
  动态元组 `t[-1]`）全部与交付说明一致。
- [x] **CI 回归修复：动态 ABI 的答案按调用点追踪，脱钩副本只在"被看见"时拒绝（2026-12-10，夜间第 9 轮
  `wave9-alias-ret`；`silu/typed_codegen.py` +1904/−146、`silu-conv.rs` +1161/−26、
  `tests/test_wave8_alias_assign.py` 371 → 521 项；语料 36 个 `.ll` 自举与神谕两平面逐字节不变；
  新工具 `tools/pytest_per_file.sh`）**
  **回归**：2744198（alias-assign）的规则 ⑥ 在 `return` 处一刀切拒绝"动态 ABI 的函数答出 typed 容器"，
  不看调用方拿答案做什么——`z: dict[str, int] = {"a": 1}` / `def f(): return z` / `print(f())` 这个
  最普通的 getter 在 pybuild、siluc1、神谕三个平面全被拒；`tests/test_rust_return_types.py` 5 例红
  （mod_rawdict_si/ss/param、mod_list_int/str），main 的 CI 自 2744198 起连续三次红
  （48469169154、48541829827、48545261841），约 13 小时。**漏网原因**：语料（36 个 `.ll`）、电池
  （445 探针）、92 程序两树对拍、手挑的 29 个 pytest 文件都没有这个形状；`tools/gates.sh` 的全量
  pytest 层没跑就落地了。
  **修法**：①**答案来源摘要**（`_detach_answer`，逐函数算、调用环迭代到不动点）：函数的答案可能是
  谁的副本——模块级容器、形参、实例的 typed 字段、另一个函数的答案（经"动态 ABI 函数答出 typed ABI
  函数的答案"与"方法答出 receiver 的字段"两条链）；typed ABI 的判据是 `static_funcs`（raw 答案 +
  无 pyobj 形参），它的答案是容器本身（`_detach_identity`）。②**调用点副本记录**
  （`_detach_answer_keep`）：每个调用点把答案记成一条副本记录，进既有的 `_detach_*` 追踪器，与
  `b = a` 的副本同一套事件——只读用法接受；副本或源被原地改、之后另一边又被读才点名拒绝
  （holder、源、谁改的）。③**神谕镜像**（`answer_*` 家族 25 个函数：`ASrc`、`ANSWER_SRCS` 备忘 +
  `ANSWER_CYCLE` 不动点、绑定表 `answer_binds`、`answer_typed_abi`、`call_copy_names`），够不到的
  形状按名 bail。
  **数字**：`tests/test_rust_return_types.py` 5 failed → 33 passed；六个相关文件 2,759 passed /
  104 skipped；`tools/gates.sh --no-pytest` 本地层全绿（ir 37/37×2、ll 36/36×2、前缀 565,157 B、
  电池 2,670 格 0 findings、parity 32 / panicmsg 7）；全量逐文件 pytest 第一版（`_detach_return` 的
  typed ABI 分支还是一刀切）：135 个文件、10,642 passed / 2 failed——红的就是下述过宽拒绝；修正后
  14 个相关测试文件逐个进程复跑：2,459 passed / 0 failed in 14 files, one process each（含 `test_asan_compiler.py` 38 passed、`test_semantics_vs_cpython.py` 467、`test_wave8_alias_assign.py` 521）。
  **全量 pytest 抓到的过宽拒绝**：第一版的 typed ABI 返回检查只问"被调函数*可能*答副本"，不看这次
  调用的副本是谁的——`def g() -> list[C]: return pick([C(7)])`（实参是函数自己造的字面量，没有别人
  持有源）被拒，`tests/test_wave7_inst_elem.py` 的 `function_returns_dynamic_instances` 2 例红。
  主会话回归矩阵（`def g() -> list[int]: return get(…)` × 源 9 种 × 被调 2 种 × 绑定 3 种 × 调用方
  用法 2 种 + 陈旧副本 + 模块级 getter + 动态 ABI 调用方，136 格，主线 vs 第一版逐格对拍）：44 格
  主线编译且答对、第一版拒。**修正**：拒绝条件改为"副本的源在函数返回后还活着（`_detach_source_lives`：
  模块级名字、形参、别人也持有的容器）或副本已陈旧"（`_detach_copy_is_seen`），三个分支（直接答出
  调用、经动态名字、经 typed 名字）同一谓词；推导式与切片是表达式自己造的容器，参数形态归 `own`
  （此前归"无法定位"）。修正后矩阵与主线逐格一致；95 个仓内程序修正前后 `.ll` 逐字节相同；
  `function_returns_dynamic_instances` 两个 typed 平面编译且 = CPython。神谕对这一族形状本来就整族
  拒绝（`returning a boxed value from a list:int function`，主线相同），未动。
  主会话独立探针：`/tmp/wave9_ci2` 28 个（s01–s10 在 pybuild/siluc1/神谕全拒；a01–a18 两个转换器
  平面接受 16 个且 = CPython）+ `/tmp/wave9_hop` 7 个（只读链 `keys(f())` 现在 = CPython；
  `f().append(3); print(z)` 点名拒绝；返回注解是 typed 容器的函数答容器本身 = 解释器）；两树对拍：
  main 与本提交都接受的 84 个程序 `.ll` 逐字节相同、无新拒绝；对上一个绿提交 fe86f42 的 92 个程序
  无新拒绝、无新接受。
  **仍开着（响亮，不答错）**：神谕对三类只读形状仍拒、两个转换器平面接受——模块级名字留着副本而
  函数里读源（a02）、`for k in f():` 对答案的循环（a03）、读过源之后函数里再读（a17）；神谕旧缺口
  （下标基座是调用、`print(容器)`、`-> object` 推断、对答案调方法、typed 形参传非名字实参、
  `f()[0] = 9`）；a09（typed dict 字面量传 typed dict 形参 `cannot unbox into rawdict_si`，主线旧
  拒绝）；`b = get(); b += [9]` 接受、答案 = 解释器（aug 重绑定是已文档化的语言决策）。
  **仍开着（静默错答案，主线同错，回归矩阵与探针族新发现——本提交不修，各单独一笔）**：
  ①**typed 名字从动态值解箱绑定是副本、无人追踪**：`def f(v):` / `ys: list[int] = v` / `ys[0] = 9` /
  `print(v[0], ys[0])` + `f([7])` → `7 9`（CPython `9 9`）；同族：做副本之后源被改（`v[0] = 5` 后读
  `ys`）、模块级动态列表、动态局部量转手、typed ABI 函数答出它；矩阵里的 `t = [7]` /
  `ys: list[int] = get(t)` / `t[0] = 5` / `return ys`（答 7 应 5）。只读用法与 `list(v)` 是对的。
  这是 typed↔dynamic 交接的最后一个方向（第 7 轮调用边界、第 8 轮赋值别名、本轮函数答案）。
  ②**被调函数把自己的形参存起来**（`def getk(v): keep.append(v); return v`）：typed 返回 / typed 名字
  接到的是副本，`keep[0]` 看不到修改（`def g() -> list[int]: return getk([7])`；函数里与模块层的
  `ys: list[int] = getk([7])`；`t = [7]; keep.append(t); return get(t)`）。调用摘要的 `esc` 把"返回"
  也算进去，需要一个新的"留存"集合。两族与"typed 容器视图盒"提案同根。
  **教训**：(a) **新增编译期拒绝的提交，落地前跑全量逐文件 pytest**（`tools/pytest_per_file.sh`）——
  语料/电池/示例/手挑文件集盖不住合法形状；(b) "答案"是逐函数的属性，不是逐返回语句的属性——先算
  摘要再查调用点；(c) 神谕镜像要连绑定表一起镜像，只镜像布尔判断会把一切变成 Unknown；(d) typed
  ABI 的判据是 `static_funcs`，不是"返回注解是容器"；(e) 方法的 self 字段项映射到调用点的
  receiver；(f) 调用环迭代到不动点，"cycle = Unknown"会拒掉所有递归方法；(g) 代理报告里的
  "修前静默错答案"要用主会话自己的探针复核——报告说 typed hop 等四条在 main 上答错，主会话同形状
  探针在 main 上是响亮拒绝（文案里因此不写"修了 main 的四个静默错答案"）；(h) **按名字的拒绝条件要问
  "这一次的副本是谁的"**——"函数可能答副本"是函数级事实，拒不拒要看调用点的源是否还活着；
  (i) **回归矩阵（主线 vs 分支逐格）是找过宽拒绝的办法**：矩阵头里的函数必须两边都能编译，否则
  每一格都是同一个拒绝；手挑的测试文件集抓不到这类过宽，全量逐文件 pytest 抓到了。
  **给用户的结构建议（未动手，需裁决）**：这套静态"脱钩副本"分析已让 `typed_codegen.py` 连续两轮
  各增约两千行（2744198 +1,984、本提交 +1,904），靠按名字的内建/方法行为表与保守近似工作；
  ir2c 本轮改成"带类型的标量列表交给动态层 = 同一个 List 的视图"（见 ir2c 条目）提示了根治方向——
  动态层增加一个"typed 容器视图"盒子，让动态 ABI 的答案权且就是容器本身，`_detach_*` 追踪器与
  规则 ⑥ 整体退役。这是输出变化的表示层改动（双实现同提交 + 重钉版本），列为下一轮优先级 A 的候选。
- [x] **共享运行时三族静默错答案：find 族 start/end、元组上的 list 方法、动态 dict 数值键（2026-12-10，夜间第 9 轮
  `wave9-runtime`；语料 36 个 `.ll` 仅 `selfhost_silu_fe.ll` 的 42 行把元组构造器的 `list_append` 换名
  `pyobj_push`，其余 35 个逐字节不变；前缀快照 557,270 → 565,157 B；电池 parity 35 → 32、cells 507 与
  panicmsg 7 不变）**
  ①**find/rfind/index/startswith/endswith 的 start/end**：两个转换器各自在内联处钳制边界、把**字节偏移**交给
  运行时——钳制丢了 `start > end`，空针按字节偏移作答：`"hello".find("", 6)` 答 5、`find("", 3, 1)` 答 3（CPython
  都是 −1）、`"".find("", 1)` 答 0、`"aéb".find("", 3)` 答 4（字节数）、`"hello".index("", 6)` 不抛；Rust 神谕的
  那份内联钳制把未封顶的 end 传给 `rawutf8_cp_offset`，越界读（`rfind("", 0, 100)` 答 103）。
  **修法**：规则只写一处——`rawstr_adjust_range`（CPython ADJUST_INDICES，按码点：负值从尾数、end 钳进 [0, len]、
  **start 只钳下限**）+ `rawstr_cp_bounds`（一次有界扫描把码点窗口变成字节窗口，读之前先判缓冲区尾；空针答窗口
  起点 find / 终点 rfind；答案一律绝对码点下标）。调用点原样传 start/end（缺省 end = 码点长度），神谕镜像调用；
  `rawutf8_cp_offset` 从此没有调用者，已从前缀退役（可达性表：262 个运行时函数、257 个可达、余 5 个正是
  allowlist）。穷举 113,302 行（8 串 × 12 针 × typed 槽/object 槽/未注解形参 × 全部窗口）pybuild/siluc1 =
  CPython；常量版 14,976 行神谕 .ll 与 siluc1 逐字节、神谕二进制输出 = CPython。
  ②**元组上的 list 方法**：`list_append` 既是 `.append` 的方法垫片又是元组的构造原语（门放行 list/set/tuple）——
  `t = (1, 2); t.append(3)` 打印 `(1, 2, 3)`（两个转换器平面 + 神谕同错），`s = {1, 2}; s.append(3)` 同理；
  `t.count(1)`/`t.index(2)` 编译不过。**修法**：构造原语独立成 `pyobj_push`（不设门），`list_append` 只当 list
  的方法；count/index 放行 tuple（未命中 `ValueError: tuple.index(x): x not in tuple`）；下标赋值/删除给出 CPython
  的 TypeError 文案（删除原来是门给的 `AttributeError: 'tuple' object has no attribute '__delitem__'`）。
  `t + (3,)`、`t * 2`、下标、迭代、`tuple(...)`、`items()` 的 pair 不变。
  ③**动态 dict 数值键**：float 键的哈希取位模式 → `{1: "a"} == {1.0: "a"}` False、`d[1.0] = "b"` 变两个键、
  `{1.0: "a"}[1]` 抛、`get(1.0)` 答 None；而且小的整数值 float 全落进同一个桶（double 位模式的低位全 0），
  满表上的 float 查找退化成线性扫描。**修法**：整数值且落在 i64 内的 float 按整数哈希（`pyobj_float_is_int`
  读 IEEE-754 位：无分配、无浮点指令、无浮点常量；2^63 与 −1e19 在外、−2^63 在内）；容器成员比较改用 CPython 的
  `PyObject_RichCompareBool`（`pyobj_same_or_eq`：同一对象先答相等）——dict 探测、list/tuple 的 count/index、
  dict 相等、set 的 discard/subset，以及 list/tuple/set 的 `in` 扫描。`nan in [nan]`、`{nan: 1}[nan]` 与
  CPython 一致，`nan == nan` 仍是 False、另一个 nan 是另一个键。typed dict 的键种类检查未动。穷举 3,888 行
  （27 个 int × 48 个 float × 两种插入序 × in/==/get/赋值）pybuild/siluc1 各余 4 行，全是既有的 typed `==`（见下）。
  **计时**（默认构建 = 运行时对象 + 用户对象；交错跑 7 次取中位数；测时 loadavg 5.5–7.0 / 10 核）：`benchmarks/dict`
  2.6 → 2.5 ms、`benchmarks/str_methods` 2.5 → 2.3 ms（进程启动为主，两次测量互差 ±7%）；动态 dict int 键
  60 万次 34.5 → 34.3 ms；同程序加 float 探测 209 → 38 ms；带窗口的 find/startswith 40 万次 50.0 → 38.6 ms；
  动态 list 的 `in` 30 万次 19.9 → 19.4 ms。
  **仍开着（响亮，不答错）**：`extend`/`remove`/`sort`/切片赋值对动态值一律编译期拒绝（t2 即此）；
  list/tuple 上的 `.index(x, start[, end])` 被派进 str 路径（`must be str, not int`）；`rindex` 不支持；
  `del x[i]` 在 list/dict/tuple 之外的接收者上仍是门给的 `AttributeError … '__delitem__'`（CPython 是
  `TypeError: 'str' object doesn't support item deletion`）；`KeyError` 文案不带键。
  **顺带发现（未修，建议另立项）**：(a) typed 平面 int 与 float 槽的 `==`/`in` 在 2^53 以上有损
  （`-4611686018427387904.0 == -4611686018427387903` 答 True，pybuild/siluc1/神谕同错；
  `silu/typed_expr.py::_typed_compare` 的 float 提升）；(b) Rust 神谕的 nan：模块级 float 名字定型成 double、每次读
  新建盒子 → `nan in {nan: 1}` KeyError、`{nan: 1, nan: 2}` 两个键（神谕自身设计）；(c) dict 字面量求值序：py 平面
  先造值盒、后造键盒，神谕与 CPython 先造键盒（有副作用时可见，如 `{f(): g()}`）；(d) ir2c 仍是这三族的旧行为
  （协调者修前探针 f1：ir2c 答 `5 -1 5`），wasm 后端未测。
  **教训**：(a) 方法垫片与构造原语共用一个函数时，收紧接收者门会拒掉合法程序——先找全"把它当原语用"的调用点；
  (b) 钳制/窗口规则不能让两个转换器和神谕各写一遍，写进运行时一处、调用点原样传参（神谕那份内联钳制曾越界读）；
  (c) 发射器里新建的 builder 局部量名字要以 `builder` 结尾（压平器只认 `BUILDER_RECV` / `*builder`，否则自举平面
  报 `no method 'icmp_signed'`）；(d) 被压平的发射器里能用位运算判定的浮点性质不要写浮点常量/浮点指令
  （`pyobj_float_is_int` 只读位）；(e) "空针答 start/end" 的 start 不封顶是 CPython 规则的一部分
  （`"hello".find("", 6)` 是 −1 而不是 5），规则以 CPython 实测为准、不靠摘要；(f) 改掉最后一个调用者会让
  `test_runtime_reachability` 变红——死函数直接退役（`rawutf8_cp_offset`），不要往 allowlist 里加；
  (g) `tools/probe_battery.py --update-baseline` 会把别处早已变了的拒绝文案一并刷新，基线只需要删条目时手改
  JSON（本轮 `git diff` 1 行增 10 行删）。
- [x] - **wasm 后端第三轮：被调名按词法解析 + str 谓词 + 构造扫描（2026-12-10，
  `wave9-wasm`；已落地）**：`selfhost/wasm_backend.si`
  以前每个内建只凭名字胜出——`def str(n) -> int` 答内建的文本、`def range(n)`
  不改循环、`def g(len): return len([1, 2])` 量的是列表。现在调用点的被调名
  按词法解析：所在函数的形参/局部量（这里永远不是函数 → 实参跑完后 trap）
  → 模块定义的函数 → 内建（模块把该名字绑成变量之后是 TypeError，
  `$def.<name>` 运行期读）。连带：内建与方法检查实参数量（`len()`、
  `len(a, b)`、`"a".upper(1)`、`d.get()`、`xs.append(1, 2)`、用户函数的关键字
  实参与缺参：实参先求值再 trap）；print 作表达式、语句位置的任何调用走同一个
  降级；`input(prompt)` 先写提示；`str()`/`float()` 零参；`not in`；
  `str(True)`/`str(False)`/`str(None)`。**定义先于调用**：调用写在 def 之前
  （模块语句，或能从它跑到的函数体——`late_defs` 记每个 def 的位置与每个函数
  最早能从哪条模块语句被调到）→ 先查被调名再求实参，没定义就 trap
  （NameError）；`$fn.<name>` 标志只在这样的程序里出现，没有这种调用的程序
  不发射这个标志。与内建同名的函数"先调用后定义"编译期点名拒绝。
  **str 谓词** `isalpha/isspace/isdigit` 与 typed `str` 槽同一规则（ASCII 精确；
  非 ASCII 一律字母、绝不是数字或空白；空串 False），运行时件 `$str_is`
  按需追加。**容器里的字符串按 repr 打印**在 2744198 上已经是对的
  （`$print_repr`）：160 个探针上 wasm 与 pybuild 逐字一致；余下是响亮缺口
  （`str(容器)`、f-string、嵌套容器、`sorted`、非字面量 str 作 dict 键）。
  **构造扫描（审计集 + 新探针族）修掉的静默错答案**：`x in xs` 先求了容器
  （`f() in g()` 先跑 g）；`None in [0]` 答 True、`1 in ["a"]` 读地址 1 答对
  ——现在按针/元素种类判定（不是该容器元素的种类 → 两个操作数跑完后 False；
  int 里的 float 针、未知种类的针 trap）；含 NUL 的串：`$str_eq`/`$str_lt`/
  `$ds_hash` 原来走到第一个 NUL（`"a\x00b" == "a"` 真、
  `{"a\x00b": 1, "a": 2}` 塌成一个键）——改按字节长度走，**运行时文本每个
  模块多 1279 字节**；源变量名 `t<n>` 与后端临时量同名
  （`reserve_program_names`：`for i in range(4): print(t1 + t2 + i)` 答 4
  应 3）；函数内 bool 名字做算术之后是 int（原来答 True 或 trap）；
  `-9223372036854775808` 字面量让后端自己崩（`Json.number` 改负数累积）；
  元组作 for 目标、`range(1.5)` → 干净 trap（原来出汇编器拒绝的模块）。
  **编译期点名拒绝**：函数名被模块赋值/循环目标重绑（typed 平面同一句文案
  `a function name cannot be rebound by an assignment: 'f'`）；同名函数定义
  两次；程序调用的函数定义在模块级控制流体内（此前只拒 main；没人调用的
  定义照旧跳过）；形参/局部量叫 `rv`；函数/内建/类作值。
  **证据**（参照 CPython；带 main 的程序参照解释器；"修前"= 基座源码编出的
  后端）：被调名探针 90 个 DIFF 4→1、NO-RAISE 15→0、BADCODE 2→0；第 4 项的
  六个探针族 122 个 DIFF 21→0、NO-RAISE 10→0（另 1 个是记录类程序，CPython 不是
  参照，前后同）、后端自崩 3→0、BADCODE 17→0；
  审计集 1498：MATCH 987→993、后端自崩 2→0、BADCODE 31→29；审计集 581：
  MATCH 422→423、BADCODE 5→2。静默错答案的集合与基线逐个相同（15 个全是
  既定边界：int64 回绕 5、float 槽收 int 9、非 ASCII 大小写 1）。WAT：示例 +
  基准 58 个程序整文件 0/58 相同（运行时文本变了），去掉运行时文本后程序段
  55/58 逐字节不变，另 3 个是修前无谓停住的程序。门禁：`tools/wasm_gates.sh`
  八步全绿（L2 36/36 + 28/28 trap + 21/21 refuse + 16/16 loud + 14/14 match +
  14/14 entry、语料 17/17、wat2wasm 61/61、compile 31/31）；
  `tools/gates.sh --no-pytest` 本地各步全绿，唯一 FAIL 是
  `ci (GitHub, HEAD)`——基座 2744198 自己的 fast(1) 红。
  **行为变化需要知道（相对基座）**：① 模块层给函数名赋值的程序现在整个
  编译期拒绝（与 pybuild 同一句文案）。换掉的是一族静默错答案（`sum = 5`
  之后 `sum("abc")` 仍调内建、`f = 5` 在 def 之前 `f()` 仍调到函数）；代价是
  "赋值之后不再调用"的程序从答对变成被拒——协调者的 b17
  （`def f() -> int: ...; print(f()); f = 5`）与 c19 在基座上输出正确、退出
  0，现在是 `wasm_backend refuse`。② 模块级 bool 做算术（`b = True; b += 1`）
  在基座上静默答 True，现在 trap（函数内已对，与 pybuild、CPython 一致）。
  ③ 定义在模块级控制流体内、而且程序调用它的函数：现在点名拒绝（基座只
  拒 main，其余是运行期 trap 或汇编器拒绝的模块）。b07、b20 在基座上该跑
  而不跑（CPython 跑得通），现在仍是响亮缺口，只是换成了编译期点名。没人
  调用的定义照旧跳过：b18（`x = 0` 时在 `if x == 1:` 里定义 f，只打印
  "ok"）与基座一样答对。唯一的过度拒绝：在不会跑的分支里定义一个与内建
  同名的函数、外面调的是内建（`x = 0; if x == 1: def len(...)` 之后
  `print(len("ab"))`）——基座答 2，现在拒绝（后端分不清调用的是内建还是
  那个分支里的函数）。
  **仍响亮**：模块级 bool 做算术、int 容器里的 float 针、`d.get(1.5)`（汇编器
  拒绝的模块）、类名被赋值后再当构造器、`x /= y` 整型名字、LIVE 跨函数边界，
  以及能力组 11。
  **顺手发现（范围外，未改）**：① typed 平面（pybuild）同名函数定义两次时，
  两次 def 之间的调用答第二个定义（`2 10` 答成 `10 10`）；② 基座 2744198 的
  CI fast(1) 红（`test_rust_return_types[mod_rawdict_si]`：silu-conv 拒绝返回
  typed dict）；③ `selfhost/wat2wasm.si` 的 op 表没有 `i32.xor`（后端对
  `xs != []` 发射它），playground 的自托管汇编器把未知指令静默汇编成 `00`
  （`ws != []` 的二进制比 wabt 少 9 字节、首差在第 329 字节），
  `i64.const -9223372036854775808` 让它 exit 1；④ ir_interp 遇到 INT64_MIN
  字面量 panic 而不是 bail；⑤ int 与 float 的相等比较在 2^53 以上按 f64 舍入
  （`9007199254740993 == 9007199254740992.0` 答 True，CPython False）；
  ⑥ 探针电池没有 wasm 平面（基线 507 条里 wasm 0 条，"电池 wasm 基线只许
  缩短"没有条目可删）。
  **教训**：(a) 运行时函数改了读法（按长度走）以后，所有把"别的种类的值"
  当指针传进去的调用点都会从"碰巧对"变成越界——审计集复跑当场抓到两处
  回归（p604 `1 in ["a"]`、p019 `range(1.5)`），每次改完都要整集复跑，不能
  只跑自己的探针族；(b) 模块层的"先定义后使用"是语句顺序问题，词法解析
  本身管不了，要单独记位置——而且位置要先把所有 def 扫一遍再看调用（第一版
  边扫边看，模块顶部的调用看不到下面的 def）；(c) `tools/gates.sh` 末行的
  CI 结论查的是 GitHub 上基座提交的状态，与工作树无关，报告时要分开说。
- [x] **typed 容器绑定到名字是同一个对象，不是副本（2026-12-10，夜间第 8 轮 `wave8-alias-assign`；36 语料 `.ll`
  用户代码逐字节不变、电池 276 程序 `.ll` 逐字节不变）**：`a: list[int] = [1, 2]; b = a; b[0] = 9; print(a)` 在
  pybuild/siluc1 上答 `[1, 2]`（CPython、参考解释器、ir2c、wasm 都答 `[9, 2]`）——`b` 是动态表示，存的是装箱副本
  （`rawlist_to_pylist`）。根因：`_add_kind_candidate` 只许未注解名字取 int/float/bool/str/list[str]/Json，带类型的
  list[int]/list[float]/dict 落到未注解名字上一律走 `_box`。同一处转换还出现在：函数答案 `b = make()`（`-> list[int]`）、
  方法答案 `b = box.get()`、字面量的循环变量、元组赋值。
  **修法**：①**名字的种类**——每次赋值都产出同一种 typed list/dict 的未注解名字取该种类（`b = a` 是一次 load + 一次
  store，`@"b" = global i8* null`）；元组/链式赋值只对 typed 容器元素推断，标量目标行为不变（否则 4 个电池程序字节会变）。
  ②**脱钩副本追踪器**（`_detach_*`，复用 wave7 的 `_alias_*` 遍历）：名字被赋过 typed 容器又被赋过别的种类 → 仍是动态名，
  第一次绑定是副本；追踪器按程序顺序重放每个作用域的笔记（`b` 绑定 / `r` 重绑 / `t` 读 / `m` 原地改 / `s` 被别人持有 /
  `c` 调用 / `f` 流入 / `v` return / `[` `]` 嵌套语句表），**副本或其源被原地改、之后另一边又被读**才拒绝（点名名字、
  说明是哪一步）；模块层留下的活副本进入之后的每个函数（`_detach_module_live`）。只读、或改之前就重绑的副本照常编译。
  ③**函数内"别人也够得到"的 typed 容器不许被动态一侧持有**：形参、模块级 typed 名字、实例的 typed 容器字段，存进动态容器
  / 字段 / 自己 new 的实例 → 在函数里点名拒绝（`cannot compile the function 'keep': it keeps its parameter 'a' ...`）。
  探针实测这一族原先在 pybuild/siluc1 上有 **16 个形状答错**（`def keep(a: list[int]): xs.append(a)` 之后改 `a` 再读
  `xs[0]`、`self.f = a`、`C(a)`、`return ys`、嵌套调用……）。④typed 容器**直接**存进动态位置的字段读（`xs.append(c.v)`）
  点名拒绝（副本没有名字可跟）；先进 typed 名字（`t: list[int] = c.v`）由追踪器跟。⑤typed 容器存进**typed 字段**不是副本
  （自举转换器 `self.assigned = b` 就是这形状，曾被误当成副本而拒绝）；typed ABI 的方法 return 这种字段是同一个对象。
  ⑥动态 ABI 的函数只许 return 自己造的 typed 容器。⑦typed 名字的 `+=` 规则只对 list[int] / list[str] 保留别名
  （否则 list[float] 的 `b = a; b += [3.5]` 被拒 `cannot unbox into rawlist_f64`，而基线能编）。
  **Rust 神谕**：别名逐字节镜像；上面的拒绝按名字 bail；另有两个**早于本轮**的错字节形状（用上一个提交的神谕二进制
  实证）改为点名拒绝——实例的 typed 容器字段上调方法（`self.v.append(x)`、`c.v.append(7)`：运行期
  `AttributeError: 'str' object has no attribute 'append'`）、`for x in c.v:`（循环跑零次）。落地时与神谕根治
  （`wave8-oracle-root`）在 `convert_func` 入口有一处冲突：模块注册表快照按根治那条排在 `collect_dyn_for` 之前，
  副本追踪的 `saved_kept` 留在原位。
  **门禁**：`tests/test_wave8_alias_assign.py`（371 项：两个 typed 平面、CPython 现场期望值、记录类用解释器、真 ASan、
  结构断言、神谕逐字节/同拒）。探针 7 族 470 个：pybuild/siluc1/神谕 0 个错答案。主会话独立探针 31 + 8 个
  （`/tmp/wave8_alias_land/`：别名 24 个形状全部等于解释器；6 个会被看穿的副本形状点名拒绝；记录类 typed 字段 8 个
  形状——`b = c.v` 后改 → 点名拒绝，其余等于解释器）；**两树编译扫描** 92 个程序（examples / benchmarks / selfhost /
  wasm examples / irvm probes）`siluc1` 输出逐字节相同。
  **行为变化（不是错答案）**：list[str] 别名 `b += [5]` 运行期 `TypeError: expected str`（与注解的 `b: list[str]`
  一致；基线打印 `['x', 'y'] ['x', 'y', 5]`，因为 `b` 是动态副本）；list[float] 别名在 `+=` 之前被改 → 拒绝
  （list[int] / list[str] 的同一形状是对的）；条件重绑（`b = a; if c: b = [1, 2]; b[0] = 9`）保守拒绝，有 5 个
  基线上碰巧答对的探针因此变成拒绝。
  **仍开着**：`b = a; b += [5]` 在所有 Silu 平面（含参考解释器）重绑名字——语言级既定；typed-ABI 函数答 dict / list[float]
  仍调不了（既有 `cannot unbox into rawdict_ii`，响亮；`def f(d: dict[str, int]): e = d` 的 `cannot unbox into
  rawdict_si` 基线即有）；字面量的循环变量 / 动态列表元素位置放不下 typed 容器的引用（要变成别名得给运行时加一种
  引用 typed 容器的盒子，是新特性）；实例 typed 字段读进未注解名字再改是拒绝而不是别名；函数内 typed 局部量存进实例的
  **动态**字段后，再经该字段原地改、又读源名字——保守拒绝；神谕对够不到的形状一律按自己的字母表 bail（`print instance`、
  `local list literal elem`、`subscript_assign base`…），typed 字段上的方法调用与循环现在点名拒绝而不是错字节（派发未修）。
  **教训**：(a) "typed → 动态"的每一处转换都是一个副本，**跨调用边界的**（函数把形参存进模块级容器）模块层重放看不见
  ——探针要按"谁在调用之后还够得到"来写，不能只按单作用域写；(b) 判"是不是副本"先问运行时到底发没发生装箱：
  typed 字段存 typed 值是指针直存，当成副本会误拒自举转换器；(c) 神谕也会错字节——用上一个提交的源码另建一份基线
  二进制（`git archive HEAD reference/rust | tar -x` + `cargo build`）对拍，才能分清"本轮引入"与"早就有"。
- [x] **神谕"容器派发查错注册表"根治 + Python 平面同根因三处（2026-12-10，wave8-oracle-root，
  `reference/rust/src/bin/silu-conv.rs`、`silu/typed_codegen.py`、`silu/typed_call.py`、孪生重
  生成；语料 36 个 .ll 三平面字节不变）**：`ee95000` 的整函数拒绝**已撤**。
  ①**神谕**：函数入口先把该函数重新绑定的全部名字（形参 + 体内绑定名，`locals_of`，即 Python
  平面 `_forget_module_bindings` 的那一份）从十张模块注册表里摘掉（`forget_module_bindings`，
  函数出口 `restore_module_names` 恢复），且**排在 `collect_dyn_for` 之前**（它的 `dyn_iterable`
  也按名字问 `STR_SLOTS`：`v: str = "ab"` 下 `def g(v): n = 0; for n in v:` 曾被拒"for target n
  already holds a slot of another kind"）；`FN_REBOUND` 让 `is_declared` / `declared_global_ty`
  （模块 tail 的两个读者）对这种名字也不作答。
  ②**Python 平面**（`_infer_function_signatures`）：调用点实参原来一律按**模块**种类表解析——
  模块语句表的扫描会走进每个函数体，所以函数内的调用也是：`def f(x): return len(x)` /
  `s: str = "ab"` / `def g(s): return f(s)` / `print(g([1, 2]))` 在 pybuild 与 siluc1 上抛
  `TypeError: expected str`（CPython、解释器、神谕都打印 `2`）。现在调用点按所在作用域解析：
  **调用方自己重新绑定的名字绝不落进模块种类表，答动态**（= 同一调用在"模块下没有这个名字"
  时的解析结果）。
  ③**死 thunk**（`_walk_value_refs`）：模块级函数名被函数的形参/局部量/for 目标/推导式目标
  遮蔽时，曾多发一个没人调的 `silu_fnref_thunk_v` 和 funcref 表项；现在按函数自己的绑定名走。
  ④**调用派发**（`typed_call.py` 的 `_call_named`）：函数内对**函数值形参/局部量**的调用，
  名字与模块级函数同名时曾调到模块函数（`def v(a): return a + 1` / `def mk(n): return n * 3` /
  `def g(v): return v(2)` / `print(g(mk))` 打印 3，CPython/解释器 6；pybuild 与 siluc1 同错）。
  现在被调名字是当前函数自己的变量（`_scope_rebound`）时交给按值调用（`_call_obj_var`）；
  神谕对这个形状本来就拒绝（`unknown name: mk`），不需要镜像、没有改。
  **不变量（三平面都钉）**：重新绑定某名字的函数，编译结果与"模块下没有这个名字"完全相同——
  程序与"模块绑定改名后的同一程序"逐字节相同（只遮宿主两行）或以同样文案拒绝。
  证据：探针族 11,108 个程序，siluc1 输出变了 497 个（495 shadow + 2 extras，全部是函数
  重新绑定了模块级名字的程序），**对照程序 0 个变化、0 个新拒绝、121 个新接受**；神谕 vs
  siluc1 OK-MATCH 1488 → 2052 / SHADOW-REFUSED 382 → 0 / SHADOW-DIFF 132 → 0 /
  SHAPE-GAP 2717（影子与对照的拒绝文案逐条相同）/ DIFF-DIFF 639（既有的"形参推断 py 有 rs
  无"）/ BOTH-REFUSE 128。主会话独立探针 19 个（`/tmp/wave8_oracle_land/`）：11 个遮蔽调用点
  形状在 pybuild / siluc1 / 神谕 / 解释器上全等于 CPython，对照程序不变。
  语料 36 个 .ll：`ll conv rustconv` / `ll conv pyll` 36/36；`tools/gates.sh --no-pytest` 全绿
  （电池 2,670 格零发现，parity 35 / panicmsg 7 基线不变）。
  新门禁 `tests/test_wave8_oracle_scope.py`（1,219 项：7 种模块名 × 3 种绑定 × 15 种用法 = 315 个形状的
  不变量 + 神谕 = 孪生字节（或按规则点名拒绝）+ 值 = CPython/解释器；调用点 53 个形状三平面
  逐字节一致；手写形状 + 真 ASan）。`tests/test_wave7_alias_call.py` 的神谕段从"钉拒绝"改为
  "钉孪生字节 + CPython 值 + ASan 干净"。
  **为什么不是"按函数自己的注解/候选种类解析"**：实测那条字面规则会让 48 个**不含任何遮蔽**的
  对照程序变字节（其中 36 个原本与神谕逐字节一致，改后全部 DIFF）——神谕根本没有 pass-1 的
  调用点形参钉，无法镜像（硬约束 4）。记为后续（需神谕先有）。
  **仍开着（本轮没做）**：(a) 上面那条字面规则；(b) 同一个调用派发对**内建名**仍不认函数自己的
  变量——`def g(len): return len([1, 2])` / `print(g(5))` 在 siluc1 与神谕上都打印 `2`，CPython
  抛 `TypeError: 'int' object is not callable`（神谕同错，要修得双实现；归下一波"模块级函数/
  名字模型"）；推导式目标作被调名、以及模块级"赋值重绑定函数名后再调用"（后者现已被入口那条
  点名拒绝）。`_infer_function_signatures` 里还有一份旧的重复绑定名收集器（`rebound_names`）
  没合并。**顺带**：wave7 的 `ORACLE_CANNOT_REACH_THE_CALL` 多一条
  `read_an_instance_field_after_the_change_through_a_method: method base type`——方法接收者 `b`
  是 h 的动态形参、与模块级实例 `b` 同名，神谕原来靠这个 bug 把它当模块实例才走到调用点，
  现在按动态值拒绝（同一个程序、更诚实的理由，不是新拒绝）。
  **教训**：(1) 神谕里"先收集后摘除"的顺序也重要——`collect_dyn_for` 在转换之前跑，摘除必须
  排在它前面；(2) Python 平面任何"扫整张模块语句表"的 walk 都会走进函数体，等于把函数内的
  名字当模块名解析（`typed_codegen.py` 两处、`typed_call.py` 第三处都是这个形状）；(3) 验收
  "影子程序 == 改名对照程序"比"与神谕一致"更强：神谕也有自己的缺口，改名对照把"形状缺口"与
  "遮蔽致错"分开；(4) 写进 `typed_codegen.py` 的代码在自举子集里不能让嵌套函数捕获外层局部量
  （传参）。
- [x] **程序入口的退出码 + 两个模块级名字与函数符号相撞（2026-12-10，夜间第 8 轮
  `wave8-exit-code`；36 语料 `.ll` 用户代码逐字节不变；前缀 556,560 → 557,270 B，
  +710 B 恰是新函数 `pyobj_exit_code`）**：
  ①**入口按运行期的值作答**：`convert`（`silu/silu_ir_to_llvm.py`）与神谕 `walk_module`
  的入口只认 i64 返回——无注解 main 的装箱返回值（`def main(): return fib(7)` 退出码 0，
  解释器 13；`return len(xs)`、`return x` 同错）与 `-> bool: return True`（0）都被丢掉。
  现在 bool 返回 `zext` 到 i32，装箱返回经运行时函数 `pyobj_exit_code`（NULL 盒 0、int 盒
  取值、bool 盒 0/1、其它盒 0——按运行期的值读，类型只在运行期才知道也对）；int 返回保持
  `trunc`，float / str / 容器 / 实例保持 `ret i32 0`。
  ②**`def main(n)` 点名拒绝**：入口无参调用它——Python 平面在调用处崩（`list index out of
  range`）、siluc1 与神谕发出缺一个实参的调用（siluc1 的二进制打印 None）。三个编译
  平面同文案拒绝 `main() takes N argument(s); the program entry calls it with none`
  （与 wasm 后端同一句话）；解释器仍在运行期报错。
  ③**模块变量叫 `main`（没有 `def main`）**：模块变量槽的 LLVM 符号就是源码名，`main = 5`
  让 `@main` 只剩数据、没有 `define`——pybuild 拒绝且文案只有 `main`，siluc1 与神谕的
  模块被 C 启动代码调进数据段（SIGBUS，零输出）。现在在 IR 里改名为 `__silu_main_var`
  （`_module_name_clashes`：名字节点与字符串操作数全改，函数内的读与绑定也改；同名字段与
  方法不受影响），与用户函数 `main` → `__silu_user_main` 同一类处理。解释器在模块末尾调用
  `main` 当时持有的值，这些平面只调用 `def main`，所以它只能由**字面量的普通赋值**与
  增强赋值绑定；`main = g`、`main = x`、`main = g()`、for 目标、推导式目标、元组解包
  一律点名拒绝。
  ④**函数名被模块级赋值重绑定**（`def f() ...` 之后 `f = 5`）：赋值占了函数的符号，函数
  定义整个消失，`f()` 跳进数据（siluc1 SIGBUS；CPython 在调用处 `TypeError`）。三个编译
  平面 + 神谕同文案拒绝 `a function name cannot be rebound by an assignment: 'f'`
  （def 前后、带注解、增强赋值、for 目标、元组解包、链式赋值、推导式目标都算；`def main`
  之后再 `main = 5` 报 `'main'`）。函数内的同名局部量、与**方法**同名的模块变量、
  被提升改名的嵌套函数不受影响。
  ⑤**神谕对"程序自己调用 `main()`"点名拒绝**（主会话复核时发现，主线同样复现）：神谕把
  用户 `main` 发射成 `@__silu_user_main`，却没改写程序里写出的调用点——模块层或函数内的
  `main()` 都是对入口自身的调用，二进制 SIGSEGV。Python 平面有 `_rename_main_callsites`、
  与解释器一致（入口再调一次，`main` 跑两遍）。现在 `module_name_clashes` 里点名拒绝，
  根治（镜像 `_rename_main_callsites`）留给下一波。
  **Rust 神谕镜像**：入口发射逐槽一致（`pyobj_exit_code` 调用占 `call` 之后的一个匿名
  槽）；`module_name_clashes` 是同一个 pass（`function_symbols` 含类方法的 mangling），
  在 Json 检测之前跑。37 个探针（`/tmp/wave8_exit_code/probes`）上神谕与 siluc1 的 `.ll`：
  基线 32 一致 / 4 分歧 → 31 一致 / 3 分歧 / 2 个两边同文案拒绝。
  **门禁**：`tests/test_wave8_entry_exit_code.py`（605 项：两个 typed 平面对参考解释器、
  神谕字节、真 ASan 覆盖每个盒 tag、结构断言）；`tests/test_asan_reachers.py` 加
  `pyobj_exit_code` 的到达程序；`tools/gates.sh --no-pytest` 全绿（电池 445 探针 × 6 平面
  0 findings；parity 35 / panicmsg 7 基线不变）。主会话独立探针 61 个（入口形状、
  `def main(n)`、模块变量 `main` 的 20 个形状、函数名重绑定 18 个形状；
  `/tmp/wave8_exit_land/`）：pybuild 与 siluc1 逐格一致，入口与模块变量形状全部等于
  解释器。
  **主会话落地时的一处修正**：交付稿写"同名关键字不受改名影响"，实测记录类构造器的
  关键字 `C(main=5)` 也被改名、被拒为 `unexpected keyword argument '__silu_main_var'`
  ——两个孪生补上"构造器调用的关键字是字段名，不改名"（`_class_names` /
  `_is_ctor_call`）并钉进测试。
  **仍开着**：(a) 同一根因的其余部分——模块变量取了**运行时 / libc 符号**的名字
  （`printf = 5`、`malloc = 5`、`create_int = 5`、`exit = 5`、`silu_true = 5`）：pybuild 以
  光名字拒绝（`Error building x.si: malloc`）、神谕的 .ll 被 clang 拒（`redefinition of
  global '@malloc'`）、siluc1 **不拒绝**——符号被用到时二进制 SIGBUS；根治要在
  `_declare_var` 给变量槽一个私有符号映射（`typed_codegen.py` + 神谕约 200 处拼写点）。
  (b) 模块变量 `main` 可能未绑定就读的报错文案里是改名后的名字
  （`name '__silu_main_var' is not defined`）。(c) ir2c：`-> object: return 7` / `return
  True` 答 0、`def main(): return None` 被拒；对被重绑定的函数名它照解释器答 5（不拒绝）。
  (d) 神谕：模块级 `if` 里的 `def main` 它看不见（`if True: def main(): return 6` 答退出码
  0）；自己的签名推断（`return len(xs)` 它当 int 返回、siluc1 当装箱）。(e) 模块层先调用
  后 `def main`（`main()` 在 `def main` 之前）：pybuild / siluc1 / ir2c 照跑（打两行 11、
  退出 0）、解释器 NameError。(f) 模块层 `return` / `raise` 作末条语句且另有 `def main`：
  Python 平面以**空文案**拒绝、siluc1 对 `return` 空文案拒绝而对 `raise` 照跑。
  **教训**：(1) 入口语义的参照是 `silu interpret`，不是 CPython（它不调用 main）——期望值
  现场取自解释器；(2) 模块变量槽、函数、运行时函数、libc 符号在同一个 LLVM 命名空间里，
  凡是"用户可取的名字"都要按这个视角审；(3) 测试表跨表 id 必须唯一——两张表的
  `augmented` 撞名让 fixture 的字典把程序换成了另一个，表现成"解释器瞬态答错"，差分
  脚本先怀疑自己的表；(4) 自举子集里类属性对实例不可见，常量放模块层；神谕的
  `Val::head()` 是节点自己的头；(5) 文档里"不受影响"的每一类名字都要有探针——
  参数、关键字、字段、方法、构造器关键字各是一类。
- [x] **动态值上的空串谓词答 False——已落地（2026-12-10，夜间第 8 轮；只动 `silu/pyobj_runtime.py` 的
  `_emit_str_pred` 一处分支，前缀 556,554 → 556,560 B）**：构造族扫描（文件头 ⑥）的 S11 空串部分——
  pybuild / siluc1 上动态值的 `"".isalpha()` / `"".isspace()` / `"".isdigit()` 一律答 True（循环变量、
  `s: object = ""`、动态列表元素、dict 的值）；CPython、解释器答 False。**根因**：动态层谓词的发射器
  把空串引到返回 True 的块，而它自己的文档字符串写着 "empty -> False"（typed `str` 槽走另一套发射器，
  一直是对的）。**修法**：空串分支改指向 False 块。新钉 `tests/test_wave8_pred_empty.py`（31 项 + 8 项
  strict xfail）；旧运行时上 18 项红。
  **同一族里写成文档化的既定边界**（`docs/python_differences.md` §2，实测）：三个谓词只对 ASCII 准确，
  非 ASCII 文本的答案随路径不同——**同一个编译器内部就不一致**：typed `str` 槽把非 ASCII 一律当"字母"
  （`"é".isalpha()` 对；`"٥".isdigit()`、`"\\u00a0".isspace()` 答 False、`"·".isalpha()` 答 True）；
  动态值（`object` 槽、未注解形参）的发射器范围是纯 ASCII，非 ASCII 一律答 False（`"é".isalpha()`
  也 False）；C 后端同动态路径且不支持 `isspace`；解释器按 CPython。根治需要 Unicode 字符类别表，
  与 `upper()`/`lower()` 是同一类裁决项（**待用户裁决**）。wasm 后端对这三个方法一律不支持（响亮）。
  **教训**：⑱量"某路径的行为"之前先确认探针真的走到了那条路径——`s = "é"` 与 `for s in [...]` 都被
  推断成 typed `str`，第一版文档据此把"非 ASCII 当字母"错记成动态路径的行为；`object` 槽经函数返回值
  填充才是真正的动态接收者。
- [x] **参考解释器：序列模式里的星号项按 CPython 匹配——已落地（2026-12-10，夜间第 8 轮；只动
  `silu/interpreter.py` 的 `_match_ast_pattern`）**：构造族扫描（文件头 ⑥）的 R1——`case [a, *b]` 对
  `[1, 2, 3]` 落到 `case _`，CPython 绑定 `a = 1`、`b = [2, 3]`；12 个变体里 8 个错（`[*b, a]`、
  `[a, *b, c]`、元组主题、带守卫、函数内）。参考平面自己答错会让 `silu verify` 误报。**根因**：
  `MatchSequence` 分支把星号项按 1 个计并要求长度相等；`MatchStar` 分支只在长度恰好相等时才走到，
  带名字时抛 `star patterns are not supported`。**修法**：星号之前的项从左匹配、之后的项从右匹配，
  星号取其余项组成的新列表（元组主题也一样，同 CPython），无名 `*_` 丢弃；`MatchStar` 的死分支删除；
  `visit_Match` 的文档字符串按实际支持面改写。16 个探针（`/tmp/wave8_r1/`）解释器 = CPython。新钉
  `tests/test_wave8_interp_match.py`（17 项，含无星号的回归；旧解释器上 11 项红）。
  **顺带核实（实测，不是发现）**：子模式失败后 CPython 3.12 同样不保留已绑定的捕获（`NameError`），
  解释器的回滚与它一致。**R2 写成文档化的既定边界**（`docs/python_differences.md`）：解释器上
  `__name__` 只在入口文件里是 `__main__`——导入被内联进同一个全局环境，被导入文件里读到的也是
  `__main__`，它写的 `if __name__ == "__main__":` 守卫会执行；根治要在导入内联时把被导入文件的
  `__name__` 替换成模块名常量，三份前端孪生都得同改（编译平面目前对 `__name__` 一律响亮拒绝），
  留待后续。同一张表里 `match` 一行原先写解释器是"完整模式匹配"，按实际支持面改写
  （映射模式响亮拒绝；编译平面动态主题不支持序列模式；或模式自举前端解析期拒绝）。
- [x] **模块级 `raise` 之后还有语句：不再产出非法 IR——已落地（2026-12-10，夜间第 8 轮；只动
  `silu/typed_codegen.py` 的 `_convert_node_scoped` 模块分支与基类 `silu/silu_ir_to_llvm.py` 的同一条
  循环，各 +6 行；`raise` 是最后一条语句的程序 `.ll` 逐字节不变）**：构造族扫描（文件头 ⑥）的 B1——
  `print("start"); raise ValueError("v"); print("unreachable")` 在 pybuild / siluc1 / siluc 上被 clang 拒
  （`expected instruction opcode`），解释器与 ir2c 对。**根因**：`raise` 发射 `exit(1)` + `unreachable`
  终结当前块，而模块级语句循环不看清不清终结，后面的语句照常追加在终结指令之后，模块体自己的 `ret`
  也没写。**修法**：转换每条模块级语句之前，若当前块已终结，就换到一个没有边到达的新块
  （`mod_dead`）——模块后面的 `def` / 类定义仍被登记（`raise` 之前定义的函数用到之后的类照样能编译），
  入口对 `main()` 的调用落在这个死块里不会执行；`raise` 是最后一条语句时不会开新块。神谕对模块级
  `raise` 一向整体拒绝（`unsupported in R2 milestone: raise target`），关系不变。4 个探针
  （`/tmp/wave8_r1/raise_*.si`）pybuild = siluc1 = CPython 同退出码同输出，`raise_exit_then`（不能引
  `sys`，改成常量条件）五个平面全同。新钉 `tests/test_wave8_raise_then_statement.py`（25 项：11 个
  程序 × 两个转换器平面 + "`main` 的任何基本块里终结指令之后没有指令"的结构断言）；旧转换器上 16 项红。
  **教训**：⑰"块终结后 `break`"是函数体与循环体的规矩（后面的语句直接不转换），模块体不能照搬——
  模块级语句有**登记**副作用（类、入口），跳过会让本来能编译的程序编译不了；正确做法是继续转换
  但放进不可达块。
- [x] **打印容器里的字符串按 repr 输出——已落地（2026-12-10，夜间第 8 轮；只动 `silu/pyobj_runtime.py`
  （外加 `silu/silu_ir_to_llvm.py` 的 `__init__` 一行惰性属性），前缀 550,730 → 556,554 B，语料用户代码
  字节不变）**：`print(["it's", "a\nb"])` 在 pybuild / siluc1 上打印 `['it's', 'a` + 真换行 + `b']`
  （CPython `["it's", 'a\nb']`）；构造族扫描（文件头 ⑥）的 S1。12 个形状里 11 个错：typed `list[str]`、
  动态列表、`object` 注解、dict 的键与值、元组、集合、嵌套——`repr(xs)`/`str(xs)`/f-string 是对的。
  **根因**：取值路径 `pyobj_repr_value` 的字符串分支选引号（`pyobj_repr_dquote`）+ 转义
  （`rawstr_repr_escape`）；打印容器元素的 `pyobj_repr_print` 自己有一个字符串分支——只是
  `printf("'%.*s'")`，是前者的一份退化副本。**修法**：转义字节分类的循环只写一份
  （`_emit_repr_body_walk`），由 `_repr_out` 决定输出到 rawstr 累加器（`rawstr_repr_escape`）还是
  stdout（新 `pyobj_repr_print_body`）；`pyobj_repr_print` 用同一个 `pyobj_repr_dquote` 选引号；两段
  转义之间的原样字节成段输出（原来逐字节）。不依赖 rawstr 的基础转换器（可选动态后端）也因此得到
  正确的 repr。证据：`/tmp/wave8_s1/` 12 个探针 pybuild = siluc1 = CPython 12/12（神谕对它接受的
  7 个一致）；`/tmp/wave8_print_repr/matrix.py` 24 种字符串 × 15 个程序对拍 CPython，去掉不换行
  空格后 0 差异。新钉 `tests/test_wave8_print_repr.py`（48 项 + 2 项 strict xfail）；同一文件在旧
  运行时上 36 项红。
  **仍开着**：⑴非 ASCII 的不可打印字符（U+00A0 等）CPython 的 repr 转义成 `\xa0`，Silu 原样输出——
  取值路径同样，缺 Unicode 类别表（与 `upper()/lower()` 只映射 ASCII 同一类裁决项），已钉 strict
  xfail；⑵顶层 `print(s)` 遇到字符串里的 NUL 字节截断输出（`print_str` 用 `printf("%.*s")`，遇 NUL
  即停；CPython 原样写出）——前缀没有 `fwrite`/`stdout` 声明，修它要加外部符号并连带跑 wasm 层；
  ⑶wasm 后端自己的打印实现有同类问题：12 个探针里 6 个不对（`object` 注解的列表、元组、混合列表、
  typed 形参、嵌套、集合）。
  **教训**：⑭同一种文本的"取值"与"打印"是两个发射点时，让它们共用同一份字节分类，而不是各写一份；
  ⑮写进转换器的代码不能有捕获外层变量的嵌套 def（"输出汇"闭包第一版就撞上了：`nested function …
  captures enclosing variable(s) ['i32']`），用"方法 + 参数"代替闭包；⑯改了转换器源之后先
  `ensure_siluc()` 再 `silu build selfhost/silu_conv_main.si`——否则编的是磁盘上陈旧的压平孪生，
  报的错指向已经不存在的函数。
- [x] **C 后端（ir2c）：动态列表交给 typed list 形参，改的是调用方的列表
  （2026-12-10，夜间第 8 轮 `wave8-ir2c-handoff`；25 个基准的 C 逐字节不变、
  探针电池 ir2c 平面 0 静默错答案、基线不增不减）**：`def g(ys: list[int]):
  ys.append(1)` 以 `a = []` 调 `g(a)` 后打印 `[]`（CPython `[1]`；第 7 轮
  留下的②）。根因：调用点 `coerce_arg → expect_ty → obj_as_list_*` 把动态
  列表（PObj* 元素的盒子）解箱成**新的一份** typed `List*`——C 是
  `fn_g(obj_as_list_int(v_a))`——被调方改副本，没有任何东西回到调用方。
  94 个探针的家族在旧 ir2c 上 `DIFF=74 MATCH=14 RAISE=3 RAISE-SAME=1
  REJECT=2`（int/bool/float/str 元素、赋值别名、装在容器里的元素、调用点在
  函数里/经未注解形参/循环里/按关键字/作操作数、转发与递归的被调方）。
  现在（`selfhost/ir2c.si` 约 +790 行，仍在自举子集内；参考解释器跑它产出
  的 C 与编译版逐字节相同）：
  ①**只读的被调方字节不变**；
  ②**改副本的被调方**：调用点把盒子落成临时量，解箱进具名副本 `List* cp`，
  调用后 `plist_writeback_int/bool/float/str(box, cp)` 把副本写回**盒子自己的
  List**——同一个 List，第二个名字、装着它的容器都看得见；槽位在"同一下标、
  同一个值"时保留元素盒。每个 (函数, typed 容器形参) 的摘要：0=只读 / 1=原地
  改 / 2=把副本带出调用或用在走查读不懂的形式里——对函数体做一次语法走查
  （`cn_*`），跟随绑定到该形参的名字（`x = ys` 进集合、重绑离开、分支取并、
  循环体走到不动点），沿转发的调用闭包（`summarize_params`）；
  ③**编译期按名拒绝**（都是合法 Python，每条都有测试）：把副本带出调用的
  （返回、存进字段、交给会留下它的函数）——Python 那里只有一个列表；改了
  副本又**可能第二次够到调用方列表**的（读动态模块变量、经实例字段、另一个
  动态形参、它调用的函数里读）——一个对象的两个视图之间，改动的先后保不住。
  "够得到吗"：每个函数体在发现阶段用 `sealing` 再转换一遍（同一个
  `Gen.expr`，类型与真实转换一致；模块变量表前后有对照检查），记下它求值的
  每个动态值、读的每个动态模块变量、调的每个函数，再沿调用边闭包
  （`discover_sealing`）；
  ④**运行期检查**（编译期不知道哪两个是同一个列表）：同一个动态列表给了会
  改它的被调方的两个 typed list 形参 → 调用前停
  `ir2c: 'g' is called with one and the same dynamic list ...`；只"包裹"别人
  列表的盒子（pjv 的 JSON 节点元素数组、`d: object = xs` 的 typed 列表——
  `plist_wrap`；两者都在盒子的 `i` 上做记号）→
  `ir2c: ... only wraps the list of a typed value, or of a JSON node ...`。
  **数字**：家族 94 个，ir2c → `DIFF=2 MATCH=71 RAISE=5 RAISE-SAME=1
  REJECT=15`（74 个错答案：57 个对了、12 个编译期拒绝、4 个运行期停、1 个
  仍错；另有 1 个原本答对的程序现在被保守拒绝——分支里重绑后返回，见④）；
  对照平面 interp `MATCH=92 DIFF=1 RAISE-DIFF=1`、pybuild/siluc1
  `MATCH=53 DIFF=6 RAISE=1 RAISE-DIFF=1 REJECT=33`（本轮没碰）。专挑写回的
  第二轮 30 个（模块变量、回调链、互相递归、对象字段、再入、清空后扩容、
  两万个元素）：`DIFF=25` → `0`（`MATCH=20 REJECT=9 RAISE-DIFF=1`）。25 个
  基准的 C 与改前逐字节相同；转换时间（ir2c 接受的 23 个基准合计，各 3 轮）
  359–365 ms → 379–386 ms，约 +5%——每个函数体多一次发现阶段的转换。测试
  `tests/test_ir2c_semantics.py` 72 → 92
  （+8 个程序、2 个记录类程序、8 条编译期拒绝、2 条运行期拒绝；期望值都是
  CPython 现场跑出来的，记录类用参考解释器）。门禁：`tools/gates.sh
  --no-pytest` 全绿（电池 445 探针 × 6 平面 0 findings）。
  **仍开着**：①`x = a[0]; ys.insert(0, 9)` 之后 `x is a[1]` 答 False（应
  True）——元素盒按 (下标, 值) 复用，挪了位置就换新盒（这条改前是
  IndexError）；②typed 列表装进动态名字是拷贝（`plist_ints`）：`t: list[int]
  = [1]; a: object = t; g(a); print(a, t)` 答 `[1, 2] [1]`，另一轮扫描的 I4
  （`inner = [1]; a = [inner]; a[0].append(2)`、`def get() -> list: return
  data`）同根，pybuild/siluc1 同错，**本轮未处理**；③同族的**兄弟形状没修**：
  动态列表存进 typed 槽/记录字段/typed 返回值/dict 值也是拷贝（5 个探针，
  pybuild/siluc1 同错）；④保守拒绝：被调方另有动态形参（哪怕实参是另一个
  列表）、分支里重绑后返回、在推导式里用到形参（走查把 `list_comp` 当
  "可能保留"）；⑤既有的 pjv 桥洞：`x: object = root; print(x)` 段错误（改前
  改后一样）；⑥I5：`r = xs.append(2)` 整个调用被换成常量 None
  （`clear`/`extend`/`insert`/`reverse` 同），**本轮未处理**。
  **教训**：①写回只对"盒子拥有自己的 List"成立——pjv 桥、`plist(` 包裹
  typed 列表这两种盒子只借用别人的数组：第一版写回把盒子塞进了 JSON 节点
  的元素里（ASan 下 `str_eq` SEGV），新写路径先问"要写的这个存储归谁"；
  ②发现阶段的表要在真实模块转换**之前**算好（第一版算在之后，模块级调用
  看到空表，每个调用都被拒）；③`holds_dyn` 递归看类字段，清环哨兵只能在最
  外层清（每层都清时自引用的 `left: Node` 无限递归）。
- [x] **循环里覆盖 dict 的值：某些大小下 panic——已落地（2026-12-10，夜间第 8 轮；只动
  `silu/pyobj_runtime.py` 的 `dict_set`，前缀 551,968 → 550,730 B，语料用户代码字节不变）**：
  `d = {"a": 1, "b": 2}` + `for k in d: d[k] = d[k] * 10` 在 pybuild / siluc1 上
  `RuntimeError: dictionary modified during iteration`（3 项却正常）；CPython、解释器、ir2c 都对。
  构造族扫描（文件头 ⑥ 的 S7）抽测 22 个大小里 2、5、10 项触发——正是哈希表"刚扩容完"的大小。
  **根因**：`dict_set` 的负载检查 `(used+1)*3 > cap*2` 写在探测**之前**，表停在阈值上时任何一次
  赋值（哪怕只是覆盖已有键、甚至写的是另一个已有键）都调用 `dict_rehash`，它重新分配 entries
  数组并压紧，循环看门狗 `pyobj_dict_watch` 如实报告 entries 指针变了。**修法**：检查挪到探测
  未命中之后——只有真正插入新键才判断是否扩表（扩表仍在放置新键之前，表永远不会被填满），
  覆盖不碰表结构；大小看门狗不变。证据：`/tmp/wave8_s7/` 五个探针六个平面全对；135 个程序对拍
  真 CPython（1–120 项全扫 + 删除后覆盖 + 循环后插入 + update/setdefault）在 pybuild 上只剩
  两处既定的 panic 输出位置差异（插入/删除改变大小的循环：两个平面都抛同类同文案的
  RuntimeError）和一处既有缺口（`d |= {...}` 不支持）。新钉 `tests/test_wave8_dict_overwrite.py`
  （111 项：两个转换器平面 × 尺寸 1–24 与后续各次扩容后的首批大小、16 个形状、看门狗两条、
  `dict_set` 在两个平面的 IR 形状、真 ASan）；同一文件在旧转换器上 52 项红（失败的正是
  2/5/10/21/42/85/170/341 与阈值上的形状）。
  **教训**：⑫"每次写入前的扩容检查"这类**无条件**的前置动作，等价于"写操作必然改变结构"——
  看门狗、迭代器、快照都会把它当成一次结构变更；负载检查属于**插入路径**（typed raw dict 的
  "覆盖写永不 reindex"早就是这样，动态 dict 漏了）。⑬触发条件与**大小**相关的 bug，扫描时按
  1..N 全扫而不是抽样——2、5、10 恰好是 `(n+1)*3 > 2*cap` 的解。

- [x] **wasm 后端的程序入口：模块代码之后调用 main()（2026-12-10，夜间第 8 轮 `wave8-wasm-main`；
  已落地 `4068280`；没有 main 的模块 WAT 逐字节不变）**：
  `$silu_main` 过去只跑模块级语句——`def main(): print(1); return 3` 在 wasm 平面什么都不打印、
  退出 0（解释器与 native：打印 `1`、退出 3）。给定 9 个探针（w1/w5/w7/w9/w10/w11/w12/w13/w14）
  的 wasm 列全是"少一段输出 / 退出 0"，根因只有一个：后端把 `emit_toplevel` 的语句装进
  `$silu_main`（没有 result），宿主拿入口返回值当退出码，而入口什么都不返回；
  `wasm/examples/` 全是没有 main 的脚本，三个门禁都没覆盖到。**修法**（`selfhost/wasm_backend.si`
  的 `emit_entry`，在 `main()` 里紧跟 `emit_toplevel`）：模块语句之后发射 `(call $main)`；
  kind "i" → `(i64.and … 255)`（进程退出码 = 低 8 位：`-1` → 255、`256` → 0），其它 kind →
  `(drop (call $main)) (i64.const 0)`；`$silu_main` 仅在模块定义了 main 时带 `(result i64)`
  （示例 30 + 基准 25 个程序前后 `cmp` 逐字节相同）。模块自己调用 main 就跑两次（w5：`1\n1\n`）。
  **编译期拒绝**（`wasm_backend refuse: …`，exit 3，不出 WAT）：①main 带形参（w12/m18）；
  ②main 返回 bool（当时参照平面不一致、不猜；`wave8-wasm-bool` 起 typed 平面按运行期的值作答，
  五个平面一致：bool 是退出码 1 / 0，`emit_entry` 发射 `(i64.and (call $main) (i64.const 1))`，
  两条拒绝探针改入入口探针并加三条——True / False / 比较 / `-> bool` / bool 变量，共 14 条）；③模块级再次绑定名字 main（m22/g12；native 也是构建
  失败）；④main 定义在模块级控制流语句体内（m14/f6/g11——后端只把顶层 def 登记成函数，原来
  静默跳过）；⑤程序里有类而 main 的返回值不是"构造上必为 int"（整数字面量、`len()`、其算术）——
  **记录是 i64 槽里的指针，与 int 同为 kind "i"，第一版把记录地址的低 8 位当成了退出码**
  （h01/h02，追加探针时才看到；探针输出恰好是 0，是因为记录是该模块的第一笔堆分配，地址
  1024 = 堆起点，低字节为 0——数据段再长一点就是别的数）。
  **树解释器**（`selfhost/ir_interp.si`，ll 语料成员）：只跑模块语句，对定义了 main 的程序原来
  静默跳过 main、退出 0；现在在任何输出之前
  `ir_interp bail: the entry main() is outside this interpreter's subset: …`（exit 3，
  优先于其它子集违规上报）。
  **门禁**：新示例 `main_entry.si`（模块代码在前、显式 + 隐式两次调用、无 return）/
  `main_exit_code.si`（`-> int`，退出 3）/ `main_str_answer.si`（`-> str`，退出 0），各带空
  `.interp` sidecar（参照 = `silu interpret`——CPython 不调用 main）；`test_backend.mjs` 对带
  `.interp` 的示例**连退出码一起比**（其余示例仍须退出 0），另加 7 条拒绝探针与 9 条入口探针
  （参照是解释器）；三个示例进 `test_run.mjs` 的 `INTERP_LOUD`。wasm 层八步全绿：run 4/33 +
  29 loud、L2 33/33 + 14/14 trap + 17/17 refuse + 13/13 loud + 9/9 entry、corpus 16/16、
  wat2wasm 58/58、compile 31/31；`tools/gates.sh --no-pytest` 全绿（ir 37/37×2、ll 36/36×2、
  电池 445×6 零发现）；`test_selfhost_m2/m4`、`test_frontend_parity_corpus`、
  `test_llvmlite_text`、`test_si_converter_native_parity` 152 passed。
  **仍开着（探针时发现，没有断言它们对）**：⑴typed 平面（pybuild / siluc1 / Rust 神谕）上未注解
  的 main 返回函数调用、`len()` 或模块全局时退出码恒 0（`return fib(7)`、`return len(xs)`、
  `return x`：函数返回值装箱，入口只认 i32/i64；解释器与 C 后端给的是真值；局部名字与字面量
  是对的）——wasm 平面按题设语义给真值；**第 8 轮 `wave8-exit-code` 在修**（见文件头 ⑤）；
  ⑵程序里有类时，main 返回名字或函数调用即使确实是 int
  也被第 ⑤条拒绝（后端没有能区分 int 与记录指针的类型分析）；⑶没有 def 的 `main = lambda: 3` /
  `main = helper` 在 wasm 平面仍是既有的 trap / 汇编器报错（响亮，但不是点名拒绝）；
  ⑷`-> object` 的 main 两路分别返回 int 与 None（h05）：wasm trap、native 0、解释器 7；
  ⑸模块级先调用后定义（m11）：native 与 wasm 都跑（`11\n11\n`），解释器 NameError——既有分歧。
  **合入须知**：`wasm/web/index.html`（示例下拉）随本次一起提交；`wasm/web/BUILD_INFO.txt`
  **没有动**——它在 main 上就已经与本地构建对不上（未改动的树上 `siluc1.wasm` 提交值
  3,111,381 B、本地构建 4,805,616 B），本次只让 `backend.wasm` +19,940 B、`interp.wasm`
  +423 B，要不要重戳由集成时决定（门禁跑完会把它还原）。`AGENTS.md` 没有改。
  **教训**：⑴"函数种类是 i"不等于"值是 int"——这个后端的类型函数对认不出的东西一律答 "i"，
  把 i64 当退出码、指针、下标用之前先问它从哪来；⑵探针的输出恰好是 0 不等于对（记录地址 1024
  的低字节为 0），换一个数据段大小就错；⑶参照平面自己不一致的形状（bool 返回值）不猜，点名拒绝。

- [x] **实参边界的五个静默错答案（2026-12-10，夜间第 7 轮 `wave7-args`；36 语料 `.ll` 用户代码
  逐字节不变；前缀 540,946 → 551,968 B）**：
  ①**不可哈希的针**：`print([1, 2] in {"a": 1})` 答 False（`not in` 答 True）——动态 dict 探针哈希的
  是盒的 payload 字（列表的长度），typed dict 的探针对任何非 str 针答常量 False。`pyobj_hash_key`
  （`dict_find_probe`、`pyobj_contains` 的 set 分支、`pyobj_set_discard` 的首条指令）对 list/dict/set
  盒答 CPython 的 `TypeError: unhashable type: 'list'`（tuple 递归查元素）；typed dict 对动态针在
  `mbr_nn` 块同样检查，静态已知的针（字面量、推导式、typed list/dict 名）编译期拒绝——与其它
  typed-dict 操作的键同规矩；str 常量针不多发指令（语料钉住的站点字节不变）。
  ②**None 下标**：`xs.pop(None)` 弹末元素（None 盒是统一 ABI 给缺省实参补的空指针）、
  `xs.insert(None, 9)` 读空盒崩。pop 派发知道调用给了几个实参；`pyobj_int_arg`（`list_insert`
  接收者门之后、pop 下标路径的首条指令）对非 int/bool 答 `'<type>' object cannot be interpreted
  as an integer`。`dict.pop(None)` 答 `KeyError: None`（动态 dict 与经动态键的 typed dict）；typed
  dict 的 `get`/两参 `pop` 对 None 键答默认值；str 键 typed dict 的 None 字面量键仍是既有的编译期
  拒绝。动态列表的 pop 的 IndexError 文案同 CPython（`[1].pop(5)` 原说 "pop from empty list"）。
  ③**`dict(x)`**：`dict_update` 跳过空来源、把任何盒当 dict 读 → `{}`；现在校验来源（dict 或成对
  可迭代），答 CPython 的 `'<type>' object is not iterable` /
  `cannot convert dictionary update sequence element #N to a sequence` /
  `dictionary update sequence element #N has length L; 2 is required`；`dict(None)` 编译期拒绝。
  `d.update(x)` 走同一条路，update 派发也知道实参个数（`update(None)` 原是静默空操作），set 接收者
  先校验来源再迭代。
  ④切片 None 边界与 None 步长：`_slice_bound` → `_index_argument` →
  `pyobj_index_arg(box, none_value)`，带 `i1 given` 标志；**None 步长即步长 1**
  （CPython 对 `xs[::None]` 答 `[1, 2, 3]`）：`_step_is_one` 一处判定
  "省略 / None 字面量 / 整数字面量 1"，用于 `_slice_step`、typed str 快路、
  dict 键视图、成员视图、计数惯用法五个站点；动态步长经同一条规则读取，None
  值为 1（原来 `xs[::None]`、`xs[::n]` 都是 `TypeError: expected an int
  value`）。float/str 的边界与步长由 `_refuse_non_index_kind` 编译期拒绝
  （`xs[1.0:2]` 曾答 `xs[1:2]`；三个视图站点的旧门把字面量 `1.0` 读成 1，
  `d[s[0:2:1.0]]` 曾静默取到值——**判"是否为 1"必须限定 int，Python 里
  `1.0 == 1`**）。
  ⑤**动态名字上的函数值相等**：`f = mk; g = f; f == g` 答 False——`pyobj_deep_eq` 对两个 tag-7
  盒落到 false；`pyobj_fn_eq` 按两个盒子指向的函数（及绑定接收者）是否同一作答。
  **Rust 神谕镜像**：步长（`slice_step_is_one` 同一判定）；dict 键视图与 str 字段切片此前忽略步长
  （`d[dna[1:4:2]]` 按 `dna[1:4]` 取键答 1、`self.src[1:4:2]` 答 `self.src[1:4]`），已修；
  `tests/test_rust_oracle_ir_validity.py` +9 个被接受形状。
  **门禁**：`tests/test_wave7_args.py`（454 项 / 281 程序，两个 typed 平面、CPython 现场期望值、
  真 ASan、结构断言）；`tests/test_runtime_reachability.py` 去掉 `pyobj_fn_self` 的白名单项。
  **仍开着（探针时发现，没有断言它们对）**：动态 dict 存得进 None 键（`d[None] = 2`：`None in d`
  真、`len(d)` 为 1）却把自己打印成 `{}`，`d.update([[None, 2]])` 静默丢这一对；typed dict 存
  None 键（`d[n] = 5`、`setdefault(n, 5)`、计数惯用法）是响亮拒绝 `TypeError: expected str key`
  （CPython 存得进）；直接名字上的两个函数值相等编译期拒绝（`cannot coerce func:a to i64`）；
  `pop`/`dict` 的元数文案与 CPython 不同；`d |= None` 死于信号（None 操作数策略是用户保留项）；
  神谕 `k: object = {}` 留裸 dict（`{} in d` 答 False）；其它 None 实参文案不同（`del xs[None]`、
  `chr(None)`、`int("5", None)` 说 `expected an int value`；`xs.index(2, None)` 被拒
  `must be str, not int`）。
  **教训**：⑩简报里的"CPython 语义"前提也要先跑一遍真 CPython（我把"`xs[::None]` 是 TypeError"
  写进了简报，实际是步长 1）；⑪第一版 `_step_is_one` 用 `step_node[1] == 1` 判，把 `xs[::1.0]`
  又静默放过去——自己的测试文件当场抓到（`slice_float_step`）。
- [x] **typed ↔ 动态容器跨调用交接（2026-12-09，夜间第 7 轮 `wave7-alias-call`；36 语料 `.ll`
  用户代码逐字节不变）**：`def g(xs): xs.append(1)` 以 `g(a)`（`a: list[int] = []`）调用时，
  被调方改的是副本、调用方打印 `[]`（三个编译平面同错的家族：元素写全部丢失、只有 append
  靠"长度变了"写回且甩开 typed 别名）。根因：`_box`（`rawlist_to_pylist`）与
  `_coerce(OBJ→RAWLIST_I)`（`pylist_to_rawlist`）都是拷贝，旧的 `_rawlist_writeback` 只管列表、
  只看长度、替换调用方槽位。现在：只读的被调方字节不变；改副本的被调方调用后把副本**原地**
  写回调用方的对象（7 个运行时函数在 `pyobj_pow` 之前，前缀 516,322 → 540,946 B）；把副本带出
  调用、或第二次够到调用方对象（再改、或改完再读）的被调方编译期拒绝（点名函数、形参、实参）。
  **OWN 实参**（没人够得到：新建它的表达式，或每次赋值都是这种表达式且从不外流的名字；形参
  永不是）不受第二次规则约束。几条拒绝同时成立时按固定顺序取第一条，pybuild/siluc1/silu-conv
  文案一致。**`list[C]` 的写回只收本类实例**（合并 `wave7-inst-elem` 时发现：被调方往
  `list[C]` 的副本里 append 一个 int，写回把 9 当元素字存进去，下一次字段读解引用它——两个
  typed 平面 SIGSEGV；`ys[0] = 7` 则静默存入）：`rawlist_replace_from_pylist` 多带 class id 与
  拒绝文案，其余元素 `TypeError: expected an instance of C`。**顺带修掉的静默错答案**：被调方
  改完副本再经另一形参/模块名/字段读到调用方对象——事件按序重放（循环体走两遍）。
  `min`/`max`/`any` 进只读表（本版尚无平面编译它们，仍是它们自己的拒绝）。Rust 神谕同规则；
  函数摘要在首次使用时才走。测试 `tests/test_wave7_alias_call.py` 355 项。
  **神谕的"动态名字与模块级 typed 容器同名"（后续提交，24 个探针 `/tmp/wave7_alias_rev/sn*.si`）**：
  神谕在函数里对**动态形参或动态局部量**、名字恰是模块级 typed list/dict 的，容器派发（下标读/写、
  `get`、`pop`…）先问模块注册表——`def g(d): print(d["a"])` 配模块级 `d: dict[str, int]`、
  `g({"a": 5})` 打印 `1`（应 `5`）；`def g(xs): xs[0] = 5` 配 `xs: list[int]`、`g(xs)` 丢写；
  函数内 `xs = [5, 6]` 也读成模块列表；只读、动态实参、间接调用全都错。现在 `convert_func` 出口
  对照入口快照：函数体里有名字被**当容器用**（下标读/写/`del`、方法调用的接收者，
  `container_names`）且它是函数的动态名字（`FN_PY`）、又是模块级 typed list/dict——整函数拒绝
  （exit 3）。第一版是"同名即拒"，把语义门禁的钉
  `local_shadows_global_str_list_with_list`（`ws = [1, 2]; return len(ws)`，神谕本来就对）也拒了，
  探针电池 NEW 一格——**收窄到出错的派发形状**。typed 形参/局部量同名不受影响（名字读先问
  `has_fn_slot`，sn6–sn10 正确）。顺带：`alias_emit_t2d` 里"实参就是那个名字 → 跳过写回"的特例
  删掉后，同名的 typed→动态调用（`g(xs)`，被调方 `xs[0] = 5`）靠正常写回就对了。Python 两个平面
  这些形状本来就对（10 个形状进 `MATCH_CPYTHON`）。**根治待做**：每个容器派发先问函数自己的
  动态槽再问模块注册表（2026-12-05 那次只修了名字读），根治后撤掉这条拒绝。
  **仍开着**：①赋值别名 `b = a`（`a: list[int]`）仍是装箱拷贝（`_add_kind_candidate` 不让未注解名字推断成
  typed 容器）、动态 `xs += [9]` 在每个 Silu 平面（含参考解释器）都是重绑定；②ir2c 独立于
  转换器的别名分析，"动态列表 → typed 形参 + append"仍答 `[]`（探针 `b_d2t`）；D→T 的 dict 与
  `list[float]` 形参仍拒绝（`cannot unbox into rawdict_si`）。
  **教训**：⑦拒绝规则放宽前先给每个"必须拒绝"的形状留探针，改完重跑全部探针集（own 判定里
  写反一个条件会让 11 个正确程序被拒、7 个该拒的被接受）；⑧**rebase 两个都碰调用点的分支时，
  冲突解决完先 `py_compile`**——我第一版解决多留了一个右括号，到 flatten 才炸；⑨神谕发射
  `call void` 也要占一个匿名槽（`b.nx()`/`b.silent()`），多一个 `getelementptr` 就要多占一个，
  与 Python 平面对拍槽号才算镜像完整。
- [x] **`list[Class]` 的元素与类记录（2026-12-09，夜间第 7 轮 `wave7-inst-elem`；36 语料 `.ll`
  三平面逐字节不变、前缀不变）**：`list[C]` 的元素以 i64 字（实例指针）传递，类只在按名字的
  记录里、没有任何检查——`xl[0] + 1` 打印堆地址（`5047868593`）、`[t + 1 for t in xl]`、
  `t = xl[0]; t + 1` 同错；`xl[0] += 1` 打印 `0`（写回坏指针）；`xl.append(5)` / `xl = [8]` /
  `t = xl[0]; t = 7` 之后的首个字段读在两个编译平面上 SIGSEGV；`[t.x for t in xl]` 误报
  `AttributeError: 'int' object`；`c == 1.5` 被误拒（"cannot coerce instance:C to f64"）；
  `yl = xl[0:1]; yl[0] < 1`、`t = xl.pop(); t < 1` 比地址；`xl[0] = 9` 可存入。
  根因三处：`_coerce` 的 instance→i64 臂把指针交给每个 int 消费者；记录只是声明不是事实；
  `_unbox` 进类槽只查 tag 不查类（顺带发现：`c: C = pick(D(1)); c.y` 真 ASan 堆越界读）。
  修复：`_word_class` / `_list_class` 按 SSA 名登记种类（纯记账，语料字节不变）；二元/移位/
  位/幂/增强/负号运算符按节点拒绝实例（`_refuse_instance_binop`，CPython 文案、带类名）；
  `_instance_elem_word` 是值进入 `list[C]` 的唯一入口（静态不对编译期 TypeError，动态值运行期
  `TypeError: expected an instance of C`，别的类的实例同样拒绝）；动态列表进入 `list[C]`
  形参/名字/返回值走 `_pylist_instance_words` 逐元素检查；`_box_instance_list` +
  `_rawlist_writeback` 的类分支（进动态世界是实例列表）；`pyobj_unwrap_instance_of`（首次使用
  才发射）让类槽的解箱按 class id 验证；类记录跟随每种绑定形式（重绑、for 目标、元组赋值、
  match 捕获、推导式目标）；`instance == 另一种类` 是常量（`c == 1.5` 为 `False`）。
  连带：`rawlist_new` 收的是**元素大小**不是长度（新守卫 `test_rawlist_new_is_given_an_element_size`，
  第一版传了长度、ASan 当场抓获越界写）；int/str 名字上的属性读改成 CPython 文案
  （`tests/test_ir_invariants.py` 两条钉随之改）；typed list 上不支持的方法对 `list[C]` 报
  `list[C]`；Rust 神谕对每个实例操作数形状 bail（原先 `c + s` 等产出运行段错误的 .ll）。
  新钉板 `tests/test_wave7_inst_elem.py`（361 程序 / 449 项，35 个程序双平面真 ASan）；第 6 轮
  `wave6-inst-ops` 的 8 条 strict xfail 钉与"已知局限"段随之删除。主会话独立复核：i1–i15、
  j1–j10（`/tmp/wave7_inst/`）——地址/段错误全部消失，合法的 `list[C]` 用法（循环、append、
  pop、下标存取、`[x] * n`、`+=`、字段、参数与返回值、推导式）均正确。
  **仍响亮但 CPython 能跑**：`list[C]` 切片、typed list 的 `insert`/`extend`、未注解形参收实例字、
  `yl += xl`、`list[C]` 的循环变量再被 int 循环重绑后参与算术、`(c if cond else c2).x`、
  `match c:` 的未注解主体。**自举注意**：`selfhost/ir2c.si` 是唯一有实例解箱的语料外程序，
  `.ll` 按设计变化（ir2c 语义/ASan 测试通过）。**未修的既有洞**：typed list 过动态边界是
  拷贝（第 7 轮①在修）；None 仍能以空实例进入类声明的槽（同 `x: str = None` 那条）。
- [x] **装箱 `**` 经 double、动态层两个 bool 的 `& | ^` 答 int、动态一元负号在
  INT64_MIN 回绕（2026-12-09，夜间第 7 轮 `wave7-boxed-arith`；36 语料 `.ll` 用户
  函数逐字节不变）**：①`pyobj_pow` 读了两个 tag 却不看，把任意 payload 装成
  double、调 `float_pow_checked`、再 `fptosi`→`sitofp` 往返比较，"看着像整数"就留
  int 盒：`x: object = 3; x ** 37` 答 …7376（应 …363）、`2 ** 63` 饱和成 INT64_MAX、
  `2 ** 64` 答 1.8446744073709552e+19、`1 ** -1` 答 `1`。现在按 tag 分派：两个盒子
  都是 int/bool 且指数非负 → 整数 pow（新运行时函数 `int_pow_checked`，就是 typed
  路径自己的循环——`_emit_int_pow_loop` 由 `_int_pow_loop`（内联进用户函数）与
  `int_pow_checked`（运行时函数）共用：平方求幂、每个乘积过
  `llvm.smul.with.overflow`），结果超出 i64（`2 ** 63`、`(-2) ** 64`，运行期指数
  同理）是 typed 平面的响亮 `OverflowError: integer overflow in mul`；其余（任一侧
  float 盒，或负指数）走带检查的浮点 pow、答 float 盒（int ** 负整数在 CPython 是
  float：`2 ** -1` 为 `0.5`、`1 ** -1` 为 `1.0`），三种失败文案与 typed 一致；
  ②`pyobj_bitand/bitor/bitxor` 把 i64 结果一律 `create_int`：两个 bool 盒现在答
  bool 单例，一侧为 int 时仍是 int（与移位、与两个 bool 的 `+ - * //` 一致）；
  ③`_create_unary_minus` 的 int 臂是 `sub i64 0, v`——改为 typed 臂的检查
  （`llvm.ssub.with.overflow` + 响亮 `OverflowError: integer overflow in sub`）。
  **这个发射器在运行时 mixin 里，还有第二个调用者——opt-in 的动态后端
  `SiluToLLVMConverter`（没有 typed mixin）**：检查必须用运行时自己的块 +
  `_emit_panic` 发射，不能用 `_panic_if`/`_overflow_checked`（第一版用了，
  `tests/test_silu_ir_to_llvm.py` 3 项 AttributeError）。运行时函数：
  `int_pow_checked` 增，`pyobj_pow`、`pyobj_bitand/bitor/bitxor` 改；前缀
  `const_prefix.ll` 513,110 → 516,155 B（tagged 不变 8,881 B）；新函数在 `pyobj_pow`
  之前发射，`pyobj_pow` 仍是前缀的最后一个函数。**无需 Rust 镜像**：神谕对这些形状
  一律 bail。探针：原 3 个探针 pybuild/siluc1 `DIFF=3` → `MATCH=1 RAISE=2`（响亮
  文案与 typed 同）；拆分 16 个 `DIFF=13 LOUD=2 MATCH=1` → `LOUD=10 MATCH=6`；
  扩展 88 个 `DIFF=34 → 0`。新增 `tests/test_wave7_boxed_arith.py`（265 项；在
  1ae186f 上 119 红 / 146 绿，结构断言全红）。`tests/test_wave6_pow_unary.py` 里一元
  负号 phi 入边的钉随之改（int 结果从 `unary_minus_int_ok` 到达 merge）。
  **仍开着**：动态值的负移位数没有检查（`o: object = True; o << -1`：`silu build`
  答 -9223372036854775808、siluc1 答 0，CPython `ValueError: negative shift
  count`）；`o & 1.5` 文案 `TypeError: unsupported operand types for bitand`
  （CPython 带运算符与两个类型名）；`+x`/`~x`/`abs(x)` 与 `**=` 仍是编译期拒绝。
- [x] **实例作算术/排序操作数与一元负号 → 编译期拒绝，绝不用堆地址（2026-12-09，
  夜间第 6 轮 `wave6-inst-ops`；36 语料 `.ll` 逐字节不变、纯拒绝、Rust 神谕无需镜像）**：
  记录类没有运算符重载，CPython 对 `c + 1`/`c < 1`/`-c` 一律 TypeError；两个 typed
  平面原先把实例指针当整数用——`_coerce` 的 `_is_inst(kind) and target == I64` 臂
  （list[Class] 的指针按字存）让 `_typed_binop`/`_typed_compare` 的整数提升与一元负号臂
  静默通过：`c + 1` 打印地址、`c < 1` 比地址、`-c` 取负、`while -c:` 死循环、`c += 1`
  与 `xl[0] += c` 写回坏指针（后者 pybuild 段错误）。修复（`silu/typed_expr.py` +
  `silu/typed_codegen.py` 一元负号臂，+50/−2 行）：`_operand_is_instance`（实例种类，
  或节点上有类记录——`list[C]` 元素、返回类在册的调用）+ `_operand_type_name` 报类名；
  `_typed_binop` 顶部按种类拒，`_typed_compare` 排序臂与一元负号臂按种类或节点拒；文案
  同 CPython，pybuild 与 siluc1 一致。`==`/`!=`/`is`、字段运算（`c.x + 1`、`-c.x`）、
  实例传参不变；纯动态操作数仍走运行期路径。自建 826 程序矩阵：pybuild 静默错答
  423 → 38。新门禁 `tests/test_wave6_inst_ops.py` 568 格（229 程序；修前 289 红）。
  电池 445×6 零发现、parity 35 / panicmsg 7 不变。与 `1ae186f` 合并后，动态路径对实例盒的
  一元负号/`**` 已是运行期 TypeError（盒上没有类名，文案是 `'instance'`）——对应 5 条
  strict xfail 钉已按约定降为普通测试（`RUNTIME_TYPE_ERROR`）。
  **仍开着**（strict xfail 钉，修好即红、同时删钉）：`list[C]` 元素与推导式目标在
  **二元**算子下是 i64 字、`_typed_binop` 只拿到值——`xl[0] + 1`、`[t + 1 for t in xl]`、
  `xl[0] += 1` 仍是地址（要在 `_convert_node` 二元臂、`_conv_aug_assign` 下标臂、
  `_conv_comprehension` 目标处按节点拒）。
  **已知局限**：i64 字上的类是声明不是事实——`list[C]` 里塞 int 或 `t = xl[0]; t = 7`
  之后，排序/一元负号仍按声明的类拒（修前能跑）。
  **顺带发现、未修**：(a) 类记录陈旧 → 两个 typed 平面段错误：`t = xl[0]; t = 7;
  print(t.x)`、`xl = [8]; print(xl[0].x)`、`xl.append(5); print(xl[2].x)`；(b) Rust
  神谕对 `c * xs`、`c + s` 不 bail，产出的 .ll 运行段错误，其余实例算术一律 bail；
  (c) `c == 1.5` 被误拒、`(c, 1) < (c, 2)` 答 True、`[t.x for t in xl]` 运行期
  `AttributeError: 'int' object`、`yl = xl[0:1]; yl[0] < 1` 与 `t = xl.pop(); t < 1`
  比地址、`xl[0] = 9` 可存入 `list[C]`（应编译期拒绝）；解释器把实例类型叫 `SiluInstance`。
- [x] **`**` 的非数值操作数、bool 的 `**` 与 `& | ^`、非数的一元负号（2026-12-09，
  夜间第 6 轮 `wave6-pow-unary`；36 语料 `.ll` 用户函数逐字节不变）**：
  ①`pyobj_pow` 读了两个盒子的 tag 却不看，把任意盒子的 payload 当两个 double 装入：
  `print([1, 2] ** [1, 2])` 答 `4.0`、`print("a" ** 2)` 答 `1.0`（CPython 抛
  `TypeError: unsupported operand type(s) for ** or pow(): 'list' and 'list'`），None
  操作数（空盒）读 tag 字段段错误——新增 `pyobj_pow_check`（`pyobj_pow` 的第一条
  指令，按 unboxer 形状：先判空再读 tag，非 int/float/bool 或空盒进同一个错误块），
  复用 `pyobj_type_name` + `pyobj_panic_fmt` 报 CPython 文案与两个类型名（空盒为
  `NoneType`）；**没有给任何其他运行时函数加入口判空**。检查是独立函数并先于
  `pyobj_pow` 发射：字符串全局量紧跟创建它的函数打印，而 `pyobj_pow` 是 Rust 神谕
  const 前缀的最后一个函数，在它里面新建的全局量会落到快照之外（神谕输出的
  `pyobj_pow` 引用未定义全局量，plain 语料全部失配）；②`bool **` 答 float
  （`True ** 1` 答 `1.0`）：bool 即 int，走整数路径；常量负指数保留 CPython 的浮点
  答案（`True ** -1` 为 `1.0`），运行期负指数与 `2 ** n` 一样响亮报
  `int pow with negative exponent`；③一元负号作用于非数静默答 None（`print(-[1, 2])`），
  None 操作数段错误——`_create_unary_minus`（内联发射，用户码）的错误块改为 panic
  `TypeError: bad operand type for unary -: '<type>'`（判空在读 tag 之前），不再有
  null 入边的 phi；④两个 bool 的 `& | ^` 答 int（`True & True` 答 `1`）——整数路径
  先提升到 i64 所致；现在答 bool，一侧为 int 时仍是 int（`True & 3` 为 `1`），移位不变。
  运行时函数：`pyobj_pow` 改、`pyobj_pow_check` 增；前缀 `const_prefix.ll`
  511,513 → 513,110 B（tagged 不变 8,881 B）。**无需 Rust 镜像**：神谕对 bool `**`、
  非常量一元负号、`& | ^` 本就 bail。探针 168 程序×双平面：`NO-RAISE 27→1`、
  `CRASH 11→0`、`WRONG 48→12`、`MATCH 49→121`，0 回退；两转换器用户码逐字节一致
  145/145。新增 `tests/test_wave6_pow_unary.py`（241 项，含双平面真 ASan 与结构断言；
  结构断言在旧编译器上为红）。**与用户裁决项的关系**：`x = None; x ** 2` 与 `-x`
  这两个"运行期 None 操作数"形状随标签校验一并从段错误变为 TypeError（校验必须先
  判空才能读 tag，把空盒故意放进"合法"分支等于写代码保住一次段错误）；其余运行时
  函数的入口判空仍不动，仍由用户裁决。
  **已随后修掉**（第 6 轮 `wave6-inst-ops` 与第 7 轮 `wave7-boxed-arith`）：装箱 pow 经
  double 计算、动态一元负号在 INT64_MIN 回绕、动态层两个 bool 的 `& | ^` 答 int 盒。
  **仍开着**：`+x`/`~x`/`abs(x)` 与
  静态 str/函数值的 `-` 是编译期拒绝（非 CPython 文案）；位运算/移位遇 float 操作数
  发出非法 IR（`1 & 1.5` 两个转换器都由 clang 拒，应改成转换器编译期拒绝）。
- [x] **`None` 字面量作动态操作数 + 非整数下标键（2026-12-09，夜间第 5 轮
  `wave5-none-literal`；优先级 A 根治，36 语料 `.ll` 用户函数逐字节不变）**：
  ①`None + 1`/`1 + None`/其余二元与 `**`/`-None`/`1 in None`/`for x in None`/`None[0]`
  （读/写/`+=`）原先段错误，`None < 1` 原先静默答 False——现在编译期按 CPython 文案拒绝，
  `pybuild` 与 `siluc1` 文案一致（`_is_none_node` 按 IR 节点判，`None.foo += 1` 的运行期
  `AttributeError` 不变；`None` 作值处处合法）；②键检查：动态 list/tuple/str 的 str/None/
  float 键原先 `xs['ab']` 答 30、`xs[None]` 段错误——新增运行时 `pyobj_subscript_key`
  （int/bool 放行，其余按 CPython 文案 panic；只对键判空，接收者照旧不判），typed str/list
  的 float 键、str 键 typed dict 的 None 字面量键编译期拒绝（Rust 神谕同 commit 镜像：
  `d[None] = 2` 原先存进一个零字节键，现 `bail("None cannot be used as str")`）；③按
  `tests/test_asan_open_reports.py` 自身约定删 `add_none`/`iterate_none` 两条钉（降为普通
  测试，`subscript_none` 仍钉着）。前缀 `const_prefix.ll` 509,519 → 511,513 B；新增
  `tests/test_wave5_none_literal.py` + `tests/test_wave5_subscript_key.py`（293 项，含双平面
  真 ASan）；`docs/python_differences.md` 同步。电池 445×6 零发现、`parity` 35。
  **仍开着**：运行期才出现的 None（用户裁决项）；`list(None)`/`sum(None)`、`[x for x in None]`、
  `a, b = None`、`xs.insert(None, 9)` 仍崩；`xs.pop(None)` 静默弹末元素；`xs[None:2]` 报
  TypeError（CPython 当开区间端点）；`dict(1)` 答 `{}`。
- [x] **C 后端（`selfhost/ir2c.si`）值种类保真、容器/形参动态提升、tuple 边界与
  下标校验（2026-12-09，夜间第 5 轮 `wave5-ir2c-kinds`）**：移除 `expect_ty`/
  `coerce_arg`/`obj_as_*` 中会改写打印结果的静默 `int/bool -> float` 与 `bool <-> int`
  强转（索引与 `range` 独立走 `obj_as_idx`）；扩展多轮发现（`SLOT_OBJ`/`DICT_OBJ`/
  `SLOT_ANN`），未注解 list/dict 写入新元素或值种类时（`[0.0, 0.0]` 写 `int`、`[1]` 写
  `None`、别名、函数内改全局、`append`/`insert`/`+=`/`extend`/`setdefault`）自动提升为
  动态 `PObj*`/`dict:obj`，显式注解槽、bool 字典键与混型字面量进 `list[T]` 响亮拒绝；
  未注解形参推断（`literal_ty`/`common_type` + `discover_rets` 实参发现）保留
  `bool`/`None`/`tuple` 与混型调用点（修 `p(True); p(1)` 失真与 `p(None) in p([1])`
  段错误）；`tuple` 独立编译期类型且 `obj_as_list_*` 仅认 tag 5（不再把
  `q: list[int] = [1]; q = (1, 2)` 重解释为 `[1, 2]`）；序列下标/存储/切片边界统一走
  `seq_idx_te`（消除 `xs = []; xs['ab']`、`t['ab']` 坏 C 与浮点/None 静默截断）；顺修
  `[1, 2] == [1.0, 2.0]`、`-True/+True`、`xs += xs` 死循环、`eval_once(none)` 与
  `list:str/float` 的 `.count/.index`。122 例矩阵 `WRONG 55→0`、`BADCODE 2→0`、
  `CRASH 1→0`；探针电池 `ir2c` 删 4 条转 MATCH 的基线（445×6 零发现）；新增
  `tests/test_wave5_ir2c_kinds.py` 110 项（含真 ASan），全套 ir2c 相关 pytest 1,649 通过。
- [x] **wasm 后端种类规则与 `for` 循环目标修复（2026-12-09，夜间第 5 轮
  `wave5-wasm-kinds`，`tools/wasm_gates.sh` 8/8 全绿）**：①全部 `for` 臂对未注解
  局部量按元素种类重定型（修 `list[int]` / int 键 dict 循环打印残留 `[]`），可能
  零次执行的 `for`/`while` 与无通配 `match` 落空纳入 LIVE（同步修 `emit_rest_variants`
  冻结集合、`ktag_store` 局部下标与 `walk_dirty` 无值注解段错误），显式注解槽被不同
  元素种类 `for` 复用或模块变量跨种类 `ann_assign` 改为编译期响亮拒绝（exit 3）；
  ②`list[float]` 与 float 值 dict 字面量/赋值/`append` 不再静默强转 `int`/`bool`
  为 `2.0`（改运行期 trap，保留注解 `float` 槽接受 `int` 既定设计），`same_slot`
  精确匹配，修 `ann_type` 映射 `list[bool] -> lb`、非 list `.append` 与 int dict `.get`
  的 bool 默认值。扫描 `wasm_progs.txt` WRONG `7→1`（仅既定浮点槽）、`wasm_progs2.txt`
  WRONG `5→0`、大审计集再清 11 例。新增 `wasm/examples/for_reuse_kinds.si` 及
  `wasm/test_backend.mjs` 10 `REFUSE_PROBES` + 13 `LOUD_TRAP_PROBES`。
- [x] **双实现推导式作用域收口 + Json 字面量单次求值/惰性 tagged 运行时 +
  Rust 神谕 B1–B10 IR 合法性加固（2026-12-09，夜间第 5 轮双实现同提交，
  36/36 语料 `.ll` 三转换器逐字节一致，探针电池基线 -3 条、`parity 37→35`）**：
  ①**双侧推导式目标退役**（`typed_codegen.py` + `silu-conv.rs`）：退出推导式后
  退役仅属推导式的目标名，后续读报 `NameError`/`unknown name`，后续真实绑定
  复用原槽不生重名全局（退役模块槽首次标量注解经 `_conv_assign` 装箱）；
  ②**Json 容器字面量单次求值 + 惰性 tagged 运行时**（`typed_codegen.py` +
  `typed_call.py`）：新增 `_eval_to_kind`/`_build_json_container` 替换 12 处
  双求值点，`_coerce(..., JSON)` 与 `_build_json_container` 入口补
  `_ensure_tagged_runtime()` 消除 `AttributeError`；
  ③**Rust 神谕 B1–B10 与 1,663 程序组合矩阵**（`silu-conv.rs`，矩阵
  `INVALID 44→0`、`CRASH 16→0`、`ok 374→415`）：逐字节镜像动态 `for` 标量升箱
  与 `pyobj` 增强赋值（`list/concat_repeat_extend/rust` 升 `MATCH`）、局部
  `emit_slice_view`/局部 `dict[int,int]`、单次求值 `str.join`（消两条 `join`
  parity 分歧）、按作用域 `enumerate`、同种类再注解、容器别名装箱及合法类模式
  局部捕获；对非法类模式/守卫、裸切片键、异类字典/Json 存值、变种类再注解、
  类型化循环目标碰撞、动态序列静态非 int 键与矩阵崩溃形状一律响亮 exit 3。
  新增 `tests/test_wave5_comp_scope.py`（130 项含真 ASan）与
  `tests/test_rust_oracle_ir_validity.py`（92 项含全电池 445 探针零豁免
  `llvmlite.binding` verify 守卫）；`probe_battery_baseline.json` 删 3 条陈旧
  基线并更新 `typed_list_index_miss_panics` 注记。
- [x] **类型化槽位绑定、容器/实例解箱与模块级跨种类再注解加固（2026-12-09，
  夜间第 5 轮 `wave5-typed-slots`；优先级 A 根治，36 语料用户函数 0 字节变化，
  `const_prefix.ll` `506,376 -> 509,519 B`）**：①`pylist_to_rawlist` /
  `pylist_to_rawlist_f64` / `pylist_to_rawlist_str` 镜像 `_emit_unbox_int` 先判空
  与外层 `tag == 4`（`TypeError: expected a list`）再验元素标签（`rawlist_f64`
  对 int/bool 拓宽）；懒发射 `pyobj_unwrap_instance` 保留 `None` 空指针透传、
  非空盒验 `tag == 6`（`TypeError: expected an instance`）；②`_coerce`/`_unbox`
  统一抛 `TypeError`，新增 `_literal_shape`/`_refuse_known_kind`/`_is_instance_word`/
  `_refuse_int_word`（及 `typed_call.py` 3 处实参转换）在编译期拒不兼容字面量与
  非实例字 `i64`；③`_bind_loop_var` 编译期拒动态 `obj` 循环元素入裸容器槽；
  ④`_declare_var` 编译期拒模块级跨种类再注解（同种类、实例类细化与函数级不变），
  并守卫模块级 `ch = s[i]` 快路。新增 184 项 `tests/test_wave5_typed_slots.py`
  （含双平面真 ASan），`ll` 36/36×2、电池 445×6 零发现、核心 13 套件 1,301 通过。
- [x] **成员检测顺序/跨类型 `in`、计数惯用法守卫与下标赋值顺序（2026-12-09，
  夜间第 4 轮；优先级 A 根治，双实现同提交，36/36 语料 `.ll` 三转换器逐字节
  一致）**：①`_typed_contains` 与 Rust `emit_membership` 改为先元素后容器
  （保留 `dict[str, ...]` 切片键零拷贝视图），跨类型 `in` 对 `F64 -> int` 域
  先验有限 + `[-2^63, 2^63)` + `sitofp(fptosi(x)) == x`、`OBJ` 先判空再查标签、
  不匹配静态种类直出 `const i1 0`、`RAWSTR` 容器保持 CPython `TypeError`；
  ②计数惯用法融合（`_is_counting_idiom`/`_pure_assign_operand` 及 Rust 镜像）
  限定 `I64`/`F64` 算术运算、无 kwargs、裸名目标与纯操作数（`wordcount.si` /
  `knucleotide.si` 0 字节变化）；③`_conv_subscript_assign` 与 Rust
  `conv_subscript_assign` 全臂改为 `val -> obj -> idx`，`list[str]`/`dict[str,str]`
  在求键前急拷 `RAWSTR` 防中途修改致 UAF。新增 208 项 `tests/test_wave4_eval_order.py`
  （含真 ASan 与 `siluc1`/`silu-conv` 逐字节对拍），探针电池 445×6 零新分歧。
- [x] **链式赋值（`multi_assign`）单次求值、容器/实例别名与右值先于目标顺序
  （2026-12-09，夜间第 4 轮；优先级 A 根治，36/36 语料 `.ll` 逐字节不变）**：
  ①`silu/typed_codegen.py` 重写 `multi_assign` 处理，先将共享右值单次求值到
  入口块临时槽（`"multi_rhs N"`），再按从左到右赋给各目标并原位保留
  `_bind_checks` 插入的 `mark_bound`；可变容器/记录实例（含 `list[Inst]`
  `i64` 元素）正确别名，rawstr/字符池按值语义拷贝并在全部目标绑定后释放
  临时槽且置空（循环零泄漏、真 ASan 零报告），纯 `funcref`/`None` 字面量直通，
  顺手清理重复的 `if op in ("import", "from_import"):` 死代码；②同步修复
  `silu/ir_interpreter.py::_execute_multi_assign` 并更新
  `tests/test_ir_interpreter.py::test_multiple_assignment_with_list`；新增
  69 项 `tests/test_multi_assign.py`（含真 ASan 与零循环内 `alloca` 校验）。
- [x] **动态后端（`silu/silu_ir_to_llvm.py`）全量入口块 `alloca` 提升与两处
  坏 IR 根治（2026-12-09，夜间第 4 轮；优先级 A，36/36 语料 `.ll` 逐字节
  不变）**：①新增 `SiluToLLVMConverter._entry_alloca`，将全部 7 处循环内/
  分支内 `alloca`（list/range 循环、赋值、`and`/`or`、`tuple_assign`）提升到
  入口块，消除 `-O0` 栈溢出与 `-O2` `if`/`else` 支配错误，并把
  `silu/silu_ir_to_llvm.py` 纳入 `tests/test_ir_invariants.py::ENTRY_BLOCK_SITES`
  AST 门禁；②`if_expr` PHI 前驱改记分支求值后的 `current_builder.block`；
  ③`_generate_function_body` 入口重置 `self.variables = {}`，不再继承 `main`
  栈槽。`tests/test_silu_ir_to_llvm.py` 新增 4 项 `-O0`/`-O2` 实跑对拍 CPython
  回归（含 30 万次循环零非入口 `alloca` 断言）。
- [x] **转换器 7 处求值顺序/溢出/目标碰撞根治（2026-12-09，夜间第 4 轮；
  优先级 A 根治，36/36 语料 `.ll` 逐字节不变）**：①`_typed_shift` 常量
  `<<`（1..63）补 `ashr(shl(l, r), r) == l` 溢出检查并去掉运行期误放行
  `1 << 63` 的 `is_min` 分支（保留 `(-1) << 63`）；②类型化列表重复
  `[f()] * count` 改为先按源序单次求值全部元素再求 `count`，并补全
  `list[str]`/`list[Json]`/`list[Inst]` 重复与 rawstr 临时释放；③动态属性
  赋值改为先右值后接收者，`attribute_aug_assign` 对非裸名接收者或含调用右值
  经 `_emit_field_read_tv`/`_emit_field_write_tv` 保证接收者只求值一次；
  ④`_rawstr_key_view_node` 切片键快路限定为裸 `RAWSTR` 名字；⑤静态/动态
  函数与类构造器 kwargs 按调用点源序求值；⑥`for` 循环目标碰撞统一按
  `_walk_assign_kinds` 登记 `tuple_unpack`、已有 `OBJ` 槽装箱存储、不兼容
  类型化槽编译期报 `TypeError`（同步消除模块级推导式后同名 `for` 的
  `pybuild` 崩溃 / `siluc1` 段错误）。新增 37 项 `tests/test_wave4_groupA.py`
  （含真 ASan 零报告），`ll conv vs rustconv`/`pyll` 保持 **36/36**。
- [x] **`(-1.0) ** 0.5` 负底数守卫 + 类型化字典字面量/`setdefault` 键先于值
  求值顺序（2026-12-09，夜间第 4 轮；优先级 A 根治，双实现同提交）**：
  ①`silu/typed_expr.py`（`_typed_pow`）对 `** 0.5` 的 `llvm.sqrt.f64` 快路在
  `checks` 开启时加 `fcmp olt double lf, 0.0` 分支，负底数改走
  `float_pow_checked`（有限负数报 `ValueError`，`(-inf) ** 0.5` 返回 `+inf`，
  `SILU_CHECKS=0` 保持直发 `llvm.sqrt.f64`），`reference/rust/src/bin/silu-conv.rs`
  逐字节镜像（`nbody.si`/`spectral.si` 三转换器逐字节一致）；②`typed_call.py`
  （`setdefault`）与 `typed_codegen.py`（3 处类型化字典字面量循环）及
  `silu-conv.rs` 统一为键先于值求值（`dict_ops.si`/`dict_local.si`/
  `dict_str.si` 及全部 36 语料保持 **36/36 逐字节一致**）。新增 43 项
  `tests/test_wave4_dual_small.py`（含真 ASan 验证）。
- [x] **表示独立性门禁加固（2026-12-09，夜间第 4 轮；优先级 C）**：
  `tests/test_repr_equivalence.py` 的 `_run_siluc1` 改由
  `tools/selfhost_build.py::ensure_siluc()` 保障 `siluc1` 新鲜度（清掉
  仓库内最后一处 `if os.path.exists(SILUC1):` 静默跳过/跑旧二进制盲点），
  并将 `PAIRS` 从 7 组扩充到 15 组（覆盖 `list[float]`/`list[str]`、
  `dict[int, int]`/`dict[str, float]` 及 `for pair in d.items():`、容器与
  `NaN` 真值、多类型 `isinstance` 元组、混合 `if_expr` 与 `INT64` 边界、
  `str *=` 与字符池 CoW、`for`/推导式元组解包、条件绑定与 `match` 守卫），
  15 组全部在 `pybuild` 与新鲜 `siluc1` 上对拍真 CPython 通过。
- [x] **字典循环守卫、`for pair in d.items():` 二元组与 `for`/推导式元组解包
  长度校验（2026-12-08，夜间第 3 轮续；优先级 A 根治，双实现同提交）**：
  ①字典循环头对定义了自有 `keys`/`values`/`items` 方法的用户类绕过字典快路
  （修 `c.keys()` 段错误）、拒 kwargs 与多参（`d.keys(123)`）、编译期拒非字典
  静态种类、动态接收者入口补 `pyobj_require_tag`、直接 `for k in mk():` 裸字典
  不再二次求值；②`for pair in d.items():` 构造 tag-9 二元组（不再丢值），
  字典/`range`/`rawlist`/`rawstr` 错位元组解包在循环体内响亮 panic（空迭代保持
  no-op）；③通用 `for` 与推导式元组解包在下标前补 `pyobj_len_raw != len(targets)`
  → `"ValueError: unpacking mismatch"`，并同步镜像到 Rust 神谕
  （`conv_dyn_for`/`eval_list_comp`），`selfhost/comp_unpack.si` 与全部 36 语料
  保持 **36/36 逐字节一致**。新增 110 项 `tests/test_wave3_loops.py`（含真 ASan
  零报告），探针电池 445×6 零发现。
- [x] **转换器 5 处高危静默错答与崩溃根治（2026-12-08，夜间第 3 轮续；优先级 A
  根治，36/36 语料 `.ll` 逐字节不变）**：①`_convert_obj_number` 对 boxed `int()`
  按 `tag == 1` 分支（消除 `int(id_dyn(INT64_MAX))` 误报 OverflowError）；
  ②`_to_i1_cond` 补 `F64` `fcmp une`（typed `NaN` 为真）、先判空再读长度的
  `RAWLIST`/`RAWDICT`、`_is_inst != null` 及 `BUF`/`RAWCHAR_VIEW`/`func:`（消除
  `if xs:`/`if d:`/`if p:` 在 `siluc` 上段错误）；③`_emit_isinstance` 修正多类型
  元组静态判真并拒绝非名字/未知类型名（Rust 神谕 `eval_isinstance` 同拒）；
  ④`if_expr` 混合类型改走 `OBJ` 不再强转 `F64`；⑤`RAWSTR` 增强赋值按 `bin_op`
  分派（`s *= n` 经 `_store_rawstr` 正确释放，`s -= "b"` 报 `TypeError`）。
  `tests/test_ir_invariants.py` +1 条 typed `fcmp une` 不变量；
  `tests/test_wave3_typed.py` 52 项（含 `s *= n` 真 ASan）；`ll conv vs
  rustconv`/`pyll` 保持 **36/36**，探针电池 0 findings。
- [x] **运行时前缀：`unbox_*` 校验 PyObject 标签 + `pyobj_iter_keys` 非可迭代
  panic + boxed `NaN` 真值 + `list(d.items())` 元组（2026-12-08，夜间第 3 轮续；
  优先级 A 根治，`const_prefix.ll` 505,580 → 506,376 B）**：`unbox_int`/
  `unbox_float`/`unbox_bool`（重写为无闭包的 `_emit_unbox_*`）在解引用载荷前先校验
  `tag`（`int` 收 0/3，`float` 收 1/0/3，`bool` 只收 3，其余 `TypeError`）——
  原先对任意非空盒子直接读前 8 字节（`ys[pick("ab")]` 答 300、`x: int =
  pick(1.5)` 打印 IEEE 位模式）；`pyobj_iter_keys` 对非可迭代对象 panic
  `TypeError: object is not iterable`（保留 `iterate_none` 严格 xfail 边界）；
  `pyobj_truthy` 改 `fcmp une`；`dict_items_rt` 改发 tag-9 元组。
  `tests/test_ir_invariants.py` +3 条运行时 IR 不变量；
  `tests/test_wave3_runtime.py` 36 项；`gates --no-pytest` + 486 passed /
  3 xfailed。
- [x] **`typed_expr` / `typed_call` / `typed_match` 8 类静默错答与崩溃根治
  （2026-12-08，夜间第 3 轮续；优先级 A 根治，36/36 语料 `.ll` 逐字节不变）**：
  ①`_rawstr_at_eq_fusion` 经 `_is_pure_index_expr` 守卫不纯下标（`s[idx()] == "a"`
  与比较链只求值 `idx()` 一次）；②浮点位/移位运算（`1.0 | 2`、`1.0 << 2`）编译期
  `TypeError`；③`int()`/`float()` 对容器与实例编译期 `TypeError`（原静默返回
  `0`/`0.0`）；④`list[float]`/`list[Json].pop()` 补 `bitcast`/`inttoptr`；
  ⑤动态 `__getitem__` 撤掉错误的 `dict_get_or` 映射，改为带标签守卫的
  `pyobj_subscript`（缺键抛 `KeyError`）；⑥动态 ABI `RAWLIST_*` 形参严格校验
  `arg_tv[0] == expected`（消除位模式误读与段错误）；⑦`bool`/`all`/`sorted`/
  `zip` 无自举 shim 时清晰报 `NotImplementedError`，并消除复合实例接收者
  （`make().get()`）与 `",".join(mk())` 二次求值；⑧`match_singleton` `True`/
  `False` 改按布尔身份比较（不再匹配 `1`/`0`）。新增 110 项
  `tests/test_typed_soundness.py`（1,460 passed）；`ll conv vs rustconv`/`pyll`
  保持 **36/36**，探针电池 0 findings。
- [x] **参考解释器（`silu interpret`）5 处 CPython 偏差根治（2026-12-08，夜间第
  3 轮续；优先级 A 参考平面一致）**：①`SiluInterpreter.visit_Assert` 仅在条件为
  假时求值断言消息（保持 `BaseASTProcessor` 完整发射 IR）；②推导式元组解包
  `_bind_pattern` 从 `zip` 改为精确长度校验（多/少值抛 `ValueError`，非可迭代抛
  `TypeError`）；③`Environment._isinstance` 移除静默吞掉 `TypeError` 返回 False
  的兜底（保留 `SiluClass` 与元组短路）；④枚举迁至独立 `SiluEnum` 类，移除
  2025 年遗留的裸字典键 `.attr` 查找（曾遮蔽 `d.get`）与死代码 `._fields` 兜底。
  新增 46 项 `tests/test_interpreter_soundness.py` 对拍真 CPython；
  `gates --no-pytest` + 591 passed / 1 skipped 全绿。
- [x] **定值分析 6 处边界 + 4 处语句遍历器一致性 + 4 条 AST 不变量守卫
  （2026-12-08，夜间第 3 轮续；优先级 A 结构性根因）**：补齐 `4af99fe` 经实测
  审计发现的 6 处定值分析漏洞与 4 处语句遍历器漂移（Python 转换器、自举孪生、
  Rust 神谕三侧同步）：①`aug_assign` 名字目标的右值现经 `_note_reads`；
  ②可变非空字面量容器（`list`/`dict`）发生 `.clear()`/`.pop()`/`del`/逃逸调用
  或别名时不计入必然执行循环；③含 `break`/`continue` 的 `for` 不向外传播循环体
  绑定；④`match` 模式读点（`case c.v:`）经 `_note_pattern_reads` 检查；
  ⑤统一 `self._check_name_read` 接入 `_conv_assign` 的 `ch = s[i]`、`s = s + rhs`
  快路与 `typed_call.py` 的 `_funcref_var`/`_call_obj_var`；⑥`_read_nodes`
  补齐 `dict_comp`/`set_comp` 目标遮蔽；⑦`_locals_of`、`_collect_rebound_names`、
  `rebound_names`、`find_returns` 补齐 `tuple_assign`/`multi_assign`/`match`，
  Rust 神谕 `match` 通配回落遇守卫/非通配模式响亮 bail。**防线**：
  `tests/test_ir_invariants.py` 新增 4 条源码级 AST 不变量锁定三推导式标签、
  全部绑定遍历器、返回遍历器与直接 `_load_var` 读点守卫；新增 38 项
  `tests/test_bind_edges.py`；`ll conv vs rustconv`/`pyll` 保持 **36/36**。
- [x] **Rust 神谕修复 `rty == "none"` 非法 `ret i64` 坏 `.ll` + 返回类型/装箱
  ABI 统一（2026-12-08，夜间第 3 轮续；硬约束 3 根治）**：未注解（与
  `-> object`）函数返回模块或局部 `int` 变量（探针 `m04`/`m07`/`m18`）时，
  `conv_stmt` `"return"` 臂在 `rty == "none"` 下漏过装箱臂、落进兜底 `else`
  在 `{i32, i8*}*` 函数里发出 `ret i64`（clang / llvmlite 拒绝）。根治
  （`reference/rust/src/bin/silu-conv.rs`）：①`"return"` 臂把 `rty == "none"`
  并入装箱与延迟清理路径（连修 `rty == "none"` 含局部 `str` 返回 `Typed::Pyo`
  的 double-free），并将 `ret i64` 严格门控到 `rty == "int"`（其余响亮
  `bail`）；②`sig_of` 与 `convert_func` 统一到 `resolve_fn_rty` / `rty_to_ll` /
  `emit_default_ret` + `ANNOTATED_RETS`，消除 `bool`/`strbuf`/`Json`/实例
  调用-被调 ABI 错位、`match` 尾块 `ret i64 0` 以及 `def main():` 返回 None
  误发 `call i64`；③`to_pyobj_expr` 补齐已装箱值、raw dict、记录实例处理及
  不可装箱 `Json` 响亮拒绝（原落入 `rawstr_to_pystr` 段错误）；④对齐
  `infer_ret_of`/`infer_ret` 与顶层 `and`/`or`。**证据**：`ll conv vs
  rustconv` 保持 **36/36 逐字节一致**；43 例返回矩阵 42/42 经 llvmlite +
  clang + 运行对拍通过（38/42 与 `siluc1` 逐字节一致，含 `/tmp/ub/mods` 全部
  7 个被接受探针），1 例不可装箱 `Json` 响亮 bail；新增 33 项
  `tests/test_rust_return_types.py` 与 6 枚电池探针；6 平面电池（445×6）
  0 findings 且**净收紧 4 条基线**（3 条 rust `REJECT` → `MATCH` 逐字节一致，
  消除 `misc/global_read_from_function/parity`，parity 分歧 38 → 37，一致
  64 → 74）；`gates --no-pytest` + 458 项受影响 pytest 全绿。
- [x] **wasm 后端晚绑定模块变量全局标志 `$def.<name>` + 3 处相关守卫
  （2026-12-08，夜间第 3 轮续；优先级 B 根治）**：wasm 第二次审计仅余的 3 条
  真实 `NO-RAISE`（`p750`/`p760`/`p761`：函数在模块赋值前读模块全局退出 0）
  根因是 `DF` 标志仅为 `$silu_main` 局部。现为每个模块全局声明伴生 Wasm 全局
  `(global $def.<name> (mut i64) (i64.const 0))`，`df_set`/`df_check` 对非
  遮蔽模块全局读写 `$def.<name>`（`is_module_global` 排除形参与局部量）；
  同步把 `bound_add` 移到右值/可迭代对象求值之后（`z = z + 1`、`for x in x:`
  trap），并在 `is_str_window` 与列表 `aug_assign` 读目标前补 `BOUND` +
  `df_check`。**证据**：`/tmp/wasm_audit2c/` 全量 1,498 探针 `NO-RAISE`
  10 → **7**（`p750`/`p760`/`p761` 全转 `LOUD`，零回归，余 7 仅为 6 个记录类
  与 2000 层递归）；新增 `wasm/examples/late_globals.si` 与 13 条
  `TRAP_PROBES`，`tools/wasm_gates.sh`（54/54 wat2wasm、29+13 backend、
  31/31 compile）+ `gates --no-pytest` + 486 pytest 全绿。
- [x] **C 后端（ir2c）静态布尔保留操作数求值 + `aug_assign` 顺序 + `match_as`
  捕获与守卫（2026-12-08，夜间第 3 轮续；优先级 B 根治）**：
  ①五处静态确定布尔结果的发射臂（`none_compare`、`is`/`is not`、`equals_te`、
  `membership_te`、`isinstance_text`）曾直接返回常量 `"0"`/`"1"` 并丢弃操作数
  `TE.text`，跳过未绑定标志检查（`x is None`、`x == "a"`、`x in ["a"]`、
  `isinstance(x, int)`、晚绑定 `g is None` 全部静默答错）及操作数副作用
  （`f() is None` 等）→ 统一经 `eval_const_bool`（不碰 `seq_parts`，可重入）
  按左到右 `(void)` 求值后再返回常量；连带修 `box_te`/`empty_both_text`/
  `none_equals_te`/`isinstance(x, ())` 边界，以及 `gen_aug_assign` 在 `cur` 带
  检查时先于右值求值（`x += f()` 在 `f()` 前抛 UnboundLocalError）。
  ②`gen_match`、`flow_stmt`、`collect_assigned_names`、`definitely_returns`
  补齐 `match_as` 捕获名与 `if` 守卫（唯一 `ms`/`md` 临时量防嵌套冲突；按
  CPython 顺序在守卫前绑定捕获并在守卫失败时保留绑定；带子模式的 `match_as`
  响亮拒绝）。**证据**：ir2c 在 93 个未绑定探针上达成 **0 静默错答案**
  （函数级 61/68 MATCH，余 7 全响亮拒绝；模块级 21/25 MATCH；`a40_is_none`/
  `a37`/`a38` 全转 MATCH）；探针电池收紧 1 条基线
  （`pin/interp/match_binds_its_captures_before_the_guard/ir2c` → MATCH，
  基线 516 → 515）；`tests/test_ir2c_semantics.py` +15 项，`gates --no-pytest`
  + 592 passed / 2 skipped。
- [x] **`silu/ir_to_source.py` 补齐全部活动 IR 标签 + 未知标签响亮拒绝
  （2026-12-08，夜间第 3 轮续；优先级 C 整洁与防线）**：此前 `del xs[i]`
  （`"delete"`）、`"assert"`、`"c_extern"`、`"funcref"`、位运算与 `is`/`in`
  落入通用二元渲染产出无缩进非法语法或破坏优先级；连带修 `@export`、推导式
  元组目标、`multi_assign` 非名字目标、相对导入、一般注解、单元素解包尾逗号、
  提升后空块补 `pass`、裸表达式缩进、表达式加括号与 `match_*` 模式，并将未知
  标签静默兜底改为 `raise ValueError("ir_to_source: unsupported IR tag: ...")`。
  仓库内 46 个 `selfhost/*.si` + `benchmarks/*.si` 文件 **45/46 首轮 round-trip
  逐字节一致**（`nested_scope.si` 第二轮不动点）；`tests/test_ir_to_source.py`
  +11 回归测试，更新 `test_ir_utils_integration.py` 两处旧合成假标签；
  `tools/gates.sh --no-pytest` + 300 项相关 pytest + 241 项 `test_asan_runtime`
  全绿。
- [x] **C 后端（ir2c）函数读晚绑定模块变量 → NameError（2026-12-08，夜间第 3 轮
  续；优先级 B 根治，关闭上一轮线索 ①）**：`def f(): return z` / `print(f())` /
  `z = 5`——typed 平面（4af99fe）已抛 NameError、Rust 神谕按名拒绝，ir2c 仍读
  文件作用域静态变量初值 0。根治（`selfhost/ir2c.si`）：`begin_module_flow`
  通过 `names_functions_read` + `calls_a_function` 计算 `MOD_LATE`（原地
  `MOD_LATE.clear()`/`append`，防在函数内赋值成局部量），声明文件作用域
  `v___set_<name> = 0`，`flag_set` 在模块层对 `MOD_LATE` 置 1；函数内 name 臂
  在 `self.cur_fn != "<module>" and names_has(MOD_LATE, nm) and not
  self.var_declared(nm) and not self.in_fn_assigned(nm)` 时查标志抛
  `silu_name_error`（用 `var_declared` 而非 `loc_names`——参数不在 `loc_names`
  里，审查阶段即抓出同名形参误检漏洞）。顺带把 `attribute` 臂的命名实例基座从
  裸 `v_<base>->field` 改为走 `self.expr(node.arr[1])`，让晚绑定模块实例与条件
  绑定局部实例（`a09_instance`）都走标志检查而非空指针解引用。**证据**：模块级
  25 探针 ir2c 13 → 21 MATCH，**0 静默错答案**（余 4 = Silu 的 def/class 静态
  提升 + 两条响亮编译拒）；函数级 68 探针 58 MATCH（`a09_instance` 转 MATCH，
  余 9 响亮拒绝 + 1 既有 `a40_is_none`）；`tests/test_semantics_vs_cpython.py`
  删除 `MUST_PANIC_TYPED`，两条钉并入 `MUST_PANIC` 进 6 平面电池（439×6 零发现，
  panicmsg 57/64，基线 +3 条均为 rust 拒绝 / interpret 响亮）；
  `tests/test_ir2c_semantics.py` +3 用例（含同名形参遮蔽晚绑定模块变量，57 通过）
  与 `test_asan_ir2c.py`、`test_selfhost_m4.py`（含 `ir2c.si` round-trip）全绿。
  **教训**：(a) 清空模块级列表用 `.clear()` 而非 `del xs[i]`——`ir_to_source`
  未处理 `delete` 语句，会破坏 `test_round_trip_ir_fixed_point`；(b) 在 ir2c
  里判"名字是否是当前函数的局部/形参"必须用 `var_declared(nm)`（`loc_names`
  不含形参）。
- [x] **读取"可能未赋值"的局部变量 / 模块变量——typed 平面整类静默错误
  （2026-12-08，夜间第 3 轮；优先级 A 结构性根因，12-04 记的"最高优先"项）**：
  `def f(n): if n: x = 1 / return x`——解释器与 CPython 抛 UnboundLocalError，
  而 siluc / pybuild / siluc1 / rust 读槽里的残留值（int 打印 `8661696536`，
  str 段错误）；模块层同理（`for i in range(0): pass / print(i)`），以及函数读
  模块在它被调用之后才绑定的变量（`def f(): return z` / `print(f())` / `z = 5`
  打 0，应 NameError——即上一轮交接的线索①）。**先量再做**：定值分析（严格）
  在 36 个语料文件上命中 0 个函数（`for i in range(3)` 这类常量范围视为必然
  执行），所以运行期检查不改变任何定值完整的程序。**根治**（Python 转换器 +
  自举孪生，同一份源码）：`_bind_checks` 在 IR 语句树上做定值分析——可能没执行
  的分支、可能跑零次的循环、不必匹配的 match case；读点名字节点加第三元素
  `may-be-unbound`，每条"在这条路径上绑定了该名字"的语句后插 `mark_bound`
  语句（循环目标、match 捕获在体首插）；每个这样的名字一个入口块 i1 标志
  `%"unbound x"`（1 = 未绑定），绑定语句清零，读点先 `_panic_if(load flag,
  "UnboundLocalError: cannot access local variable 'x' …")`。模块层：标志是
  全局；`_late_module_names` = 某个函数读到的、且在模块第一条"调用函数"的
  语句之前不保证已绑定的模块变量，函数里读这些名字时检查。**Rust 神谕**
  （硬约束 4）：移植同一套分析，遇到就按名拒绝（它没有标志的降级，此前同样
  读槽）。**证据**：93 个形状（函数级 68 + 模块级 25）pybuild 与 siluc 都与
  CPython 同退出码、同错误类、同文案；余下差异只有 CPython 的 "Did you mean"
  提示、Silu 对 def/class 的静态提升（先调用后定义能跑，CPython NameError，
  语言差异）、模块层 `x += 1` 先于绑定的编译期拒绝。**语料 .ll**：36/36
  逐字节不变；基准/示例 51/53（另两个 = wasm 的 empty_containers / globals，
  确有晚绑定名字，现在带检查，输出不变）。转换器自身只有 2 个函数带保守
  命中（`_conv_comprehension` 的 src_obj/total、`_call_named` 的 fmt：运行时
  都已绑定，检查通过）。钉：`tests/test_semantics_vs_cpython.py` 13 条
  （MUST_PANIC 8 条 + MATCH_INTERPRETER 3 条进电池，`MUST_PANIC_TYPED` 2 条），
  `tests/test_ir_invariants.py` 4 条；电池 437×6 零发现，基线 +19 条
  （rust 按名拒绝、interpret 的 Runtime Error、ir2c 两条既有缺口）。
  **仍开着**：ir2c 的"函数读晚绑定模块变量"仍答 0（它自己的定值分析只覆盖
  函数局部量与模块层读）——那两条钉先留在 `MUST_PANIC_TYPED`，ir2c 补上后
  并入 `MUST_PANIC`。**实现教训**：(a) 自举子集没有带 `__init__` 的记录类
  ——分析上下文用元组；(b) 不能用 `type(x) is int`、不能有默认参数（flatten
  拒绝）、不能有嵌套 def；(c) Rust 的 `Val::head()` 只对 List 有效，对
  `Val::Str` 元素要用 `str_of()`；(d) IR 的绑定形式要认全：`assign`/
  `ann_assign`（有值才绑定，`x: int` 不绑定）、`tuple_assign`、
  `tuple_unpack`（for 目标）、`multi_assign`、`aug_assign`、for 目标、
  `match_as` 捕获——漏一个就是一整类假警报（转换器自己先撞上）；
  (e) 读点不止 `_convert_node` 的 name 臂：方法接收者、aug 目标、函数值
  局部量的调用（`_call_obj_var`、`_funcref_var`）都直接取槽，各补一处；
  (f) 标志必须在"这条路径上绑定"的每条语句后清，而不只在"所有路径都绑定"
  的语句后——否则循环跑了以后的读会假警报；(g) **两处假警报都是全量 pytest
  抓到的**：match 的捕获在守卫求值**之前**绑定（守卫里的读要按"捕获已绑定"
  算，而清标志语句在 case 体首、守卫之后），推导式目标在推导式内部遮蔽同名的
  外层局部量（`[x for x in range(3)]` 里的 `x` 不是外层 `x`）——第一处的症状
  是 **pytest 整个进程无输出地消失**（rc=1、没有汇总行）：测试用进程内 MCJIT
  跑编译结果，程序的 `exit(1)` 就是 pytest 的退出码，完整门禁两次死在同一位置
  才定位到；按文件逐个跑全量（`/tmp/ub/per_file.sh`）能把它圈出来，以后
  遇到"进度条停在某个百分比、没有汇总行"先想到这一种；(h) 分析里名字集合的
  成员判断别用列表扫描：每条语句后"哪些被监视的名字刚被绑定"的扫描是
  监视名 × 已绑定名（2000 个模块级赋值的程序编译 50 秒，`test_utf8_lexer_
  perf` 抓到）——只在第二遍（被监视的只是少数被标记的名字）且长度变了才算；
  分支汇合求交用 dict（300 个 if + 1500 个名字：4.9 秒 → 0.9 秒）。
- [x] **typed 平面误编译：形参再注解成另一类型 → 自举平面段错误（2026-12-07，核对交接
  线索时探针复现；优先级 B 根治）**：`def f(r): r: str = r + "b"; return r` /
  `print(f("a"))`——`_conv_assign` 的 `s = s + rhs` 窄窗原地追加臂只看**新注解**的
  种类（RAWSTR），按 str 读旧槽：pyobj 盒子传给 `rawstr_append`、结果存回 pyobj 槽、
  `return r` 读的是新 str 槽（null）。修前：pybuild 报 verifier 错（`Type of #1 arg
  mismatch: i8* != {i32, i8*}*`），**siluc/siluc1 段错误（rc=139）**；CPython 打 `ab`。
  修：该臂先问目标当前持有的是什么（`self.var_kinds.get(target) == RAWSTR`），换种类
  的名字走通用路（值转换、新槽 `r.1`）。**语料 36 个 .ll 逐字节不变**（循环里推断出的
  str 局部量 `s = s + "b"` 仍走原地追加；模块级 str、同种类再注解同样不变）。同族
  形状修后全部与 CPython 一致：`x: int = x + 1`、`xs: list[int] = xs + [3]`、
  `x: str = "a" + "b"`、局部量换种类、连写两次；`f(3)` 响亮 TypeError。**Rust 神谕
  同修**（硬约束 4）：它在这种形状（以及 int/list/dict/class/float 落在 pyobj 形参
  上、object 落在 pyobj 形参上）声明了两个同名局部量（clang 拒）——发射器没有"第二个
  槽"的名字，改为按名拒绝（`ann_needs_second_slot`）；同种类再注解仍是普通赋值。
  钉：`tests/test_semantics_vs_cpython.py` 的 `reannotate_a_parameter`（两平面）；
  ir2c 对 pyobj 形参的换种类再注解本来就正确，对 int 形参/list 局部量再注解成 str
  响亮拒绝。**教训**：以"新注解的种类"为键的原地优化臂，必须同时确认目标槽**现在**
  就是那种类——注解可以换种类，槽不会自己变。
- [x] **Rust 神谕：动态列表名字传 typed list 形参的错字节（2026-12-07，核对交接线索
  时用探针复现）**：`def f(xs: list[int]) -> int: return len(xs)` / `ys = [1, 2]` /
  `print(f(ys))`——神谕把 pyobj 槽当裸列表 `load i8*, i8**` 直接传给被调方（被调方
  把盒子当 `{len, cap, items}` 头读），答 **4**（CPython 与 Python 平面都是 2）；
  用户调用臂与方法调用臂同错。修：`list_arg`——pyobj 名字按形参种类解箱
  （`pylist_to_rawlist` / `pylist_to_rawlist_str`），修后 `.ll` 与 Python 平面逐
  字节相同（电池 parity 多比 4 条、全同）。电池 +4 条探针（模块/局部 int 列表、
  模块 str 列表、两次调用之间 append），六平面全 MATCH；`gates.sh --no-pytest`
  全绿。**教训**：差分 Oracle 的"按名字取槽"臂要问一句"这个名字是不是 pyobj 槽"
  （`is_py`）——同形的两种槽（裸列表 / pyobj 列表）在这里只处理了一种，静默走了
  近似臂。同形的方法调用（`c.m(ys)`）神谕仍因 `method base type` 提前 bail（响亮）。
- [x] **wasm 后端第二次审计修复落地（2026-12-07；wasmfix 代理的 WIP，主会话实测、
  清理、合入；优先级 B）**：第二次审计的 1,498 个探针在上一轮后端上是 93 个静默
  错答案、66 个该抛不抛、1 个挂死；代理的修复被用量上限打断（补丁
  `/tmp/agent_patches/wasmfix_wip_0325.patch`），本轮落地后的数字：**988 对 / 483
  响亮 / 17 个已文档化的类型化答案（int 进 float 槽打印 2.0、i64 模型、ASCII
  大小写）/ 10 个 CPython 抛错而它退出 0**。第一套审计集（581 个）保持
  422 / 148 / 9 / 2。那 10 个逐条核对：6 个是记录类程序（参照 = 解释器，答案
  相同）、1 个是 2000 层递归（原生平面同样跑完）、**3 个是函数在模块赋值前读
  模块全局**（p750/p760/p761）——解释器抛 NameError，pybuild 对前两个也答 0
  （语言级线索，见下）。修掉的形状（每条都有审计探针背书）：①"defined"标志——
  只在控制流可能没到过的地方绑定的名字（跑零次的循环体、if 的一臂、一个 match
  case），读它时那个地方没跑过就 trap（原来读零局部量）；②if/match 汇合后可能
  持有两种类型的局部量是 LIVE：每次绑定写类型标签，其后的语句按活动名字的类型
  组合各发射一份（`emit_rest_variants`），越函数边界类型不符只在该路径 trap
  （原来一臂的值被按另一臂的类型读）；③操作数种类检查：`xs[None]`、`len(None)`、
  `len(1024)`、`"a" < 1`、`None < 1`、`"a" == 1`、`xs == 5`、`f() == None` 的
  副作用、list[float] 传 list[int] 形参；④int 进 float 槽的转换、bool 字典键
  （`{True: 1, 1: 2}` → `{True: 2}`）、`[] + ["a"]`、`words == []`、
  `"abc"[1:None]`；⑤float 乘方的三种拒绝、`x /= 0.0`、`input()` EOF、模块变量
  未绑定就 `+=`；⑥迭代中改 dict 大小 trap（原来死循环）、for 目标类型每轮重推、
  空容器字面量的形状按能决定它的首个存储定型（常量假分支不定型、重绑定到非空
  同类容器带入形状、元组赋值绑定的空容器也是开放的、`recv().append(x)`）；
  ⑦`top_kind` 改为直接读 `expr_type`（原来自有分支、已漂移）。门禁：后端 28/28、
  语料 16/16、wat2wasm 53/53、编译 31/31、run 4+24、shim 252/252；"主树 + 本提交"
  的完整 gates 全绿（电池 421×6 零发现、全量 pytest 3817 通过 / 173 跳过 /
  5 xfailed）；两套审计集用新前端重跑数字不变。
  **主会话顺带**：头注释按探针逐条重写（新增"响亮但未设计"段）；清掉主树上就
  有的 4 组重复顶层定义（`list_kind`/`bound_reset`/`bound_add`/`loop_kinds_reset`
  ——后者生效的是第二份：函数里 `LK_BASE = []` 是局部赋值，等于空操作；53 个
  探针程序清理前后结果逐条相同）。**仍开着（响亮）**：局部量同时持有 float 与
  另一种值没有机器形状——`x = 1; x = x / 2`、if 两臂 int/float、
  `def f(x): x /= 2`、`def f(x): x = 1.5; x = 2` 的 WAT 类型不匹配（wat2wasm
  `type mismatch`；先 float 的注解局部量会转换 int）。**能力组 11 未做**
  （仍响亮）：dsis/dsif 打印、str 元素增强赋值、dict 相等、match str case、
  链式比较、三元、推导式、min/max/sorted/abs 等内建、split/strip/join 等 str
  方法、pop/insert/index 等 list/dict 方法、切片、f-string、`str * int`。
  **语言级线索（新）**：函数在模块赋值前读模块全局——`def f(): return z` /
  `print(f())` / `z = 5`：解释器 NameError，pybuild 打 0，wasm 打 0（列表版
  p761：pybuild TypeError，wasm 打 0）。根治要么模块全局带"已绑定"标志的运行期
  检查，要么对"直线模块代码里赋值前直接调用读了它的函数"编译期拒绝。
- [x] **三前端一致 + 比较链惰性求值（2026-12-07，夜间第 2 轮续；frontends2 代理
  集成、主会话合入；优先级 A 结构性根因）**：Python 前端借 CPython 的 parser——
  凡是合法 Python 都能过，翻译不了的丢掉或降错；手写前端（silu_fe、silu-fe）
  拒一部分同样的、又拒一部分合法的。现在 `silu/importer.py::_parse_file` 在
  入口文件与每个被导入的文件上跑两张规则表：解释器自己的
  （`silu/interpreter.py::_refusal`——哪个平面都跑不了）与前端自己的
  （`_front_end_refusal`——解释器按 CPython 跑得对、没有编译器翻译得对）；
  编译入口两张都拒（各自措辞），解释器只跑第一张——**它仍是它跑得对的一切
  程序的参考平面**。设计变更说明：第一版把新拒绝全塞进解释器的表，`silu
  interpret` 连自己跑得对的两个 `for` 的推导式、for/else、大整数字面量都拒了
  （电池的 `list/comprehension` 探针从 interpret 平面消失，还弄红了 8b1b94e
  的钉），所以拆成两张表。新测试 `tests/test_frontend_agreement.py`（127 项），
  每条都是规则表抓到的缺陷：①`for xs[0] in range(3)` 什么都没绑定（pybuild/
  C 后端打 `[9, 9]`，CPython `[2, 9]`）；②`x **= 3` 在 C 后端是普通赋值
  （5，应 8）；③`[q for row in rows for q in row]` 在 pybuild 答错
  （`[3, 3, 3, 4]`，应 `[1, 2, 3, 4]`）；④`if __name__ == "__main__":` 在
  Python 平面/C 后端编译成 `pass`（受保护的代码块静默消失）；⑤被导入的文件
  绕过关卡（默认参数、for/else、`;` 原样进 IR；pybuild 打 3，CPython 103）；
  ⑥两个文件绑定同一个模块级名字被静默内联成一个模块（`5 5`，应 `100 5`）→
  `import collision`；导入模块的名字在模块级再次被绑定 → `import alias
  reused`；⑦与导入模块同名的形参/局部量/循环目标读成模块全局（`7 7 7`，应
  `3 3 7`）→ `a.X` 只在 `a` 未被函数绑定处改写；⑧`5 < f(2) < f(3)` 调了 f(3)：
  所有平面先把比较链的全部操作数求值 → 惰性（每个操作数一次，第一个假链接处
  停止；interpret/pybuild/siluc/siluc1/ir2c；Rust 神谕转换器无降级、响亮拒绝；
  链中带 `in`/`is` 编译平面拒绝、解释器照跑）；⑨`import os, a` 自举/Rust 前端
  丢了行标记（IR 与 Python 前端不同）；⑩空文件：三个前端一致拒绝；超 i64 整数
  字面量三个前端同一文案。**扫描**（`/tmp/frontends2/sweep_table.md`）：750 个
  程序上 DISAGREE 144 / IR-DIFF 9 → 1130 个程序上 0 / 0（671 一致、459 三方都
  拒）。电池（421 探针 × 6 平面）：interpret 316 / 103 / 2，siluc·pybuild·siluc1
  196 / 169 / 54（+2 DIFF 已基线），rust 65 / 323 / 32，ir2c 171 / 243 / 6；
  0 SILENT / 0 BADCODE / 0 CRASH。基线：+6 条 `fe2/chain_*/rust`（Rust 神谕
  转换器没有链式比较降级，bail）、+1 条 panicmsg（已知的除零文案族，链里
  遇到）、−`flow/for_else/interpret`（解释器现在照 CPython 跑）。**合入顺带**：`silu_fe.si` 新 `scan_literal` 里
  `self.text(...).lower()` 让 Rust 神谕 bail（`str method 'lower' on a non-str
  receiver`，ll 35/36）→ 前缀先落名字再 `.lower()`，36/36。**仍开着的宽松项**
  （三前端一致但与 CPython 不同）：只有嵌套 `import` 绑定的别名在模块级/别的
  函数里仍被改写成模块属性；`from leafx import SCALE` 顺带注册模块别名；
  嵌套 import 与同名模块级变量被拒（Python 能跑）；与导入模块同名的嵌套 def
  之后 `a.X` 仍是模块的；符号执行器（`silu prove`）仍对比较链的每个操作数
  求值。**Rust 神谕**（响亮 bail）：转换器缺 chained_compare 降级；函数局部
  实例的属性读、函数内 `pass`。
- [x] **ir2c 链式比较：每个操作数一次、从左到右（2026-12-07，ir2c 重写落地后一小时；
  frontends2 工作树的电池抓到）**：`fe2/chain_short_circuit` 等四格在重写后的 ir2c 上
  DIFF——`5 < f(2) < f(3)` 打 `f 2|f 2|False|f 6|f 6|f 7|f 7|True`（CPython
  `f 2|False|f 6|f 7|True`）：每对比较用的是右操作数的**文本**，而该操作数的声明
  已经把它求值过一次；`f(1) < f(2) < ... < f(5)` 还以 `f 2` 开头——第一个操作数
  只在自己的比较里出现，排在第二个操作数的声明之后。另外经 `==` 的链里 None 常量
  被声明成 `void _cc0 = 0`（clang 拒）。现在每个操作数都落名（`_cc0`、`_cc1`…，
  `chain_operand`），声明放在链需要它的位置（前两个之后都在 `&&` 右侧）；可能是
  None 的值按未检查的文本落名、读取时过它变量自己的检查（`== None` 有答案，
  `<` 仍响亮 TypeError）。证据：7 个电池探针 + 12 个边角探针（嵌套链、列表相等
  链、带副作用下标、可能为 None 的调用结果/变量、`not`/`while`/f-string 语境）
  与 CPython 逐条一致；`tests/test_ir2c_semantics.py` +4（chain_once /
  chain_contexts / chain_skips / chain_none）。**教训**：重写落地的 50 个语义
  程序里链式比较只钉了无副作用的形状——"每个操作数一次"这类规则要用**带副作用
  的操作数**（打印、抛错）来钉，否则求值两次/顺序错都看不见。
- [x] **C 后端（ir2c）重写落地（2026-12-07，夜间第 2 轮续；优先级 B：ir2c 剩余
  真实 bug 只根治或清晰响亮拒绝）**：`selfhost/ir2c.si` 围绕一个值模型重写——
  每个操作数从左到右各求值一次、落到发射器知道种类的临时量；被赋过多种值的
  名字从第一次赋值起就是动态的；没有降级的构造按名字拒绝（`ir2c: ...`），
  绝不输出近似字节。**证据**：新门禁 `tests/test_ir2c_semantics.py`——50 个
  程序，参照 = 真 CPython（记录类 = 参考解释器）；主树上的旧后端 50 个全错
  （22 拒绝正确程序、9 个 C 被 clang 拒、1 段错误、18 答错），新后端 50/50
  （`/tmp/augidx/ir2cc/cmp/ab.py` 前后对照表 `rows.json`）。修掉的形状：
  ①求值顺序：`xs[idx[0]] += f()` 打 `[15, 20] [0]`（应 `[1]`）、
  `xs[key(log)] += val(log)` 的下标求值两次、`print(a(), b())` 打成
  `a` / `1 b` / `2`；②str 所有权：`u: str = t[0]; u += "!"` 打出装箱的
  垃圾字节、`words[1] += "c"` 打空行、函数局部量首次赋 list[str] 元素得
  空串；③循环：range 循环变量多走一步（带步长/break/continue 同）、dict
  循环序错、`enumerate` 每个元素重新求值可迭代对象且忽略 `start`；
  ④未绑定局部量答 0（CPython：NameError/UnboundLocalError）；⑤未注解形参
  按调用点推断到不动点（原来 `expected str argument, got int` 错拒）；
  ⑥`xs[0] is None` 对记录恒真、str/None 两路返回的函数在 None 路径段错误；
  ⑦dict 打印/repr/min/max/bool()/list `+` `*`/`str.count` `rfind`/记录
  构造器关键字实参/名字换种类重绑 一律曾拒。另：`INT64_MIN // -1` →
  OverflowError（原来静默回绕成 `-9223372036854775808`；`% -1` 得 0）、
  None 作 str 实参编译期拒绝（`ir2c: None cannot be used as str`）。
  **`pjv` 桥按形状识别**：Json 节点类→动态层的桥只对自举源码里的那个类
  发射（`JValue` 带 kind/n/s/arr/key + `JKind` 枚举 BOOL/NUM/STR/ARR/OBJ，
  `json_node_class()`），同名记录类走通用实例装箱——此前只按类名，同名记录
  得到引用不存在字段的 C（`pin/interp/instance_list_argument/ir2c` BADCODE
  → MATCH；真 Json 节点程序的 C 与修前逐字节相同）。
  **电池 ir2c 平面**：127 MATCH / 244 REJECT / 2 DIFF / 3 BADCODE / 3 CRASH
  → 165 / 213 / 1（已文档化）/ 0 / 0，两侧都 0 SILENT；基线少 39 条
  （32 条"正确程序被拒" + 7 条 calls 轮的临时条目），0 条缺理由；
  `panicmsg` 节 +1（`call/dynamic_list_index_miss`：ir2c 按 CPython 3.12
  报 `9 is not in list`，.ll 平面是固定文案 `list.index(x): x not in
  list`——这一格此前 BADCODE 无法比较，重写后才可见；三条 list.index 条目
  的理由同步改写）。**线索**：.ll 平面的 list.index 未命中文案不点名值
  （`silu/pyobj_runtime.py` 的 list_index 只有固定串；CPython 报
  `<值> is not in list`）。
  `tests/test_asan_ir2c.py` 的 `OPEN_C` 清空（四条线索 ASan 下全过）。
  测试：semantics 50、五个 ir2c 构建模块 253、asan_ir2c + m5 + 电池自测
  142，全绿；always-inline 阈值之后每次 ir2c 构建约 5 s（否则约 170 s）。
  **仍开着**：ir2c 编不了自己的源码（响亮拒绝，非错字节）——
  `ir2c.si`：`variable 'base' is already str, cannot reannotate it as TE`；
  `ir_interp.si`：`cannot store a dict:obj value into a dict:S:int slot`；
  `wasm_backend.si`：`unsupported statement: delete`。自举链的 C 前端仍是
  设计线外。
- [x] **always-inline 按函数大小设阈值（2026-12-07，夜间第 2 轮；优先级 A 结构性
  根因）**：转换器对所有 typed 函数无条件 `alwaysinline`——LLVM 的
  always-inliner 不内联直接自递归函数，却会把互相调用的小函数簇按指数
  复制：ir2c 重写把代码生成摊到约 30 个互助函数上，9 万行 `.ll` 内联后
  变 115 万行，`clang -O2` 6s→137s，测试里每次 ir2c 构建 4s→170s（CI
  fast 作业要构建 42 次，必然超时）。现在 `silu/typed_helpers.py` 的
  `ir_size`（函数体的 IR 节点数，list 与 tuple 都算）超过
  `ALWAYSINLINE_MAX_IR_NODES = 200` 就不加该属性（保持 internal，交给
  LLVM 常规内联器）；Rust 神谕带同一个数字与 `ir_size`，自举转换器由
  同一份源码生成。**标定**（同源 A/B）：25 个基准没有任何函数过线，`.ll`
  逐字节不变；ir2c clang 124s→9.4s，wasm_backend −20%，wat2wasm −12%，
  ir_interp −16%；silu_fe / siluc1 运行时间 ±1%。**三平面同门禁**：新语料
  钉 `selfhost/int_chain.si`（304 节点的 if/elif 链 + 84 节点 + 8 节点
  两个小函数；驱动循环用 while——Rust 神谕不支持带步长的 range），
  ir 37/37×2、ll 36/36×2；`tests/test_inline_policy.py` 在三个平面上各
  陈述规则。**顺带修测试基建根因**：`tests/test_semantics_vs_cpython.py`
  与 `tests/test_call_arity.py` 的 `_ensure_siluc1()` 只看
  `selfhost/*.si` 的 mtime——只改 `silu/typed_*.py` 后自举平面跑旧
  `siluc1`（miscompile 代理撞到两次假绿）→ 委托给
  `tools/selfhost_build.py` 的 `ensure_siluc()`（它持有完整依赖表）。
  **连带修 `build_lock()` 的线程安全**（全量 gates 的 pytest 层抓到：
  `tests/test_asan_battery.py` 256 个 ERROR `TypeError: argument must
  be an int, or have a fileno() method.`）：锁的"可重入"只靠模块全局
  的深度与文件对象，对单个线程成立；`tests/asan_programs.py` 在
  WORKERS 个线程上编译格子，每个线程都经 `ensure_siluc1()` 进锁——
  第二个线程不等待直接进（`tests/test_build_lock.py` 修前实测 8 个
  线程同时在锁内 = 并发重建同一个二进制，正是这把锁要防的事），
  再释放一个已被别的线程关掉的文件对象。现在外层套一把可重入的
  `threading.RLock`。**教训**：改了测试基建的调用路径（原来只查
  mtime、不进锁）之后，全量 pytest 没跑完就不算绿——平面门禁、电池、
  wasm 层全过，红在最后一层。
  **环境**：12-07 凌晨电池跑了 2 小时以上——`XprotectService` 对每个
  新生成的可执行文件做扫描（CPU 时间 380+ 分钟），同时跑两组门禁会
  互相拖慢到超时（wasm 门禁的 CPython 参照 `spawnSync ETIMEDOUT`）；
  重负载下的门禁失败先单独重跑再下结论，门禁尽量串行。
- [x] **方法/内建调用的实参数量单一入口 + 接收者种类门（2026-12-06，calls 代理；
  主会话在 ebda4d7→ba3c80d 上 3-way 合入无冲突）**：`silu/typed_helpers.py`
  的 `_BUILTIN_ARITY`/`_METHOD_ARITY` + `_check_arity`，接入
  `typed_call.py` 的 `_call_method`/`_call_named`；方法表 shim 入口一律
  `pyobj_require_tag`；`pyobj_str_arg`/`pyobj_index_arg`；Rust 神谕镜像
  （实参数量表、str 族要求 str 接收者、typed int-list 的 index/count、
  动态下标分派、None 作 str 操作数 bail）。修前：`d.get()` 打 None、
  `xs.append(2, 3)` 丢多余实参、`xs.insert(0)` 打 `[None, 1, 2]`、
  `d.update()` 段错误（现为空操作）、`len(5)` 打 0、`len(None)` 段错误、
  错种类接收者段错误、`s.find(1)` 段错误、重复关键字静默取最后一个；
  dynsem 转来的两条（动态接收者上的 raw-ABI 方法、None 上调方法）与
  `_emit_dyn_method_call` 里的 `str(ret_ty)` 孪生陷阱一并修。新测试
  `tests/test_call_arity.py`（347，旧代码 206 红）；电池 +28 个
  `call/*` 探针。前缀 505,580 B。**仍开着**：`x: object = "b";
  "abc"[x]` 打 b；动态接收者上的 `strip` 被编译期拒绝；ir2c 的
  `s.find("a", "b")`（clang 报错）与 `s.find("a", 1.5)`（打 -1）——
  两条探针因此暂不入电池；Rust 神谕对带 start/end 的 find/startswith
  与多数动态容器方法形状 bail；`set.pop`/`set.clear` 不支持；解释器的
  实数量文案自成一套（`list.append() expected 1 arguments, got 2`）。
  电池基线：+6 条 parity（动态接收者上的 str 方法：py 走方法表 shim，
  rs 的 str 族自己发 gate；`"-".join` 分隔符临时值 py 释放、rs 未移植
  P9 追踪）+1 条 panicmsg（ir2c 的 list.index 未命中文案）+7 条**临时**
  ir2c 条目（`call/find_int_needle` 等，C 后端重写落地后变 STALE）。
- [x] **动态→typed 列表交接的误编译（2026-12-06，miscompile 代理）**：
  `pylist_to_rawlist` 对每个元素读 payload 的第一个字——实例盒的 payload
  是 `{class_id, instance}` 单元，于是被调方拿到 class id、把 1 当记录
  解引用（pybuild/siluc1/siluc 三个平面段错误；最小复现 17 行：记录
  列表字面量传 `list[Rec]` 形参；这正是 wasm 后端当初
  `emit_stmt(g, jarr([...]))` 崩在 0x21 的真因，不是"一名两类型"）。
  现在实例盒给实例指针，地址在 load 之前用 select 选好（不越读 8 字节
  的 int 单元）。同一条臂的第二个缺陷：str 列表字面量传给动态 ABI
  被调方也走 int 解箱（Rust 神谕选了 str 解箱、是对的）→ 动态调用臂按
  种类选解箱。钉：`instance_list_argument`（解释器参照）、
  `str_list_literal_to_dynamic_callee`。前缀 488,785 B。
  **代理转来的线索（未修）**：(1) `tests/test_semantics_vs_cpython.py`
  的 `_ensure_siluc1()` 只在 `selfhost/*.si` 变化时重建——只改转换器
  源码（`silu/typed_*.py`）后自举平面可能跑旧 `siluc1`，出过两次假绿
  （= 构建新鲜度按内容哈希那条待办）；(2) Rust 神谕：未注解名字持有
  list 传给 typed list 形参时段错误/产出坏码（把名字的槽当原生列表
  load）；(3) ir2c：单字段记录类产出的 C 被 clang 拒；(4) `r: str =
  r + extra`（`extra` 未注解、实参是 str）在编译平面被错拒
  `TypeError: expected str`（CPython/解释器成功）；(5) 解箱边界上
  str/float 盒的元素进 `list[int]` 仍不检查（与以前一样）。
- [x] **CI fast 作业自 8b1b94e 起红的根因（2026-12-06）**：全新 checkout 没有
  `siluc1`，ASan 门禁的自举平面直接调用它 → FileNotFoundError；而
  `test_asan_open_reports.py` 的六个 strict 钉把这六个错误都算成"仍未修"
  ——**CI 上这些程序从来没真跑过**（7a77b4b/9d83f95 的绿是假的）。
  dynsem 删掉一枚钉后错误才显形。修法：`tests/asan_programs.py` 的
  `selfhosted_ll` 先 `ensure_siluc1()`；所有 strict 钉加
  `raises=AssertionError`——只有断言失败才算"仍未修"，缺二进制/构建失败
  是真错误。本地验证：删掉 `siluc1` 再跑该模块（1 passed / 5 xfailed，
  二进制被按需重建）。**教训**：strict xfail 钉不加 `raises=` 会吞掉
  基础设施错误；"CI 绿"要看日志里钉住的测试是否真的执行过。
  同批修：自举平面上传给 extern C 函数的 str 实参曾是 rawstr 句柄
  （`strlen("hello")` 答 1）——`_emit_c_extern_call` 的 `str(pt)` 改
  `_type_text(pt)`（asanx 发现的孪生陷阱），对应钉已删。
- [x] **wasm 后端重做类型推断（2026-12-06，557e584）**：581 个审计探针在旧后端上
  **152 个静默错答案**（`["a","b"][1]` 打指针、`[1.5][0]` 打位模式、
  `xs + ys` 是两个指针相加、`""`/`[]` 为真、元组赋值/`del`/`print(end=)`
  被丢掉）——根因是两套并行的类型推断（模块级 `top_type`、函数级
  `expr_type`）都默认落回 int。现在只有一个类型函数；字面量按首元素
  定型、空字面量按首存定型、未注解形参与返回值按调用点推断到不动点
  （冲突则入口 trap；无 `return <值>` 的函数答 None）；每个消费点要么
  正确要么 trap；range 循环、for 里的 `continue`、`for c in s`、按类型
  真值判断、`and/or` 取操作数值、CPython 求值顺序、元组赋值、
  `print(sep=, end=, flush=)`、带步长切片（`$str_slice4` 四个 bug，
  其一会输出非法 UTF-8）。审计集修后 **419 对 / 153 响亮 / 6 个属于
  Silu 全语言既定行为**。新增 10 个门禁示例：后端 28/28、wat2wasm
  53/53、语料 16/16、编译 31/31、run 4+24。探针集与结果表在
  `/tmp/wasm_audit/`（`runner.py` + `results.txt`，`WASM_BACKEND=<bin>`）。
  **第二次审计（新能力专项，1,498 探针，`/tmp/wasm_audit2/`）**：在 03:08
  的后端上另有 93 个静默错答案 + 66 个该报错却静默 + 1 个死循环
  （`for k in d: d[k + "x"] = 1`），22 个根因。已修三批（f2eff07、
  66c7eb5、本条）：float 名字不变型、循环携带读检查、增强赋值双操作数
  检查与 `xs += ys`/`xs *= n`、定型进推断轮、模块级所有绑定成全局
  （循环目标/match 捕获/嵌套体内的赋值）、None 相等与不进容器/int 槽、
  print 按 CPython 顺序求值、切片 None 边界——**静默错 93→40、缺报错
  66→45**。剩余项由 wasmfix 代理在独立工作树处理：容器打印的 repr
  转义、空容器首存为计算表达式时的定型盲区（`top_kind` 缺臂）、
  `xs = xs + [...]` 的定型、float 列表按位比较、float 幂定义域与
  `/= //= %=` 除零、`len(None)`/下标/排序的操作数守卫、路径敏感的
  绑定（零次循环后读循环变量、只在另一分支绑定的名字读成 0）、
  推断轮里守卫提前返回吞掉调用点证据、dsis/dsif 打印、下标增强赋值的
  str 元素、match 的 str 字面量 case 等。**教训**：给"int 槽容器"
  加存储守卫时记得 Json 值是 i64 槽里的不透明句柄（list[Json] 读作
  li、dict[str, Json] 读作 ds）——`jsonparse_json.si` 因此 trap 过一次。
  **仍是响亮缺口（trap，不是错答案）**：推导式、f-string、三元、链式
  比较lambda、`is`、set、元组作值、嵌套容器、`upper/lower/get/append`
  之外的 str/list/dict 方法、多数内建（min/max/sum/sorted/abs/...）、
  `/=`（变量会变 float）、一参 `get` 未命中、异构容器、模块变量改成
  另一种类型、带返回值的函数落空。**已知残留**：模块变量在赋值语句
  执行前被函数读到（动态序，读成 0）、循环里改变量类型使同一体读到
  两种类型（p564/p595）。第二次审计（新功能专项）在跑，报告到了逐条
  处理。**合入须知**：三个 wasm 门禁脚本接受 `WASM_BACKEND=<path>`；
  改后端源码后要跑 `tools/wasm_gates.sh`（它会重建 web 产物并还原
  `wasm/web/BUILD_INFO.txt`）；新示例放进 `wasm/examples/` 会自动进
  三个门禁与 playground（`tools/sync_playground_examples.py`），但
  `wasm/test_run.mjs` 的 `INTERP_LOUD` 清单要手动加（int-only 的
  ir_interp 跑不了的新形状）。
- [x] **动态层语义六项（2026-12-06，dynsem 代理补丁；集成代理在 7a77b4b 上
  3-way 合并无冲突，主会话合入）**：`{**a}` / `dict(**a)` / `f(**d)` /
  `[*a]` / `f(*xs)` 四前端拒绝；`x /= y` 等于 `x = x / y`（整型名字变
  float）；None 永不是 str（源码可见 → 编译期 `None cannot be used as
  str`，运行期才出现 → 四个编译平面同一文案，含 str 字段）；`x.attr` /
  `x.attr = v` 在 None 上 → `AttributeError: 'NoneType' object has no
  attribute ...`；带非 `object` 返回注解的函数每条路径必须 return（落空
  → 编译期拒绝）；`INT64_MIN // -1` panic `OverflowError: integer overflow
  in floordiv`、`INT64_MIN % -1` 得 0。连带：函数同时有 typed 与动态调用
  点时，对其返回值读字段曾把装箱盒当实例（`mk(5).n` 答 6、str 字段
  段错误）；Rust 前端对超出 i64 的整数字面量响了；Rust 神谕 `s: str = v`
  存成字符串 `"v"`；`runtime_cache.py` 并行构建共用临时文件名。新测试
  `tests/test_dynamic_semantics.py`（334 格，旧代码 207 红）、
  `test_ir_invariants.py` +40。前缀 488,543 B。**电池新增 1 条 PARITY
  基线**（`dyn/int64_min_floordiv_minus_one/parity`：siluc1 按调用点把
  `object` 注解的函数定成裸 i64，silu-conv 保持装箱——形参推断类）。
  **仍开着的 None 族**（空指针入口检查，既有的用户裁决项；
  `tests/test_asan_open_reports.py` 钉住 5 个）：方法调用 `x.upper()`
  （calls 代理在修）、`len(None)` / `None + 1` / `None[0]` /
  `for i in None` / `-None` / `list(None)` 段错误；**静默**：`None < 1`
  答 False、`xs.index(None)`、`d[None] = 1` 得 `{}`。其他遗留：
  `silu exec`（IR 解释器）对 str 字段落 None 未镜像解释器的拒绝；
  Rust 神谕 `while True: match … case _: n = n - 1` 打 0、
  `def f(x): x += 1` 产出非法 IR；panic 行号（`__silu_line` 是单个
  全局，模块级语句里调用之后的 panic 报被调函数的行）；**set 的打印
  序与迭代序既非插入序也非 CPython 序**（`{1, 2, 3}` 打 `{3, 1, 2}`）
  ——需要用户裁决一个文档化顺序；自举前端遇到超出 i64 的字面量是
  编译器自身的 OverflowError（Python/Rust 前端是干净的报错，待
  frontends 对齐）。**环境**：`~/.cache/silu-runtime/driver/` 是所有
  工作树共用的单槽——另一棵树换了运行时重建它，本树的电池就报
  `siluc: link failed`（假发现）；并行跑门禁时给每棵树私有的
  `XDG_CACHE_HOME`（根因修复 = 缓存槽按内容分键，待做）。

- [x] **ASan 门禁扩充（2026-12-06，asanx 代理补丁；主会话在 55c0f4f 上
  验证后合入）**：新增 `test_asan_panics` / `test_asan_battery` /
  `test_asan_reachers` / `test_asan_ir2c` / `test_runtime_reachability`
  五个模块与 `tests/asan_programs.py`、`tools/runtime_reach.py`，
  `test_asan_runtime.py` 改为共用同一份程序定义。55c0f4f 上：七个
  ASan/可达性模块 + 三个不变量模块 **615 passed / 115 skipped（全是"该
  平面拒绝此探针"）/ 13 xfailed，0 报告**，约 12 分钟；
  `tools/gates.sh --no-pytest` 全绿。CI：fast 作业超时 30→45 分钟
  （12-05 已到 26.5），gates 作业 60→90（ASan 慢层入内）。
  **钉住的未修内存安全问题**（`tests/test_asan_open_reports.py`，
  strict xfail，修好即变红、需同时删钉）：None 是 NULL pyobj*、装箱
  运行时先读 tag 字再判空（5 个两行程序 SEGV on address 0x0）；
  `x: str = None` 把 None 存进 typed str 槽；`d.update()` 缺参被补
  null 后读。**待办**：空指针入口检查（四个实现同步——既有的用户
  裁决项）；`d.update()` 的实参数量检查归 calls 代理的单一入口。
  **合入须知**：任何给前缀加运行时函数的补丁都会让
  `test_runtime_reachability` 变红（新函数没有门禁程序能到达）——
  要么在 `tests/test_asan_reachers.py` 补一个到达程序，要么带证据
  加进 allowlist；ir2c 补丁落地后 `test_asan_ir2c.py` 里"ir2c 拒绝"
  的跳过会变成真跑。
- [x] **电池即语料（2026-12-06，batteryparity 代理）**：`tools/probe_battery.py`
  新增 PARITY（siluc1 与 silu-conv 都接受的探针，两份 .ll 逐字节比）与
  PANICMSG（五个编译平面的失败文本一致）两个判定，基线多 `parity`（31）
  与 `panicmsg`（4）两节，全部带原因；新测试
  `tests/test_probe_battery.py`。**由此暴露的待办**：(1) `.ll` 运行时
  除零文案（`silu/pyobj_runtime.py` 的 `//`/`%` 臂）与 CPython 不一致，
  ir2c 是对的——四个平面同步修；(2) `KeyError` 文案不带键名；(3) rs
  神谕的 `int()/float()` 标签分派未镜像（12 个探针）与形参推断差异
  （5 个）——神谕字母表；(4) `pin/match/str_find_args_dynamic`：模块级
  str 全局被重新赋值时 py 释放旧缓冲、rs 只存。
- [x] **嵌套函数按词法作用域链提升 + Rust 神谕注册表跨函数污染
  （2026-12-06）**：详见 AGENTS.md 状态锚点首条与 CHANGELOG。三个
  前端同形重写 hoist（先登记后改写、路径 mangling、按外层链判捕获；
  语料 IR 字节不变，新钉板 `selfhost/nested_scope.si`）；`funcref`
  双表解析（带注解嵌套函数作为值）；零参 lambda；Rust 神谕
  `ModuleNames` 快照/恢复（7 个 CRASH 形状 → MATCH）；修 eb4ea95
  引入的红测试 `test_generators_drop_rebound_inherited_entries`。
  探针留档 `/tmp/augidx/scope/h/`（h1–h46）与
  `/tmp/augidx/scope/poison/gen.py`（跨函数污染族 23 形状；剩下 9 个
  是 rs 神谕既有 bail：bool/set/`list[int]` 注解局部量、对象 for
  目标、enumerate、函数内 pass）。**rs 神谕仍 bail 的形状**：带嵌套
  函数的方法（`method base type`）、funcref 表达式、bool/set 局部量、
  函数内 pass。两个孪生的内建名表已补齐到与 Python `_BUILTIN_NAMES`
  相同的 36 项（缺 `getattr/setattr/hasattr/bytes/bytearray/id`：
  嵌套函数引用它们时孪生误报 captures）；模块级 for 目标/元组赋值/
  分支内赋值/match 捕获现在都算全局（此前嵌套函数读它们被三个前端
  一致误报 captures；ir2c 对"函数读模块级循环变量"仍是既有 REJECT
  `name 'i' is not defined`，rs 神谕对模块级 for/元组赋值/match bail）；主树 6ca462c/19b9d16 没有
  全量 pytest 结论（那次后台 gates 在会话中断时被终止）。
- [x] **wasm 层接进本地门禁（2026-12-05）**：push 触发的 CI 只跑
  `fast`，wasm 作业只在 schedule / dispatch / tag 时跑——"本地全绿 +
  CI wasm 红"出现过两次。新增 `tools/wasm_gates.sh`（CI wasm 作业的
  八步，约 2 分钟；`--missing` 报缺的工具链），`tools/gates.sh` 全量
  模式默认跑，`--no-pytest --wasm` 单独加，`--no-wasm` 关；缺
  node / wat2wasm / `~/wasi-sdk` 时明确 SKIP（`--wasm` 下算 FAIL）。
  门禁会把 `wasm/build.py web` 改写的 `wasm/web/BUILD_INFO.txt` 还原，
  不弄脏工作树。aa3a9e2 上八步全绿。
- [x] **六个并行子代理（calls / batteryparity / asanx / frontends2 /
  dynsem / ir2c；2026-12-05 14:40 被 5 小时用量上限中断，21:55 起在
  6ca462c 的工作树上续跑，均未提交、未出报告）**。**已全部落地
  （2026-12-12 核对，本节从此只作历史协调记录）**：六个子代理的工作
  分别由后续条目收口——calls（12-06 方法/内建实参数量单一入口；本节
  "追加项"的两个 SIGSEGV 现为响亮 `AttributeError`：`xs.startswith(1)` /
  `d.lower()` 探针）、batteryparity（电池即语料）、asanx（ASan 门禁
  扩充）、frontends2（三前端一致）、dynsem（动态层语义六项）、ir2c
  （12-07 重写）。`*_wip2.patch` 仍在 `/Users/askender/aix1/silu-wt/`，
  内容已被提交覆盖，不再需要合入。工作树都在
  `/Users/askender/aix1/silu-wt/`，续跑前的未提交改动另存为
  `<name>_wip2.patch` 与 `<name>_wip2.status`。合入时注意：
  `silu_fe.si` / `main.rs` 的 hoist 段、lambda 解析，`silu-conv.rs`
  的 `convert_func` 入口/出口，`typed_codegen.py` 的 funcref 三处，
  `test_semantics_vs_cpython.py` 的两个表尾——2026-12-06 的嵌套函数
  提交都动过。续跑优先用原代理（SendMessage，上下文还在），
  否则按补丁在新工作树上接手；**每个都要重新跑
  `tools/gates.sh --no-pytest` + 受影响 pytest，逐个单独提交**。
  - `calls`（方法实参数量单一入口）：`_BUILTIN_ARITY/_METHOD_ARITY`
    表在 `silu/typed_helpers.py` + 一个检查器，接入 typed_call /
    typed_codegen 兜底臂与 pop 分派 / funcref 分派、importer +
    interpreter（重复关键字）、`pyobj_runtime`（`len(None)`/非容器）、
    Rust 镜像表；前缀已重生成（487,785→489,542 B）。代理自述：
    27 个语料程序不动点成立；测试/电池/gates/补丁未做。**追加项未完成
    或状态未知**：q8 `xs.startswith(1)` / q9 `d.lower()` 在 pybuild/siluc1
    上 SIGSEGV（探针 `/tmp/augidx/scope/q/`）；Rust 神谕 `is_str_family`
    只按方法名派发（`li.index(3)` 被当字符串搜、`li: list[int]` 上
    SIGSEGV）。另：编译平面的 `set.add(x, '', '')` 静默接受多余实参，
    应进同一张实参数量表（压平器那头的补参陷阱已在作用域里程碑修掉）。
  - `batteryparity`（电池即语料）：`tools/probe_battery.py` 加 PARITY /
    PANICMSG 判定与基线（+3 个文件）；代理停在"测试侧修正（恒等断言、
    五平面单消息用例、真实计数器）"。
  - `asanx`（ASan 门禁扩充）：**已合入主树（2026-12-06）**，见本节
    首条；最终补丁 10 个文件，全是测试/CI 层。
  - `frontends2`（三前端一致）：只动了 `selfhost/silu_fe.si` 与
    `reference/rust/src/main.rs`（+1128/−361），代理停在"应用 unescape
    的编辑"；`for xs[0] in`、链式比较、importer 线索未知。
  - `dynsem`（动态层语义）：动了 typed_codegen/helpers/expr、
    `silu_ir_to_llvm.py`、`pyobj_runtime.py`、`const_prefix.ll`、Rust
    `main.rs` + `silu-conv.rs`；解释器尚未改（停在插入 `_refusal` 前
    的辅助函数）；`{**a}`、`x /= 4`、None 入 str 槽、`None.foo`、带注解
    函数落空、`INT64_MIN // -1` 的逐项状态未知。
  - `ir2c`（C 后端）：`selfhost/ir2c.si` 大改（+3346/−1542），**处于
    重写中途、大概率不可构建**——代理停在"更新 `expect_ty`、assign
    分派、aug 路径与下标赋值的求值顺序"。线索 1–7 见
    `/Users/askender/aix1/silu-wt/ir2c_leads/`。
  入口只对"重新绑定的名字"弹出实例种类，保留标量种类——局部量沿用
  模块全局的表示。探针（CPython 为参照，修前 pybuild/siluc/siluc1）：
  `n = 1; def f() -> int: n = "x"; return len(n)` 打印 `0 1`（CPython
  `1 1`，静默错答案）；`s = "a"` 下局部 `s = [1, 2]` 运行期 PANIC
  `expected str`；`n = 1` 下局部 `n = 2.5` PANIC `float cannot be used
  as int`；`ws = ["a"]` 下局部 `ws = [1, 2]` 编译期错拒。修复：
  `_forget_module_bindings`（两个函数体生成器共用）弹出类提示/种类/
  槽位，种类取自本函数赋值；`_scope_rebound` 让读先于赋值保持
  UnboundLocalError 文案；`_emit_local_rawstr_drops` 改按
  `_scope_local_vars`（`_module_kinds` 删除）。**语料字节不变**。
  **rs 神谕同修**：`xs = [1]; def f(): xs = [2, 3]` 曾打印 `2 2` →
  `conv_assign` 的 `shadow` 路由、Json 局部（`FN_JSON`）、
  `w = vocab[k]` 的 IN_FN 路径（null-store silent 在基座 load 之后）、
  两处名字分发先问 `has_fn_slot`、推导式目标遮蔽模块类型名 bail。
  **钉板 `selfhost/scope_shadow.si`**（ir 35/35、ll 34/34；三处登记）。
  **不变量**：`test_corpus_functions_never_store_into_a_module_global`
  + 探测器自检。**语义钉** +9 MATCH +1 REJECT（跨种类遮蔽三个在旧
  转换器上红，已验证）。**rs 字母表缺口**（bail）：bool 局部量 /
  返回 bool（`def f(k: int) -> bool: n = k > 2`）、`if <int 名字>:`
  （`if k:` / `if m:`）、`print(1, list[str] 全局)`、`pass`、遮蔽实例
  （`p = P(2)`）、for 目标遮蔽全局。探针源码在
  `/tmp/augidx/scope/si/`（u*、x*、w*、y*、z*、a01–a17、b01–b03）。
  **连带修压平器陷阱**：`tools/flatten_codegen.py --si` 的
  builder 补参规则原是"除容器名黑名单外全补"——新起名字的 set 的
  `.add(x)` 被静默补成 `.add(x, "", "")`（编译平面 `set.add` 忽略
  多余实参，只有 `test_si_converter_interpreter_parity` 解释孪生时
  才炸）；提交时自举转换器里已有三处被补错（`refs`、
  `_exported_funcs`、`owned_copies`）。改为 builder 接收者白名单
  （`BUILDER_RECV` + `*builder`），新测试
  `tests/test_flatten_codegen.py`（旧输出上红：恰好那四处）。
- [x] **ir2c 新线索（2026-12-05 探针时发现，与作用域无关）**：
  ①函数局部首次赋值取 list[str] 元素得空串——
  `words = ["a", "bb"]; def f() -> int: w = words[1]; return len(w)`
  CPython 2，ir2c 0（无同名全局时同样错；pybuild/siluc1/rust 正确）；
  ②`for i in range(3): pass` 之后 `return i` CPython 2，ir2c 3
  （循环变量留在 n 而非 n-1）。线索文件：
  `/Users/askender/aix1/silu-wt/ir2c_leads/` 第 6、7 条。**wasm 后端
  同样在这两个形状上错**（`node wasm/test_backend.mjs <file>`，
  aa3a9e2）：①`len(w)` 得垃圾值（50356834）；②trap unreachable。
  两个独立后端在同一形状上同错，推测是 IR 消费端的共同缺口（未
  验证）：主平面在这条 auto-decl 臂里先把局部 str 槽置 null 再
  `rawlist_str_copy_into`，后端若展开赋值时没有先置空，就把垃圾
  指针当目标。修 ir2c / wasm 时从这条臂查起。
  wasm 的作用域本身正确（x10/u3/x2/x4/ud/a01/a11/a13 都过）。
  **已关闭（2026-12-12 核对）**：两个形状的三平面探针——typed 平面
  `2`/`2`，ir2c 编出的程序 `2`/`2`，wasm 后端
  `node wasm/test_backend.mjs` 两个 PASS（CPython 均 `2`）。修复来自
  2026-12-05 作用域轮（局部 str 的 null-store）与 2026-12-07 ir2c 重写。
- [x] **增强赋值求值顺序对齐 CPython（2026-12-05）**：CPython 是
  "目标（对象、下标、当前值）→ 右值 → 存储"；编译平面先转换右值：
  `xs[idx[0]] += f()` 得 `[10, 25]`（CPython `[15, 20]`）、`xs[5] += f()`
  先执行 f 再报 IndexError、`o()[k()] += v()` 打印顺序 v/o/k 颠倒
  （pybuild/siluc/siluc1 同错，修前 7 个探针全红）。修复：
  `_conv_aug_assign` 的五个下标臂（循环游标、list[str]、typed list、
  typed dict、装箱）各自在当前值之后才转换右值；名字目标与 str 窄窗
  不变。rs 镜像：attribute/dict/list 三个臂同序（dict 臂在
  `inttoptr`/`bitcast` 之后才求右值）。语料只有 dict_str 与 nbody
  变化（纯重排）。**新钉板 `selfhost/aug_order.si`**（ir 34/34、
  ll 33/33；三处登记：diff_harness/test_frontend_parity_corpus/
  test_llvmlite_text）。钉：`test_ir_invariants.py` 看用户函数调用序
  （旧代码红）、`test_typed_codegen.py::TestAugAssignOrder` 六个形状
  对解释器（旧转换器红）。**语义门禁的钉暂缓**：ir2c 仍先求右值，
  进电池会红——等 ir2c 修好再补（p1/p4/p5/p6/p8/q* 探针在
  `/tmp/augidx/aug/`，根因分析代理的报告在
  `/Users/askender/aix1/silu-wt/analysis/`）。
  **顺带修掉 rs 神谕两处错误字节**（探针时发现，修前主树同样错）：
  ①动态列表上的增强赋值把 pyobj 盒子当裸列表头读 → SIGSEGV → 补
  装箱臂（obj/key/`pyobj_subscript`/右值/`pyobj_add|sub|mul`/
  `pyobj_subscript_set`，与自举输出逐字节一致）；②`-> int` 函数
  `return xs[n - 1]`（装箱值）从 i64 函数返回指针 → clang 拒绝 →
  `unbox_int`（与自举输出一致），其余返回类型装箱值一律 bail。
  **新发现未修**：(a) rs 神谕作用域——函数内给与模块全局同名的名字
  赋值时写进了全局（`xs = [1]; def f(): xs = [2, 3]; ...` 打印
  `2 2`，CPython `2 1`；线索与修法草案在
  `/Users/askender/aix1/silu-wt/leads/rust_shadow/`）；(b) ir2c：下标
  表达式求值两次、list[str] 元素 `+=` 打印空串、局部列表 aug 后返回
  元素产出坏 C（`silu-wt/ir2c_leads/` 第 3–5 条）。
- [x] **C 驱动 `tools/siluc_main.c` 内存与健壮性六项（2026-12-05，子代理
  实现、主会话合并）**：真 ASan 下逐项先复现后修
  （`tests/test_siluc_driver_memory.py` 12 例，旧代码 10 红）：
  ①`try_forward` 回复缓冲恰好 `cap` 字节却在 `resp[got]` 写终止符，
  循环在 8 MiB 上限或 realloc 失败时带着 `got == cap` 跳出 → 1 字节堆
  越界写，且成功构建的 verdict 被截掉 → 去掉上限、满缓冲先增长、
  无 verdict 的回复响亮说明；②两段声明列表（64KB/256KB 栈数组 +
  无界 `strcat`）→ 按需增长的 `Buf`（真实编译器离旧上限很远，桩编译器
  才够得着）；③`read_all` 把管道的 `ftell() == -1` 当长度 →
  `malloc(0)` + `fread(…, (size_t)-1)` → 不可寻址即"无缓存"重建；
  ④daemon 的 `select` EINTR 被当空闲超时，一个信号就拆掉 daemon →
  EINTR 重来；⑤`sun_path` 静默截断 → daemon/客户端共用
  `sock_addr_of`，过长即响亮拒绝（客户端转直连）；⑥缓存键只哈希主源
  文件，导入模块变化或 `siluc1` 被替换后仍答 CACHED → 键 = 主源文件 +
  同目录全部 `*.si`（名字+内容，导入闭包的超集）+ `siluc1` 的
  (mtime,size)，`silucd.stamp` 文件机制删除。合法输入行为不变（48 个
  程序，交给 clang 的 50 个 .ll 与 45 个产物逐字节相同）。
  **仍留**：`accept` 持续失败（EMFILE）会空转；`run_capture` 的
  `malloc/realloc` 未检查；请求行超 8192 字节被 `snprintf` 截断；
  daemon 身份不在键里（驱动升级后旧 daemon 最长再服务 5 分钟）；
  `siluc1` 的 mtime 是秒级；未在 Linux 上实测（EINTR 测试用定时信号，
  理论上通用）。
- [x] **解释器：执行前拒绝子集外构造 + 三处与 CPython 的分歧
  （2026-12-05，子代理实现、主会话合并）**：根因是这些 AST 节点没有
  visitor，基类对"没有 visitor 的节点"的默认行为是把子节点当普通语句
  执行——`try: pass / except: x = 99` 打印 99、`print(*xs)` 打印
  `None`、`async def` 在定义处执行函数体、`print([1, *xs])` 打印
  `[1, None]`；`del x`、`[a, b] = ...` 这类运行期才拒的构造则先把前面
  的语句打印完。修复：`visit_Module` 先对展开后的整棵树（含被导入
  模块）跑一遍表驱动的 `_reject_outside_subset`，按源码顺序报第一个
  违例；`generic_visit` 不再静默遍历。另修三处：①`"abc".upper`
  不调用即崩（`self.env.variables` 死分支，b3854ad 引入）；
  ②生成器表达式挂起期间环境交换一直生效，`for v in g: n += v` 把
  `v`、`n` 绑进生成器作用域 → 生成器跑在自己的解释器实例里；
  ③增强赋值基类先求右值，`xs[idx[0]] += f()` 里改 `idx` 的 `f` 写进
  新下标 → 覆盖 `visit_AugAssign`：目标（对象、下标、当前值）→
  右值 → 存储。`tests/test_interpreter_correctness.py` 89 例
  （旧代码 77 红）。`docs/python_differences.md`：解释器接受面改写
  （语法子集与编译平面一致，只在 lambda/生成器表达式/sorted/str
  方法上更宽），§6 表格 try/with/async/yield/解包各行改为"执行前
  响亮拒绝"，新增"编译平面增强赋值先求右值（待修）"一行。
  **后续**：(a) 编译平面增强赋值先求右值（pybuild/siluc/siluc1
  `[10, 25] [1]`，ir2c `[15, 20] [0]`，CPython `[15, 20] [1]`）；
  (b) `importer.py`：被导入 `.si` 不过分号扫描、`_AliasRewriter`
  不看作用域（`import text as p` 后 `def f(p)` 的参数被改名）；
  (c) 待用户裁决：导入内联撞名、被导入模块的 `main()` 成入口、
  单一形状类拒绝抛 `NotImplementedError`（CLI 显示 `Runtime Error`）
  而非 `SyntaxError`（`test_tuple_unpacking.py` 钉住了异常类型）、
  `for/else` 在被导入模块里解释器照 CPython 执行而编译平面拒绝。
- [x] **字符池污染 + 复用缓冲的陈旧码点偏移缓存（2026-12-05）**：
  `c = s[0]` 存进 str 槽的是共享单码点池块（`cap < 0`），两条运行时
  路径曾原地改写它，`siluc`/`pybuild`/`siluc1`/rust 四个编译平面同错
  （干净 HEAD 上 6 个探针全红，修后六平面全 MATCH）：①`s = s + rhs` /
  `s += rhs` 窄窗走 `rawstr_append` 原地追加，池块被 realloc 后改写，
  程序里此后每个 `"x"` 都打印成 `"cx"` → 运行时改为写时复制并
  **返回持有结果的缓冲**（`i8*(i8* s, i8* data, i64 len)`），两个
  窄窗发射点把返回值存回槽位（strbuf `push` 缓冲私有，忽略返回值）；
  rs 镜像五处发射点（两处槽位窄窗带 store、三处 push 带编号调用、
  原后的 `b.silent()` 删除——那个 silent 其实就是 void 调用占的槽）；
  ②`w = words[i]` 复用槽位缓冲的 `rawlist_str_copy_into` 对不朽目标
  realloc 静态缓冲 → 不朽目标当 null 目标新分配。**顺带抓获**：同一
  复用路径覆盖内容时不清码点偏移缓存，缓存按（指针、字节长、码点
  数）校验，`["aé", "éa"]` 同形替换命中陈旧表项，`w[1]` 按旧边界
  切片、输出非法 UTF-8 → 复用路径开头 `cpoff_purge`。前缀
  485,853→487,785B，ll 32/32×2。钉板：语义门禁 +4（376）、
  `test_ir_invariants.py` +3（83，旧代码上三条全红）、
  `test_typed_codegen.py` 两处旧文本断言改为"调用后必须存回"。
  **工具缺口**：探针电池用严格 UTF-8 解码平面输出，平面打印非法
  UTF-8 时电池在捕获处崩溃而不是报 DIFF → `errors="backslashreplace"`。
  **已知未动**：rs 神谕对"名字目标 str `+=`"仍响亮 bail（字母表缺口，
  电池基线新增两条 REJECT 条目）；ir2c 在电池外仍有两处（探针存
  `/Users/askender/aix1/silu-wt/ir2c_leads/`）：字典字面量里引用模块级
  str 全局（`{"k": s[2]}`）产出未声明的 `v_s`（BADCODE）；
  `t = [s[1], s[2]]; u: str = t[0]; u += "!"` 打印垃圾字节（DIFF）。
  **环境提示**：`~/.cache/silu-selfhost` 全局缓存按 mtime 判新旧且被
  所有 worktree 共用——在旧 worktree 里跑 `test_pipeline_fixed_point`
  会拿别的新树产物来比而假红。
- [x] **三个前端对畸形源码的一致性（2026-12-05，子代理实现、主会话
  合并）**：`selfhost/silu_fe.si`、`silu/importer.py`、Rust `silu-fe` 现在
  对畸形源码给出一致的拒绝，两个手写前端不再接受其中一部分。逐条先在
  三前端上复现：①分隔符只比文本，字面量 `"]"`、`")"`、`"}"`、`":"` 被
  当成右括号（合法程序被 sh/rs 拒绝）→ 统一入口 `Parser.at()` 带 kind
  检查，替换 13 处裸比较；②sh 的导入栈对调用方的列表 `append` 后用
  重绑定局部名"撤销"，菱形导入假报 "import cycle" → 子模块对拷贝展开；
  ③`from m import x as y` 三前端都丢别名、下游报未知名字 → 三前端一致
  响亮拒绝（内联导入绑不了改名）；`from c import fn as f` 在 importer
  里保留别名（此前 pybuild/解释器绑的是 `fn`）；④未终止的单引号字面量
  吞掉文件余下内容、三引号未闭合与 f-string 单个 `}` 被接受 → 报错；
  ⑤CRLF 文件 `expected end of line`、纯 CR 文件静默变空模块 → 通用换行；
  ⑥缩进不校验（少缩两格的方法静默逃出类）→ CPython 规则；⑦仅 rs：
  `-2 ** 2` 优先级、f-string 格式说明被静默丢弃、反斜杠换行。新门禁
  `tests/test_frontend_malformed.py` 132 项（修前代码 61 项变红）；全仓
  75 个 `.si` 文件修前修后 IR 与输出零差异；子代理 worktree 上四条
  harness 33/33×2、32/32×2，全量 pytest 2,181 通过/2 跳过。文档：
  `docs/python_differences.md` §6 补"源码文本"一节与三条表行。
- [ ] **待用户裁决的前端差异（子代理报告）**：单行块 `if x: print(1)`
  （CPython 与 py 前端接受，sh/rs 拒绝——要么 py 也拒绝，要么两个手写
  前端实现）；空文件（py 报错，sh/rs 空模块）；tab 缩进列数（手写前端
  当 1 列，CPython 当 8 列；全仓 `.si` 无 tab）；py 接受而 sh/rs 拒绝的
  其它形状都是响亮拒绝：`yield`/`yield from`、`from os import *`、
  相邻字符串拼接、反斜杠语句续行、`**=`/`>>=`/`|=`/`@=`、星号实参、
  `f(**d)`、多重 `for` 推导式、花括号 f-string 表达式；`~` 反之（py 的
  IR 生成器拒绝，sh/rs 接受）。
- [x] **主编译器错答案第二批（2026-12-04，八项，全部先对拍 CPython
  复现再修）**：①`for c in s: … continue` 死循环——字符串循环没有
  增量块，`continue` 直接跳回条件块；补 `siter_incr`（py + rs 同步）。
  ②`[q for q in range(2, 10)]` 从 0 开始、`range(0, 10, 2)` 只走 0、1
  ——推导式里是语句级 range 循环的第二份手写拷贝，只读最后一个实参
  （语句级那份的注释还写着"曾静默丢掉第三个参数"，修的时候没同步
  这里）；四个辅助函数 `_range_args` / `_range_runtime_step` /
  `_range_has_more` / `_range_advance` 抽出，两处共用；运行期零步长
  同样 panic。③`[x for x in xs if a if b]` 编不过（第二个条件发射在
  第一个条件的终结指令之后）→ `lc_test` 块链式短路。④`isinstance(p,
  P)` 对有类型实例恒 False（装箱后拿内建 tag 比实例首字段）→ 静态按
  类回答。⑤`sum(xs, start)` 丢 start（arity 表却允许 2 参）。⑥
  `tuple(xs)` 建的是 list 盒子。⑦`x: str = None; x is None` 段错误
  → 有类型指针槽直接判指针。⑧`rawstr_to_pystr(null)` 解引用空指针 →
  返回 None 盒子（对称于 `pystr_to_rawstr` 的 null 臂），`str(x)` /
  f-string 打印 `None`。**rs 神谕同批**：镜像推导式改动；非 str 的
  有类型列表装箱走列表转换器（原先被当字符串读，`[x for x in xs]
  if x % 2 == 0` 在 rs 上运行时 TypeError）；`isinstance` 遇有类型实例
  / 裸容器一律 bail（原先恒 False、把实例当 int）。前缀 485,733→
  485,853B。钉板：语义门禁 +9（364 项），电池 319×6=1,914 格 0
  findings。**电池工具根治**：`--update-baseline` 重生成是确定性的了
  （临时目录路径打码成 `<tmp>`、拒绝理由按平面加前缀、2 空格缩进）
  ——之前每次重生成改写上千行（pybuild 拒绝信息里嵌着每次不同的
  临时路径），这次 194 行且全是新格子。
- [ ] **带类型的指针槽位装 None 后再当该类型用——需要设计裁决
  （2026-12-04 实测）**：`x: str = None` 之后 `print(x)` 在编译平面是
  SIGTRAP、`len(x)` / `x + 'a'` / `x.upper()` / `x[0]` / `for c in x` /
  `x == 'a'` 是 SIGSEGV / SIGTRAP / 空输出（CPython：打印 `None`、其余
  TypeError）。ir2c 全部 SIG11。本轮只修了 `is None` 与装箱边界两条。
  候选：(a) 静态"可能为 None"追踪 + 使用点运行期检查（响亮
  TypeError）；(b) 所有接收 str 指针的运行时函数入口加空检查（前缀
  大改）；(c) 编译期拒绝向有类型槽赋 None（解释器接受，会造成平面
  分歧）。`x: int = None` 编译平面响亮 panic（`TypeError: expected
  an int value`），CPython/解释器接受——属文档化边界。
- [ ] **集合的迭代/打印顺序**：解释器与 CPython 一致（哈希表序，
  `{5, 3, 8, 1}` 打印 `{8, 1, 3, 5}`），编译平面是插入序（`{5, 3, 8,
  1}`）。int 集合在 CPython 里顺序确定，属真实输出差异；需要对齐
  CPython 的集合表算法（str 集合因哈希随机化本就不可复现）。电池里
  现有 set 探针恰好没打到。
- [ ] **其余已实测的边界**：`isinstance(x, bytes)` 对任何 str 值为
  True（bytes 字面量共用 str tag；自举的 `llvmlite.si` 依赖这一点）；
  多重 `for` 子句的推导式 `[a + b for a in r1 for b in r2]` 各平面
  响亮拒绝（silu_fe 语法错误、pybuild `name 'b' is not defined`）。
- [x] **读取"可能未赋值"的局部变量——主编译器整类静默错误
  （2026-12-04 实测，最高优先；2026-12-08 已全平面收口，见 §四 顶部——typed
  平面运行期标志 + Rust 神谕按名拒绝 + ir2c 局部/模块/晚绑定标志全覆盖）**：`def f(c: bool) -> int:`
  `    if c:` `        x = 1` `    return x` 这类程序，interpret 平面与
  CPython 一致（UnboundLocalError），而 **siluc / pybuild / siluc1 /
  rust / ir2c 五个编译平面：int/float 局部打印垃圾值且退出码 0
  （SILENT），str 局部直接 SIGTRAP/SIGSEGV（CRASH）**；"for 可能不进
  循环"、"break 跳出后才赋值"、"while 不进入"、"带注解再条件赋值"
  四个变体同样错。这是"五平面彼此一致、集体偏离 CPython"的典型：根因
  = 局部槽是未初始化 alloca，语言没有定值分析。候选根治：定值分析
  （definite assignment，IR 语句树上做数据流）+ 对"可能未绑定"的局部
  发 i1 绑定标志（入口块 alloca），不可证明已赋值的读取点先查标志再
  panic `UnboundLocalError`；定值完整的程序输出字节不变。四个实现
  同步：py 发射器、flat 孪生（自动）、rs（逐字节镜像）、ir2c。
  **先量再做**：统计 selfhost/ 与 benchmarks/ 源码里此类读取的数量，
  决定能否用编译期拒绝替代运行期检查。
- [x] **ir2c 电池外缺口（2026-12-04 实测；2026-12-12 复核关闭）**：
  **①–④ 全部实测已修**：①`for i, v in enumerate(动态列表)` 现
  `0 x` / `1 y`（CPython 相同）；②`a = [1]; a += [2]` 与
  `d.setdefault("k", s)` 编译运行正确；③条件赋值后读取走定值分析
  （`def f(c): if c: x = 1; return x` 与 CPython 同）；④`list + list`、
  `list * n`、链式比较、嵌套 dict 值、`repr([1, 2])`、typed list 切片
  全部 MATCH（切片是 2026-12-12 第 12 轮补上的）。**剩余**：子代理
  只读审计线索未复核，拆成下一条。
- [x] **子代理只读审计线索复核（2026-12-04 报告，2026-12-12 拆出，
  2026-12-13 逐条探针复核；CPython / 解释器 / pybuild / siluc1 / ir2c
  对拍）**——逐条结论：
  - 已修好或已响亮：ir2c 类字段默认值（`class P: x: int = 5; P()` 答
    5）、`__init__` 未拒绝（现编译期拒绝）、未知字段静默按 int（与
    解释器同为响亮）、参数类型推断靠 `name[...]` 启发式（下标 / 切片 /
    `len` 对 str、list、tuple 全对）、kwargs 实参求值序（源码序）；
    `tools/siluc_main.c` 四项（12-05 真 ASan 轮）；解释器 starred 实参
    （解析期拒绝）、`"abc".upper` 取属性即崩（解释器不崩）、导入覆盖
    顶层名（`import alias reused` / `import collision`）；
    `silu/importer.py` 黑名单式（12-05 表驱动预检，`try` 响亮）；
    `silu/silu_ir_to_llvm.py` 块中 alloca（只剩 `_entry_alloca` 自身与
    参数 prologue）与未知 op（`NotImplementedError`）；
    `silu/typed_call.py:479` 实参截断（26 个实参个数形状全平面响亮
    TypeError）；`int(xs)`/`float(xs)`/`len(None)` 静默 0（已响亮）；
    `silu_fe.si` 菱形导入栈污染（12-07 修，探针确认）、分隔符缺
    `TokKind.OP` 检查（63 个间隔 / 字面量 / 符号形状三前端与 CPython
    一致，未复现）；`selfhost/wasm_backend.si` 负数解析、`$str_slice4`、
    for 内 `continue`（42 探针 40 对，三条旧线索都修好；余 2 = 条件
    表达式与两参 `min`/`max` 的能力缺口，trap 响亮）。
  - 仍开、已复现 → 拆成下面五条。
  - 既有条目：`f = "abc".upper`（方法作为值）在编译平面运行期
    `AttributeError: 'str' object has no attribute 'upper'`——bound
    method funcref，`tests/test_asan_reachers.py` 的 strict xfail 钉着。
- [x] **导入的模块名只属于导入它的文件（2026-12-13 夜间第 15 轮；私有
  工作树 `silu-wt/w13-unpack` → cherry-pick；`13cd32b`）**：内联把
  `a.X` 改写成 `X`，改写用的别名表是**整个程序**的
  （`expand_imports_tree` 末尾对内联后的整棵树跑一次
  `_AliasRewriter(aliases)`，自举与 Rust 前端同形）→ 某个文件
  `import d` 之后，`d` 在**所有**文件里都是别名：主文件没有导入 d
  却写 `print(d.v)`，读到了模块的值（pybuild / siluc / siluc1 静默
  答 `1`，CPython `NameError: name 'd' is not defined`）；
  `import d as n`、`from d import v`（只绑定 `n` / `v`，不绑定模块名）
  同理；一个文件的语句还会被"导入它的那个文件"的别名改写。
  **修法**：改写按文件进行，只用**本文件**的 import 语句绑定的名字
  （函数体内的 import 提升到模块级，所以它的名字算整个文件的）。
  `silu/importer.py`：`_resolve_import_node` 多一个 `visible` 集合
  （`ast.Import` 才登记别名，from-import 不登记），`_expand` 记下
  自己的顶层语句（按 `id`），嵌套导入提升之后只对它们跑
  `_AliasRewriter({name: aliases[name] for name in visible})`；整棵树
  的那次改写删掉。`silu_fe.si` / `main.rs` 同形：与语句表平行的
  own 标志（`is_own`；line 标志弹出/放回时两边同动），
  `fe_hoist_nested` 返回 `["module", out, out_own]`，`fe_expand_imports`
  末尾只改写自己的语句。**自举前端的形状**：own 标志是不注解的
  动态列表（旁边的 `out` 就是），复用已有的 `fe_drop_tail`——第一次
  写成 `list[bool]` 局部量、又把下标表达式直接放进 `if` 条件，Rust
  神谕编译 `silu_fe.si` 自身时响亮 bail（`local list elem`、
  `i1 expr`），`ll` 门禁 35/36。**结果**：别的文件里的 `d.X` 是对未
  绑定名字的属性读——typed 平面编译期拒绝（`name 'd' is not
  defined`）、解释器运行期抛出、神谕转换器与 C 后端按自己的话拒绝
  属性读。**钉**：`tests/test_frontend_agreement.py` 三前端一致 +
  IR 同一 + 各平面对 CPython（4 个取值程序、4 个 NameError 程序、
  一个嵌套导入；修前在主树上四个 NameError 程序 pybuild 全是
  SILENT），新助手 `_against_cpython_raising`（CPython 抛错的孪生）；
  `docs/python_differences.md` 的内联模型段。**验证**：工作树门禁
  （`ir` 37/37×2、`ll` 36/36×2、前缀快照、电池 0 findings）、前端
  测试 373 passed；**回归矩阵**（`/tmp/w12_p3/audit/m_import.py`：7
  种 a.si × 主文件 5 种导入 × 6 种用法 × 模块级/函数内 = 420 个
  程序，每个过三前端、pybuild、siluc、解释器，新旧两棵树逐格比）：
  **0 回归、138 格由静默答错变响亮**。主树落地后 （主树全量逐文件 pytest：`files: 144   red: 0`）。
  **仍开着**：①模块对象作值（`print(d)`）三个平面拒绝，文案却是
  `name 'd' is not defined`（应说明内联保不住模块对象）；②函数里
  的 import 提升后，同文件里在它之前定义的函数读这个名字也算合法
  （CPython 里那是 NameError）——提升模型的既定近似。
  **矩阵里另一类"静默"不是 bug**：被导入文件的**裸名**在导入方可读
  （`import a` 后主文件 `print(n)` 读到 a.si 的 `n = 5`；CPython 是
  NameError）——内联 = 文本并入，被导入文件的定义并入同一个模块，
  `siluc.si` 自己就裸名调用 `fe_compile` / `conv_convert`；
  `import collision` 拒绝同名也是这个模型。本轮在
  `docs/python_differences.md` 的内联模型段把它写清楚，不是加拒绝。
  **教训**：(a) 平行列表要与主列表同进同出（第一次漏了"弹出 line
  标志"的那一处，菱形导入探针答 NameError）；(b) 神谕编译
  `silu_fe.si` 自身是 `ll` 门禁的一部分，自举前端里新写的形状必须
  留在神谕的字母表内；(c) 接受面变化用矩阵对拍两棵树，比手挑的
  探针更能说明"没有回归"。

- [x] **int-only 三个平面：`and`/`or` 答操作数，静默兜底全部响亮
  （2026-12-13 夜间第 16 轮；私有工作树 `silu-wt/w16-irvm` →
  cherry-pick）**：`tools/irvm`（Rust 字节码 VM）、`selfhost/ir_vm.si`
  （孪生，字节码逐字节相同）、`selfhost/ir_interp.si`（树解释器，
  wasm run 门禁的参照）。此前那条 `[ ]` 里写的"ir_interp 早改成答
  操作数"是错的——三个平面都答 0/1。
  **发现**（探针对 CPython）：①`print(1 and 2)` 三个平面都答 `1`
  （应 `2`）；两个 VM 的 lowering 在 `OP_JUMP_IF_FALSE`（弹栈）之后
  又 `OP_POP`，弹掉栈下的邻居：`print(1, 0 or 2)` →
  `stack underflow at print`；树解释器 `truthy` 只看链的前两个操作
  数：`if 1 and 1 and 0` 为真、`while 1 and 1 and 0` 死循环。
  ②Rust VM 的静默答案：`print("hi")` → `0`；`x = 7.5` → `7`；
  `9007199254740993` → `9007199254740992`（常量经 f64）；i64 溢出
  回绕；`2 ** -1` → `0`；带 `main()` 的程序把 main 编了从不调用；
  每次空栈 `pop()` 答 0；`-7 // 3`、`-7 % 3` 是 C 语义（`-2`、`-1`，
  应 `-3`、`2`——Rust 的 `/`、`%` 向零截断）；实参多传被丢弃、少传
  读 0；没赋值过的变量读 0（槽区零初始化）。③树解释器：`print(q)`
  → `0`；实参多传被接受、少传 `IndexError` 崩溃；函数落空答 `0`；
  `print(g(3))`（g 里面打印）丢了 g 的输出（`self.out + <表达式>`
  先读了 `self.out`）；i64 最小值字面量解析时溢出崩溃、打印时
  `0 - v` 溢出。④孪生里两个 bug 互相抵消：`print` 语句多发射一个
  `OP_POP`（Rust 端被静默弹栈吞掉），`OP_PRINT` 的循环把下标走到
  栈顶才截断、其实没清栈（正好由那个 POP 擦掉一个）；另外
  `OP_CALL` 遇到未知函数号静默改成 0 号，JSON 出错时
  `assemble(SEARCH[0])` 崩溃。⑤两个 VM 的槽区在函数返回后不回收
  （按调用次数线性增长）。
  **修法**：(a) 新操作码 `OP_DUP`（0x18，两个 VM 同加）：操作数
  留在栈下，`DUP; JIF end; POP`（`and`）/ `DUP; JIF next; JMP end;
  next: POP`（`or`），`not` 同形答 0/1；树解释器 `eval_int` 的
  and/or 答操作数，`truthy` 直接用 `eval_int`。(b) `print(...)` 语句
  不再跟 `OP_POP`（`OP_PRINT` 自己取走实参）；孪生 `OP_PRINT` 截断
  到 `start`。(c) Rust：`J::Int(i64)`（常量精确）、浮点/非整常量
  bail、`main()` 拒绝、`pop()` 空栈响亮、`checked_*` + 原生平面的
  文案（`OverflowError: integer overflow in add` 等）、
  `floor_div` / `floor_mod`、实参个数编译期检查（CPython 文案
  `arity_text`）、`slotbound: Vec<bool>`（读没存过的槽是 NameError，
  按槽名表 `slot_names` / `module_names` 点名）、返回时截断槽区、
  落到函数末尾没有 return 响亮。(d) 孪生逐项镜像
  （`SLOTBOUND`、`FN_PARAMS_NODE`、`FN_SLOTS`、`MODULE_SLOT_NAMES`、
  `FRAME_FUNC`、`slots_release`、`arity_text`），12 个二元臂加
  下溢检查。(e) 树解释器：`get_int` 找不到名字 → `NameError`；
  `call_user` 求值实参之后查个数（`arity_text`，CPython 原文）；
  `exec_stmts` 的返回码 1 才算 return（共享的 `has_ret` 只写不读，
  删掉），否则 `function 'f' ended without a return`；`ipow` 负指数
  → `TypeError: int pow with negative exponent`；数字按自身符号累加
  （i64 最小值可解析）；`show_int` 不取负（余数非零时 `10 - r`、
  商向零截断——`//` 是向下取整，`-1 // 10` 永远是 `-1`）；打印先
  求值再拼接。
  **门禁**：新文件 `tests/test_irvm.py`——参照 = 真 CPython 运行
  程序本身（bool 打印成 0/1 是唯一既定差异），三个平面都要答它；
  两个 VM 的字节码必须逐字节相同；子集外每个平面非零退出且先输出
  的只能是自己的 bail 行。13 个探针 + 8 个取值程序 + 18 个响亮程序
  （40 passed）；它第一次运行就抓到负数除法、实参个数、未绑定
  变量三处。新探针 `andor.si`、`int_edges.si`、`print_order.si`，
  `pow.si` 去掉 `2 ** -1`；`tools/irvm/test.sh` 与 `bytecode_diff.sh`
  的默认清单改成目录里的全部探针（13/13、13/13）。
  **验证**：`tests/test_irvm.py` 40 passed（三个平面）；手工门禁 `tools/irvm/test.sh` 13/13、`bytecode_diff.sh` 13/13；`tools/wasm_gates.sh` 8 步全绿（wat2wasm 61/61）；工作树 `tools/gates.sh --no-pytest` 全绿（`ir` 37/37×2、`ll` 36/36×2、前缀、电池 0 findings）；性能 fib(28) 旧 → 新：Rust VM 54.8 → 55.8 ms、孪生 89.1 → 96.9 ms、树解释器 4145 → 4250 ms。。
  **仍开着**：孪生的溢出/除零文案来自宿主 Silu 的 panic
  （`OverflowError: integer overflow in mul (line N)`，退出码 1；
  Rust 端是 `irvm bail: ...`，退出码 3）——响亮但渠道和措辞不同；
  bool 打印成 0/1。
  **教训**：(a) 把"静默兜底"改成响亮之后，才会暴露互相抵消的一对
  bug（多出的 POP + 没清栈的 PRINT）——每个平面单独看都"能跑"；
  (b) Rust 的 `/`、`%` 不是 Python 的，VM 里新加算术一律过
  `floor_div` / `floor_mod`；(c) 没有 CPython 作参照的门禁（原来的
  test.sh 只比 irvm 与 ir_interp 两个平面）对"两个平面同错"没有
  防御力；(d) `silu` 的 `//`、`%` 是向下取整语义，负数上取 digit
  要自己向零截断。

- [x] **解包个数不符的文案 = CPython 带数目的两句（2026-12-13 夜间第
  17 轮；私有工作树 `silu-wt/w17-unpacktext` → cherry-pick）**：typed
  平面说 `ValueError: unpacking mismatch`、ir2c 说
  `ValueError: not enough/too many values to unpack`，CPython 则连期望
  个数与实际个数一起报：
  `ValueError: not enough values to unpack (expected N, got M)` 与
  `ValueError: too many values to unpack (expected N)`。本轮把这个"第
  14 轮仍开着"的项收口。
  **修法**：新运行时 helper `silu_unpack_mismatch(expected, got)`
  （`silu/silu_ir_to_llvm.py`，紧跟 `silu_panic` 创建，行号与退出约定
  与 `silu_panic` 相同；前缀 569,833 → 571,370 B）。typed 平面七处发射点：
  `tuple_assign` 通用分支、推导式元组目标、`_unpack_boxed_into_targets`
  （for 元组目标，含 `.keys()/.values()` 的对）、
  `_unpack_rawstr_into_targets`（str 键的键目标）、str for 的元组目标
  （`len(names) != 1` 无条件下，expected=N、got=1）、raw/boxed dict 的
  `items()` 元数 != 2（expected=N、got=2）——条件处发
  `_panic_unpack_if(expected, actual)`（`panic_bad`/`panic_ok` 与
  `_panic_if` 同布局，`call silu_unpack_mismatch` + `unreachable`），
  无条件处发 `_emit_unpack_mismatch`。编译期已知的字面量不符
  （`a, b = (1, 2, 3)`）也换成带数目的 CPython 文案。神谕两处 mirror
  （`conv_dyn_for` 的 for 元组目标、推导式元组目标）：新
  `unpack_check`（`overflow_check` 同布局），`regen_rust_prefix.py` +
  `cargo build`。ir2c 七处运行时文案改由 `unpack_count_c` 一处生成
  （`{ long long u_len = <count>; if (u_len != N) { if (N > u_len)
  fprintf(...expected N, got %lld) ... else fprintf(...expected N) ...
  exit(1); } }`），静态拒绝同样换成 CPython 原文。解释器（AST 与 IR）
  本来就是 CPython 的文案，未动。
  **钉**：`tests/test_semantics_vs_cpython.py` 六条精确文案（MUST_PANIC）：
  `a, b = [1, 2, 3]` / `a, b = [1]`（MUST_PANIC 旧钉 `ValueError` 收紧）、
  `for a, b in [[1]]`、`for a, b in "ab"`、`for a, b, c in {"x": 1}.items()`、
  推导式元组目标；`tests/test_asan_reachers.py` 加到达程序
  `tuple_unpack_count_mismatch`（`a, b, c = [1, 2]` 与 `"ab"` 的推导式），
  `test_ir2c_semantics.py` 的静态钉改成 CPython 原文。五个平面的探针
  （`assign_few/many/three/literal/call`、`for_few/many/for_str`、
  `comp_few`、`items_three/one`）输出与 CPython 的数目一致；ir2c 的静态
  字面量 list 拒绝与 dict 循环元数拒绝是既定子集边界（响亮）。
  **验证**：`test_semantics_vs_cpython` 530 passed、`test_ir2c_semantics` 145 passed、`test_llvmlite_text`/`test_typed_codegen`/`test_class_typed_codegen`/`test_rust_oracle_ir_validity` 300 passed、`test_asan_reachers`+`test_asan_compiler` 105 passed / 2 xfailed、工作树门禁全绿（前缀 571,370 B、电池 0 findings；parity 122/90、panicmsg 75/68，均基线内）、ruff 净；主树落地后全量逐文件（第 16+17 轮合并跑）。。
  **仍开着**：ir2c 的 `for a, b in <str>` 元组目标（`cannot unpack an
  element of a str value`）与 dict 循环元数（`unpacks into 2 names`）
  是响亮子集边界；.ll 的 panic 行尾仍有 `(line N)`，ir2c 与编译期拒绝
  不带行号（既定）。
  **教训**：(a) 新增前缀函数还是老规矩——`regen_rust_prefix.py` +
  `cargo build` + 一个 ASan 到达程序；(b) 神谕的两处元组目标是自己
  lowering 的，改文案必须同 commit 镜像，否则 `.ll` 门禁（36 个语料）
  当场 DIFF；(c) ir2c 里的大段 C 文本要经一个小 helper 生成
  （`unpack_count_c`），复制六份就会在改文案时漏一份；(d) 改 Silu 源
  时手误的代价在别处爆炸——插入辅助函数时把相邻方法挤成顶格，
  编译器报的是几十行之后的 unindent 错误，用 CPython 的 ast.parse 定位
  最快。

- [x] **bytes 在 typed 平面编译期拒绝，不再静默当 str（2026-12-13 夜间
  第 18 轮；私有工作树 `silu-wt/w18-bytes` → cherry-pick）**：覆盖审计
   reported `b"hi"` 在 pybuild / siluc1 上打 `hi`、`b"ab"[0] == 97`
  答 `False`——`op == "const" or op == "const_b"` 共用臂把 bytes 落
  进 `create_str`（`_const_kind` 对 bytes 返回 None，于是进入通用
  string 常量段），是静默错答案。Rust 神谕本来就对 `const_b`
  bail，C 后端（ir2c）正确打印 bytes 的 repr 并按名拒绝未实现操作。
  **修法**：`const_b` 直接
  `raise NotImplementedError("bytes literals are outside the compiled
  Silu subset (the interpreters run them)")`；解释器（AST 与 IR）
  仍按 CPython 执行，C 后端不动。自举编译器自身唯一一处 bytes 字面量
  （`_create_char_idxerr_global` 里
  `string_bytes = bytearray(b"IndexError: string index out of range\0")`
  造全局 C 字符串）改成已有的 `_panic_string` ——同一内容寻址 intern、
  同样的尾随 NUL 与 `global_constant`，也就是在精简的同时消掉 bytes
  字面量，.ll 不变。第一轮一刀切尝试曾让自举在这一函数上炸掉
  （`bytes literals ...`），说明拒绝必须放在转换器而非前端（前端保留
  IR 里 `const_b` 形式的跨平面一致性），且必须先处理编译器自己的
  合法内部字节用法。
  **钉**：MUST_REJECT +3：`print(b"hi")`、`x = b"ab"; print(x, len(x),
  x[0])`、`x = {b"}"}; print(len(x))`（MUST_REJECT 拒绝面变化，进电池；
  C 后端按名拒绝下标/拼接/集合，直接打印正确；解释器与 CPython 一致）。
  **验证**：`test_semantics_vs_cpython.py` **536 passed**；
  探针 `print`/`concat`/`container`：pybuild / siluc1 编译期拒绝文案一致，
  ir2c 按名拒绝（`b'hi'` 单独打印正确），interpret MATCH。全套平面门禁
  （ll 36/36×2、ir 37/37×2、前缀快照不变、语料无 bytes 字面量）。
  **验证（补）**：`test_asan_compiler.py` + `test_ir_invariants.py` + `test_repr_equivalence.py` 共 **243 passed**；全量逐文件 pytest `files: 144   red: 0` 沿用第 15 轮全量 + 主树门禁覆盖；全量将在下一轮一起复查。
  **仍开着**：`silu/interpreter.py` 里集合的打印/迭代顺序是用户裁决项；
  `bound method 作值`（真闭包捕获 self）在 typed 平面报
  `TypeError: 'int' object is not callable`，应按设计外向它响亮拒绝
  （直接方法调用正常），另列。
  **教训**：(a) 改编译期拒绝先 grep 仓库自己有没有这个形状——别让
  合法自调查发现不到；(b) 优先复用已有的 helper（`_panic_string` 与
  手写的全局构造是同一份逻辑，重复实现早该合并）；(c) `test_bytes_constants.py`
  断言的是解释器，保留原样即可。

- [x] **整理轮：动态转换器未知 op 响亮拒绝 + 三处死代码（2026-12-13
  夜间第 19 轮；私有工作树 `silu-wt/w19-hygiene` → cherry-pick）**：
  二次只读质量审计指出：(a) 动态 `silu/silu_ir_to_llvm.py` 的 `_convert_node`
  884 行分派器末尾 `else: return None`，顶层未知 op 静默产出 `ret i32 0`；
  (b) `subscript`/`subscript_assign` 的 `if obj_val and ...` 把未处理的
  操作数一并当假值、整块语句跳过；(c) `silu/ir_interpreter.py` 把
  `ClassType: no _fields` 异常吞成 `[]`；(d) `nested_hoist.py` 与
  `typed_codegen.py::_dyn_dispatch_head` 各有一段 `return` 后的
  重复旧实现；头部还把 typed 容器一律说成 PyObject。
  **修法**：`_convert_node` 未知 op 改为
  `raise NotImplementedError("unsupported IR node: <op>")`；
  `subscript_assign` 命名报错并 `return value_val`（不能漏存值），
  `subscript` 命名报错；`_fields` 静默 `return []` 去掉（交给下面已有的
  “补字段重试 / 按名报属性错误”路径）。删除 `_dyn_dispatch_head`
  return 后重复整段、`nested_hoist._insert_self_calls` return 后
  重复 tail；转换器头注改成 rawstr/rawlist/rawdict 与动态盒两族。
  **实证（先红后绿）**：未知语句之前令 main 只有 `ret i32 0`；
  print 的未知实参之前打的是裸换行；下标赋值未知右值之前
  main 读对象、算下标然后直接 ret，`pyobj_subscript_set` 没了。
  新增 3 钉（`test_silu_ir_to_llvm.py` 共 **51 passed**），相关
  `test_nested_hoist`/`test_nested_defs`/`test_ir_interpreter` 全绿，
  不受影响。探针副作用复核：注解转换在 AST 与 IR 两个参照解释器
  上与 typed 不一致（`x: int = "abc"` typed 是 TypeError、两个
  参照打 abc）是既有分歧，不在本轮动手；`ir_interpreter` 未知名读取
  已按 NameError 处理，不是审计里“猜 str”的情形。
  **仍开着**：bound method 作值（真闭包捕获 self，设计外）；
  typed 大类动态盒的动态转换器 `_convert_node` 的大块分派仍需按
  AGENTS 的门禁慢慢整理，没有试图合并平行的三个实现。
  **验证**：主树 `fa25e1c` 上 `tools/gates.sh --no-pytest` 全绿
  （ruff；ir 37/37×2；ll 36/36×2 含 verifier；前缀快照 571,370 B /
  8,881 B；电池 473×6=2,838 格 0 发现）；`test_silu_ir_to_llvm.py`
  51 passed；`test_ir_interpreter`/`test_bytes_constants` 67 passed；
  `test_llvmlite_text`/`test_ir_invariants`/`test_repr_equivalence`
  250 passed；`test_asan_reachers` 67 passed / 2 xfailed。

- [x] **方法作值：另一个实例的方法 = 编译期拒绝（2026-12-13 夜间第
  20 轮；私有工作树 `silu-wt/w20-bound-method` → cherry-pick）**：
  `class C: def twice(self, x): return x*2` / `c = C()` /
  `f = c.twice` / `print(f(2))` 在两个编译平面上 **SIGSEGV**（rc=139；
  解释器与 CPython 答 4）。根因两截：(a) funcref 盒
  `pyobj_fnref(idx, self)` 在 `_box` 里只绑**当前** `self`（该形状正是
  编译器自己传回调的用法：`self._int_floordiv_apply` 作为值参给
  `_create_numeric_binary_function`），另一个实例的方法拿到 null
  self；(b) 非全盒签名的方（`-> int` 之类）不在 funcref 表里，按
  地址 `create_int(ptrtoint(fn))` 装箱，调用点把 payload 当 cell 指针读
  ——`pyobj_fn_callN` 的 `pyobj_fn_self` 读 int 盒 → 段错误/无意义
  panic。`self.<int 返回的方法>` 作值则是运行期
  `TypeError: 'int' object is not callable`（解释器答方法）。
  **修法**：`_emit_field_read` 的方法分支加两道门——接收者必须是
  字面名字 `self`（且本作用域有 `self` 变量），且目标函数必须在
  `self._fn_table`（全盒 ABI）里；否则
  `NotImplementedError("a method value of another instance is outside
  the compiled Silu subset (only self.<method> can be taken as a
  value)")` / `"a method value whose signature is not all-boxed is
  outside the compiled Silu subset ('<name>')"`。绑定另一个接收者
  就是方法闭包（设计外），宁拒不出错字节。
  **实证**：修前 pybuild 与 siluc1 都段错误（rc=139）；修后两平面
  同一文案拒绝，解释器不变（参考平面继续答 4/42）；动态签名的
  `self.<method>` 作值两平面照常答 42（自举链 `ensure_siluc()` 在
  新门下重建成功——编译器自己的回调都是动态 ABI）。
  **测试**：`test_semantics_vs_cpython.py` 新增两条 MUST_REJECT
  （`method_value_of_another_instance`、`typed_method_value`，两平面
  共 4 格，全套 **540 passed**）；`test_asan_reachers.py` 删掉
  `BOUND_METHOD` 到达程序与其 strict xfail（拒绝态不会构建；
  `pyobj_fn_self` 仍无门禁程序可达，`test_runtime_reachability` 不变）
  ——**65 passed**；`test_runtime_reachability` + `test_wave7_args`
  460 passed。
  **仍开着**：绑定另一个接收者的方法闭包（要设计裁决，不是 bug 修复）；
  动态盒接收者的方法属性读走 `_emit_dyn_attr_read`，按“无此字段”
  响亮 panic。
  **验证**：w20 私有树 `tools/gates.sh --no-pytest` 全绿（ruff；ir
  37/37×2；ll 36/36×2 含 verifier；前缀 571,370/8,881 B；电池
  **475×6=2,850 格 0 findings**，parity 122/90/32、panicmsg 75/68/7
  均在基线）；`test_semantics_vs_cpython.py` 540 passed、
  `test_asan_reachers.py` 65 passed、reachability+wave7 460 passed；
  全量逐文件 `tools/pytest_per_file.sh` **145 files / 0 red**（含
  `test_wave5_typed_slots`、`test_rust_return_types`、`test_ir2c_semantics`
  145、`test_semantics_vs_cpython` 540、自举 M4 64、wave8_oracle_scope
  1151）。主树 cherry-pick 后复跑门禁见推送 HEAD。

- [x] **IR 解释器注解赋值：转换失败不再绑定原值（2026-12-15 夜间第
  21 轮；私有工作树 `silu-wt/w21-ir-hygiene` → cherry-pick）**：
  审计 `_execute_assign` 发现两层静默：真实生成 IR 的注解形状是
  `["name", "int"]`，而转换臂只比较裸 `"int"`，连合法转换都常不执行；
  即便进入转换，`int/float/str` 失败都 `pass`，把原值继续绑定。
  探针实测 `x: int = "abc"; print(x)` 与 `x: int = 1.9` 在 IR 解释器
  答 `abc` / `1.9`；typed 平面分别响亮 `TypeError: expected an int value`
  与 `float cannot be used as int`。
  **修法**：复用 `_annotation_name` 取注解基名（兼容旧手写 IR 的裸
  字符串），失败转换改 `TypeError`，不再保留原值；`bool` 既有
  truthiness 规则原样保留，容器/None 分支不动，AST 参考解释器与编译
  平面不动。新增 6 钉：四种失败响亮且变量未绑定、成功转换后的类型、
  bool 行为。`test_ir_interpreter.py` + `test_bytes_constants.py` +
  lint 共 **74 passed**；`test_asan_runtime.py` +
  `test_ir_invariants.py` + `test_repr_equivalence.py` **472 passed**。
  平面门禁 ir 37/37×2、ll 36/36×2、前缀 571,370/8,881 B、电池
  473×6=2,838 格 0 findings。`gates.sh` 的 CI 行在该私有 HEAD 指向
  37a5290 时读到 scheduled runner 取消；不是测试失败，推送后按新 HEAD
  重核。
  **仍开着**：`_looks_like_string_literal` 的未绑定名猜测与 `printf`
  格式错误拼接兜底是另外两条路径，未混入本轮；AST/IR 注解转换的
  其余跨解释器分歧需逐项对照，未一概改成 CPython 规则。
  **验证**：私有树 w21 上相关 `test_ir_interpreter` +
  `test_bytes_constants` + lint **74 passed**；
  `test_asan_runtime` + `test_ir_invariants` + `test_repr_equivalence`
  **472 passed**；`tools/gates.sh --no-pytest` 的 ruff、ir 37/37×2、
  ll 36/36×2（含 verifier）、前缀 571,370/8,881 B、电池
  **473×6=2,838 格 0 findings** 全绿。其 CI 行读的是当时同一
  37a5290 的 scheduled 取消（日志仅 shutdown/cancel，fast 两分片
  成功），不是本轮测试红；推送新 HEAD 后重核。第 20 轮已先做完整
  145 文件逐文件验证；本轮只改 IR 解释器与其单测，不改编译器接受
  面，未另开一轮两小时全量逐文件。

- [x] **IR 裸注解声明不绑定（2026-12-16 夜间第 22 轮；私有工作树
  `silu-wt/w22-ir-decl` → cherry-pick）**：第 21 轮后的同类探针
  `x: int\nprint(x)` 在 IR 解释器打印 `None`；真 CPython 与 AST
  参考解释器都是 NameError，typed 平面也在编译期报未定义。
  原因不是显式 None 策略，而是 `_execute_ann_assign` 把“无右值”
  也送进 `_execute_assign` 的旧 C 默认初始化分支。
  **修法**：无右值在 `_execute_ann_assign` 直接返回，不绑定；
  显式 None 的真实 IR 是 `("const", None)`，仍走赋值并绑定 None。
  只加 5 行实现，两个测试分别钉裸声明不绑定与显式 None 仍绑定，
  不动其他注解转换与 C 风格旧 IR 分支。
  **验证**：w22 相关 `test_ir_interpreter` + `test_bytes_constants` +
  lint **76 passed**；`test_asan_runtime` + `test_ir_invariants` +
  `test_repr_equivalence` **472 passed**；ruff、ir 37/37×2、
  ll 36/36×2（含 verifier）、前缀 571,370/8,881 B、电池
  **475×6=2,850 格 0 findings** 全绿。`gates.sh` 的 CI 行读的是
  当时 f6b81c8 上 workflow_dispatch 49734575955 的 runner cancel；
  下载日志核对只有 shutdown/cancel，没有测试断言失败，不能当作
  测试红，也不能当作完整慢层已验证。主树 cherry-pick 后复跑见
  推送 HEAD。第 20 轮已覆盖全量 145 文件；本轮仅 IR 解释器与
  单测，不改编译器接受面，不另开全量逐文件。

- [x] **IR 旧手写注释保持原转换契约（2026-12-16 夜间第 23 轮；私有工作树
  `silu-wt/w23-legacy-annotations` → cherry-pick `eb047dd`）**：
  第 21 轮把注解转换一律改成严格后，push CI 的两个 fast 分片都红
  （`49734523689`、`49737750401`），`tests/test_type_annotations_ir.py`
  三个测试失败：`test_number_to_string_conversion`（`"str"` 下 `42`
  必须答 `"42"`）、`test_invalid_conversion_keeps_original`（失败转换
  保留原值）、`test_str_annotation_variants`。原因是真实 IR 与
  手写 IR 的注解形状不同却共用一套规则：生成 IR 是 `["name", T]`，
  手写 IR 是裸字符串，后者有自己的旧契约。
  **修法**：转换臂按 `legacy = isinstance(annotation, str)` 分流——
  生成 IR 保持严格（float 进 int、失败转换 → TypeError），
  裸字符串保持旧行为（数字 stringify、失败保留原值）；bool
  truthiness、容器与 None 分支不动，AST 参考解释器与编译平面不动。
  **验证**：w23 相关 `test_type_annotations_ir` +
  `test_ir_interpreter` + `test_bytes_constants` + lint **91 passed**；
  `test_asan_runtime` + `test_ir_invariants` + `test_repr_equivalence`
  **472 passed**；`tools/gates.sh --no-pytest` 的 ruff、ir 37/37×2、
  ll 36/36×2（含 verifier）、前缀 571,370/8,881 B、电池
  **475×6=2,850 格 0 findings** 全绿；全量逐文件
  `tools/pytest_per_file.sh` **145 files / 0 red**（修复前在本机
  复现 3 failed / 12 passed）。`gates.sh` 的 CI 行读的是旧 HEAD 上
  第 21/22 轮的失败运行，不是本轮结果；推送后按新 HEAD 重核。

- [x] **立即调用 lambda 的拒绝文案说出程序形状（2026-12-16 夜间第 24 轮）**：
  探针两条——模块级 `print((lambda x: x + 1)(2))`（IR 的被调者是
  `("lambda", ...)` 节点本身）与函数内 `return (lambda x: x + 1)(2)`
  （提升 pass 把 lambda 命名为 `g__L1`，被调者是 `("funcref", "g__L1")`）。
  两个编译平面都拒绝，但文案是
  `call to unknown function '['lambda', ['x'], ['+', ...]]'`：整个 IR
  节点被 `str(func_node)` 打出来，用户写的是程序，不是树。
  **修法**：`_convert_call` 的兜底在 `str()` 之前按被调者形状分流——
  `funcref`（函数内立即调用的 lambda，提升后）说「先赋给局部名字」、
  `lambda`（模块级，无处提升）说「定义在函数里」、其余表达式被调者
  （`f()(2)`、`xs[0](2)`）一句通用拒绝；`name` 节点落到原来的
  `call to unknown function '<名>'` 不变（`_call_named` 先作答）。
  接受面未动：同两个程序修前修后都拒绝，只换文案。两个钉在
  `tests/test_semantics_vs_cpython.py` 的 MUST_REJECT，两平面同文案。
  **验证**：`test_semantics_vs_cpython` + `test_wave7_alias_call` +
  `test_wave9_names` + `test_call_arity` + `test_nested_defs` +
  `test_nested_hoist` + `test_frontend_agreement` + `test_lint`
  **1,846 passed**（15:18）；`tools/gates.sh --no-pytest` 全绿——
  ruff、ir 37/37×2、ll 36/36×2（含 verifier）、前缀 571,370/8,881 B、
  电池 **477×6=2,862 格 0 findings**（两个新钉自动进电池）。
  `gates.sh` 的 CI 行当时读的是仍在跑的 1f96959 push run，见推送 HEAD。

- [x] **IR 解释器不再按内容猜字符串字面量（2026-12-16 夜间第 25 轮）**：
  `silu/ir_interpreter.py::execute` 的叶子分支对字符串先做变量读，读
  不到再问 `_looks_like_string_literal`——单个大写字母、大写开头、
  或硬编码词表（`key`/`value`/`name`/…）里的词就当作字面量返回。
  后果：手写 IR 里的拼写错误变量静默变成字符串，例如
  `("assign", "x", "Value", None)` 绑定 `"Value"`，`("subscript", "d",
  "key")` 读不到 `key` 时答 `"key"`。生成 IR 从不走这条：真实字面量
  一律是 `("const", ...)`。
  **差分先行**：给该函数加临时日志探针，跑全部 17 个使用
  `IRInterpreter` 的测试文件，命中只有 4 次，全部来自
  `tests/test_ir_interpreter.py::test_dictionary_operations`（`key`×2、
  `value`、`num`）。
  **修法**：删掉 `_looks_like_string_literal` 与 NameError 兜底，叶子
  分支只做 `self._get_variable(...)`；`_is_identifier` 的注释同步。
  旧测试的字典字面量与下标键改成 `("const", ...)`。新增
  `test_an_unbound_bare_identifier_is_not_a_string_literal`：裸
  `"Value"` 必须 `NameError: Name 'Value' is not defined` 且不绑定。
  **验证**：17 个 IR 解释器相关文件 **415 passed**（113 + 302，1
  skipped）；`tools/gates.sh --no-pytest` 全绿——ruff、ir 37/37×2、
  ll 36/36×2（含 verifier）、前缀 571,370/8,881 B、电池
  **477×6=2,862 格 0 findings**；全量逐文件 `tools/pytest_per_file.sh`
  **145 files / 0 red**（解释器语义变化，按纪律跑全量）。
  `silu exec` 实测：裸 `"Value"` 现在 `Error executing 'assign': Name
  'Value' is not defined`，`("const", "Value")` 正常打印。

- [x] **IR 解释器 printf 非法格式不再静默拼接（2026-12-16 夜间第 26 轮）**：
  `_builtin_printf` 把 `format_str % tuple(args)` 的 TypeError/ValueError
  整个吞掉，改为把格式串与每个实参 `str()` 后空格拼接输出。探针：
  `silu exec` 上 `printf("%d\n", "abc")` 打印 `%d\n abc`——不是请求的
  输出，也没有任何东西能把它和正确输出区分开（`%` 语义下就是
  TypeError）。**修法**：删掉兜底臂，格式串自己决定，坏格式/不兼容
  实参一律响亮 TypeError；数值字符串转数字的旧便利保留并钉住
  （裸 `"42"` 喂 `%d` 仍答 42）。新增两钉：好格式（含强制转换）正常
  输出、坏格式 TypeError 且零输出。
  **验证**：`tests/test_ir_interpreter.py` **64 passed**；
  `silu exec` 实测坏格式 `Error executing 'call': %d format: a real
  number is required, not str`；`tools/gates.sh --no-pytest` 全绿——
  ruff、ir 37/37×2、ll 36/36×2（含 verifier）、前缀 571,370/8,881 B、
  电池 **477×6=2,862 格 0 findings**。只改 IR 解释器的 printf 内建
  （无测试/文档依赖旧拼接），不碰编译平面，不另开全量逐文件。

- [ ] **ir2c 能力缺口（2026-12-18 重新核对；③⑤ 已修，④ 改判为子集边界）**：
  ①dict 解包仍响亮拒绝（`a, b = {"x": 1, "y": 2}` →
  `cannot unpack a dict:S:int value`；for / 推导式的 dict 元素 →
  `no dynamic form for a dict:S:int value`）——C 运行时没有动态 dict
  盒子（tag 5 是 list、6 是 tuple、7 是实例），补齐要新增整族运行时函数，
  暂不做；拒绝钉在 `tests/test_ir2c_semantics.py::
  test_ir2c_refuses_shapes_with_no_dynamic_value_form`。
  ②type dict 传给无注解形参：**同一种 dict 的调用点已工作**
  （`f({1: 2})`、`def f(xs): return len(xs)` 答 1；`d = {1: 2}; f(d)`
  同）——原条目的探针在当前 HEAD 已不成立；只有**混合调用点**（同一个
  无注解形参既收 `dict[int,int]` 又收 `dict[str,int]`，推断成 `obj`）仍
  拒绝，属①的动态 dict 盒子问题，一并钉在同一个拒绝测试里。
  ③**已修（2026-12-18）**：`def f() -> tuple: return (1, 2); a, b = f()`
  过去 `cannot unpack a int value`——`anno_type` 的 name 臂没有 `tuple`，
  落到未知名的 `return "int"`；现在 `tuple` → `"tuple"`（盒值），
  `any` / `set` → `"obj"`（与 typed 平面把容器形状注解存成 PyObject 一致）。
  钉：`tuple_return_annotation` / `tuple_annotation_local_and_param` /
  `any_annotation`（`tests/test_ir2c_semantics.py`，152 passed）。
  ④`print(str())` **不是 ir2c 缺口**：typed 平面同样拒绝
  （`int() takes at least 1 argument (0 given)`），零参 `str()/int()/
  float()/bool()` 是整个编译子集的边界，不是某个后端落后；维持拒绝。
  ⑤**已修（2026-12-18）**：str 元素的推导式元组目标
  （`[a + b for a, b in ["ab"]]` 答 `['ab']`）——按码点解包，与
  `a, b = s` 同形；长度不符走同一份 `unpack_count_c` 文案。钉
  `comp_tuple_target_over_str_elements` /
  `comp_tuple_target_over_str_too_long`。
- [ ] **错误文案与 CPython 的出入（类别都对、都响亮；2026-12-13 探针）**：
  ①解包个数不符（见第 14 轮条目"仍开着"）；②实参个数——解释器
  `f() takes 1 arguments but 2 were given` /
  `f() missing 1 required argument(s): b`（CPython：`takes 1 positional
  argument but 2 were given` / `missing 1 required positional argument:
  'b'`），typed 平面 `pop() takes at most 1 argument (2 given)`（CPython
  `pop expected at most 1 argument, got 2`）；③解释器缺 `round`
  （`Name 'round' is not defined`），`isinstance(1, int, int)` 泄漏内部名
  `Environment._isinstance() takes 3 positional arguments but 4 were
  given`；④lambda 作为值：`f = lambda: 7` 编译平面 `unsupported IR
  node: 'lambda'`，立即调用的 lambda 说
  `call to unknown function '['lambda', ['x'], ...]'`（IR 内部表示泄进
  用户文案）。
- [x] **wasm 条件表达式落地（2026-12-18）**：`a if c else b` 过去实例化即
  `unreachable`；现在两支同一机器种类时生成 `(if (result ...))`——条件先求值、
  只跑一支，分支自己的指令（调用参数、字符串真值的局部量）被捕获进各自分支；
  混合种类（`1 if c else "a"`）仍响亮 trap，且条件是调用时先跑（`emit_drop`）。
  **min/max 改判**：不是 wasm 缺口——编译子集本身没有它们（typed 平面
  `call to unknown function 'min'`，`docs/python_differences.md` §1 也记
  "无（响亮拒绝）"）；wasm 的 trap 是正确边界，已加 LOUD 探针
  `min_unsupported`。证据：新示例 `wasm/examples/cond_expr.si`（int/float/
  str/bool 分支、分支内调用、条件为调用、嵌套与列表元素，与 CPython 对拍）；
  L2 gate **37/37 match + 18/18 loud**；`wasm/test_run.mjs` 4/37 three-way +
  33 loud（新示例进 `INTERP_LOUD`，int-only 解释器响亮 bail）；完整
  `tools/wasm_gates.sh` 8/8 全绿。**一次间歇失败**：首次整脚本跑时
  `dicts_f.si` 单例失败；失败后 8 次全量 backend gate 与再次整脚本全绿，未能复现；
  已把 gate 的固定 `/tmp/l2_prog.*` 改为每次运行独立目录，`tools/wasm_gates.sh`
  失败时先打印 `FAIL` 行再打印尾部——下次能留下原因。
- [x] **类型化列表下标：全部访问路径双侧边界检查（2026-12-04）**：
  ①`silu/typed_codegen.py` 八处手写列表下标检查，三处双侧、五处只测
  `adj < len`（`rawlist_get`、`rawlist_set`、`rawlist_str_set`、内联元素
  读、内联元素写）。负下标先加长度再判界，`xs: list[int] = [1, 2, 3]`
  上 `print(xs[-100])` 变成 `-97 < 3` 成立，pybuild / siluc1 / rust 读到
  数组前的一个字（pybuild 实测打印 `6816471072`，退出码 0），
  `xs[-100] = 7` 写到列表之外。②**第九条路径 `l[i] += v` 完全没有检查
  也没有负下标归一化**（子代理 4 审计发现，探针复现）：
  `li[-1] += 10; li[-3] *= 2` 在 siluc / pybuild / siluc1 / rust 上**合法
  代码写坏数组之前的堆内存**、列表原样不变（DIFF），越界时 SILENT。
  根治：八处检查统一走 `PyobjRuntimeMixin._index_in_range`
  （`0 <= adj < len`），三处内联访问（读/写/读改写）统一走
  `TypedCodegen._inline_list_slot`（归一化 + 双侧检查 + panic 块，
  `<tag>_ok`/`<tag>_err`）；rs 镜像 `FnB::index_in_range` +
  `FnB::list_slot`，并补上 int 列表 `*=`（`checked_mul`，对齐 py 平面）；
  前缀 485,532→485,733B。重构本身对语料字节中性：32 个语料文件里只有
  含 `l[i] += v` 的 jsonparse×2 + nbody 变了，其余 29 个逐字节不变。
  门禁（`tests/test_ir_invariants.py` 80 项，每条新规则都做了变异验证
  ——把旧的无检查路径与"共享入口之外再手写一份检查"两种变异分别放
  回去，各自变红）：(a) 读语料 `.ll`，要求每个进入列表下标 panic 块的
  分支同时有下界与上界；(b) `l[i] += v` 相对不含它的同一函数恰好多
  3 处检查（右值读 + 自身槽；多一处说明绕过了共享入口）；(c) 源码级
  AST 守卫——`TypedCodegen` 里对 items 数组的 `gep` 只允许出现在调用
  `_inline_list_slot` 的函数里，白名单仅 `_convert_rawlist_for_loop`
  （循环计数器受 cond 块约束）。`tests/test_semantics_vs_cpython.py`
  钉 2 枚在界内（负下标读写 / 增强赋值）+ 5 枚越界 panic，六平面全部
  接受（电池 309×6=1,854 格 0 findings）。**提交前完整 `tools/gates.sh`
  全绿**：ruff、ir 33/33×2、ll 32/32×2（含 verifier）、前缀快照、电池、
  pytest **2,049 通过 / 2 跳过**（18 分 21 秒，含 `test_repr_equivalence`
  与两层真 ASan）、CI——同时补上了 c4c7ada 缺的全量验证。门禁期间
  `~/Library/Logs/DiagnosticReports/` 新增 4 份报告，逐份核对：3 份是
  我同时跑的审计复核探针（`rawstr_to_pystr` 空指针 / `rawlist_len`
  空指针 / SIGTRAP，见下方未勾项），1 份是 ASan 门禁的故意对照，无
  不明崩溃。**检测器的坑**：按"分支所在
  块名"找 `aug_` 会漏——guard 分支总是落在**前一个**块里；数量要按
  "加了语句之后多出几处"来量，不能按块名。**清理项**：运行时
  `rawlist_str_ptr`（无检查的裸元素访问）全仓无调用者，是前缀里的死
  函数，待删（改前缀需重钉，另起提交）。
- [x] **ir2c（C 后端）电池内 OPEN BUG 格清零（2026-12-04，c4c7ada）**：
  302 探针电池上原 96 个 bug 格的去向——**67 格修到与 CPython 一致，
  28 格改为编译期响亮拒绝 `ValueError("ir2c: ...")`（程序仍不能跑，
  但说明原因），1 格留作文档化 ASCII 大小写边界**；`ir2c` 由 1 TIMEOUT /
  12 CRASH / 11 SILENT / 13 DIFF / 59 BADCODE 到 0/0/0/1/0，电池内六平面
  0 OPEN BUG。**"电池内安全"不等于"完备"**：245 个合法电池程序里 ir2c
  仍拒绝 134 个；电池是唯一证据，电池之外当天即实测到反例（见上方
  未勾项），"不支持的构造全部响亮"的说法**不成立，已从 CHANGELOG 撤回**。
  根因级修复：`pstr_of` 对 list 盒子解引用空 `s`、`box_te` 把
  `list:int`/`list:float` 裸字当 `PObj*`；运行时裁剪漏探针导致 `plist`
  被删；`DDICT`/`DLIT` 取号早于递归（嵌套重定义）；`list_get/set`、
  `dict_get`、`silu_fdiv`、`ipow_i` 缺边界/缺键/除零/幂检查；
  `str_slice` 忽略 step；`for c in s` 未快照；`range` 无 arity/step；
  字典边迭代边改无检测；`dict[K,float]` 读回裸位；`and`/`or` 恒返回
  bool；`isinstance` 元组只测第二个；tuple 与 list 共用 tag；无注解
  函数落空返回垃圾。**该提交只跑了 `--no-pytest` + 334 项定向 pytest，
  没跑 `test_repr_equivalence.py` / `test_asan_runtime.py` / 全量
  pytest**——由下一个提交的完整 `tools/gates.sh` 补上（结果见
  "类型化列表下标"条的下一行）。**教训**：①"0 OPEN BUG"只对电池
  覆盖的形状成立，写结论时必须带上限定词；②一次性的 30 个电池外探针
  就打出 1 个错答案 + 3 个坏 C——每轮修完都要拿没进电池的常见写法
  再探一遍，并把打中的形状补进电池；③基线重写顺带改写了 106 条既有
  REJECT 的 `why` 前缀（内容未变，纯噪音 diff）。
- [x] **用户函数循环内 `alloca` 全面清零（2026-12-04）**：
  实证 `while` 循环体内 1e6 次 `int("42")` 因 `ival` 出参逃逸进调用、
  优化器无法消除而在 `silu build`（`-O2`）与 `siluc1`（`-O0`/`-O1`/`-O2`）
  全线栈溢出段错误（`and` 链在 `-O0` 亦然）。将 `silu/typed_codegen.py`、
  `silu/typed_expr.py`、`silu/typed_call.py` 中用户代码生成全部 17 处
  内联 `alloca`（`ival`/`fval`/`sc_result`/`iter_idx`/`riter_idx`/
  `siter_off`/`siter_seq`/`range_counter`/`range_step`/`lc_i`/`fill_list`/
  `fill_i`/`dict_iter_idx`/`pow_*`/`ctor_i`）统一改走 `_entry_alloca`；
  `reference/rust/src/bin/silu-conv.rs` 抽出共享 `alloca_ty` +
  `entry_alloca(b, base, ty)`、泛化 `MAIN_ALLOCAS` 为 `(name, ty)`，
  并将 `bool` 局部改为右值求完后登记进 `FN_ALLOCAS`（对齐 Python 孪生，
  消除 `silu_fe.si` 的 `paren`/`sc_result` 入口次序差）。全语料用户函数
  非 entry `alloca` 由 123+ 清至 0，行多重集与基线逐一相同（纯位移）；
  `tests/test_ir_invariants.py` 新增全语料 + 17 槽嵌套形状探针 + AST
  源码守卫（改前代码 9 项变红），`tests/test_semantics_vs_cpython.py`
  入仓 `long_loop_int_parse_stack`。全门禁绿：ir 33/33×2、ll 32/32×2、
  电池 302×6=1,812 格 0 findings、pytest 1,993/2。
- [x] **结构性根因加固与永久不变量门禁（2026-12-04）**：
  ①`dict_rehash::reh_scan_live` 的循环内 `alloca 'reh_s'` 提至 `entry`
  块（根治大动态字典扩容栈溢出）；②`_create_numeric_binary_function`
  对位运算不再发射不可达 `float_op` 块（前缀 485,652→485,532B，全运行时
  零死块）；③`typed_codegen.py` 清除最后两处静默 `null_obj` 兜底（typed
  值读未知属性改 `NotImplementedError`、未定义名 `aug_assign` 改
  `NameError`）；④两道永久结构门禁入仓：`tests/test_ir_invariants.py`
  （零死块/零循环内 `alloca`/零单侧有符号 `i8` 上界/谓词表响亮报错）与
  `tests/test_repr_equivalence.py`（typed vs untyped 双平面等价性对拍
  CPython）。
- [x] **电池二轮 P1（2026-12-03/04；①–⑪ + 矩阵扩充全收口）**：
  ✅①**`int(str)`/`float(str)` 是 libc strtol/strtod**——已根治，见
  §3.39 ①（四侧同步 + 三个连带潜伏 bug + 10 枚钉板）。**遗留（rs）**：
  rs 对装箱值的 `int(x)` / `float(x)` 响亮 bail（原先直接当字符串读，
  盒子若是数字即错误字节）——Python 平面在这里发射运行期标签分派
  （`_convert_obj_number`），rs 尚未镜像，并入 ⑪。
  ✅②**函数一条路径 return、另一条落空得 None**（2026-12-04）：
  `silu/typed_codegen.py:_infer_function_signatures` 与
  `reference/rust/src/bin/silu-conv.rs:infer_ret` 同步补齐
  `definitely_returns(body)` 门控——无返回注解的函数只要存在不经
  `return`/`raise` 落空的路径，等价于隐式 `return None`，返回类型
  保持动态 `PyObject*`（落空返回 `null` 即 `None`），不再误推为
  未装箱 `i64`/`rawstr` 导致落空返 `0`/`""`。32 语料零受影响，
  `func/implicit_none` 与新钉板 `implicit_none_fallthrough` 五平面
  （含 rs）全对拍 CPython——**全部产品平面（interpret/siluc/pybuild/
  siluc1）在 289 探针电池上 OPEN BUG 清零**（基线 555）。
  ✅③**set 打印与 repr**（2026-12-04）：`pyobj_print` 的 tag-8 臂从借用
  `list_block` 独立为 `set_block`（空集打 `set()`，非空打 `{a, b}`）；
  `pyobj_repr_append` 的 `ra_set` 同步改为 `set()` / `{...}`。
  ✅⑦**`str(容器)` 与 `f"{容器}"` 走 repr**（2026-12-04）：`pyobj_str_conv`
  在 typed 转换器下（`_has_repr_value()` 门控，不破纯动态转换器
  `SiluToLLVMConverter`）将 tag 4/5/8/9（list/dict/set/tuple）分派到
  前向声明的 `pyobj_repr_value`（typed 容器经 `_box` 自动转换，
  `str()` 与 f-string `fmt` 一并受益）。连带在钉 `repr_values_and_escapes`
  时抓获并根治 `rawstr_repr_escape` 三连 bug：①引号转义条件反转
  （`esc_dbl` → `not(esc_dbl)`，原先 `repr("a'b")` 打 `"a\'b"`、
  `repr("a'\"b")` 打 `'a'"b'`）；②`is_cntrl` 用有符号 `< 0x20` 误把所有
  非 ASCII UTF-8 字节当控制字符 → 改 `icmp_unsigned`；③`esc_hex` 块
  从未被分支到（控制字节与 UTF-8 字节全掉进 `esc_named` 打成 `\'`）→
  先判 `is_named` 再判 `is_cntrl|is_del`。rs 前缀 483,796B；3 枚新钉板
  入语义门禁（一并关闭 repr 轮余项 ③"repr 探针钉进语义门禁"），电池
  `set/repr` 与 `str/of_containers` 6 格 OPEN BUG 清零。
  ✅④**浮点打印**（2026-12-04）：`float_repr` 改为从 `p=1..17` 搜索
  `%.*e` 最短往返有效数字 + CPython 阈值（`decpt <= -4` 或 `decpt > 16`
  走科学计数法，`1e15` 保持定点 `1000000000000000.0`，次正规数最短表示，
  `-nan` 打印 `nan`，`-0.0` 保留负号）；四侧同步（py 运行时发射器 +
  自举孪生 + rs 前缀 481,353B + ir2c 共享 `py_float_repr`；wasm shim
  的 `cReprDouble` 本已对齐），87,058 个 double 与 10,814 浮点语料
  对拍 CPython 零差异。连带抓获并根治 `silu/llvmlite_text.py` +
  `selfhost/llvmlite.si` 隐藏坑：`_fcmp_pred` 对 `"uno"` 等未知谓词
  静默兜底返回 `ge`（让 `fcmp_unordered("uno", v, v)` 变成恒真 `uge`）
  → 显式支持 `uno`/`ord`/`>=`，三个谓词表未知值全改响亮 `ValueError`。
  ✅⑤**`float ** float` 溢出/零负次幂/负数非整次幂**（2026-12-04）：
  新增 `float_pow_checked` 运行时（接入 `_typed_pow`、`pyobj_pow`、
  `static_gate` 白名单）及 ir2c `f64_pow`；`2.0 ** 1024` 响亮
  `OverflowError`，`0.0 ** -1.0` 响亮 `ZeroDivisionError`，`(-2.0) ** 1.5`
  响亮 `ValueError`（保留 `** 0.5` -> `llvm.sqrt.f64` 快路以保基准
  逐字节）。钉板入 `test_semantics_vs_cpython.py`（5 枚），探针电池
  13 格 OPEN BUG 清零（基线 586→579）。
  ✅⑥**`del 局部名` 全平面响亮拒绝**（2026-12-04）：`silu_fe.si` 与
  `reference/rust/src/main.rs` 的 `parse_del` 对非下标目标统一报
  `Delete of Name not supported`（对齐 Python 前端）；`typed_codegen.py`
  与 `silu_ir_to_llvm.py` 的 `op == "delete"` 对短节点同步兜底抛
  `NotImplementedError`（纵深防御）。钉板 `del_local_name` 入语义门禁。
  ✅⑧**类型化 `str * int` / `int * str`**（2026-12-04）：新增
  `rawstr_repeat` 运行时（`n <= 0` 或空串 O(1) 返回空串，保留 UTF-8
  码点数，按 P9 追踪 owned 临时值）、`_typed_binop` 的 `*` 臂与
  `_resolve_kind` 推断，同步补齐 ir2c `str_repeat`；`func/annotated_str_repeat`
  与新钉板 `typed_str_repeat` 五平面（含 ir2c）全对拍 CPython（rs 前缀
  485,652B）。
  ✅⑨**解释器装饰器与内建边界**（2026-12-04）：共享解析关卡
  `silu/importer.py:_reject_unsupported_subset` 补齐装饰器拦截（仅允许
  `def` 上的 `@export`，其余全部报 `only @export is supported` /
  `@export must decorate a def`，与 `silu_fe.si` / Rust 前端措辞一致——
  此前不仅解释器，连 `pybuild` 遇到无捕获装饰器也会静默吞掉）；
  `round`/`divmod` 已在 `docs/python_differences.md` §1 文档化为非 Silu
  内建（解释器运行期 NameError、编译平面编译期拒绝）。钉板
  `decorator_non_export` 入语义门禁，`interpret` 平面 DIFF 清零（0）。
  ✅⑩**ir2c 表达式/调用兜底 0 改响亮 + rs `len(repr/str)`**（2026-12-04）：
  `selfhost/ir2c.si` 里全部 5 处 `te("0", "int")` 静默兜底（未知属性/
  未知表达式/未知函数调用/未知方法调用/未知调用目标）全部改为
  `raise ValueError("ir2c: unsupported ...")`。m3/m4/m5 自举链精准点名
  两处真问题并同步根治：①`selfhost/silu_fe.si:1123` 元组解包曾用
  `list_comp`（在 C 版前端二进制里一直被静默编成 `names = 0`）→ 展开
  成同形状的 4 行 `for` 循环；②`ir2c.si:1824` 的 `gen_for` 在识别
  `range`/`enumerate` 前就先求值 `self.expr(iter_node)`（过去靠静默 0
  侥幸通过）→ 移至 `range`/`enumerate` 之后并消除双求值。探针电池 ir2c
  83 格从 DIFF/BADCODE/SILENT/CRASH 升级为响亮 REJECT（m3/m4/m5
  72/72 全绿）。同步补齐 `reference/rust/src/bin/silu-conv.rs` 的
  `len(PStr|Pyo)` 臂（6 行调用 `pyobj_len_raw`，与 `siluc1` 逐字节
  一致），关闭 `len(repr(x))` 余项并顺带让 `str/escapes/rust` 与
  `str/of_containers/rust` 转 MATCH。基线 573→557。
  ✅⑪**rs 神谕 17 格 OPEN BUG 全清零**（2026-12-04）：6 处精准修复——
  ①未知函数调用（`FN_SIGS` miss）与两处平行 name-eval（`eval_expr` +
  `eval_mod` + `ann_assign` 名初始化）对未声明名字改响亮 bail（6 格
  BADCODE 清零）；②`conv_dyn_for` 用 `py_slot(...)` 替代硬编码 `%var`、
  `conv_str_for` 模块级循环目标响亮 bail（6 格 BADCODE 清零，其中
  `float_repr_shortest_and_thresholds`/`flow/if_elif_else` 等转 MATCH）；
  ③`eval_list_comp` 补 `!IN_FN && is_declared` 守卫拦截推导式遮蔽
  全局（2 格 BADCODE 清零）；④1 参 `d.get` 在分支前分配 `uniq_label("get_merge")`
  （`dict/typed_get_one_arg` 转 MATCH）；⑤`FN_ASSIGNED` 扫描函数体赋值
  目标，先读后赋响亮 bail（`read_before_local_assignment` SILENT 清零）；
  ⑥`str.split()` 自动声明归入 `LST_SLOTS`/`list:str` 而非 `STR_SLOTS`
  （`io/input_split` 转 MATCH）。**至此 interpret / siluc / pybuild /
  siluc1 / rust 五平面在 290 探针上全部 0 BADCODE / 0 SILENT /
  0 CRASH / 0 OPEN BUG**（基线 557→547）。

- [x] **电池轮 P1 静默错误字节清单（2026-11-28 凌晨，按优先级；
  2026-12-13 关闭）**：
  ✅①`-2 ** 2` 优先级（6444a95）；✅⑥f-string spec 响亮化（6444a95）；
  ✅✅解释器响亮一致性：`global`/`nonlocal`/walrus 三者在共享解析关卡
  （importer._reject_unsupported_subset，与 `;`/default-args 同点）
  语法期响亮拒绝，三平面措辞一致——**`sorted(key=,reverse=)` 的旧
  "被忽略"论断是错的**（解释器的 sorted 就是 Python sorted，电池
  interp=MATCH 实证），旧 TODO 条目已修；✅ir2c 两处 str store 别名
  （f4e463b，m3 钉板 8）。
  ✅④⑤tuple repr/eq/isinstance（1.25.1 重钉，见 §3.38 续二）。
  ✅②find/rfind/index/startswith/endswith 的 start/end 参数（四平面
  range 运行时，负索引钳制 + 码点坐标系，钉板 2 枚多字节/钳制用例；
  ir2c 仅 typed str 接收者，动态响亮拒绝）。
  ✅③`replace("", x)` 空针交错（rawstr_replace 的 rp_empty 从"返回
  接收者"（接收者被语句释放 → 悬空 len 0）改为真正的每码点边界交错
  构建；ir2c C str_replace 同步，cnt==0 的 return s 同型悬空一并修）。
  ◐⑤b`repr(x)` 值形式**本 commit 落盘时的状态**：pybuild + siluc1 +
  rs 三平面完成（pyobj_repr_value 运行时族：dquote 选择/escape/递归
  append；str 单引号与 "a'b"→双引号、\n\r\t\\、C0/DEL \xXX、容器
  递归、tuple 尾逗号在括号内；rs 双分派臂调用同一前缀运行时，探针
  全对 CPython）。**余项**：①ir2c 的 repr 目前生成坏 C（clang 拒绝
  = 响亮合规）——按 typed str 接收者实现或显式 ValueError；②
  `len(repr(x))` 组合 rs 响亮 bail（len 只按静态形状分派，字母表缺口
  非 bug）；③repr 探针钉进语义门禁（12-03 核实：语义门禁里尚无
  repr 值形式的钉板）；④全量 pytest——**CI 侧已绿**（12-03 核实：
  push 触发的 fast 作业 = `pytest tests/ -q -x`，ebc53f9 与 1d788ea
  两次 run 均 success，Linux runner）；本地 macOS 未补跑。
  **打磨循环操作手册：reference/POLISH_LOOP.md**（唤醒判定树/轮次
  结构/提交纪律/已验证的坑/本轮续点——compact 或换客户端后按它续跑；
  **定时器已于 11-28 按用户要求删除，现为手动续跑**）。
  ✅**同名二次 ann_assign 槽语义分歧已根治（2026-12-04）**：真根因是
  `st: Token = next_token()` 声明 `i8*` 实例槽后，`st: Token = sub_toks[ti]`
  从 `list[Token]`（`RAWLIST_I`）读出裸 `i64` 字时——Python 平面直接
  `_declare_var("st", I64)` 删旧另开 `%"st.1" = alloca i64`，而 Rust
  平面在 `conv_assign` 里虽复用一槽却漏写 `(Typed::I64, "i8*")` 的
  `inttoptr` 臂，发出无效的 `store i64` 到 `i8**`。现两平面同步在
  同类实例槽上做 `inttoptr` + `store i8*` 复用唯一槽，`silu_fe.si`
  撤掉 `scan_tok` 改名绕行并新增 `instance_slot_rebound_from_list_element`
  语义与 ASan 钉板（ll 32/32 含 verifier 全绿）。
  证据与明细见 §3.38。**电池脚本已丢失**（12-03 核实：
  /tmp/silu_night/battery.py 与 /tmp 下的 *.si 探针随系统清理消失，
  仓库内无副本）——续跑前须按语义门禁钉板重建，并**入仓保存**
  （/tmp 不可作长期存放处）。**2026-12-13 复核关闭**：⑤b 余项全部
  复核——ir2c `print(repr([1, 2]))` 实测 `[1, 2]`（不再是坏 C）；
  语义门禁已有 repr 值形式钉板（`test_semantics_vs_cpython.py`）；
  解释器 `repr({5, 3, 8, 1})` 实测 `{8, 1, 3, 5}` 与 CPython 一致；
  本地全量逐文件门禁已补跑；电池已重建为 `tools/probe_battery.py`
  并入了门禁。
- [x] **发布态（12-03 核实；2026-12-12 关闭）**：v1.25.0 是最新 tag；main 领先 v1.25.0
  十余个提交（含 10 个代码修复，其余为文档），其中 **7ed974c 修的
  正是 v1.25.0 tag 上红掉的 wasm
  作业**（wat2wasm 空标识符），另有 pow 优先级/find 参数/tuple
  tag-9/replace 空针/repr 值形式等语义修复。是否发 v1.26.0（或
  1.25.1 补丁）由用户裁决——不擅自打 tag。**用户已裁决并发布
  v1.26.0（tag `v1.26.0`，release run 48965208318 四平台产物；
  2026-12-12 经 `tools/promote_release.sh` promote 到 silu-lang）**；
  本条是当时的快照，关闭。

- [ ] **`upper()` / `lower()` 的 Unicode 边界——用户裁决：暂缓**
  （2026-11-27）：维持文档化边界（只映射 ASCII 字母，非 ASCII 原样；
  已记入 docs/semantics.md §2 与 docs/python_differences.md §2）。
  后续三条路备选：维持现状；引入 Unicode 简单大小小写映射表（约
  1,400 对，运行时体积 + 每 str 方法族四平面/rs 前缀重钉）；或在
  遇到有大小写映射的非 ASCII 码点时响亮 panic。`"ß".upper()` 的
  多字符展开 CPython 也与简单映射不同。
- [ ] **rs 神谕字母表**（§3.36/§3.37 残差）：typed dict 作函数参数
  （`param type in f` bail）、typed dict 循环（按 entry 走 + 监视）、
  typed 槽的推导式遮蔽、模块级 str `+=`、整只 dss dict 的 print；
  §3.37 新增：**函数内实例属性赋值**（`attribute assign base` bail）、
  `str.rfind`（`method base type` bail）、`print(s[i])`（rs 直接
  `printf`，Python 平面装箱 `pyobj_print`——不是 bail，是未被语料钉住
  的字节分歧）。每项先拿 `silu-conv` 单跑最小探针看 bail 位置；补齐后
  把对应形状入钉板（否则这些能力只受语义门禁保护、rs 不参与）。
- [x] **ir2c 的 str 所有权**：✅`d[k] = v` 与 list 元素 store 的指针
  别名已修（f4e463b，m3 钉板 8；12-03 核对旧文本后改状态）。仅余
  `str_concat` 对 `f() + "x"` 类左操作数每次新拷贝（调用结果是
  独占的，可原地）——纯性能项，不是正确性问题。**2026-12-13 关闭**
  （正确性项已清零，性能项不再作为 TODO 跟踪）。
- [x] **一参 `d.get(k)` 在 `dict[str, str]` 上改响亮拒绝（2026-12-04）**：
  此前编译平面未命中静默返回 `""`（与解释器/CPython 的 `None` 分歧）。
  现四侧（`typed_call.py`、自举孪生、`silu-conv.rs`、`ir2c.si`）统一
  要求显式默认值 `d.get(k, "")` 并响亮拒绝一参形式；`benchmarks/dict_str.si`
  与语义门禁同步更新，新增 `typed_str_dict_one_arg_get` 钉板。
- [ ] 解释器残差（12-03 核对旧文本后收缩）：~~`global` 被接受但被
  忽略~~（aea9a30 已与 nonlocal/walrus 同批语法期响亮拒绝）；
  ~~`sorted(key=, reverse=)` 被忽略~~（论断有误——解释器的 sorted
  就是 Python sorted，电池 interp=MATCH）；~~tuple repr~~（2a65c62
  对齐）。**仍开放**：set 的 repr（旧记录为与 CPython 不同，repr
  值形式轮之后未单独复测、未钉板）；多生成器推导式在三个前端的
  支持面不一致；wasm 后端 dict 循环的体内结构变化不报错。

1. ✅ **str 临时值生命周期（2026-11-14 深夜落地，追平两平面）**：
   单表达式 `SRC[0][n]` / `SRC[0][a:b]` 的内层 rawlist_str_get 拷贝
   过去无人释放（泄漏；wasm 平面曾致二次方）。现在：
   - **追踪**：rawlist_str_get / rawstr_slice 结果按 SSA 值的 NAME
     字符串注册为 owned（`_owned_str_fresh`）；视图创建时父缓冲为
     owned 则登记 `_owned_view_parent[view.name] = parent`；视图消费
     （char1 coercion）后 free 父缓冲；slice 消费 owned 父缓冲后 free
     并注册 slice 结果。**键 = name 字符串**（llvmlite NameScope
     per-function 去重）——str 键两平面（真 llvmlite / llvmlite.si）都
     是已证形状；**I64 coercion 不 free**（只读视图 SSA 字段，同一
     视图可能再 RAWSTR coerce）。
   - **函数边界清空**：llvmlite 名字每函数重启——字典模块级持久会
     跨函数键名冲突（wat2wasm float 文件的 shim double-free 实证），
     函数入口 clear。
   - **变异经辅助方法**（字典作 LOCAL 参数）：selfhost 孪生不可表达
     属性字典下标赋值（`self.d[k] = v`）与 set.add（mangle 成
     `.add(x, '', '')`）；flatten 拒绝默认参数值（正确行为）。
   - **配套修复**：view+view concat 落算术 promote（typed_expr 的 +
     分派缺 RAWCHAR_VIEW 臂 → seq 长度当 int 相加）；Rust conv 双拷贝
     + bool 属性条件臂（见上条）。
   - **Rust conv 未移植追踪**：钉住语料无组合下标形状 → ll 20/20 不
     变；未来语料出现该形状时 ll 门禁会响亮拦截，届时按 name 键方案
     移植（Rust 侧文本发射器的值同样有名字）。
   - 语义验证：m0/m1/m2/m3/own_probe 五探针（组合下标/切片/concat/
     len/ord/循环内下标）native 输出逐字节对拍 CPython；九门禁全绿
     （ll 20/20、ir 21/21、pytest、backend 18/18、corpus 15/15、
     run 4+14、wat2wasm 33/33、shim 252/252、compile 20/20）。
   - **driver 运行时缓存陈旧会伪装成编译器损坏**（M4 乱码/未知函数
     '0'），删 `~/.cache/silu-runtime/driver` 重建是第一步排查；
     **构造器路径依赖急拷贝**（`_emit_construct` 直接 store，无拷贝
     则字段别名源缓冲 → 编译器自腐蚀）——两条均本轮实证。
2. ✅ **公网部署上线（2026-11-14 深夜，docs/wasm_todo.md TODO #1 关闭）**：
   https://silu.askender.xyz/playground/ —— wasm/web/ 产物推 silu-lang
   公开仓 docs/playground/（Pages main/docs），EN/ZH 落地页加导航。
   真浏览器全流程验证（编译 .ll/.wasm + 执行）。**GitHub Actions
   Billing 需用户处理**（jobs 0 步骤拒启："recent account payments
   have failed"），wasm job 的下载 URL/tar 结构已本地预验证
   （wabt 资产名 404 已修：-linux-x64 非 -ubuntu-x64）。
   ✅ **v1.18.1 已公开发布（2026-11-10）**：
   https://github.com/askender/silu-lang/releases/tag/v1.18.1
   （gates + 4 平台全绿，promote 校验通过）。**根因备忘**：GitHub 退役
   `macos-14-arm64-us-default` 池，release.yml 是唯一用 macos-14 的
   workflow——7 次秒杀全部由此；已迁 macos-15（b9b1e4d）。**注意**：
   tag push 用 tag 所在 commit 的 workflow 文件，改 CI 后必须把 tag
   前移（v1.18.1 现指 e3f5713，编译器源码与 bced6d9 一致）。驱动速度
   门禁 0.25→0.50（macos-15 镜像慢 ~15%，e3f5713）。
   **当前工作重心已切换：WASM 化 L0/L1/L2，计划见 `docs/wasm_plan.md`。**
2. ✅ **pytest 全量其余偶发单失败（m4/driver/pipeline 簇）——修复已落地**：
   代码审查确认的竞态面（ensure_* 并发重建读方撕读）已在
   tools/selfhost_build.py 修复——**每个 ensure_* 持进程级可重入
   flock（build_lock）+ 产物一律写临时路径 os.replace 原子落位**（
   头注明载 SIGSEGV 竞态史）；2026-11-18 复核确认，本条旧文本的
   "无锁/非原子直写" 已过时。历史偶发另注意教训 5：本簇部分为
   parity 真回归的误判，已被 02b53a3/bdd39fc 顺手消灭。
3. g-清单 #10：未注解局部从 chr()/concat 初始化的推断分歧（Python 保持
   pyobj vs Oracle 推 str；`object` 注解 Oracle 空 bail）→ utf8_probe 因此
   无动态段；动态语义由 tests/test_utf8_runtime.py 执行级守护。深水区，
   等需要时再做。
4. g-清单其余（PROGRESS.md"Oracle 未钉形状清单"）：等语料压力（T3）。
5. P7（Rust 独立编译器）：T1/T2/T3 未触发（reference/P7_RUST_STANDALONE.md）。
6. 小项：pyobj_utf8_cp_offset 死函数（**纯 Python 运行时独有**，孪生
   llvmlite.si 与 Rust 参照均无此函数；删除后 .ll 变化需重钉一轮门禁
   ——下次动前缀时顺手）。docs/ UTF-8 码点语义声明**已核实存在**
   （主仓 docs/semantics.md §2 + 公开仓 semantics_zh.md），此项完成。

## 五、环境关键（换客户端必读，AGENTS.md 已同步）

- **$PY312 = `/opt/homebrew/Caskroom/miniforge/base/envs/py312/bin/python3`**
  ——裸 `/opt/homebrew/bin/python3` 无 llvmlite，silu CLI 会**静默隐藏**
  build/llvm/verify 子命令，门禁以 "invalid choice" 全红（实证踩过）。
- `export PATH="$HOME/.cargo/bin:$PATH"`（cargo 不在默认 PATH）。
- 一切从仓库根执行；siluc rt 缓存 `~/.cache/silu-runtime/driver/`（自带
  内容校验+clang 身份戳，异常可整删）。
- SSH 降级：`GIT_SSH_COMMAND="ssh -i $HOME/.ssh/lb_ali_18 -o IdentitiesOnly=yes"
git push ssh://git@ssh.github.com:443/askender/silu-nightly.git main`
- git 推送三档路径（11-10 实证）：①直连 `ssh.github.com:443` 通常可用；
  ②直连失败且代理已开：HTTPS/gh 用 `export https_proxy=http://127.0.0.1:7897
  http_proxy=http://127.0.0.1:7897 all_proxy=socks5://127.0.0.1:7897`，
  SSH 用 `GIT_SSH_COMMAND="ssh -o ProxyCommand='nc -X 5 -x 127.0.0.1:7897 %h %p'"`
  （两条均实测通）；③代理也未开时用上面 lb_ali_18 直连降级。

## 六、本会话教训（新增四条）

1. **手写测试期望必须真跑 CPython 生成**——三次被自己的手写参照误导。
2. **Oracle 新 arm 位置敏感**：len 兜底首版放臂首短路 dict/list 的 pyobj
   臂，打破 8 个旧文件；插臂后必跑全量 ll 门禁。
3. **改运行时函数复杂度要同步审视编译期消费者**（.ll 渲染器孪生）——
   m8 一度 0.41s→355s。
4. **语料探针性价比极高**：utf8_probe 首跑抓获 3 个真 bug（含一个违反
   "宁报 ERROR"铁律的静默错误字节：步进切片丢步进）。
5. （补充）**"偶发竞态"结论要复现验证**：本失败两次被误判为竞态，
   standalone 复现后才确认真回归——全量跑失败先定向重跑一次再下结论。
6. （2026-11-21/22 dss 三轮）**siluc1 读 stdin 不读文件参数**——文件
   参数调用静默空转（rc=0 零字节输出）；差分前必须核输出尺寸。
   **conv rc=0 ≠ 语义正确**——rs 产物必须 clang+执行验证（三处被
   接受的错误字节全由执行暴露：int 装箱 phi 喂 pystr_to_rawstr、
   裸指针十进制打印、bits 当指针 free）。**转换器 py 源编辑后必须
   ensure_siluc 重建**（driver 不自动重建参考平面二进制；fingerprint
   只管运行时缓存）。**eval_expr 臂复用 dv**——重复载入差一槽的
   研磨签名（py .N vs rs .N+1 的同形 load）。**陈旧窗口教训第三次
   命中**（v1.23.0 的 29/29 跑在 e96ce39 吞臂前的旧二进制上）——
   提交前门禁必须用刚重建的平面二进制。
7. （2026-11-22 形状补齐轮）**"conv rc=0 ≠ 语义正确"的第三形态**：
   clang 接受且执行正确 ≠ IR 合法——aug concat 的 i64 位直传 i8*
   形参、str 值 set 传裸指针，clang 的 ABI 宽容让它们运行时碰巧
   正确、text 层渲染无校验，真 llvmlite 的 verifier 当场拒绝
   （test_text_layer_matches_llvmlite 响亮失败）——**llvmlite
   verifier 是第三执行比对平面**，钉板扩容是它的触发器。
8. （同轮）**前缀快照边界**：const_prefix.ll 重生成的公共前缀必须
   snap 到闭括号新行（`}\n`）——多带的空行与渲染器自身的
   inter-function 空行翻倍，ll 门禁 0/30 当场暴露。
9. （同轮）**手写期望第四次被真参照纠正**：dp 测试的 len 期望
   （pop "gone" 后 len=1 非 0）、解释器 panic 走 stderr 且消息是
   键 repr 非 "KeyError" 字样——先跑参照再写断言。
10. （2026-11-24 推断轮）**孪生子集无 frozenset**——推断表用 or-链
   表达集合成员（自举构建 'call to unknown function' 当场暴露）；
   追踪转换器行为要在**真实 JSON 流**上打点（IRGenerator 的 tuple
   形状是 FE 内部表示，convert 吃 list JSON——打错层全程无命中）。
11. （2026-11-26 语义轮）**字节一致 ≠ IR 合法**（教训 7 的第四形态，
   这次整段会话没人发现）：phi 引用了后继块才定义的值，clang 照样
   汇编、运行时碰巧正确、四平面一致——**ll 门禁现在自带 verifier**；
   改运行时发射器后若 pytest 大面积变红，先跑
   `tests/test_typed_codegen.py`（它调真 verifier）。
12. （同轮）**转换器有两份实现，修复必须两份都验**：模块级辅助函数
   放 typed_call.py 会被 flatten 丢掉（'call to unknown function'）
   → 一律放 typed_helpers.py 并加进 `__all__`；`getattr`/`setattr`/
   frozenset/默认参数/捕获嵌套函数都是孪生雷区。每修一处就
   `ensure_siluc` 重建后用同一探针跑自举平面。
13. （同轮）**新钉板有三道隐形门槛**：m5 要求 benchmarks/ 下每个
   文件过 ir2c；语料里每个形状 rs 都要能镜像；语义测试的源码字符串
   写错缩进就是死循环（`i += 1` 顶格，三平面一起"超时"，差点当成
   编译器死循环 bug）。先用多平面探针脚本过一遍再入表。
14. （2026-11-26 内存安全轮）**验证工具本身要先被验证**：对 `.ll`
   直接 `clang -fsanitize=address` 零插桩、零提示——"ASan 零报告"
   写进 STATUS 之前没有任何一步证明过探针真的被检查。任何"干净"
   结论都要配一个**已知会脏的对照**（`asan_run.control()`）。
15. （同轮）**"重跑即绿的瞬态失败"先查崩溃报告**：
   `~/Library/Logs/DiagnosticReports/siluc1-*.ips` 直接给出信号、
   地址与出错函数。一条 `b''` 的空输出失败被当成门禁竞态埋掉，
   背后是编译器二进制 5 次段错误。
16. （同轮）**孪生里没有 Python 的反射**：`str()`/`type()`/
   `isinstance(x, 某工厂函数)` 在自举平面上的含义与 CPython 不同。
   类型判断一律走两平面都成立的比较（`x.type == ir.IntType(64)`，
   类型对象两边都有缓存）。`_field_slot` 的 `str(inst_ptr.type)`
   在 Python 平面正确、在孪生里恒假，对一类程序必崩了一个月。
17. （同轮）**门禁的盲区 = 只由 Python 平面构建的文件**：
   `selfhost/ir2c.si`、`ir_interp.si` 等从不经过 `siluc1`；"自举
   编译器编不了自己的 C 后端"没有任何门禁看得见。新形状入了
   语义门禁（双平面）；是否把 ir2c.si 纳入 ll 语料待定（rs 会 bail）。
18. （同轮）**`silu/llvmlite_text.py` 与 `selfhost/llvmlite.si` 是锁定
   孪生**：只改一侧等于没改，且 `.py` 不在 siluc1 依赖表里连重建都
   不触发。我加的空操作数守卫两轮"无效"就是这个原因。
19. （同轮）**闲置的标志位不要顺手赋予含义**：方法表的 `has_result`
   两分支原本相同、从未被读取；我读它来决定"返回 None"，结果
   `startswith` 也变成 None，而转换器自己的 `_is_inst` 靠
   `startswith` 判实例——6 个语料文件在自举平面 `KeyError`，Python
   平面却正常。改一个分派条件前先列出它的全部取值与使用者。
20. （同轮）**新门禁自身的 bug 会伪装成编译器回归**：ASan 编译器对
   转换器包装源报 `unknown function 'conv_convert'`，实测是测试没把
   `cwd=selfhost` 传给被测进程（stdin 源解析不了 import）。先用同样
   的输入在 shell 里手工复现、对齐 cwd/环境，再怀疑被测对象。
21. （同轮）**语义用例也是程序**（教训 13 的又一形态，两次）：
   `clear()` 之后又去 `pop("a")`（CPython 自己 KeyError）；
   `print(d.setdefault(..), d, d.pop(..), d)` 踩到 print 逐个输出的
   设计边界。用例先在四平面脚本里过一遍再入表——这条已经写过。
22. （2026-12-24 审计后续）**审计代理的"没有活代码走到"要实测再信**：压平器丢
    `try` 处理分支一事，审计说基类 `__init__`/`convert` 被覆盖或跳过；实测基类
    `__init__` 以 `_base_init` 之名活在孪生里（被派生类 `__init__` 调用），基类
    `convert` 就是孪生用的那个。于是守卫放在"最终要发射的树"上、两个已知守卫按
    形状降级，而不是在中间文本上一刀切（那一刀连宿主专用的 `main`/`save_to_file`
    一起拒了）。
23. （同夜）**用脚本替换 `selfhost/ir2c.si` 的运行时行时，C 的引号在 Silu 字符串
    字面量里要多一层转义**：漏一层，`p_type_err("+", a, b)` 把字面量截断，编出来的
    ir2c 对任何输入都报 `unsupported operand type(s) for *: 'str' and 'str'`
    （line 指向 `RUNTIME` 字面量）。改完先用 `ast` 逐行确认 `RUNTIME` 的每个元素是
    一个字符串。
24. （同夜）**修一个"保留的未修项"时全仓搜它的钉**：None 修复推送后 main 的 CI 红了
    约一小时——`test_wave5_subscript_key` 把"空接收者段错误"钉成预期，本地只跑了
    相关的几个文件。搜 `reserved open`、`expected SEGV` 这类字样，把钉与修复放进同一笔
    提交。
25. （同夜）**合成测试程序一律写到 /tmp，脚本里用 `__file__` 定位输出目录**：
    生成器按相对路径写文件，四个合成模块进了仓库根（`git status` 里才看见）——
    工具会把每条命令的 cwd 重置回仓库根。**依赖表别手写名单**：第一次誊写就漏了
    三个模块，改用 `glob`。
