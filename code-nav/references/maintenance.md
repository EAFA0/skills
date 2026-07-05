# code-nav 维护笔记

此文件用于在对话重置时保留项目意图和路线图。

## 目标

提供一个仅限 Agent 使用的代码读取加速器，为搜索、结构提取和语义导航返回高信号的 JSON，同时过滤掉生成代码、依赖项和超大噪声匹配。

人类不是目标用户；人类已经拥有 IDE。该 CLI 针对 Agent 和内部工具集成进行了优化。

## 当前架构

```text
Agent / Skill
  -> code-nav                  # 安装后的默认 JSON 门面
  -> scripts/code-nav          # 未安装环境的兼容入口
  -> Sanitizer + Ranker        # 内置于门面
  -> rg                        # 正则/字面量搜索
  -> ast-grep                  # 当 --mode ast 时的 AST 搜索
  -> LspRegistry + LspRouter   # daemon 注册与多 root 路由
  -> root-scoped gopls daemon  # Go 定义/实现/引用；CLI 只通过 -remote 调用
```

## 已实现的 MVP 功能

- `search` 使用 `rg --json` 进行正则/字面量发现。
- `search --mode ast --lang <lang>` 使用 `sg`/`ast-grep`，在未安装二进制文件时回退到 `uv tool run --from ast-grep-cli sg`。
- 针对常见声明的 AST 预设：`functions`, `classes`, `types`, `interfaces`。
- `find-symbol` 作为一个面向声明的包装器，基于清洗后的搜索实现。
- 内置针对 vendor/dependency/generated/build 产物的路径过滤，尽可能下推（pushdown）到 `rg --glob` 和 `ast-grep --globs` 中，并保留 Python 后置过滤作为安全网。
- 支持具有简化 gitignore 风格模式的项目级 `.agentignore`。
- 通过 ast-grep 实现了解析器支持的 Go `outline-file`，包括 `end_line` 和分组声明子项；正则回退通过 `--regex-fallback` 显式开启。保留了轻量级正则大纲以支持较低优先级的 Python/JavaScript/TypeScript。
- 通过 root 级持久化 `gopls` daemon 实现 Go `definition-at`、`implementors-at`、`implementation-at` 和 `references-at`，CLI 只通过 `-remote` 调用，具备去重和实现查询自结果过滤功能。
- 支持通过 `pyproject.toml` 安装为 Python CLI tool，暴露 `code-nav` 和 `codenav` console script，并支持 `python -m codenav`。
- `doctor` 命令用于透明的环境/工具准备就绪检查。
- 针对不可用导航的结构化回退。
- 默认输出带有从 1 开始的公开坐标的 JSON。

## 重要决策

- 不要求每个命令都带 `--json`；这是 Agent 专用的，JSON 是默认格式。
- 基于位置的导航使用 `file:line:column`，而不是单纯的符号目标。
- `implementation-at` 故意被视为原始 LSP 风格的原语；更高级别的意图（`interface-implementors`, `method-implementations`）应显式捕获以避免 Agent 混淆。
- 所有公开坐标均为从 1 开始的行/列。LSP 转换属于适配器内部逻辑。
- 不要连接到 IDE 私有的标准输入输出 `gopls` 进程。
- Go 语义导航必须复用 `code-nav` 管理的 root 级 `gopls` daemon；`--root` 是多仓库场景的唯一显式 root 选择器。禁止裸 per-call `gopls definition|implementation|references ...`。
- 保持 `SKILL.md` 简洁；将架构（schemas）、故障排除、测试计划和维护细节放入 `references/` 中。

## 路线图

1. 在真实的大型 Go 仓库中进行内部测试（Dogfooding），并调整下推（pushdown）+ 后置过滤规则中的误报/漏报。
2. 改进 AST 搜索体验，超越最初的预设：
   - 更多特定语言的预设；
   - 更好的从 ast-grep 元变量推断符号的能力；
   - 可选从源文件扩展 AST 结果上下文。
