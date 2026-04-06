from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class Language(Enum):
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    UNKNOWN = "unknown"


@dataclass
class FileInfo:
    path: Path
    language: Language
    size_bytes: int
    token_count: int
    imports: list[str] = field(default_factory=list)
    exports: list[str] = field(default_factory=list)
    docstring: str = ""
    content: str = ""
    relevance_score: float = 0.0


@dataclass
class DependencyEdge:
    source: Path
    target: Path
    symbols: list[str] = field(default_factory=list)


@dataclass
class ProjectInfo:
    root: Path
    name: str
    files: list[FileInfo] = field(default_factory=list)
    dependencies: list[DependencyEdge] = field(default_factory=list)
    language_breakdown: dict[Language, int] = field(default_factory=dict)
    framework: str = "unknown"
    total_tokens: int = 0
    git_branch: str = ""


@dataclass
class ContextConfig:
    max_tokens: int = 100_000
    query: str = ""
    focus_paths: list[str] = field(default_factory=list)
    include_deps: bool = True
    depth: int = 2
    compression: str = "smart"
    show_tree: bool = True
    show_deps: bool = True


@dataclass
class ContextOutput:
    content: str
    token_count: int
    files_included: int
    files_total: int
    files_compressed: int
    config: ContextConfig
