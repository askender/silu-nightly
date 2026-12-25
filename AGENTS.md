# AGENTS.md

给 AI 代理与本仓库协作者的工作指南。**本文件是代理上下文的唯一权威
入口**（CLAUDE.md 仅指向本文件）；写作时点：2026-11-07（最近更新 2026-12-26）。

本文件只放每次会话都必须知道的东西，并保持在 300 行以内。2026-12-26 之前
它有 1,601 行：代理的上下文窗口在第 1,177 行把它截断，后面 424 行（包括整个
"已知坑"）没有送到代理手里。现在各归其位：

| 要什么 | 去哪 |
|---|---|
| 当前状态、未关闭事项、待用户裁决 | `reference/STATUS.md`——换客户端/新会话的**第一站**，不超过 150 行 |
| 动转换器、运行时、ir2c、wasm、神谕之前要读的规约与教训 | `reference/CONVENTIONS.md`（规约 C01–C80、已知坑 P01–P18；下面的索引给出编号） |
| 某一轮做了什么、当时的数字 | `reference/log/`（旧的 AGENTS.md 与旧的 STATUS.md 原样归档） |
| 规约背后的差分实证 | `reference/PROGRESS.md` |
| 用户侧的语言边界 | `docs/python_differences.md` |

**写进这三个文件的规矩**：`AGENTS.md` 只放每次都要知道的；规约与教训写进
`CONVENTIONS.md`（带编号、日期、实证）；`STATUS.md` 只留当前状态、未关闭事项与
待裁决，过程记录写进 `reference/log/<年-月>.md`——不要把轮次记录追加进
`STATUS.md` 或本文件（那正是它们长到 139 KB 和 525 KB 的方式）。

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
| `silu/` | Python 主实现：CLI、参考解释器、IR 生成、typed LLVM 转换器（`typed_codegen.py` 与它的 mixin：`typed_expr/typed_match/typed_call/pyobj_runtime`）、动态运行时发射器、符号执行与 `silu prove`、IR 解释器 |
| `selfhost/` | 用 Silu 写的编译器自身：`silu_fe.si`（前端）、`typed_codegen_flat.si`（转换器孪生——**由 `tools/flatten_codegen.py` 生成，不手改**）、`ir2c.si`（C 后端）、`wasm_backend.si`、`wat2wasm.si`、`ir_interp.si`/`ir_vm.si`（int-only 的树解释器与字节码 VM） |
| `tools/` | 门禁、探针电池、构建（`selfhost_build.py`、`bootstrap.py`、`flatten_codegen.py`）、发布脚本。wheel 把它装成 `silu/_tools`，`selfhost/` 装成 `silu/_selfhost` |
| `reference/` | 第二实现（Rust 神谕）与报告；`CONVENTIONS.md`、`STATUS.md`、`log/` |
| `wasm/` | wasm 后端的门禁与网页 playground 的构建 |
| `benchmarks/` | 15 个基准 + parity 语料（含 jsonparse 双版本） |
| `docs/` | 语言、CLI、内存、互操作、发布拓扑等用户与设计文档 |
| `tests/` | 13,000+ 测试与自举门禁 |
| `siluc1`, `silu_fe`, `siluc` | 仓库根的自举平面二进制（`tools/selfhost_build.py` 的 `ensure_*` 按源码 mtime 重建） |
| `CLAUDE.md` | 已过时，仅指向本文件 |

## reference/：第二实现（差分 Oracle）

`reference/rust/` 下的独立 Rust 实现（前端 `src/main.rs` + 转换器
`src/bin/silu-conv.rs`）：差分 Oracle、表达力校准、隐式规约提取。**不是产品
编译器，不进自举链，不随发布出货。** 它的契约（钉住的版本、语料、它不做什么、
字母表缺口表）在 `reference/README.md`；缺口表由 `tests/test_rust_oracle_gaps.py`
的数据渲染，神谕学会某个构造时该行变红。当前的数字以 `tools/gates.sh` 的输出
为准。运行时前缀快照 `const_prefix.ll` 由 Python 发射器重生成
（`tools/regen_rust_prefix.py`），改 `pyobj_runtime.py` / `typed_*.py` 后必做。
**它的章程——冻结在 tag 上，还是继续逐笔同步——待用户裁决**（`reference/STATUS.md`）。

**关键文档（都在 reference/）**：

