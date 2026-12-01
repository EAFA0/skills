# code-nav 忽略规则

`code-nav` 在向 Agent 返回结果之前会过滤掉噪声路径。过滤应在减少上下文污染的同时，保留足够的证据以说明不确定性。

## 内置排除目录

- `.git/`
- `vendor/`
- `node_modules/`
- `site-packages/`
- `.venv/`, `venv/`
- `dist/`, `build/`, `coverage/`
- `.next/`, `.turbo/`
- `__pycache__/`

## 内置生成文件模式

- `*.pb.go`
- `*_gen.go`
- `*.generated.*`
- `*_pb2.py`
- `*.min.js`, `*.min.css`
- `*.snap`
- 常见的锁定文件，如 `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `poetry.lock`

## 内置生成目录

有些生成树按目录名组织，文件名不带可识别后缀（如 Kitex 的 `k-consts.go`、`instance_services.go`），文件级 glob 抓不住，只能按目录过滤：

- `kitex_gen/`

`search` 和 `find-symbol` 默认排除这些目录及上面的生成文件模式；需要检索生成代码时加 `--include-generated` 一键重新纳入（该开关同时放开生成目录和生成文件模式，但不影响 `.agentignore` 与内置排除目录）。`outline-file` / `read-symbol` 按显式路径读取时始终可读生成代码，不受此开关影响。

## 项目级 `.agentignore`

代码库可以在检测到的仓库根目录下添加 `.agentignore`，用于补充内置集合之外的生成/依赖目录。其语法在简单情况下特意向 gitignore 靠拢：

```gitignore
# 生成的 protobuf
**/*.pb.go

# 仓库自定义的额外生成树（kitex_gen/ 已内置，无需在此重复）
hertz_gen/

# 本地依赖检出
third_party/
```

注释和空行会被忽略。以 `/` 结尾的目录模式将匹配该目录及其所有子目录。

## 报告

被过滤的条目不应出现在 `results` 中，但汇总计数应出现在 `stats.filter_reasons` 和 `warnings` 中。

**特例说明**：
为了确保 Agent 在明确需要修改或阅读测试文件/生成代码时能够正常工作，`outline-file` 命令**故意绕过**了所有的排除和忽略规则。只有 `search`、`find-symbol` 和语义导航等“面搜索”功能受上述规则限制。
