"""codesurf CLI - smart codebase context for LLMs."""

from __future__ import annotations

import argparse
import sys

from codesurf import generate_context


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="codesurf",
        description=(
            "Smart codebase context for LLMs. "
            "Query-aware, dependency-aware, token-budgeted."
        ),
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Project root directory (default: current directory)",
    )
    parser.add_argument(
        "-q", "--query",
        default="",
        help="Relevance query to rank files (e.g. 'how does auth work')",
    )
    parser.add_argument(
        "--focus",
        action="append",
        default=[],
        help="Focus on specific file or directory (can be repeated)",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=100_000,
        help="Token budget for output (default: 100000)",
    )
    parser.add_argument(
        "--no-deps",
        action="store_true",
        help="Don't include dependency files automatically",
    )
    parser.add_argument(
        "--depth",
        type=int,
        default=2,
        help="Dependency traversal depth (default: 2)",
    )
    parser.add_argument(
        "--compression",
        choices=["none", "signatures", "smart"],
        default="smart",
        help="Compression strategy (default: smart)",
    )
    parser.add_argument(
        "-o", "--output",
        default=None,
        help="Write output to file instead of stdout",
    )
    parser.add_argument(
        "--copy",
        action="store_true",
        help="Copy output to clipboard (requires pyperclip)",
    )
    parser.add_argument(
        "--stdout",
        action="store_true",
        default=False,
        help="Force print to stdout even when using -o",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {_get_version()}",
    )

    args = parser.parse_args(argv)

    ctx = generate_context(
        path=args.path,
        query=args.query,
        focus=args.focus if args.focus else None,
        max_tokens=args.max_tokens,
        include_deps=not args.no_deps,
        depth=args.depth,
        compression=args.compression,
    )

    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(ctx.content)
        _log(f"Written to {args.output}")

    if args.copy:
        try:
            import pyperclip

            pyperclip.copy(ctx.content)
            _log("Copied to clipboard")
        except ImportError:
            _log("pyperclip not installed, skipping clipboard copy")

    if not args.output or args.stdout:
        sys.stdout.write(ctx.content)
        if ctx.content and not ctx.content.endswith("\n"):
            sys.stdout.write("\n")

    _log(
        f"{ctx.files_included}/{ctx.files_total} files, "
        f"{ctx.token_count:,} tokens ({_pct(ctx.token_count, ctx.config.max_tokens)}% of budget), "
        f"{ctx.files_compressed} compressed"
    )


def _pct(used: int, total: int) -> int:
    return int(used / total * 100) if total else 0


def _log(msg: str) -> None:
    sys.stderr.write(f"[codesurf] {msg}\n")


def _get_version() -> str:
    from codesurf import __version__

    return __version__


if __name__ == "__main__":
    main()
