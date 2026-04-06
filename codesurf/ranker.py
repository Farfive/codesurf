from __future__ import annotations

import logging
import re
from collections import defaultdict, deque
from pathlib import Path

from codesurf.models import ContextConfig, DependencyEdge, FileInfo, ProjectInfo

logger = logging.getLogger(__name__)

W_PATH = 0.3
W_SYMBOL = 0.3
W_DEP_PROXIMITY = 0.2
W_IMPORTANCE = 0.2

IMPORTANT_NAMES = {"models.py", "schemas.py", "types.py"}
ENTRY_NAMES = {"main.py", "app.py", "manage.py", "server.py", "wsgi.py", "asgi.py"}
LOW_IMPORTANCE_NAMES = {"__init__.py", "conftest.py"}
TEST_PATTERN = re.compile(r"(^|/)tests?/|test_|_test\.py$")


class RelevanceRanker:
    def rank(self, project: ProjectInfo, config: ContextConfig) -> list[FileInfo]:
        """Score and sort files by relevance. Mutates each file's relevance_score."""
        in_degree = self._compute_in_degree(project.dependencies)
        max_in_degree = max(in_degree.values()) if in_degree else 1

        query_keywords = _extract_keywords(config.query)
        focus_set = self._resolve_focus(project, config.focus_paths)

        if focus_set:
            self._apply_focus_scores(project, focus_set, config)
        elif query_keywords:
            matched: set[str] = set()

            for f in project.files:
                path_score = self._path_score(f, query_keywords)
                symbol_score = self._symbol_score(f, query_keywords)
                importance = self._importance_score(
                    f, in_degree, max_in_degree, query_keywords
                )
                f.relevance_score = (
                    W_PATH * path_score + W_SYMBOL * symbol_score + W_IMPORTANCE * importance
                )
                if path_score > 0 or symbol_score > 0:
                    matched.add(str(f.path))

            if config.include_deps:
                adj = self._build_adjacency(project.dependencies)
                dep_scores = self._bfs_proximity(matched, adj, config.depth)
                for f in project.files:
                    dep_score = dep_scores.get(str(f.path), 0.0)
                    f.relevance_score += W_DEP_PROXIMITY * dep_score
        else:
            for f in project.files:
                f.relevance_score = self._importance_score(
                    f, in_degree, max_in_degree, query_keywords
                )

        project.files.sort(key=lambda f: f.relevance_score, reverse=True)
        return project.files

    def _resolve_focus(
        self, project: ProjectInfo, focus_paths: list[str]
    ) -> set[str]:
        if not focus_paths:
            return set()
        focused: set[str] = set()
        for fp in focus_paths:
            fp_norm = fp.rstrip("/")
            for f in project.files:
                fstr = str(f.path)
                if fstr == fp_norm or fstr.startswith(fp_norm + "/"):
                    focused.add(fstr)
        return focused

    def _apply_focus_scores(
        self, project: ProjectInfo, focus_set: set[str], config: ContextConfig
    ) -> None:
        adj = self._build_adjacency(project.dependencies)
        dep_scores = self._bfs_proximity(focus_set, adj, config.depth)

        for f in project.files:
            fstr = str(f.path)
            if fstr in focus_set:
                f.relevance_score = 1.0
            else:
                f.relevance_score = dep_scores.get(fstr, 0.0)

    def _path_score(self, f: FileInfo, keywords: list[str]) -> float:
        path_str = str(f.path).lower()
        parts = Path(path_str).parts
        score = 0.0
        for kw in keywords:
            if any(kw == p for p in parts):
                score = max(score, 1.0)
            elif kw in path_str:
                score = max(score, 0.5)
            elif any(p in kw for p in parts if len(p) >= 3):
                score = max(score, 0.7)
        return score

    def _symbol_score(self, f: FileInfo, keywords: list[str]) -> float:
        score = 0.0
        exports_lower = [e.lower() for e in f.exports]
        docstring_lower = f.docstring.lower()
        for kw in keywords:
            for exp in exports_lower:
                if kw in exp:
                    score = max(score, 1.0)
                    break
            if kw in docstring_lower:
                score = max(score, 0.5)
        return score

    def _importance_score(
        self,
        f: FileInfo,
        in_degree: dict[str, int],
        max_in_degree: int,
        query_keywords: list[str],
    ) -> float:
        name = f.path.name
        fstr = str(f.path)
        score = 0.5

        if name in IMPORTANT_NAMES:
            score = 0.8
        elif name in ENTRY_NAMES:
            score = 0.7
        elif name in LOW_IMPORTANCE_NAMES:
            score = 0.3

        is_test = bool(TEST_PATTERN.search(fstr))
        if is_test:
            if any("test" in kw for kw in query_keywords):
                score = max(score, 0.6)
            else:
                score = min(score, 0.2)

        deg = in_degree.get(fstr, 0)
        if max_in_degree > 0:
            score += 0.2 * (deg / max_in_degree)

        if f.token_count < 200:
            score += 0.05
        elif f.token_count > 2000:
            score -= 0.05

        return min(max(score, 0.0), 1.0)

    def _compute_in_degree(self, edges: list[DependencyEdge]) -> dict[str, int]:
        deg: dict[str, int] = defaultdict(int)
        for e in edges:
            deg[str(e.target)] += 1
        return deg

    def _build_adjacency(
        self, edges: list[DependencyEdge]
    ) -> dict[str, set[str]]:
        """Bidirectional adjacency for BFS proximity."""
        adj: dict[str, set[str]] = defaultdict(set)
        for e in edges:
            s, t = str(e.source), str(e.target)
            adj[s].add(t)
            adj[t].add(s)
        return adj

    def _bfs_proximity(
        self, seeds: set[str], adj: dict[str, set[str]], max_depth: int
    ) -> dict[str, float]:
        scores: dict[str, float] = {}
        visited: set[str] = set()
        queue: deque[tuple[str, int]] = deque()

        for s in seeds:
            queue.append((s, 0))
            visited.add(s)

        while queue:
            node, depth = queue.popleft()
            if depth > 0:
                score = 1.0 / depth
                scores[node] = max(scores.get(node, 0.0), score)
            if depth < max_depth:
                for neighbor in adj.get(node, set()):
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append((neighbor, depth + 1))
        return scores


def _extract_keywords(query: str) -> list[str]:
    if not query:
        return []
    stop_words = {
        "how", "does", "the", "a", "an", "is", "are", "what", "where", "when",
        "why", "do", "in", "of", "to", "for", "and", "or", "this", "that",
        "it", "with", "from", "by", "on", "at", "work", "works", "about",
    }
    words = re.findall(r"[a-zA-Z_]+", query.lower())
    return [w for w in words if w not in stop_words and len(w) > 1]
