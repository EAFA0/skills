#!/usr/bin/env python3
"""Extract and validate Mermaid fenced blocks from a Markdown file.

Exit codes:
  0: all diagrams rendered successfully
  1: Mermaid syntax/render validation failed
  2: validation skipped because renderer/environment is unavailable
  3: no Mermaid blocks found or invalid input
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def extract_mermaid_blocks(text: str) -> list[str]:
    blocks: list[str] = []
    in_block = False
    current: list[str] = []
    for line in text.splitlines():
        stripped = line.strip().lower()
        if not in_block and stripped.startswith("```") and "mermaid" in stripped:
            in_block = True
            current = []
            continue
        if in_block and stripped.startswith("```"):
            blocks.append("\n".join(current).strip() + "\n")
            in_block = False
            current = []
            continue
        if in_block:
            current.append(line)
    return [block for block in blocks if block.strip()]


def classify_failure(output: str) -> int:
    lower = output.lower()
    syntax_markers = [
        "parse error",
        "syntax error",
        "lexical error",
        "diagram error",
        "unknown diagram error",
    ]
    env_markers = [
        "command not found",
        "enoent",
        "enotfound",
        "eai_again",
        "network",
        "npm err",
        "chromium",
        "puppeteer",
        "failed to launch",
        "timed out",
        "timeout",
        "certificate",
        "proxy",
    ]
    if any(marker in lower for marker in syntax_markers):
        return 1
    if any(marker in lower for marker in env_markers):
        return 2
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Mermaid fenced blocks in Markdown.")
    parser.add_argument("markdown", type=Path, help="Markdown document to validate")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout per diagram in seconds")
    parser.add_argument("--workdir", type=Path, default=None, help="Directory for extracted .mmd/.svg files")
    parser.add_argument("--extract-only", action="store_true", help="Only extract Mermaid blocks; do not render")
    args = parser.parse_args()

    if not args.markdown.is_file():
        print(f"ERROR: markdown file not found: {args.markdown}", file=sys.stderr)
        return 3

    blocks = extract_mermaid_blocks(args.markdown.read_text(encoding="utf-8"))
    if not blocks:
        print("ERROR: no Mermaid fenced blocks found", file=sys.stderr)
        return 3

    out_dir = args.workdir or Path(tempfile.mkdtemp(prefix="deep-analyze-mermaid-"))
    out_dir.mkdir(parents=True, exist_ok=True)

    npx = shutil.which("npx")
    mmdc = shutil.which("mmdc")
    if args.extract_only:
        renderer: list[str] | None = None
    elif mmdc:
        renderer = [mmdc]
    elif npx:
        renderer = [npx, "-y", "@mermaid-js/mermaid-cli"]
    else:
        print(f"SKIP: neither mmdc nor npx is available; extracted {len(blocks)} block(s) to {out_dir}")
        return 2

    for idx, block in enumerate(blocks, start=1):
        mmd = out_dir / f"diagram-{idx}.mmd"
        svg = out_dir / f"diagram-{idx}.svg"
        mmd.write_text(block, encoding="utf-8")
        if args.extract_only:
            continue
        cmd = [*renderer, "-i", str(mmd), "-o", str(svg)]
        try:
            proc = subprocess.run(cmd, text=True, capture_output=True, timeout=args.timeout)
        except subprocess.TimeoutExpired as exc:
            print(f"SKIP: Mermaid renderer timed out for block {idx}: {exc}", file=sys.stderr)
            return 2
        output = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            code = classify_failure(output)
            label = "FAIL" if code == 1 else "SKIP"
            print(f"{label}: Mermaid validation failed for block {idx}; source: {mmd}", file=sys.stderr)
            if output.strip():
                print(output.strip()[-4000:], file=sys.stderr)
            return code

    if args.extract_only:
        print(f"OK: extracted {len(blocks)} Mermaid block(s) to {out_dir}")
    else:
        print(f"OK: validated {len(blocks)} Mermaid diagram(s); artifacts in {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