3. 添加专门的可执行回归脚本，而不只是记录固定装置（fixture）检查。
4. ~~首先改进 Go 语义导航~~（已完成）：
   - ~~解析更多 `gopls` 输出形式~~；
   - ~~在大型工作区中继续压测 root-scoped daemon 的冷启动、复用和自动退出行为~~；
   - ~~仅在 MVP 使用证明其价值后才评估 `code-navd` 边车（sidecar）~~ — LSP registry/routing 已落地，无需独立边车。
   - 非 Go 语义导航故意被设定为较低优先级。
5. 进一步改进 `outline-file`：
   - 在真实大型仓库中内部测试 Go ast-grep 大纲；
   - 在有用时添加更多 Go 声明细节；
   - 以后可选地将非 Go 大纲迁移到基于解析器的引擎。

## 验证命令

```bash
python3 -m py_compile SKILLS/code-nav/scripts/code-nav
PYTHONPATH=SKILLS/code-nav/scripts python3 -m codenav version
code-nav doctor
code-nav search "UserRepository" --path . --max-results 5
code-nav find-symbol UserRepository --path . --max-results 5
code-nav search --mode ast --preset functions --lang go --path . --max-results 5
code-nav outline-file SKILLS/code-nav/scripts/code-nav --lang python
(cd SKILLS && ./package_skills.sh code-nav)
```

未安装环境可将验证命令中的 `code-nav` 替换为 `SKILLS/code-nav/scripts/code-nav`。

如果 `quick_validate.py` 因 `ModuleNotFoundError: No module named 'yaml'` 而失败，请创建一个带有 PyYAML 的临时 uv 环境并重新运行，而不是修改用户的全局 Python 环境。

## 2026-05-28 Gemini 评审跟进

接受了性能方面的担忧，并为搜索引擎实现了清洗器下推：`rg` 接收 `--glob !...` 排除项，ast-grep 接收 `--globs !...` 排除项。保留 Python 后置过滤以保护正确性并报告残留的噪声匹配。Go 大纲此后已默认迁移到 ast-grep。语义导航保持 Go 优先；TS/Python LSP 适配器故意保持低优先级。

## 2026-05-28 Go 大纲 ast-grep

接受了可靠性方面的担忧：Go `outline-file` 现在默认使用 ast-grep 而非正则。它提取函数/方法、类型、常量、变量、分组声明、解析器支持的 `end_line` 以及分组声明的子项。如果 ast-grep 不可用，Go 大纲将显式报错，除非显式传递了 `--regex-fallback`。这通过避免静默产生不完整的大纲来保留 Agent 的信任。

## 2026-05-29 信任加固

历史记录：曾短暂将 Go 导航守护进程重用改为可选开启；当前已修正为默认强制使用 root-scoped daemon，并禁止裸 per-call gopls。保留导航结果去重和针对实现查找的查询位置声明结果过滤。细化了 Go AST 大纲符号种类，使分组声明被报告为 `const_group`/`var_group`/`type_group`，方法报告为 `method`，常见类型在可检测时报告为 `interface`/`struct`/`type_alias`。

## 2026-05-29 Python self-dogfood plan

按照 `python_adaptation_plan.md`，对 Python 结构阅读和搜索体验进行了显著增强，并将 `code-nav` 自身的 Python 源码作为内部测试（dogfooding）材料。
- `outline-file` 对 Python 的支持已从粗糙的 `function`/`class` 细化为 `function`, `async_function`, `class`, `method`, `nested_function`，并且支持 `children` 树形嵌套表示。
  > 注意：`decorator` 当前不作为 outline symbol 输出；如需查找 decorator，后续可考虑新增 AST preset。
- 扩充了 Python AST presets：`async-functions`, `imports`, `calls`。
- `find-symbol` 增强了对 `def` 和 `async def` 以及类作用域容器的正则与上下文推断启发式搜索。
- 创建了 `scripts/dev_smoke.py` 进行单命令自举回归测试。
- 注意：目前仍优先保障 Go 的 LSP 语义导航，对于 Python 暂未引入 `jedi` 或 `pyright` 级精确导航，仅通过增强的 AST 大纲与上下文搜索满足绝大部分需求。

