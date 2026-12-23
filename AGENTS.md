# AGENTS.md

给 AI 代理与本仓库协作者的工作指南。**本文件是代理上下文的唯一权威
入口**（CLAUDE.md 仅指向本文件）；写作时点：2026-11-07（最近更新 2026-12-24）。

## 项目是什么

**Silu**：Python 语法子集的**自举编译型语言**。类型注解驱动非装箱
机器表示（int/float/bool、list[int]、dict[str,int]、Rust-String 风格
的 owned str），保守推断让可证明安全的未注解代码获得同等处理；
`silu prove` 用 Z3 做除零/越界/缺键证明。参考解释器与符号执行器
并存。生成 LLVM IR 后由系统 clang 出本机码。

编译链（自举）：

```
.si → silu_fe（前端，Silu 自实现）→ IR JSON → typed_codegen（转换器）→ .ll → clang
```

## 仓库地图

| 路径 | 内容 |
|---|---|
| `silu/` | Python 主实现：cli/解释器/IR 生成/ir→LLVM（llvmlite）/符号执行/hoist/runtime cache |
| `selfhost/` | 用 Silu 写的编译器自身：`silu_fe.si`（前端 2,183 行）、`typed_codegen_flat.si`（转换器压平源 11,977 行）、`ir_interp.si`（IR 树解释器）等 |
| `benchmarks/` | 15 个基准 + parity 语料（含 jsonparse 双版本） |
| `reference/` | **第二实现（差分 Oracle）与其文档**——见下节，代理最常需要的都在这 |
| `docs/` | 语言/CLI/基准报告等用户文档 |
| `siluc1`, `silu_fe` | 仓库根的参考平面可执行文件（Python 平面） |
| `CLAUDE.md` | 已过时，仅指向本文件 |

## reference/：第二实现（差分 Oracle）——当前工作重心

**是什么**：`reference/rust/` 下的独立 Rust 实现（前端 `src/main.rs`
2,509 行 + 转换器 `src/bin/silu-conv.rs` ~7,950 行），钉住
**silu 1.26.0（副本经派生值跟随、keeper 自身结构/存储 ≠ 经元素路径的
变更、ir2c 的 view/copy 之判从返回出发；tuple 独立 tag-9：repr 打 (...)、跨类型相等对齐 CPython、isinstance(t, tuple) 真 semantics；find/rfind/index/startswith/endswith 的 start/end 参数四平面实现（含负索引钳制与码点坐标系）；replace 空针每码点边界交错（返回接收者的悬空 bug）；`repr(x)`
值形式；`int()`/`float()` 解析字符串按 Python 字面量语法
（rawstr_parse_int/rawstr_parse_float 四侧同步，连带补齐自举与 Rust
前端的 `0x_1F`、`.5` 词法）；1.25.0=语义轮重钉：容器边迭代边改、推导式作用域、dss 借用语义 + ll 门禁 verifier；同版追加内存安全轮——码点偏移越界读、`s = s + s` 用后释放、`str.find` 字节偏移、自举转换器对 i64 槽实例属性赋值必崩、真 ASan 门禁；1.24.0=oracle 形状补齐/dss 2 参族，1.23.0=str 方法族，1.22.0=g-清单闭合，1.21.0=P9 concat 所有权，1.18.1=cp-offset 缓存，1.18.0=strbuf，1.17.0=P6/P2/P5，原神谕 1.16.2）** 的行为。用途：
差分 Oracle、表达力校准、隐式规约提取。**不是产品编译器，不进自举链，
不做同步镜像**。

**状态（2026-11-21 时已完成；下面的数字是当日的，当前为 IR 37/37、.ll 36/36、
语料 37 个文件，以 `tools/gates.sh` 的输出为准）**——前端 IR **31/31**、完整 .ll **30/30**（含 silu_fe/str_methods/dict_ops/record_global/dict_str 全语料）
逐字节一致；语料 29 文件（八枚能力钉板：char_pair/list_ops/pop_clear/dict_ops/record_global/dict_local/str_methods/dict_str——dict[str,str] 四平面表示统一 RAWDICT_SS）。规模对照、参考特性分诊、语言设计建议见校准报告。

**关键文档（都在 reference/）**：

| 文档 | 内容 |
|---|---|
| `PROGRESS.md` | **状态锚点**：槽位/所有权/槽号等 38+ 项隐式规约（全部 diff 实证），逐文件迭代记录 |
| `CALIBRATION.md` | R3 校准报告：规模对照（转换器 −34%）、参考实现浪费点与脆弱形状分诊 |
| `PROPOSALS.md` | 六条提案——**P6+P2+P5 已落地（1.17.0）；P1→1b-lite 已实施（1.18.0 strbuf，RFC docs/strbuf_rfc.md，Oracle 全同步 ll 19/19）；P3b/P4 维持缓议**（见文档头部"实施后进展"） |
| `DYNAMIC_SHAPES.md` | 动态层（pyobj/Json）形状蓝图 |
| `P1_STRING_RESEARCH.md` | P1 前置研究：窄窗实证（字段/跨函数 1000×）、470× strbuf 基准、自举源码普查（无窄窗外热循环） |
| `README.md` | Oracle 契约（钉住版本、语料、非目标）；**它不做什么**与**字母表缺口**（Silu 编得了而神谕拒的构造，按构造列、附实测文案；表由 `tests/test_rust_oracle_gaps.py` 的数据渲染，神谕学会某个构造时该行变红） |
| `STATUS.md` | **会话交接锚点**：当前状态、TODO、环境关键、教训（compact/换客户端后先读这个） |
| `RATTLE_PLAN.md` | 对照 rattle 的借鉴计划：A 组（深嵌套门禁、撞名门禁、覆盖率工具的对照、可复现构建、神谕缺口表）逐项验收与进度；B 组已按用户 2026-12-23 的裁决做完（B7 `--notes` 缓议未动） |

**常用命令**：

```bash
cd <仓库根>                                  # 以下命令都必须在仓库根执行
tools/gates.sh                               # 全门禁一条命令：ruff + IR/ll 四个平面 + 探针电池
                                             #   + wasm 层 + 全量 pytest + GitHub 上 HEAD 的 CI
                                             #   结论。末行写明本次的范围（2026-12-23 起）：全部
                                             #   都跑且 CI 绿才是 === ALL GATES GREEN ===；少了
                                             #   任何一层（--no-pytest、没装 wasm 工具链、HEAD
                                             #   还没推送）是 === GATES GREEN - ran: …; not run:
                                             #   …; ci: … ===，退出码照旧。设了会换掉被测平面
                                             #   的开关（SILU_CODEGEN、SILU_LLVM_IR、SILU_CHECKS、
                                             #   SILU_SCALARS、SILUC_DAEMON、SILUC_DEBUG、SILU_TB、
                                             #   SILU_IR2C_SOURCE）在任何门禁之前拒绝（退出 2）；
                                             #   SILU_RUNTIME_CACHE=0 只在末行声明
tools/gates.sh --no-pytest                   # 只跑平面门禁 + 电池（分钟级）
tools/gates.sh --no-pytest --wasm            # 再加 wasm 层（约 2 分钟）：push 触发的 CI 不跑
                                             #   wasm 作业，只有这里跑；需要 node、wabt 的
                                             #   wat2wasm、~/wasi-sdk，缺了明确报 SKIP
tools/pytest_per_file.sh > /tmp/pytest-each.txt     # 全量 pytest，每个测试文件一个进程（约 2 小时；
                                                   #   新增编译期拒绝的提交落地前必跑），末行列红文件
LANES=5 tools/pytest_per_file.sh > /tmp/pytest-each.txt  # 五个文件同时跑（实测 51–59 分钟）。车道共用 /tmp 与
                                                   #   缓存，会相撞：车道里红的文件最后单独重跑，仍红才算红；
                                                   #   单独绿的另列在 "red in a lane, green alone" 下、不计数——
                                                   #   相撞或不稳定，别踩着它落地
python3 tools/regen_rust_prefix.py            # 改运行时发射器后重生成 rs 前缀快照（--check 只校验）
python3 tools/si_coverage.py                  # 自举 .si 行覆盖率：源码级探针 + atexit 计数器（约 13 分钟；
                                             #   report / uncovered 子命令重看上次结果，产物在 /tmp/silu-si-cov）
tools/rust_coverage.sh                        # Rust 神谕行覆盖率：cargo 原位插桩构建，退出时还原并核对
                                             #   sha（约半小时；期间别在这棵树跑门禁——神谕是插桩版）。
                                             #   收尾有对照（tools/cov_control.py）："必须被执行"的函数表
                                             #   在完整 profile 上全过、在只含末尾几个分片的 profile 上
                                             #   报红，否则这次测量就是红的；`--cases` 只跑对照
export PATH="$HOME/.cargo/bin:$PATH"        # cargo 常不在默认 PATH
$PY312 reference/diff_harness.py ir fe rustfe    # 前端 IR 平面，37/37
$PY312 reference/diff_harness.py ir fe pyir      # 自举前端 vs Python 前端，37/37
$PY312 reference/diff_harness.py ll conv rustconv # 完整 .ll 平面，36/36
$PY312 reference/diff_harness.py ll conv pyll     # 自举转换器 vs Python 转换器，36/36
$PY312 -m pytest tests/test_asan_runtime.py -q   # 内存安全门禁（真 ASan，约 1 分钟）
$PY312 -m pytest tests/test_asan_compiler.py -q  # 编译器自身跑真 ASan（慢层，约 3 分钟）
$PY312 tools/probe_battery.py                 # 探针电池：语义门禁的钉 + 探索探针 × 6 平面对拍
                                             #   CPython（约 3~8 分钟，看机器负载；-k/-p 取
                                             #   子集；偏离 tools/probe_battery_baseline.json
                                             #   即红）。末行摘要含 parity 与 panicmsg 清单
./siluc1 < benchmarks/fib.si > /tmp/ref.ll                  # Python 平面参考输出
reference/rust/target/debug/silu-conv benchmarks/fib.si > /tmp/rust.ll
cmp /tmp/ref.ll /tmp/rust.ll                # 前缀恒定，可整文件比
SILUC_DAEMON=1 ./siluc prog.si -o prog     # 经 daemon 编译（重复编译 ~0ms）
./siluc --serve                            # 常驻编译服务（空闲 300s 自退）
```

注意：`silu-conv` 通过子进程调同目录 `silu-fe`；`.si` 路径按当前工作
目录解析，**一律从仓库根运行**。命令里的 `python3` 一律指
`/opt/homebrew/Caskroom/miniforge/base/envs/py312/bin/python3`（裸
homebrew python3 无 llvmlite，CLI 会静默隐藏 build/llvm/verify 子命令）。
**harness 开跑前按源码 mtime 自动重建 `siluc1`/`silu_fe` 并 `cargo build`**
——门禁不会再跑在陈旧二进制上。**lint 属于门禁**：`tests/test_lint.py`
跑的就是 CI 的那条 ruff 命令，pytest 全绿即蕴含 ruff 干净。

## 当前状态锚点（2026-12-24 核对）

- **审计后续（2026-12-24 夜，`d49219d`…`e33e7e9`，逐条与实测数字在
  `reference/STATUS.md` §四顶部）**：运行期才出现的 None 在两个 typed 平面上是空指针
  读（`n <= 0` 静默答 False、`n * 2` 段错误；驱动的 LTO 链接把它折叠成 poison——
  "在 siluc 下没问题"不是证据）→ 运行时入口判空，按 CPython 文案报 TypeError，ir2c
  同日跟上（它对不可迭代的盒子静默零次循环、`len`/`int`/`float` 答 0）；
  `print(sep=/end=)` 字面量含 `%` 曾被当成 printf 格式；证明器的末行只说检查了什么、
  `INT64_MIN // -1` 能报出来、Z3 unknown 不再丢路径；转换器对"2000 函数 × 2000
  模块名"的模块 105 秒 → 2.5 秒（字节不变）；压平器对残留的 `try`/`with` 响亮拒绝；
  自举依赖表 = `silu/*.py` 全部模块（此前改 `importer.py` 不触发任何重建）。
  **仍开着**：CI 卫生（分片不均、无 `concurrency`、慢层名单三处手抄）、靠时钟的测试、
  固定 `/tmp` 文件名的测试、FFI 无白名单（设计裁决）；公开仓缺 v1.19.0/v1.20.0/
  v1.24.0/v1.25.0/v1.25.1 的 release、XProtect 的开发者工具设置、嵌套 lambda 的深度
  边界——都是用户的决定。
- **typed 平面 + C 后端（ir2c）"可能未赋值"的读取 → UnboundLocalError /
  NameError（2026-12-08，STATUS §四；12-04 记的"最高优先"项）**：`def f(n):
  if n: x = 1 / return x` 在编译平面上读槽里的残留值（int 打印 `8661696536`，
  str 段错误）；函数读模块在它被调用之后才绑定的变量打 0。现在 `_bind_checks`
  （`silu/typed_codegen.py`，自举孪生同一份源码）在 IR 语句树上做定值分析，
  可能未绑定的读点先查一个入口块 i1 标志（绑定语句清零）再 `_panic_if`；模块
  层的标志是全局，`_late_module_names` 给出函数读到的晚绑定模块变量。**定值
  完整的程序字节不变**（语料 36/36、基准与示例 51/53 逐字节相同）。Rust 神谕
  移植同一套分析、遇到就按名拒绝（没有标志的降级）。C 后端（`selfhost/ir2c.si`）
  同步补齐 `MOD_LATE` 文件作用域标志、模块级 `flag_set`、以及函数内名字/属性读
  检查（排除形参与局部量 `not self.var_declared(nm)`），此前留在
  `MUST_PANIC_TYPED` 的两条晚绑定钉已并入 `MUST_PANIC` 进探针电池（模块级 25
  探针 ir2c 13 → 21 MATCH，0 静默错答案；属性基座走 `self.expr` 顺带修掉
  `a09_instance`）。93 个形状两个 typed 平面与 CPython 同退出码同类同文案。
  分析是保守的：循环只有在对常量范围、非空字面量或"只绑定过一次且绑的是非空
  字面量"的名字时才算必然执行；其余循环的目标在循环后算"可能未绑定"——带检查，
  运行时已绑定则通过。
- **三前端一致 + 比较链惰性求值（2026-12-07，STATUS §四）**：`_parse_file`
  在入口文件与每个被导入文件上跑两张规则表——解释器自己的（哪个平面都
  跑不了）与前端自己的（解释器按 CPython 跑得对、没有编译器翻译得对）；
  编译入口两张都拒，解释器只跑第一张（它仍是参考平面：for/else、`x **= n`、
  多 `for` 推导式、单行块、带 `in`/`is` 的比较链现在在解释器上照 CPython
  跑，编译平面按名字拒）。`tests/test_frontend_agreement.py` 127 项。修掉：
  for 目标非名字（pybuild/C 后端曾答 `[9, 9]`）、`x **= 3` 是普通赋值、多
  `for` 推导式答错、`if __name__ == "__main__":` 编译成 `pass`、被导入文件
  绕过关卡、两个文件绑定同一个模块级名字被静默内联（`import collision`）、
  导入模块名在模块级再绑定（`import alias reused`）、与导入模块同名的形参
  读成模块全局（`7 7 7` 应 `3 3 7`）、比较链全部操作数先求值。扫描：750 个
  程序上 144 分歧 / 9 IR 差 → 1130 个程序上 0 / 0。
- **C 后端（ir2c）重写落地（2026-12-07，STATUS §四）**：`selfhost/ir2c.si`
  围绕一个值模型重写——每个操作数从左到右各求值一次、落到发射器知道
  种类的临时量；被赋过多种值的名字从第一次赋值起就是动态的；没有降级
  的构造按名字拒绝（`ir2c: ...`），绝不输出近似字节。新门禁
  `tests/test_ir2c_semantics.py`：50 个程序，参照 = 真 CPython（记录类 =
  参考解释器）；旧后端 50 个全错（22 拒绝、9 个 C 被 clang 拒、1 段错误、
  18 答错），新后端 50/50。修掉的形状：增强赋值/下标/print 实参的求值
  顺序、str 读出容器的所有权、range 循环变量与 dict 循环序、
  `enumerate` 的 `start`、未绑定局部量（原来答 0）、未注解形参按调用点
  推断、`x is None`、dict 打印/repr/min/max/list `+` `*`、
  `INT64_MIN // -1` → OverflowError、None 作 str 实参编译期拒绝。电池
  ir2c 平面 127/244/2/3/3 → 165 MATCH / 213 REJECT / 1 DIFF（已文档化）/
  0 BADCODE / 0 CRASH；`tests/test_asan_ir2c.py` 的 `OPEN_C` 清空。
  **`pjv` 桥按形状识别**：只对自举源码里的 Json 节点类（`JValue` 带
  kind/n/s/arr/key + `JKind` 枚举）发射，同名记录类走通用实例装箱。
  **仍开着**：ir2c 编不了自己的源码（响亮拒绝，见 STATUS §四）。
- **动态→typed 列表交接的误编译（2026-12-06，STATUS §四）**：
  `pylist_to_rawlist` 对实例盒读了 class id（被调方把 1 当记录解引用，
  三个编译平面段错误；最小复现 = 记录列表字面量传 `list[Rec]` 形参）；
  str 列表字面量给动态 ABI 被调方也曾走 int 解箱。已修并钉住。**测试
  基建线索已修（3aa90a2）**：`_ensure_siluc1()` 只看 `selfhost/*.si` 的
  mtime 曾让自举平面假绿——现在委托 `ensure_siluc()`。
- **wasm 后端第二次审计修复落地（2026-12-07，STATUS §四）**：第二套审计集
  （1,498 个探针，`/tmp/wasm_audit2c/`）在上一轮后端上是 93 个静默错答案 / 66 个
  该抛不抛 / 1 个挂死 → **988 对 / 483 响亮 / 17 个已文档化的类型化答案 / 10 个
  CPython 抛错而它退出 0**（其中 6 个是记录类程序、解释器答案相同；1 个是 2000
  层递归、原生平面同样跑完；3 个是函数在模块赋值前读模块全局——pybuild 也答
  0，语言级线索）。第一套（581 个）保持 422 / 148 / 9 / 2。修掉：defined 标志
  （只在控制流可能没到过的地方绑定的名字）、LIVE 局部量（if/match 汇合后可能
  持有两种类型：其后语句按类型组合各发射一份）、操作数种类检查（`xs[None]`、
  `len(None)`、`"a" < 1`、`"a" == 1`、`xs == 5`、list[float] 传 list[int]
  形参…）、int 进 float 槽、bool 字典键、float 乘方的三种拒绝、`x /= 0.0`、
  `input()` EOF、迭代中改 dict 大小（原来死循环）、空容器形状定型的若干形状、
  `top_kind` 并入 `expr_type`。**顺带**：头注释逐条按探针重写（含"响亮但未
  设计"段）；清掉 4 组重复顶层定义（`list_kind`/`bound_reset`/`bound_add`/
  `loop_kinds_reset`——后者生效的那份是空操作）。**仍响亮**：局部量同时持有
  float 与另一种值（WAT 类型不匹配）；能力组 11（dict 相等、str/list/dict 方法
  族、推导式、f-string、切片…）未做。**别在同一文件里留下同名的第二个顶层
  定义**——后定义静默覆盖前定义，而函数里 `X = []` 是局部赋值（"重置"函数
  等于空操作）；`wasm_backend.si` 的探针对拍脚本 `/tmp/wasmfixprobe/batch.py`。
