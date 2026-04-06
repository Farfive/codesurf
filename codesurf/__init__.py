"""codesurf - Smart codebase context for LLMs."""

from __future__ import annotations

from pathlib import Path

from codesurf.compressor import SmartCompressor
from codesurf.formatter import OutputFormatter
from codesurf.models import ContextConfig, ContextOutput, Language, ProjectInfo
from codesurf.parser import PythonParser
from codesurf.ranker import RelevanceRanker
from codesurf.scanner import FileScanner

__version__ = "0.1.0"

__all__ = [
    "generate_context",
    "ContextConfig",
    "ContextOutput",
    "ProjectInfo",
    "__version__",
]


def generate_context(
    path: str = ".",
    query: str = "",
    focus: list[str] | None = None,
    max_tokens: int = 100_000,
    include_deps: bool = True,
    depth: int = 2,
    compression: str = "smart",
    show_tree: bool = True,
    show_deps: bool = True,
) -> ContextOutput:
    """One-function API. Scan project and generate LLM context."""
    config = ContextConfig(
        max_tokens=max_tokens,
        query=query,
        focus_paths=focus or [],
        include_deps=include_deps,
        depth=depth,
        compression=compression,
        show_tree=show_tree,
        show_deps=show_deps,
    )

    root = Path(path).resolve()
    scanner = FileScanner(root)
    project = scanner.scan()

    parser = PythonParser(root)
    for f in project.files:
        if f.language == Language.PYTHON:
            f.imports, f.exports, f.docstring = parser.parse_file(f.path, f.content)

    project.dependencies = parser.build_dependency_graph(project.files)

    ranker = RelevanceRanker()
    ranked_files = ranker.rank(project, config)

    compressor = SmartCompressor()
    files_with_content = compressor.compress(ranked_files, config)

    formatter = OutputFormatter()
    return formatter.format(project, files_with_content, config)
