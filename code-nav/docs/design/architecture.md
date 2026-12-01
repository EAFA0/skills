# code-nav 系统架构

## 全景图

```text
┌─────────────────────────────────────────────────────────┐
│                      AI Agent                           │
│  调用: code-nav search|find-symbol|outline-file|...     │
└─────────────────────┬───────────────────────────────────┘
                      │ JSON (默认) / text / files / tree
┌─────────────────────▼───────────────────────────────────┐
│                  CLI Layer (cli/)                        │
│  ┌──────────────┐  ┌──────────────────────────────────┐ │
│  │ main.py      │  │ commands.py                      │ │
│  │ build_parser │  │ handle_search / handle_navigation │ │
│  │ + main()     │  │ handle_outline / handle_doctor    │ │
│  └──────────────┘  └───────────┬──────────────────────┘ │
└────────────────────────────────┼────────────────────────┘
                                 │ Query → EngineResponse
┌────────────────────────────────┼────────────────────────┐
│                        Core Layer (core/)               │
│  ┌──────────┐  ┌──────────┐  ┌──────────────────────┐  │
│  │ models   │  │ output   │  │ pathutils            │  │
│  │ Query    │  │ print_   │  │ resolve_path         │  │
│  │ EngineRsp│  │ output() │  │ rel_path / repo_root │  │
│  └──────────┘  └──────────┘  └──────────────────────┘  │
└─────────────────────────────────────────────────────────┘
                                 │
┌────────────────────────────────┼────────────────────────┐
│                      Engine Layer (engines/)            │
│  ┌──────────────┐  ┌──────────┐  ┌──────────────────┐  │
│  │ base.py      │  │ ripgrep  │  │ astgrep          │  │
│  │ SearchEngine │  │ run_rg() │  │ run_ast_grep()   │  │
│  │ NavigationEng│  └──────────┘  └──────────────────┘  │
│  │ OutlineEngine│  ┌──────────┐  ┌──────────────────┐  │
│  └──────────────┘  │ outline  │  │ extract          │  │
│                    │ outline_ │  │ enrich_locations  │  │
│                    │ file()   │  │ _with_content()  │  │
│                    └──────────┘  └──────────────────┘  │
└─────────────────────────────────────────────────────────┘
                                 │
┌────────────────────────────────┼────────────────────────┐
│                   Language Plugin Layer (languages/)     │
│  ┌──────────────────────────────────────────────────┐   │
│  │ base.py: LanguageProvider (ABC) + LspConfig       │   │
│  │ registry.py: LanguageRegistry (单例)              │   │
│  └──────────────────────────────────────────────────┘   │
│  ┌────────────────────┐  ┌──────────┐  ┌─────────────┐ │
│  │ go/                │  │ python/  │  │ typescript/  │ │
│  │ ├── provider.py    │  │ (规划中) │  │ (规划中)     │ │
│  │ └── lsp.py         │  │          │  │              │ │
│  └────────┬───────────┘  └──────────┘  └─────────────┘ │
└───────────┼─────────────────────────────────────────────┘
            │
┌───────────▼─────────────────────────────────────────────┐
│                   LSP Daemon Layer (lsp/)                │
│  ┌──────────────────────────────────────────────────┐   │
│  │ manager.py: LspDaemonManager                      │   │
│  │ - socket/pid/lock/health 生命周期                  │   │
│  │ - 通用，接受 LspConfig (从 LanguageProvider 获取)  │   │
│  ├──────────────────────────────────────────────────┤   │
│  │ registry.py: LspRegistry                          │   │
│  │ - daemon 注册、持久化、查询                         │   │
│  ├──────────────────────────────────────────────────┤   │
│  │ routing.py: LspRouter                             │   │
│  │ - 多 root 最长前缀匹配、消歧                         │   │
│  └──────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
            │
┌───────────▼─────────────────────────────────────────────┐
│                   External Tools                         │
│  ┌──────────┐  ┌──────────┐  ┌──────────────────────┐  │
│  │ ripgrep  │  │ ast-grep │  │ gopls (Go LSP)       │  │
│  │ (rg)     │  │ (sg)     │  │ -remote=unix:<sock>  │  │
│  └──────────┘  └──────────┘  └──────────────────────┘  │
└─────────────────────────────────────────────────────────┘
```

## 分层职责

### CLI Layer (`cli/`)
- **职责**: 参数解析、命令 dispatch、输出格式化
- **不负责**: 任何业务逻辑、引擎调用细节
- **输入**: `sys.argv` → `argparse.Namespace`
- **输出**: `print_output(EngineResponse, args)` → stdout

### Core Layer (`core/`)
- **职责**: 统一数据模型、输出策略、路径解析
- **关键类型**: `Query`, `EngineResponse`, `Location`, `Stats`, `ErrorInfo`
- **关键函数**: `print_output()`, `resolve_path()`

### Engine Layer (`engines/`)
- **职责**: 搜索/导航/大纲的具体实现
- **契约**: 所有引擎实现 `BaseEngine` 子类，返回 `EngineResponse`
- **不负责**: 输出格式化（由 CLI 层处理）

### Language Plugin Layer (`languages/`)
- **职责**: 语言特定能力（AST 规则、符号分类、LSP 配置）
- **契约**: 每种语言实现 `LanguageProvider`，通过 `LanguageRegistry` 注册
- **扩展点**: 添加新语言只需新建 `languages/<lang>/` 目录

### LSP Daemon Layer (`lsp/`)
- **职责**: 通用 LSP server 进程生命周期管理
- **契约**: `LspDaemonManager(config, server_id)` — 语言无关

## 数据流

### 搜索流程
```text
Agent → code-nav search "pattern" --path .
  → CLI: handle_search(args)
    → ripgrep.run_rg(args) 或 astgrep.run_ast_grep(args)
      → 调用外部 rg/sg 进程
      → 后置过滤 (filters.py)
      → 构造 EngineResponse
    → print_output(response, args)
  → stdout: JSON envelope
```

### 语义导航流程
```text
Agent → code-nav definition-at file.go:42:18
  → CLI: handle_navigation(args, "definition-at", "definition")
    → Query.from_args(args)
    → LanguageRegistry.detect(path) → GoProvider
    → LspRouter.resolve(file, root) → 匹配已注册 daemon
    → GoplsNavigationEngine.execute(query)
      → LspDaemonManager.ensure_daemon(root)
        → 复用或启动 gopls daemon
      → subprocess: gopls -remote=unix:<sock> definition file.go:42:18
      → 解析 gopls 输出 → Location 列表
      → 去重、过滤、构造 EngineResponse
    → print_output(response, args)
  → stdout: JSON envelope
```

### 大纲流程
```text
Agent → code-nav outline-file path/to/file.go
  → CLI: handle_outline(args)
    → outline.outline_file(args)
      → 检测语言 → 获取 AST 规则
      → ast-grep scan (优先) 或 regex fallback
      → 构造 EngineResponse
    → print_output(response, args)
  → stdout: JSON envelope
```

## 关键设计决策

1. **JSON 默认输出**: Agent 专用工具，不要求 `--json` 标志
2. **1-based 坐标**: 所有公开坐标从 1 开始，LSP 0-based 转换在适配器内部
3. **Daemon 复用**: gopls 按 `--root` 持久化复用，禁止裸 per-call 调用
4. **下推过滤**: 路径排除尽可能下推到 `rg --glob` / `ast-grep --globs`，Python 后置过滤为安全网
5. **语言插件化**: Go 逻辑集中在 `languages/go/`，添加语言不修改核心引擎
6. **Fail Fast**: 导航不可用时返回结构化错误，不回退到不可靠的替代方案
