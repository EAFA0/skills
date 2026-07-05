---
name: code-nav
description: 仅限 Agent 使用的经过清洗的代码库搜索与导航。当 Agent 需要以高信号 JSON 结果读取、搜索、大纲提取或导航代码，同时避免生成文件、vendor 依赖、构建产物和超大噪声匹配时使用。适用于代码库探索、查找定义或实现、追踪引用、通过先大纲后读取的方式阅读大文件，或在代码修改前减少搜索噪声。
---

# code-nav

面向 Agent 的代码库搜索与导航门面（facade），不是给人类用的（人类用 IDE）。相比裸 `rg` / `ast-grep` / `gopls`，它的核心增量价值是：**结果经过噪声清洗、排序、截断，并以稳定的 JSON 信封返回**。

优先使用已安装的 `code-nav` 命令。如果环境未安装，回退到 `SKILLS/code-nav/scripts/code-nav` 兼容入口。

## 这个工具为你解决什么（核心价值）

1. **噪声清洗**：自动过滤 `*.pb.go`、`kitex_gen`、`vendor/`、`node_modules/`、构建产物等。你不必在结果里人眼滤垃圾、浪费 context。详见 `references/ignore-rules.md`。
2. **结构大纲（`outline-file`）**：阅读大/陌生文件前先拿到类/函数/接口骨架及行号范围，避免 `offset/limit` 盲翻。
3. **按名取体（`read-symbol`）**：已知文件 + 符号名时一步拿到完整实现体（含 `end_line` 与截断信号），把「`outline-file` 看范围 → `Read` 取行」的两跳并成一跳。
4. **AST 结构搜索（`search --mode ast`）**：用预设干净地找「所有 async function」「所有 interface 定义」这类结构，而不是硬凑多行正则。
5. **显式截断信号**：`stats.truncated` / `stats.returned` 告诉你结果是否完整，避免你基于被截断的结果下错结论。

> 语义导航（`definition-at` / `references-at` / `implementors-at`）是**可选的高级能力**，依赖 Go LSP daemon，仅在需要跨文件、带类型的精确分析时按需启用。它重、依赖构建环境，不是默认路径。详见 `references/lsp-lifecycle.md`。

## 核心规则

1. 默认将 CLI 输出视为 JSON，不要求每个命令都传 `--json`。
2. 全局参数：`--root`（项目根目录）、`--no-snippet`（省略代码片段）、`--format`（json|text|files|tree）。
3. 进行广泛文件读取之前，先用清洗后的搜索。
4. 阅读大型或不熟悉的源文件之前，先用 `outline-file`。
5. 除非用户明确要求，否则不检查生成文件、vendor、依赖或构建输出。
6. 如果命令返回 `truncated: true`，先缩小查询范围或路径再下结论。
7. 仅在已定位到精确符号位置、且确实需要语义信息时，才考虑基于位置的 LSP 导航。

## 三条黄金路径

### 1. 不知道在哪，先发现（最高频）

```bash
code-nav search "UserRepository" --path .
code-nav find-symbol UserRepository --path .
```

### 2. 已知文件，先看结构

```bash
code-nav outline-file path/to/file.go
```

### 3. 已知文件 + 符号名，直接取实现体

```bash
code-nav read-symbol path/to/file.go UserRepository
# 同名歧义时用 --kind / --line 收敛，绝不静默取第一个
code-nav read-symbol path/to/file.go Process --kind method --line 42
```

### 4. 需要 AST 节点内容，显式 include

```bash
code-nav search --mode ast --preset functions --lang python --path path/to/file.py --include-content --max-results 3
```

> **注意：** `find-symbol --include-content` 不是可靠的代码块读取工具。需要提取完整代码片段时，请用 `search --mode ast`。

## 工具正交原则与 Engine Matrix

| 子命令 | 底层引擎 | 适用场景 | 不适用场景 / 禁忌 |
|---|---|---|---|
| `search` | `ripgrep` / `ast-grep` | 基于文本、正则或高级 AST 结构的探索。 | 不要在没明确 `--mode ast` 时指望它理解代码结构。 |
| `find-symbol` | `ripgrep` | 模糊查找函数、类、变量等声明所在行。 | 不是语义化的定义跳转，同名符号会产生大量噪音。 |
| `outline-file` | `ast-grep` (Fallback: `regex`) | 在阅读长文件前，快速扫视文件的类/函数结构。 | 不返回函数体内容。 |
| `read-symbol` | `ast-grep` | 已知文件 + 符号名时，一步取出该符号的完整实现体（含 `end_line`、截断信号）。 | 单文件、单语言；不跨文件查找；同名歧义需 `--kind`/`--line` 收敛。 |
| `definition-at` / `references-at` / `implementors-at` | `gopls` daemon (Go) | 已知精确坐标时的语义级定义/引用/实现分析。 | 需先 `lsp start`；详见 `references/lsp-lifecycle.md`。 |

