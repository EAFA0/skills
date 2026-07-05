---
name: doc-system-builder
description: 为其他项目重建标准化的工程文档体系。使用场景：需要梳理一个项目的 AGENTS.md 核心索引、docs/README.md、系统全景图、核心链路设计、数据库/存储说明、测试与部署文档、代码结构约束、ai-docs 路由、scripts 工具目录路由和 Agent 开发约束。
---

# doc-system-builder

目标：在一个已有项目中建立可持续维护的 **工程文档体系**，让人类 RD 与 AI Agent 都能快速找到系统全景、核心链路、模块规格、代码约束、AI 产物和工具脚本入口。

该 skill 不是生成泛泛 README，而是重建一套标准化的强约束文档骨架：

- `AGENTS.md`：项目核心索引与 Agent 开发约束；
- `docs/README.md`：文档总览入口；
- `docs/design/*`：系统全景、链路设计、数据/存储/数据库说明；
- `docs/dev/*`：测试、代码结构、日志、工具、Agent 协作规范；
- `docs/ops/*`：部署、运行、数据维护；
- `docs/troubleshooting/*`：排障入口；
- `ai-docs/*`：AI 生成的 code maps、deep analysis、change plans、summaries；
- `scripts/*`：可执行工具脚本索引与使用约束；
- `<module>/spec.md`：模块级职责、接口和实现边界。

## 核心原则

1. **先盘点，后落文档**：先阅读目录结构、入口文件、配置、已有 README/spec/docs，不要凭项目类型臆造架构。
2. **代码现状优先**：文档描述必须以当前代码和配置为准；未核实的点写“未核实”，不要写成事实。
3. **索引先行**：优先创建/修正 `AGENTS.md` 与 `docs/README.md`，让后续文档有路由入口。
4. **人类 + Agent 双读者**：设计文档给 RD 读，约束与索引也要能指导 AI Agent 正确改代码。
5. **分层而不过度**：小项目可以只建核心文件；大项目再拆 `design/dev/ops/troubleshooting`。不要为了套模板创建空洞文档。
6. **可点击路径**：所有代码、脚本、文档引用使用 Markdown 相对路径链接。
7. **防腐机制**：在 `AGENTS.md` 中写清：修改核心链路后，应同步更新 `ai-docs/code_maps/` 或对应设计文档。

## 工作流

### 1. 项目盘点

优先使用 `rg --files` / `find` 获取：

- 顶层目录：服务、前端、后端、worker、infra、scripts、docs、tests；
- 入口文件：main/app/server/router/controller/job/CLI；
- 配置：compose、Dockerfile、package、pyproject、go.mod、Makefile、env 示例；
- 现有文档：README、AGENTS、docs、spec、runbook；
- 工具脚本：`scripts/`、`tools/`、`bin/`、模块内 scripts；
- AI 产物：`ai-docs/`、change plans、code maps、analysis、summaries。

### 2. 决定文档骨架

默认建议骨架：

```text
AGENTS.md
docs/
  README.md
  design/
    architecture.md
    pipelines.md
    database.md          # 如有数据库/状态机
    search_and_storage.md # 如有搜索/存储/向量/缓存
  dev/
    code-structure.md
    testing.md
      logging.md           # 如项目有统一日志
  ops/
    deployment.md
    data-maintenance.md  # 如有数据维护脚本/任务
  troubleshooting/
    <topic>.md           # 只为真实高频问题创建
ai-docs/
  README.md              # ai-docs 目录路由与维护约束
  skills-index.md        # 可执行 Skills 索引
  documentation-audit.md # 文档体系梳理与治理说明
  code_maps/
    README.md
  deep_analysis/
  change_plans/
  summaries/
scripts/
  README.md              # scripts/tools/bin 工具路由
<module>/spec.md         # 仅为核心模块创建
```

允许根据项目规模裁剪：没有数据库就不建 `database.md`；没有 AI 产物就只在 `ai-docs/README.md` 说明预留目录；没有脚本就写“当前未涉及”。

### 3. 生成 AGENTS.md 核心索引

`AGENTS.md` 必须包含：

- 项目现状：架构状态、部署形态、主要语言/框架；
- 核心文档索引：architecture、pipelines、database/storage、testing、code-structure、ai-docs、scripts；
- 模块规格索引：每个核心模块的 `spec.md` 或 README；
- 关键代码入口：主服务入口、调度器/worker、核心 API、前端入口；
- Agent 开发约束：服务边界、类型生成、状态机、路径映射、日志、测试、文档防腐；
- 长期记忆/避坑指南入口（如项目需要）。

### 4. 生成 docs/README.md 总览

`docs/README.md` 是人类文档入口，必须路由到：

- 核心设计；
- 工程规范；
- 运行与运维；
- 排障；
- AI 协作产物（`ai-docs`）；
- 工具脚本（`scripts`/`tools`/`bin`）。

### 5. 生成设计文档（或委派 Subagent）

