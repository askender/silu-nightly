# 对照 rattle 的借鉴计划

来源是 `reference/STATUS.md` 第 7 条（一轮测试强度、二轮功能与代码
架构）。分析与证据在那一条，这里只有**做什么、落在哪、怎么算完成**，以及
进度记录。第一入口仍是 `STATUS.md` 与 `AGENTS.md`。

## 0. 范围与纪律

**A 组（本计划现在做的）**不改语言契约、不改任何报错文案、不动三个前端
的解析器：只是加测试、给工具加对照、改一个链接文件名、补文档。

**B 组**改的是文案 / CLI 契约、编译期的接受面，或要新增特性。
**2026-12-23 用户裁决：按建议推进**——顺序 B9 → B10 → B8 → B1 → B2 →
B3 → B4 → B5 → B6；B7 按建议缓议、不动。

每一项的规矩（来自 `AGENTS.md`，此处只重申与本计划有关的几条）：

- 每完成一项：先测试验证，再提交、推送到 `nightly` 的 `main`。
- 新测试放 `tests/`；凡是会执行 Rust 神谕的新测试文件，同步加进
  `tools/rust_coverage.sh` 的 `ORACLE_TESTS`（否则覆盖率负载悄悄缺一块）。
- 新测试用**运行时的 CPython** 当参照，不写死随 Python 版本或平台变化的
  数值（递归深度、嵌套上限在不同机器上不同）。
- 已知缺陷用 strict xfail 钉住（先例：`tests/test_asan_open_reports.py`）：
  修好即红，红的同时删钉。不把缺陷写成"必须失败"的普通断言。
- 动了 `tools/selfhost_build.py`：跑两个差分平面（ir、ll）与
  `tests/test_build_lock.py`。
- 动了 `tools/rust_coverage.sh`：端到端重跑一遍，并证明它的对照在该红的
  时候会红。

## 1. A 组：现在做

### A1 深嵌套门禁 — `tests/test_deep_nesting.py`

rattle 的 `tests/deep` 要求每一步在 2 万层深的源码上跑完。Silu 现状
（`STATUS.md` 第 7 条 ⑦，数字 = 仍然答对的最大深度或项数，macOS /
CPython 3.12 实测）：

| 形状 | CPython | 解释器 | Python 平面编译 | 自举编译 | Rust 神谕前端 |
|---|---|---|---|---|---|
| 括号嵌套 | 200 | 200 | 200 | ≥3,000 | 2,000，3,000 崩 |
| 嵌套 `if` | 98 | 98 | 98 | ≥5,000 | 4,000，5,000 崩 |
| 嵌套调用 | 200 | 200 | 195 | ≥3,000 | 2,000，3,000 崩 |
| `a + a + …` | 9,997 | 492 | 487 | ≥20,000 | 8,000，12,000 崩 |
| str 拼接链 | 9,997 | 492 | 488 | ≥2,000 | — |
| 一元负号链 | 5,959 | 493 | 488 | ≥20,000 | 8,000，12,000 崩 |

门禁分四层：

1. **回归下限**（普通断言）：每个形状在留有余量的深度上，各平面都答
   CPython 的答案或生成器算出的答案。
2. **解析上限与 CPython 同步**（普通断言）：在括号嵌套、嵌套 `if` 两个
   形状上，先在本机二分出 CPython 的上限，再要求解释器与 Python 平面
   编译器在"上限处接受、多一层拒绝"上与它一致。
3. **不许崩溃**：任何平面在门禁跑到的深度上都不能以信号退出。
4. **已知缺陷的钉**（strict xfail）：参考平面跑不了 CPython 能跑的 1000 项
   链（解释器、Python 平面编译器 × `+` 链、str 拼接链、一元负号链，共六
   钉）。B6 落地时删钉。神谕前端的崩溃**不钉**：钉它等于每次跑测试都让
   神谕 abort 一次，macOS 会为每次 abort 写一份崩溃报告。只断言它的下限
   （1,000 层必须答对），崩溃记在 B1。

不在门禁里、只记在 STATUS 的：自举前端峰值内存约为源码的 37 倍（要 800 MB
的源码才出问题，不适合进测试）；str 拼接链的超线性耗时（时间断言会抖）。

### A2 撞名扫描门禁 — `tests/test_name_collisions.py`

rattle 的 `compiler/driver/tests/collisions`：改名要么因撞名被拒，要么与
原名同答。撞名是 Silu 反复出现的缺陷类（提升名相撞、`import collision`、
模块级同名 def）。把 12-20 的手工扫描做成测试：

- 一个带嵌套函数、类、循环的小程序，把其中的用户函数依次改成一组危险
  名字（自举前端的关键字 `case` / `match`、提升名形式 `outer__helper`、
  运行时保留名 `__silu_line` / `silu_panic`、内建名、`main`、已有的类名…）。
- 另一组直接遮蔽内建的小程序（`def len` / `def range` / `def print`…）。
- 断言：没有平面以信号退出；接受就必须给出 CPython 的答案；三个前端
  对"接受 / 拒绝"一致，唯一的例外是 typed 转换器按设计拒绝的保留名
  （断言它拒绝时的文案）。

### A3 覆盖率工具的对照 — `tools/rust_coverage.sh --cases`

rattle 的每个门禁工具先跑 `--cases`，用替身证明它在该红的时候会红。
`tools/rust_coverage.sh` 连续三次把 60–79% 当结果报出来（`xargs` 拆掉了
合并），就是因为没有任何东西能说"这份 profile 是残缺的"。

- 合并之后加一步对照：一张很短的"必须被执行"的函数表（取自本轮测过、
  只有某些测试才到达的函数），任何一个是 0 就红，报"profile 残缺或负载
  变了"。
- `--cases`：拿只含末尾几个分片的残缺 profile 跑同一套对照，必须报红；
  拿完整 profile 必须通过。两种都断言。
- `tools/si_coverage.py` 自带"插桩版 == 未插桩版"的对拍（4,122 次），又有
  单测，不另加。

