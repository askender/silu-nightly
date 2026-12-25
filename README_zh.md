# Silu（斯路）编程语言

[English](README.md) | **简体中文**

**简明 Python 语法的自举编译型语言。** Silu（斯路）接受文档明确说明的
Python 语法子集，提供参考解释器、基于 Z3 的符号执行与证明器，以及
LLVM 原生编译器。

## 性能

v1.9.0 报告（2026-10-25，Apple Silicon）覆盖 15 个程序（含 Json 孪生），
几何平均为 **CPython 的 15.6 倍、参考解释器的 515 倍**。同报告对手写
Rust 孪生整体为 0.9 倍——部分程序更快，部分更慢。后续工具链变化见
[完整评测与方法](docs/benchmarks.md)。

## 为什么选择 Silu

- **原生编译** — 类型注解直接驱动非装箱的机器表示
  （`int`/`float`/`bool` 标量、`list[int]`/`list[float]` 数组、
  `dict[int, int]`/`dict[int, float]` 哈希表、`str` 为 Rust String 风格的
  独占缓冲），保守的类型推断在可证明安全时让未注解代码享受同样待遇；
  证明不到的地方完整保留 Python 语义。
- **证明与反例** — `silu prove` 用 Z3 检查除零、下标边界和字典键，
  而非抽样测试。循环按有限界验证；未证明的义务会明确报告，不会静默视为安全。
- **一份 IR，多个后端** — 所有程序都会降级到一种轻量的元组式中间表示（IR），
  它可以直接解释执行、反向转回源码、做符号分析，也可以经 LLVM 编译为原生代码。
- **Python 语法子集** — Silu 直接复用 Python 的解析器，大多数简单的
  Python 程序无需修改即可运行。`silu check program.py` 让参考解释器
  运行该文件，遇到子集之外的构造时给出原因；`silu check --build
  program.py` 则改问编译器（在调用 clang 之前停下）。与 CPython 的
  全部已知差异见 [Python 差异清单](docs/python_differences.md)。
- **不局限于 Silu 源码** — 同一套 IR 与符号执行工具链也能处理
  **C 语言程序**（基于 pycparser），可对既有 C 代码做路径分析和测试用例生成。

## 安装

### 预编译发行包（不需要 Python）

