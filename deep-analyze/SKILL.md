---
name: "deep-analyze"
description: "面向人类 RD 的指定函数/核心逻辑块的【外科手术式解剖】。当 context-map 无法提供足够细节时使用。产出极高密度的微观逻辑分析，包含：真值表/分支矩阵、变量突变追踪、隐式契约、精确副作用（SQL/RPC参数）、重构/排障风险。严禁输出泛泛的宏观流程。"
---

# deep-analyze

核心目标：产出一份服务于人类 RD 快速接手、重构和排障的 **高密度、微观函数级解剖书**。

## 与 context-map 的严格边界

- **context-map (宏观/中观)**：回答“入口在哪、链路怎么走、架构边界在哪”。它是一张**城市地图**。
- **deep-analyze (微观)**：回答“这个 500 行的复杂函数内部到底是怎么运转的？改变 X 为什么会引发 Y 故障？”。它是一张**发动机引擎图纸**。
- **严禁重复**：如果 context-map 已经画了宏观时序图或流程图，deep-analyze **绝不能**再画一次。deep-analyze 的重心必须放在**单一函数或核心代码块的内部细节**上。

## ⚠️ 核心红线 (BLOCKING REQUIREMENTS)

1. **拒绝宏观废话，强制微观下钻**：分析对象必须精确到特定的函数、结构体方法或复杂的事务块。
2. **强制输出分支矩阵 (Branching Matrix)**：对于复杂的 `if/else`, `switch` 或多态策略，必须用表格（真值表）穷举条件组合与对应的执行结果，消灭“大概”、“可能”。
3. **精准追踪副作用与状态突变**：必须明确指出核心变量的哪些字段被修改了；DB 操作必须还原出核心的 SQL 意图（如 `UPDATE status=1 WHERE id=?`）；RPC 调用必须指出核心 Payload 的组装来源。
4. **揭示隐式契约 (Implicit Contracts)**：代码里没写但实际上依赖的假设（例如：“必须先获取 Redis 锁才能进这个分支”、“这里的 context 必须带 TraceID”、“数组必须预先按时间排序”）。
5. **强制物理写入文件**：完整分析必须写入 `ai-docs/deep_analysis/<topic>.md`，严禁在对话框长篇大论。长链路多文件需收敛至专属子目录。
6. **图表要求**：不要画宏观流程图。如果要画图，只允许画 **状态机流转图 (State Diagram)** 或 **微观决策树 (Micro-Decision Tree)**。生成图表后，必须通过当前 skill 目录下的相对路径执行校验：`python scripts/validate_mermaid.py <doc.md>`。Agent 应该能动态获取当前 skill 所在的物理路径来执行。如果报错，必须根据报错信息自动修复 Markdown 代码块，直到校验通过。

## ⚙️ 探查工作流 (Search Workflow)

1. **精准定位**：根据用户的疑问或 context-map 的指引，直接跳入目标函数。
2. **变量追踪**：追踪核心入参和内部关键变量的生命周期，看它们在哪些行被 mutate。
3. **分支穷举**：把嵌套的条件判断拍平，列出真值表。
4. **抓取隐蔽逻辑**：搜索函数内的 `defer`, `recover`, `goroutine` 闭包变量捕获, 指针逃逸等容易出 bug 的地方。
5. **输出套用模板**：严格按照下方模板输出。

## 📝 输出模板 (MANDATORY TEMPLATE)

````markdown
# <函数名/核心逻辑块> 外科手术式解剖 (Deep Analyze)

## 0. 元信息
- 仓库：
- 文档路径：`ai-docs/deep_analysis/[<topic>/]<file>.md`
- 分析对象：`[精确到文件与函数/方法名](path:line)`
- 生成时间：
- 基线分支/Commit：

## 1. 核心职责与隐式契约
- **核心职责**：用一句话说明该代码块的本质计算或数据转换过程。
- **隐式契约 (Implicit Contracts)**：
  - 前置假设：(如：调用前必须已在 DB 中开启事务、入参 ID 列表不能为空且已去重)
  - 并发安全性：(如：非线程安全，依赖外部传入的分布式锁)
  - 幂等性：(如：基于 `biz_id` 实现了 DB 唯一索引防重，是幂等的)

## 2. 分支矩阵 (Branching Matrix)
<!-- 将复杂的嵌套 if/else 或 switch 拍平，用真值表展示。这对于重构和写单测至关重要。 -->
| 条件 A (如: IsNew) | 条件 B (如: HasBalance) | 命中分支/代码行号 | 执行动作/返回值 |
| --- | --- | --- | --- |
| True | True | `[line 150](path)` | 执行全款扣除，返回 `Success` |
| True | False | `[line 162](path)` | 触发部分扣款，抛出 `InsufficientErr` |

## 3. 状态突变与精确副作用 (Mutations & Side Effects)
<!-- 精确到字段级别的追踪，不要用笼统的“更新数据库” -->

### 3.1 内存状态突变
- `[对象名]`：
  - `[字段名]`：在 `[line 120](path)` 被突变为 `[新值]`。

### 3.2 外部副作用 (IO)
- **DB 操作**：`[line 200](path)` 触发 `UPDATE trade_order SET status=?, updated_at=? WHERE order_no=? AND status=?` (包含乐观锁)。
- **RPC 调用**：`[line 230](path)` 调用 `PayGate.CreatePay`，核心 Payload `Amount` 来源于 `OrderDo.TotalAmount - Discount`。
- **MQ / 异步事件**：`defer` 中如果 `err == nil`，发送 `OrderSuccess`消息。

## 4. 微观决策树 / 状态流转图 (Micro-Logic)
<!-- 可选。仅当逻辑极度复杂时，使用 Mermaid 画出函数内部的微观决策树或该实体的状态流转图。严禁画宏观系统交互图。 -->
```mermaid
stateDiagram-v2
    [*] --> Init
    Init --> Validated : checkPass()
    Validated --> Failed : err != nil
```

## 5. 重构/修改雷区 (Refactoring Pitfalls)
<!-- 站在防御性编程的角度，指出哪些代码段是“牵一发而动全身”的“屎山”或脆弱点。 -->
- 🔴 **雷区 1**：`[line 180](path)` 的 `defer` 解锁逻辑。如果前面的逻辑 panic，可能会导致死锁，修改上方逻辑时需注意 `panic` 恢复。
- 🔴 **雷区 2**：变量 `X` 在循环内使用了指针传递（`[line 200](path)`），容易引发闭包捕获错误，修改循环体时严禁将其交给异步协程。

## 6. 排障导航
- **关键日志特征**：出现 `[ErrorCode: 1002] match sign template failed` 时，说明卡在了 `[line 88](path)` 的匹配环节。
- **Debug 观测点**：排查此段逻辑时，应重点打印/观察 `variable_Y` 的值。
````

## ✅ 质量自检清单
- [ ] 是否完全摒弃了宏观流程图，转而提供**分支矩阵 (真值表)**？
- [ ] 是否精确指出了**变量突变**和**副作用 (含 SQL/RPC 意图)**，而非泛泛而谈？
- [ ] 是否挖掘出了**隐式契约**（未写明但依赖的前提）和**重构雷区**？
- [ ] 是否已将产物实际写入 `ai-docs/deep_analysis/`，未在对话框中大段输出？
