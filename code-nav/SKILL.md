---
name: code-nav
description: 仅限 Agent 使用的经过清洗的代码库搜索与导航。当 Agent 需要以高信号 JSON 结果读取、搜索、大纲提取或导航代码，同时避免生成文件、vendor 依赖、构建产物和超大噪声匹配时使用。适用于代码库探索、查找定义或实现、追踪引用、通过先大纲后读取的方式阅读大文件，或在代码修改前减少搜索噪声。
---

# code-nav

面向 Agent 的代码库搜索与导航门面（facade），不是给人类用的（人类用 IDE）。相比裸 `rg` / `ast-grep` / `gopls`，它的核心增量价值是：**结果经过噪声清洗、排序、截断，并以稳定的 JSON 信封返回**。

优先使用已安装的 `code-nav` 命令。如果环境未安装，回退到 `SKILLS/code-nav/scripts/code-nav` 兼容入口。

## 核心价值

1. **噪声清洗**：自动过滤 `*.pb.go`、`vendor/`、`node_modules/`、构建产物，以及 `kitex_gen/` 这类按目录名组织的生成树；`search` / `find-symbol` 默认排除它们，加 `--include-generated` 可一键重新纳入。`outline-file` / `read-symbol` 按显式路径读取时不受影响，始终可读生成代码。详见 `references/ignore-rules.md`。
2. **结构大纲（`outline-file`）**：阅读大/陌生文件前先拿到类/函数/接口骨架及行号范围，避免 `offset/limit` 盲翻。
3. **按名取体（`read-symbol`）**：已知文件 + 符号名时一步拿到完整实现体（含 `end_line` 与截断信号）。
4. **AST 结构搜索（`search --mode ast`）**：用预设干净地找「所有 async function」「所有 interface 定义」这类结构。
5. **显式截断信号**：`stats.truncated` / `stats.returned` 告诉你结果是否完整。

> 语义导航（`definition-at` / `references-at` / `implementors-at`）是**可选的高级能力**，依赖 Go LSP daemon，仅在需要跨文件、带类型的精确分析时按需启用。详见 `references/lsp-lifecycle.md`。

## 核心规则

1. 默认将 CLI 输出视为 JSON，不要求每个命令都传 `--json`。
2. 全局参数：`--root`（项目根目录）、`--no-snippet`（省略代码片段）、`--format`（json|text|files|tree）。
3. 进行广泛文件读取之前，先用清洗后的搜索。
4. 阅读大型或不熟悉的源文件之前，先用 `outline-file`。
5. 除非用户明确要求，否则不检查生成文件、vendor、依赖或构建输出。
6. 如果命令返回 `truncated: true`，先缩小查询范围或路径再下结论。
7. 仅在已定位到精确符号位置、且确实需要语义信息时，才考虑基于位置的 LSP 导航。

## 四条黄金路径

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

## 工具正交原则

| 子命令 | 底层引擎 | 适用场景 | 不适用场景 / 禁忌 |
|---|---|---|---|
| `search` | `ripgrep` / `ast-grep` | 基于文本、正则或高级 AST 结构的探索。 | 不要在没明确 `--mode ast` 时指望它理解代码结构。 |
| `find-symbol` | `ripgrep` | 模糊查找函数、类、变量等声明所在行。 | 不是语义化的定义跳转，同名符号会产生大量噪音。 |
| `outline-file` | `ast-grep` (Fallback: `regex`) | 在阅读长文件前，快速扫视文件的类/函数结构。 | 不返回函数体内容。 |
| `read-symbol` | `ast-grep` | 已知文件 + 符号名时，一步取出该符号的完整实现体。 | 单文件、单语言；不跨文件查找；同名歧义需 `--kind`/`--line` 收敛。 |
| `definition-at` / `references-at` / `implementors-at` | `gopls` daemon (Go) | 已知精确坐标时的语义级定义/引用/实现分析。 | 需先 `lsp start`；详见 `references/lsp-lifecycle.md`。 |

- `search` / `find-symbol` 是探索工具，只负责发现候选位置。
- `outline-file` 是结构工具，只负责已知文件的骨架和符号范围。
- 不要把 `find-symbol` 当作语义定义跳转的替代品；前者是文本启发式。
- 不要使用 `search --mode symbol`，它已被弱化，统一使用 `find-symbol`。

## 默认内容策略

为避免无意义的二次文件读取，搜索结果默认至少包含行级 `snippet`。`--no-snippet` 全局策略由输出层统一应用。`outline-file` 不返回源码。AST 搜索的 `types` / `classes` / `interfaces` 预设默认开启 `--include-content`。

## Route by task

| 需求 | 入口 |
|------|------|
| 完整命令契约、JSON 信封、错误码 | [references/output-schema.md](references/output-schema.md) |
| 清洗规则、`.agentignore`、过滤统计 | [references/ignore-rules.md](references/ignore-rules.md) |
| 安装、环境依赖、回退行为 | [references/tool-setup.md](references/tool-setup.md) |
| LSP 语义导航生命周期 | [references/lsp-lifecycle.md](references/lsp-lifecycle.md) |
| 故障处理 | [references/troubleshooting.md](references/troubleshooting.md) |
