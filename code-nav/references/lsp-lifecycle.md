# code-nav LSP 语义导航（按需启用）

> LSP 是 code-nav 的**可选高级能力**，不是默认路径。绝大多数探索任务用 `search` / `find-symbol` / `outline-file` 即可完成，这些都不依赖 LSP。仅当你需要**跨文件、带类型的精确定义/引用/实现分析**（典型是 Go 大仓库的影响面分析）时，才按本文启动 daemon。

## 何时该用、何时不该用

- **该用**：已知精确符号位置，需要语义级 `definition-at` / `references-at` / `implementors-at`，且文本搜索因同名符号/跨文件引用而不可靠。
- **不该用**：只是想发现候选位置、看文件结构、按文本/正则/AST 找声明。这些场景 LSP 没有增量价值，反而引入冷启动与构建环境依赖的风险。
- **降级优先**：如果 daemon 处于错误状态、依赖未安装（如 `go mod tidy` 未跑完）、或刚修改过代码导致符号无法解析，不要反复重试 LSP，直接回退到 `search` / `find-symbol` 并标注置信度下降。

## 生命周期管理

大型 Go 任务推荐先显式准备 daemon，再执行语义导航：

```bash
code-nav doctor
code-nav lsp start /repo/server /repo/api
code-nav lsp status
```

然后再查：

```bash
code-nav definition-at /repo/server/path/to/file.go:10:5
code-nav references-at /repo/server/path/to/file.go:10:5
```

命令契约：

- `lsp start <path...> [--timeout <n>]`：显式启动 root-scoped LSP daemon 并写入 registry。
- `lsp status [path...]`：查看已启动 daemon 状态和健康检查。
- `lsp stop [path...]`：停止指定或全部 daemon。停止后 navigation 返回 `LSP_NOT_STARTED`。

### 核心规则

1. **默认不 lazy cold-start**：`definition-at` / `implementation-at` / `implementors-at` / `references-at` 默认只在已启动的 daemon 上执行。若目标文件没有匹配到已启动 daemon，返回 `LSP_NOT_STARTED`，而不是偷偷启动 gopls。
2. **显式 escape hatch**：如需允许 navigation 自动启动 daemon，传 `--auto-start`。
3. **registry 路由**：navigation 根据文件路径自动匹配已注册的 root-scoped gopls daemon（longest-prefix match）。
4. **保留 `--root`**：多仓库场景下 `--root` 用于消歧和 fallback。

## 错误码与处理

navigation 返回结构化错误时：

```json
{"error": {"code": "LSP_NOT_STARTED", "retryable": true}}
```

下一步执行 `code-nav lsp start <repo>`，不要反复重试 definition。

```json
{"error": {"code": "LSP_DAEMON_UNHEALTHY", "retryable": true}}
```

执行 `code-nav lsp stop <repo>` 后重新 `code-nav lsp start <repo>`。

## 默认内容策略（Navigation Content）

1. **默认总有行级 preview**：所有导航结果至少包含 `snippet`（有时附带 `context`）。
2. **Type-like 默认完整结构**：`definition-at` 导航到 `class` / `struct` / `interface` / `type` 等节点时，默认自动附加完整的 AST 节点内容。
3. **函数/方法体显式读取**：`definition-at` 导航到函数/方法，或所有 `implementors-at` / `implementation-at` / `references-at` 结果，默认仅返回轻量 preview。需要完整实现体时必须显式传 `--include-content`，并受 `--max-results` 保护。

## 意图辨析：implementors-at vs implementation-at

当你已知光标位于接口/类型/接口方法上并想查找实现者时，优先用 `implementors-at`。把 `implementation-at` 视为低级 LSP 原语，使用前先定位精确 token 并识别意图：

- 光标在接口/类型名称上：很可能是请求具体的实现者 → `implementors-at`。
- 光标在接口方法上：很可能是请求具体的方法实现 → `implementors-at`。
- 光标在普通函数调用/名称上：`definition-at` 或 `references-at` 通常更合适。
- 光标在参数结构体/类型上：结果取决于语言服务器语义，可能不符合意图。

意图不明确时，先用 `find-symbol` / `outline-file` / `definition-at` / `references-at`，再考虑 `implementation-at`。

## 调用约束

Go 语义导航必须使用由 `code-nav` 管理的 root 级持久化 `gopls` daemon，通过 `gopls -remote=unix;<socket>` 调用。禁止每次导航直接执行裸 `gopls definition|implementation|references ...`；禁止连接 IDE 私有的 stdio `gopls` 进程。

## 已知限制与降级

- **gopls 冷启动**：daemon 需通过 `code-nav lsp start` 显式启动。首次加载大型 Go module 仍可能因模块索引超时，可带 `--timeout 60` 重试。
- **gopls 依赖索引失效**：若 gopls 返回结果但伴随 `modcacheState.refreshIndex: bad semantic version` 警告（通常由 go.mod 私有 `replace` 引起），则对 `kitex_gen` 等生成代码/依赖类型的引用分析可能丢失。此时降低结果置信度，并用文本/正则搜索补足证据。
- **gopls stderr 噪音**：benign lifecycle 信息（如 `session is shut down`）已自动过滤，不污染 `warnings[]`。query metadata 中的 `gopls_suppressed_stderr_count` 记录被过滤数量。
- **列号自动调整**：`file.go:line:1` 这类常见输入会自动调整到该行最可能的 identifier 位置，避免 gopls 报 `not an identifier`。query metadata 中的 `column_adjusted` / `column_adjust_reason` / `column_adjust_symbol` 记录调整详情。
- **内存占用**：相同 root 复用同一 socket，不同 root 隔离。若怀疑 daemon 状态异常，可删除 `/tmp/code-nav-<uid>/gopls/` 下对应状态文件后重试。

## 命令契约（导航）

- `definition-at <file>:<line>:<column_or_symbol> [--auto-start] [--timeout <n>] [--include-content]`
- `implementors-at <file>:<line>:<column_or_symbol> [--auto-start] [--timeout <n>] [--include-content]`
- `implementation-at <file>:<line>:<column_or_symbol> [--intent <intent>] [--auto-start] [--timeout <n>] [--include-content]`
- `references-at <file>:<line>:<column_or_symbol> [--include-declaration] [--max-results <n>] [--auto-start] [--timeout <n>] [--include-content]`
