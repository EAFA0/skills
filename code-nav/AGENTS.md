# code-nav 项目核心索引 (Developer & Agent Index)

## 项目现状

- **架构状态**: v0.1.0 — 分层插件架构已落地，LSP 生命周期管理已稳定，支持安装为 Python CLI tool
- **部署形态**: Python CLI 工具，通过 `pyproject.toml` 安装为 `code-nav` 命令；`scripts/code-nav` 保留为兼容入口，打包为 Skill zip 分发
- **主要语言**: Python 3.9+（核心逻辑）、Go（被分析的目标语言）
- **核心依赖**: ripgrep (`rg`)、ast-grep (`sg`/`ast-grep`)、gopls (Go LSP)
- **目标用户**: AI Agent（非人类），JSON 为默认输出格式

## 核心文档索引

| 文档                                                             | 用途                      | 读者         |
| -------------------------------------------------------------- | ----------------------- | ---------- |
| [SKILL.md](SKILL.md)                                           | Skill 定义与 Agent 使用契约    | Agent      |
| [docs/README.md](docs/README.md)                               | 文档总览入口                  | RD / Agent |
| [docs/design/architecture.md](docs/design/architecture.md)     | 系统全景图、分层架构、数据流          | RD         |
| [docs/dev/code-structure.md](docs/dev/code-structure.md)       | 代码目录职责、命名约定、模块边界        | RD / Agent |
| [docs/dev/testing.md](docs/dev/testing.md)                     | 测试命令、分层测试、回归流程          | RD         |
| [references/output-schema.md](references/output-schema.md)     | JSON 信封与结果类型规范          | Agent / RD |
| [references/ignore-rules.md](references/ignore-rules.md)       | 路径过滤与 `.agentignore` 规则 | Agent / RD |
| [references/lsp-lifecycle.md](references/lsp-lifecycle.md)     | LSP 语义导航生命周期、错误码、按需启用 | Agent / RD |
| [references/tool-setup.md](references/tool-setup.md)           | 环境准备与工具安装               | RD         |
| [references/troubleshooting.md](references/troubleshooting.md) | 常见故障排除                  | RD / Agent |
| [references/test-plan.md](references/test-plan.md)             | 回归测试检查清单                | RD         |
| [references/maintenance.md](references/maintenance.md)         | 维护决策与重审条件                | RD         |
| [pyproject.toml](pyproject.toml)                               | Python package 元数据与 CLI 入口 | RD         |

## AI 协作文档索引

| 路径                                                               | 用途                  | 维护时机        |
| ---------------------------------------------------------------- | ------------------- | ----------- |
| [ai-docs/README.md](ai-docs/README.md)                           | AI 产物目录路由与维护规则      | 新增 AI 产物类型时 |
| [ai-docs/code\_maps/](ai-docs/code_maps/)                        | 核心链路定位图（给 Agent 使用） | 修改核心链路后     |

## 模块规格索引

| 模块            | 路径                                                           | 职责                                                 |
| ------------- | ------------------------------------------------------------ | -------------------------------------------------- |
| **core**      | [scripts/codenav/core/](scripts/codenav/core/)               | 统一数据模型 (`Query`, `EngineResponse`)、输出层、路径工具        |
| **engines**   | [scripts/codenav/engines/](scripts/codenav/engines/)         | 搜索/导航/大纲引擎实现 + 抽象基类；所有引擎统一 `execute(Query) -> EngineResponse` 契约 |
| **languages** | [scripts/codenav/languages/](scripts/codenav/languages/)     | 语言插件层：`LanguageProvider` 抽象 + Go 实现                |
| **lsp**       | [scripts/codenav/lsp/](scripts/codenav/lsp/)                 | 通用 LSP daemon 生命周期管理、注册表、多 root 路由              |
| **cli**       | [scripts/codenav/cli/](scripts/codenav/cli/)                 | CLI 参数定义 (`main.py`) + 命令 dispatch (`commands.py`) |
| **parsers**   | [scripts/codenav/parsers.py](scripts/codenav/parsers.py)     | 位置解析、语言检测、符号推断                                     |
| **filters**   | [scripts/codenav/filters.py](scripts/codenav/filters.py)     | `.agentignore`、路径过滤、评分                             |
| **constants** | [scripts/codenav/constants.py](scripts/codenav/constants.py) | 全局常量、AST 规则、预设、语言映射                                |

## 关键代码入口

