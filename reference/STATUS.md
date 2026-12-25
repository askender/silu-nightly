# 会话状态与 TODO（2026-12-26，交接锚点）

> **换客户端/新会话的第一站。** 这里只有当前状态、未关闭事项、待用户裁决三样，
> 并且不超过 150 行。规约与教训按编号在 `reference/CONVENTIONS.md`；某一轮做了
> 什么在 `reference/log/`。
>
> **维护规矩**：会话结束时只更新下面的表；过程记录写进 `reference/log/<年-月>.md`，
> 不追加到这里（旧文件 5,914 行，全文归档在 `reference/log/status-2026-12-25.md`；
> 旧文献引用的 `STATUS §四`、`§3.N`、§四顶部的数字都在那里）。

## 一、当前状态（2026-12-26 核对）

- **门禁**（`tools/gates.sh --no-pytest`，在 `d72f6c1` 上）：ruff 绿；IR 37/37 ×2；
  `.ll` 36/36 ×2；前缀快照 `const_prefix.ll` 577,604 B；探针电池 479 探针 × 6 平面
  = 2,874 格，0 findings；parity 123 个可比 / 91 一致 / 32 分歧，panicmsg 75 / 68 / 7，
  都在基线内。wasm 层上一次全绿是 2026-12-24 在 `55afc54` 上。
- **测试**：13,224 个用例、159 个文件。全量逐文件最近一次完整运行在 `492f1a9` 上：
  159 个文件 0 红。2026-12-25 夜带覆盖率又跑了一次：唯一的红是
  `test_deep_nesting[elifs-pybuild]`，由插桩拖慢造成（不带覆盖率 16 秒通过）；
  `test_wave5_none_literal` 车道里红、单跑绿（相撞，不计）。**各模块的覆盖率还没有
  可信数字**——五条车道互吃分片，要按 `AGENTS.md`"环境关键"第 7 条重跑。
- **发布**：v1.27.0（2026-12-18）已公开，tag 指向 `93b3e23`。
- **真实 Python 接受率**（`tools/acceptance.py`，2026-12-26，CPython 3.12.11）：
  标准库 540 个文件过四道门（解释器表 / 编译器表 / IR / `.ll`）的是 86 / 25 / 23 / 14；
  本仓库自己的 226 个 Python 文件是 36 / 4 / 3 / 2。首个拦路虎：默认参数值（标准库
  72% 的文件含它，一半的文件被它第一个拦下）、`try/except`（52%）、类继承（65%）；
  过了解析期之后最大的门是 `import`（没有 `.si` 的模块）。**决定下一步给语言加什么
  之前先看这张表**（`--top 40`）。
- **正在做**：下面这一个系列。

## 二、进行中：2026-12-26 的整理系列

按顺序，每项测过即提交推送（`nightly main`）。

| # | 项 | 状态 |
|---|---|---|
| 1 | README 与实际行为对齐；`silu check --build`；失效链接 | 完成 `f984c1c` |
| 2 | wheel 只装一个顶层名 `silu`，从安装布局自举有测试 | 完成 `d72f6c1` |
| 3 | AGENTS.md 回到 300 行内，规约移入 `CONVENTIONS.md`，本文件只留当前状态 | 完成 `e266e1f` |
| 4 | 真实 Python 接受率工具与基线（`tools/acceptance.py`） | 完成 `8abf4ff` |
| 5 | 神谕章程的一页决策记录（不改代码） | 完成 `reference/ORACLE_CHARTER.md` |
| 6 | 别名/副本分析移到 `silu/typed_alias.py`，`.ll` 逐字节不变 | 待做 |
| 7 | 重跑基准报告；本地性能冒烟脚本与基线 | 待做 |
| 8 | 固定 `/tmp` 改临时目录；CI 慢层名单单一来源 | 待做 |
| 9 | CI `permissions`/`concurrency`、下载校验、action 固定版本；压平方言检查前移；文档更新 | 待做 |

## 三、未关闭的工程项（不需要裁决）