- **wasm 后端类型推断重做（2026-12-06，STATUS §四）**：581 个审计探针
  在旧后端上 152 个静默错答案（根因：模块级/函数级两套类型推断都默认
  落回 int）→ 一个类型函数、字面量按首元素定型、空字面量按首存定型、
  未注解形参/返回值按调用点推断、消费点要么正确要么 trap；range、
  `continue`、`for c in s`、按类型真值、`and/or` 取值、CPython 求值顺序、
  元组赋值、`print(sep=/end=)`、带步长切片。修后 419 对 / 153 响亮 /
  6 个是 Silu 全语言既定行为。门禁：后端 28/28（新增 10 例）、
  wat2wasm 53/53、语料 16/16、编译 31/31。探针集 `/tmp/wasm_audit/`。
  **改 `selfhost/wasm_backend.si` 后跑 `tools/wasm_gates.sh`**（重建
  web 产物）；新示例放 `wasm/examples/` 自动进门禁与 playground，但
  `wasm/test_run.mjs` 的 `INTERP_LOUD` 要手动加；三个门禁脚本接受
  `WASM_BACKEND=<path>`。
- **动态层语义六项（2026-12-06，STATUS §四）**：`{**a}` 族四前端拒绝；
  `x /= y` 让整型名字变 float；None 永不是 str（编译期
  `None cannot be used as str` / 运行期 `TypeError`，四编译平面同文案）；
  None 上的属性读写 → `AttributeError: 'NoneType' object has no
  attribute ...`；带非 `object` 返回注解的函数每条路径必须 return（落空
  编译期拒绝）；`INT64_MIN // -1` panic OverflowError、`% -1` 得 0。新
  测试 `tests/test_dynamic_semantics.py`（334 格）、`test_ir_invariants.py`
  +40。运行期才出现的 None 作为动态操作数（`None + 1`、`n <= 0`、`None[0]`、
  `1 in None`、`None()`、`for x in None`）曾段错误或静默答 False——**2026-12-24
  起运行时入口判空，按 CPython 文案报 TypeError**（见"隐式规约速查"的
  "运行时函数先判空再读 tag"）；源码里可见的
  None 字面量作操作数（`None < 1`、`1 in None`、`-None`…）自 2026-12-09 起
  编译期按 CPython 文案拒绝（STATUS §四）。**Rust 神谕自 2026-12-23 起镜像这一族**
  （`refuse_none_operand`，与 `refuse_instance_operand` 同形：按 IR 节点判
  `const None`），接在十个站点（八条臂）——`len`/`int`/`float` 的实参、动态双目臂与 str
  拼接臂的两侧、两个 pyobj 增强赋值臂的右值、`conv_dyn_for` 的迭代对象；此前
  23 个形状（`len(None)`、`int(None)`、`float(None)`、`'a' * None`、`s + None`、
  `'%d' % None`、`xs[0] += None`、`for x in None`，模块级与函数内）typed 平面
  拒绝而神谕静默出 `.ll`，出的程序一运行就读空指针（`rawstr_parse_float(i8*
  null)`、`pyobj_mul(box, null)`、`pyobj_iter_keys(null)`）。typed 平面新增
  "按字面量拒绝"的规则时，神谕同加一个站点；找漏站点用形状扫描（394 个 None
  字面量形状，typed 拒绝 ⊆ 神谕拒绝），不是读源码。
  **并行工作树须知**：siluc 驱动的运行时缓存槽已改为按内容分槽
  （`~/.cache/silu-runtime/driver/rt-<key>/`，key = siluc1 字节 + clang
  版本行的哈希；daemon socket 与 builds.log 都在槽内）——不同编译器/不同
  clang 不再互踩；旧驱动仍写槽外的 `rt.ll`/`rt.o`。稳妥起见并行门禁仍
  建议每棵树私有 `XDG_CACHE_HOME`；`tools/wasm_gates.sh` 用固定的 /tmp
  文件名，同一时刻只能有一棵树跑。
- **ASan 门禁扩充（2026-12-06，STATUS §四）**：真 ASan 下新增五个
  模块——MUST_PANIC 程序、探针电池里被接受的全部程序、前缀中没有门禁
  程序到达的运行时函数的到达程序、C 后端（ir2c）的输出、以及"每个
  运行时函数都可从门禁程序到达"的不变量（`tools/runtime_reach.py`）；
  `tests/asan_programs.py` 是各门禁共用的程序定义。55c0f4f 上
  615 passed / 115 skipped / 13 xfailed、0 报告。**未修的内存安全问题钉
  在 `tests/test_asan_open_reports.py`**（strict xfail：None 是 NULL
  pyobj*、装箱运行时先读 tag 字再判空；`x: str = None`；`d.update()`
  缺参补 null）——修好即红，同时删钉。CI：fast 作业超时 30→45 分钟、
  gates 作业 60→90。**合入须知**：给前缀加运行时函数的补丁会让
  `test_runtime_reachability` 变红——在 `tests/test_asan_reachers.py`
  补到达程序，或带证据加 allowlist。
- **电池即语料（2026-12-06，STATUS §四）**：探针电池新增两个跨平面判定，
  基线多两节（`parity`、`panicmsg`），只许缩短。①**PARITY**：siluc1 与
  silu-conv 都接受的每个探针，两份 .ll 用 ll 门禁同一把尺子比（只遮
  target triple/datalayout；槽号、块标签、局部名、全局名原样比——实测
  没有"合法不同"的名字，归一化槽号会藏掉记账漂移）。341 探针：83 个
  两者都接受，52 一致、**31 分歧**（0 个纯槽号漂移；12 个 `int()/float()`
  标签分派未镜像、5 个形参推断 py 有 rs 无、5 个 str 盒的打印形状、…，
  逐条原因写在基线的 `parity` 节里）。②**PANICMSG**：五个编译平面的运行期
  失败文本须一致；41 个探针中 **4 个不同**（基线 `panicmsg` 节）：`.ll`
  运行时对 `//`/`%` 除零一律说 `division by zero`（CPython：`integer
  division or modulo by zero` / `integer modulo by zero`，ir2c 是对的）、
  `KeyError: key not found` vs `KeyError`、pow 溢出两种文案、以及 rs 把
  `list.index` 按方法名派进 str 族（calls 线在修）。新分歧 = NEW（红），
  修好 = STALE（红，`--update-baseline` 删条目）；电池末行即摘要。测试
  `tests/test_probe_battery.py`。
- **嵌套函数按词法作用域链提升 + Rust 神谕注册表跨函数污染（2026-12-06，
  STATUS §四首条）**：提升 pass（`silu/nested_hoist.py` 及 `silu_fe.si`、
  `main.rs` 两个孪生）过去把一个外层函数里的**所有**嵌套函数都命名为
  `<外层>__<名字>`：两个并列嵌套函数各有内层 `b` 时撞成同一个
  `outer__b`（后者覆盖前者：`a() + c()` 答 4 应 3，pybuild/siluc1 静默；
  Rust 平面 clang 重复定义）；与外层同名的嵌套函数调用到自己（死循环）；
  先调用后定义的兄弟函数没被改名，落到同名模块级函数（108 应 8）；捕获
  判定对"恰有同名模块全局"的自由名一律放行 → 嵌套函数静默读成全局
  （`n = 1` 下读外层局部 `n`：得 2 应 6，三个编译平面同错，解释器对）。
  现按作用域链工作：每个函数先登记自己声明的嵌套函数再改写、名字按
  外层链逐级拼接（`outer__a__b`）、沿外层链任何一层绑定的名字都算
  捕获。同一函数里同名嵌套函数定义两次、提升名与模块级名字相撞、
  函数内定义类——一律响亮拒绝。**语料 IR 逐字节不变**（语料没有两层
  以上嵌套）；新钉板 `selfhost/nested_scope.si`（ir 36/36、ll 35/35）。
  连带：① `funcref` 节点三处解析只查动态 ABI 函数表 → 带注解的嵌套
  函数作为值被拒 "funcref to unknown function"（无注解 lambda 恰好
  能用），改为与"模块函数名作为值"同一规则（静态目标走 PObj-ABI
  thunk）；② 自举/Rust 前端不认零参 lambda（`f = lambda: 7`）——已补；
  ③ **Rust 神谕跨函数注册表污染**：函数内登记 list/dict/pyobj 局部量
  或对象形参时也推进**模块级**注册表，下一个函数读同名全局时按被污染
  的种类取值——`g = 1` 下某函数有局部 `g = [1, 2]`，其后任何函数的
  `g + 1` 都把 int 当 list 头 load（生成的程序段错误；pybuild/siluc1
  正确；不需要嵌套函数即可触达）→ `convert_func` 入口快照、出口恢复
  模块级名字注册表（`ModuleNames`），7 个 CRASH 形状转为 MATCH；
  ④ 修主树 HEAD 的红测试 `test_generators_drop_rebound_inherited_entries`
  （eb4ea95 把弹出逻辑收进 `_forget_module_bindings` 后源码级审计没
  跟上，红到 19b9d16）；⑤ 两个孪生的内建名表补齐到与 Python
  `_BUILTIN_NAMES` 相同的 36 项——缺 `getattr/setattr/hasattr/bytes/
  bytearray/id`，嵌套函数引用它们时孪生误报 captures、Python 前端
  放行（三前端分歧；转换器两侧对这类调用都响亮拒绝）；wasm 编译
  门禁（`wasm/test_compile.mjs`）的默认清单加入 `nested_scope.si`
  （31/31 逐字节）；⑥ 模块级绑定名取全：提升 pass 的 `global_names` 原来
  只收 `assign/ann_assign` 与 def/class，模块级 **for 目标、元组赋值、
  if/while 体内赋值、match 捕获**不算全局 → 嵌套函数读它们时三个前端
  一致误报 captures（合法程序被拒）；现在用同一个绑定名收集器
  （`_collect_assigned_names` / `hoist_collect_bound`）取模块全部绑定。**教训**：(a) "同名即同一个"的扁平改名表在
  有任何嵌套结构时都会撞——改名必须带词法作用域；(b) 判"是不是捕获"
  看的是外层链有没有绑定，不能看模块里有没有同名全局；(c) 神谕里
  凡是"函数内也往模块表里 push"的注册表都要在函数边界恢复——
  `retain(is_declared)` 挡不住与已声明全局同名的局部量；(d) 全量
  gates 的 pytest 层没跑完就没有结论：主树 6ca462c 的那次后台运行
  在会话中断时被终止，红测试因此多活了三个提交。**rs 神谕字母表
  缺口**（一律 bail）：带嵌套函数的方法（method base type）、funcref
  表达式、bool/set 局部量、函数内 `pass`。
- **作用域：函数局部量不继承模块全局（2026-12-05，STATUS §四）**：
  Python 平面在函数入口只弹出"重新绑定名字"的实例种类，保留标量种类
  → 局部量沿用模块全局的表示：`n = 1` 下的函数局部 `n = "x"` 使
  `len(n)` 得 **0**（静默错答案，pybuild/siluc/siluc1 同错）、`n = 2.5`
  运行期错报 `float cannot be used as int`、`ws = ["a"]` 下的局部
  `ws = [1, 2]` 编译期错拒（解释器一直是对的）。修复：
  `_forget_module_bindings`（两个函数体生成器共用）对函数体内重新绑定
  的名字弹出类提示、**种类**与槽位，局部量的种类取自本函数自己的赋值；
  读先于首次赋值仍是 UnboundLocalError 文案（`_scope_rebound`）；函数
  出口的 rawstr 释放按"本作用域自己分配的槽"判（`_scope_local_vars`），
  不再按名字排除模块种类（遮蔽 str 全局的局部 str 曾泄漏）。**语料
  .ll 字节不变。** **rs 神谕同修**（它把函数局部 `xs = [2, 3]` 直接
  写进模块全局，打印 `2 2`）：`conv_assign` 里"函数赋值过且尚无局部槽"
  的名字走 auto-decl 臂（`shadow`）；Json 元素 / `w = vocab[k]` 两个
  只会造全局的特例臂补函数局部路径（`FN_JSON`；局部 str 的 null-store
  silent 在基座 load 之后）；名字读取先问函数注册表再问模块注册表
  （`has_fn_slot`，两处分发同改）；函数内推导式目标遮蔽模块类型名
  一律 bail（曾把目标写进模块槽）。**新钉板 `selfhost/scope_shadow.si`**
  （25 个形状；ir 35/35、ll 34/34）。**结构不变量**
  `test_corpus_functions_never_store_into_a_module_global`：非 main
  函数的 store 指针只可能是 `__silu_line`（全语料 0 例外）+ 探测器
  自检；语义门禁 +9 钉 +1 拒绝钉（另一种类遮蔽的三个在旧代码上红）。
  **rs 神谕字母表缺口**（一律 bail，非错字节）：bool 局部量与返回
  bool、`if <int 名字>:` 真值判断、打印 list[str] 全局、`pass`、遮蔽
  实例、for 目标遮蔽全局。**ir2c 作用域本身正确**，探针时发现两条无关
  线索（见 STATUS §四）。**教训**：按名字查的模块作用域表（种类、
  类提示、出口释放表）都会替同名局部量作答——新增任何名字键注册表
  时，查询前先问"这个名字在本函数里有没有自己的槽"。**CI 认知更正**：
  push 触发的 CI 只跑 `fast`（ruff + 快层 pytest）；`ci.yml` 的
  `gates`（慢层）只在 schedule / workflow_dispatch 时跑，**tag 的慢层
  在 `release.yml` 的 gates 作业**（macOS；2026-12-12 核实，此前本文
  写成 tag 也跑 ci.yml 的 gates 是不准的）；`wasm` 在 ci.yml 里于
  schedule / tag / dispatch 跑。本地 `tools/gates.sh` 才是全量；wasm
  层已接进去（`tools/wasm_gates.sh`，全量模式默认跑、
  `--no-pytest --wasm` 单独加、缺工具链明确报 SKIP）。
- **字符池 + 解释器 + C 驱动 + 增强赋值顺序（2026-12-05，STATUS §四 前四条）**：
  ①**单码点池块永不写**（db3a0a6）：`c = s[0]; c += "x"` 把共享池块
  原地改写，此后每个 `"x"` 都成 `"cx"`（四个编译平面同错）→
  `rawstr_append` 写时复制并**返回有效缓冲**、两个窄窗发射点存回
  （rs 镜像同形）；`rawlist_str_copy_into` 不朽目标当 null 目标新分配；
  顺带修"复用缓冲不清码点偏移缓存"（`"aé"`→`"éa"` 同形替换命中陈旧
  表项，按旧边界切片、输出非法 UTF-8）。前缀 487,785B。
  ②**解释器执行前拒绝子集外构造**（4f9ddb8）：没有 visitor 的节点
  基类会执行其子节点（`try/except` 静默改变结果、`print(*xs)` 打印
  None）→ `visit_Module` 表驱动预检 + `generic_visit` 拒绝；另修
  `"abc".upper` 取属性即崩、生成器表达式作用域泄漏、增强赋值求值顺序。
  ③**C 驱动真 ASan 六项**：daemon 回复 1 字节堆越界写、无界栈缓冲、
  缓存文件负长度、`select` EINTR 被当超时、socket 路径截断、缓存键漏
  导入模块。④**增强赋值目标在前**：编译平面先求右值
  （`xs[idx[0]] += f()` 得 `[10, 25]`）→ 五个下标臂与 rs 镜像同序，
  新钉板 `selfhost/aug_order.si`（ir 34/34、ll 33/33）；连带修 rs
  神谕两处错误字节（动态列表 aug SIGSEGV、`-> int` 函数返回装箱值
  产出非法 IR）。**教训**：(a) 探针电池曾用严格 UTF-8 解码平面输出，
  非法字节让门禁崩溃而不是报 DIFF（已改）；(b) 含 Silu 记录类的探针
  CPython 不是参照，用 `tools/pycompat.py` 或解释器；(c)
  `~/.cache/silu-selfhost` 全局缓存按 mtime 判新旧且所有 worktree
  共用——在旧 worktree 里跑 `test_pipeline_fixed_point` 会拿别的新树
  产物来比而假红；(d) "修前变红"要在**同一棵树的新解释器 + 旧转换器**
  上做（旧 work树里解释器也是旧的，两边同错会假绿）；(e) 语义门禁里
  新增的钉会进探针电池——ir2c 还错的形状先别钉，否则电池红。
  **wasm 后端同错两个形状**（与 ir2c 线索 6/7 相同：函数内 `w = words[1]`
  得垃圾长度、`for i in range(n)` 之后读循环变量 trap），见 STATUS §四。
- **打磨轮全清单收口（2026-12-04，STATUS §3.39 / §四）**：v1.26.0 是
  当日的最新已发 tag（2026-12-12；其后 v1.27.0 于 2026-12-18 发布）。
  **电池二轮 P1 清单 ①–⑪ + 同名二次 ann_assign + `dict[str,str].get(k)`
  一参响亮拒绝 + 矩阵探针扩充全部完成**：
  - **探针电池 `tools/probe_battery.py`**：已扩充至 **301 个真 Python
    程序 × 6 平面（1,806 格）**接进 `tools/gates.sh`；**interpret /
    siluc / pybuild / siluc1 / rust 五个平面全部 0 OPEN BUG / 0 BADCODE /
    0 SILENT / 0 CRASH**（仅余已文档化的边界与 ir2c 已知差异，记在
    `tools/probe_battery_baseline.json`）。
  - 本批收口：①`int(s)`/`float(s)` Python 字面量语法四侧根治（cfe6ddf）+
    `test_float_literal_range` 遗留二进制修复（10bbb89）；④+⑤浮点最短往返
    repr（1e15 阈值与次正规数，87,058 double 对拍 0 差）+ `float **` 溢出/
    零负次幂/负数非整次幂响亮 panic + `llvmlite_text.py`/`llvmlite.si`
    谓词兜底 `ge` 根治（b3da9c6）；③+⑦set 打 `{...}`/`set()`、`str(容器)`
    与 `f"{容器}"` 走 repr + `rawstr_repr_escape` 三连 bug 根治（a45a722）；
    ⑥+⑧`del 局部名` 全平面响亮拒绝 + 类型化 `str * int`（101cd65）；
    ⑨共享解析关卡拒绝非 `@export` 装饰器（d73eda2）+ `siluc_main.c`
    驱动缓存原子写入消并发竞争（cb2c32f）；⑩ir2c 5 处表达式/调用兜底 0
    改响亮（83 格升级，连修 `silu_fe.si:1123` list_comp 与 `gen_for`）+
    rs `len(repr/str)`（ef8a67c）；`dict[str,str].get(k)` 一参四侧响亮
    拒绝（819509a）；②无注解函数落空返回 `None`（`definitely_returns`
    门控，0922557）；同名二次 `ann_assign` 实例槽 `inttoptr` 复用（撤掉
    `silu_fe.si` `scan_tok` 绕行，d263fae）；⑪rs 神谕 17 格 OPEN BUG
    全清零（67f11a7）；11 枚矩阵探针 + `_coerce(I1, F64)`（`float(False)`）。
  - 前缀快照 485,652 B（tagged 8,881 B）；**循环状态**：定时器已于
    2026-11-28 按用户要求删除，打磨循环改为手动续跑（手册
    `reference/POLISH_LOOP.md`）。**新文档 `docs/python_differences.md`**
    已同步全部最新语义与边界。**教训**：node 层 wasm 门禁不在本地
    gates.sh，本地全绿 + CI wasm 红的组合已出现两次；IR 里 assign 纯名字
    目标是字符串、属性目标是列表节点，对字符串 JValue 调 tag() 段错误——
    判形状用 `.kind == JKind.STR`。