| 文档 | 内容 |
|---|---|
| `PROGRESS.md` | **状态锚点**：槽位/所有权/槽号等 38+ 项隐式规约（全部 diff 实证），逐文件迭代记录 |
| `CALIBRATION.md` | R3 校准报告：规模对照（转换器 −34%）、参考实现浪费点与脆弱形状分诊 |
| `PROPOSALS.md` | 六条提案——**P6+P2+P5 已落地（1.17.0）；P1→1b-lite 已实施（1.18.0 strbuf，RFC docs/strbuf_rfc.md，Oracle 全同步 ll 19/19）；P3b/P4 维持缓议**（见文档头部"实施后进展"） |
| `DYNAMIC_SHAPES.md` | 动态层（pyobj/Json）形状蓝图 |
| `P1_STRING_RESEARCH.md` | P1 前置研究：窄窗实证（字段/跨函数 1000×）、470× strbuf 基准、自举源码普查（无窄窗外热循环） |
| `README.md` | Oracle 契约（钉住版本、语料、非目标）；**它不做什么**与**字母表缺口**（Silu 编得了而神谕拒的构造，按构造列、附实测文案；表由 `tests/test_rust_oracle_gaps.py` 的数据渲染，神谕学会某个构造时该行变红） |
| `CONVENTIONS.md` | **规约与已知坑**（C01–C80、P01–P18）：动转换器、运行时、后端之前要读的隐式规约，每条附差分实证与日期 |
| `STATUS.md` | **交接锚点**：当前状态、未关闭事项、待用户裁决（不超过 150 行） |
| `log/` | 旧的 `AGENTS.md` 与旧的 `STATUS.md` 原样归档：某一轮做了什么、当时的数字 |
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
$PY312 tools/acceptance.py                   # 真实 Python 接受率：标准库与本仓库的 .py 过四道门的
                                             #   漏斗、首个拒绝的排名、构造普查（约 15 秒）。与
                                             #   tools/acceptance_baseline.json 逐文件比：少过一门
                                             #   即红（退出 1）；多过一门 = 基线陈旧（--update）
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
6. **换客户端后的第一站**：`reference/STATUS.md`；动代码前按下表的索引读
   `reference/CONVENTIONS.md` 里对应的条目（全文带实证，本文件只有一句话版）。
7. **带覆盖率跑全量**：给每个 pytest 进程自己的数据文件（`COVERAGE_FILE` 各不
   相同），否则五条车道在各自结束时互相合并、吃掉对方的分片（2026-12-25 实测：
   IR 解释器、证明器、符号执行器全显示 0%）。覆盖率插桩会把 5,200 层 `elif` 的
   编译从 16 秒拖过 300 秒，`test_deep_nesting` 因此在插桩下红——它不是回归。

## 规约索引（全文在 `reference/CONVENTIONS.md`，按编号查）

**动哪里，读哪一组**（`AGENTS.md` 里的索引是同一张表）：

| 要动的地方 | 先读 |
|---|---|
| 前端、解析期的拒绝表、import、嵌套函数提升 | C01 C21 C36 C37 C47 C48 C51 C52 C53 |
| 转换器里按名字查的表、未绑定检查、晚绑定 | C02 C19 C20 C22 C23 C77 |
| 新增发射臂、内建、装箱/解箱、解包 | C04 C08 C28 C43 C45 C55 C58 C75 |
| IR 注解、拒绝文案、未知节点 | C50 C56 C57 C59–C64 |
| 别名/副本/所有权分析、rawstr 所有权 | C10 C16 C18 C25 C32 C42 C68–C72 C76 C78–C80 |
| 运行时函数、发射形状、槽位记账、固定名符号 | C06 C09 C11–C15 C17 C24 C26 C27 C29 C30 C39–C41 C44 C46 |
| 自举构建、依赖表、转换器的模块扫描 | C03 C07 |
| ir2c（C 后端） | C05 C34 C35 C65–C67 |
| wasm 后端、int-only 平面 | C54 C73 C74 |
| 加编译期拒绝或扩大接受面、测试与门禁 | C31 C33 C38 C49 |
| Rust 神谕 | C22 C23 C68 C70 C76 C78，已知坑 P03 P04 P11 |
| 测试怎么写、怎么跑 | 已知坑全部，尤其 P02 P07 P12 P13 P14 |

**最常踩的十三条**（一句话版；做法与实证见对应条目）：

- **C01** 新的拒绝进哪张表：哪个平面都跑不了 → 解释器的表；解释器跑得对、
  没有编译器翻译得了 → 前端的表（三个前端同形）。
- **C19 / C20** 按名字查的模块表不能替函数自己的局部量作答——先问"这个名字在
  本函数里有没有自己的槽"。
- **C02**（末段）写进转换器的代码要在自举子集里能跑：没有默认参数、没有嵌套
  def、方法调用的实参按位置传、没有 `try`/`with`；改完先重生成孪生再下结论。
- **C03** "每个作用域都做一遍"的整模块扫描先量一量（2000×2000 的模块曾编译 105 秒）。
- **C07** 自举二进制新不新鲜由 `tools/selfhost_build.py` 的 `ensure_*` 判，别按
  mtime 自己判。
- **C31** 接受面扩大与拒绝一样，落地前跑全量逐文件 pytest。
- **C46** 运行时函数先判空再读 tag；空指针读是未定义行为，"在 siluc 下没问题"
  不是证据——运行期 None 的形状要在普通链接（`pybuild`）上测。
- **C43** 拼进 panic 文案的字符串是 printf 格式：内容含 `%` 要加倍；`print` 的
  `sep=`/`end=` 字面量同理。
- **C26** 列表下标只走两个共享入口（`_index_in_range` / `_inline_list_slot`）。
- **C50** 转换器的拒绝带行号。
- **C05** ir2c 没有降级：每个操作数求值一次、从左到右；翻译不了的构造响亮拒绝，
  不输出近似字节。
- **P07** 手写测试期望值先用真 CPython 跑一遍再写。
- **P15** `clang -fsanitize=address x.ll` 不检查任何东西——真 ASan 经 `tools/asan_run.py`。

**当前状态**：`reference/STATUS.md`。本文件不重复它。