### A4 可复现构建 — `tools/selfhost_build.py` + `tests/test_build_reproducible.py`

rattle 的自举要求末两级可执行文件逐字节相同。Silu 两次构建差 51 个字节
（LC_UUID 16 + 代码签名 35），全部来自 `_build` 的 `siluc1.tmp<pid>` 链接
名；用固定名字链接两次，sha256 相同（`STATUS.md` 第 7 条 ⑰）。

- 新增 `selfhost_build._land(out, make)`：链接输出**保留最终的文件名**，放在
  旁边的暂存目录 `<名字>.tmp/` 里，再 `os.replace` 换入。`_build` 与 `siluc`
  驱动的构建都走它；`_build` 自己持 `build_lock`（暂存目录名字固定，同一
  目标的两次构建不能重叠）。签名标识符于是是干净的 `siluc1`，不是
  `siluc1.tmp<pid>`。
- `.gitignore` 补上四个暂存目录。
- 测试 `tests/test_build_reproducible.py`：前端与驱动各构建两次，sha256
  相同；构建失败时目标文件原封不动。不把"仓库根现有的二进制 == 新构建"
  写成测试——按 mtime 判新旧的树上，旧命名下构建的二进制要等一次重建才
  换成新字节，写成测试会让长期存活的检出无端变红（本树已重建并手工核
  对：根 `siluc1` 与另建的一份同为 `ab30a51e…`，输出的 `.ll` 与改动前相同）。
- 不新加"两级构建逐字节相同"的重测试：现有的不动点门禁已经比到 Silu
  自己的最底层（`.ll`），再往下是 clang。

### A5 神谕的"缺口清单" — `reference/README.md` + `tests/test_rust_oracle_gaps.py`

rattle 的第二实现有一节"它不检查什么"与一节"已知译错"，并在 README 里
说"它不定义语言"。Silu 的神谕只有 Contract 与 Non-goals 两节，缺口散在
`AGENTS.md` 与 `STATUS.md` 的日期条目里。

- `reference/README.md` 加两节：**它不做什么**（不是产品编译器、不进
  自举链、不跟随语言演进——把散在各处的非目标收在一处）与**字母表缺口**
  （按构造列，每行给出实测的 bail 文案）。
- 缺口表是数据：`tests/test_rust_oracle_gaps.py` 逐行把程序送进神谕，
  要求**响亮 bail**（非零退出 + 有文案），绝不接受、不崩溃。神谕哪天支持
  了某个构造，这一行变红，就把它从表里删掉——文档不会悄悄过期。

## 2. B 组：已裁决（2026-12-23，按建议推进）

| 编号 | 内容 | 改的是什么 | 我的建议 |
|---|---|---|---|
| B1 | 两个手写前端（`silu_fe.si`、Rust `main.rs`）加嵌套深度上限，在 CPython 的上限处按 CPython 文案拒绝 | 编译期接受面缩小；自举与 Rust 前端不再接受 Python 平面拒绝的程序 | 做。三个前端对"接受 / 拒绝"一致是现有约定 |
| B2 | `silu check` 对坏文件返回非零 | CLI 退出码 | 做。现在的 0 让脚本把它当通过 |
| B3 | 自举驱动与转换器的拒绝带行号；被调进程死于信号时驱动报出信号 | 报错文案 | 做。`siluc1 failed on the input: ` 后面是空的 |
| B4 | `tools/gates.sh` 末行写明本次跑了的范围；设了 `SILU_*` 开关时声明或拒绝 | 门禁输出 | 做。只动工具，不动语言 |
| B5 | 递归深度、嵌套上限写进 `docs/python_differences.md` | 用户文档 | 做。先写现状，B1 / B6 落地后再改 |
| B6 | Python 平面提高递归上限，让参考平面能跑 CPython 能跑的链 | 参考平面的接受面扩大 | 做。A1 的六枚 xfail 钉就是它的验收 |
| B7 | `--notes`：装箱回退、放弃优化逐个点名 | 新特性 | 缓议。先看有没有真实需求 |
| B8 | 用户 `def fmt`：现在被编译但从不调用（`docs/python_differences.md` 里的已知边界），改为编译期响亮拒绝，或让用户的名字生效 | 接受面缩小，或改 f-string 的降级目标 | 建议改为响亮拒绝。按 `silu/typed_call.py` 的注释，转换器自己的源码里既有名为 `fmt` 的局部量又有 f-string，让用户的名字生效要动降级 |
| B9 | 嵌套函数遮蔽外层函数的形参：按名字调用到的是嵌套函数，把名字当值读却读到形参——`return x(x)` 打印 2，CPython 抛 `TypeError`。两个编译平面同错，解释器对 | 三处提升 pass（`silu/nested_hoist.py`、`silu_fe.si`、Rust `main.rs`）同形新增拒绝，或改正读的解析 | 做，先于其余各条：这是静默错答案。建议响亮拒绝"嵌套函数遮蔽了外层函数的变量"；新增编译期拒绝，落地前跑全量逐文件，并先查仓库自己的 `.si` 源码有没有这个形状 |

B8、B9 是 A2 的撞名扫描在 12-22 抓到的，`tests/test_name_collisions.py` 里各有一枚 strict xfail 钉。

B10 是 A5 的探针顺带量到的（2026-12-22 复核，未钉测试）：

| 编号 | 内容 | 改的是什么 | 我的建议 |
|---|---|---|---|
| B10 | `import nosuchmod` 而目录里没有 `nosuchmod.si`：当作"内建/外部模块"原样留下，各平面都不报错（解释器、Python 平面、自举编译器照常跑完并打印后面的输出；CPython 是 `ModuleNotFoundError`）。用到这个名字时才失败，文案是 `NameError: name 'nosuchmod' is not defined` / `call to unknown function 'f'`——说的是名字，不是模块。`docs/python_differences.md` 把 `import` 记作"接受（模块功能可用性未承诺）"，解释器的 `visit_Import` 注释写着"没有 .si 文件的 import 在每个平面上都是惰性的"，所以这是既定边界 | 编译期接受面缩小（现在只认 `c` 这一个外部模块的话，其余都能在 import 处按 CPython 文案拒绝） | 做，排在 B9 之后、B8 之前。是静默跑偏而非静默错答案：程序少了模块还继续跑。先查仓库自己的 `.si` 源码与示例 import 了哪些没有 `.si` 的名字（`c` 之外还有没有），再定"已知外部模块"的清单 |

