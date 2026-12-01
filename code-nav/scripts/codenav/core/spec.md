# core/ 模块规格

## 模块职责

`codenav.core` 提供 code-nav 的统一数据模型、输出策略和路径工具。它是所有其他模块的底层依赖，不依赖任何内部模块。

## 对外接口

### `core/models.py`

| 类型 | 说明 |
|------|------|
| `Query` | 引擎无关的查询描述符。`from_args(args, action)` 从 argparse 构建 |
| `Location` | 单个代码位置结果 (kind, file, line, column, snippet, context, score...) |
| `Stats` | 结果统计 (total_raw, returned, filtered, truncated, filter_reasons...) |
| `ErrorInfo` | 错误信息 (code, message, retryable) |
| `EngineResponse` | 统一引擎响应。`to_envelope()` 转为 JSON 兼容 dict |

### `core/output.py`

| 函数 | 说明 |
|------|------|
| `print_output(response, args, exit_code=0) -> int` | 统一输出入口。接受 `EngineResponse` 或 legacy dict。应用 `--no-snippet` 和 `--format` 策略 |

### `core/pathutils.py`

| 函数 | 说明 |
|------|------|
| `resolve_path(args_path, args_root=None) -> (Path, Path)` | 解析路径和根目录 |
| `rel_path(path, root) -> str` | 计算相对路径 |
| `repo_root(start) -> Path` | 检测 git 仓库根目录 |

## 关键内部组件

- `_print_json(data)`: JSON 格式输出
- `_print_text_format(data, fmt)`: text/files/tree 格式输出

## 配置项

无外部配置。所有行为由 `args` 参数控制。

## 错误/边界

- `print_output` 对非 `EngineResponse`/`dict` 输入抛出 `TypeError`
- `resolve_path` 在无 `--root` 时自动检测 git 根目录
- `rel_path` 在路径不可相对化时回退到绝对路径

## 相关测试

- `tests/test_utils.py`: 路径解析、输出格式
