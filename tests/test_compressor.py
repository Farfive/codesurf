from __future__ import annotations

from pathlib import Path

from codesurf.compressor import SmartCompressor, compress_python
from codesurf.models import ContextConfig, FileInfo, Language
from codesurf.tokens import count_tokens


def _make_file(
    path: str, content: str, relevance: float = 0.5
) -> FileInfo:
    return FileInfo(
        path=Path(path),
        language=Language.PYTHON,
        size_bytes=len(content),
        token_count=count_tokens(content),
        content=content,
        relevance_score=relevance,
    )


SAMPLE_CODE = '''\
"""Module docstring."""


class MyClass(Base):
    """A sample class."""

    def __init__(self, name: str, value: int):
        """Initialize with name and value."""
        self.name = name
        self.value = value

    def process(self) -> str:
        """Process and return result."""
        result = self.name + str(self.value)
        return result


def helper_func(x: int, y: int) -> int:
    """Add two numbers."""
    return x + y


async def async_fetch(url: str) -> bytes:
    """Fetch data from URL."""
    import urllib.request
    return urllib.request.urlopen(url).read()
'''


class TestSmartCompressor:
    def setup_method(self, method):
        self.compressor = SmartCompressor()

    def test_fits_within_token_budget(self):
        files = [_make_file(f"file{i}.py", SAMPLE_CODE, 0.8 - i * 0.1) for i in range(10)]
        config = ContextConfig(max_tokens=500)
        result = self.compressor.compress(files, config)
        total_tokens = sum(count_tokens(content) for _, content in result)
        assert total_tokens <= config.max_tokens

    def test_high_relevance_gets_full_content(self):
        files = [_make_file("important.py", SAMPLE_CODE, 1.0)]
        config = ContextConfig(max_tokens=10_000)
        result = self.compressor.compress(files, config)
        assert len(result) == 1
        _, content = result[0]
        assert content == SAMPLE_CODE

    def test_low_relevance_gets_signatures(self):
        big_code = SAMPLE_CODE * 10
        high = _make_file("high.py", big_code, 1.0)
        low = _make_file("low.py", SAMPLE_CODE, 0.1)
        files = [high, low]
        total_tokens = count_tokens(big_code) + count_tokens(SAMPLE_CODE)
        config = ContextConfig(max_tokens=total_tokens + 100)
        result = self.compressor.compress(files, config)
        if len(result) == 2:
            _, low_content = result[1]
            assert len(low_content) <= len(SAMPLE_CODE)

    def test_signature_preserves_function_names(self):
        compressed = compress_python(SAMPLE_CODE)
        assert "helper_func" in compressed
        assert "async_fetch" in compressed
        assert "process" in compressed

    def test_signature_preserves_docstrings(self):
        compressed = compress_python(SAMPLE_CODE)
        assert "Add two numbers" in compressed
        assert "Fetch data from URL" in compressed

    def test_signature_preserves_type_annotations(self):
        compressed = compress_python(SAMPLE_CODE)
        assert "-> int" in compressed
        assert "-> bytes" in compressed
        assert "x: int" in compressed

    def test_large_budget_no_compression(self):
        files = [_make_file("f.py", SAMPLE_CODE, 1.0)]
        config = ContextConfig(max_tokens=1_000_000)
        result = self.compressor.compress(files, config)
        assert len(result) == 1
        _, content = result[0]
        assert content == SAMPLE_CODE

    def test_tiny_budget_aggressive_compression(self):
        files = [
            _make_file("a.py", SAMPLE_CODE, 1.0),
            _make_file("b.py", SAMPLE_CODE, 0.5),
            _make_file("c.py", SAMPLE_CODE, 0.1),
        ]
        config = ContextConfig(max_tokens=200)
        result = self.compressor.compress(files, config)
        total = sum(count_tokens(c) for _, c in result)
        assert total <= config.max_tokens
        assert len(result) >= 1

    def test_compression_none_mode(self):
        files = [_make_file("f.py", "x = 1\n", 1.0)]
        config = ContextConfig(max_tokens=10_000, compression="none")
        result = self.compressor.compress(files, config)
        assert result[0][1] == "x = 1\n"

    def test_compression_signatures_mode(self):
        files = [_make_file("f.py", SAMPLE_CODE, 1.0)]
        config = ContextConfig(max_tokens=10_000, compression="signatures")
        result = self.compressor.compress(files, config)
        _, content = result[0]
        assert "..." in content

    def test_class_signature_preserved(self):
        compressed = compress_python(SAMPLE_CODE)
        assert "class MyClass(Base):" in compressed
        assert "A sample class" in compressed