## 3. 进度

每完成一项在这里记一行：日期、提交、验证了什么。

**B 组的验证规矩**（裁决时定下）：每一项先过自己的定向测试并本地提交；
编译期接受面有变化的各项（B9、B10、B8、B1、B6）都落在同一棵树上之后
**跑一次全量逐文件 pytest**，绿了才一起推送——逐个提交各跑一遍是
每项两小时，而规则要防的是红提交落到 `main` 上。

- 2026-12-22 计划建立（分析见 `STATUS.md` 第 7 条）。
- 2026-12-22 **A1 完成**：`tests/test_deep_nesting.py`，18 passed / 6 xfailed，
  27 秒。六种形状的回归下限（答案取自运行时的 CPython）；括号与嵌套 `if`
  两个形状上解释器、Python 平面编译器与 CPython 的上限逐层同步（上限按本机
  二分）；自举编译器在 CPython 自己的极限之外照常答对；神谕前端 1,000 层
  必须答对——插桩版神谕的崩溃阈值实测与普通版相同（括号 2,000 过、3,000
  崩），所以覆盖率负载下也成立；六枚 B6 的钉已确认钉在 `maximum recursion
  depth exceeded` 上。测试文件已加进 `tools/rust_coverage.sh` 的负载清单。
- 2026-12-22 **A2 完成**：`tests/test_name_collisions.py`，59 passed / 6
  xfailed，67 秒；两个门禁共用的"一段源码过各平面"帮手在 `tests/planes.py`
  （深嵌套门禁已改用它）。32 个危险名字归成三类——用户的名字（每个平面
  答案同 CPython）、生成代码自己的符号（转换器按名拒绝，三个前端接受）、
  入口点（各 Silu 平面都拒）；嵌套函数与提升名的四种撞名在两个编译平面与
  两个手写前端上同文案拒绝，解释器照 CPython 把程序跑完；7 个遮蔽内建的
  程序各平面同 CPython。扫描抓到两个静默错答案（B8、B9），已钉为 strict
  xfail 并确认钉在原因上。测试文件已加进 `tools/rust_coverage.sh` 的负载
  清单。
- 2026-12-22 **A4 完成**：`tools/selfhost_build.py` 的 `_land`；
  `tests/test_build_reproducible.py` 3 项通过。四个根目录二进制经新路径
  重建（83 秒），标识符为 `silu_fe` / `silu_conv` / `siluc1` / `siluc`；
  根 `siluc1` 与另建的一份逐字节相同，输出与改动前相同。验证：
  `test_build_reproducible` / `test_build_lock` / `test_bootstrap_cache` /
  `test_runtime_cache` / lint 共 11 项通过；四个差分平面 37/37、37/37、
  36/36、36/36。
- 2026-12-22 **A3 完成**：`tools/cov_control.py`——"必须被执行"的函数表
  23 项，每项注明负载的哪一部分到达它；`check` 查一份 profile，`both` 是
  测量的收尾（完整 profile 必须过，只含末尾 6 个分片的残缺 profile 必须
  红）。`tools/rust_coverage.sh` 收尾调用 `both`，清单里的测试写出 0 份
  profile 即红，退出码包含对照的结果；`--cases` 只跑对照。
  `tests/test_rust_coverage_tool.py` 18 项，全部用替身（llvm-cov、`$PY`、
  llvm-profdata）：完整过、残缺红、读不了红、同名的另一个文件里的函数不
  算执行、没牙的对照报红；shell 函数确实把两份 profile 都交给对照、退出码
  是对照的；表的自检（每个函数在源码里恰是一个 `fn`、同源的其它 `fn`
  改写后不会命中同一模式、清单里的文件都在）。**23 条逐条变异全部验红**
  （对照恒过、count 0 当执行、漏看路径、去掉 `|| bad=1`、`both` 换成
  `check`、`--cases` 无测量时返回 0……）。在上一份测量上 `--cases`：完整
  23/23 通过，残缺 14/23 未执行而红，rc=0。
- 2026-12-22 **A5 完成**：先量后写——约 440 个探针各过 Python 平面、
  自举编译器（`siluc1`）、神谕前端、神谕转换器。结论：神谕前端拒绝的
  17 种构造，Silu 自己的两个前端也都拒，说的是同一句话（只是前缀格式
  不同）——是语言规则，不是神谕缺口；
  **真缺口全在转换器**。`reference/README.md` 加两节："它不做什么"（实现
  的是语料的形状；运行时原样内嵌所以查不出运行时的错；自己不执行；文案
  自成一套；深嵌套栈溢出的实测阈值；已知的 `print(s[i])` 分歧）与"字母表
  缺口"（**49 行**：语句 / 表达式 / 方法 / 记录类四组，每行附神谕的文案；
  另附探针量出的"收什么"与"不算神谕缺口的两类"）。表是数据：
  `tests/test_rust_oracle_gaps.py` 每行一个程序，要求 `siluc1` 编译通过、
  神谕前端接受、神谕转换器以该行文案拒绝；README 的表由测试数据渲染并
  逐行比对（多一行、少一行、改一个词都红）。51 项通过，10 秒。验证有牙：
  神谕学会某行 → 红；文案变了 → 红；Silu 不再编译某行 → 红；表与 README
  不一致 → 红。测量中纠正了自己的四处想当然：`range` 只收一个实参（两个
  也拒）、函数内的 typed list 局部量读元素即拒、`enumerate` 其实支持、
  不带注解的记录类形参读字段即拒。`tests/planes.py` 加了 `rustconv` 与
  `siluc1` 两个平面。测试文件已加进 `tools/rust_coverage.sh` 的负载清单。
