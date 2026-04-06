from __future__ import annotations

import fnmatch
import logging
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from codesurf.models import FileInfo, Language, ProjectInfo
from codesurf.tokens import count_tokens

logger = logging.getLogger(__name__)

ALWAYS_IGNORE_DIRS = {
    "__pycache__",
    "node_modules",
    ".git",
    "venv",
    ".venv",
    "env",
    ".env",
    "dist",
    "build",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".egg-info",
    ".eggs",
}

ALWAYS_IGNORE_PATTERNS = [
    "*.pyc",
    "*.pyo",
    "*.egg-info",
    "*.lock",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.bmp",
    "*.ico",
    "*.svg",
    "*.webp",
    "*.woff",
    "*.woff2",
    "*.ttf",
    "*.eot",
    "*.otf",
    "*.zip",
    "*.tar",
    "*.gz",
    "*.bz2",
    "*.rar",
    "*.7z",
    "*.exe",
    "*.dll",
    "*.so",
    "*.dylib",
    "*.bin",
    "*.dat",
    "*.db",
    "*.sqlite",
    "*.sqlite3",
    "*.pdf",
    "*.mp3",
    "*.mp4",
    "*.wav",
    "*.avi",
    "*.mov",
    "*.min.js",
    "*.min.css",
    "*.map",
]

MAX_FILE_SIZE = 500 * 1024  # 500KB

EXTENSION_MAP: dict[str, Language] = {
    ".py": Language.PYTHON,
    ".js": Language.JAVASCRIPT,
    ".jsx": Language.JAVASCRIPT,
    ".ts": Language.TYPESCRIPT,
    ".tsx": Language.TYPESCRIPT,
}


class FileScanner:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self._ignore_patterns: list[str] = []

    def scan(self) -> ProjectInfo:
        """Walk project tree, collect FileInfo for each source file."""
        self._ignore_patterns = self._load_ignore_patterns()
        files: list[FileInfo] = []
        language_counts: dict[Language, int] = defaultdict(int)
        total_tokens = 0

        for filepath in self._walk():
            file_info = self._process_file(filepath)
            if file_info is not None:
                files.append(file_info)
                language_counts[file_info.language] += 1
                total_tokens += file_info.token_count

        framework = self._detect_framework(files)
        git_branch = self._detect_git_branch()

        return ProjectInfo(
            root=self.root,
            name=self.root.name,
            files=files,
            language_breakdown=dict(language_counts),
            framework=framework,
            total_tokens=total_tokens,
            git_branch=git_branch,
        )

    def _walk(self):
        """Yield relative paths to all non-ignored source files."""
        for path in sorted(self.root.rglob("*")):
            if not path.is_file():
                continue
            if path.is_symlink():
                continue
            rel = path.relative_to(self.root)
            if self._is_ignored(rel):
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > MAX_FILE_SIZE:
                logger.debug("Skipping large file: %s", rel)
                continue
            if self._detect_language(rel) == Language.UNKNOWN:
                continue
            yield rel

    def _is_ignored(self, rel_path: Path) -> bool:
        parts = rel_path.parts
        for part in parts:
            if part in ALWAYS_IGNORE_DIRS:
                return True
            for pat in ALWAYS_IGNORE_PATTERNS:
                if fnmatch.fnmatch(part, pat):
                    return True

        rel_str = str(rel_path)
        ignored = False
        for pattern in self._ignore_patterns:
            negate = pattern.startswith("!")
            pat = pattern[1:] if negate else pattern

            if self._pattern_matches(pat, rel_str, rel_path.name, parts):
                ignored = not negate

        return ignored

    def _pattern_matches(
        self, pat: str, rel_str: str, filename: str, parts: tuple[str, ...]
    ) -> bool:
        """Test whether a single gitignore pattern matches a relative path."""
        is_dir_only = pat.endswith("/")
        pat = pat.rstrip("/")

        if pat.startswith("**/"):
            pat_tail = pat[3:]
            if fnmatch.fnmatch(rel_str, pat_tail):
                return True
            if fnmatch.fnmatch(rel_str, "*/" + pat_tail):
                return True
            return fnmatch.fnmatch(rel_str, "**/" + pat_tail)

        if "**" in pat:
            regex = pat.replace("**", "DOUBLESTAR")
            regex = fnmatch.translate(regex)
            regex = regex.replace("DOUBLESTAR", ".*")
            return bool(re.match(regex, rel_str))

        if "/" in pat:
            return fnmatch.fnmatch(rel_str, pat)

        if fnmatch.fnmatch(filename, pat):
            return True

        if is_dir_only:
            return any(fnmatch.fnmatch(p, pat) for p in parts)

        return fnmatch.fnmatch(rel_str, pat)

    def _load_ignore_patterns(self) -> list[str]:
        patterns: list[str] = []
        for name in (".gitignore", ".codesurfignore"):
            ignore_file = self.root / name
            if ignore_file.is_file():
                try:
                    for line in ignore_file.read_text(encoding="utf-8").splitlines():
                        line = line.strip()
                        if line and not line.startswith("#"):
                            patterns.append(line)
                except OSError:
                    logger.warning("Could not read %s", ignore_file)
        return patterns

    def _detect_language(self, rel_path: Path) -> Language:
        return EXTENSION_MAP.get(rel_path.suffix.lower(), Language.UNKNOWN)

    def _process_file(self, rel_path: Path) -> FileInfo | None:
        abs_path = self.root / rel_path
        try:
            content = abs_path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            logger.warning("Could not read file: %s", rel_path)
            return None

        size = abs_path.stat().st_size
        lang = self._detect_language(rel_path)
        tokens = count_tokens(content)

        return FileInfo(
            path=rel_path,
            language=lang,
            size_bytes=size,
            token_count=tokens,
            content=content,
        )

    def _detect_framework(self, files: list[FileInfo]) -> str:
        filenames = {f.path.name for f in files}

        if "manage.py" in filenames:
            for f in files:
                if f.path.name == "settings.py":
                    return "django"

        req_file = self.root / "requirements.txt"
        if req_file.is_file():
            try:
                req_content = req_file.read_text(encoding="utf-8").lower()
                if "fastapi" in req_content:
                    return "fastapi"
                if "flask" in req_content:
                    return "flask"
                if "django" in req_content:
                    return "django"
            except OSError:
                pass

        for f in files:
            if f.language == Language.PYTHON and "fastapi" in f.content.lower():
                if "from fastapi" in f.content or "import fastapi" in f.content:
                    return "fastapi"

        for f in files:
            if f.language == Language.PYTHON and (
                "from flask" in f.content or "import flask" in f.content
            ):
                return "flask"

        for name in ("next.config.js", "next.config.ts", "next.config.mjs"):
            if name in filenames:
                return "nextjs"

        pkg_json = self.root / "package.json"
        if pkg_json.is_file():
            try:
                content = pkg_json.read_text(encoding="utf-8")
                if '"react"' in content:
                    return "react"
            except OSError:
                pass

        setup_py = self.root / "setup.py"
        pyproject = self.root / "pyproject.toml"
        if setup_py.is_file() or pyproject.is_file():
            return "python-package"

        return "unknown"

    def _detect_git_branch(self) -> str:
        try:
            result = subprocess.run(
                ["git", "branch", "--show-current"],
                capture_output=True,
                text=True,
                cwd=self.root,
                timeout=5,
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
        return ""