- `search` / `find-symbol` 是探索工具，只负责发现候选位置。
- `outline-file` 是结构工具，只负责已知文件的骨架和符号范围。
- 不要把 `find-symbol` 当作语义定义跳转的替代品；前者是文本启发式。
- 不要把 `find-symbol --include-content` 当作可靠的代码块读取；rg-backed 结果最多只有匹配行。
- 不要使用 `search --mode symbol`，它已被弱化，统一使用 `find-symbol`。
- 已知单文件看结构，优先 `outline-file`；跨文件按文本/结构发现候选，使用 `search` 或 `find-symbol`。

## 默认内容策略

为避免无意义的二次文件读取，搜索结果默认至少包含行级 `snippet`（有时附带 `context`）。`--no-snippet` 全局策略由输出层统一应用。`outline-file` 不返回源码，纯粹是结构工具。AST 搜索的 `types` / `classes` / `interfaces` 预设默认开启 `--include-content`。

（导航命令的内容策略见 `references/lsp-lifecycle.md`。）

## 命令契约

该门面支持以下面向 Agent 的命令：

- `doctor [--root <path>] [--format <fmt>]`：检查运行环境（rg, ast-grep, gopls）及版本。
- `version`：显示工具版本、脚本路径及 Python 环境信息。
- `search [query] [--path <path>] [--mode regex|literal|ast|symbol] [--lang <lang>] [--preset <preset>] [--max-results <n>] [-A/B/C <n>] [-g <glob>] [--include-content]`：
  - `ast` 模式预设：`functions`, `classes`, `types`, `interfaces`, `async-functions`, `imports`, `calls`。
  - `--include-content` 在 `types`, `classes`, `interfaces` 预设下默认开启。
- `find-symbol <name> [--path <path>] [--kind <kind>] [--match <mode>] [-C <n>] [-g <glob>]`：
  - `kind`: `func`, `method`, `type`, `interface`, `const`, `var`, `class`。
  - `match`: `exact`, `prefix`, `contains`, `regex`（默认 `exact`）。
- `outline-file <file> [--lang <lang>] [--regex-fallback] [--no-fallback]`：
  - 提取类、函数、接口等结构。Go 支持 `end_line` 和嵌套。
- `read-symbol <file> <name> [--lang <lang>] [--kind <kind>] [--line <n>] [--max-content-chars <n>] [--timeout <s>]`：
  - 在单个文件中按名定位符号并返回完整实现体（复用 `outline-file` 的 ast-grep 树 + 内容提取）。
  - 支持语言：go, python, javascript, typescript。
  - 命中多个同名符号时全部返回，并附 `ambiguous` 警告；用 `--kind`/`--line` 收敛，绝不静默取第一个。
  - 未命中返回 `ok=false` + `SYMBOL_NOT_FOUND`（退出码 2）；不支持的语言返回 `UNSUPPORTED_LANGUAGE`。
- LSP 语义导航命令（`lsp start|status|stop`、`definition-at`、`implementors-at`、`implementation-at`、`references-at`）：详见 `references/lsp-lifecycle.md`。

每个命令都返回一个包含 `ok`、`action`、`results`、`stats`、`warnings` 和可选 `error` 字段的 JSON 信封。详见 `references/output-schema.md` 获取完整架构，`references/ignore-rules.md` 获取过滤规则，`references/tool-setup.md` 获取环境准备，`references/troubleshooting.md` 获取故障处理，`references/lsp-lifecycle.md` 获取语义导航生命周期，以及 `references/test-plan.md` 获取回归检查。

## 清洗器预期

过滤或大幅降低以下噪声路径的权重：

- `vendor/`、`node_modules/`、`site-packages/`、`.venv/`
- `dist/`、`build/`、`coverage/`、`.next/`、`.turbo/`
- `*.pb.go`、`*_gen.go`、`*.generated.*`、`*_pb2.py`
- 除非明确要求，否则过滤压缩后的 bundle、快照（snapshots）、锁定文件（lock files）以及生成的 mock。

如果存在项目级的 `.agentignore`，请予以遵守。相比于静默隐藏重要的不确定性，优先显示 `filtered_count`、`filter_reasons` 和 `warnings`。详见 `references/ignore-rules.md`。

`stats.pushdown_excludes` 表示由内置排除规则和 `.agentignore` 转换后下推到底层搜索引擎的 glob 排除项数量。它不是被过滤掉的 match 数量。由于下推发生在 rg/ast-grep 扫描前，被这些 glob 排除的文件不会进入 `total_raw`，也不会计入 `filtered`。

## 回退行为

AST 搜索在存在时使用 `sg`/`ast-grep`。如果两个二进制文件都不存在但安装了 `uv`，门面可以运行 `uv tool run --from ast-grep-cli sg` 作为回退。

当 `code-nav` 未安装时，优先使用兼容入口：

```bash
SKILLS/code-nav/scripts/code-nav doctor
```

如果兼容入口也缺失或命令尚未实现：

1. 使用 `rg` 并带有保守的路径排除。
2. 保持结果精简，并说明使用的是原始工具而非清洗后的门面。
3. 手动避开生成路径和依赖路径。
4. 优先使用精确的文件/行证据，而非广泛的结论。