- 2026-12-22 **A 组收尾**：`tools/rust_coverage.sh` 端到端重跑一遍
  （含三个新测试文件）：两个差分平面 37/37、36/36，26 个测试文件全 rc=0，
  电池 rust 平面 477 格 0 发现，6,757 份 profile / 29 个分片，红测试文件 0；
  对照：完整 profile 23/23 执行、残缺 profile 14/23 未执行而红，rc=0；神谕
  行覆盖率 88.17%（上次 88.15%）；退出时神谕还原为普通构建（校验和相同）。
  A5 补钉：那 17 条"Silu 自己的语言规则"逐条钉进 `tests/test_rust_oracle_gaps.py`
  （`SILU_RULES`：自举前端与神谕前端都拒、去掉前缀后同一句话），README 里
  原先指向 `test_frontend_agreement.py` 的那句改实（它只覆盖其中一部分）。
  `tools/gates.sh --no-pytest` 全绿（四平面、前缀快照、电池 2,862 格
  0 发现、HEAD 的 CI）。缺口测试 68 项通过。
- 2026-12-23 **B9 完成**（三处提升 pass 同改）：①嵌套函数与声明它的函数的
  参数或变量同名 → 拒绝（`nested function 'x' shares its name with a
  parameter or a variable of the function that declares it`）；②名字是不是
  指嵌套函数由最近的一层决定——中间一层函数绑定了它，更里层就用那个局部量
  或报捕获（此前被静默改写成调用更外层的嵌套函数，连捕获检查都被绕过）；
  ③推导式目标同样遮蔽。调查时发现缺陷不止 B9 那一种打扮，共三种（同名
  参数、中间函数的绑定、推导式目标）。另一种修法——把嵌套 def 改写成对
  局部量的赋值（Python 的真实语义）——会让每个带嵌套函数的程序 IR 都变，
  神谕拒收 funcref 局部量、整个语料要重钉，所以选拒绝。先扫仓库自己的
  102 个 `.si` 源：新拒绝 0 个、输出变化 0 个。验证：`test_nested_hoist`
  28 项（改 2、增 3 组）、`test_name_collisions` 61 passed / 2 xfailed（B9
  的两枚钉转正）、`test_frontend_agreement` +3；`gates.sh --no-pytest` 全绿；
  不动点与语料测试 195 项通过。**接受面缩小**（原先答对的 `def b(): …;
  b = 5; return b` 也拒了——提升 pass 分不清调用的是函数还是读的局部量），
  已写进 `docs/python_differences.md`；全量逐文件 pytest 等 B 组各面变化项
  都落地后一起跑。
- 2026-12-23 **B10 完成**：没有 `.si` 的 import 在 import 处拒绝。三个前端
  同文案、点名模块、带行号（`import of 'nosuchmod': there is no
  nosuchmod.si next to the importing file, and Silu has no module of that
  name (CPython: ModuleNotFoundError: No module named 'nosuchmod')`）；
  带点的名字、相对导入另有文案；裸 `import c` 附一句该用 `from c import
  ...`。已知的不用文件的 import 定为两个：`from c import ...`（C ABI）与
  `from __future__ import ...`（惰性，自举源码带着）。**解释器（参考平面）
  照 CPython**：执行到那一行才抛 `ModuleNotFoundError`，没执行到就不抛；
  函数体内没人调的 import，CPython 与解释器跑完，编译平面拒绝（它要把
  import 提升到模块级内联）。先扫仓库自己的 `.si`（入库的 100 个 +
  生成文件）：import 的只有真实存在的 `.si` 模块（`silu_fe`、
  `typed_codegen_flat`、`llvmlite`）、`from __future__` 与 `from c
  import`——新拒绝 0 个。过程中断过一次自举链：生成的
  `typed_codegen_flat.si` 顶部带着原 Python 源的 `import os` /
  `from typing import …`（扫描时把它排除在外），修在压平器（`--si` 模式
  去掉 import 节点）。顺带关掉的缺口：①`silu_fe.si` 顶上从没用过的
  `import json` 去掉；②`from __future__ import annotations as a` 三个
  前端一致拒绝（改名的 from-import 规则本来就该管它）；③解释器对
  `import a.b.c` 报第一个分量（同 CPython）；④两个手写前端里"半个 plain
  import 留在树里"的脚手架（`kept` / `partials` / 标记放回）随规则删掉；
  ⑤`tests/planes.py` 的 `silu_fe` 平面原先在仓库根运行（自举前端读
  stdin、按自己的 cwd 找 `.si`），现在在程序所在目录运行。验证：新
  `tests/test_missing_module.py` 22 项；连同 `test_frontend_malformed` /
  `test_import` / `test_rust_oracle_gaps` / `test_frontend_agreement` /
  `test_name_collisions` / `test_nested_hoist` / `test_deep_nesting` 共
  576 项通过（另 8 枚 xfail 是 B6、B8 的钉）；`gates.sh --no-pytest`
  全绿（四平面 37/37、37/37、36/36、36/36，电池 2,862 格 0 发现）；
  `wasm_gates.sh` 全绿。测试文件已加进 `tools/rust_coverage.sh` 的负载
  清单。**接受面缩小**，已写进 `docs/python_differences.md`；全量逐文件
  pytest 等 B 组各面变化项都落地后一起跑。