- **内存安全轮（2026-11-26 续，STATUS §3.37）**：追查
  `gates-last-failure.log` 里一条被我当成"门禁竞态"的瞬态失败，
  发现 macOS 崩溃报告目录里有 **5 份 `siluc1` 段错误**。真 ASan
  （`tools/asan_run.py`）逐个定位，全部修到根因——
  ①`pystr_cp_entry`/`rawstr_cp_off_at` 的码点偏移表为写哨兵多转一轮，
  读 `data[len]` 越界 1 字节（缓冲恰在分配区末尾时段错误）→ 改成
  与计数同一谓词的一次有界逐字节扫描；②`rawstr_append` 的 realloc
  可能在拷贝之下释放源缓冲（`s = s + s`：use-after-free + 错误
  尾部）→ 源在自身缓冲内时走"分配-拷贝-追加完再释放"；③`str.find/
  rfind/index` 返回**字节偏移**而非码点下标（非 ASCII 串上
  `s[s.find(x)]` 取错字符；四处实现同修：两转换器平面、rs 经前缀、
  ir2c）；④**自举转换器对"typed 实例列表元素 + 属性赋值"必崩**
  （10-25 起）：`_field_slot` 的 `str(inst_ptr.type) == "i64"` 在孪生
  里恒假（孪生的类型记录没有 `__str__`），裸 i64 字被当指针用；
  `selfhost/ir2c.si` 正是这形状，从未被 siluc1 编过而无门禁覆盖
  → 改缓存类型比较；文本渲染器遇空操作数响亮报错；⑤变更方法的
  返回值：`r = d.clear()` 的 void store（非法 IR）、`xs.append(x)`
  返回列表自身 → 绑定 None（按方法名判定 `_NONE_RESULT_METHODS`；
  方法表的 `has_result` 列从未被读取，对 startswith/endswith 也是
  False，读它会把转换器自己的 `_is_inst` 拖垮）。
  **此前所有"ASan 零报告"都是空泛的**：clang 只插桩带
  `sanitize_address` 属性的函数，`.ll` 输入没有这个属性——`clang
  -fsanitize=address x.ll` 链接了运行时却什么都不检查。新门禁
  `tests/test_asan_runtime.py`（124 项：语义用例 × 双平面 + 内存形状
  + 语料，约 1 分钟，fast 层）与 `tests/test_asan_compiler.py`（34 项：
  **编译器二进制自身**跑真 ASan 编全部语料 + ir2c.si + 自己的转换器，
  无报告、rc=0、与普通二进制逐字节一致；慢层，约 3 分钟，CI 的
  gates 作业）——都先给每个 `define` 加属性，再用一个已知越界读证明
  工具链有效；对修复前的代码实测会红。前缀 422,537B。
  **已文档化的边界**：`upper()/lower()` 只映射 ASCII（非 ASCII 字母
  原样），Unicode 大小写表待裁决；`print(a, b)` 逐个求值并立即输出
  （后面的参数改了前面的可变参数时与 CPython 不同，解释器同 CPython）。
- **语义轮（2026-11-26，STATUS §3.36）**：304 探针扫出的"门禁全绿
  但答案错/崩"的一批根因修复，全部先 CPython 对拍再动手——
  ①**容器边迭代边改**：typed dict 循环改按 entry 数组走（插入序，
  reindex 保序、覆盖写不再 reindex），每步核对 count/filled/keys
  指针，结构变化即 `RuntimeError`（旧实现一次性抓 table/keys/vals，
  体内一次扩容就踩释放内存）；动态 dict/set 加 `pyobj_dict_*`
  监视运行时；list 循环改活动长度（工作表惯用法）；str 循环体内
  重绑定走快照拷贝（return 路径经 `loop_str_cleanups` 释放）。
  ②**推导式**：元组目标绑定（三个前端都解析，此前两个拒绝、
  Python 平台静默给 `[2, 2]`）+ 目标作用域（遮蔽的名字还原，
  typed 槽仅在可迭代对象声明元素种类时解箱）。
  ③**dss 借用语义**：`_mark_borrowed_str`——`d[k]`/get/setdefault
  的结果归 dict 所有，赋值拷贝、语句释放跳过（旧实现语句形式直接
  free 掉 dict 自己的缓冲）；`dict[str,str]` 可作参数种类。
  ④其余：`del xs[i]`、dict `==` 内容比较、`s += f()` 单次求值、
  strbuf 非常量构造、IEEE-754 边界字面量、pow/range/count/kwargs。
  ⑤**ll 门禁带 verifier**（diff_harness 对逐字节一致的模块跑真
  llvmlite verify）：del 运行时的 phi 不支配整段会话没人发现——
  clang 照样汇编、四平面字节一致，只有 pytest 红（164 个）。
  ⑥自举前端 `hoist_module` 漏了 nested_hoist 的 isinstance 守卫，
  模块级 `h.n = 5` 直接崩（已钉 record_global.si）。
  语料 33 文件（selfhost/comp_unpack.si）；门禁 ir 33/33、ll 32/32
  （含 verifier）、语义门禁 tests/test_semantics_vs_cpython.py
  （Python 平面 + 自举平面各跑一遍，现 231 项）。**rs 神谕的字母表
  缺口**（一律 bail，不是错误字节）：typed dict 作函数参数、typed
  dict 循环、typed 槽的推导式遮蔽、模块级 str `+=`、整只 dss dict
  的 print、函数内实例属性赋值、`str.rfind`、`print(s[i])`。
- **oracle 形状补齐轮全收口（2026-11-22 深夜，e74c38a→6ce0680）**：
  §3.32 五项全部落地——①rs dss 2 参族（get/pop/setdefault tail PStr
  臂 + py 求值顺序对齐：pop/get 键先、setdefault 默认值元组先）②rs
  dss/dii aug（dict 门修复 dii 静默走 list 形状的错误字节）③rs 非空
  dict 字面量（dsi/dss/dii × 全局/局部；局部字面量曾静默变空 dict）
  ④钉板扩容（dict_str.si membership/2 参族/aug/字面量/读拼接 +
  dict_ops.si dsi/dii 字面量）并**当场抓获三平面共有无效 IR bug**
  （aug concat i64 位传 i8* 形参、str 值 set 传裸指针——clang 宽容/
  text 层不校验，真 llvmlite verifier 拒绝；py 参考+flat 孪生+rs 三处
  同步修复）⑤动态 dict pop 语义（1 参 miss KeyError panic、2 参 miss
  返回默认含 None；dict_pop+dict_pop_def 双域 ABI + 双 dispatch +
  方法表按参选函数；const_prefix.ll 重生成 391,059B + rs 快照同步；
  前缀快照必须止于 `}\n`）。全门禁绿：ll 30/30、ir 31/31、pytest
  1398+4/3、wasm corpus 16/16、backend 18/18、wat2wasm 43/43、探针
  28 枚双平面字节+执行一致。
- **v1.24.0 已发布 + §3.33 四项后续收口（2026-11-22 深夜，d83c3bb→
  343bc93）**：cp_offset 死函数退役（前缀 390,013B）、rs str `-=`、
  rs dsf/df 整族（+float 全局声明 SOLAR_MASS 约定修复）、rs object
  全局/重赋值、**strbuf ctor 单次转换语义修复**（双 pop 副作用 bug：
  `strbuf(d.pop("a"))` hit 曾变 KeyError——x2 探针，双平面字节一致
  且同错的第四形态）。39 探针 + 全门禁绿（pytest 1402/3）。
- **§四 TODO 全收口（2026-11-24，c5ebb98）**：g-#10 推断分歧闭合
  （str 返回 builtin/方法 → RAWSTR 推断 or-链 + rs 模块上下文 str
  auto-decl + EOF 悬空空行修复；input() 静态 str 化后两个测试动态值
  源换 1 参 get phi，拒绝契约保留）；51 探针 + 全门禁绿（pytest
  1403/2）。**STATUS §四 无遗留可行动项**——剩余全部用户门控（P7
  立项 T1/T3 未触发；PROPOSALS 六提案须裁决，硬约束 4）。换客户端
  第一站 = STATUS.md §3.35。
- **dss 收敛轮全绿（2026-11-21/22，53a0942/27b074c/dde4097/9baa855/
  bdb35e7）**：dict[str,str] 四平面表示统一 RAWDICT_SS（py 从动态
  dict 切换），语料 29 文件（第 8 枚能力钉板 dict_str.si，406,041B
  双平面逐字节）；rs 三处被接受但错误的字节（int 装箱 phi/裸指针
  十进制/bits 当指针 free）执行探针抓获并修复（dde4097，铁律）；
  ir2c dss 臂（27b074c）；门禁 ll 30/30、ir 31/31、pytest 1398/3。
- **P9 收口：ll 22/22 全绿（2026-11-18，34c2a61，STATUS.md P9 第七轮）**：
  codegen 层 concat/临时值所有权追踪跨 ll 全语料逐字节一致（silu_fe
  首次）。残差全归因（形状序列法——槽号多重集比对被 free 占槽漂移污染，
  不可用）：6 个额外 free 全是 push 参数 coercion 临时；json_quote 是
  集合交换（py free coercion 泄漏 char1 / rs 反向）。修复三点：py push
  臂 kind 门释放（**RAWSTR 实参的 _coerce 结果是 list 持有的 copy，
  释放 = use-after-free**）、py const 融合预 coerce 处 char1 相位门注册、
  rs 逐侧 pause 门 + 两个 push 站点扩展。**仪器化退役教训**：
  SILU_TRACE_CONCAT 的 `import os as _os` 使新编 siluc1 读未定义全局——
  仓库根二进制曾是仪器化前旧物（门禁跑的是旧 py 平面）；调试仪器化
  随调试结束立即摘除。门禁全绿：ll 22/22、ir 23/23、pytest 1374/3、
  corpus 16/16、irvm 10/10×2、backend 18/18、wat2wasm 35/35、
  ruff 净、RSS 1.15MB（30 万链式 concat，修复前 6.1MB）。**版本重钉
  1.21.0**（v1.20.0 发布于 P9 输出变更之前）。
- **str 方法族四平面 + ll parity 29/29（2026-11-20/21，STATUS §3.28-3.29）**：
  strip/split(sep/ws)/replace/lower/upper/find/index/startswith/endswith/
  谓词/print-bool 全族四平面字节对齐（rawstr_replace 新 .ll 运行时：
  append 风格签名——首版 rawstr 指针签名把 len 读成数据字节，replace
  恒返回原串，native ≠ CPython 当场抓获）；**index 语义修复**（原
  list_index 通用分派对 str 接收者静默 -1 → str_find + ValueError
  panic）；str-method 前奏的急切接收者求值对 dict 方法也发（双重
  load）——dict 族移至 str 族之前；**局部 dict 槽域**（len/get/方法臂
  dct_slot 对齐）；**边界空行规则定版**（.ll = 每个 inter-function
  边界恰一空行，fn-fn 无空行——CONST→TAGGED、TAGGED→首用户 fn、
  fn→main 三处各一）。**教训**：①harness 的 ll 计数有平面二进制陈旧
  窗口——直跑 cmp 为准；②rs 的运行时前缀 = include_str 快照——新
  运行时函数必须重生成 const_prefix.ll；③str-method 前奏的急切求值
  对非 str 方法也是隐藏分支——族块按方法集合门控。str_methods.si
  四平面 = CPython（14 语句）。ll 29/29、ir 30/30、pytest 1395/3。
- **g-清单闭合：语料压力五轮（2026-11-19/20，STATUS §3.24-3.27）**：
  membership、pop/clear、dict 方法族（pop/setdefault/clear × str/int
  key）、局部 dict 全族、模块级实例全局（GLOBAL_TY 注册表 + 方法调用
  + ctor 字段上下文）、str-key store 验证（emit_pyobj_key_view 共享
  机器）、装箱 join、丢弃式 rawstr 释放、alloca 收集序——全部四平面
  字节对齐。**语料 22→27**（char_pair/list_ops/pop_clear/dict_ops/
  record_global/dict_local 六枚钉板）。**m5 执行比对三次当场抓获 C
  后端静默降级/SIGSEGV**（membership/pop_clear/dict_ops 三轮）；
  ir2c 语句级响亮化落地（expr 级 0 降级为设计线：自举链 C 前端一直
  带死值 0 工作，m5 执行比对守护值消费位点）。**教训**：rs 有两份
  平行 name-eval 分发（eval_expr/eval_mod）——改 name 语义必须两处
  同改；哈希探针必须与插入方同哈希；方法臂插入位置敏感（dict 臂
  无类型门曾截走 list 的 clear → SIGSEGV）。g-list 终态：g1-g12
  全部关闭或作废，唯余 dss 1 参 get（响亮 bail）。ll 27/27、ir 28/28、
  pytest 1392/3。
- **默认构建走运行时缓存（2026-11-18，STATUS.md §3.23）**：`silu build`
  470→210ms——运行时缓存快路径由 SILU_RUNTIME_CACHE=1 opt-in 翻转为
  默认（**=0 显式退出**，dynamic codegen 不缓存）；路径由 selfhost_build
  每日锤炼 + 18 基准 A/B 执行对拍背书。char_pair.si 入仓钉 P9 形状
  （ll 23/23、ir 24/24、corpus 计数 22）。
- **P8 match switch/br_table + siluc daemon（2026-11-17，STATUS.md
  §3.22）**：全 int 字面量 match 降为 LLVM switch（三 conv 字节一致）
  与 wasm br_table（backend+wat2wasm.si 新分支）；其余模式维持链式。
  门禁：ir 22/22、ll 21/21（新语料 benchmarks/match_int.si）、
  wat2wasm 34/34、corpus 16/16、backend 18/18、compile 21/21。
  **wasm br_table 三坑**：OOB 取 default 无需 guard；通配 body 必须
  在 match 块之外（br 到 match-exit = 退出整块）；索引字节先于 0x0E
  入栈。**siluc daemon**：`siluc --serve` + `SILUC_DAEMON=1 siluc
  file.si -o out` 透明转发（--object/--no-lto 不转发；直连路径零
  改动）；内容键缓存**重复编译 ~0ms**（vs 160ms），fork 隔离多任务
  无串扰；EOF 界定协议（verdict 永远最后一行）——**stderr 与协议
  共用 fd 会在客户端早断后静默破坏编译**。daemon 子进程必须恢复
  `SIGCHLD SIG_DFL`（父的 SIG_IGN 让 run_quiet 的 waitpid 拿到
  ECHILD 垃圾状态）。**缓存键（2026-12-05 起）= 主源文件 + 同目录
  全部 `*.si`（名字+内容，导入闭包的超集）+ `siluc1` 的 (mtime,size)**
  ——此前只哈希主源文件，导入模块变化或 `siluc1` 被替换后仍答
  CACHED。
- **irvm 字节码平面落地（2026-11-14 深夜，STATUS.md §3.21）**：
  Rust 平面 tools/irvm（f0e1de8）+ Silu 孪生 selfhost/ir_vm.si（单文件
  自包含，stdin 首行 "@dump" 选 dump 模式）。门禁两道（探针在
  tools/irvm/probes/）：执行差分 test.sh（vs ir_interp，9/9）、跨平面
  字节一致 bytecode_diff.sh（Rust dump vs 孪生 dump，9/9 逐字节）。
  **速度（fib28 总耗时）**：Rust VM 50ms / 孪生 native 60ms（内联热臂
  → 频次重排 → pc/end/sbase 寄存器化，115→84→60ms）/ monty 116ms /
  ir_interp 1.76s / AST
  解释器 ~15s（CPython 60ms 仍略快——C 级解释器）。Rust VM 曾
  0.775s——每指令 env 查询（调试残留）+ 每帧堆分配两连修后 15.5×；
  **VM 循环内禁止 env 查询/每帧分配**。孪生回物理栈模型（VDEPTH
  惰性栈是绕已修 bug 的变体，必然发散；FRAME_VBASE 声明未用 =
  RETURN 截断无落点）。连带修 conv rawlist_pop 清零 bug（双平面）。
  **编译链对比**：rustc -O 同 workload 固定 100ms（运行 <1ms）；
  siluc 缓存驱动 170ms（runtime 预编译 .o，只编用户部分）；默认
  `silu build` 530ms（clang -O2 全量 375KB IR 是大头）。
  思考文档 docs/interp_vs_comp.md、评测集 tools/irvm/eval.py。
- **v1.18.1 已公开发布**；发布链根因（GitHub 退役 macos-14 池）已修复
  入档。**tag push 用 tag 所在 commit 的 workflow 文件**，改 CI 后 tag 必须前移。
- 门禁全绿：ll **20/20（2026-11-14 深夜修复，见下）**、ir 21/21、
  pytest **1361 通过/3 跳过**。
- **ll 门禁失真修复（2026-11-14 深夜，STATUS.md TODO #1）**：str 字段
  赋值两平面双拷贝且字节序相反（Python copy 在 base load 前、Rust 后
  且多一份）——edae9f1（ir_interp 响亮化）以来 ll 实际 19/20 + 1
  ERROR，本会话首次跑 ll 门禁才暴露。修复：Python `_convert_field_value`
  门控 defer（赋值路径拷贝延到 base load 后，**构造器路径保持急拷贝
  ——构造器直接 store，丢拷贝 = 字段别名源缓冲 = 编译器自腐蚀**）；
  Rust `conv_assign` 单拷贝 + bool 属性条件臂（`if v.b:`）。**教训：
  改被 ll 门禁钉住的文件（ir_interp.si）必须跑 ll 门禁；flatten 工具
  拒绝默认参数值（正确行为）；孪生变异经辅助方法（属性字典下标赋值
  不可表达）；driver 缓存陈旧伪装成编译器损坏（先删
  ~/.cache/silu-runtime/driver）**。str 临时值追踪**已落地（2026-11-14
  深夜，STATUS.md TODO #1）**：rawlist_str_get/slice 结果按 SSA name
  字符串注册 owned，视图消费后 free 父缓冲；键 = name 字符串（对象
  键在孪生编译版发散）；**函数边界必须 clear**（llvmlite 名字每函数
  重启，残留条目跨函数别名 → double free 实证）；变异经辅助方法
  （字典作本地参数）。配套修 view+view concat 分派缺臂。Rust conv
  未移植追踪（语料无该形状，ll 20/20；出现时门禁响亮拦截）**。
