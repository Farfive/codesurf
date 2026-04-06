from __future__ import annotations

from pathlib import Path

from codesurf.models import ContextConfig, DependencyEdge, FileInfo, Language, ProjectInfo
from codesurf.ranker import RelevanceRanker


def _make_project(files: list[FileInfo], deps: list[DependencyEdge] | None = None) -> ProjectInfo:
    return ProjectInfo(
        root=Path("/project"),
        name="test",
        files=files,
        dependencies=deps or [],
        language_breakdown={Language.PYTHON: len(files)},
        framework="unknown",
        total_tokens=sum(f.token_count for f in files),
    )


def _make_file(path: str, exports: list[str] | None = None, token_count: int = 100) -> FileInfo:
    return FileInfo(
        path=Path(path),
        language=Language.PYTHON,
        size_bytes=token_count * 4,
        token_count=token_count,
        exports=exports or [],
        content="",
    )


class TestRelevanceRanker:
    def setup_method(self, method):
        self.ranker = RelevanceRanker()

    def test_query_auth_ranks_auth_files_highest(self):
        files = [
            _make_file("src/auth/jwt.py", ["def create_token()"]),
            _make_file("src/db.py", ["def get_db()"]),
            _make_file("src/models/user.py", ["class User"]),
        ]
        project = _make_project(files)
        config = ContextConfig(query="authentication")
        self.ranker.rank(project, config)
        assert files[0].relevance_score > files[1].relevance_score

    def test_query_database_ranks_db_high(self):
        files = [
            _make_file("src/auth/jwt.py", ["def create_token()"]),
            _make_file("src/db.py", ["def get_db()", "class DatabaseEngine"]),
            _make_file("src/api/routes.py"),
        ]
        project = _make_project(files)
        config = ContextConfig(query="database connection")
        self.ranker.rank(project, config)
        db_file = next(f for f in files if "db.py" in str(f.path))
        assert db_file.relevance_score > 0.0

    def test_focus_gives_score_1(self):
        files = [
            _make_file("src/auth/jwt.py"),
            _make_file("src/auth/oauth.py"),
            _make_file("src/db.py"),
        ]
        project = _make_project(files)
        config = ContextConfig(focus_paths=["src/auth/"])
        self.ranker.rank(project, config)
        for f in files:
            if "auth" in str(f.path):
                assert f.relevance_score == 1.0

    def test_focus_deps_get_high_score(self):
        files = [
            _make_file("src/auth/jwt.py"),
            _make_file("src/models/user.py"),
            _make_file("src/api/routes.py"),
        ]
        deps = [
            DependencyEdge(
                source=Path("src/auth/jwt.py"),
                target=Path("src/models/user.py"),
                symbols=["User"],
            )
        ]
        project = _make_project(files, deps)
        config = ContextConfig(focus_paths=["src/auth/"])
        self.ranker.rank(project, config)
        user_file = next(f for f in files if "user.py" in str(f.path))
        assert user_file.relevance_score > 0.0

    def test_no_relevance_gets_zero(self):
        files = [
            _make_file("src/auth/jwt.py"),
            _make_file("src/unrelated/foo.py"),
        ]
        project = _make_project(files)
        config = ContextConfig(focus_paths=["src/auth/"])
        self.ranker.rank(project, config)
        foo = next(f for f in files if "foo.py" in str(f.path))
        assert foo.relevance_score == 0.0

    def test_no_query_uses_importance(self):
        files = [
            _make_file("src/models.py"),
            _make_file("src/__init__.py"),
        ]
        project = _make_project(files)
        config = ContextConfig()
        self.ranker.rank(project, config)
        models = next(f for f in files if f.path.name == "models.py")
        init = next(f for f in files if f.path.name == "__init__.py")
        assert models.relevance_score > init.relevance_score

    def test_init_gets_lower_score(self):
        files = [
            _make_file("src/__init__.py"),
            _make_file("src/app.py"),
        ]
        project = _make_project(files)
        config = ContextConfig()
        self.ranker.rank(project, config)
        init = next(f for f in files if f.path.name == "__init__.py")
        app = next(f for f in files if f.path.name == "app.py")
        assert init.relevance_score < app.relevance_score

    def test_test_files_get_lower_score(self):
        files = [
            _make_file("tests/test_auth.py"),
            _make_file("src/auth/jwt.py", ["def create_token()"]),
        ]
        project = _make_project(files)
        config = ContextConfig(query="authentication")
        self.ranker.rank(project, config)
        test = next(f for f in files if "test_" in str(f.path))
        jwt = next(f for f in files if "jwt" in str(f.path))
        assert test.relevance_score < jwt.relevance_score

    def test_test_query_boosts_test_files(self):
        files = [
            _make_file("tests/test_auth.py"),
            _make_file("src/utils.py"),
        ]
        project = _make_project(files)
        config = ContextConfig(query="test authentication")
        self.ranker.rank(project, config)
        test = next(f for f in files if "test_" in str(f.path))
        assert test.relevance_score > 0.0

    def test_high_in_degree_bonus(self):
        files = [
            _make_file("src/core.py"),
            _make_file("src/a.py"),
            _make_file("src/b.py"),
            _make_file("src/c.py"),
        ]
        deps = [
            DependencyEdge(source=Path("src/a.py"), target=Path("src/core.py"), symbols=[]),
            DependencyEdge(source=Path("src/b.py"), target=Path("src/core.py"), symbols=[]),
            DependencyEdge(source=Path("src/c.py"), target=Path("src/core.py"), symbols=[]),
        ]
        project = _make_project(files, deps)
        config = ContextConfig()
        self.ranker.rank(project, config)
        core = next(f for f in files if "core" in str(f.path))
        a = next(f for f in files if str(f.path).endswith("a.py"))
        assert core.relevance_score > a.relevance_score

    def test_empty_query_no_focus_still_ranks(self):
        files = [
            _make_file("src/main.py"),
            _make_file("src/helpers.py"),
        ]
        project = _make_project(files)
        config = ContextConfig()
        self.ranker.rank(project, config)
        for f in files:
            assert f.relevance_score > 0.0