- 2026-12-23 **B8 完成**：名字 `fmt` 归编译器。先量后写——把"程序自己的
  `fmt`"逐个形状过各平面，静默错答案不止"模块级 `def fmt` 不被调用"一种：
  模块级 def、模块变量持有函数、`from a import fmt` 被调用（打印 7，CPython
  是 14）；形参、局部量、推导式目标、f-string 花括号里的调用、赋了 lambda
  的局部量、方法里的局部量、函数里的循环目标叫 `fmt` 而被调用（一律调到
  内建）；声明了同名嵌套函数的函数里有 f-string（28 应 21）、更里层函数里
  有 f-string（6 应 3）、嵌套函数自己体内有 f-string（死循环）。**规则按
  "会不会分叉"划，不按名字划**：f-string 与用户调用到 IR 层是同一个节点，
  只有解析器分得开；而转换器自己的 `_call_named` 就有六个局部 `fmt` 加
  f-string（从不调用），一刀切拒名字会断自举。三条：模块绑定且程序调用；
  函数调用而自己有同名参数、变量或推导式目标；声明同名嵌套函数的函数里
  有 f-string（任意深度）。三个前端同文案、带行号；解释器照 CPython 跑完
  全部形状。照旧合法并钉住 17 个形状（没人调用的绑定七种、没人调用的
  参数与局部量、叫 `fmt` 的方法、没有 f-string 的同名嵌套函数……），各
  平面同 CPython。第一版自举状态用"记录列表"，神谕转换器不收（`ll conv vs
  rustconv` 在 `silu_fe.si` 上 bail）——改成带类型的平铺 `list[int]`；
  中途还踩到神谕不收 `enumerate` 过模块级 typed list。验证：新
  `tests/test_reserved_fmt.py` 48 项；`test_name_collisions` 的 B8 钉转正
  （62 passed / 0 xfailed）；`test_frontend_agreement` +4（含被导入文件里
  的那条）；`test_rust_oracle_gaps` +1（README 的"Silu 自己的规则"17 →
  18）；`gates.sh --no-pytest` 全绿（四平面 37/37、37/37、36/36、36/36，
  电池 2,862 格 0 发现）；`wasm_gates.sh` 全绿。测试文件已加进
  `tools/rust_coverage.sh` 的负载清单。**接受面缩小**，已写进
  `docs/python_differences.md`；全量逐文件 pytest 等 B 组各面变化项都落地后
  一起跑。
- 2026-12-23 **B1 完成**：两个手写前端加嵌套上限。先量后写——CPython 3.12.11
  的上限：括号 200、缩进 99 是规则；一元 / 三元 / `not` / `elif` 约 5,966 层、
  嵌套 lambda 2,983 层是解析器栈溢出的 `MemoryError`（随机器变化）。两个手写
  前端此前来者不拒：自举前端 2,053 层 lambda 过、2,371 崩，42,170 个一元运算符
  过、56,234 崩（约 50,000 个解析器帧，8 MB 栈）；神谕前端（debug 构建）1,155
  层 lambda 过、1,333 崩。**规则**（两个前端同形）：括号在**消耗 token 时**
  数（`fe_token_taken`，`accept()` 也走 `nxt()`），同时打开超过 200 →
  `too many nested parentheses`；块超过 99 层 → `too many levels of indentation`
  （在块的首个语句处报，行号与 CPython 的缩进错误相同）；不带括号也不带缩进
  的嵌套（一元 `-`/`+`、`**`、`not`、三元、`elif` 链、lambda 体）按解析器帧计，
  超过 12,000 帧（溢出点的四分之一；lambda 体计 24 帧）→ `too deeply nested:
  ...`；Rust 前端的 `compile` 跑在 512 MB 栈的线程上。**验证**：上限处三个
  平面一致、文案与行号同 CPython（括号 / 方括号 / 调用 / 嵌套 `if` 四个形状
  按运行时的 CPython 二分）；12,000 层的四个形状与 500 层 lambda 上 `siluc`
  全链路照常答对（各 ≤5 s）；远超上限（括号与调用 10 万、缩进 2,000、一元
  100 万、三元与 `not` 20 万、`elif` 与 lambda 10 万）五个平面全部响亮拒绝、
  无一以信号退出（≤2.4 s）。**顺带修掉神谕前端的二次方遍历**（99308b6：
  `Val::List` 改 `Rc<Vec<Val>>`，克隆不再复制子树）——此前它在自己接受的深度
  上 12,000 层三元 27 s / 23 GB，10,000 条 `elif` 121 s / 20 GB 后被系统杀掉；
  现在 0.04 s / 17 MB、0.05 s / 25 MB。`tests/test_deep_nesting.py` 重写：
  38 passed / 6 xfailed（原 18 / 6），62 秒。`gates.sh --no-pytest --wasm` 全绿（ruff、ir 37/37 ×2、ll 36/36 ×2、前缀快照
  current、电池 477×6=2,862 格 0 发现、wasm 层全绿）。**接受面缩小**
  （手写前端不再接受 Python 平面拒绝的程序），已写进
  `docs/python_differences.md`；全量逐文件 pytest 等 B 组各面变化项都落地后
  一起跑。**留下的边界**：嵌套 lambda 第 501–2,983 层 CPython 接受、自举
  编译器响亮拒绝——自举前端每层 lambda 要 24 个帧，8 MB 的栈到不了 CPython
  的上限；Python 平面的 `elif` 链在约 250 条处先撞递归上限（B6）。
- 2026-12-23 **B2 完成**：`silu check` 对坏文件退出 1，好文件仍退出 0，两种情况都打印
  原因。此前每条路径都返回 None——语法错误、解释器拒绝、跑到一半失败、空文件、缺文件、
  编码错误、没有 `.si` 的 import，一律打印 `bad: …` 却退出 0，脚本把它当成通过。
  `tests/test_cli.py` +10（进程内九个形状 + 端到端一个；在旧代码上 9 红 1 绿）；README
  两个语言版本的命令表注明退出码。只动 CLI 的退出码，不动语言。
- 2026-12-23 **B3（上半）完成**：驱动在被调进程死于信号时报出信号。`run_capture` /
  `run_quiet` 原来是 `WIFEXITED(status) ? WEXITSTATUS(status) : 1`：编译器自己崩了
  （栈溢出、被 OOM 杀）与程序被拒同一个 `rc=1`，文案 `siluc1 failed on the input: `
  冒号后面是空的；clang 步骤被杀报 `clang step failed (rc=1)`。现在报
  `siluc1 was killed by signal 9 (Killed)`（它打印过东西时附输出的首行）、
  `clang step was killed by signal 9 (Killed): <参数>`；运行时前缀探测同。
  `tests/test_siluc_driver_memory.py` +2（用 SIGKILL 的替身编译器与替身 clang；
  旧驱动上两条都红），驱动相关四个测试文件 36 passed。顺手删了 `run_compile` 里
  一个未用的 `struct stat st`。
