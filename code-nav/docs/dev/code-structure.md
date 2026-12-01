# code-nav 代码结构约束

## 目录职责

```text
scripts/
├── code-nav                  # CLI 入口脚本 (shebang + from codenav.cli.main import main)
├── dev_smoke.py              # 自举冒烟测试
└── codenav/                  # Python 包
    ├── __init__.py
    ├── cli.py                # 向后兼容委托 → cli/main.py
    ├── constants.py           # 全局常量 (COORD, DEFAULT_*, BUILTIN_EXCLUDES, AST 规则)
    ├── parsers.py             # 位置解析、语言检测、符号推断
    ├── filters.py             # .agentignore、路径过滤、评分
    ├── utils.py               # 向后兼容委托 → core/
    │
    ├── core/                  # ★ 统一数据模型与输出
    │   ├── models.py          # Query, EngineResponse, Location, Stats, ErrorInfo
    │   ├── output.py          # print_output() — 统一输出入口
    │   └── pathutils.py       # resolve_path, rel_path, repo_root
    │
    ├── engines/               # 搜索引擎实现
    │   ├── base.py            # SearchEngine, NavigationEngine, OutlineEngine (ABC)
    │   ├── ripgrep.py         # rg 文本搜索
    │   ├── astgrep.py         # ast-grep AST 搜索
    │   ├── outline.py         # 文件大纲 (ast-grep + regex fallback)
    │   ├── extract.py         # AST 节点内容提取
    │   ├── gopls.py           # Go LSP 导航 (legacy, 主流程已迁移至 languages/go/lsp.py)
    │   └── lsp_manager.py     # gopls daemon (legacy, 主流程已迁移至 lsp/manager.py)
    │
    ├── languages/             # ★ 语言插件层
    │   ├── base.py            # LanguageProvider (ABC) + LspConfig
    │   ├── registry.py        # LanguageRegistry (单例)
    │   └── go/
    │       ├── provider.py    # GoProvider — AST 规则、预设、符号分类、LSP 配置
    │       ├── lsp.py         # GoplsNavigationEngine — 实现 NavigationEngine
    │       └── columns.py     # 列号自动调整 (column adjustment)
    │
    ├── lsp/                   # ★ 通用 LSP daemon 管理
    │   ├── manager.py         # LspDaemonManager — socket/pid/lock/health
    │   ├── registry.py        # LspRegistry — daemon 注册与持久化
    │   └── routing.py         # LspRouter — 多 root 最长前缀匹配路由
    │
    └── cli/                   # ★ CLI 层
        ├── main.py            # build_parser() + main() — 参数定义
        └── commands.py        # handle_* 函数 — 薄 dispatch 层
```

## 模块边界

### 依赖方向 (自上而下)

```text
cli/ ────────────── 可以 import ─────────────→ core/, engines/, languages/, lsp/
engines/ ────────── 可以 import ─────────────→ core/, languages/, lsp/, parsers, filters
languages/ ──────── 可以 import ─────────────→ core/, lsp/, parsers, filters
lsp/ ────────────── 可以 import ─────────────→ core/
core/ ───────────── 不依赖任何内部模块
```

### 禁止的依赖

- `core/` 不得 import `engines/`, `languages/`, `lsp/`, `cli/`
- `lsp/` 不得 import `engines/`, `languages/`, `cli/`
- `engines/` 不得 import `cli/`
- `languages/` 不得 import `cli/`

## 命名约定

| 约定 | 示例 |
|------|------|
| 引擎类: `*Engine` | `GoplsNavigationEngine`, `RipgrepEngine` |
| Provider 类: `*Provider` | `GoProvider`, `PythonProvider` |
| CLI handler: `handle_*` | `handle_search`, `handle_navigation` |
| 私有函数: `_` 前缀 | `_parse_gopls_locations`, `_go_decl_kind` |
| 常量: `UPPER_SNAKE` | `DEFAULT_MAX_RESULTS`, `BUILTIN_EXCLUDES` |
| 模块文件: `snake_case` | `lsp_manager.py`, `pathutils.py` |

## 添加新功能的检查清单

### 添加新命令
1. 在 `cli/main.py` 的 `build_parser()` 中添加 `add_parser`
2. 在 `cli/commands.py` 中添加 `handle_*` 函数
3. 更新 `SKILL.md` 的命令契约部分
4. 更新 `references/output-schema.md` 的 action 定义
5. 添加 smoke test 到 `dev_smoke.py`

### 添加新语言支持
1. 创建 `languages/<lang>/provider.py`，实现 `LanguageProvider`
2. 如需 LSP 导航，创建 `languages/<lang>/lsp.py`，实现 `NavigationEngine`
3. 在 `languages/registry.py` 的 `_register_builtins()` 中注册
4. 更新 `constants.py` 的 `EXT_TO_AST_LANG` 和 `AST_PRESETS`
5. 添加测试到 `tests/`

### 添加新搜索引擎
1. 在 `engines/` 下创建新模块
2. 实现 `SearchEngine` 或 `NavigationEngine` 抽象类
3. 在 `cli/commands.py` 中添加对应的 `handle_*` dispatch
