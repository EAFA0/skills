# code-nav 故障排除

## 搜索返回结果过多

- 添加 `--path` 以缩小子树范围。
- 使用 `--mode literal` 搜索精确字符串。
- 当 Agent 只需要顶级候选目标时，降低 `--max-results`。
- 将项目特定的噪声添加到 `.agentignore`。

## 搜索未返回任何结果

- 确认 `rg` 已安装且在 PATH 中可用。
- 尝试使用更宽泛的路径或更简单的查询。
- 如果正则字符可能被意外解释，请使用 `--mode literal`。
- 检查 `.agentignore` 或内置过滤器是否排除了预期的文件。

## 大纲信息稀疏

`outline-file` 在 MVP 版本中刻意保持轻量。它提取 Go、Python、JavaScript 和 TypeScript 的常见顶层声明。对于不支持的语言，它使用通用模式，可能会遗漏符号。

## 导航失败
`definition-at` 和 `implementation-at` 对 Go 文件使用 root 级持久化 `gopls` daemon。失败时返回结构化 JSON：

- 未启动 daemon：错误码 `LSP_NOT_STARTED`（retryable），Agent 应执行 `code-nav lsp start <repo>`
- daemon 不健康：错误码 `LSP_DAEMON_UNHEALTHY`（retryable），Agent 应 stop 后重新 start
- 不会回退到裸 per-call gopls

## Go gopls 冷启动超时与依赖索引失效
- **大型工作区冷启动**：如果遇到 `gopls timed out`，可能是因为首次加载大模块。`code-nav` 的导航命令已默认将超时提高到 30s，但对于极大型的仓库，你可能需要重试并手动加上 `--timeout 60`。
- **坏的语义版本警告**：如果 gopls 执行成功返回了结果，但伴随 `modcacheState.refreshIndex: bad semantic version` 警告，这通常是由于私有 `replace` 指令造成的。虽然不会中断对你业务 `src/` 代码的导航，但它会使跨模块的生成代码（如 `kitex_gen`）的定义和引用失效。此时建议配合 `code-nav search` 进行补漏。

## 大型 Go 工作区内存占用过高

对于大型 Go 仓库，启动多个独立的 `gopls` 进程会消耗过多内存。`code-nav` 因此默认按 `--root` 复用持久化 daemon：相同 root 复用同一 socket，不同 root 隔离。若怀疑 daemon 状态异常，可删除 `/tmp/code-nav-<uid>/gopls/` 下对应状态文件后重试。

## Linux `sg` 二进制冲突
在 Linux 系统上，`/usr/bin/sg` 通常是 `util-linux` 或 `shadow` 包提供的用户组工具 (用于执行 newgrp)。**请不要为了安装 ast-grep 而误删或覆盖系统的 `/usr/bin/sg`。**
`code-nav doctor` 会执行验证，如果发现 `sg` 不是 ast-grep 二进制，会自动报告 `ast-grep` 为 available: false。推荐通过 `uv tool install ast-grep-cli` 安装，或确保 `ast-grep` 在 PATH 中的优先级高于系统的 `sg`。