- 2026-12-23 **B3（下半）完成**：转换器的拒绝带行号。此前探针电池 477 个探针里被转换器
  拒绝的 111 条，`pybuild` 与 `siluc` 的文案都不带行号（`Error building p.si: method
  'zfill' is not supported on dynamic values`、`siluc1 failed on the input: TypeError:
  ...`），而三个前端的拒绝都带。现在 typed 转换器五个文件里的 241 条拒绝一律
  `raise X(_at(msg))`（typed_codegen 161、typed_call 58、typed_match 12、typed_expr 6、
  typed_helpers 4），行号由语句漏斗 `TypedCodegen._convert_statement_scoped` 维护（规则见
  AGENTS.md「转换器的拒绝带行号」），自举孪生由同一份源码生成。电池实测（行号表改成
  随语句结束弹回之后重测，数字相同）：103 条带正确的行号、两个平面逐字相同，0 条残留
  的错行；8 条在别的阶段被拒（前端 65 条带行号不计；嵌套提升 4 条、类形状的预检 4 条
  不带行号），也不编一个。语料 .ll 逐字节不变（ir 37/37 ×2、ll 36/36 ×2）。行号表随
  语句结束弹回（表长 = 当前深度）——初版按表长清零，先深后宽的程序每条语句都要扫
  一遍表长。新钉 `tests/test_refusal_lines.py` 14 项（13 个形状 + 接受的程序两个平面
  输出不变）。**代价**：逐字钉转换器拒绝文案的旧测试（各文件自带的 `_norm_refusal` /
  `_words` / `_refusal_text` 去掉平面的包装后与文案全等）有 817 项变红——去掉包装之后
  还要去掉行号：共用的 `tests.refusal_words`，各去包装函数都过它（文案仍由这些测试钉，
  行号由新文件钉）。自举孪生只有异常消息这一个通道（Silu 没有 try/except），`siluc`
  的拒绝要带行号，所以行号必须在消息里、两个平面同形——没有走"Python 平面进程内
  不带、CLI 再拼上"的路。Rust 神谕转换器的拒绝不带行号
  （`silu-conv: unsupported in R2 milestone: ...`；它不是产品编译器，不镜像）。
- 2026-12-23 **B4 完成**：`tools/gates.sh` 末行写明本次跑了的范围。此前 `--no-pytest`、
  没装 wasm 工具链、全量三种运行都以 `=== ALL GATES GREEN ===` 结束，范围只写在脚本
  的头注释里；环境里的 `SILU_*` 开关被静默采纳（`SILU_CHECKS=0` 让 Python 转换器发出
  另一份 .ll、`SILU_CODEGEN=dynamic` 换一个后端、`SILUC_DAEMON=1` 从守护进程的缓存
  作答），同一个结论打在它们选出的平面上。现在末行由 `tools/gates_verdict.sh` 拼出：
  每一层都跑过且 CI 绿才是 ALL GATES GREEN，否则是
  `=== GATES GREEN|FAILED - ran: …; not run: …; ci: … ===`（退出码不变）；八个会换掉
  被测平面的开关设了就在任何门禁之前拒绝（退出 2，`gates: NAME is set to 'v' - it
  changes what the gates measure; unset it first`）；`SILU_RUNTIME_CACHE=0` 只在末行
  声明。新钉 `tests/test_gates_script.py` 17 项：末行的六种形状、八个开关各停一次、
  坏的缓存开关值、替身解释器下真跑一遍看末行、失败步骤的 FAILED。旧脚本上：
  `--no-pytest` 答 ALL GATES GREEN、坏开关下门禁照跑（两条都红）。B3b 的门禁实跑已用
  新末行（`=== GATES GREEN - ran: …, probe battery; not run: wasm (…)、pytest
  (--no-pytest); ci: not pushed yet ===`）。只动工具，不动语言。
- 2026-12-23 **B5 完成（现状）**：`docs/python_differences.md` §6 的表加了"递归深度
  （运行期）"一行，表后加了"编译期的嵌套深度"一段。量到的现状：CPython 1,000 帧
  （3.12 实测 `f(998)` 可运行、`f(999)` 抛）；解释器约 139 层就报 `maximum recursion
  depth exceeded`（每个 Silu 调用约 7 个 Python 帧）；编译平面不检查——尾递归是循环，
  一千万层约 1 秒，非尾递归 8 MB 栈上 173,827 层可运行、175,585 层 SIGSEGV（每帧约
  48 字节）。编译期：参考平面的运算符链在 493（解释器）/487–489（`silu build`）项、
  `elif` 链在 329/245 支处先撞 Python 的递归上限。嵌套上限（括号 200、缩进 99、不带
  括号的嵌套）B1 已写。B6 落地后这两处再改。
