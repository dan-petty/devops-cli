"""Whole-tree AST import graph (#848).

Builds module-level, non-`TYPE_CHECKING` dependency edges from parsed `ast.Module` trees using
stdlib `ast` and `graphlib` only, and on request the edges of imports inside functions as well,
which the test selector follows (#1312). `from pkg import name` resolves to the submodule
(`pkg.name`) when `name` is a known submodule in the graph, and to the package (`pkg`) otherwise.

Note: String-based lazy imports (such as `importlib.import_module(...)` or lazy attribute dispatch
tables) are invisible to the static AST import graph.
"""

from __future__ import annotations

import ast
import os
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

_FUNCTION_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef)
_STATEMENT_CONTAINERS = (ast.stmt, ast.excepthandler, ast.match_case)
_ROOT_PACKAGE = "devops_cli"
_INIT_FILENAME = "__init__.py"


@dataclass(frozen=True)
class ImportGraph:
    """Module-level dependency edges."""

    edges: dict[str, set[str]]


def _infer_import_root(paths: Sequence[Path], root: Path | None) -> Path:
    """Determine the import root directory from which dotted module names are derived."""
    if not paths:
        return root or Path()
    candidate = root if root is not None else Path(os.path.commonpath(paths))
    path_set = set(paths)
    if (candidate / _INIT_FILENAME) in path_set or candidate.name == _ROOT_PACKAGE:
        return candidate.parent
    return candidate


def module_name(path: Path, import_root: Path) -> str:
    """Convert a Python source path relative to `import_root` into its dotted module name."""
    parts = list(path.relative_to(import_root).with_suffix("").parts)
    if len(parts) > 1 and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def is_type_checking_guard(test: ast.expr) -> bool:
    """Return True when an `if` condition guards a `TYPE_CHECKING` block."""
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    if isinstance(test, ast.Attribute):
        return test.attr == "TYPE_CHECKING"
    return False


def _runtime_imports(
    tree: ast.Module, *, function_bodies: bool
) -> Iterator[ast.Import | ast.ImportFrom]:
    """Yield every import statement outside `TYPE_CHECKING` blocks, and outside function bodies
    unless `function_bodies`."""
    pending: list[ast.AST] = list(reversed(tree.body))
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            yield node
            continue
        if isinstance(node, _FUNCTION_SCOPES) and not function_bodies:
            continue
        if isinstance(node, ast.If) and is_type_checking_guard(node.test):
            pending.extend(reversed(node.orelse))
            continue
        children = [
            child
            for child in ast.iter_child_nodes(node)
            if isinstance(child, _STATEMENT_CONTAINERS)
        ]
        pending.extend(reversed(children))


def _longest_known_module(dotted: str, known_modules: Collection[str]) -> str | None:
    """Return the longest prefix of `dotted` present in `known_modules`, or None."""
    candidate = dotted
    while candidate:
        if candidate in known_modules:
            return candidate
        if "." not in candidate:
            return None
        candidate = candidate.rsplit(".", 1)[0]
    return None


def _resolve_import_from_base(node: ast.ImportFrom, pkg_parts: Sequence[str]) -> str | None:
    """Resolve the base module path of an `ImportFrom` node using `pkg_parts` for relatives."""
    if node.level == 0:
        return node.module
    up = node.level - 1
    if up > len(pkg_parts):
        return None
    prefix = list(pkg_parts[: len(pkg_parts) - up])
    suffix = node.module.split(".") if node.module else []
    base = ".".join(prefix + suffix)
    return base or None


def _resolve_from_alias(base: str, alias_name: str, known_modules: Collection[str]) -> str | None:
    """Resolve `from <base> import <alias_name>` to the submodule when known, else the package."""
    submodule = f"{base}.{alias_name}"
    if submodule in known_modules:
        return submodule
    return _longest_known_module(base, known_modules)


def _resolve_statement_targets(
    node: ast.Import | ast.ImportFrom,
    pkg_parts: Sequence[str],
    known_modules: Collection[str],
) -> list[str]:
    """Resolve one import statement to target module names in `known_modules`."""
    if isinstance(node, ast.Import):
        return [
            target
            for alias in node.names
            if (target := _longest_known_module(alias.name, known_modules)) is not None
        ]
    base = _resolve_import_from_base(node, pkg_parts)
    if not base:
        return []
    return [
        target
        for alias in node.names
        if (target := _resolve_from_alias(base, alias.name, known_modules)) is not None
    ]


def build_import_graph(
    trees: Mapping[Path, ast.Module],
    root: Path | None = None,
    *,
    function_bodies: bool = False,
    known: Collection[str] = (),
) -> ImportGraph:
    """Build the non-`TYPE_CHECKING` import graph across `trees`: the module-level imports, and
    with `function_bodies` the imports inside functions too, which run when the function does.
    `known` names more modules that an import resolves to, beside the modules of `trees`: a
    caller that parses only some files still resolves `from pkg import name` to the submodule."""
    paths = list(trees)
    import_root = _infer_import_root(paths, root)
    modules_by_path = {path: module_name(path, import_root) for path in paths}
    known_modules = {*modules_by_path.values(), *known}
    edges: dict[str, set[str]] = {mod: set() for mod in modules_by_path.values()}

    for path, tree in trees.items():
        mod = modules_by_path[path]
        pkg_parts = path.relative_to(import_root).parent.parts
        for stmt in _runtime_imports(tree, function_bodies=function_bodies):
            for target in _resolve_statement_targets(stmt, pkg_parts, known_modules):
                if target != mod:
                    edges[mod].add(target)

    return ImportGraph(edges=edges)
