from __future__ import annotations

from pathlib import Path

from codesurf import generate_context
from codesurf.tokens import count_tokens


class TestIntegration:
    def test_full_pipeline(self, sample_project: Path):
        ctx = generate_context(str(sample_project))
        assert ctx.content.startswith("# Project:")
        assert ctx.files_included > 0
        assert ctx.token_count > 0

    def test_query_authentication(self, sample_project: Path):
        ctx = generate_context(str(sample_project), query="authentication")
        content_lower = ctx.content.lower()
        assert "jwt" in content_lower
        assert ctx.files_included > 0

    def test_focus_auth_includes_deps(self, sample_project: Path):
        ctx = generate_context(str(sample_project), focus=["src/auth/"])
        assert ctx.files_included > 0
        assert "jwt" in ctx.content.lower() or "auth" in ctx.content.lower()

    def test_output_within_budget(self, sample_project: Path):
        budget = 50_000
        ctx = generate_context(str(sample_project), max_tokens=budget)
        assert ctx.token_count <= budget

    def test_python_api_consistency(self, sample_project: Path):
        ctx = generate_context(str(sample_project), query="user model")
        actual_tokens = count_tokens(ctx.content)
        assert abs(ctx.token_count - actual_tokens) / max(actual_tokens, 1) < 0.1

    def test_small_budget_still_works(self, sample_project: Path):
        ctx = generate_context(str(sample_project), max_tokens=500)
        assert ctx.files_included >= 1
        assert ctx.token_count <= 500

    def test_no_deps_excludes_dependency_boost(self, sample_project: Path):
        ctx_deps = generate_context(
            str(sample_project), query="auth", include_deps=True
        )
        ctx_no = generate_context(
            str(sample_project), query="auth", include_deps=False
        )
        assert ctx_deps.files_included >= ctx_no.files_included

    def test_compression_signatures(self, sample_project: Path):
        ctx = generate_context(str(sample_project), compression="signatures")
        assert ctx.files_compressed > 0

    def test_compression_none(self, sample_project: Path):
        ctx = generate_context(str(sample_project), compression="none")
        assert ctx.files_compressed == 0

    def test_show_tree_false(self, sample_project: Path):
        ctx = generate_context(str(sample_project), show_tree=False)
        assert "## Structure" not in ctx.content

    def test_show_deps_false(self, sample_project: Path):
        ctx = generate_context(str(sample_project), show_deps=False)
        assert "## Dependency graph" not in ctx.content

    def test_header_token_count_matches_actual(self, sample_project: Path):
        ctx = generate_context(str(sample_project), query="auth")
        actual = count_tokens(ctx.content)
        assert abs(ctx.token_count - actual) / max(actual, 1) < 0.05