- 2026-12-23 **B6 完成**：Python 平面拿得下 CPython 解析器的深度。此前 `silu interpret`
  与 `silu build` 是递归程序、跑在 Python 默认的递归上限（1,000 帧）下：约 490 项链
  （解释器 493、`silu build` 487–489）、245 支 `elif`（解释器 329）就报 `maximum
  recursion depth exceeded`。把上限调高还不够：IR 的 JSON 往返经过 C 递归——
  `json.dumps` 的 C 编码器与 `json.loads` 的 C 扫描器在 10,000 层处停下，
  `json_to_tuples` 的生成器表达式在 5,000 层处停下，都与 `sys.setrecursionlimit`
  无关；而 `elif` 链每支嵌两层 IR，CPython 接受的 5,963 支是 11,926 层。现在三件事：
  ① `cli.main` 在命令期间把递归上限提到 1,000,000（3.11 起 Python 帧在堆上，实测
  百万帧 272 MB / 0.27 秒；命令结束还原——只属于命令，进程内直接 import 的调用者
  不受影响）；② `json_to_tuples` 改迭代（22 MB 的转换器 IR 上 0.23 秒，原来 0.30），
  `parse_ir_from_json_string` / `ir_to_json` 在 C 编解码器停下之后换 Python 写的
  那一份；③ 两个解释器自己给 Silu 递归设上限：`SILU_RECURSION_LIMIT = 1000`
  （CPython 的默认值，模块自身算第 1 帧），AST 解释器在函数/lambda 调用进出（帧数
  按线程记），IR 解释器在 `_push_local_env`——上限调高之后没有它，失控的递归只剩
  内存来拦（IR 解释器还会把每层的报错文案套起来，二次方）。**实测**：参考平面在
  CPython 的每个上限处都答对（一元/三元/`not` 5,960 层、9,990 项链、5,960 支
  `elif`、99 层缩进、200 层括号；远超上限的八个形状照旧 1 秒内响亮拒绝）；两个
  解释器与 CPython 同在 `f(998)` 可运行、`f(999)` 报（函数、调用后做加法的函数、
  lambda、方法；作回调的函数解释器同）；方法那格 CPython 不是参照（记录类不带
  `__init__`），对齐函数那格的数。六枚 xfail 钉转正；新钉 `tests/test_deep_nesting.py`
  §6（六个形状 × 两个平面，CPython 自己编不了就跳过；`elif` 5,200 支那格 pybuild
  16 秒）、§7（四个递归形状对 CPython 二分、帧数按线程计），`tests/test_ir_utils.py`
  +2（12,000 层），`tests/test_ir_interpreter.py::TestRecursionLimit`，
  `tests/test_cli.py` +1（命令有递归余地且还原上限）。MODERATE 的链 300 → 600、
  `elif` 100 → 300。`tests/test_deep_nesting.py` + 另三个文件 195 passed（99 秒）；
  在一棵 HEAD+本项的临时工作树上 `gates.sh --no-pytest --wasm` 全绿（ruff、ir
  37/37 ×2、ll 36/36 ×2、前缀快照、电池 477×6=2,862 格 0 发现、wasm 层）。
  **留心**：测试里比较两棵上万层的树不要用 `==`（`list`/`tuple` 的比较递归经过 C，
  同样在约 10,000 层处 RecursionError），逐层走下去比。
- 2026-12-23 **B 组之后：神谕转换器对实参数不符的记录类构造响亮拒绝**。拿电池探针
  的变异体模糊测试神谕（`silu-fe` 与 `silu-conv`，四个种子约 2.6 万次运行）只找到
  这一族崩溃：两个字段的 `P(1)` 让 `silu-conv` 在构造臂按字段下标取实参——
  `index out of bounds`、退出码 101；`P(1, 2, 3)` 静默丢掉多余实参、退出 0，给一个
  两个 typed 平面都拒绝的程序出了 `.ll`；字段名声明两次（`x: int` 两遍）让字段数与
  实参数错开，同样 panic。typed 平面的文案是 `P() missing required argument: 'y'` /
  `P() takes at most 2 arguments but 3 given`。现在构造臂在默认构造那一路之后核对
  `args.len() == fields.len()`，不符就 `bail("class ctor P: 1 args for 2 fields")`
  （退出 3）。钉在 `tests/test_dynamic_semantics.py` 的 MUST_REJECT（三行）与
  RUST_MIRROR（三个平面都拒绝，神谕的文案）。另扫过实参数不对的 109 个
  内建/方法/用户函数形状与 88 个类型不符形状：神谕都是退出 0 或 3，没有别的 panic。
  **仍开着**：None 字面量作操作数的四个形状（`len(None)`、`int(None)`、`'a' * None`、
  `for x in None`）神谕静默接受（typed 平面 2026-12-09 起按 CPython 文案拒绝）。
- 2026-12-23 **`tools/pytest_per_file.sh` 支持车道**（`LANES=N`，默认 1，行为不变）：
  150 多个测试文件逐个起进程串行约 2 小时，它是"编译期接受面有变化的提交落地前必跑"
  的那一层——每修一轮红就再等一轮。`LANES=5` 五个文件同时跑，2026-12-23 的两轮全量是 51 与 59 分钟（都有别的测试同时在跑）：第一轮抓到一个真红（函数内拒绝的行号后缀加了两次，见后面的 B3 回归条目）；第二轮 155/156，唯一的红是这个工具自己的测试——第一版的相撞测试靠时序（四条车道同时起跑、替身撞锁），负载高时撞不上；工具现在在"单独重跑"阶段给子进程 `PF_ALONE=1`，替身按它决定，四种环境（含这个测试文件自己被单独重跑、继承了 `PF_ALONE=1` 的那种）各验一遍。两轮的车道相撞都是 0 个。车道共用 `/tmp` 与缓存，有的测试和工具写固定名字（`tools/wasm_gates.sh`、
  `tools/irvm/*.sh`…）会相撞，所以车道里红的文件最后**单独重跑一次**：仍红才算红
  （退出 1）；单独绿的列在 `red in a lane, green alone` 下、不计数——相撞或不稳定，
  别踩着它落地。新钉 `tests/test_pytest_per_file_script.py` 4 项（替身解释器：串行
  与 4 车道各指出同一个红文件并保留车道日志、处处相撞时全绿且列出、坏的车道数在
  任何文件之前拒绝）。**环境**：macOS 对每个新编出的可执行文件的首次运行做安全评估
  （当天实测一个刚编出的小程序首跑 0.4–0.8 秒、二跑 0.08 秒，`XprotectService`
  在跑；负载高的晚上见过 1–3 秒）——这是这一层的时间下限里躲不开的一部分；让它
  不收税是系统设置（隐私与安全性 → 开发者工具，把终端加进去），用户的决定。