- **interpret 平面退出码映射（2026-11-14 深夜，STATUS.md §3.20）**：
  `silu interpret` 过去丢弃 main() 返回值（退出码恒 0）——visit_Module
  把返回值存 `self.main_return`，cli.run_interpreter 对非零 int
  `sys.exit(rv)`（int 守卫防 mocked 解释器的 MagicMock）。**§3.17 的
  已知边界关闭**：ir_interp 经 interpret 平面跑现在 bail + rc=3。
  raise SystemExit(n) 语义不变；全量 pytest 复跑全绿。
- **wat2wasm 32/32——TODO #5 关闭（2026-11-14 深夜，详见 STATUS.md
  §3.16）**：纯 Silu WAT→wasm64 汇编器对拍 wabt 全语料逐字节一致
  （examples+benchmarks 32 文件，门禁 `wasm/test_wat2wasm.mjs`）；
  playground 摘除 wabt.js（−0.66MB，.wasm 按钮走 wat2wasm.wasm hex
  流）。九类 bug（then 吞体/包裹 RP 截断/裸原子/双 $ 键/op 表缺
  return+store8 错码/result 块类型/空 else/sleb 终止/global 三下标）
  全部差分实证。**教训：token 相对下标（j-N）必须 DBG 探针实证不心算；
  match_close 返回 RP+1 哨兵**。已知性能项 ~2s/KB（逐形字符串累积
  二次方，后续 list+join）。
- **ir_interp 响亮化 + host 退出码（2026-11-14 深夜，详见 STATUS.md
  §3.17）**：int-only 树解释器对子集外程序从"静默求 0/挂死"改为
  两阶段预检 → `ir_interp bail: <原因>` + exit 3（挂死根因 = IR JSON
  裸浮点 const 让解析器在 '.' 上死循环）。连带修 host.mjs 入口返回值
  丢弃缺口——wasm 平面 exitCode 从恒 0 改为 main 返回值（与 native
  一致）。test_run 门禁 INTERP_SKIP → INTERP_LOUD（两平面 bail 消息
  逐字节互拍）；3 三方一致 + 14 loud，五门禁全绿。已知边界：AST
  interpret 平面不映射 main 返回值为退出码（独立小项）。
- **wat2wasm 性能 73.7s→19ms（3800×，2026-11-14 深夜，详见 STATUS.md
  §3.18）**：三连根因——①wasm64 后端默认把 llvm.memcpy intrinsic 展开
  成字节循环（修复：链接 `-mbulk-memory` + shim/bulk_mem.ll）；
  ②单表达式临时值（`SRC[0][n]` 的中间整串拷贝）无人释放 → 泄漏 O(n²)
  字节 → 29K 次 64KB 页 memory.grow（每次 ~1ms）= 二次方（修复：shim
  malloc 256MB 块提交；**2× 翻倍会撞 V8 memory64 提交上限 OOB**）；
  ③wat2wasm.si 逐行化 + T_TXT 直存 token 文本。**遗留正道项：codegen
  层临时值不释放是所有 .ll 工具共有泄漏，修要三平面同步+重钉（独立
  里程碑）**。六门禁全绿。
- **closure 族裁定（2026-11-14 深夜，STATUS.md §3.19）**：真闭包 =
  设计外（FE hoist 响亮拒绝，Rust nested-item 语义）；无捕获嵌套函数
  端到端已支持，新门禁示例 nested_fn.si。**连带修 ir_interp 全局回退
  bug**（call_user 换 env 后读不到模块全局，hoisted 嵌套函数静默求 0
  ——env→genv 回退修复）。run 4+14、backend 18/18、wat2wasm 33/33。
- **L2 语料验收达成（HEAD 66fdfa7 后续，2026-11-14）**：wasm 后端跑通
  **全部非动态层语料**——13/15 benchmark 逐字节对拍 CPython（arith/
  dict/fannkuch/fib/float/list/mandelbrot/nbody/spectral/string/trees/
  wordcount@300000/knucleotide@小 n），jsonparse ×2 = pyobj 类子集外
  （响亮 unreachable）。**新增子集能力**：模块级全局变量（global.get/
  set，CTX list 标记——bool flag 会被自己的作用域规则吃掉）、int 键
  dict（dsi 族）、list[float]（lf 位打包）、非空字面量/list×int、
  dict.get/input()/bool repr/负下标。**经典 bug**：find 满表剪断返回
  陈旧 ei 被当命中（wordcount 误计 4 根因）——剪断必须显式归零。
- **str ABI v2（HEAD 92a7eb1 后续，2026-11-14，TODO #2 关闭）**：
  16 字节前缀 [blen][clen]（指针指向字节区，O(1) len）+ 值语义绑定
  （$s_copy：assign/global/实参/dict 键值/for 变量）+ 窄窗 `x = x + e`/
  `x += e` 原地扩展（$str_extend：堆顶+堆基双守卫）+ ASCII 快路。
  **knucleotide@200000 从 O(n²) 超时+内存耗尽降到 40ms**。连带修复：
  **`s += e` 曾是静默指针算术**（铁律违反）、slice4 按源串长度分配
  （二次方堆耗的真根因）、top_type name 臂、`in` 类型标记、print_dsf
  scratch。**语料门禁入仓** `wasm/test_corpus.mjs`（全尺寸对拍+计时），
  test_backend 加 `.stdin` sidecar 管道。ir_interp 对 str 重程序会
  崩/挂（非回归，int-only 边界无声响化）——响亮化列为后续小项。
- **记录类子集 + jsonparse 解锁（HEAD dd90cad 后续，2026-11-14，
  TODO #4 前半）**：扁平记录类（构造器 [tag][字段槽]、str 字段记录
  持有）+ match 窄化（tag 链 + 按类静态类型抽字段）+ 不透明 i64 槽
  透传动态容器（记录单态化，无 pyobj 装箱）。**jsonparse 全尺寸 9ms
  逐字节一致**（参照平面 = silu interpret——CPython 无自动记录构造
  语义）。连带修复：**n 元 and/or 静默丢第三操作数（P0 级既有 bug，
  FE 扁平操作数列表；and_or_nary.si 门禁）**、ann_type 裸 list/dict
  臂（`o: dict` 曾当 list 下标）、ls（list[str]）、read_line 4K 上限
  静默截断 → 可增长、to_s 动态串（str_from_int 曾把指针打成十进制
  数字）、脏形参拷贝消除（FDIRTY 传递闭包；84KB 文档 750MB 拷贝 →
  线性）、pass 顺序（全局推断须在函数注册后）、**`case` 不能做变量名
  （自举 FE 关键字，Python FE 宽容——两前端分歧）**。backend 门禁
  15→**17**（record_sem.si + and_or_nary.si）。详见 STATUS.md
  §3.12-3.14。
- **Json 装箱层——语料 15/15 封顶（HEAD c8411cd 后续，2026-11-14，
  TODO #4 完成）**：$jbox 16B {tag,payload} 块（tag 表 0=null 1=int
  2=float 3=bool 4=str 5=list 6=dict，与 interpreter.py 逐位对齐）+
  json_tag/int/bool/str/list/dict/float/free builtins（json_free =
  bump 分配的文档化 no-op）+ 类型标记 "J"（块指针引用语义）+ 返回
  隐式装箱（按静态类型分发；嵌套 Json 调用直通不二次装箱）。
  **jsonparse_json 8ms 逐字节一致（一发全中）——语料 15/15 全部
  逐字节，L2 语料完整达成**（13 对拍 CPython + jsonparse ×2 对拍
  silu interpret）。详见 STATUS.md §3.15。
- **WASM 化（`wasm/`，计划见 `docs/wasm_plan.md`）**：M0-L2 全部完成 +
  **审查修复轮（2026-11-13/14，HEAD d9b0551 后续）**：
  - shim 层（host.mjs）：cStrtod 符号群修复（-inf/-nan/负 hex/p 指数
    四处）、hexFloat fraction 顶端对齐、cReprDouble 调整指数、%e/%g
    精确展开半偶舍入（expExact）、calloc/free 加固、fmt_double 补 NUL。
    shim 门禁 148→**252**（对拍真 C 库 bit-exact）。
  - wasm_backend：and/or/not 短路、break/continue、未注解 str/list/dict
    类型传播、浮点比较/floordiv/floormod 臂、$str_from_int 堆下溢、
    print_ds 冒号空格、collect_locals 失同步、下标 aug_assign（l[i]+=）、
    **dict 值类型**（dsf=float 位打包/dss=str 指针 + per-type repr）；
    静默 gap 全面响亮化（unreachable）。门禁 **10/10** 对拍 CPython。
  - ir_interp：and/or/not + break/continue 补全。run 门禁 2/2→**3/3**。
  - **语言 bug 误报澄清**：嵌套同函数调用四平面（CPython/参考解释器/
    原生/wasm 后端）探针全部正确——代理报告的"错求值"实为 aug 下标
    目标缺口，已实现。
  - 门禁示例扩到 **13** 个（bool_ops/float_ops/aug_sub/dicts_f/
    globals/edge 新增）。
- **教训（11-13/14）**：①"门禁绿"的覆盖面极窄——示例集外的真实程序
  曾有整类静默缺分派（and/break/浮点比较），审查代理先实证再报告才可信；
  ②/tmp 下的 native 二进制（ir_interp_native 等）是 existsSync 缓存，
  改 selfhost 源后必须删除强制重建（教训②的第三种形态）；③代理审查
  报告的"语言级 bug"必须四平面探针复核后才动手——本次为误报。
- 其余 TODO 见 **`reference/STATUS.md`——换客户端后的第一站**。**打磨循环的操作手册：`reference/POLISH_LOOP.md`——续跑判定树/轮次结构/提交纪律/已验证的坑；定时器已于 2026-11-28 停用，现按用户指令手动续跑，续跑按它执行。**

## 环境关键（换客户端/新会话必读，2026-11-09 实证）

1. **$PY312 = `/opt/homebrew/Caskroom/miniforge/base/envs/py312/bin/python3`**
   ——pytest、diff_harness、selfhost_build、`-m silu build` 全用它。
2. `cargo` 不在默认 PATH：`export PATH="$HOME/.cargo/bin:$PATH"`。
3. siluc 驱动的运行时缓存 `~/.cache/silu-runtime/driver/rt-<key>/`
   （2026-12-06 起按内容分槽：key = siluc1 二进制字节 + clang 版本行的
   FNV-1a，每个编译器构建/每个 clang 一个槽，`rt.ll`/`rt.o`/`builds.log`/
   daemon socket 都在槽内；conda LLVM 与 Apple clang 的 LTO 位码互不
   兼容，所以 clang 身份在 key 里；怀疑异常可整目录删）。
4. pytest 全量失败**先定向重跑再下结论**：定向重跑全绿的多为二进制
   重建竞态；但**定向重跑仍红的才是真回归**（2026-12-24：没有这样的红）。
5. SSH 推送降级路径（代理 7897 未开时）：
   `GIT_SSH_COMMAND="ssh -i $HOME/.ssh/lb_ali_18 -o IdentitiesOnly=yes" git push ssh://git@ssh.github.com:443/askender/silu-nightly.git main`
6. **换客户端后的第一站**：`reference/STATUS.md`（当前状态、TODO、
   环境关键、本会话教训——包括"手写期望值必须用真 CPython 生成"、
   "Oracle 新 arm 位置敏感"、"改运行时复杂度要同步审视 .ll 渲染器孪生"）。

## 硬约束（违反即事故）

1. **Git 拓扑**：源码提交/标签只推 `nightly`（远端名）的 `main`；
   `askender/silu-lang` 是公开展示仓，**不与主线 merge/rebase**；
   旧远端 `askender/silu` 已暂停——**不推送、不删除**。
2. **里程碑纪律**：每达成一个 byte-identical 里程碑**立即提交推送**
   （历史上发生过 checkout 回退未提交工作树的事故，全部靠重放恢复）。
3. **宁报 ERROR 不出错误字节**：Rust 参照遇到未支持构造一律
   `bail()` → exit 3；harness 报 ERROR 属预期（如曾长期保留
   silu_fe 的 import 未实现），绝不输出可能错误的近似字节。
4. **输出变化的提案必须双实现同 commit**：改 Python 参考必须同步
   改 Rust 参照并保持门禁全绿，随后重钉版本。`reference/PROPOSALS.md`
   的六条提案在用户决策前**不得动手**。
5. **差分先行**：改转换器/前端前先 `siluc1 < X.si > ref.ll` 留参考；
   所有行为论断要有 diff hunk 背书，不靠读源码猜。

## 隐式规约速查（详表见 reference/PROGRESS.md）

- **新拒绝进哪张表**（2026-12-07，三前端一致）：
  `silu/interpreter.py::_refusal` = 哪个平面都跑不了（解释器执行前也拒）；
  `silu/importer.py::_front_end_refusal` = 解释器按 CPython 跑得对、没有
  编译器翻译得对（只有编译入口拒）。`_parse_file` 两张都跑，入口文件与被
  导入文件同一规矩；`silu interpret` / `silu check` 只跑第一张。新增
  "编译器翻译不了"的构造：进第二张表，并让 `silu_fe.si` 与 Rust `main.rs`
  在解析期同形拒绝（`tests/test_frontend_agreement.py` 守护三前端一致）。
  **别让解释器拒它跑得对的程序**——它是参考平面（期望值的来源）。写
  `silu_fe.si` 时别把方法调用套在另一个调用的结果上
  （`self.text(...).lower()` 让 Rust 神谕 bail `str method 'lower' on a
  non-str receiver`）：先落一个带注解的局部名字。
- **可能未赋值的读取 = 定值分析 + 标志（2026-12-08）**：`_bind_checks` 标记
  读点（名字节点第三个元素 `may-be-unbound`）并在每条"在这条路径上绑定了
  该名字"的语句之后插 `mark_bound`（循环目标、match 捕获在体首插——标志必须在
  **每条**绑定路径上清，不能只在"所有路径都绑定"的语句后清，否则循环跑过之后
  的读会假警报）。发射：`_declare_unbound_flag`（入口块 alloca，名字带空格
  `"unbound " + name`，用户变量不可能同名）、`_unbound_check`（函数里
  UnboundLocalError 文案，模块层 NameError 文案）、函数读晚绑定模块变量走
  `_module_name_check`。**读点不止 `_convert_node` 的 name 臂**：方法接收者经
  name 臂，但 aug 目标（`_conv_aug_assign`）、函数值局部量的调用
  （`typed_call.py` 的 `_funcref_var` 臂与 `_call_obj_var`）直接取槽——新增
  "直接取槽"的读路径时同步补 `_unbound_check`。**IR 的绑定形式要认全**：
  `assign`/`ann_assign`（有值才绑定，`x: int` 不绑定）、`tuple_assign`、
  `tuple_unpack`（for 目标）、`multi_assign`、`aug_assign`、for 目标、
  `match_as` 捕获。**作用域规则要与 CPython 一致，否则是假警报**：match
  的捕获在守卫求值之前绑定（守卫里的读按"捕获已绑定"算）；推导式目标在
  推导式内部遮蔽同名的外层局部量（`_read_nodes` 带 shadow 表）。**分析里
  名字集合的成员判断别用列表扫描**：每条语句后"哪些名字刚被绑定"只在第二遍
  （被监视的只是少数）且集合长度变了才算，分支汇合求交走 dict——2000 个
  模块级赋值的程序曾因此编译 50 秒。**写进转换器的代码要在自举子集里能跑**：
  没有带 `__init__` 的记录类（上下文用元组）、没有 `type()`、没有默认参数
  （flatten 拒绝，且先重生成孪生再下结论）、没有嵌套 def、方法调用的实参
  全部按位置传（`f(x, tag="ik")` 要到编译新孪生时才被拒：`keyword arguments
  are not supported for method calls`）。**没有 try/except、没有 `with`**：
  压平器 2026-12-24 起在发射前拒绝留下来的任何一个（`_reject_unlowered`，
  报出所在方法；此前它保留 try 的体、丢掉处理分支，`with` 只留体）——只有两个
  按形状认出的守卫被降级（宿主的 LLVM 初始化、`convert` 的 IR 解析，
  `_is_known_guard`），宿主专用的 `save_to_file`/`main` 整块删除。Rust 神谕里
  `Val::head()` 只对 List 有意义，比较 `Val::Str` 元素用 `str_of()`。
- **转换器里"每个作用域都做一遍"的整模块扫描，先量一量（2026-12-24）**：
  2000 函数 × 2000 模块名的模块转换 105 秒，四处都是把同一个问题问了一个
  增长的列表，或者每个作用域重答一遍——`_late_module_names`（语句 × 晚绑定
  名 × 已绑定名）、`_func_call_reads`（每个函数 × 全部模块名）、
  `_infer_assign_kinds` 的类扫描（没找到类的模块，每个函数重走全部模块语句）、
  函数返回种类表（每个作用域重建 = 函数 × 函数）。改法：成员判断走 dict
  （流分析交回的列表要么是原表、要么是超集、要么是 if 汇合处的子集——长度
  不变即集合不变）；只读形状的收集做一次，按可变表求值的事照旧每次做。输出
  字节不变，`tests/test_compile_time.py` 数步数不数秒（同一份测试在旧转换器上
  读到 4,500 万次比较、18 万次调用）。**缓存一次整模块扫描之前先问它读哪些
  会变的表**：`_class_layouts`、`_call_ret_class` 在转换过程中增长——扫描的
  代价可以减，求值的时刻不能挪。定位用 `python -m cProfile -m silu llvm
  X.ir.json`，不用猜。
- **按"新种类"为键的原地优化臂，先确认槽**现在**就是这个种类**（2026-12-07）：
  `_conv_assign` 的 `s = s + rhs` 窄窗原地追加只看 annotation_kind——
  `def f(r): r: str = r + "b"` 让它按 str 读 pyobj 形参槽（盒子进了
  `rawstr_append`，结果存回 pyobj 槽，`return r` 读空的 str 槽）：自举平面
  段错误、Python 平面 verifier 拒。现在臂先问 `self.var_kinds.get(target)
  == RAWSTR`；换种类的名字走通用路。新增任何"目标 = 目标 op 右值"的快捷臂
  都要带这一问；Rust 神谕没有"第二个槽"的名字，换种类的再注解按名拒绝
  （`ann_needs_second_slot`）。钉 `reannotate_a_parameter`
  （`tests/test_semantics_vs_cpython.py`）。