| 项 | 在哪 | 说明 |
|---|---|---|
| 转换器的结构 | `silu/typed_codegen.py` | 一个类 27,404 行、502 个方法，分析与发射共用 211 个可变属性；第 6 项是第一刀，之后的刀：把别名分析的输入输出变成显式数据、再抽种类推断，让 ir2c/wasm 读带标注的 IR 而不是各自重推 |
| ir2c 的能力缺口 | `selfhost/ir2c.si` | 编不了自己的源码（响亮拒绝）；dict 解包、typed dict 传无注解形参、`-> tuple` 返回值仍拒绝 |
| wasm 后端 | `selfhost/wasm_backend.si` | 能力组 11 未做（dict 相等、str/list/dict 方法族、推导式、f-string、切片）；局部量同时持有 float 与另一类型响亮拒绝；条件表达式与两参 `min`/`max` 实例化时 trap；运行期 TypeError 的文案是 `RuntimeError: unreachable`，不是 CPython 的 |
| 神谕的缺口 | `reference/README.md` | 字母表缺口表（测试渲染）；定值检查只拒绝不镜像；缺 `chained_compare`、method base type（响亮 bail） |
| 文案与行号 | 多处 | `.ll` 平面 `list.index` 未命中的固定串；转换器整模块预检的拒绝不带行号 |
| 测试基建 | `tests/` | 三个靠时钟的测试；`test_symbolic_executor_extra.py` 没有测试函数；进程内 MCJIT 的测试会杀掉 pytest（CONVENTIONS P13）；没有 marker、没有 xdist |
| 性能 | `docs/benchmarks.md` | 基准头条停在 v1.9.0（2026-10-25），此后转换器翻倍；没有任何性能门禁（第 7 项） |
| C 前端 | 仓库根的 `ir_generator_for_c.py` 等 | 研究代码，没有测试，README 已标明 |
| playground 部署 | `tools/deploy_playground.py` | 会让已提交的 `wasm/web/BUILD_INFO.txt` 变脏（发布流程，用户自己跑）；`docs/wasm_todo.md` 的快照停在 2026-11-14 |
| 解释器与符号执行器 | `silu/interpreter.py`、`silu/symbolic_executor.py` | AST 解释器跑转换器的深嵌套会递归超限；符号执行器的比较链求值等宽松项 |

## 四、待用户裁决

| 事项 | 现状 | 备注 |
|---|---|---|
| Rust 神谕的章程 | README 写"无跟踪义务"，实际逐笔同步：12 月 223 个提交里 60 个改了它 | 三个方案与代价在 `reference/ORACLE_CHARTER.md`；建议冻结在 tag 上、先试一个周期；裁定之前硬约束第 4 条不变 |
| 历史目录 | `aokc/`（1,035 个受控文件）、`aok/`、`zcode_check/` 与仓库根的实验文件 | 保留不动；归档到别的仓库与否由用户定 |
| XProtect 的开发者工具设置 | 每个新编出的可执行文件首跑 0.4–0.8 秒，全量测试因此有时间下限 | 系统设置 → 隐私与安全性 → 开发者工具；用户自己改 |
| 公开仓缺 release | v1.19.0、v1.20.0、v1.24.0、v1.25.0、v1.25.1 有 tag、发布流程绿，没有公开 release | `tools/promote_release.sh` |
| 嵌套 lambda 的深度边界 | 第 501 层到约 3,000 层 CPython 接受，自举编译器响亮拒绝 | CONVENTIONS C48 |
| FFI 白名单 | `from c import …` 没有白名单 | 设计裁决 |
| `main()` 入口约定 | 显式 `main()` 跑两遍、返回值即退出码；写在 `docs/python_differences.md` §5 | 是否改约定由用户定 |
| Unicode 表 | `upper`/`lower`/`isalpha` 等只对 ASCII 准确 | 大小写表与字符类别表 |
| 严格静态模式 | 评估为值得做（opt-in 的显式类型子集，复用现有前端与转换器，先做验证 pass）；未立项 | 旧 STATUS §四"严格静态模式评估" |
| 其余 | set 打印/迭代序；PROPOSALS 的 P3b/P4 缓议、P7 待机；RATTLE B7（`--notes`）缓议 | `reference/PROPOSALS.md`、`reference/P7_RUST_STANDALONE.md`、`reference/RATTLE_PLAN.md` |

## 五、产品定位与依赖边界

**产品定位**：Silu 是采用 Python 风格语法的自举编译型语言，明确只实现文档化子集；
目标是用可预测的静态表示获得原生编译和较低部署负担，不承诺完整 CPython 兼容。
解析成功、参考解释器可执行、某一编译后端支持是三种不同结论。用户侧差异与支持
边界以 `docs/python_differences.md` 为主。

**依赖边界**：发布版 `siluc` 编译程序时无需 Python，但需要系统 `clang`；从源码
bootstrap / 开发构建仍需要 Python 与 clang。当前发行覆盖 macOS/Linux 四种架构，
不等同 Windows、裸机或任意嵌入式平台支持。"零 Python"不等于"零外部工具依赖"。

## 六、入口

- 命令、环境、硬约束、规约索引：`AGENTS.md`（不超过 300 行）。
- 规约与已知坑全文：`reference/CONVENTIONS.md`（C01–C80、P01–P18）；实证详表
  `reference/PROGRESS.md`。
- 历史记录：`reference/log/`。
- 打磨循环的手册：`reference/POLISH_LOOP.md`；对照 rattle 的计划：`reference/RATTLE_PLAN.md`。
- CI 结论以 `gh run list -R askender/silu-nightly --limit 3` 为准（push 只跑 fast 层；
  慢层在本地 `tools/gates.sh`、每周的 schedule 与 tag 的 `release.yml` 里）。
