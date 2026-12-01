# Generic Agent Skills

通用 AI Agent Skill 仓库，目前聚焦维护 **code-nav**。

## 技能列表

| Skill | 用途 |
|-------|------|
| **code-nav** | 代码库搜索与导航（ripgrep + AST + LSP），高信号 JSON 输出 |

## 使用方式

直接复制 `code-nav` 到你的 Agent workspace 的 `skills/` 目录下即可：

```bash
cp -r code-nav ~/.agents/skills/
```

## 技能结构

`code-nav/` 包含：
- `SKILL.md` — 技能定义与使用说明
- `agents/openai.yaml` — OpenAI-compatible Agent 元数据
- `scripts/` — CLI 与核心引擎脚本
- `references/` — 参考文档与架构说明
- `tests/` — 单元测试与契约测试

## 许可

MIT