- **ir2c 的一次转换 = 一个 TE**（2026-12-07，C 后端重写）：
  `self.expr()` 返回 TE（C 文本 + 种类 + `own` + "可能是 None"的来源
  文本）。新增任何发射臂都遵守：每个操作数先各自 `expr()` 成临时量再用，
  从左到右各一次（增强赋值 = 目标 → 下标 → 当前值 → 右值），别在 C
  表达式里再嵌一次调用（下标曾求值两次、`print` 曾先输出再求下一个
  实参）；只有 `own` 的 str 结果（str_concat、str_at…）可直接存进槽，
  其余 str（变量、元素、字段、池字面量、装箱）存槽必须拷贝——ir2c 的
  str 原地增长，别名会看到增长；没有降级的构造
  `raise ValueError("ir2c: ...")`，不输出近似字节。`pjv` 桥只认
  `json_node_class()`（按字段与枚举的形状，不按类名）。新形状先在
  `tests/test_ir2c_semantics.py` 里用 CPython 的答案钉住（记录类用
  解释器）；ir2c 构建每次约 5 s，别怕多加程序。**钉"每个操作数一次"
  要用带副作用的操作数**（打印/抛错的函数调用）——无副作用的形状看不出
  求值两次与顺序错（链式比较落地时就漏了：比较读了右操作数的文本，
  `5 < f(2) < f(3)` 调了两次 f(2)；现在 `chain_operand` 给每个操作数落名）。
- **typed 函数只在内联安全时 `alwaysinline`**（2026-12-07）：函数体 IR
  节点数（`silu/typed_helpers.py` 的 `ir_size`，list/tuple 都算）≤
  `ALWAYSINLINE_MAX_IR_NODES`（200）才加属性，否则保持 `internal` 交给
  LLVM 常规内联器；Rust 神谕带同一个数字，自举转换器由同一份源码
  生成。原因：always-inliner 对**互相调用**的小函数簇是指数级的（自递归
  才不内联）——ir2c 重写曾 6s→137s。改动规则 = 输出变化：三平面同
  commit + 语料钉 `selfhost/int_chain.si`（跨线函数）+
  `tests/test_inline_policy.py`。**别写一大串互相调用的 `-> int` 小
  辅助函数再指望编译时间不变**——过线后由 LLVM 决定，通常更好。
- **测试里的自举二进制新鲜度**：`_ensure_siluc1()` 委托
  `tools/selfhost_build.py` 的 `ensure_siluc()`。**依赖表 = `silu/*.py` 的全部
  模块（`PY_DEPS`，2026-12-24 起）**——自举二进制是 Python 平面编出来的，
  importer、IR 生成器、转换器都决定它们接受什么、编成什么字节；此前表里只有
  转换器的七个源码，而且只挂在 `siluc_conv` 上：改 `importer.py`、
  `ir_generator.py` 不触发任何重建，`silu_fe` 连转换器变了也不重建，测试跑的是
  旧二进制。手写名单第一次誊写就漏了三个（importer 带进 interpreter 的拒绝表、
  IR 生成器带进 ast_processor 与 nested_hoist），所以不再维护名单；
  `tests/test_selfhost_deps.py` 把构建路径的 import 闭包钉在表里，
  `tools/bootstrap.py` 的内容指纹与 `silu/runtime_cache.py` 的运行时文本缓存键
  同样覆盖全部模块（后者原先不含文本渲染器 `llvmlite_text.py`）。
  `tests/planes.py` 的 `siluc1`/`silu_fe`/`siluc` 三个平面每次调用先 `ensure_*`
  （新鲜时 0.2 ms）——没挂 `selfhosted` fixture 的测试文件此前直接跑仓库根的
  二进制。别再按 `selfhost/*.si` 的 mtime 自己判——只改转换器源码后自举平面会跑旧
  `siluc1` 出假绿。`ensure_*` 会从
  线程池里被调用（`tests/asan_programs.py` 在 WORKERS 个线程上编
  格子）：`build_lock()` 的深度与文件对象属于持锁的那一个线程，
  外面套一把可重入的 `threading.RLock` 让本进程的线程互相等待
  （`tests/test_build_lock.py`）——曾只靠模块全局做"可重入"，八个
  线程同时在锁内，256 个 `TypeError: argument must be an int, or
  have a fileno() method.`。
- **方法表 shim 入口先验接收者标签**：每个"假定接收者种类"的方法表
  shim 第一条指令是 `pyobj_require_tag`（`silu/pyobj_runtime.py`），静态
  可知的错种类接收者与 None 字面量在编译期拒绝；内建与方法的实参数量
  只有一张表（`silu/typed_helpers.py` 的 `_BUILTIN_ARITY` /
  `_METHOD_ARITY` + `_check_arity`，Rust 神谕镜像一张）——别再在各个
  发射点各自切参数列表（缺参补 None、多余实参丢弃曾是把段错误和错答案
  的共同根因）。`tests/test_call_arity.py` 守护。
调第二实现最容易踩的同类坑（全部差分实证）：

- **槽位记账**：每条指令（含 void）消耗一个匿名槽，void 只是不打印；
  新 RAWSTR 局部声明多耗一个 null-store silent；函数序言 2N+1；
  容器参数 store 在拼接区但仍耗槽。
- **rawstr 所有权**：别名赋值必须 copy（rawstr 可变，append 原地改）；
  字段读 copy、写时 copy+free old；静态自由函数同类型实参不 copy，
  方法实参 copy。
- **全局槽号**：~~字符串名 = `str_{len(module.globals)}`~~ **已退役
  （1.17.0/P6+P2）**：字符串全局按内容寻址命名 `str.<转义>` 且
  interning（同内容仅一份定义）；STR_BASE/TAGGED_SLOTS/函数方法捕获
  计数全部作废（详见 PROGRESS.md"P6 落地"节）。
- **短路链**：i1 链与 pyobj 链形态不同（后者直接存原对象）；
  object 返回函数的 and/or 不 create_bool 直接 ret。
- **迭代器五族**（range/riter/object/dict/str）块名、创建顺序、
  null store 位置各不相同。
- **raw dict 布局**：`{count, filled, cap, mask, table, keys, vals}`
  七个 i64；entry 数组按插入序追加，`filled` 是已用 entry 数；
  reindex 按 entry 序压紧（保序）；int 键的删除不留标记（0 是合法
  键）——entry 存活要问表（`rawdict_int_entry_of`），str 键的删除把
  entry 清零。负载检查只在插入路径（覆盖写永不 reindex）。
- **循环头先核对后判界**：dict 循环每步核对 count/filled/keys
  指针（`_panic_if`×2），list 每步重读长度，str 的 `siter_*` 块序
  cond/body/end；generic 循环带 `pyobj_dict_count/used/entries_bits`
  三个捕获 + `pyobj_dict_watch`。
- **borrowed rawstr**：`_mark_borrowed_str` 登记的结果不被语句释放、
  赋值时拷贝；每个语句开头清表。所有其余 RAWSTR 表达式结果都视为
  "新鲜临时"——新增返回容器内部指针的读路径必须登记。
- **码点偏移表 = 一次有界逐字节扫描**：谓词与计数函数相同
  (`(b & 0xC0) != 0x80`)，循环条件是字节下标 `< len`，哨兵自然落在
  `offs[cp]`。不要按首字节声明的长度跳跃（畸形字节下与计数失配），
  更不要为写哨兵多转一轮（读 `data[len]` 越界）。
- **`rawstr_append` 对任意参数正确**：源字节可以落在目标自己的缓冲
  里（`s = s + s`），此时不 realloc 而是分配-拷贝，旧缓冲在追加拷贝
  完成之后才释放。调用方不需要再为自追加绕道 concat。
- **函数局部量遮蔽模块全局**：Silu 没有 `global`，函数里任何赋值都让
  名字成为局部量——非 main 函数里 store 的指针只可能是 `__silu_line`
  （全语料不变量，`test_ir_invariants.py`）。局部量有自己的槽位和
  种类（种类取自本函数的赋值）；任何按名字查的模块作用域表（种类、
  类提示、出口释放表；rs 的 F_SLOTS/STR_SLOTS/PY_SLOTS/JSON_SLOTS…）
  都不能替它作答：Python 平面在函数入口对重新绑定的名字弹出种类与
  槽位；rs 神谕先问 `has_fn_slot` 再问模块注册表，`conv_assign` 里
  "赋值过且无局部槽"的名字走 auto-decl 臂——新增"造全局"的特例臂
  （Json 元素、list[str] 字面量、`w = vocab[k]`）时必须带 IN_FN 分支。
  钉板 `selfhost/scope_shadow.si`。
- **函数自己重新绑定的名字，任何按名字查的模块表都不作答——神谕与 Python
  平面同一条**（2026-12-10）：神谕在 `convert_func` 入口
  `forget_module_bindings`（摘十张注册表，**排在 `collect_dyn_for`
  之前**），`FN_REBOUND` 同时管住 `is_declared` / `declared_global_ty`；
  Python 平面除 `_forget_module_bindings` 外还有三处按名字问模块的地方：
  `_infer_function_signatures` 的调用点实参（按调用方作用域解析，重新绑定的
  名字答动态）、`_walk_value_refs`（按函数自己的绑定名走）、`typed_call.py`
  的 `_call_named`（被调名是当前函数自己的变量时交给 `_call_obj_var`）。
  新增任何"扫整张模块语句表"的 walk 都会走进函数体——先问"这个名字在当前
  函数里是不是它自己的变量"。钉板 `tests/test_wave8_oracle_scope.py`
  （影子程序 == 改名对照程序）。
- **嵌套函数按词法作用域链提升**（`silu/nested_hoist.py`，孪生在
  `silu_fe.si` 的 hoist 段与 `main.rs` 的 hoist 段，三处同形）：每个
  函数作用域 = `[mangled, bound, outer, ren_src, ren_dst]`——`ren_*`
  是它自己声明的嵌套函数（**进函数体先登记完再改写**，兄弟函数可以
  先调用后定义），`bound` 是它自己绑定的名字（参数、赋值/循环/with
  目标、match 捕获；**不含**推导式目标），`outer` 是外层各函数
  `bound` 之并（加上此刻在词法作用内的推导式目标）。名字 =
  `父作用域 mangled + "__" + 源名`（`outer__a__b`；lambda 为
  `…__L<n>`，计数器按组）。自由名若是嵌套函数自己的（参数、绑定、
  推导式目标、self、本组提升名）则无事；否则只要落在 `outer` 里就是
  捕获——**与模块里有没有同名全局无关**；再不然必须是模块全局。
  推导式/循环目标节点是绑定不是读取，不改写成 funcref。同一函数里
  同名嵌套函数定义两次、提升名与模块级名字相撞、函数内定义类——
  HoistError。**名字是不是指嵌套函数，由最近的那一层决定**（2026-12-23）：
  `_lookup` 从里往外走，先遇到"声明"就是提升名，先遇到"绑定"就是变量
  （更里层再用到它是局部量或捕获，绝不改写成更外层的嵌套函数）；推导式
  目标与变量同等遮蔽；嵌套函数与声明它的函数的参数/变量同名直接拒
  （此前调用到的是函数、读到的是变量：`x(x)` 打印 2）。调用臂与读取臂
  用同一张判决——只改一个臂，同一个名字在两种位置上就是两个意思。
  钉在 `tests/test_nested_hoist.py`。新增"绑定名字"的语句种类（新的目标语法、新的捕获式
  模式）要同时进 `_target_names`/`_pattern_names`/`_stmt_lists`
  三个收集器与两个孪生。钉板 `selfhost/nested_scope.si`、单测
  `tests/test_nested_hoist.py`。
- **Rust 神谕按名字取槽前先问"是不是 pyobj 槽"**（2026-12-07）：`list_arg`
  ——动态列表名字传 typed list 形参时按形参种类解箱
  （`pylist_to_rawlist` / `pylist_to_rawlist_str`）；此前把它当裸列表
  `load i8*, i8**` 传给被调方，答 4 应 2（错字节）。用户调用臂与方法
  调用臂共用；`is_py(nm)` 是那一问。
- **Rust 神谕的模块级名字注册表在函数边界恢复**：
  `STR/LST/DCT/JSON/F/PY_SLOTS`、`DCT_KEYS/VALS`、`GLOBAL_TY`、
  `LST_ELEM` 在函数内也会被 push（读的一方靠 `has_fn_slot` 挡），
  `convert_func` 入口 `module_names()` 快照、出口
  `restore_module_names`。新增"按名字登记种类"的模块级表必须加进
  这两个函数，否则下一个函数会按上一个函数局部量的种类读同名全局
  （探针族 `/tmp/augidx/scope/poison/gen.py`，23 个形状）。
- **增强赋值目标在前**：`obj[k] op= v` 的发射顺序固定为 obj → key →
  当前值（含判界/缺键检查——越界、缺键在右值之前触发）→ 右值 →
  运算 → 存储；`_conv_aug_assign` 的五个下标臂各自在当前值之后才转换
  右值，rs 镜像同序（dict 臂在 `inttoptr`/`bitcast` 之后才求右值）。
  新增下标目标种类别把右值提到前面（`xs[idx[0]] += f()` 曾写进新
  下标）。钉板 `selfhost/aug_order.si`。
- **单码点池块永不写**：`c = s[0]` 存进 str 槽的是共享池块
  （`cap < 0`）。`rawstr_append(i8* s, i8* data, i64 len) -> i8*` 对它
  拷贝出新块并**返回持有结果的缓冲**——`s = s + rhs` / `s += rhs`
  两个窄窗必须把返回值存回槽位（strbuf `push` 的缓冲私有，可忽略；
  rs 镜像同形：带编号的 `= call i8*` 占原 void 调用的那一个槽）。
  `rawlist_str_copy_into` 把不朽目标当 null 目标新分配。新增"原地改写
  rawstr 块"的运行时函数，先判 `cap < 0`。复用缓冲覆盖内容前先
  `cpoff_purge`：码点偏移缓存按（指针、字节长、码点数）校验，同形
  替换（`"aé"`→`"éa"`）会命中陈旧表项、按旧边界切片。
- **列表下标只走两个共享入口**：判界只写 `_index_in_range`
  （`0 <= adj < len`，双侧——负下标先加长度，只测上界会放过
  `-97 < 3`）；内联读 / 写 / `l[i] += v` 只经 `_inline_list_slot`
  （rs：`FnB::index_in_range` / `FnB::list_slot`）。新增对 items 数组的
  `gep` 要过 `tests/test_ir_invariants.py` 的源码级守卫，别处不要再
  手写一份检查（`l[i] += v` 就是因为单独手写而漏掉了检查与归一化）。
- **SSA 值的类型判断用缓存类型比较**：`x.type == ir.IntType(64)`。
  **不要** `str(x.type)`（孪生的类型记录没有 `__str__`，恒为
  `"None"`），**不要** `x.type.kind`（真实 llvmlite 的 PointerType
  没有这个属性），**不要** `isinstance(x.type, ir.IntType)`（文本层的
  IntType 是工厂函数）。`_field_slot` 曾因第一种写法在自举平面上
  把裸 i64 当指针用了一个月。
- **构造原语 ≠ 方法垫片（2026-12-10）**：`pyobj_push` 是"往刚造出的盒子里装元素"的构造原语，不设门；
  `list_append` / `pyobj_set_add` 是方法，入口先 `_require_tag`。给某个方法收紧接收者门之前，先找出把它当
  构造原语用的调用点（元组字面量、`tuple(...)`/`list(...)` 构造器、`dict.items()` 的 pair——py 的
  `typed_codegen.py`/`typed_call.py` 与 Rust 神谕的字面量臂），换成 `pyobj_push`，否则合法程序被门拒。
- **容器成员比较 = 同一对象或相等**：凡是"容器拿一个成员和一个探针比"的路径（dict 探测、list/tuple 的
  count/index、dict 相等、set 运算、`in` 扫描）用 `pyobj_same_or_eq`（或内联"指针相等 or pyobj_eq"），不用
  `pyobj_deep_eq`——nan 靠同一性作键/成员；`==` 运算符仍是 `pyobj_deep_eq`。数值键的哈希：整数值 float 与 int
  同哈希（`pyobj_float_is_int` → `fptosi`），新增"给键算哈希"的路径时同一条规则。
- **带窗口/范围的内建，规则进运行时**：调用点按书写原样传参，钳制规则只写在一个运行时函数里（find 族 =
  `rawstr_adjust_range` + `rawstr_cp_bounds`）；两个转换器与神谕都不得各自内联重写规则（神谕那份内联钳制曾
  越界读）。发射器里新建的 builder 局部量名字以 `builder` 结尾（压平器只认 `BUILDER_RECV`/`*builder`）；能位运算
  判定的浮点性质不要写浮点常量（孪生渲染不同）。改 `pyobj_runtime.py` / `typed_*.py` 后的重建链不变：
  `ensure_siluc()` → `tools/regen_rust_prefix.py` → `cargo build`。
- **编译期拒绝/接受面变化的提交，落地前跑全量逐文件 pytest（2026-12-10，12-11 补）**：
  `tools/pytest_per_file.sh`（每个 `tests/test_*.py` 一个 pytest 进程，末行列红文件；
  `LANES=5` 五个同时跑，车道里红的最后单独重跑）。语料
  （36 个 `.ll`）、探针电池、示例与手挑的测试文件集盖不住所有形状——2744198 拒了
  `def f(): return z` 这个 getter，`tests/test_rust_return_types.py` 红、main 的 CI 红了约 13 小时；
  第 11 轮的 dict 解箱（20ceea5）接受了一条旧拒绝形状，`tests/test_wave5_typed_slots.py` 的
  MUST_REJECT 钉变红、CI 的两个 fast 分片各红一处。**接受面扩大与拒绝一样要跑全量**：旧的
  MUST_REJECT/REFUSED 表就是"新接受"的第一批受害者。**测试里比 `.ll` 字节要过
  `diff_harness._canonical_ll`**（target triple/datalayout 来自构建宿主的 llvmlite，嵌入前缀是
  arm64 mac 上抽的）——裸比字符串在本机绿、在 Linux CI 红（20ceea5 的 `ret_si` 就是这样）。
- **动态 ABI 的答案是脱钩副本，按调用点追踪（2026-12-10）**：`_detach_answer`（逐函数、调用环迭代到
  不动点）给出函数答案可能是谁的副本；typed ABI 的判据是 `static_funcs`（raw 答案 + 无 pyobj 形参），
  不是"返回注解是容器"——它的答案是容器本身（`_detach_identity`）。调用点把答案记成副本记录，与
  `b = a` 同一套 `_detach_*` 事件：只读（print / 下标 / len / 循环 / 传给只读函数 / 绑名只读 / 接进
  typed 名字）接受；副本或源被原地改、之后另一边又被读才拒，点名 holder、源、谁改的。新增"答案的
  消费路径"同步补 `_detach_answer_read_record`；新增"返回里出现的表达式种类"同步补
  `_detach_value_terms` 与神谕的 `answer_value`；方法的 self 字段项映射到调用点的 receiver。神谕
  镜像必须连绑定表（`answer_binds` ↔ `_detach_answer_bindings`）一起镜像。typed ABI 的函数答出这样一个
  副本：只在源的副本在函数返回后还活着或副本已陈旧时拒（`_detach_copy_is_seen` = `stale` or
  `_detach_source_lives`）——实参是函数自己造的容器（字面量、推导式、切片、拼接、内建的新容器）时
  没有别人持有源，照常编译。
