# languages/ 模块规格

## 模块职责

`codenav.languages` 提供语言插件抽象层，使 code-nav 可以按语言注册不同的 AST 规则、符号分类逻辑和 LSP 配置。当前仅实现 Go，架构预留了 Python/TypeScript 等扩展点。

## 对外接口

### `languages/base.py`

| 类型 | 说明 |
|------|------|
| `LspConfig` | LSP daemon 配置 (binary, listen/remote arg templates, timeout) |
| `LanguageProvider` (ABC) | 语言能力抽象基类 |

`LanguageProvider` 抽象方法：

| 方法 | 说明 |
|------|------|
| `language_id -> str` | 语言标识符，如 `"go"` |
| `detect(path) -> bool` | 判断是否处理该文件 |
| `get_outline_rules() -> Optional[str]` | ast-grep YAML 规则 |
| `get_ast_presets() -> dict` | AST 搜索预设 |
| `get_lsp_config() -> Optional[LspConfig]` | LSP daemon 配置 |
| `classify_symbol(text, ast_kind) -> str` | 符号分类 |
| `infer_symbol_name(line) -> Optional[str]` | 从代码行推断符号名 |

### `languages/registry.py`

| 类型 | 说明 |
|------|------|
| `LanguageRegistry` | 单例注册表。`instance()` 获取，`register(provider)` 注册，`detect(path)` 自动检测 |

### `languages/go/provider.py`

| 类型 | 说明 |
|------|------|
| `GoProvider` | Go 语言实现。提供 AST 规则、预设、符号分类、gopls 配置 |

### `languages/go/lsp.py`

| 类型 | 说明 |
|------|------|
| `GoplsNavigationEngine` | 实现 `NavigationEngine`，通过 gopls daemon 执行语义导航 |

## 关键内部组件

- `_go_decl_kind(text, ast_kind) -> str`: Go 声明类型分类（function/method/interface/struct/type_alias/const/var/group）
- `go_group_name(symbol_kind) -> str`: 分组声明名称映射
- `_infer_go_symbol(line) -> Optional[str]`: Go 符号名推断
- `_parse_gopls_locations(text, root, relation, ...)`: 解析 gopls 输出为 Location 列表

## 数据输入输出

- **输入**: `Query` 对象 (from `core/models.py`)
- **输出**: `EngineResponse` 对象
- **LSP daemon**: 通过 `LspDaemonManager` 管理，socket 路径在 `/tmp/code-nav-<uid>/lsp/gopls/`

## 配置项

| 配置 | 默认值 | 说明 |
|------|--------|------|
| `gopls` binary | `gopls` (PATH 查找) | Go LSP server |
| listen timeout | 30m | daemon 空闲超时 |
| navigation timeout | 30s | 单次导航调用超时 |

## 错误/重试/边界

| 错误码 | 说明 | 可重试 |
|--------|------|--------|
| `GOPLS_DAEMON_UNAVAILABLE` | daemon 无法启动或连接 | 是 |
| `NAVIGATION_UNAVAILABLE` | 导航不可用（非 Go 文件或无结果） | 是 |
| `BAD_LOCATION` | 位置格式错误 | 否 |
| `SYMBOL_NOT_FOUND` | 符号未找到 | 否 |
| `FILE_READ_ERROR` | 文件读取失败 | 否 |

## 相关测试

- `tests/test_gopls.py`: gopls 输出解析、daemon 逻辑
- `tests/test_parsers.py`: 符号推断、位置解析
