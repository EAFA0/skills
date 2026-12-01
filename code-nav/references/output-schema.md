# code-nav 输出架构

所有 `code-nav` 命令都是面向 Agent 的，并且默认返回 JSON。CLI 不要求在每个命令中使用 `--json` 标志。

## 坐标系

公开输入和输出均使用从 1 开始的行号和列号：

```json
{
  "file": "internal/user/service.go",
  "line": 42,
  "column": 18,
  "coordinate_system": "1-based-line-column"
}
```

调用 LSP 服务器的适配器必须在内部将此公开格式与服务器的原生坐标格式进行转换。LSP 的行和字符位置不会直接暴露在公开架构中。

## 通用信封（Common Envelope）

每个命令都返回这个信封：

```json
{
  "ok": true,
  "action": "search",
  "query": {},
  "results": [],
  "stats": {
    "total_raw": 0,
    "returned": 0,
    "filtered": 0,
    "truncated": false,
    "content_truncated_count": 0
  },
  "warnings": []
}
```

失败时：

```json
{
  "ok": false,
  "action": "definition-at",
  "query": {},
  "results": [],
  "stats": {
    "total_raw": 0,
    "returned": 0,
    "filtered": 0,
    "truncated": false,
    "content_truncated_count": 0
  },
  "warnings": ["语义导航不可用；回退到搜索"],
  "error": {
    "code": "NAVIGATION_UNAVAILABLE",
    "message": "gopls 在此工作区不可用或失败",
    "retryable": true
  }
}
```

## 结果类型

### 搜索结果 (Search result)

```json
{
  "kind": "match",
  "file": "internal/user/repository.go",
  "line": 12,
  "column": 6,
  "coordinate_system": "1-based-line-column",
  "score": 0.94,
  "source": "rg",
  "symbol": "UserRepository",
  "snippet": "type UserRepository interface {",
  "context": [
    "type UserRepository interface {",
    "    GetByID(ctx context.Context, id int64) (*User, error)",
    "}"
  ]
}
```

### 大纲结果 (Outline result)

```json
{
  "kind": "symbol",
  "file": "internal/user/repository.go",
  "name": "UserRepository",
  "symbol_kind": "interface",
  "line": 12,
  "column": 6,
  "end_line": 18,
  "coordinate_system": "1-based-line-column",
  "children": []
}
```

### 导航结果 (Navigation result)

```json
{
  "kind": "location",
  "file": "internal/user/postgres_repository.go",
  "line": 27,
  "column": 6,
  "coordinate_system": "1-based-line-column",
  "symbol": "PostgresUserRepository",
  "relation": "implementation",
  "source": "gopls",
  "confidence": "high"
}
```

### 文件计数结果 (File count result)

当 `search` 或 `find-symbol` 使用 `--count-only` 时，结果为 `kind: "file_count"` 记录，按命中次数降序排列：

```json
{
  "kind": "file_count",
  "file": "internal/user/repository.go",
  "count": 42,
  "source": "rg"
}
```

### 过滤结果核算 (Filtered result accounting)

命令应避免在 `results` 中返回嘈杂的被过滤记录，但应公开汇总核算。`pushdown_excludes` 是传递给底层引擎的由清洗器衍生的 glob 排除项数量；当下推（pushdown）起作用时，一些噪声文件永远不会出现在 `total_raw` 或 `filtered` 中。

```json
{
  "stats": {
    "total_raw": 128,
    "returned": 20,
    "filtered": 74,
    "truncated": true,
    "pushdown_excludes": 18,
    "content_truncated_count": 0,
    "content_unavailable_count": 0,
    "filter_reasons": {
      "generated": 43,
      "vendor": 18,
      "dependency": 13
    }
  },
  "warnings": [
    "结果已在 20 条条目处截断。",
    "过滤了 43 个生成的匹配项和 18 个 vendor 匹配项。"
  ]
}
```

## 动作 (Actions)

### `doctor`

`query` 字段：

```json
{
  "cwd": "/repo",
  "overall_status": "good"
}
```

`overall_status` 取值：
- `good`: 所有必需工具可用，无显著降级警告。
- `degraded`: 必需工具可用，但可选工具缺失（如 ast-grep、gopls）或 gopls 索引异常。
- `unusable`: 必需工具（rg）缺失，基本搜索不可用。

`results` 包含 `kind: "tool"` 记录：

