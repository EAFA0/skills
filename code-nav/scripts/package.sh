#!/usr/bin/env bash
# code-nav 专用打包脚本 — 仅包含运行时需要的文件，排除维护文档/测试/开发产物
# 采用"自动发现 + 黑名单排除"策略，避免写死文件白名单
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
ZIP_FILE="$PROJECT_DIR/../code-nav.zip"

cd "$PROJECT_DIR"

# --- 验证 ---
echo "[1/4] Validating..."
python3 -m py_compile scripts/code-nav $(find scripts/codenav -name '*.py' -type f | tr '\n' ' ')
python3 scripts/code-nav doctor > /dev/null
PYTHONPATH=scripts python3 -m codenav version > /dev/null
python3 scripts/dev_smoke.py > /dev/null
echo "  Validation passed."

# --- 打包 (自动发现 + 黑名单排除) ---
echo "[2/4] Packaging..."
rm -f "$ZIP_FILE"

# 自动发现需要包含的文件
INCLUDE=(
  pyproject.toml
  SKILL.md
  agents/openai.yaml
  scripts/code-nav
)

# references 下所有 .md
while IFS= read -r f; do
  [[ -n "$f" ]] && INCLUDE+=("$f")
done < <(find references -type f -name '*.md')

# codenav 下所有 .py（排除 spec.md 和 __pycache__）
while IFS= read -r f; do
  [[ -n "$f" ]] && INCLUDE+=("$f")
done < <(find scripts/codenav -type f -name '*.py' \
  ! -name 'spec.md' \
  ! -path '*__pycache__*')

# 验证所有文件存在
MISSING=0
for f in "${INCLUDE[@]}"; do
  if [ ! -f "$f" ]; then
    echo "  [ERROR] Missing: $f"
    MISSING=1
  fi
done
if [ "$MISSING" -ne 0 ]; then
  echo "  [ERROR] Some required files are missing. Abort."
  exit 1
fi

zip -q "$ZIP_FILE" "${INCLUDE[@]}"
echo "  Created $ZIP_FILE ($(echo "${#INCLUDE[@]}") files)"

# --- 验证 ---
echo "[3/4] Verifying..."
ZIP_LIST=$(unzip -l "$ZIP_FILE" 2>/dev/null)

BANNED=(
  '__pycache__'
  '.pyc'
  'AGENTS.md'
  'docs/'
  'ai-docs/'
  'tests/'
  'dev_smoke.py'
  'spec.md'
  'README.md'
  'package.sh'
  '.pytest_cache'
  '.ruff_cache'
)
HAS_BANNED=0
for pattern in "${BANNED[@]}"; do
  if echo "$ZIP_LIST" | grep -qF "$pattern"; then
    echo "  [WARN] Banned: $pattern"
    HAS_BANNED=1
  fi
done

# 验证所有预期文件都在 zip 中
for f in "${INCLUDE[@]}"; do
  if ! echo "$ZIP_LIST" | grep -qF "$f"; then
    echo "  [ERROR] Missing in zip: $f"
    HAS_BANNED=1
  fi
done

if [ "$HAS_BANNED" -eq 0 ]; then
  echo "  Zip contents clean."
else
  echo "  [ERROR] Zip verification failed."
  exit 1
fi

# --- 报告 ---
echo "[4/4] Done."
ls -lh "$ZIP_FILE"
echo "Files: $(echo "$ZIP_LIST" | wc -l | tr -d ' ')"