- **回归矩阵：主线 vs 分支逐格对拍（2026-12-10）**：新加编译期拒绝后，把形状 × 源 × 绑定方式 × 用法
  排成矩阵在两棵树上各跑一遍、逐格比判决（`match` / `REFUSE` / `WRONG`），比手挑测试文件更能抓到
  过宽拒绝（第 9 轮抓到 44 格）。矩阵头部的函数必须两边都编译得了，否则每格都是同一个拒绝。
- **ir2c 的剥离 pass 按 `OBJ_FNS` 的子串匹配整行（2026-12-10）**：不用动态值的程序里，运行时行只要
  含动态族名字（`p_(`、`pstr_of(`、`obj_to_`…）就被剥掉——新增运行时函数名先确认它不含族名子串
  （`p_count(` 曾命中 `str_cp_count(`，`str_find` 从每个 typed 程序里消失 = BADCODE；现名
  `p_occurrences(`）；不变量"typed 世界只有 `list_put` 与 `silu_same_list` 两行带族名"钉在
  `tests/test_wave9_ir2c.py`。记录类的 C 名是 `rec_<名>`、枚举成员 `en_<枚举>_<成员>`、方法
  `rec_<类>__<方法>`，运行时不得有 `rec_` / `en_` 开头的标识符。改 `selfhost/ir2c.si` 的运行时后
  把探针电池全量重跑一遍。带副作用的 None 写成 `({ ...; (T*)0; })`（`({ ...; 0; })` 是 int，clang
  拒绝传给指针形参）。
- **ir2c 盒子种类的默认臂不是 0（2026-12-24）**：ir2c 里 None 是 tag-0 的盒子。`plen` 对
  非容器答 0，于是 `for x in n`（n 到运行期是 None/int/float）静默零次循环、`len(n)` 打 0，
  `obj_to_i64`/`obj_to_f64` 对 None 答 0。按 tag 分支的运行时函数，落到默认臂要报 CPython
  文案（`p_type_name` 给类型名）而不是给 0：入口是 `p_iter_count`（循环）、`p_size_of`
  （`len`）、`p_int_of`/`p_float_of`/`p_int_of_base`、`p_type_err(op, a, b)`（双目）、
  `p_cmp_op(a, b, op)`（比较）。新名字先过上一条的子串检查。**运行时行是 Silu 字符串
  字面量**：里面 C 的引号必须写成 `\"`——用脚本替换时漏一层转义，`p_type_err("+", a, b)`
  把字面量截断，编出来的 ir2c 对任何输入都报 `unsupported operand type(s) for *: 'str'
  and 'str'`（line 指向 `RUNTIME` 字面量）。改完先拿 `ast` 逐行确认 `RUNTIME` 的每个
  元素是一个字符串，再重建。
- **被调名字 = 读这个名字（2026-12-10）**：调用点 `name(args)` 的 `name` 按 `_load_var` 的规则
  解析——所在函数自己的变量（`_scope_rebound`：形参与体内绑定名）→ 模块级绑定（def，或模块任何
  位置对它的赋值）→ 内建（`silu/typed_call.py::_callee_is_bound`；神谕 `callee_is_bound` 镜像）。
  **新增任何"按内建名作答"的臂**（调用臂、for 头/推导式迭代对象、折叠、调用答案的种类推断、
  定值分析里的循环必跑证明）都要先问这一句；漏问的后果是把用户的函数/变量当内建（`def sum` 段
  错误）。`fmt` 是唯一例外（f-string 的降级目标，恒为内建——程序自己的
  `fmt` 与它会分叉的形状由前端拒绝，见下面「名字 `fmt` 归编译器」）。被调名字的槽种类装不下函数时编译期
  拒绝，文案用 `_not_callable_text(name, own)`：own=true 是函数自己的变量，false 是模块变量
  （函数体里读模块变量也是 false）。
- **模块级布局规约在解析期**：def 在模块级复合语句里、同名 def/class 第二次（定义不同）、
  模块层在 def 之前读函数名——三条都只进 `silu/importer.py::_front_end_refusal`（`_flag_module_layout`
  打标记、表先答标记）与两个孪生的 `parse_module` 末尾（`fe_check_layout` / `fe_check_layout`），
  解释器不跑。新增模块级规约时三处同形；**先确认压平器生成的 `typed_codegen_flat.si` 仍然过**
  （它有五个逐节点相同的重复定义）。神谕对同名 def 只转换**最后一个**（镜像 Python 平面的
  `function_defs` dict），用户 main 的函数体最后发射（镜像 `pop` + 插回）。
- **并行开发的两笔在组合树上验（2026-12-10）**：新的共享关卡会让下游后端自己的"按名拒绝"测试到不了
  后端——第 9 轮的 C 后端与被调名解析各自全绿，合起来 `tests/test_wave9_ir2c.py` 红 4 例（模块级同名
  def/class/enum/main 被前端先拒）。并行的分支落地前，把各方相关的测试文件在三笔合一的树上跑一遍。

- **模块层名字不得与发射文本里的符号同名（2026-12-11）**：保留名全集 =
  `TypedCodegen` 在运行时创建完成后的 `module.globals`（`define`/`declare`
  /全局一起，就是 .ll 渲染器打印的那张表）+ `__silu_user_main`、
  `__silu_main_var`、`silu_fn_table`。新增运行时函数/全局不需要登记任何
  表——它一进发射文本就自动进全集。检查点两处：`convert()` 里
  `_refuse_reserved_function_names`（`function_defs` 的键，先于 main 改名，
  跳过 `main`）、`_module_name_clashes` 顶部（模块绑定名，先于 rebind 查，
  跳过 `main`）；神谕对应 `silu-conv.rs` 的 `reserved_symbols()`（扫
  CONST_PREFIX/TAGGED_PREFIX 每个 `@"`）+ `module_name_clashes` 顶部同两
  查。三个平面同文案，拼接式 `"'" + name + _RESERVED_NAME_TAIL`（孪生
  没有 str.format）。
- **clang 见名折叠的 C 数学名（2026-12-11）**：模块级 def 取
  `_RESERVED_LIBM_1ARG`（25 个一元名）/`_RESERVED_LIBM_2ARG`（atan2/
  fmod/remainder）且无注解证明其它表示（缺注解不算证明——种类可被
  推断成 float）→ 同文案拒绝：clang 会把内部函数的调用整个换成真
  libc 调用，函数体从不运行（.ll 在 -O0/-O1 下答案不同是这一族的
  判别法）。名单是**经验钉**：clang 升级可能改变折叠集合——门禁
  `tests/test_wave10_cnames.py` §2b 把名单钉到拒绝、§4 把已证安全的
  原型（`floor->int`、`fma` 三参、`atan2(x: float)` 元数不符）钉到
  照常编译，两边变了一边就会红。模块**变量**取名 libm 名不拒（普通
  全局，无折叠）。
- **新发射固定名的符号时**（新运行时函数、新固定名全局）：若它不进
  `__init__` 的运行时创建段（快照点之后才发射、或条件发射），把名字加进
  `_RESERVED_ENTRY_NAMES`（Python）与 `reserved_symbols()` 的尾表（神谕）
  两处——`silu_fn_table` 是先例（funcref 表条件发射）。
- **改 `_alias_close` 的重放策略时**：`_alias_replay` 的写入全是"只增集合"，
  `due` 工作清单跳过的只是"输入没变的重放"；`_alias_callers` 的静态调用边
  在 `_alias_site` 登记（含自递归——函数自己的变化是它自己的下一轮输入），
  新摘要诞生时 `_alias_rec` 把它的调用方标回 due。拒绝文案由摘要集合的
  插入序决定（`_detach_call` 按 `crec["fg"]`/`crec["tg"]` 的序取第一个
  拒绝）——任何改变重放次序的优化都必须先证明跳过的重放无写入，再用
  全量字节对拍背书。
- **内建实参种类一道门（2026-12-11）**：内建拿到错种类实参，
  静态可知的在调用点 `raise TypeError`（文案 = CPython、无类名
  前缀，`sum` 的优先级 = CPython：可迭代 → start → 折叠；
  `sum`/`chr`/`ord`/`int`/`float`/`list`/`tuple`/`set`/`dict` 各臂
  已有；新增内建臂时同形照抄），动态的经 `_builtin_kind_gate`
  （标签掩码 + `pyobj_panic_fmt`，文案带 `%s` 类型名）在调用点
  发射；不要在内建入口的运行时函数里各自加检查——可迭代的判定只
  住在 `pyobj_iter_keys`，数值折叠的文案只住在 `pyobj_add` /
  `_create_numeric_binary_function` 的公共 error block（
  `_BINOP_SYMBOLS` 把内部名映射成运算符符号）。实例字
  （list[C] 元素）作实参要用 `_word_value_class` 取类名。**这些文案是 printf
  格式**：拼进去的内容含 `%` 就会变成一次转换——`%` 运算符的符号曾原样拼进去，libc
  把 `%:` 当成非法转换，`"%d" % [1]` 两个 typed 平面都打出
  `for %s' and '<垃圾>'`（第二个类型名读的是垃圾指针；2026-12-23 起在那一处加倍成
  `%%`）。新增"把名字/符号拼进 `_create_global_string_with_builder` 的格式串"的
  站点先问这一句（用户标识符不会含 `%`，运算符、格式串示例会）。**`print` 的
  `sep=`/`end=` 字面量同理**：它们曾原样交给 `printf`，`print(1, sep="%s")` 读垃圾
  指针（2026-12-24 起两个 typed 平面按原文打印，含 `%` 时走 `%.*s`；神谕的
  `end=` 同形，`sep=` 仍是它的 bail）。自举子集里这张表
  查出来是动态值，不能对它调 `str.replace`——按名字分支，或先落一个带注解的局部
  名字。
- **pyobj_type_name / pyobj_panic_fmt 已提前创建**
  （`_create_panic_helpers`，`_create_pyobj_operations` 的第一条），
  `_create_generic_iter_runtime` 在 `list_sum` 之前调用——这两个
  次序是 sum/数值运算符的文案依赖；在它们之前新建需要类型名或
  格式化 panic 的运行时函数不再需要挪创建点，但新前缀函数仍须
  `regen_rust_prefix.py` + cargo build，且文案常量打印在创建它的
  函数之后（前缀快照的边界不变量）。
- **解包一律过 `pyobj_unpack_keys`（2026-12-13）**：元组赋值的通用右值、
  for 元组目标的元素（`_unpack_boxed_into_targets`，含 boxed dict 的
  `.keys()/.values()` 对）、推导式元组目标——凡是"把一个值拆成几个
  名字"的发射点都先过这个入口（`pyobj_iter_keys` 的元素列表 + 解包自己
  的门：`TypeError: cannot unpack non-iterable %s object`），再读长度、
  再下标。别自己 `pyobj_len`/`pyobj_len_raw` + `pyobj_subscript`：标量答
  null（解引用即段错误）、dict 按 int 下标答 KeyError、`pyobj_len` 对
  str 盒按字节计长——三个发射点各写过一遍，三处同错。神谕在两处循环
  目标自己发射，新增/移动调用点要同改（`conv_dyn_for`、推导式元组
  目标；`tuple_assign` 神谕整体 bail）。**种类推断**：
  `_add_tuple_candidate` 的非容器元素带种类记进 `mixed`，
  `_walk_assign_kinds` 末尾对"另有标量候选且种类不同"的名字置 None
  ——给名字绑值的新路径若绕过 `_add_kind_candidate`，就会出现"槽的
  种类站住、值被静默改写"（`p = 0.5; p, q = 3, 4` 答 `7.0`）。参照
  解释器的 for 元组目标与元组赋值共用同一个解包例程（两个解释器
  `interpreter.py`、`ir_interpreter.py` 同改）；它自己也会落后于 CPython，
  修编译平面前先拿它和 CPython 逐形状比。`pyobj_unpack_keys` 对空盒子
  的检查只是这个入口自己的；`pyobj_iter_keys` 自己的入口判空是 2026-12-24
  加的（下一条）。
- **运行时函数先判空再读 tag（2026-12-24）**：None 是 NULL `pyobj*`。入口就
  读盒子 tag 字的运行时函数（接收者或实参可能是运行期的 None）必须先过
  `_null_entry_guard`（`silu/pyobj_runtime.py`：入口块判空，空盒子进自己的
  块、`pyobj_panic_fmt` 报 CPython 文案；`pyobj_subscript`、
  `pyobj_subscript_set`、`pyobj_contains`、`pyobj_iter_keys` 在用），已有
  空操作数分支的（`pyobj_add`、算术模板、四个有序比较）把空操作数送进报错
  分支——不是读它，也不是答 False（`n <= 0` 里的 None 曾答 False，程序沿着
  "否"的分支跑下去）。**空指针读是未定义行为，不是"崩"**：普通链接
  （`silu build`、`siluc --no-lto`）是 SIGSEGV，驱动的 LTO 链接把这次读折叠成
  poison 后落进任意分支——同一份 `.ll` 上 18 个算术形状碰巧报对了文案、
  `None + 1` 什么都不打印退出 0、`None[0]` 是 SIGTRAP（51 个形状里 21 个与
  Python 平面不同）。所以**"在 siluc 下没问题"不是证据**：运行期 None 的形状
  要在普通链接上测（`pybuild` 平面），两个编译平面都要跑。新增运行时函数时，
  只要它对某个可能来自动态值的指针参数做 `load`/`gep`，就先问这一句。
  钉在 `tests/test_dynamic_semantics.py` 的 `runtime_none_*` 行；神谕经前缀
  快照自动同步（`tools/regen_rust_prefix.py`）。
- **导入的模块名是文件自己的名字（2026-12-13）**：内联把 `a.X` 改写成
  `X`，改写表只含**本文件**的 import 语句绑定的名字（`import a` 绑定
  `a`、`import a as f` 只绑定 `f`、from-import 不绑定模块名；函数体内
  的 import 提升后算整个文件的）。三个前端同形：`silu/importer.py::_expand`
  记下自己的顶层语句（按 `id`）与 `visible`，只改写它们；
  `silu_fe.si` / `main.rs` 用与语句表平行的 own 标志（`is_own`——自举端
  是不注解的动态列表，神谕没有 `list[bool]` 局部量）。`aliases` 表仍是
  整个程序的（别名 → 导出名），别的文件的语句进 `out` 之前已按它自己
  文件的 import 改写过，**不能再被父文件的表扫一遍**。新增"往语句表里
  放语句"的站点要同步维护平行标志（弹出/放回 line 标志时两边同动）。
  改的是接受面 → 落地前跑全量逐文件，并用矩阵对拍新旧两棵树。

- **两个手写前端有嵌套上限，与 CPython 同处同文案（2026-12-23）**：`silu_fe.si`
  与 Rust `main.rs` 在**消耗 token 时**数括号（`fe_token_taken`，由 `nxt()`
  调，`accept()` 也走 `nxt()`——别再直接 `self.pos += 1`）：同时打开的 `(` `[`
  `{` 超过 200 → `too many nested parentheses`；块（`parse_block` 入口）超过
  99 层 → `too many levels of indentation`（在块的首个语句处报，行号与 CPython
  的缩进错误一致）；不带括号也不带缩进的嵌套（一元 `-`/`+`、`**`、`not`、三元、
  `elif` 链、lambda 体）按解析器帧计数（`fe_expr_enter` / `fe_expr_leave`，
  lambda 体计 24 帧），超过 12,000 帧 → `too deeply nested: ...`。此前两个前端
  来者不拒、栈溢出即崩（实测：自举前端 2,371 层 lambda、56,234 个一元运算符；
  神谕前端 3,000 层括号、5,000 层块、12,000 项链、1,333 层 lambda）。Rust 前端
  的 `compile` 跑在 512 MB 栈的线程上。**新增递归下降的递归点**（新的不带括号
  的嵌套）两个前端同加一对 enter/leave，每层权重相同——两个前端对"接受 / 拒绝"
  必须一致；带括号的嵌套由括号计数兜底。**神谕前端的 `Val::List` 是
  `Rc<Vec<Val>>`**：
  `get` / `body_list` 返回的都是克隆，以前每读一个子树就深拷贝它下面的一切
  （时间与内存都是深度的二次方：12,000 层三元 27 s / 23 GB，10,000 条 `elif`
  20 GB 后被系统杀掉）；现在克隆只复制指针，改一个已包装的列表走
  `Rc::make_mut`。门禁 `tests/test_deep_nesting.py`（CPython 的上限按运行时的
  CPython 二分；12,000 与 500 是 Silu 自己的数，写死）。**边界**：嵌套 lambda
  第 501 层到约 3,000 层 CPython 接受、自举编译器响亮拒绝（自举前端的栈撑不到
  CPython 的上限）。
- **驱动的子进程死于信号要说信号（2026-12-23）**：`tools/siluc_main.c` 的
  `run_capture` / `run_quiet` 一律经 `child_exit_status`（没退出就记
  `g_child_signal`），报 `siluc1 was killed by signal 9 (Killed)`、
  `clang step was killed by signal …`。此前是 `WIFEXITED(status) ?
  WEXITSTATUS(status) : 1`——编译器自己崩了（栈溢出、被 OOM 杀）与程序被拒
  同一个 `rc=1`，文案是 `siluc1 failed on the input: `，冒号后面是空的。新增
  子进程步骤照此报；测试用 SIGKILL 的替身（`tests/test_siluc_driver_memory.py`；
  abort / SIGSEGV 每跑一次 macOS 写一份崩溃报告）。
- **转换器的拒绝带行号（2026-12-23）**：typed 转换器五个文件
  （`typed_codegen/call/match/expr/helpers.py`）里的每条拒绝都是
  `raise X(_at(msg))`；自举孪生由同一份源码生成，`pybuild` 与 `siluc` 报同一句
  （`... (line N)`，N 是被拒语句的首行）。行号住在 `typed_helpers.py` 的模块级
  状态里（`_REFUSE_LINE`、`_LINE_DEPTH`、`_LINE_ENCLOSING`、`_LINE_MARKED`），由
  `TypedCodegen._convert_statement_scoped`——语句经过的唯一漏斗——维护：IR 在
  每条语句前放一个 `["line", n]`；漏斗见到标记就记下"这一深度上被宣告的下一条
  语句"和它外层的行（已标记则不覆盖：收集嵌套 def 的那一遍跳过 def 本身，连续
  的标记属于同一个语句表）；语句转换完，把外层的行放回去，并把更深的表项弹出
  （留着的话，下一条语句会被报成内层的行；按表长清零则先深后宽的程序付二次方
  的代价）。整模块的预检在转换任何语句之前拒绝 → 行号是 0，**不带行号也不编
  一个**。新增 raise 一律套 `_at`；套过的不许再套**（函数体转换外层曾有一个包装，
  把内层拒绝的文本再套一次 `_at` 并加上 `in function 'f':` 的前导——B3 落地当天它给
  函数内每个 `NotImplementedError` 加了两个后缀 `(line 7) (line 7)`；那个前导自举
  平面从来没有（Silu 没有 try/except，压平器丢掉包装），两个 typed 平面在这一族上
  文案不同、两处测试靠正则抹平。包装已整个去掉：拒绝在 raise 处带行号，两个平面同
  一句）。`endswith`/`in` 断言与"结尾行号对不对"的测量都看不出多一个后缀，只有与
  神谕逐字比的 `tests/test_wave7_alias_call.py` 抓到——**给消息加后缀的改动，验证时
  数后缀的个数**。`ruff` 不查这些，靠
  `tests/test_refusal_lines.py` 的形状钉住（顶层、函数体在模块语句之后、嵌套 def
  之后的语句、match 的第二个 case、多行语句报首行、关键字实参、预检无行号、函数内
  的 `NotImplementedError` 恰好一个后缀；嵌了异常文本的消息不交给 `_at`）。
  逐字钉拒绝文案的测试用 `tests.refusal_words` 去掉行号再比（各文件自己的
  `_norm_refusal` / `_words` / `_refusal_text` 都过它；新增这类测试照此）。Rust
  神谕转换器的拒绝不带行号（`silu-conv: unsupported ...`），不镜像。