```json
{
  "kind": "tool",
  "name": "rg",
  "available": true,
  "required": true,
  "command": ["/path/to/rg"],
  "path": "/path/to/rg",
  "purpose": "正则和字面量搜索"
}
```

### `lsp-start`

`query` 字段：

```json
{
  "paths": ["/repo/server", "/repo/api"],
  "cwd": "/repo/server"
}
```

`results` 包含 `kind: "lsp-daemon"` 记录：

```json
{
  "kind": "lsp-daemon",
  "input_path": "/repo/server",
  "root": "/repo/server",
  "language": "go",
  "server": "gopls",
  "workspace_id": "abc123",
  "socket": "/tmp/code-nav-501/lsp/gopls/abc123.sock",
  "pid": 12345,
  "daemon_reused": false,
  "healthy": true
}
```

部分失败时，失败项带 `status` 字段：

```json
{
  "kind": "lsp-daemon",
  "input_path": "/repo/frontend",
  "language": "unknown",
  "status": "skipped",
  "reason": "no supported language marker found"
}
```

### `lsp-status`

`query` 字段：

```json
{
  "paths": [],
  "cwd": "/repo"
}
```

`results` 包含 `kind: "lsp-daemon"` 记录：

```json
{
  "kind": "lsp-daemon",
  "root": "/repo/server",
  "language": "go",
  "server": "gopls",
  "workspace_id": "abc123",
  "socket": "/tmp/code-nav-501/lsp/gopls/abc123.sock",
  "pid": 12345,
  "pid_alive": true,
  "socket_exists": true,
  "healthy": true,
  "started_at": 1710000000,
  "last_used_at": 1710000300
}
```

### `lsp-stop`

`query` 字段：

```json
{
  "paths": ["/repo/server"],
  "cwd": "/repo"
}
```

`results` 包含 `kind: "lsp-daemon"` 记录：

```json
{
  "kind": "lsp-daemon",
  "root": "/repo/server",
  "server": "gopls",
  "pid": 12345,
  "stopped": true
}
```

### `search`

`query` 字段：

```json
{
  "text": "UserRepository",
  "pattern": "class $$$",
  "patterns": ["class $$$"],
  "path": ".",
  "paths": ["repo1", "repo2"],
  "mode": "regex",
  "normalized_from": "UserRepo\\|UserService",
  "lang": null,
  "max_results": 20,
  "include_content": false,
  "effective_include_content": false,
  "include_generated": false,
  "max_content_chars": 8000,
  "cwd": "/actual/cwd",
  "root": "/resolved/root",
  "input_path": "biz/",
  "resolved_path": "/repo/trade_order/biz",
  "path_resolution": "cwd-relative",
  "no_snippet": false
}
```

- `paths`: 当 `--path` 指定多次时，列出所有搜索路径。
- `normalized_from`: 当正则交替从 BRE 风格 `\|` 归一化为 ERE 风格 `|` 时，记录原始输入。
- `include_generated`: 默认 `false`，`search` / `find-symbol` 排除生成目录（如 `kitex_gen/`）和生成文件模式（如 `*.pb.go`）；传 `--include-generated` 置为 `true` 时放开这些生成代码的匹配（内置排除目录与 `.agentignore` 仍然生效）。

`results` 应包含按排名排序的 `kind: "match"` 记录。对于 `mode: "ast"`，结果使用 `source: "ast-grep"`，包括 `language`，并可能包括来自 ast-grep JSON 输出的 `meta_variables`（**默认隐藏**，仅在附加 `--include-meta` 参数时返回，通常仅用于调试 AST 模式）。如果使用了 `--include-content` 参数（对于 AST `types`, `classes`, `interfaces` 预设默认为 true），则返回记录会新增以下字段：
- `content`: 节点或行的内容（如果过长可能被截断）。
- `content_scope`: 标明内容的粒度，`ast-node` 表示完整 AST 节点，`line` 表示 rg 匹配行，未返回 `content` 时没有该字段。
- `content_truncated`: 布尔值，如果 `content` 被截断则为 true，此时可能需要后续使用 Read。
- `content_chars` / `content_total_chars`: 当前截断后的长度和总长度。
- `context`: 周围行的数组（当包含 `content` 时，此字段会被自动清空以避免上下文冗余，仅保留 `snippet` 作为简短预览）。

`search --mode ast --preset <preset>` 会将预设扩展为底层的 ast-grep 模式，其中：
- `query.patterns` 包含所有展开后的模式列表。

