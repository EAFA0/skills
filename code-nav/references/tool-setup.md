# code-nav 工具安装

当新的 Agent 会话需要验证本地环境时，请首先运行此命令：

```bash
code-nav doctor
```

`doctor` 会返回有效工具解析的 JSON。

## 安装 code-nav

code-nav 是标准 Python package，可从 skill 目录直接安装为 CLI 工具：

```bash
python3 -m pip install /path/to/SKILLS/code-nav
```

或在支持 `uv` 的环境中作为 tool 安装：

```bash
uv tool install /path/to/SKILLS/code-nav
```

安装完成后，Agent 直接调用 `code-nav`，不需要拼接 `SKILLS/code-nav/scripts/code-nav`。兼容入口仍保留，供未安装环境临时使用：

```bash
SKILLS/code-nav/scripts/code-nav doctor
python3 -m codenav doctor
```

## 核心搜索所需

- `rg` / ripgrep: `search` 的正则（regex）和字面量（literal）模式所需。

## AST 搜索所需

以下工具之一必须可用：

1. `sg`
2. `ast-grep`
3. `uv`：允许回退执行：

```bash
uv tool run --from ast-grep-cli sg
```

门面（facade）按此顺序检查。要强制使用特定命令，请设置：

```bash
CODE_NAV_AST_GREP="/path/to/sg"
```

## Go 语义导航所需

- `gopls`: 可选，但对于 Go `definition-at`、`implementors-at`、`implementation-at` 和 `references-at` 是必需的。

先用 `code-nav lsp start <repo>` 按项目 root 显式创建或复用由 `code-nav` 管理的 unix-socket `gopls` daemon；导航命令默认不会自动启动 daemon，未启动时返回 `LSP_NOT_STARTED`。只有调用方显式传入 `--auto-start` 时才允许自动启动。相同 `--root` 复用同一个 daemon，不同 `--root` 使用不同 socket；daemon 空闲超时当前为 30 分钟。

不要连接到 IDE 私有的标准输入输出 `gopls` 进程，也不要在导航命令中回退到裸 `gopls definition|implementation|references ...`。

## 验证辅助环境

如果需要进行自定义验证或单元测试（如运行 `dev_smoke.py`），请确保在拥有相关 Python 依赖的环境中执行。推荐使用 `uv` 管理依赖环境。
