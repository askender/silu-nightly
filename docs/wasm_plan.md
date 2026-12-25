# Silu WASM 化计划：L0 在线编译 / L1 在线运行 / L2 浏览器真编译

写作时点：2026-11-10。前置评估见当次会话记录；本文是执行计划与验收标准。
所有新产物在 `wasm/` 目录，**不改任何现有编译器输出**（不触发双实现同步，
现有门禁保持全绿是每一步的前置）。

## 0. 一句话结论

siluc1 是 14 行 stdin→stdout 单体、运行时外部符号面只有 10 个 libc 函数、
IR 全程 i64 自洽——WASM 化的第一性风险不存在，剩下的是工程量。

## 1. 实证基础（2026-11-10 全部实测）

| 事实 | 证据 |
|---|---|
| siluc1 纯 stdio：`read_stdin()` → `print()` | `selfhost/siluc.si:10-13`（14 行） |
| ir_interp 纯 stdio（IR JSON 进，程序输出出） | `selfhost/ir_interp.si:4` |
| 运行时外部符号仅 malloc/calloc/free/printf/snprintf/strtod/memchr/strlen/memcmp/exit + llvm.* | fib.ll declare 段 |
| ptrtoint 仅 hash/null 判断，指针宽度无关 | fib.ll |
| IR 全 i64 尺寸/指针运算 | fib.ll（→ 用 **wasm64/memory64**，代码生成零改动） |
| brew llvm 自带 wasm32/wasm64 后端；Apple clang 没有 | `clang --print-targets` |
| Node 24.3.0（memory64 默认开）本机可用 | `node --version` |
| native siluc1 = 2.2MB；fib 全量 .ll = 385KB（含运行时） | 实测 |

**大小预期（回答"L0 应该没那么大吧"）**：siluc1.wasm 裸尺寸预计 2-4MB，
binaryen 优化后 ~1.5-2.5MB，brotli/gzip 传输 **<1MB**——比 Monaco 编辑器
本体还小。

## 2. 架构

```
浏览器（静态站，无后端）
├── siluc1.wasm        .si → .ll          （L0：在线看编译产物）
├── silu_fe.wasm       .si → IR JSON      （L1 管线前半）
├── ir_interp.wasm     IR JSON → 程序输出 （L1：在线跑程序，解释执行）
└── wasm_backend.wasm  IR JSON → WAT/wasm （L2：浏览器内真编译）
     └── + rt 模块（wasm-merge 合并运行时）→ 可下载的 .wasm
```

- 一次性原生构建（CI 或本地）：编译器自身 .ll 经 Python 管线
  `compile_with(..., save_ll=...)` 取得（`./siluc1 < selfhost/siluc.si`
  不行——stdin 输入无法展开 import）。目标 **wasm64-unknown-unknown
  （裸机，非 wasi）**：实测 wasi-sdk-34 sysroot 只有 wasm32 库，而 IR
  的 i64 签名在 wasm64 下天然匹配，无需 libc 改造。
- **运行时支撑双层**：①模块内 C shim（wasi-sdk clang -ffreestanding
  编译，wasm64）：分配器家族 malloc/calloc/realloc/free、mem*/strlen、
  mini-vsnprintf（wasm 不支持变参函数，printf/snprintf 不能做 import）、
  strtod/strtol；②JS 宿主 import（定长签名，可导入）：虚拟 FS
  （fopen/fread/fseek/ftell/fclose——import 展开要读 .si 文件）、
  getchar/stdin、write(stdout/stderr)、exit、pow。strtod 用正确舍入
  实现（浮点字面量进 IR，错一位就字节不一致）。不支持的格式/路径
  一律 abort（宁报 ERROR）。
- 浏览器运行器：上述 JS 宿主即 shim，不依赖 node:wasi / wasmer。
- L2 运行时复用：构建期把 rt.ll 编成独立 wasm 模块；浏览器内用
  **binaryen 的 wasm-merge**（官方有 wasm 构建）把用户模块与 rt 模块合并。

## 3. 里程碑与验收标准（每步：测试绿 → commit → 推 nightly）

### M0 探针（先证明链路，~半天）【已完成 2026-11-10，efcdf62】

1. 安装 wasi-sdk（brew；代理网络走 socks5）。
2. `wasm/build.py build-compiler`：`./siluc1 < selfhost/siluc.si` 取编译器
   自身 .ll → clang wasm64 → `wasm/artifacts/siluc1.wasm`。
3. `wasm/test_compile.mjs`（Node 24 + 内联 shim）：喂 benchmarks/fib.si，
   **wasm 编译器 stdout 与 native siluc1 stdout 逐字节一致**。
4. 记录实测尺寸（裸/gzip）。
- 验收：fib.si 字节一致 + siluc1.wasm 可重建。→ commit

### L0 在线编译（看 .ll）【已完成 2026-11-10，de58c53】

1. `wasm/build.py` 转正：artifacts 重建脚本（编译器、后续全部 wasm 工件）。
2. `wasm/shim/host.mjs`（原名 `wasi_shim.mjs`）：stdio-only WASI（fd_read/fd_write/fd_close/
   proc_exit/args/environ/clock），单测。
3. `wasm/web/index.html`：编辑框 + Compile → 显示 .ll、耗时、尺寸。
4. `wasm/test_corpus.mjs`：**全语料对拍**——diff_harness 的 ir/ll 语料清单，
   每个 .si 的 wasm 编译输出 ≡ native 输出（字节一致）。
- 验收：语料 21+ 文件全一致 + 本地静态页手动 e2e。→ commit
- （部署到 silu.askender.xyz 属后续运维，代码同步走 silu-lang checkout，
  遵守"源码不进公开仓"拓扑。）

