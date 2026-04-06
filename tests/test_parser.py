from __future__ import annotations

from pathlib import Path

from codesurf.models import FileInfo, Language
from codesurf.parser import PythonParser


class TestPythonParser:
    def setup_method(self, method):
        self.parser = PythonParser(Path("/fake/root"))

    def test_extracts_import_statements(self):
        content = "import os\nimport sys\n"
        imports, _, _ = self.parser.parse_file(Path("test.py"), content)
        assert "os" in imports
        assert "sys" in imports

    def test_extracts_from_import_statements(self):
        content = "from pathlib import Path\nfrom os.path import join\n"
        imports, _, _ = self.parser.parse_file(Path("test.py"), content)
        assert "pathlib" in imports
        assert "os.path" in imports

    def test_extracts_relative_imports(self):
        content = "from .module import func\nfrom ..other import thing\n"
        imports, _, _ = self.parser.parse_file(
            Path("src/auth/jwt.py"), content
        )
        assert len(imports) >= 1

    def test_extracts_function_definitions(self):
        content = "def hello(name: str) -> str:\n    return f'hi {name}'\n"
        _, exports, _ = self.parser.parse_file(Path("test.py"), content)
        assert any("hello" in e for e in exports)

    def test_extracts_class_definitions(self):
        content = "class MyClass(Base):\n    def method(self):\n        pass\n"
        _, exports, _ = self.parser.parse_file(Path("test.py"), content)
        assert any("MyClass" in e for e in exports)
        assert any("Base" in e for e in exports)

    def test_extracts_module_docstring(self):
        content = '"""This is the docstring."""\n\nx = 1\n'
        _, _, docstring = self.parser.parse_file(Path("test.py"), content)
        assert docstring == "This is the docstring."

    def test_extracts_async_functions(self):
        content = "async def fetch(url: str) -> bytes:\n    pass\n"
        _, exports, _ = self.parser.parse_file(Path("test.py"), content)
        assert any("async def fetch" in e for e in exports)

    def test_handles_syntax_error(self):
        content = "def broken(\n"
        imports, exports, docstring = self.parser.parse_file(
            Path("bad.py"), content
        )
        assert imports == []
        assert exports == []
        assert docstring == ""

    def test_handles_no_imports(self):
        content = "x = 1\ny = 2\n"
        imports, _, _ = self.parser.parse_file(Path("test.py"), content)
        assert imports == []

    def test_extracts_constants(self):
        content = "MAX_SIZE = 100\nMIN_SIZE = 10\nlower_var = 5\n"
        _, exports, _ = self.parser.parse_file(Path("test.py"), content)
        assert "MAX_SIZE" in exports
        assert "MIN_SIZE" in exports
        assert "lower_var" not in exports

    def test_class_with_methods(self):
        content = (
            "class Foo:\n"
            "    def bar(self):\n"
            "        pass\n"
            "    def baz(self):\n"
            "        pass\n"
        )
        _, exports, _ = self.parser.parse_file(Path("test.py"), content)
        foo_export = [e for e in exports if "Foo" in e][0]
        assert "bar" in foo_export
        assert "baz" in foo_export

    def test_build_dependency_graph(self, sample_project: Path):
        from codesurf.scanner import FileScanner

        scanner = FileScanner(sample_project)
        project = scanner.scan()

        parser = PythonParser(sample_project)
        for f in project.files:
            if f.language == Language.PYTHON:
                f.imports, f.exports, f.docstring = parser.parse_file(
                    f.path, f.content
                )

        edges = parser.build_dependency_graph(project.files)
        targets = {str(e.target) for e in edges}
        assert len(edges) > 0
        assert any("jwt" in t for t in targets) or any("user" in t for t in targets)

    def test_no_circular_import_crash(self):
        files = [
            FileInfo(
                path=Path("a.py"),
                language=Language.PYTHON,
                size_bytes=10,
                token_count=5,
                imports=["b"],
                exports=[],
                content="from b import x",
            ),
            FileInfo(
                path=Path("b.py"),
                language=Language.PYTHON,
                size_bytes=10,
                token_count=5,
                imports=["a"],
                exports=[],
                content="from a import y",
            ),
        ]
        edges = self.parser.build_dependency_graph(files)
        assert isinstance(edges, list)

    def test_function_with_return_annotation(self):
        content = "def process(data: list) -> dict:\n    return {}\n"
        _, exports, _ = self.parser.parse_file(Path("test.py"), content)
        export = [e for e in exports if "process" in e][0]
        assert "-> dict" in export

    def test_export_signature_has_correct_parens(self):
        content = "def greet(name: str, loud: bool) -> str:\n    pass\n"
        _, exports, _ = self.parser.parse_file(Path("test.py"), content)
        export = exports[0]
        assert export == "def greet(name: str, loud: bool) -> str"
        assert export.count("(") == 1
        assert export.count(")") == 1

    def test_export_no_return_annotation_parens(self):
        content = "def simple(x, y):\n    pass\n"
        _, exports, _ = self.parser.parse_file(Path("test.py"), content)
        export = exports[0]
        assert export == "def simple(x, y)"
        assert export.count("(") == 1
        assert export.count(")") == 1

    def test_export_kwargs_and_varargs(self):
        content = "def func(a, *args, key=None, **kwargs):\n    pass\n"
        _, exports, _ = self.parser.parse_file(Path("test.py"), content)
        export = exports[0]
        assert "*args" in export
        assert "**kwargs" in export
        assert "key" in export