支持的 AST 预设包括：
- **Python**: `functions`, `classes`, `async-functions`, `imports`, `calls`
- **Go**: `functions`, `types`, `interfaces`
- **JS/TS**: 请参阅 `constants.py` 中的具体实现

### `find-symbol`

`find-symbol <name>` 是推荐的符号发现工具。在底层，它是 `search --mode symbol` 的便捷包装器。作为面向 Agent 的公共契约，应优先使用 `find-symbol` 而非手动传入 `--mode symbol`，以保持意图收敛。它是有意采用的启发式方法，在需要精确度时应随后使用 `definition-at` 或文件读取。

与 `search` 一致，`find-symbol` 默认排除生成目录和生成文件模式，`query.include_generated` 反映当前状态；传 `--include-generated` 可把 `kitex_gen/` 等生成代码重新纳入候选。

### `outline-file`

`query` 字段：

```json
{
  "file": "internal/user/repository.go",
  "cwd": "/actual/cwd",
  "root": "/resolved/root",
  "input_file": "pkg/foo.go",
  "resolved_file": "/repo/pkg/foo.go",
  "path_resolution": "cwd-relative"
}
```

`results` 应包含按源顺序排列的顶层 `kind: "symbol"` 记录。对于 Go，`query.engine` 应为 `"ast-grep"`，结果包括解析器支持的 `end_line`，并且分组声明可能会暴露子符号。Go 的 `symbol_kind` 值包括 `function`, `method`, `interface`, `struct`, `type_alias`, `type`, `const`, `var`, `const_group`, `var_group` 和 `type_group`。正则回退是降级的，必须显式开启。

### `read-symbol`

`read-symbol <file> <name>` 把「`outline-file` 看范围 → `Read` 取行」两跳并成一跳：在单文件内按名定位符号并返回完整实现体。底层复用 `outline-file` 的 ast-grep 大纲树（扁平化后按 `name` 过滤）和内容提取原语。支持语言：go, python, javascript, typescript。

`query` 字段：

```json
{
  "cwd": "/actual/cwd",
  "root": "/resolved/root",
  "file": "internal/user/repository.go",
  "name": "UserRepository",
  "lang": "go",
  "kind": null,
  "line": null,
  "path_resolution": "cwd-relative",
  "engine": "ast-grep"
}
```

`results` 是 `kind: "symbol"` 记录，形状与 outline 结果一致，并附带 `content`/`content_scope`（恒为 `ast-node`）/`content_truncated`/`content_chars`/`content_total_chars`：

```json
{
  "kind": "symbol",
  "file": "internal/user/repository.go",
  "name": "UserRepository",
  "symbol_kind": "interface",
  "line": 12,
  "column": 6,
  "end_line": 18,
  "coordinate_system": "1-based-line-column",
  "source": "ast-grep",
  "content": "type UserRepository interface {\n    GetByID(...) (*User, error)\n}",
  "content_scope": "ast-node",
  "content_truncated": false,
  "content_chars": 64,
  "content_total_chars": 64
}
```

消歧与计数规则：
- 命中多个同名符号时**全部返回**，并在 `warnings` 追加 `ambiguous: N candidates ...`，由调用方用 `--kind`/`--line` 收敛；绝不静默取第一个。
- `--kind` 先按 `symbol_kind` 过滤；若过滤后为空则忽略该过滤（保留全部候选）。
- `--line <n>` 仅在仍有多个候选时生效，按 `line` 最近匹配收敛到 1 个。
- `stats.total_raw` 为候选数，`stats.returned` 为返回数，`content_truncated_count` / `content_unavailable_count` 反映内容附着结果。
- 未命中返回 `ok=false` + `SYMBOL_NOT_FOUND`（退出码 2）；语言不受支持返回 `UNSUPPORTED_LANGUAGE`；文件不存在返回 `FILE_READ_FAILED`。

### `definition-at`

`query` 字段：

