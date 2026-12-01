# Scripts 工具路由

| 脚本 | 用途 | 典型命令 | 风险 |
|------|------|----------|------|
| [code-nav](code-nav) | 兼容 CLI 入口脚本；安装后优先使用项目根目录 `pyproject.toml` 暴露的 `code-nav` 命令 | `code-nav search "pattern" --path .` | 无副作用，只读 |
| [dev_smoke.py](dev_smoke.py) | 自举冒烟测试 | `python3 dev_smoke.py` | 无副作用，只读 |
| [package.sh](package.sh) | 验证后生成可分发 zip | `bash scripts/package.sh` | 重建仓库外的固定打包产物 |

## 使用约束

1. `code-nav` 是 Agent 专用入口，所有命令默认输出 JSON；优先使用安装后的 `code-nav`，未安装时使用 `scripts/code-nav`。
2. `dev_smoke.py` 使用 code-nav 自身源码作为测试目标，验证核心命令可用。
3. `scripts/` 承载只读导航、自举验证和边界明确的分发构建。
4. 新增脚本时同步记录输入、输出与副作用边界。
