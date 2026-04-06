from __future__ import annotations

import ast
import logging
from pathlib import Path

from codesurf.models import DependencyEdge, FileInfo

logger = logging.getLogger(__name__)


class PythonParser:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def parse_file(
        self, rel_path: Path, content: str
    ) -> tuple[list[str], list[str], str]:
        """Parse a Python file and return (imports, exports, docstring)."""
        try:
            tree = ast.parse(content)
        except SyntaxError:
            logger.warning("Syntax error in %s, skipping parse", rel_path)
            return [], [], ""

        imports = self._extract_imports(tree, rel_path)
        exports = self._extract_exports(tree)
        docstring = ast.get_docstring(tree) or ""
        return imports, exports, docstring

    def build_dependency_graph(self, files: list[FileInfo]) -> list[DependencyEdge]:
        """Build dependency edges from parsed import information."""
        file_paths = {str(f.path) for f in files}
        edges: list[DependencyEdge] = []
        seen: set[tuple[str, str]] = set()

        for f in files:
            for imp in f.imports:
                target = self._resolve_import(imp, f.path)
                if target is None:
                    continue
                target_str = str(target)
                if target_str not in file_paths:
                    continue
                key = (str(f.path), target_str)
                if key in seen:
                    continue
                seen.add(key)
                symbols = self._symbols_for_import(imp)
                edges.append(
                    DependencyEdge(source=f.path, target=target, symbols=symbols)
                )
        return edges

    def _extract_imports(self, tree: ast.Module, rel_path: Path) -> list[str]:
        imports: list[str] = []
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    if node.level > 0:
                        resolved = self._resolve_relative_module(
                            node.module, node.level, rel_path
                        )
                        if resolved:
                            imports.append(resolved)
                    else:
                        imports.append(node.module)
                elif node.level > 0:
                    resolved = self._resolve_relative_module("", node.level, rel_path)
                    if resolved:
                        imports.append(resolved)
        return imports

    def _resolve_relative_module(
        self, module: str, level: int, rel_path: Path
    ) -> str | None:
        package_dir = rel_path.parent
        for _ in range(level - 1):
            package_dir = package_dir.parent
        if module:
            return str(package_dir / module.replace(".", "/")).replace("/", ".")
        return str(package_dir).replace("/", ".") if str(package_dir) != "." else None

    def _extract_exports(self, tree: ast.Module) -> list[str]:
        exports: list[str] = []
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.FunctionDef):
                exports.append(f"def {node.name}{self._format_args(node)}")
            elif isinstance(node, ast.AsyncFunctionDef):
                exports.append(f"async def {node.name}{self._format_args(node)}")
            elif isinstance(node, ast.ClassDef):
                bases = ", ".join(self._get_name(b) for b in node.bases)
                class_sig = f"class {node.name}({bases})" if bases else f"class {node.name}"
                methods = []
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        methods.append(item.name)
                if methods:
                    class_sig += f" [{', '.join(methods)}]"
                exports.append(class_sig)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    name = self._get_name(target)
                    if name and name.isupper():
                        exports.append(name)
            elif isinstance(node, ast.AnnAssign) and node.target:
                name = self._get_name(node.target)
                if name and name.isupper():
                    exports.append(name)
        return exports

    def _format_args(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
        parts: list[str] = []
        args = node.args

        for arg in args.args:
            ann = f": {self._get_name(arg.annotation)}" if arg.annotation else ""
            parts.append(f"{arg.arg}{ann}")

        if args.vararg:
            ann = f": {self._get_name(args.vararg.annotation)}" if args.vararg.annotation else ""
            parts.append(f"*{args.vararg.arg}{ann}")

        for arg in args.kwonlyargs:
            ann = f": {self._get_name(arg.annotation)}" if arg.annotation else ""
            parts.append(f"{arg.arg}{ann}")

        if args.kwarg:
            ann = f": {self._get_name(args.kwarg.annotation)}" if args.kwarg.annotation else ""
            parts.append(f"**{args.kwarg.arg}{ann}")

        ret = f" -> {self._get_name(node.returns)}" if node.returns else ""
        return f"({', '.join(parts)}){ret}"

    def _get_name(self, node: ast.expr | None) -> str:
        if node is None:
            return ""
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            value = self._get_name(node.value)
            return f"{value}.{node.attr}" if value else node.attr
        if isinstance(node, ast.Constant):
            return repr(node.value)
        if isinstance(node, ast.Subscript):
            return f"{self._get_name(node.value)}[{self._get_name(node.slice)}]"
        if isinstance(node, ast.Tuple):
            return ", ".join(self._get_name(e) for e in node.elts)
        if isinstance(node, ast.Starred):
            return f"*{self._get_name(node.value)}"
        return ""

    def _resolve_import(self, module_str: str, source_path: Path) -> Path | None:
        """Resolve a module string to a project-relative file path.

        Tries direct path, __init__.py, parent.child split, and common src-layout
        prefixes to handle projects where imports don't map 1:1 to directory structure.
        """
        base = module_str.replace(".", "/")
        prefixes = [""]
        for src_dir in ("src", "lib", "app"):
            if (self.root / src_dir).is_dir():
                prefixes.append(src_dir + "/")

        for prefix in prefixes:
            candidates = [
                Path(prefix + base + ".py"),
                Path(prefix + base) / "__init__.py",
            ]
            for candidate in candidates:
                if (self.root / candidate).is_file():
                    return candidate

        dot_idx = module_str.rfind(".")
        if dot_idx > 0:
            parent = module_str[:dot_idx].replace(".", "/")
            child = module_str[dot_idx + 1:]
            for prefix in prefixes:
                candidate = Path(prefix + parent) / (child + ".py")
                if (self.root / candidate).is_file():
                    return candidate

        return None

    def _symbols_for_import(self, module_str: str) -> list[str]:
        parts = module_str.split(".")
        return [parts[-1]] if len(parts) > 1 else []