- 2026-12-23 **B3 的回归：函数内拒绝的行号后缀加了两次（连同一个更老的两平面
  文案分歧）**。B 组的最终验证（全量逐文件 pytest）抓到的唯一一个红：
  `tests/test_wave7_alias_call.py` 把 Python 平面与神谕的拒绝逐字比，Python 平面说
  `in function 'h': … may be the same list (line 5) (line 5)`。根因：函数体转换外层
  的包装（`except NotImplementedError` → 重新抛出，加 `in function 'f':` 前导）在
  B3 之后把内层异常的文本又套了一次 `_at`——内层 raise 已经带行号。顺带看清一件
  更老的事：这个前导只有 Python 平面有——自举孪生没有 try/except，压平器把包装
  丢掉——所以函数内的 `NotImplementedError` 两个 typed 平面文案一直不同，靠
  `test_wave7_alias_call.py` 与 `test_wave11_answer_call.py` 里两行正则抹平。包装
  整个去掉：拒绝在 raise 处带行号（行号说明了它在哪个函数里），两个平面与神谕
  同一句，两行正则删掉。全仓库再没有嵌异常文本的站点（按 `{e}`/`{_e}`/`str(e)`
  扫五个转换器文件）。`tests/test_refusal_lines.py` 多一条形状（函数内的
  `NotImplementedError`）、每个拒绝断言恰好一个后缀，并按源码形状守住"嵌了异常
  文本的消息不交给 `_at`"。**教训**：给消息加后缀的改动，验证时要数后缀的个数，
  不只看最后一个对不对；"两个平面同文案"的测试里每一行抹平的差异都是一个待还的
  账。
- 2026-12-23 **神谕转换器镜像 None 字面量作操作数的拒绝**。两个形状扫描
  （`sweep_none.py` 238 个、`sweep_none2.py` 156 个：运算、下标、内建与方法实参、
  for 头、推导式、嵌套函数与方法体、模块级语句）在自举 typed 平面与神谕上逐个
  对拍。第一批：137 两边都拒、23 两边都收（`str(None)`、动态实参、容器里的
  None…）、62 typed 收而神谕响亮拒（字母表缺口的方向，未动）、**16 typed 拒而
  神谕照样出 `.ll`**；第二批（字面量藏在更深处与模块级）另有 7 个。归并成 8 个
  根形状：`s * None`、`s + None`、`'%d' % None`、列表 `* None`、`xs[0] += None`、
  `len(None)`、`int(None)`/`float(None)`、`for x in None`。出的程序一运行就读空
  指针：`rawstr_parse_float(i8* null)`、`pyobj_mul(box, null)`、
  `pyobj_iter_keys(null)`。神谕现在有 `refuse_none_operand`（与
  `refuse_instance_operand` 同形：按 IR 节点判 `const None`，模块级写 "the
  module"），接在十个站点（八条臂；提交说明里写成了九个）：`len`/`int`/`float` 的实参、动态双目臂与 str 拼接臂
  的两侧、两个 pyobj 增强赋值臂的右值、`conv_dyn_for` 的迭代对象。修后 394 个
  形状 0 发现；两边都收的 23 个与缺口方向的 62 个判决不变（没有多拒）。四平面
  门禁不变（ir 37/37 ×2、ll 36/36 ×2）。钉在 `tests/test_dynamic_semantics.py`
  的 MUST_REJECT（12 行，五个平面）与 RUST_MIRROR（神谕的文案）。
  **仍开着**：typed 平面对 `'a' * None` 的编译期文案是
  `unsupported operand type(s) for *: 'str' and 'NoneType'`，CPython 运行期说的是
  `can't multiply sequence by non-int of type 'NoneType'`（`s + None`、`'%d' %
  None` 同）——同一类错误、不同的话；改文案要动两个 typed 平面的钉，单独一轮。
- 2026-12-23 **运行期 `%` 失败的文案**。追 None 字面量那一族时顺带看到：
  `print("%d" % b)`（`b` 是列表）在两个 typed 平面上打出
  `TypeError: unsupported operand type(s) for %s' and '<垃圾>'`——CPython 是
  `%d format: a real number is required, not list`。根因在
  `silu/pyobj_runtime.py` 的 `_create_numeric_binary_function`：类型不符的文案是
  printf 格式 `… for <符号>: '%s' and '%s'`，`_BINOP_SYMBOLS` 里 `%` 运算符的符号
  原样拼了进去，libc 把 `%:` 当成一次转换——第一个类型名被吞，第二个 `%s` 读的是
  垃圾指针（ctypes 复现：同一格式串第二个类型名位置是一串地址字节）。不是 None 专属：
  任何在运行期才相遇的 `%` 类型不符都中。现在那一处把 `mod` 的符号写成 `%%`；
  `a % b`（`a`、`b` 是 `object` 形参，`f([1], "a")`）的文案与 CPython 逐字相同
  （`… for %: 'list' and 'str'`），`"%d" % [1]` 是 `… for %: 'str' and 'list'`
  （CPython 按格式串点名，这一处的文案仍是通用形状）。运行时前缀随之变化（一个
  全局串常量，const 571370 → 571377 B），`regen_rust_prefix` + `cargo build` 同一
  提交。钉在 `tests/test_dynamic_semantics.py` 的
  `test_a_failed_dynamic_mod_names_the_operator`（四个编译平面含神谕、两行）。**自举子集的坑**：第一版写
  `_BINOP_SYMBOLS[func_name].replace("%", "%%")`，Python 平面能编、自举转换器编不了
  自己——表里查出来的是动态值，`method 'replace' is not supported on dynamic
  values`；改成按名字分支。**仍开着**：`"%s" % None` 编译期被拒（None 字面量作
  操作数），CPython 能运行；经变量或形参来的 None 作 `%` 的右值在编译平面上崩溃
  （已知的运行期 None 家族，空指针入口检查是用户裁决项）。None 字面量作操作数的
  文案与 CPython 的异同（410 个形状逐个比：列进文档的形状逐字相同，序列参与的
  `*`/`+`/`%` 与动态值的类型名是通用形状）写进了 `docs/python_differences.md`。