```json
{
  "file": "internal/user/service.go",
  "line": 42,
  "column": 18,
  "coordinate_system": "1-based-line-column",
  "cwd": "/actual/process/cwd",
  "root": "/resolved/root",
  "input_location": "pkg/foo.go:10:1",
  "input_file": "pkg/foo.go",
  "resolved_file": "/repo/server/pkg/foo.go",
  "path_resolution": "explicit-root",
  "engine": "gopls",
  "engine_mode": "daemon",
  "workspace_id": "abc123",
  "socket": "/tmp/code-nav-501/lsp/gopls/abc123.sock",
  "daemon_reused": true,
  "original_column": 1,
  "column_adjusted": true,
  "column_adjust_reason": "go-declaration-name",
  "column_adjust_symbol": "CheckReservedAmountForPostOrder",
  "gopls_suppressed_stderr_count": 1
}
```

`results` 应包含 `relation: "definition"` 的 `kind: "location"` 记录。

### `implementors-at`

当调用者认为光标位置是接口、类型或接口方法 token 时，`implementors-at <file>:<line>:<column>` 是 Go/LSP 实现查找的更安全别名。它将 `query.intent` 设置为 `interface-implementors` 并返回 `relation: "implementation"` 的位置。

### `implementation-at`

与 `definition-at` 的查询形状相同，外加一个可选的 `intent` 字段：

```json
{
  "intent": "lsp"
}
```

允许的意图（intent）值：

- `lsp`: 原始语言服务器实现语义。
- `interface-implementors`: 调用者认为该位置是接口/类型，并想要具体的实现者。
- `method-implementations`: 调用者认为该位置是接口/抽象方法，并想要具体的方法实现。
- `unknown`: 调用者不确定；实现结果应包含警告。

`results` 应包含 `relation: "implementation"` 的 `kind: "location"` 记录。该关系意味着“该位置符号的实现”；它不一定意味着任意光标位置的“函数体实现”。

### `references-at`

与 `definition-at` 的查询形状相同，外加：

```json
{
  "include_declaration": false
}
```

`results` 应包含 `relation: "reference"` 的 `kind: "location"` 记录。Go 文件可以使用 `gopls references`；其他语言目前返回结构化回退。

## gopls daemon 元数据

Go 语义导航使用 root 级持久化 `gopls` daemon。先通过 `code-nav lsp start <repo>` 显式启动 daemon，navigation 根据文件路径自动匹配已注册的 root-scoped gopls daemon。`query` 中应包含 `engine: "gopls"`、`engine_mode: "daemon"`、`root`、`workspace_id`、`socket` 和 `daemon_reused`，便于 Agent 判断是否命中 daemon 复用。

默认不 lazy cold-start：如果目标文件没有匹配到已启动 daemon，返回 `LSP_NOT_STARTED` 错误码。传 `--auto-start` 可允许 navigation 自动启动 daemon。

门面不得连接到 IDE 私有的标准输入输出 `gopls` 进程，也不得在 daemon 不可用时回退到裸 per-call gopls。

## 错误码

所有错误必须结构化，不允许 Python traceback 或裸 stderr 进入 stdout。

| 错误码 | 含义 | retryable |
|---|---|---|
| `LSP_NOT_STARTED` | 没有匹配 root 的已启动 daemon | true |
| `LSP_DAEMON_UNHEALTHY` | registry 有 entry，但 health check 失败 | true |
| `LSP_START_FAILED` | lsp start 失败 | true |
| `LSP_UNSUPPORTED_LANGUAGE` | path 未识别到支持语言 | false |
| `AMBIGUOUS_ROOT` | 多 root 匹配，需 --root 或绝对路径 | false |
| `BAD_LOCATION` | location 格式错误 | false |
| `NAVIGATION_UNAVAILABLE` | gopls 已调用但无可用结果 | true |
| `RG_NOT_FOUND` | 未找到 ripgrep | false |
| `QUERY_REQUIRED` | 缺少查询字符串 | false |
| `SEARCH_TIMEOUT` | 搜索超时 | true |
| `RG_FAILED` | ripgrep 执行失败 | true |
| `FILE_READ_FAILED` | 文件读取失败 | false |
| `AST_GREP_NOT_FOUND` | 未找到 ast-grep | false |
| `SYMBOL_NOT_FOUND` | read-symbol 在文件中未找到该名称的符号 | false |
| `UNSUPPORTED_LANGUAGE` | read-symbol 不支持该语言（仅 go/python/js/ts） | false |

## 大纲支持 (Outline Support)

对于 Python，基于 parser-backed ast-grep 引擎提取，`symbol_kind` 支持：
- `function`, `async_function`
- `class`
- `method` (位于 `class` 的 `children` 内)
- `nested_function` (位于其他函数/方法的 `children` 内)
