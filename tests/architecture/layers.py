"""Checks that imports follow the dependency rule: entrypoints → adapters → application → domain."""

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

PACKAGE = "dbt_lineage_hub"

FORBIDDEN_LAYERS = {
    "domain": ("application", "adapters", "entrypoints"),
    "application": ("adapters", "entrypoints"),
    "adapters": ("entrypoints",),
}
STDLIB_ONLY_LAYERS = ("domain",)


def find_violations(package_root: Path) -> list[str]:
    violations = []
    for layer in FORBIDDEN_LAYERS:
        for module_path in sorted((package_root / layer).rglob("*.py")):
            relative_path = module_path.relative_to(package_root)
            tree = ast.parse(module_path.read_text())
            for candidates in _imports(tree, relative_path):
                forbidden = next((name for name in candidates if _is_forbidden(layer, name)), None)
                if forbidden is not None:
                    violations.append(f"{relative_path.as_posix()} imports {forbidden}")
    return violations


def _imports(tree: ast.AST, relative_path: Path) -> Iterator[list[str]]:
    """Yields, for each imported name, the absolute modules it may refer to."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield [alias.name]
        elif isinstance(node, ast.ImportFrom):
            module = _absolute_module(node, relative_path)
            for alias in node.names:
                yield [module, f"{module}.{alias.name}"]


def _absolute_module(node: ast.ImportFrom, relative_path: Path) -> str:
    if node.level == 0:
        return node.module or ""
    current_package = [PACKAGE, *relative_path.parent.parts]
    base = current_package[: len(current_package) - node.level + 1]
    return ".".join([*base, node.module] if node.module else base)


def _is_forbidden(layer: str, module: str) -> bool:
    parts = module.split(".")
    if parts[0] == PACKAGE:
        return len(parts) > 1 and parts[1] in FORBIDDEN_LAYERS[layer]
    return layer in STDLIB_ONLY_LAYERS and parts[0] not in sys.stdlib_module_names
