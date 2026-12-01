# code-nav 测试计划

在修改 `code-nav` CLI、package 元数据或兼容入口后运行这些检查。

## 自动化全量测试

建议直接运行包含所有测试、环境检查与打包检查的自动化命令：

```bash
python3 -m py_compile SKILLS/code-nav/scripts/code-nav $(find SKILLS/code-nav/scripts/codenav -name '*.py' -type f | tr '\n' ' ')
SKILLS/code-nav/scripts/code-nav doctor
PYTHONPATH=SKILLS/code-nav/scripts python3 -m codenav version
python3 SKILLS/code-nav/scripts/dev_smoke.py
PYTHONPATH=SKILLS/code-nav/scripts uv run --no-project --with pytest pytest -q SKILLS/code-nav/tests
uv run --no-project --with PyYAML python "${TRAE_HOME:-$HOME/.trae}/skills/.system/skill-creator/scripts/quick_validate.py" SKILLS/code-nav
bash SKILLS/code-nav/scripts/package.sh
python3 - <<'PY'
import zipfile
with zipfile.ZipFile('SKILLS/code-nav.zip') as z:
    bad=[n for n in z.namelist() if '__pycache__' in n or n.endswith('.pyc')]
print(bad or 'zip clean')
raise SystemExit(1 if bad else 0)
PY
find SKILLS/code-nav -type f \( -name '*.pyc' -o -path '*/__pycache__/*' \) -print
```

## 固定装置回归 (Fixture regression)

创建一个临时代码库，包含：

- `internal/` 下的一个真实源码匹配项
- 生成文件，如 `*.pb.go`
- 依赖目录，如 `vendor/` 和 `node_modules/`
- 一个 `.agentignore` 条目
- 至少一个 Go 文件和一个 Python 文件用于 `outline-file`
- 至少一个 Go 函数模式用于 `search --mode ast --lang go`

要求断言：

- `search` 返回真实的源码结果。
- `search` 排除 vendor、dependency、generated 和 `.agentignore` 路径。
- `search.stats.pushdown_excludes` 不为零，证明清洗器规则已下推到基础引擎中。
- `search.stats.filter_reasons` 对于仍进入 Python 后置过滤的噪声匹配项可能非空；当在输出前被下推排除时，可能为空。
- `outline-file` 通过 `query.engine: "ast-grep"` 返回 Go 类型/函数/常量/变量符号。
- Go `outline-file` 为多行函数/方法声明返回 `end_line`，并为分组的 `type`、`const` 和 `var` 声明返回子符号。
- Go `outline-file` 使用特定的符号类型，如 `method`、`interface`、`struct`、`type_alias`、`const_group`、`var_group` 和 `type_group`，而不是普通声明的通用 `symbol`。
- `outline-file` 返回 Python 类/函数符号，包括通过 shebang 检测或 `--lang python` 识别出的无后缀 Python 脚本。
- `find-symbol` 为一个名称返回可能的声明。
- `search --mode ast --lang go` 返回 `source: ast-grep` 结果，并在模式暴露它时将 `$NAME` 提取到 `symbol` 中。
- `search --mode ast --preset functions --lang python` 适用于无后缀的 Python 脚本。
- `search --mode ast` 也会为目录扫描报告非零的 `pushdown_excludes`。
- 导航命令即使在语义导航不可用时也返回结构化的 JSON 信封。
- `implementors-at` 去除重复的 gopls 位置，并从实现查找中过滤掉查询位置的声明。
- Go 导航必须使用 root-scoped gopls daemon，先通过 `code-nav lsp start` 显式启动。语义命令只允许通过 `-remote=unix;<socket>` 调用；不得回退到裸 per-call gopls。
- 未启动 LSP 时 navigation 返回 `LSP_NOT_STARTED` 错误码，不 lazy cold-start。
- 传 `--auto-start` 时 navigation 允许自动启动 daemon。
- `lsp start` 能启动或复用 gopls daemon 并写入 registry。
- `lsp status` 能列出 registry 中 daemon 状态并做 health check。
- `lsp stop` 能停止 daemon 并从 registry 删除。
- gopls benign stderr（如 `session is shut down`）不进入 `warnings[]`。
- `file.go:line:1` 能自动调整到 identifier 位置，query metadata 包含 `column_adjusted` / `column_adjust_reason` / `column_adjust_symbol`。
- search/outline query metadata 包含 `cwd` / `root` / `resolved_path` / `path_resolution`。
- navigation query metadata 包含 `cwd` / `root` / `resolved_file` / `path_resolution` / `workspace_id` / `socket` / `daemon_reused`。
- `definition-at` 导航到 struct/type/class 时，结果包含 `content_scope: ast-node`。
- `definition-at` 导航到 function 时，默认无 `content`。
- `definition-at --include-content` 导航到 function 时，结果包含 `content_scope: ast-node`。
- `implementors-at` 默认不返回完整实现体，带 `--include-content` 时返回 content 并受截断控制。
- `references-at --max-results 1` 仅返回一条结果并能正确设置 `truncated: true`。

## 手动冒烟测试命令

```bash
code-nav search UserRepository --path . --max-results 5
code-nav find-symbol UserRepository --path . --max-results 5
code-nav search --mode ast --preset functions --lang go --path .
code-nav search 'func $NAME($$$) $$$' --mode ast --lang go --path .
code-nav outline-file internal/user/repository.go --lang go
code-nav definition-at internal/user/repository.go:3:6
```

未安装时可将上述 `code-nav` 替换为 `SKILLS/code-nav/scripts/code-nav`。

## Python Self-Dogfood Regression (dev_smoke.py)

为了确保 Python 适配（包含大纲层级和细分类型）稳定运行，请使用自举测试脚本：

```bash
python3 SKILLS/code-nav/scripts/dev_smoke.py --full
```

该脚本包含断言：
- `outline-file` 对 `cli/commands.py` 与 `cli/main.py` 返回 `tool_status`, `handle_doctor`, `build_parser`, `main` 等函数。
- `outline-file` 对 `engines/outline.py` 能够返回嵌套在 `outline_with_ast_grep` 下的 `build_node`（标记为 `nested_function`）。
- `search --mode ast --preset functions --lang python` 能够覆盖大部分 Python 源码。
- `search --mode ast --preset imports --lang python` 能够正常匹配。