## 2026-06-02 默认内容返回策略增强 (Navigation Content Strategy)

为了减少 Agent 在导航后进行的无意义的二次文件读取，增加了统一的内容返回策略：
- 默认所有导航至少包含 `snippet` 行级 preview。
- `definition-at` 对于 type-like 节点（`class`, `interface`, `struct`, `type` 等）自动返回完整 AST 节点内容。
- `definition-at` 对于函数/方法体默认不自动返回，需显式使用 `--include-content`。
- `implementors-at` / `implementation-at` / `references-at` 默认只返回轻量级 preview，需要完整内容时需显式传递 `--include-content`，且受到 `--max-results` 的保护。
- 新增 `extract.py` 内部模块，通过 AST 大纲解析 enclosing node，而非使用固定行数来伪造 `ast-node` 内容。

## 2026-06-23 SKILL.md 瘦身与 LSP 内容下沉

为提升 Agent 采纳率，重构 `SKILL.md` 的编排（不改变任何功能与命令契约）：

- 新增「这个工具为你解决什么（核心价值）」段落置顶，以 Agent 真实高频且裸工具无法替代的能力打头：噪声清洗、`outline-file` 结构大纲、`search --mode ast` 结构搜索、显式截断信号。
- LSP 语义导航在 `SKILL.md` 中降级为一行指针 + Engine Matrix 单行；全部生命周期、错误码、降级、内容策略、`implementors-at` vs `implementation-at` 意图辨析下沉到新建的 `references/lsp-lifecycle.md`。
- 黄金路径重排，明确「先发现」为最高频路径。
- 动机：原 `SKILL.md` 把最不常用、维护成本最高的 LSP 写得最重，反而压低了 Agent 对前三个高价值能力的第一印象与使用意愿。能力一个没砍，只调整篇幅权重。
- `SKILL.md` 行数从 193 降至 123。`AGENTS.md` 核心文档索引同步加入 `references/lsp-lifecycle.md`。

## 2026-06-19 引擎统一基类重构 (Engine Unification)

将 ripgrep 和 ast-grep 两个搜索**引擎迁移到 `SearchEngine` 基类体系**，所有引擎统一 `execute(Query) -> EngineResponse` 契约，CLI 层只做 `Query.from_args → engine.execute → print_output` 三步。

- `ripgrep.py`：新增 `RipgrepSearchEngine(SearchEngine)` 类，`run_rg` / `find_symbol` 保留为薄包装。
- `astgrep.py`：新增 `AstGrepSearchEngine(SearchEngine)` 类，`run_ast_grep` 保留为薄包装。
- `commands.py`：`handle_search` / `handle_find_symbol` / `handle_outline` 统一为 engine 类直接调用模式。
- `models.py`：`Query` 新增 `raw_input` 字段，用于保留用户原始输入路径。
- 不改变任何对外行为：CLI 命令、JSON 输出格式、错误码全部保持兼容。
- 全量 137 测试 + 冒烟测试通过。

## 2026-06-24 引擎重构收尾与内容计数补全

收尾上一波「引擎统一基类重构」遗留的分层与一致性问题，并补全被丢弃的内容计数信号：

