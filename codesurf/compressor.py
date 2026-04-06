from __future__ import annotations

import ast
import logging

from codesurf.models import ContextConfig, FileInfo, Language
from codesurf.tokens import count_tokens

logger = logging.getLogger(__name__)

OVERHEAD_RESERVE_FRACTION = 0.35
SWITCH_THRESHOLD = 0.80


class SmartCompressor:
    def compress(
        self, files: list[FileInfo], config: ContextConfig
    ) -> list[tuple[FileInfo, str]]:
        """Return (file, content_to_include) pairs fitting within token budget.

        High-relevance files get full content; lower ones get signatures only.
        """
        if config.compression == "none":
            return self._no_compression(files, config)
        if config.compression == "signatures":
            return self._all_signatures(files, config)
        return self._smart_compression(files, config)

    def _smart_compression(
        self, files: list[FileInfo], config: ContextConfig
    ) -> list[tuple[FileInfo, str]]:
        budget = int(config.max_tokens * (1 - OVERHEAD_RESERVE_FRACTION))
        switch_at = int(config.max_tokens * SWITCH_THRESHOLD)
        used = 0
        result: list[tuple[FileInfo, str]] = []
        switched = False

        for f in files:
            if used >= budget:
                break

            if not switched and used < switch_at:
                content = f.content
                tokens = f.token_count
                if used + tokens > budget:
                    content = self._compress_file(f)
                    tokens = count_tokens(content)
                if used + tokens > budget:
                    continue
                result.append((f, content))
                used += tokens
            else:
                switched = True
                content = self._compress_file(f)
                tokens = count_tokens(content)
                if used + tokens > budget:
                    continue
                result.append((f, content))
                used += tokens

        return result

    def _no_compression(
        self, files: list[FileInfo], config: ContextConfig
    ) -> list[tuple[FileInfo, str]]:
        budget = int(config.max_tokens * (1 - OVERHEAD_RESERVE_FRACTION))
        used = 0
        result: list[tuple[FileInfo, str]] = []
        for f in files:
            if used + f.token_count > budget:
                continue
            result.append((f, f.content))
            used += f.token_count
        return result

    def _all_signatures(
        self, files: list[FileInfo], config: ContextConfig
    ) -> list[tuple[FileInfo, str]]:
        budget = int(config.max_tokens * (1 - OVERHEAD_RESERVE_FRACTION))
        used = 0
        result: list[tuple[FileInfo, str]] = []
        for f in files:
            content = self._compress_file(f)
            tokens = count_tokens(content)
            if used + tokens > budget:
                continue
            result.append((f, content))
            used += tokens
        return result

    def _compress_file(self, f: FileInfo) -> str:
        if f.language == Language.PYTHON:
            return compress_python(f.content)
        return _truncate_non_python(f.content)


def compress_python(content: str) -> str:
    """Extract signatures, docstrings, and class/function structure from Python source."""
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return _truncate_non_python(content)

    lines: list[str] = []
    _extract_node_signatures(tree, lines, indent=0)
    return "\n".join(lines)


def _extract_node_signatures(
    node: ast.AST, lines: list[str], indent: int
) -> None:
    prefix = "    " * indent
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            keyword = "async def" if isinstance(child, ast.AsyncFunctionDef) else "def"
            sig = _build_signature(child)
            lines.append(f"{prefix}{keyword} {sig}:")
            doc = ast.get_docstring(child)
            if doc:
                first_line = doc.split("\n")[0]
                lines.append(f'{prefix}    """{first_line}"""')
            lines.append(f"{prefix}    ...")
            lines.append("")
        elif isinstance(child, ast.ClassDef):
            bases = ", ".join(_get_name(b) for b in child.bases)
            if bases:
                lines.append(f"{prefix}class {child.name}({bases}):")
            else:
                lines.append(f"{prefix}class {child.name}:")
            doc = ast.get_docstring(child)
            if doc:
                first_line = doc.split("\n")[0]
                lines.append(f'{prefix}    """{first_line}"""')
            _extract_node_signatures(child, lines, indent + 1)
            lines.append("")


def _build_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = node.args
    parts: list[str] = []

    all_args = list(args.args)
    for arg in all_args:
        ann = f": {_get_name(arg.annotation)}" if arg.annotation else ""
        parts.append(f"{arg.arg}{ann}")

    if args.vararg:
        ann = f": {_get_name(args.vararg.annotation)}" if args.vararg.annotation else ""
        parts.append(f"*{args.vararg.arg}{ann}")

    for arg in args.kwonlyargs:
        ann = f": {_get_name(arg.annotation)}" if arg.annotation else ""
        parts.append(f"{arg.arg}{ann}")

    if args.kwarg:
        ann = f": {_get_name(args.kwarg.annotation)}" if args.kwarg.annotation else ""
        parts.append(f"**{args.kwarg.arg}{ann}")

    ret = f" -> {_get_name(node.returns)}" if node.returns else ""
    return f"{node.name}({', '.join(parts)}){ret}"


def _get_name(node: ast.expr | None) -> str:
    if node is None:
        return ""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        value = _get_name(node.value)
        return f"{value}.{node.attr}" if value else node.attr
    if isinstance(node, ast.Constant):
        return repr(node.value)
    if isinstance(node, ast.Subscript):
        return f"{_get_name(node.value)}[{_get_name(node.slice)}]"
    return ""


def _truncate_non_python(content: str) -> str:
    """For non-Python files, keep first 50 and last 20 lines."""
    source_lines = content.splitlines()
    if len(source_lines) <= 70:
        return content
    head = source_lines[:50]
    tail = source_lines[-20:]
    skipped = len(source_lines) - 70
    return "\n".join(head + [f"# ... [{skipped} lines truncated] ..."] + tail)
