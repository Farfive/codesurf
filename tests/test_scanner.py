from __future__ import annotations

from pathlib import Path

from codesurf.models import Language
from codesurf.scanner import FileScanner


class TestFileScanner:
    def test_finds_all_py_files(self, sample_project: Path):
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        py_files = [f for f in project.files if f.language == Language.PYTHON]
        names = {f.path.name for f in py_files}
        assert "main.py" in names
        assert "jwt.py" in names
        assert "routes.py" in names
        assert "user.py" in names

    def test_respects_gitignore(self, sample_project: Path):
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        names = {f.path.name for f in project.files}
        assert "main.cpython-39.pyc" not in names

    def test_ignores_pycache(self, sample_project: Path):
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        paths = [str(f.path) for f in project.files]
        assert not any("__pycache__" in p for p in paths)

    def test_ignores_venv(self, sample_project: Path):
        venv = sample_project / "venv"
        venv.mkdir()
        (venv / "somefile.py").write_text("x = 1")
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        paths = [str(f.path) for f in project.files]
        assert not any("venv" in p for p in paths)

    def test_counts_files_correctly(self, sample_project: Path):
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        assert len(project.files) >= 10

    def test_detects_python_language(self, sample_project: Path):
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        for f in project.files:
            if f.path.suffix == ".py":
                assert f.language == Language.PYTHON

    def test_detects_fastapi_framework(self, sample_project: Path):
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        assert project.framework == "fastapi"

    def test_handles_empty_directory(self, tmp_path: Path):
        empty = tmp_path / "empty_project"
        empty.mkdir()
        scanner = FileScanner(empty)
        project = scanner.scan()
        assert len(project.files) == 0

    def test_handles_non_utf8_file(self, sample_project: Path):
        bad_file = sample_project / "binary.py"
        bad_file.write_bytes(b"\x80\x81\x82\xff\xfe")
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        names = {f.path.name for f in project.files}
        assert "binary.py" not in names

    def test_reads_file_content(self, sample_project: Path):
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        main_file = next(f for f in project.files if f.path.name == "main.py")
        assert "def main():" in main_file.content

    def test_respects_codesurfignore(self, sample_project: Path):
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        paths = [str(f.path) for f in project.files]
        assert not any("secret" in p for p in paths)

    def test_project_name(self, sample_project: Path):
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        assert project.name == sample_project.name

    def test_token_count_positive(self, sample_project: Path):
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        for f in project.files:
            assert f.token_count > 0

    def test_total_tokens(self, sample_project: Path):
        scanner = FileScanner(sample_project)
        project = scanner.scan()
        assert project.total_tokens > 0
        assert project.total_tokens == sum(f.token_count for f in project.files)

    def test_gitignore_negation(self, tmp_path: Path):
        (tmp_path / ".gitignore").write_text("*.py\n!important.py\n")
        (tmp_path / "ignored.py").write_text("x = 1\n")
        (tmp_path / "important.py").write_text("y = 2\n")
        scanner = FileScanner(tmp_path)
        project = scanner.scan()
        names = {f.path.name for f in project.files}
        assert "important.py" in names
        assert "ignored.py" not in names

    def test_gitignore_doublestar(self, tmp_path: Path):
        (tmp_path / ".gitignore").write_text("**/generated/*.py\n")
        gen = tmp_path / "src" / "generated"
        gen.mkdir(parents=True)
        (gen / "output.py").write_text("x = 1\n")
        (tmp_path / "src" / "real.py").write_text("y = 2\n")
        scanner = FileScanner(tmp_path)
        project = scanner.scan()
        names = {f.path.name for f in project.files}
        assert "real.py" in names
        assert "output.py" not in names

    def test_symlink_skipped(self, tmp_path: Path):
        real = tmp_path / "real.py"
        real.write_text("x = 1\n")
        link = tmp_path / "link.py"
        link.symlink_to(real)
        scanner = FileScanner(tmp_path)
        project = scanner.scan()
        names = {f.path.name for f in project.files}
        assert "real.py" in names
        assert "link.py" not in names