- **Python 平面的递归上限（2026-12-23）**：`silu interpret` / `silu build` 的
  前端、IR 生成器、转换器是递归程序，`cli.main` 在命令期间把 Python 递归上限提到
  1,000,000（3.11 起 Python 帧在堆上，百万帧约 270 MB；命令结束还原——**只在命令
  里**，进程内直接 import 的调用者不受影响，跑深度程序要自己留余地）。IR 的 JSON
  往返不靠 C 递归：`json_to_tuples` 迭代；`json.loads` / `json.dumps` 的 C 编解码
  器在约 10,000 层处停下（与 `sys.setrecursionlimit` 无关），
  `parse_ir_from_json_string` / `ir_to_json` 在那之后换 Python 写的那一份。**解释器
  自己给 Silu 递归设上限**：`interpreter.SILU_RECURSION_LIMIT = 1000`（CPython 的
  默认值；模块自身算第 1 帧，第 1,001 帧抛 `RecursionError("maximum recursion
  depth exceeded")`），AST 解释器在 `Function.__call__` / `LambdaFunction.__call__`
  进出（帧数记在 `threading.local` 里，是线程自己的），IR 解释器在
  `_push_local_env`——实测两个解释器与 CPython 同在 `f(998)` 可、
  `f(999)` 报。**新增"执行 Silu 函数体"的路径要过这两个入口**，否则那条路径的递归
  没有上限。**测试里别用 `==` 比两棵上万层的树**（`list`/`tuple` 的比较递归经过
  C，同样在约 10,000 层处 RecursionError），逐层走下去比。钉在
  `tests/test_deep_nesting.py` §6–§7、`tests/test_ir_utils.py`、
  `tests/test_ir_interpreter.py::TestRecursionLimit`。
- **名字 `fmt` 归编译器，规则住在解析期（2026-12-23）**：f-string 被前端
  降级成一次 `fmt(…)` 调用，到了 IR 层它与程序自己写的 `fmt(…)` 调用是
  同一个节点——**只有解析器分得开**（Python 前端是 AST 的 `JoinedStr`）。
  所以拒绝定在三处：`silu/importer.py::_flag_fmt_functions`（AST 层，打
  标记进 `_front_end_refusal`）与两个手写前端的解析器（`silu_fe.si` 的
  `fe_fmt_*`、`main.rs` 的 `fmt_*`：调用点登记、降级 f-string 时打标、
  函数解析完时核对）。三种形状：模块绑定且程序调用（`fe_layout_no_fmt` /
  `_FMT_BOUND`）；函数调用而自己有同名参数/变量/推导式目标（`_FMT_CALLED`）；
  声明同名嵌套函数的函数里有 f-string，任意深度、含嵌套函数自己的体内
  （`_FMT_NESTED`）。**拒绝面按"会不会分叉"划，不按名字划**：转换器自己的
  `_call_named` 就有六个局部 `fmt` 加 f-string（从不调用）——一刀切拒名字
  会断自举。**自举前端的模块级状态用带类型的平铺 `list[int]`**：神谕转换器
  收 `list[int]` 全局的 append/pop/下标读写，不收记录列表（`FE_FMT_STACK
  = [[…]]` 那版让 `ll conv vs rustconv` 在 `silu_fe.si` 上 bail），也不收
  `enumerate` 过模块级 typed list（`expr_i64 type`）——语料里的自举源码
  写进新形状前，先拿小程序问一遍神谕（给它 `.si` 路径，不是 IR 文件）。
  两个手写前端的后两条在函数解析完时就报，早于模块级布局检查；Python
  前端是全部打标记后取最小行号——一个程序同时有多处违规时，谁先被点名
  可能不同。f-string 花括号由子解析器解析，其 token 行号从 1 数起：报
  行号用 f-string 自己的行。钉在 `tests/test_reserved_fmt.py`（48 项，含
  "照旧合法"的 17 个形状）。

- **没有 `.si` 的 import 在 import 处拒绝（2026-12-23）**：三处同形——`silu/importer.py`的 `_refuse_import`（`front_end=False` 即解释器的路保留节点，由 `visit_Import` / `visit_ImportFrom` 执行到时抛 `ModuleNotFoundError`；带点的名字报第一个分量，同 CPython）、`silu_fe.si` 的 `fe_refuse_import` 一族（模块级展开与函数体内提升两处）、`main.rs` 的同名函数。已知的不用文件的 import 只有两个：`from c import ...`、`from __future__ import ...`（`_KNOWN_FROM_MODULES`；自举源码带着它；`from __future__ import x as y` 仍按改名规则拒）。文案由 `_missing_module` / `fe_missing_module` 拼出，测试用一个共有的片段找它；拒绝带行号——Python 前端 `… (line N)`，两个手写前端用解析器自己的前缀（`M4 error line N : ` / `silu-fe error line N: `；行号取语句表里紧挨着的 `line` 标记，函数体内的由 `fe_collect_imports_list` 随节点一起带出）。自举前端读 stdin、按**自己的 cwd** 找 `.si`（Rust 前端拿到路径后自己 chdir 到文件所在目录）——`tests/planes.py` 的 `silu_fe` 平面因此在程序所在目录运行。**改「拒绝什么」之前，扫仓库自己的 `.si` 要连生成文件一起扫**：`typed_codegen_flat.si` 顶部留着原 Python 源的 `import os` / `from typing import …`（惰性），当时我的扫描把它排除在外，第一次重建自举链就断了——修在压平器（`--si` 模式去掉 AST 里的 import 节点），不手改生成文件。用 `import os` 当「外部导入」替身的测试（`test_frontend_malformed`、`test_frontend_agreement`、`test_import`）已改成 `.si` 模块或 `from __future__ import`。

- **int-only 平面没有静默答案（2026-12-13）**：`tools/irvm`（Rust 字节码
  VM）、`selfhost/ir_vm.si`（孪生，字节码必须逐字节相同）、
  `selfhost/ir_interp.si`（树解释器）在 int 子集上答 CPython 的答案
  （bool 打印成 0/1 是唯一既定差异），子集之外一律非零退出、不输出
  程序结果。门禁 `tests/test_irvm.py`（参照 = 真 CPython 运行程序本身）。
  改这三个平面时：(a) 表达式 lowering 的栈效应要配平——
  `OP_JUMP_IF_FALSE` 会弹栈，操作数要留在栈下时先 `OP_DUP`；
  `print(...)` 语句不跟 `OP_POP`（`OP_PRINT` 自己取走实参）；(b) Rust
  的 `/`、`%` 向零截断，Python 的向下取整——走 `floor_div` /
  `floor_mod`；(c) VM 里 `pop().unwrap_or(0)`、`get(..).unwrap_or(&0)`
  一类兜底一律是响亮错误；(d) 槽区零初始化 ≠ 已绑定：`slotbound`
  （孪生 `SLOTBOUND`），读没存过的槽是 NameError；函数返回时截断槽区；
  (e) 改了 `ir_interp.si` 要跑 `tools/wasm_gates.sh`（它在
  `wasm/test_compile.mjs` 的清单里，也是 `wasm/test_run.mjs` 的参照，
  `/tmp/ir_interp_native` 按源码 mtime 重建）；`wasm/test_run.mjs` 的
  `INTERP_LOUD` 是"ir_interp 会 bail 的示例"清单，ir_interp 能跑的
  示例变了就要同步。

- **解包个数不符的文案（2026-12-13）**：`ValueError: not enough values to
  unpack (expected N, got M)` / `too many values to unpack (expected N)`，
  由运行时 helper `silu_unpack_mismatch`（`silu/silu_ir_to_llvm.py`
  里 `silu_panic` 旁边创建）打印，行号与退出约定与 `silu_panic` 相同。
  typed 平面：条件触发用 `_panic_unpack_if(expected, actual)`（与
  `_panic_if` 同 block 布局，一条 `call silu_unpack_mismatch` +
  `unreachable`），无条件处用 `_emit_unpack_mismatch`；别再拼不带数目的
  `ValueError: unpacking mismatch`。神谕对应 `unpack_check`（
  `overflow_check` 同布局），ir2c 的 C 文本只由 `unpack_count_c` 一处生成。
  编译期已知的字面量不符也带两个数目。新增解包形状时三侧同改；
  新前缀函数必须 `regen_rust_prefix.py` + `cargo build` 并在
  `tests/test_asan_reachers.py` 补到达程序（本轮前缀 571,370 B）。

- **编译期拒绝一类值之前先看仓库自己（2026-12-13 bytes）**：`const_b`
  现在在 typed 转换器里按名拒绝（`bytes literals are outside the
  compiled Silu subset`）；新增同型拒绝时，先 grep 仓库自身有没有该
  构造（编译器自己的合法用法要先消掉或复用现成 helper），否则自举
  链当场断。前端三份保持不变（IR 里 `const_b` 继续一致），拒绝在
  typed 转换器落点；Rust 神谕本来就对 `const_b` bail，ir2c 是正确
  打印 repr、按名拒绝未实现操作的后端，别统一误伤它。C 后端的
  `_panic_string`（panic 消息 C 字符串全局的 intern 构造）就是
  `_create_char_idxerr_global` 手写版本的现成替身。

- **别让未知 IR 节点静默变空语句（2026-12-13）**：动态转换器
  `silu/silu_ir_to_llvm.py::_convert_node` 的 else 是
  `NotImplementedError("unsupported IR node: ...")`。新增为它的类填
  分支时别把分支写成 `if obj_val and key_val and val_val:` 这类把
  未处理操作数当假值跳过的静默兜底——`subscript` 与
  `subscript_assign` 已在
  `tests/test_silu_ir_to_llvm.py` 钉住（未知 op 必响亮），而已知的合法
  空返回值不是这个含义。`_fields` 异常在 `silu/ir_interpreter.py` 也不再
  吞掉。有重复实现先找现成 helper（上轮 `_panic_string`；本轮删死代码），
  把大块分派拆小不是目标：保持清晰与本仓库自己的差分纪律。

- **方法作值只有 `self.<method>` 且必须全盒（2026-12-13）**：funcref
  盒（`pyobj_fnref`）只绑**当前** `self`，`_box` 的 func-kind 分支从
  `self.variables["self"]` 取值；`_emit_field_read` 的方法值分支因此
  只接受字面名字 `self` 的接收者，并要求目标在 `_fn_table`（全盒
  ABI）里，否则两条 `NotImplementedError`。新增“方法作值”的发射路径
  （别处读属性、把方法塞进容器、getattr）同守这两问；想让另一个
  接收者的方法可用 = 实现方法闭包 = 新语言特性，先拿用户裁决。
  钉在 `tests/test_semantics_vs_cpython.py` 的
  `method_value_of_another_instance` / `typed_method_value`。

- **IR 注解不是裸字符串，失败转换不得保留原值（2026-12-15）**：
  `silu/ir_interpreter.py::_execute_assign` 的注解先用
  `_annotation_name` 取基名（真实 IR 为 `["name", T]`，旧手写 IR 可为
  裸字符串）；`int/float/str` 转换失败必须 TypeError，不能 `pass` 后
  继续 `_set_variable`。新增注解种类时同时覆盖“名字节点形状、失败不
  绑定、成功后的值类型”三面；`bool` 的 truthiness 与字段的严格
  `_coerce_for_annotation` 不是同一套规则，别为“统一”顺手改语言语义。
  钉在 `tests/test_ir_interpreter.py::TestAnnotatedAssignmentContract`。

- **裸注解声明不绑定，显式 None 是另一种节点（2026-12-16）**：
  `silu/ir_interpreter.py::_execute_ann_assign` 先判 `value is None`
  并直接返回；真实 IR 的显式 None 是 `("const", None)`，不能混为
  裸声明。旧的 C 风格默认初始化只服务带值节点求得 None 的旧形状，
  不得让 `x: int` 凭空绑定。新增注解赋值路径同时测“无右值后读取
  为 NameError”与“显式 None 正常绑定”，钉在
  `tests/test_ir_interpreter.py::TestAnnotatedAssignmentContract`。

- **旧手写 IR 的裸字符串注解有自己的转换契约（2026-12-16）**：
  `silu/ir_interpreter.py::_execute_assign` 用
  `legacy = isinstance(annotation, str)` 分流——生成 IR 的
  `["name", T]` 形状享受严格规则（float 进 int、失败转换 →
  TypeError），旧手写 IR 的裸字符串保持旧行为（数字 stringify、
  失败保留原值，`tests/test_type_annotations_ir.py` 钉住）。
  新增注解种类时两侧都要覆盖；判形状别只认 `["name", ...]`，
  也别把裸字符串一并收紧——那会让 15 个旧契约测试与 CI 分片红。

- **表达式作被调者：拒绝文案说形状，不打印 IR 节点（2026-12-16）**：
  `silu/typed_call.py::_convert_call` 在 `str(func_node)` 兜底之前按
  节点种类分流——`funcref` = 函数内被提升的立即调用 lambda（先赋给
  局部名字），`lambda` = 模块级 lambda（定义在函数里），其他 = 通用
  表达式被调者；`name` 节点继续落到 `call to unknown function '<名>'`
  （`_call_named` 先作答，测试钉着这条）。新增「不是名字/属性的被调者」
  发射/拒绝路径时先在这里给名字，别让 `str()` 把节点打给用户——
  报错文案是程序语言的一部分，不是调试输出。

- **IR 里的裸字符串是名字，不是字面量（2026-12-16）**：
  `silu/ir_interpreter.py::execute` 的叶子分支只做变量读；旧的
  `_looks_like_string_literal` 猜测（单个大写字母、大写开头、硬编码
  常用词表）已删除。手写 IR 的字面量必须写成 `("const", ...)`——
  生成器一直如此——未绑定的裸标识符响亮 `NameError`。新增"叶子值"
  路径时不要按字符串内容猜测语义；`silu exec` 文档里的手写 IR 示例
  同样适用。钉在
  `tests/test_ir_interpreter.py::test_an_unbound_bare_identifier_is_not_a_string_literal`。

- **格式化失败就是失败，不是"把实参拼出来"（2026-12-16）**：
  `silu/ir_interpreter.py::_builtin_printf` 直接用 Python `%` 的语义，
  坏格式/不兼容实参响亮 TypeError；旧实现吞掉 TypeError/ValueError
  后把格式串与实参空格拼接，等于回答了另一个程序。数值字符串转数字
  的便利保留（手写 IR 的裸 `"42"` 喂 `%d`）。新增内建格式化路径时
  同一条：失败必须响亮，不得输出近似文本。钉在
  `tests/test_ir_interpreter.py::test_printf_with_a_bad_format_raises`。

- **ir2c 的赋值/删除语句（2026-12-13）**：`tuple_assign`/`multi_assign`/
  `delete` 必须同时进 `flow_stmt` 与 `collect_assigned_names`——否则条件
  绑定的名字漏进 `unsafe`，未走到的分支读到未初始化槽（静默垃圾）。
  `multi_assign` 的每个嵌套语句带**同一个值节点**：只 `eval_once` 一次
  （取第一个的 assign/subscript_assign 值位置；链里的 `tuple_assign`
  用同一临时解包），目标从左到右、每个目标的 base/key 在自己回合求值；
  属性目标拒绝（typed 平面也拒）。解包动态值先查 tag（4/5/6）——
  `plen` 对非可迭代返回 0，不查就答 ValueError 而非 CPython 的
  TypeError；`pget`/`plen` 本身支持 str 盒按码点解包。`del` 的 typed
  list 用 `list_pop_at`（值丢弃、泄漏与 .ll 同）、obj list 用 `p_del`
  （tag 6/4/其他 = TypeError；view 共享 List*，删除对别名可见）、typed
  dict 用 `dict_del`/`dicti_del`。前端已拒嵌套元组目标、链式属性目标、
  切片删除——后端不重复实现。推导式元组目标：每个名字独立循环变量与
  遮蔽类型，`.items()` 键再值，动态 pair 序列先查 tag 再 plen。
- **ir2c 的切片与推导式（2026-12-12）**：typed list 切片走
  `list_slice_raw`/`list_slice_str`（边界与 `p_slice` 同一套钳制；str
  元素拷入结果）。**切片操作数各求值一次、从左到右**——C 不保证实参
  顺序，base/lo/hi/step 里有工作的多于一个时先用 `seq_decl` 落名；str
  切片的默认上界曾读 `base->cp` 第二次（`s()[lo():]` 把 `s()` 跑两遍）。
  推导式 `comp_expr` 是一个语句表达式：可迭代对象在外层作用域求值一次
  （先于目标绑定），目标绑定循环变量，经
  `shadow_names`/`shadow_c`/`shadow_ty` 遮蔽同名函数局部量；**`var_type`
  也要先查遮蔽表**（记录类元素的字段读经 `class_of_expr` 走它，只改
  name 臂不够）。条件按序短路，元素（或键再值）每轮一次；str 目标持
  自有拷贝。可迭代：range（同一防溢出步进）、typed list、str（码点
  快照）、动态 list、dict（裸/`.keys()`/`.values()`，插入序 + 中途
  改动 RuntimeError）；结果是元素的 typed list 或嵌套值的动态盒列表，
  dict 推导式按 key/value 种类选槽。**加能力前先确认 .ll 平面也支持**：
  `sort`/`sorted`/`dict.update`/切片赋值不在编译子集（.ll 平面也拒），
  ir2c 单边实现 = 引入新语言特性；set 推导式随 set 整体缺席而拒绝。
  `Gen` 的类体字段按位置构造——加字段要同步全部 5 处 `Gen(...)`。
- **ir2c 的 view/copy 之判从"返回"出发**（2026-12-12）：`fn_reasons`
  扫**返回语句**（`held_value`/`held_bind`/`held_stmts` 的不动点：参数对象、
  模块容器、字段、元素、别人答案），任何"fresh"答案（函数自己造的容器）
  就让调用点的答案按 COPY 装箱——VIEW 与 typed 容器合一，动态侧换元素
  种类就炸。**别按"函数体读过什么"判**：读参数只说明读过，加工函数
  （`ys: list[int] = []; ys.append(xs[0]); return ys`）交 view 是错的。
  `find_unfresh_functions()` 在 `summarize_params()` 之后（形参种类先定）。
  **答案混合**（既有自己造的容器、又有别人可能的容器，`return xs` 与
  `return [0]`）保持 VIEW：shared 支的身份保住（copy 会静默不改原 list），
  fresh 支换元素种类是响亮 TypeError（自举前端 `fe_flush_text` 就是这形状，
  不能拒）。