- 删除被 `cli/` 包完全遮蔽的死文件 `cli.py`（Python 包优先于同名模块，该文件永远加载不到）。
- `attach_content_fields` 定义从兼容垫片 `utils.py` 归位到 `core/output.py`；`utils.py` 仅保留 re-export。
- 四个引擎（ripgrep/astgrep/outline/extract）统一直连 `core.output` / `core.pathutils`，不再绕 `codenav.utils` shim；清除 `envelope`、`resolve_path` 等死 import。
- `doctor` 运行时提示中的 `search --mode symbol` 改为 `find-symbol`，与瘦身后的 `SKILL.md` 契约一致。
- 修复 `enrich_locations_with_content` 计数丢弃问题：`content_unavailable_count` 此前被算出但未纳入 `Stats`，现已加入 `Stats` 字段、`to_dict()` 输出及 `output-schema.md`。这是对 Agent 有用的置信度信号（内容拿不到的条目数）。
- 消除 `--max-content-chars` 默认值漂移：`cli/main.py` 4 处与 `languages/go/lsp.py` 的硬编码 `8000` 统一引用 `constants.DEFAULT_MAX_CONTENT_CHARS`；`lsp.py` 的 `max_results` 硬编码 `20` 统一引用 `DEFAULT_MAX_RESULTS`。
- 新增回归测试：`test_engines.py::test_stats_to_dict_includes_content_counts` 守住 `Stats.to_dict` 字段；`test_navigation_content_contract.py::test_nav_stats_exposes_content_counts` 守住导航 stats 全链路暴露两个内容计数。
- 全量 167 测试 + 冒烟测试通过（pytest 在只读 `XDG_RUNTIME_DIR` 沙箱中需用 `env -u XDG_RUNTIME_DIR` 运行，否则 LSP registry 锁文件写入会因只读 FS 失败——属环境限制，非代码问题）。

## 2026-06-25 read-symbol 命令落地

新增 `read-symbol <file> <name>` 命令，把高频的「`outline-file` 看范围 → `Read` 取行」两跳并成一跳：已知文件 + 符号名时一步返回完整实现体。

- 动机：Agent 在调研代码时，定位到某个文件里的具体符号后，反复走 outline + Read 两步取实现体，浪费往返与 context。read-symbol 直接复用现成积木一步交付。
- 复用而非新造：`ReadSymbolEngine(OutlineEngine)` 复用 `outline_with_ast_grep`（apply_filters=False，与 outline-file 一致地穿透 vendor/ignore）拿到大纲树，DFS 扁平化后按 `name` 过滤，再用 `extract_node_content` + `attach_content_fields` 附着内容与截断信号。无新增底层依赖。
- 消歧契约（绝不静默取第一个）：命中多个同名符号时全部返回并附 `ambiguous: N candidates ...` 警告（`ok` 仍为 True）；`--kind` 按 `symbol_kind` 过滤（过滤后为空则忽略该过滤）；`--line` 仅在仍有多候选时按行号最近匹配收敛到 1 个。
- 错误码：未命中 `SYMBOL_NOT_FOUND`（ok=False，退出码 2，warning 指引去跑 outline-file）；语言不受支持 `UNSUPPORTED_LANGUAGE`（仅 go/python/js/ts，与 `AST_OUTLINE_RULES` 对齐）；文件不存在 `FILE_READ_FAILED`。
- v1 非目标：不支持 `--include-imports`、不跨文件查找符号、不做模糊名匹配——保持单文件单语言的确定性契约。
- 测试与文档：新增 `tests/test_read_symbol.py`（7 例：唯一命中/歧义/--line 消歧/未命中/不支持语言/截断/真实二进制集成），`dev_smoke.py` 加 read-symbol 烟测两例。SKILL.md（核心价值+黄金路径+Engine Matrix+命令契约）、output-schema.md（query/result 示例+消歧规则+错误码）、AGENTS.md（关键代码入口）同步更新。
- 顺带修复测试隔离缺陷：`get_ast_grep_cmd()` 的模块级缓存会被 doctor 测试（patch `shutil.which`）污染成 None 并泄漏给后续依赖真实二进制的测试。在 `conftest.py` 加 autouse fixture 在每个测试前后复位该缓存（替代原先只在 `test_engines.py` 单类生效的局部 fixture）；并把 `test_gopls_daemon_args` 中脆弱的「subprocess.run 调用次数 == 1」断言收紧为「只数 gopls definition 调用」，因内容富集也会探测 ast-grep。
- 全量 174 测试 + 冒烟测试通过（同样需 `env -u XDG_RUNTIME_DIR`）。
