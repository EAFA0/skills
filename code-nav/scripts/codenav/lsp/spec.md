# lsp/ 模块规格

## 模块职责

`codenav.lsp` 提供通用的 LSP daemon 生命周期管理。它是语言无关的，通过 `LspConfig` 接受语言特定的 server 配置。

## 对外接口

### `lsp/manager.py`

| 类型 | 说明 |
|------|------|
| `LspDaemonManager` | LSP daemon 管理器 |

| 方法 | 说明 |
|------|------|
| `__init__(config, server_id)` | 初始化，接受 `LspConfig` 和 server 标识 |
| `ensure_daemon(root, timeout) -> (socket, meta, warnings)` | 确保 daemon 存在，返回 socket 路径 |
| `stop_daemon(root) -> dict` | 停止 daemon |
| `status(root) -> dict` | 查询 daemon 状态 |
| `health_check(socket, timeout) -> bool` | 健康检查 |
| `remote_arg(socket) -> str` | 构造 `-remote=unix;<socket>` 参数 |

### 辅助函数

| 函数 | 说明 |
|------|------|
| `runtime_dir() -> Path` | 运行时目录 (`/tmp/code-nav-<uid>/lsp/` 或 `$XDG_RUNTIME_DIR/code-nav/lsp/`) |
| `workspace_id(root) -> str` | 工作区 ID (SHA1 前 16 位) |

## 关键内部组件

- **状态文件**: `<runtime_dir>/<server_id>/<workspace_id>.{sock,pid,lock,json}`
- **锁机制**: `fcntl.flock` 文件锁防止并发启动
- **健康检查**: 通过 `gopls -remote=unix;<socket> version` 验证 daemon 可用
- **过期清理**: 检测 pid 存活和 socket 健康，自动清理过期状态

## 数据流

```text
ensure_daemon(root, timeout)
  → 计算 workspace_id
  → 获取文件锁
  → 检查已有 daemon (pid 存活 + socket 健康检查)
    → 复用: 返回 socket
    → 过期: 清理后重新启动
  → 启动新 daemon: subprocess.Popen([binary, listen_arg, ...])
  → 轮询等待 socket 就绪 (最多 timeout 秒)
  → 写入状态文件
  → 返回 socket
```

## 配置项

通过 `LspConfig` 注入：

| 字段 | 说明 | 示例 (gopls) |
|------|------|-------------|
| `binary` | server 二进制名 | `"gopls"` |
| `listen_arg_template` | 监听参数模板 | `"-listen={addr}"` |
| `listen_timeout_arg` | 超时参数名 | `"-listen.timeout"` |
| `listen_timeout_default` | 默认超时值 | `"30m"` |
| `remote_arg_template` | 远程调用参数模板 | `"-remote={addr}"` |
| `version_args` | 版本/健康检查参数 | `["version"]` |

## 错误/边界

- daemon 启动失败：返回 `None` socket + warnings
- daemon 启动超时：返回 `None` socket + timeout warning
- daemon 中途退出：检测 `proc.poll()` 非 None，清理状态文件
- 并发安全：`fcntl.flock` 保证同一 workspace 只有一个启动流程

## 相关测试

- `tests/test_gopls.py`: daemon 启动/复用/超时/过期清理