不要试图在单次上下文中写完所有复杂的业务设计。
对于宏观架构：生成 `docs/design/architecture.md`，画出系统全景图和边界。
对于复杂的具体链路（如 pipelines、database）：
- 建议在 `ai-docs/change_plans/` 中创建一份待办清单。
- 明确提示用户：“已建立骨架，建议后续通过 `context-map` 或 `deep-analyze` 技能，分链路、分 Subagent 逐步完成底层映射和深度分析”。
- 不要为了填满目录而生造泛泛而谈的废话。

### 6. 生成开发规范文档

至少考虑：

- `docs/dev/code-structure.md`：目录职责、命名约定、模块边界；
- `docs/dev/testing.md`：测试命令、分层测试、回归流程；
- `scripts/README.md`：工具脚本路由，说明每个脚本用途、参数、风险、推荐验证；
- `ai-docs/README.md`：AI 产物目录路由，说明 code maps/deep analysis/change plans/summaries 的用途和维护规则。

### 7. 生成模块 spec

只为核心模块创建 `<module>/spec.md`，不要为无复杂逻辑的小目录滥建。每份 spec 建议包含：

- 模块职责；
- 对外接口/API/CLI；
- 关键内部组件；
- 数据输入输出；
- 配置项；
- 错误/重试/边界；
- 相关测试。

### 8. 校验与收口

完成后检查：

- `AGENTS.md` 中的所有链接是否存在；
- `docs/README.md` 是否覆盖 `ai-docs` 与 `scripts`；
- 每个核心模块是否有入口说明；
- 文档是否区分“当前实现”和“规划/未核实”；
- 是否避免跨项目复制无关的业务内容；
- 是否没有创建空洞文档或未路由文档。

## 推荐模板片段

### AGENTS.md 核心索引片段

```markdown
# <Project> 项目核心索引 (Developer Index)

## 项目现状
- **架构状态**: <当前架构>
- **部署形态**: <Docker/K8s/本地/混合>

## 核心文档索引
1. **[architecture.md](docs/design/architecture.md)**: 系统全景图、服务职责、部署边界。
2. **[pipelines.md](docs/design/pipelines.md)**: 核心业务链路、状态推进、失败/重试。
3. **[database.md](docs/design/database.md)**: 数据模型、状态机、生成代码约束。
4. **[testing.md](docs/dev/testing.md)**: 测试与回归流程。
5. **[code-structure.md](docs/dev/code-structure.md)**: 代码结构与命名约定。
6. **[README.md](docs/README.md)**: 文档总览入口。

## 🤖 AI 协作文档索引
- **[AI Docs](ai-docs/README.md)**: AI 产物目录路由与维护规则。
- **[Code Maps](ai-docs/code_maps/README.md)**: 核心链路定位图。
- **[Scripts](scripts/README.md)**: 工具脚本目录路由与使用约束。

## 模块规格索引
- **<模块名>**: [<module>/spec.md](<module>/spec.md)

## 关键代码入口
- **<入口名>**: [path/to/file](path/to/file)

## Agent 开发约束
1. **Service Boundary**: <服务间调用约束>
2. **State Machine**: <核心状态机约束>
3. **Type Safety**: <类型/生成代码约束>
4. **Unified Logging**: <日志约束>
5. **Docs Anti-Corruption**: 修改核心链路后同步更新 `ai-docs/code_maps/` 或相关设计文档。
```

### ai-docs/README.md 片段

```markdown
# AI Docs 路由

`ai-docs/` 存放 AI 协作产生的链路地图、深度分析、改造计划、阶段总结和技能索引。

| 路径 | 用途 | 主要读者 | 维护时机 |
| --- | --- | --- | --- |
| `ai-docs/code_maps/` | 给 Agent 使用的链路定位图 | AI Agent | 修改核心链路后 |
| `ai-docs/deep_analysis/` | 给 RD 阅读的指定链路深度分析 | RD / Agent | 接手复杂链路/重构前 |
| `ai-docs/change_plans/` | 分阶段改造计划 | Agent / RD | 大改造前 |
| `ai-docs/summaries/` | 多 Agent 接力总结 | Agent / RD | 阶段完成后 |
| `ai-docs/skills-index.md` | 可执行 Skills 索引 | Agent / RD | 新增/调整 skill 后 |
| `ai-docs/documentation-audit.md`| 文档体系治理与审计说明 | Agent / RD | 文档结构调整前后 |
```

### scripts/README.md 片段

```markdown
# Scripts 工具路由

| 脚本 | 用途 | 典型命令 | 风险 |
| --- | --- | --- | --- |
| [example.py](example.py) | <用途> | `python scripts/example.py --help` | <是否写库/删文件/调外部服务> |
```

## 质量自检清单

- [ ] `AGENTS.md` 能作为项目核心索引独立使用。
- [ ] `docs/README.md` 能路由到所有稳定文档。
- [ ] `ai-docs` 与 `scripts` 都有明确入口文档。
- [ ] 核心链路至少有 architecture/pipelines 或等价文档说明。
- [ ] 核心模块有 spec 或 README，不遗漏主要入口。
- [ ] 所有链接使用相对路径并已核实存在。
- [ ] 未核实内容已明确标注，未把推测写成事实。