| 入口          | 路径                                                                                   | 说明                                                  |
| ----------- | ------------------------------------------------------------------------------------ | --------------------------------------------------- |
| 安装入口        | [pyproject.toml](pyproject.toml)                                                     | `code-nav = codenav.cli.main:main`                  |
| 兼容入口脚本      | [scripts/code-nav](scripts/code-nav)                                                 | `from codenav.cli.main import main`                 |
| CLI 参数定义    | [scripts/codenav/cli/main.py](scripts/codenav/cli/main.py)                           | `build_parser()` + `main()`                         |
| 命令 dispatch | [scripts/codenav/cli/commands.py](scripts/codenav/cli/commands.py)                   | `handle_search`, `handle_navigation` 等              |
| 引擎抽象        | [scripts/codenav/engines/base.py](scripts/codenav/engines/base.py)                   | `SearchEngine`, `NavigationEngine`, `OutlineEngine` |
| 搜索-ripgrep   | [scripts/codenav/engines/ripgrep.py](scripts/codenav/engines/ripgrep.py)             | `RipgrepSearchEngine` — 正则/字面量/符号搜索             |
| 搜索-ast-grep  | [scripts/codenav/engines/astgrep.py](scripts/codenav/engines/astgrep.py)             | `AstGrepSearchEngine` — AST 模式搜索                   |
| 大纲引擎       | [scripts/codenav/engines/outline.py](scripts/codenav/engines/outline.py)             | `FileOutlineEngine` — 文件结构大纲                     |
| 按名取体引擎    | [scripts/codenav/engines/readsymbol.py](scripts/codenav/engines/readsymbol.py)       | `ReadSymbolEngine` — 单文件按符号名取完整实现体        |
| 数据模型        | [scripts/codenav/core/models.py](scripts/codenav/core/models.py)                     | `Query`, `EngineResponse`, `Location`, `Stats`      |
| 统一输出        | [scripts/codenav/core/output.py](scripts/codenav/core/output.py)                     | `print_output()`                                    |
| Go 语言插件     | [scripts/codenav/languages/go/provider.py](scripts/codenav/languages/go/provider.py) | `GoProvider`                                        |
| Go LSP 导航   | [scripts/codenav/languages/go/lsp.py](scripts/codenav/languages/go/lsp.py)           | `GoplsNavigationEngine`                             |
| Go 列号调整    | [scripts/codenav/languages/go/columns.py](scripts/codenav/languages/go/columns.py)   | column adjustment                                   |
| LSP daemon  | [scripts/codenav/lsp/manager.py](scripts/codenav/lsp/manager.py)                     | `LspDaemonManager`                                  |
| LSP registry | [scripts/codenav/lsp/registry.py](scripts/codenav/lsp/registry.py)                   | `LspRegistry` — daemon 注册与持久化                    |
| LSP routing  | [scripts/codenav/lsp/routing.py](scripts/codenav/lsp/routing.py)                     | `LspRouter` — 多 root 最长前缀匹配                      |
| 冒烟测试        | [scripts/dev\_smoke.py](scripts/dev_smoke.py)                                        | 自举回归测试                                              |
| 单元测试        | [tests/](tests/)                                                                     | pytest 测试套件                                         |

## Agent 开发约束

### 1. 输出契约

- 所有引擎必须通过 `print_output()` 输出，接受 `EngineResponse` 或 legacy dict。
- JSON 是默认格式；`--format text|files|tree` 为可选人类可读格式。
- `--no-snippet` 全局策略由 `print_output` 统一应用。

### 2. 路径解析

- 所有路径必须通过 `core/pathutils.py` 的 `resolve_path()` 解析，以 `--root` 为基准。
- 禁止使用 `Path.cwd()` 作为隐式根目录。

### 3. 引擎接口

- 新引擎必须实现 `engines/base.py` 中的抽象基类。
- 引擎返回 `EngineResponse`，不直接调用 `print_output`（CLI 层负责输出）。

### 4. 语言扩展

- 添加新语言：在 `languages/` 下新建目录，实现 `LanguageProvider`。
- 在 `languages/registry.py` 中注册。
- Go 专属逻辑不得散落到 `parsers.py`、`outline.py`、`constants.py` 中。

### 5. LSP daemon

- 所有 LSP 调用必须通过 `lsp/manager.py` 的 `LspDaemonManager`。
- 禁止裸 `gopls definition|implementation|references ...` 调用。
- 禁止连接 IDE 私有的 stdio gopls 进程。

### 6. 测试

- 修改核心逻辑后运行 `dev_smoke.py`。
- 修改引擎后运行 `pytest tests/`。
- 打包前运行 `scripts/package.sh`；脚本会执行冒烟检查并验证 zip 内容。
- 每次功能迭代 & 问题修复都需要添加对应的测试代码避免问题反复。

### 7. 文档防腐

- 修改核心链路后同步更新 `ai-docs/code_maps/` 或对应设计文档。
- 新增/修改命令后更新 `SKILL.md` 和 `references/output-schema.md`。
- 重大架构变更记录到 `references/maintenance.md`。
