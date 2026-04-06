from __future__ import annotations

from pathlib import Path

import pytest

from codesurf.cli import main


class TestCli:
    def test_runs_without_error(self, sample_project: Path, capsys):
        main([str(sample_project)])
        captured = capsys.readouterr()
        assert "# Project:" in captured.out

    def test_query_flag(self, sample_project: Path, capsys):
        main([str(sample_project), "--query", "authentication"])
        captured = capsys.readouterr()
        assert "authentication" in captured.out

    def test_focus_flag(self, sample_project: Path, capsys):
        main([str(sample_project), "--focus", "src/auth/"])
        captured = capsys.readouterr()
        assert "# Project:" in captured.out

    def test_max_tokens_parsed(self, sample_project: Path, capsys):
        main([str(sample_project), "--max-tokens", "5000"])
        captured = capsys.readouterr()
        assert "# Project:" in captured.out

    def test_output_to_file(self, sample_project: Path, tmp_path: Path):
        out_file = tmp_path / "context.md"
        main([str(sample_project), "-o", str(out_file)])
        assert out_file.exists()
        content = out_file.read_text()
        assert "# Project:" in content

    def test_help_shows_usage(self, capsys):
        with pytest.raises(SystemExit) as exc:
            main(["--help"])
        assert exc.value.code == 0
        captured = capsys.readouterr()
        assert "codesurf" in captured.out

    def test_version_flag(self, capsys):
        with pytest.raises(SystemExit) as exc:
            main(["--version"])
        assert exc.value.code == 0
        captured = capsys.readouterr()
        assert "0.1.0" in captured.out

    def test_compression_flag(self, sample_project: Path, capsys):
        main([str(sample_project), "--compression", "signatures"])
        captured = capsys.readouterr()
        assert "# Project:" in captured.out

    def test_output_to_file_suppresses_stdout(self, sample_project: Path, tmp_path: Path, capsys):
        out_file = tmp_path / "out.md"
        main([str(sample_project), "-o", str(out_file)])
        captured = capsys.readouterr()
        assert captured.out == ""

    def test_depth_flag(self, sample_project: Path, capsys):
        main([str(sample_project), "--depth", "1", "--query", "auth"])
        captured = capsys.readouterr()
        assert "# Project:" in captured.out

    def test_no_deps_flag(self, sample_project: Path, capsys):
        main([str(sample_project), "--no-deps", "--query", "auth"])
        captured = capsys.readouterr()
        assert "# Project:" in captured.out
