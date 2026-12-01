"""CLI argument parser and main entry point."""

import argparse
from typing import List, Optional

from codenav.constants import DEFAULT_MAX_RESULTS, DEFAULT_MAX_CONTENT_CHARS


def positive_int(value: str) -> int:
    n = int(value)
    if n <= 0:
        raise argparse.ArgumentTypeError("Must be a positive integer")
    return n


def non_negative_int(value: str) -> int:
    n = int(value)
    if n < 0:
        raise argparse.ArgumentTypeError("Must be a non-negative integer")
    return n


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="code-nav", description="仅限 Agent 使用的经过清洗的代码导航门面")
    parser.add_argument("--root", help="指定项目根目录，所有相对路径和子进程 cwd 将以此为准")
    parser.add_argument("--no-snippet", action="store_true", help="在 JSON 输出中省略 snippet 和 context 字段")

    sub = parser.add_subparsers(dest="command", required=True)

    common_parser = argparse.ArgumentParser(add_help=False)
    common_parser.add_argument("--root", default=argparse.SUPPRESS, help="指定项目根目录，所有相对路径和子进程 cwd 将以此为准")
    common_parser.add_argument("--no-snippet", action="store_true", default=argparse.SUPPRESS, help="在 JSON 输出中省略 snippet 和 context 字段")
    common_parser.add_argument("--format", choices=["json", "text", "files", "tree"], default="json", help="输出格式")

    from codenav.cli.commands import (
        handle_doctor, handle_version, handle_search, handle_find_symbol,
        handle_outline, handle_read_symbol, handle_navigation, handle_implementors,
        handle_lsp_start, handle_lsp_status, handle_lsp_stop,
    )

    p = sub.add_parser("doctor", help="检查工具环境", parents=[common_parser])
    p.set_defaults(func=handle_doctor)

    p = sub.add_parser("version", help="显示工具版本和路径信息", parents=[common_parser])
    p.set_defaults(func=handle_version)

    p = sub.add_parser("search", help="清洗后的 ripgrep 搜索", parents=[common_parser])
    p.add_argument("query", nargs="?", default="")
    p.add_argument("--path", action="append", help="搜索路径，可多次指定以跨多个目录搜索")
    p.add_argument("--mode", choices=["regex", "literal", "ast", "symbol"], default="regex")
    p.add_argument("--lang", help="AST 搜索的语言，例如 go, python, javascript, typescript")
    p.add_argument("--preset", choices=["functions", "classes", "types", "interfaces", "async-functions", "imports", "calls"], help="AST 搜索预设；比手写 ast-grep 语法更安全")
    p.add_argument("--max-results", type=positive_int, default=DEFAULT_MAX_RESULTS)
    p.add_argument("--max-content-chars", "--max-content", type=positive_int, default=DEFAULT_MAX_CONTENT_CHARS, help="返回的 content 最大字符数")
    p.add_argument("-A", "--after-context", "--after", type=non_negative_int, default=0, help="显示匹配后的行数")
    p.add_argument("-B", "--before-context", "--before", type=non_negative_int, default=0, help="显示匹配前的行数")
    p.add_argument("-C", "--context", type=non_negative_int, default=2, help="显示匹配前后的行数（覆盖 -A/-B）")
    p.add_argument("-g", "--glob", action="append", help="只搜索匹配 glob 模式的文件（支持下推）")
    p.add_argument("--include", "--glob-include", action="append", help="等同于 --glob")
    p.add_argument("--exclude", "--glob-exclude", action="append", help="等同于 --glob !pattern")
    p.add_argument("--context-file")
    p.add_argument("--timeout", type=float, default=30.0, help="执行超时时间，默认 30s")
    p.add_argument("--include-content", action="store_true", help="是否在结果中返回完整的匹配节点内容（默认对于 types/classes/interfaces 预设自动开启）")
    p.add_argument("--include-meta", action="store_true", help="是否在结果中返回 ast-grep 的 meta_variables (默认隐藏)")
    p.add_argument("--count-only", action="store_true", help="只返回每个文件的命中次数，不返回具体匹配行")
    p.add_argument("--include-generated", action="store_true", help="重新纳入生成代码与生成目录（如 kitex_gen/）的匹配；默认过滤")
    p.set_defaults(func=handle_search)

    p = sub.add_parser("find-symbol", help="查找符号名称可能的声明", parents=[common_parser])
    p.add_argument("name")
    p.add_argument("--path", action="append", help="搜索路径，可多次指定以跨多个目录搜索")
    p.add_argument("--kind", choices=["func", "method", "type", "interface", "const", "var", "class"], help="只返回特定类型的符号")
    p.add_argument("--match", choices=["exact", "prefix", "contains", "regex"], default="exact", help="匹配模式：exact(精确), prefix(前缀), contains(包含), regex(正则)")
    p.add_argument("--max-results", type=positive_int, default=DEFAULT_MAX_RESULTS)
    p.add_argument("--max-content-chars", "--max-content", type=positive_int, default=DEFAULT_MAX_CONTENT_CHARS, help="返回的 content 最大字符数")
    p.add_argument("-C", "--context", type=non_negative_int, default=2)
    p.add_argument("-A", "--after-context", "--after", type=non_negative_int, default=0, help="显示匹配后的行数")
    p.add_argument("-B", "--before-context", "--before", type=non_negative_int, default=0, help="显示匹配前的行数")
    p.add_argument("-g", "--glob", action="append", help="只搜索匹配 glob 模式的文件（支持下推）")
    p.add_argument("--include", "--glob-include", action="append", help="等同于 --glob")
    p.add_argument("--exclude", "--glob-exclude", action="append", help="等同于 --glob !pattern")
    p.add_argument("--timeout", type=float, default=30.0, help="执行超时时间，默认 30s")
    p.add_argument("--include-content", action="store_true", help="返回匹配行内容；rg-backed find-symbol 不返回完整声明体，完整代码块请使用 search --mode ast --include-content")
    p.add_argument("--count-only", action="store_true", help="只返回每个文件的命中次数，不返回具体匹配行")
    p.add_argument("--include-generated", action="store_true", help="重新纳入生成代码与生成目录（如 kitex_gen/）的匹配；默认过滤")
    p.set_defaults(func=handle_find_symbol)

    p = sub.add_parser("outline-file", help="提取轻量级文件大纲", parents=[common_parser])
    p.add_argument("file")
    p.add_argument("--lang", help="针对无后缀文件的语言覆盖，例如 python, go, typescript")
    p.add_argument("--timeout", type=float, default=30.0, help="执行超时时间，默认 30s")
    p.add_argument("--regex-fallback", action="store_true", help="当基于解析器的 Go 大纲不可用时，允许使用降级的正则大纲")
    p.add_argument("--no-fallback", action="store_true", help="如果 ast-grep 不可用，禁止回退到正则，直接报错")
    p.add_argument("--include-filtered", action="store_true")
    p.set_defaults(func=handle_outline)

    p = sub.add_parser("read-symbol", help="按名称返回单个符号的完整实现体", parents=[common_parser])
    p.add_argument("file")
    p.add_argument("name")
    p.add_argument("--lang", help="针对无后缀文件的语言覆盖，例如 python, go, typescript")
    p.add_argument("--kind", help="按 symbol_kind 缩小（function/method/class/type/...），用于消歧")
    p.add_argument("--line", type=positive_int, help="同名多个时，选最接近该行的，用于消歧")
    p.add_argument("--max-content-chars", "--max-content", type=positive_int, default=DEFAULT_MAX_CONTENT_CHARS, help="返回的 content 最大字符数")
    p.add_argument("--timeout", type=float, default=30.0, help="执行超时时间，默认 30s")
    p.set_defaults(func=handle_read_symbol)

    p = sub.add_parser("implementors-at", help="在 file:line:column_or_symbol 处查找接口/类型/方法的实现者", parents=[common_parser])
    p.add_argument("location")
    p.add_argument("--timeout", type=float, default=30.0, help="执行超时时间，默认 30s")
    p.add_argument("--include-content", action="store_true", help="是否附加完整的 AST 节点内容")
    p.add_argument("--max-content-chars", "--max-content", type=positive_int, default=DEFAULT_MAX_CONTENT_CHARS, help="返回的 content 最大字符数")
    p.add_argument("--max-results", type=positive_int, default=DEFAULT_MAX_RESULTS, help="最大返回结果数")
    p.add_argument("--auto-start", action="store_true", help="如果 LSP daemon 未启动，自动启动（默认不自动启动）")
    p.set_defaults(func=handle_implementors)

    for name, relation, label in [("definition-at", "definition", "定义"), ("implementation-at", "implementation", "实现"), ("references-at", "reference", "引用")]:
        p = sub.add_parser(name, help=f"在 file:line:column_or_symbol 处查找{label}", parents=[common_parser])
        p.add_argument("location")
        p.add_argument("--timeout", type=float, default=30.0, help="执行超时时间，默认 30s")
        p.add_argument("--include-content", action="store_true", help="是否附加完整的 AST 节点内容")
        p.add_argument("--max-content-chars", "--max-content", type=positive_int, default=DEFAULT_MAX_CONTENT_CHARS, help="返回的 content 最大字符数")
        p.add_argument("--max-results", type=positive_int, default=DEFAULT_MAX_RESULTS, help="最大返回结果数")
        p.add_argument("--auto-start", action="store_true", help="如果 LSP daemon 未启动，自动启动（默认不自动启动）")
        if name == "references-at":
            p.add_argument("--include-declaration", action="store_true")
        if name == "implementation-at":
            p.add_argument("--intent", choices=["lsp", "interface-implementors", "method-implementations", "unknown"], default="lsp")
        p.set_defaults(func=lambda a, n=name, r=relation: handle_navigation(a, n, r))

    # --- lsp lifecycle subcommands ---
    p_lsp = sub.add_parser("lsp", help="管理 root-scoped LSP daemon", parents=[common_parser])
    lsp_sub = p_lsp.add_subparsers(dest="lsp_command", required=True)

    p = lsp_sub.add_parser("start", help="启动或复用 root-scoped LSP daemon", parents=[common_parser])
    p.add_argument("paths", nargs="+", help="要启动 LSP 的仓库根目录或文件路径")
    p.add_argument("--timeout", type=float, default=30.0, help="daemon 启动超时时间，默认 30s")
    p.set_defaults(func=handle_lsp_start)

    p = lsp_sub.add_parser("status", help="查看 LSP daemon 状态", parents=[common_parser])
    p.add_argument("paths", nargs="*", help="可选：只查看特定路径对应的 daemon 状态")
    p.set_defaults(func=handle_lsp_status)

    p = lsp_sub.add_parser("stop", help="停止 root-scoped LSP daemon", parents=[common_parser])
    p.add_argument("paths", nargs="*", help="要停止的仓库根目录；不传则停止所有")
    p.set_defaults(func=handle_lsp_stop)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
