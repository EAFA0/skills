# Generic Agent Skills

通用 AI Agent Skills 合集，可在 nanobot 或其他 OpenAI-compatible Agent 框架中直接使用。

## 技能列表

| Skill | 用途 |
|-------|------|
| **auto-fix-loop** | 自动化修复闭环：理解→测试→修复→验证→部署→回归 |
| **code-nav** | 代码库搜索与导航（ripgrep + AST + LSP），高信号 JSON 输出 |
| **context-map** | 复杂链路梳理：产出面向 AI/新人的高密度导航索引 |
| **deep-analyze** | 函数级外科手术式解剖：真值表/副作用/隐式契约 |
| **doc-system-builder** | 为标准工程文档体系重建 AGENTS.md + docs/ 结构 |
| **half-auto-dev** | 中大型需求 AI 编排：先计划→人工 Review→分阶段实现 |

## 使用方式

每个 skill 目录独立可用，直接复制到你的 Agent workspace 的 `skills/` 目录下即可：

```bash
cp -r auto-fix-loop ~/.nanobot/workspace/skills/
```

## 技能结构

每个 skill 包含：
- `SKILL.md` — 技能定义与使用说明
- `agents/openai.yaml` — OpenAI-compatible Agent 元数据
- `scripts/` — 辅助脚本（如有）
- `references/` — 参考文档（如有）
- `templates/` — 模板文件（如有）

## 兼容性

- **nanobot** (HKUDS/nanobot): 原生支持
- **Claude Code**: 通过 adapter 模式支持
- **其他 OpenAI-compatible Agent CLI**: 通过 `agents/openai.yaml` 元数据加载

## 许可

MIT
