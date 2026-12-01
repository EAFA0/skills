# Code Maps

核心链路定位图，供 AI Agent 在修改代码前查阅。

## 规划中的地图

- `search_pipeline.md`: 搜索流程 — CLI → rg/ast-grep → 过滤 → 输出
- `navigation_pipeline.md`: 语义导航流程 — CLI → LSP daemon → gopls → 解析 → 输出
- `outline_pipeline.md`: 大纲流程 — CLI → ast-grep/regex → 符号分类 → 输出
- `lsp_daemon_lifecycle.md`: LSP daemon 生命周期 — 启动/复用/健康检查/清理

## 维护规则

修改核心链路后，同步更新对应的 code_map。