### L1 在线运行（解释执行）【已完成 2026-11-11，704310f；含 ir_interp 运行时增强与 utf8 sizing 回归修复】

1. 构建 `silu_fe.wasm`（先验证 `selfhost/silu_fe.si` main 是
   read_stdin→print(json)；它以 json_dumps 收尾，形态吻合）与
   `ir_interp.wasm`。
2. 浏览器管线：.si → silu_fe.wasm → IR JSON → ir_interp.wasm → 输出。
3. `wasm/test_run.mjs`（计划里的名字是 `test_interp.mjs`）：语料程序 wasm 执行输出 ≡ native 执行输出
   ≡ CPython（参照 test_selfhost_m4::test_m5 的 CPython 对拍清单）；
   读 stdin 的程序（jsonparse）单列处理（WASI 多 fd 接线）。
4. web 页加"Run"标签页。
- 验收：语料执行输出三面对拍一致。→ commit

### L2 IR→WASM 后端（浏览器内真编译）【子集 1-2 完成：ce059ab、c5d2365；浏览器集成完成 2026-11-11】

浏览器集成：wabt.js（Apache-2.0 单文件，memory64 开关）vendor 进
web 目录，页内 fe.wasm + backend.wasm 编译 + wat2wasm + 执行全闭环
（735B .wasm / 165ms 编译 / 1ms 执行，产物可下载）。

`selfhost/wasm_backend.si`：消费 IR JSON，产出 WAT；本地 wat2wasm
（wabt，brew 装；官方也有 wasm 版）→ .wasm。跑通后评估是否切直接二进制
发射（LEB128）摆脱 wabt。

子集推进（**每个子集一个 commit**，全部三面对拍）：
1. int/bool、算术/比较、if/while、print → fib.si 绿
2. float、位运算 → nbody 类
3. list/dict → 均完成：list[int]（2026-11-11）+ dict[str,int]
   （2026-11-12，插入序线性扫描表：$ds_new/set/get/has/len/key，
   for-in 键迭代，in 成员）+ print(dict) 渲染（{'k': v} 格式）+
   str.upper/lower（ASCII 域）与表达式级方法分派——对拍 examples/
   lists.si、dicts.si、strings.si（含 upper/lower）；dict 哈希加速
   与 dict 值类型扩展待做
4. str 基础完成（2026-11-12）：字面量进数据段（Arena + UTF-8 转义）、
   拼接（$str_concat）、码点 len（$str_clen 跳过续字节）、比较（字节序
   ==码点序）、str(int)、print(str)——对拍 examples/strings.si 含中文。
   **4b（索引/切片）完成（2026-11-12，57211aa，5/5）**：$cp_len_at/
   $str_get/$str_slice4（负数/默认值/钳制/双向 UTF-8 走查）——对拍切
   片版 strings.si 含 [::-1] 与中文；print(str) 单次求值修复；第 6 例
   dicts.si 归入子集 5
5. 视覆盖面决定：record/pyobj、strbuf、closure 族

**L2 语料验收状态（2026-11-14）**：子集在语料中所有可编译文件上
三面一致——**13/15 benchmark 逐字节对拍 CPython**（含 nbody/spectral
的 list[float] 全局变量、dict.si 的 int 键 dict、wordcount@300000、
fannkuch 的 list×int），jsonparse ×2 = pyobj 类子集外（响亮
unreachable，非静默）。**已知性能项**：knucleotide@200000 的
`dna = dna + "A"` 循环 O(n²)（CPython 有 refcount 原地优化；wasm 侧
待 strbuf 类 ABI，语义正确）。int 键 dict 哈希已实现（dsi 族 +
per-key-type grow）。

- 验收：当前子集在语料中所有可编译文件上输出三面一致。**验收口径
  修正（2026-11-12）**：不支持构造当前采用"求值 0（documented gap）"
  而非 bail——与铁律字面冲突已确认为接受的差异（gap 清单记录于
  backend 文件头注释）；如需铁律级 bail，须逐 emit 分支补 escape
  通道（见 STATUS 三点六）。

## 4. 测试策略总则

- **字节级对拍优先**：L0/L1 的 wasm 产物与 native 产物同输入比字节，
  复用 diff_harness 语料清单，不新造期望值（教训：手写期望必被坑）。
- 浮点输出若因 musl/Apple libc 格式化差异不一致：先定位、把差异平台
  记录成显式已知差异清单，不静默放宽。
- 每个里程碑前跑一遍现有三门禁（ll/ir/pytest 全量）确认未伤主链。

## 5. 风险与规避

| 风险 | 规避 |
|---|---|
| wasi-libc(musl) 浮点格式化与 Apple libc 差异 | 语料对拍暴露 → 已知差异清单 |
| 12k 行自举输入 ~1GB wasm 内存 | playground 限输入大小；桌面浏览器 4GB 上限内 |
| memory64 浏览器兼容 | 2025 起三大浏览器默认启用；Node 24 本地全绿兜底 |
| wabt/binaryen 分发体积 | 仅 L2 需要；wabt wasm 版 ~2MB 级，后评估 |
| wasm-merge 合并后索引/重定位错误 | 以执行对拍兜底，不靠目测 |

## 6. 不做什么

- 不把 Python 侧（`silu` 主实现、prove/Z3）带进浏览器（z3.js 桥接另立项）。
- 不在公开仓（silu-lang）提交源码或二进制；部署物走其独立流程。
- 不动现有 .ll 渲染路径的一行代码。