自举工具链 `siluc` 以带 SHA-256 校验的归档发布，覆盖 macOS
（arm64、x86_64）与 Linux（aarch64、x86_64）。下面以 v1.27.0 的
macOS arm64 为例；当前版本与其它平台见
[Releases 页面](https://github.com/askender/silu-lang/releases)：

```bash
curl -sSLO https://github.com/askender/silu-lang/releases/download/v1.27.0/siluc-1.27.0-macos-arm64.tar.gz
curl -sSLO https://github.com/askender/silu-lang/releases/download/v1.27.0/siluc-1.27.0-macos-arm64.tar.gz.sha256
shasum -a 256 -c siluc-1.27.0-macos-arm64.tar.gz.sha256  # Linux: sha256sum -c
tar -xzf siluc-1.27.0-macos-arm64.tar.gz
cd siluc-1.27.0-macos-arm64
./siluc program.si -o program
```

需要 PATH 上有 `clang`（macOS 用 Xcode Command Line Tools，
Debian/Ubuntu 用 `apt install clang`）。`siluc` 本身不启动 Python；
`siluc` 与 `siluc1` 必须放在同一目录。发布流程只构建这四个归档——
Windows、裸机与 musl 目标不受支持。

### 从源码安装（开发）

要求 Python 3.11 及以上。

```bash
# 使用 pip
pip install -e .

# 使用 uv（开发环境推荐）
uv sync && uv pip install -e .
```

运行时依赖：`llvmlite`、`pycparser`、`z3-solver`、`loguru`；
从源码构建原生工具链还需要 `clang`。

## 快速开始

```bash
# 运行 Silu 程序（解释执行）
silu hello.si

# 检查 Python 代码是否与 Silu 兼容
silu check program.py

# 单行交互执行
silu interpret --source "print('Hello, World!')"
```

Hello world（`hello.si`）：

```python
name = "Silu"
version = 1.0

print("Hello from", name, version)

def greet(person):
    return "Welcome to " + person + "!"

print(greet("Silu Programming"))
```

## 执行模式

| 命令 | 功能 |
|---|---|
| `silu program.si` | 直接解释执行源码 |
| `silu check program.py` | 让参考解释器运行该文件，报告它为什么在子集之外；加 `--build` 则改问编译器（文件不被接受时退出码为 1） |
| `silu ir program.si --output program.ir.json` | 生成 IR（支持 JSON 与 Python 字面量格式） |
| `silu exec program.ir.json` | 直接执行 IR |
| `silu to-source program.ir.json` | 将 IR 转回可读源码 |
| `silu symbolic program.si` | 符号执行分析 |
| `silu llvm program.ir.json --output program.ll` | 将 IR 降级为 LLVM IR |
| `silu build program.si -o program` | 一条命令编译出原生可执行文件 |
| `silu verify program.si` | 将编译产物输出与解释器对拍 |

### 自举编译器（siluc）

编译器本身用 Silu 写成并完成自举：`siluc1`（前端 + 转换器的
原生编译产物）能逐字节重建自己——由不动点门禁验证。一个 C 驱动
封装它：

```bash
./siluc program.si -o program          # 一行命令，零 Python（约 0.13s，
                                       #  与 rustc 在本机打平）
./siluc lib.si -o lib.o --object       # 产出可链接 .o + 自动生成 C 头文件
```

`python tools/selfhost_build.py` 按源码 mtime 按需构建/刷新两个
二进制。驱动管理共享的运行时对象缓存，每次编译只为用户代码付费。

### 符号执行

```bash
silu symbolic symbolic_demo.si
```

符号执行器会报告每个函数的所有可行路径：路径条件、返回值，以及能命中
该路径的具体测试输入。安装了 Z3 时路径约束会被精确求解；未安装时也能
正常运行（优雅降级）。

### 原生编译

```bash
silu build program.si -o program   # 一条命令：IR -> LLVM -> clang
./program
```

（分步管线——`silu ir`、`silu llvm`、`llc`、`clang`——仍可用于
逐阶段检查中间产物）

类型注解直接驱动原生表示：带注解的 `int` / `float` / `bool` 编译为
非装箱的机器值，`list[int]` / `list[float]` 编译为原始元素数组，
`dict[int, int]` / `dict[int, float]` 编译为机器字哈希字典（开放寻址
加墓碑删除，`del d[k]` / `d.pop(k)` 原生执行，负载因子触发压缩式重哈希），
带注解的 `str` 编译为 Rust String 风格的独占缓冲（赋值即拷贝、追加原地
扩容、覆写释放旧缓冲）——这些路径上没有 PyObject 装箱。未注解的标量在
保守推断证明"所有赋值都产生同一类型"时也享受同样待遇；两遍签名分析还能
整体提升函数：从未被改绑且所有调用点传入同一原始类型的参数以非装箱方式
传入，所有返回表达式解析为同一原始类型的函数以非装箱方式返回（冲突则
保持动态 ABI，Python 改绑语义不变）。字符串全面遵循 Python 码点语义——
`len`、`s[i]`、`s[a:b]`（含步进切片）、`sub in s` 和 `for ch in s`
都原生执行，且在多字节文本上与 CPython 完全一致。`SILU_CHECKS=0`
可将溢出与边界检查切换为 Rust release 模式，为下标密集的热循环
换取最后几个百分点的性能。

### 分析 C 程序（实验性，无测试）

`ir_generator_for_c.py` 经 pycparser 把 C 源码降级为 Silu 格式的 IR，
之后 `silu symbolic` 可以走它的路径：

```bash
python ir_generator_for_c.py my_program.c     # 写出 my_program.c.ir.json
silu symbolic my_program.c.ir.json
```

这是嵌入式/车载状态机实验留下的研究代码（仓库根的 `car_*_core*.c`）。
它没有测试，也不在任何门禁里；对真实的 C 代码请预期有缺口。

## 语言特性

- **数据类型**：int、float、str（完整码点语义）、bool、list、dict；`bytes` 只在解释器里可用（编译器拒绝 bytes 字面量）
- **控制流**：if/elif/else、while、for（配合 `range()`）、match/case（解释器：完整结构化模式；编译路径：值/或/捕获/通配/guard）、枚举（`class Color(Enum): RED = 1`——裸 int 判别值，Rust 风格）
- **赋值**：简单赋值、链式赋值（`a = b = 1`）、元组解包（`for key, value in d.items()`）、下标删除（`del d[k]`）
- **运算符**：算术/比较/位运算、成员判断 `in` / `not in`（字符串、列表、字典）、字符串索引与含步长切片
- **函数**：用户自定义函数、不捕获任何变量的嵌套函数与 lambda（嵌套函数读取外层函数的变量、带默认值的参数，编译器都会拒绝）
- **类**：每个 `class` 都是 dataclass 语义的记录类型（对应 Rust 的 `struct` + `impl`）——注解字段、按声明顺序的位置/关键字构造（支持默认值）、带 `self` 的方法；编译为扁平的 8 字节槽堆块，字段按偏移直接访问（无 vtable、无装箱）
- **内建函数**：`print`、`type`、`isinstance`、类型转换、`len`、`ord`/`chr`、`input`、`read_file`/`read_stdin`、字典方法（`.keys()`、`.values()`、`.items()`、`.get()`、`.pop()`、`.setdefault()`、`.clear()`）、列表方法（`.append()`、`.pop()`、`.clear()`）、字符串方法（`.split()`、`.strip()`、`.startswith()`、`.endswith()`、`.isdigit()`、`.isalpha()`、`.isspace()`）
- **安全性**：默认开启边界/溢出/除零 panic（Rust debug 模式），可用 `SILU_CHECKS=0` 切换 release 模式；另内置内存保护，阻止失控的序列乘法与超大的 `range()`/`extend()` 操作

完整语法参考见[语言特性指南](docs/language_features.md)。

## C 互操作

Silu 与 C 双向互通；静态标量签名一一对应（`int`↔`int64_t`、
`float`↔`double`、`bool`↔`bool`）。

**导出 Silu 函数给 C/Rust** —— `@export` 将函数提升为外部链接；
`--object` 产出可链接的 `.o` 和自动生成的 C 头文件：

```python
@export
def fib(n: int) -> int:
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)
```

```bash
./siluc lib.si -o libfib.o --object   # 产出 libfib.o + libfib.o.h
clang -O2 host.c libfib.o -lm -o host  # C 宿主：fib(24) -> 46368
```

Rust 宿主用 `extern "C" { fn fib(...) }` 链接同一对象。

**在 Silu 里调 C** —— 声明 libc/libm 函数并直接调用；每个调用点
的参数类型决定 C 签名：

```python
from c import sqrt, floor, strlen

x: float = sqrt(2.0)      # 1.4142135623730951
print(strlen("hello"))    # 5
```

动态值不跨边界（编译期拒绝）——extern 是静态世界的大门。
完整映射表、PObj 盒布局与验证矩阵见
[docs/interop.md](docs/interop.md)。

## 项目结构

```
silu/                    # 语言实现包
├── cli.py               # 统一命令行接口
├── interpreter.py       # AST 解释器（参考语义）
├── ir_generator.py      # AST → Silu IR
├── ir_interpreter.py    # IR 直接执行
├── ir_to_source.py      # IR → 源码（往返转换）
├── symbolic_executor.py # 符号执行引擎（含 silu/symbolic/）
├── typed_codegen.py     # Silu IR → LLVM IR（typed 主后端）
└── silu_ir_to_llvm.py   # Silu IR → LLVM IR（动态基础运行时，需显式开启）
selfhost/                # 用 Silu 写的编译器自身：前端、C 后端与 wasm 后端、压平后的转换器
reference/               # Rust 参照实现（差分 Oracle）及其报告
wasm/                    # wasm 后端的门禁与网页 playground 的构建
tools/                   # 门禁、探针电池、构建与发布脚本
tests/                   # 13,000+ 测试及自举门禁
benchmarks/              # 11 个程序的基准套件（对比 CPython 与 Rust 镜像）
docs/                    # 技术文档
examples/                # 示例程序
ir_generator_for_c.py    # C → Silu IR（基于 pycparser，实验性）
```

## 文档

- [AI 开发计划](docs/plan.md) — 长期推理路线图与基准测试
- [CLI 使用指南](docs/cli_usage.md) — 完整的命令行参考
- [语言特性](docs/language_features.md) — 语法与示例
- [语义契约](docs/semantics.md) — Silu 与 Python 一致之处与有意分歧之处（i64、所有权、检查开关）
- [Python 差异与后端支持边界](docs/python_differences.md) — 已知差异、响亮拒绝及各执行面的支持范围
- [IR 设计](docs/simple_ir_design.md) — 中间表示格式
- [符号执行](docs/symbolic_execution.md) — 程序分析能力
- [LLVM IR 生成](docs/llvm_ir_generation.md) — 基于 LLVM 的原生编译
- [解释器规范](docs/interpreter_spec.md) — 核心实现细节
- [开发指南](docs/development.md) — 环境搭建、测试与贡献
- [C 互操作与自举工具链](docs/interop.md) — @export / from c import / siluc 驱动
- [速度评测](docs/benchmarks.md) — 14 程序运行+编译全表、演进轨迹、方法学
- [内存管理](docs/memory.md) — 静态路径 Rust 式所有权、pyobj 故意泄漏、为何无需借用检查器

## 愿景与 AI 路线图

Silu 的长期判断是：严格的逻辑推理与学习型概率推理应当住在同一个
语言运行时里。具体的地基已经就位——控制流图 IR、SMT 驱动的符号执行器，
以及一个可信到能与参考解释器逐字节对拍的原生编译器。在此之上，路线图
逐层叠加概率推理、自我纠错与假设驱动的实验；各阶段的里程碑以及每阶段
如何复用下层的验证工具链，见 [AI 开发计划](docs/plan.md)。

## 开发

```bash
uv sync && uv pip install -e .  # 环境搭建

make test    # 运行全部测试
make cov     # 带覆盖率的测试
make fmt     # 使用 ruff 格式化
```

欢迎贡献！详见[开发指南](docs/development.md)。

## 许可证

MIT License — 见 [LICENSE](LICENSE)。
