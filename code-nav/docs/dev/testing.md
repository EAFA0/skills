# code-nav 测试规范

## 测试分层

```text
tests/
├── test_utils.py                      # 单元测试: utils, pathutils
├── test_parsers.py                    # 单元测试: 位置解析、符号推断
├── test_filters.py                    # 单元测试: .agentignore、路径过滤
├── test_gopls.py                      # 单元测试: gopls 输出解析、daemon 逻辑
├── test_gopls_contract.py             # 契约测试: gopls 导航、LSP 生命周期
├── test_extract.py                    # 单元测试: AST 节点内容提取
├── test_columns.py                    # 单元测试: Go 列号自动调整
├── test_lsp_unit.py                   # 单元测试: LSP daemon 管理
├── test_registry.py                   # 单元测试: LSP registry
├── test_routing.py                    # 单元测试: LSP 多 root 路由
├── test_cli.py                        # 集成测试: CLI 参数解析、命令 dispatch
├── test_cli_contract.py               # 契约测试: CLI 输出元数据
├── test_search_contract.py            # 契约测试: search 命令
├── test_outline_contract.py           # 契约测试: outline-file 命令
├── test_navigation_content_contract.py # 契约测试: 导航内容策略
└── test_integration.py                # 集成测试: 端到端命令执行
```

## 运行测试

### 全量测试
```bash
cd scripts
PYTHONPATH=. python3 -m pytest ../tests/ -v
```

### 单文件测试
```bash
cd scripts
PYTHONPATH=. python3 -m pytest ../tests/test_gopls.py -v
```

### 冒烟测试 (自举)
```bash
python3 scripts/dev_smoke.py
```

### 安装入口测试
```bash
python3 -m codenav version
python3 -m pip install --target /tmp/code-nav-install .
/tmp/code-nav-install/bin/code-nav version
```

### 完整回归检查清单
参考 [references/test-plan.md](../../references/test-plan.md) 中的固定装置回归要求。

## 测试原则

1. **单元测试优先**: 引擎逻辑、解析器、过滤器应有独立单元测试
2. **Mock 外部工具**: gopls/ripgrep/ast-grep 调用应在测试中 mock
3. **不依赖真实仓库**: 测试使用临时目录和 fixture 文件
4. **覆盖错误路径**: daemon 不可用、超时、解析失败等异常场景
5. **冒烟测试自举**: `dev_smoke.py` 使用 code-nav 自身源码作为测试目标

## 添加测试的时机

| 场景 | 测试类型 |
|------|----------|
| 新增引擎功能 | 单元测试 + 冒烟测试 |
| 修改过滤规则 | 单元测试 (`test_filters.py`) |
| 新增命令 | 集成测试 (`test_cli.py`) + 冒烟测试 |
| 修改输出格式 | 单元测试 + 更新 `references/output-schema.md` |
| 新增语言支持 | 单元测试 + 冒烟测试 + fixture 回归 |

## 打包前验证

```bash
# 1. 编译检查
python3 -m py_compile scripts/code-nav $(find scripts/codenav -name '*.py' -type f | tr '\n' ' ')

# 2. Doctor 检查
scripts/code-nav doctor

# 3. 冒烟测试
python3 scripts/dev_smoke.py

# 4. 单元测试
cd scripts && PYTHONPATH=. python3 -m pytest ../tests/ -q

# 5. 安装入口检查
cd ..
PYTHONPATH=scripts python3 -m codenav version
python3 -m pytest tests/test_packaging.py -q

# 6. 打包
bash scripts/package.sh

# 7. 验证 zip 无 pycache
python3 -c "
import zipfile
with zipfile.ZipFile('../code-nav.zip') as z:
    bad=[n for n in z.namelist() if '__pycache__' in n or n.endswith('.pyc')]
print(bad or 'zip clean')
raise SystemExit(1 if bad else 0)
"
```