- **神谕也跟随派生值：`kept_follow`/`kept_held_sources`/`kept_mutate(through)`**
  （2026-12-12）：`x = y`、`x = y[0]`、`x = [y][0]`、`x = [y][0:]`、
  `x = [get()] + []`、`x = [get()] * 2`、`x = [v for v in y]`——被读名字的
  记录由新名字接管（值是副本名本身或 keeper 的元素 → 新名字**就是**副本）；
  `kept_mutate(root, through)` 只有**经元素路径**（接收者/目标基座不是名字：
  `x[0].append`、`x[0][0] = v`）才标脏，`x.append`/`x[0] = v` 是增删元素；
  赋值、元素存储、变更方法实参三个臂都跟"经名字留住的副本"；常量下标取
  容器表达式的一个元素（`kept_follow_subscript`），未知/越界下标算每个元素。
  新增"会留下副本"的值形状时 Python 平面与神谕**两侧同改**。
- **答案副本经"程序自己造的值"跟随；keeper 自身结构/存储 ≠ 经元素的路径**
  （2026-12-12）：`x = get() + [1]`、`x = get() * 2`、`x = y[0]`、`x = [y][0]`、
  `x = y[0:]`、`x = y`、`x = [v for v in y]`、`r, z = get() if c else (None, 0)`
  ——凡是"用部件造出新容器/取其中一件"的值都可能留住副本，扫描 pass 按程序
  顺序走它的部件（`_alias_derives`/`_alias_derived_parts`）；**拼接/重复的
  调用操作数被消费**（`R` 记 `_alias_consumed`，记录退休：运算符拷的是元素，
  不是那个容器）。元组目标按 `_alias_answer_places` 的**位置**收养，嵌套
  容器字面量自带 `U` 括号。keeper 分三层：名字自身的结构/存储变更
  （`x.append`、`x[0] = v`、`del x[1]`、`d.update`、别名 `y = x`）只增删
  元素、**不**标脏副本；**经元素路径**的变更（接收者/目标基座不是名字：
  `x[0].append(7)`、`x[0][0] = 9`）才标；源自身变化在读副本前拒。`H` note
  带"名字自己持有的元素"，`L` 是别名链接。新增"会留下元素"的形状时，
  Python 平面（`_alias_derives`/`_alias_elem_sources`）与神谕
  （`kept_elements`/`keeps_elements`）**两侧同改**——只改一侧就是单边静默。
- **神谕：语句表达式里的每个调用都套用被调方摘要**（2026-12-12）：`kept_scan_expr`
  递归到调用节点就按裸调用语句的同一套处理（`kept_scan_call`）——`y = g(n)`、
  `print(g(n))`、`return g(n)` 与 `g(n)` 同义。此前只有裸调用语句才
  `kept_call_changes`，函数里留着副本时被调方改了源没人知道（答 `3 5` 应 `5 5`）。
  摘要的 `fg` 里混着"给出去了/存起来了"的模块名（`return a` 也进 `fg`）——
  **凡是"调用点套用摘要"的新位置一律读 `mchg`（原地改的模块名），不读 `fg` 的
  G 标签**，否则每个"留着答案再读它"的程序都被拒。推导式从字面量可迭代对象读出
  的副本由结果留住（`answer_check` 对每个 gen 的 iterable 也走
  `literal_answer_sources`）。STATUS 里"已记录未修"的神谕条目逐条实测：这条就是
  静默错答案。
- **留着答案副本的值先走值、再绑名**（2026-12-12，KEEPER 规则）：`x = [get()]`、
  `x = [a2 for _ in r]`、`x = [a2] if c else 0`、`x = c and [a2]`、`r, z = get(), 5`、
  `x = [f(get())]`——"值会留下它的元素"的绑定，扫描 pass 用两条 note 夹住：`U
  [holders, unpacked]` → 按程序顺序走值（读点照常记）→ 目标名绑定（`b`/`r` 弹
  `suspect`）→ `u` 让目标名接管这一趟走出来的每条答案记录（已被 `K`/`s` 持有
  的重新进 `suspect`，散的收养；解包按 `_detach_answer_places` 的位置收养）。
  此前先绑名后走值：副本记录造出来时没有 holder，当场判"散"而死，
  `x = [get()]; a2[0] = 5; print(x[0][0])` 静默答 3。**新增"值会留下元素"的
  形状**（新的容器字面量、新的推导式、新的条件/短路表达式）同时进 Python 平面
  的 `_alias_is_comp`/`_alias_is_branch`/`_alias_comp`/`_alias_stored_arg` 与
  神谕的 `kept_elements`/`keeps_elements`（Kept 注册 `literal_kept_names` 与
  答案来源 `element_answer_sources` 两处都读它）。**不折叠条件**：条件表达式
  的一支会留下副本，就按"会留下"算（与 `if` 块一致）。**放宽一个调用点/接受
  面之后，把 keeper 探针族整体重跑一遍**（`/tmp/w12_survey/h|o|p|q`，84 个）：
  (d)+(f) 放宽时这一族才第一次静默，被放宽的那一格自己是对的。
- **解箱副本（动态 → typed）也由同一个追踪器跟随**（2026-12-12）：任何
  "动态值解箱进 typed 槽"的发射点（`ys: list[int] = <动态值>`、typed 结果
  函数返回它、`object` 字段/动态元素/callee 答案）在编译平面上都是
  `pylist_to_rawlist` 的**拷贝**；`_detach_bind`（typed 目标且 typed 来源为
  空）与 `_detach_return`（结果为 raw 容器的调用答案）建 `unbox` 记录。
  源的身份：名字的 provenance 标签；动态名字当前绑定的 `("d", name,
  serial)`（每次重绑定退休，`_detach_dyn_rebind`；`_detach_dyn_lives` 说它
  是否活过作用域）；`object` 字段名；动态元素的名字；callee 的 `kp`（存进
  模块级动态容器的形参——`esc` 含 `return v`，**不能**当留存用）。只增长
  容器的变更（`append/insert/add/extend/push`）仍记 `fg`（wave 7 的
  copy-back 规则读它，语义不变），另记 `fs` = 重写元素内容的变更；
  `_detach_change(..., structural)` 对"fg 有而 fs 无"的标签跳过"元素拷贝"。**copy 模式
  （`_detach_value_terms(..., True)`）只为动态种类（None/OBJ）的形参产生
  `["a", i]` 项**——int/str 形参曾被当成容器拷贝，语料 ir2c/wasm_backend/
  nested_fn 被错拒。结果种类（`_detach_ret_kind`）非空 = 调用点已存在拷贝
  （在 callee 的 return 解箱）；动态结果 = 拷贝只在调用方的解箱处。新增
  "解箱进 typed 槽"的路径必须补记录，否则又是一族静默错答案。钉板
  `tests/test_wave10_unboxed_copy.py`。
- **wasm 后端的运行期 TypeError 走 `$panic_type`（2026-12-11）**：调用一个不是
  函数的值（形参/局部量/模块变量）时，按 typed 平面的运行期约定打
  `TypeError: '<type>' object is not callable (line N)` 并退出 1。新 arm 用
  `emit_not_callable`（语句）或 `bound_guarded`（表达式内 `$def` 测）——别再发裸
  `unreachable`；实参的求值走 `drop_arg_values`/`drop_args_not_callable`，
  而"实参数量/种类错"（`drop_args`）仍是 trap，两者的文案不同，别混。
  运行期件在 EXTRA（`need_extra("panic")`）：`$panic_type` 函数 + 头部的
  `exit` 导入（导入必须先于一切定义，头部是 `"(module\n"` + 可选导入 + `RT_HEAD`
  拼的），所以只有带这族形状的程序 WAT 变。**消息的数据段在该调用点 intern，
  绝不跨 `infer_kinds` 缓存指针**——它会把 ar 的 off/segs 回滚掉，缓存住就是悬空
  指针。类型词只能来自静态种类：记录实例在不透明 i64 槽里，报 `int`。
- **wasm 门禁里"运行期 TypeError"探针是独立一节（NOTCALL）**：CPython 的
  TypeError 走 stderr，所以参照只能是 typed 平面的文案；断言 = 退出码 1 +
  stdout 逐字节等于文案（含行号）+ CPython 自己的 stdout 是它的前缀
  （实参输出保留）。`TRAP_PROBES` 的判据仍是"pre-trap stdout == CPython stdout"。
- **解箱器的家族对称（2026-12-11）**：`_unbox` 的每个种类家族要有受检解箱器，否则
  "注解槽接动态值"的**所有**路径（带注解的返回、`ann_assign`、带类型形参、字段）都在
  这一个岔口撞 `cannot unbox into <kind>`。新增一种容器种类照
  `_create_pydict_unbox_runtime` 的形状：一个三行运行时函数 = `rawdict_new()` +
  该家族已有的 copy-back 转换器 + `ret`，用**同一份** entry 扫描与 tag 检查，文案自然
  一致；没有边界转换器的种类（`dict[str, Json]`）宁可留在拒绝里。新函数进前缀 = 所有
  .ll 变（只在前缀内）+ `regen_rust_prefix.py` + `tests/test_asan_reachers.py` 补一个
  可达程序，否则 `test_runtime_reachability` 红。
- **神谕没有脱钩副本追踪器，跨表示复制只在"新鲜"时接受（2026-12-11）**：动态 ABI 的
  值变成 typed 容器/标量时两个平面各复制一次；Python 平面用 `_detach_*` 跟踪副本，
  神谕没有。于是神谕的跨表示接受点必须自带两道问：①`alias_needs_back`（被调方会不会
  原地改这份副本——会就是"没有 copy-back"的响亮拒绝；dict 传 `Some("dict")` 让文案说
  dict）；②`dyn_unbox_is_fresh`（盒子是不是没人别处持有的新值——名字、字段、元素、方法
  答案、递归答案一律不算）。新增"动态值 → typed 槽"的接受点先补这两问，否则就是一族
  静默错答案（本轮抓到 3 个形状：被调方改形参、返回名字的副本、局部 ann_assign 接名字）。
  接受面扩大后先跑一遍电池：parity 只有双方都接受才比较，老分歧会在此时第一次暴露。
- **"晚绑定模块名"的分析是"每个函数读什么" + 调用图闭包（2026-12-11）**：
  `_late_module_names` 不再问"有没有调用"，而是问"这次调用的被调方（沿
  `_module_call_reads` 的闭包，含类的 `__init__`）读不读这个名字"，并走完整个
  模块体取并集（早退会漏掉"更晚的调用处第一次未绑定读"——那是不健全，不是保守）。
  新增"可以产生自由读"的语句/表达式种类要同时进 `_call_nodes`/`_callee_reads`/
  `_func_call_reads` 与 Rust 的镜像；新增内建要同时进 `_BUILTIN_CALLEES` 与
  nested_hoist 的 `_BUILTIN_NAMES`（`test_the_late_name_walk_names_the_builtins_it_knows`
  守护）。被内建名遮蔽的模块/函数绑定按"值"处理（unknown → 全量计数）。
- **神谕的 Kept 记录：模块记录必须跨函数可见（2026-12-11）**：`convert_func`
  入口把表收成"模块记录"、出口恢复成"当前模块记录 + 进入时的其余记录"——恢复成
  "进入时的非模块记录"会让第一个函数之后的函数都看不见模块副本（一整个函数族
  因此静默错答案，且与函数书写顺序有关）。函数内读模块副本/源只在
  `copy_changed`/`source_changed` 时拒；函数内改动只对 `root == holder || source`
  拒；裸调用程序函数要在 `kept_scan` 里按摘要 `fg` 与被改实参名打标记
  （`kept_call_changes`）。`for` 的答案循环只在循环体 `read_only_block` 时接受；
  下标基座是非名字表达式且求值为动态盒时走 `pyobj_subscript`（基座先、键后），
  raw 基座仍拒。
- **"副本被交出去"要分两种：答案与留存（2026-12-11）**：别名摘要的 `esc` 只说
  形参的对象离开了 callee；`kpt` 说的才是"被别处留住"（`_alias_stored_tags` 里
  holder 非空——`keep.append(v)`、`o.items = v`、字面量元素、元组目标的元素），
  并且**经 `_alias_replay` 传播**（callee 留住了它的形参 → caller 也留住了）。
  `esc` 无 `kpt` = 副本只在答案里回到调用方，交给第 9 轮的答案追踪
  （`_alias_answer_only` 的三条判据：调用点做的副本、形参没被留住、
  `_detach_answer` 点名这个实参）；被接受的调用**不要**再发 copy-back
  （`index not in rec["mut"]` 直接返回）。新增"把实参存进某处"的发射点要带上
  holder，否则 `kpt` 漏记 = 静默错答案。
- **元组目标的元素按目标名为 holder（2026-12-11）**：`r, z = get(t), 5` 的元素
  不是"交给这个检查够不着的人"（`_alias_stored_arg(elem, ctx, None)`），而是
  目标名的值——用 `_bound_names(targets[pos], holders)` 作 holder，否则答案记录
  当场判死、目标名拿不到副本（静默错答案）。新增解包形式（`for a, b in ...`、
  match 捕获）时同一条：目标能"留住"什么就登记什么。

## 已知坑

- `cargo` 不在默认 PATH（见上 export）。
- **源码级审计测试要跟着重构走**：`tests/test_scope_audit.py`、
  `tests/test_ir_invariants.py` 按文本/AST 找具体的调用点——eb4ea95
  把两个生成器的弹出逻辑收进 `_forget_module_bindings` 后它红了三个
  提交才被发现。重构被审计的代码时，同一提交里跑这两个文件。
- **rs 神谕不支持带嵌套函数的方法**（`method base type` bail）：方法 +
  嵌套函数的形状留在 `tests/test_nested_defs.py`（六后端，不含 Rust），
  别放进语料钉板或 `MATCH_CPYTHON` 语义钉。
- **`silu_fe.si` 自己要过 Rust 神谕**：新写的前端代码别把属性表达式
  （`g.globals`）直接当 `list[str]` 形参的实参（`call list arg` bail）
  ——用参数逐层传递。
- 仓库根有不少历史遗留实验文件（`.attic/`、`aok*/`、`c_for*` 等），
  与当前链路无关，不要试图"清理"它们。
- CLAUDE.md 描述的是早期纯解释器时代，已过时；以本文件为准。
- 手写测试期望值先用真 CPython 跑一遍再写（本会话三次被自己的手写
  参照误导）；Oracle 新增 arm 的插入位置敏感（放错会短路既有臂），
  插完必须跑全量 ll 门禁；改运行时函数复杂度要同步审视 .ll 渲染器
  孪生（llvmlite_text.py + llvmlite.si）——它们是运行时的编译期消费者。
- 语料已非全 ASCII（selfhost/utf8_probe.si 钉码点语义）；`_rstrip`/
  `_escape_*` 等孪生热点循环已全部线性化，新增渲染循环时勿再引入
  逐字符 `+=`/循环内切片。
- Python 平面跑 `.ll` 全量对拍较慢（typed_codegen_flat 需分钟级），
  IR 平面与 Rust 平面都是毫秒级。
- **`benchmarks/*.si` 全部要过 ir2c（C 后端）**：`test_m5_benchmarks_
  match_cpython` 把每个 benchmark 经纯 Silu 的 ir2c 编译执行对拍
  CPython（record_global/jsonparse 两个在 skip 表里）。新钉板若用到
  C 后端没有的形状，放 `selfhost/`（float_edge、comp_unpack 的先例）
  并登记 CORPUS_IR + test_frontend_parity_corpus + test_llvmlite_text
  PROGRAMS 三处。
- **新钉板还受 rs 神谕字母表约束**：语料里出现的每个形状 rs 都要
  能逐字节镜像（否则 ll 门禁红）。先拿 `silu-conv` 单跑新文件看
  bail 在哪，再决定放 benchmarks/、selfhost/ 还是只进语义门禁。
- **语义测试的源码字符串也是程序**：写错缩进就是死循环（`i += 1`
  顶格写在 while 外，三个平面一起"超时"）。用例先在 pb 式四平面
  脚本里过一遍再入表。
- **进程内 MCJIT 的测试会无声地杀掉 pytest 自己**：`tests/test_str_
  builtins.run_mcjit` / `tests/test_compiled_match.py` 在 pytest 进程里执行
  编译出的程序，程序一旦 panic（`exit(1)`），pytest 就以 rc=1 消失、没有
  汇总行——全量门禁表现为进度条停在某个百分比。定位：数进度字符得到已完成
  的测试数，对照 `pytest tests/ -q --collect-only` 的顺序取下一个；或按
  文件逐个跑（每个文件单独一个 pytest 进程，死掉的只是它自己）。
- gates.sh 失败时把完整 pytest 输出留在 `gates-last-failure.log`
  （*.log 已忽略）；屏幕上只有最后 25 行，大面失败时要看这个文件。
  **日志里的一条瞬态失败不要靠重跑放过去**：先看
  `~/Library/Logs/DiagnosticReports/` 有没有 `siluc1-*.ips`——那是对
  "竞态"的证伪，5 份崩溃报告就是这么被当成重跑即绿埋掉的。
- **`clang -fsanitize=address x.ll` 不检查任何东西**：clang 只插桩带
  `sanitize_address` 属性的函数，IR 输入没有。要用
  `tools/asan_run.py`（加属性 + 已知越界读对照）。报告时 macOS 的
  atos 符号化会挂几分钟——先 `symbolize=0` 跑，再事后 `atos -o`。
- **`tools/flatten_codegen.py --si` 只给已知是 builder 的接收者补参**：
  `.si` 没有默认参数，builder 调用省略的尾参由压平器补齐。旧规则是
  "除容器名黑名单外全部补"——新起名字的 set 的 `.add(x)` 被静默补成
  `.add(x, "", "")`，编译平面的 `set.add` 忽略多余实参，只有解释器跑
  孪生时才炸（`test_si_converter_interpreter_parity`；提交时自举转换器
  里已有三处被补错的 set.add）。现在是白名单（`BUILDER_RECV` +
  `*builder`）：新 builder 局部名没登记 → 孪生构建响亮失败；新 set
  变量随便起名。`tests/test_flatten_codegen.py` 守护。
- **`silu/llvmlite_text.py` 与 `selfhost/llvmlite.si` 是手工保持逐
  字节相同的锁定孪生**（`tests/test_llvmlite_text.py` 锁）。只改
  Python 一侧对 `siluc1` 毫无作用——它编的是 `.si`，而且 `.py` 不在
  siluc1 的依赖表里，连重建都不会触发。改完 `cp` 过去再 regen。
- **`str(记录实例)` 在 Silu 里是 `"None"`**（装箱后非标量走
  `pyobj_str_conv` 的空盒），不是类名或地址。
