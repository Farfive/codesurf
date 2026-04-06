from __future__ import annotations

from pathlib import Path

from codesurf.compressor import compress_python
from codesurf.formatter import OutputFormatter
from codesurf.models import (
    ContextConfig,
    DependencyEdge,
    FileInfo,
    Language,
    ProjectInfo,
)
from codesurf.tokens import count_tokens


def _make_project_and_files():
    files = [
        FileInfo(
            path=Path("src/main.py"),
            language=Language.PYTHON,
            size_bytes=100,
            token_count=25,
            content='def main():\n    print("hello")\n',
            relevance_score=1.0,
        ),
        FileInfo(
            path=Path("src/utils.py"),
            language=Language.PYTHON,
            size_bytes=80,
            token_count=20,
            content="def helper():\n    pass\n",
            relevance_score=0.5,
        ),
    ]
    project = ProjectInfo(
        root=Path("/project"),
        name="myproject",
        files=files,
        dependencies=[
            DependencyEdge(
                source=Path("src/main.py"),
                target=Path("src/utils.py"),
                symbols=["helper"],
            )
        ],
        language_breakdown={Language.PYTHON: 2},
        framework="fastapi",
        total_tokens=45,
        git_branch="main",
    )
    files_with_content = [(f, f.content) for f in files]
    return project, files, files_with_content


class TestOutputFormatter:
    def setup_method(self, method):
        self.formatter = OutputFormatter()

    def test_output_starts_with_project_header(self):
        project, _, fwc = _make_project_and_files()
        config = ContextConfig()
        output = self.formatter.format(project, fwc, config)
        assert output.content.startswith("# Project: myproject")

    def test_contains_project_tree(self):
        project, _, fwc = _make_project_and_files()
        config = ContextConfig(show_tree=True)
        output = self.formatter.format(project, fwc, config)
        assert "## Structure" in output.content

    def test_contains_file_content_in_code_blocks(self):
        project, _, fwc = _make_project_and_files()
        config = ContextConfig()
        output = self.formatter.format(project, fwc, config)
        assert "```python" in output.content
        assert 'print("hello")' in output.content

    def test_contains_dependency_graph(self):
        project, _, fwc = _make_project_and_files()
        config = ContextConfig(show_deps=True)
        output = self.formatter.format(project, fwc, config)
        assert "## Dependency graph" in output.content
        assert "src/main.py -> src/utils.py" in output.content

    def test_token_count_accuracy(self):
        project, _, fwc = _make_project_and_files()
        config = ContextConfig()
        output = self.formatter.format(project, fwc, config)
        actual = count_tokens(output.content)
        assert abs(output.token_count - actual) / max(actual, 1) < 0.1

    def test_compressed_files_marked(self):
        project, files, _ = _make_project_and_files()
        compressed_content = compress_python(files[1].content)
        fwc = [(files[0], files[0].content), (files[1], compressed_content)]
        config = ContextConfig()
        output = self.formatter.format(project, fwc, config)
        assert "[COMPRESSED" in output.content

    def test_files_included_count(self):
        project, _, fwc = _make_project_and_files()
        config = ContextConfig()
        output = self.formatter.format(project, fwc, config)
        assert output.files_included == 2
        assert output.files_total == 2

    def test_no_deps_section_when_disabled(self):
        project, _, fwc = _make_project_and_files()
        config = ContextConfig(show_deps=False)
        output = self.formatter.format(project, fwc, config)
        assert "## Dependency graph" not in output.content
