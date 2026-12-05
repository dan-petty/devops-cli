"""Architectural AST invariants for roadmap job comments (#6200)."""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = REPO_ROOT / "src" / "devops_cli"

_DIRECT_CLIENT_METHODS = frozenset(
    {
        "comment_on_pull",
        "comment_on_issue",
        "create_issue_comment",
        "update_issue_comment",
    }
)
_WRITER_ALLOWED_PATHS = frozenset(
    {
        "src/devops_cli/roadmap/stores/job_comments.py",
        "src/devops_cli/roadmap/stores/github_store.py",
        "src/devops_cli/roadmap/stores/store.py",
        "src/devops_cli/roadmap/steps/comment.py",
        "src/devops_cli/github/client.py",
    }
)
_NON_STORE_COMMENT_MODULES = frozenset(
    {
        "src/devops_cli/roadmap/request_plan.py",
        "src/devops_cli/roadmap/resolve_answer.py",
    }
)
_REGISTRY_MARKER_PATHS = frozenset(
    {
        "src/devops_cli/config/constants.py",
        "src/devops_cli/roadmap/stores/comment_registry.py",
    }
)
_ROADMAP_MARKER_PREFIX = "<!-- devops roadmap"


def _is_person_command(rel_path: str) -> bool:
    return rel_path.startswith("src/devops_cli/commands/")


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ignored: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body:
            first = body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                ignored.add(id(first.value))
            for idx in range(len(body) - 1):
                stmt = body[idx]
                nxt = body[idx + 1]
                if (
                    isinstance(stmt, (ast.Assign, ast.AnnAssign))
                    and isinstance(nxt, ast.Expr)
                    and isinstance(nxt.value, ast.Constant)
                    and isinstance(nxt.value.value, str)
                ):
                    ignored.add(id(nxt.value))
    return ignored


def scan_source_comment_calls(tree: ast.AST, rel_path: str) -> list[str]:
    """Return AST violations for direct store or client comment calls outside the writer."""
    if rel_path in _WRITER_ALLOWED_PATHS or _is_person_command(rel_path):
        return []
    violations: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        attr = node.func.attr
        if attr in _DIRECT_CLIENT_METHODS:
            violations.append(f"{rel_path}:{node.lineno}: direct `{attr}()` call outside writer")
        elif attr == "comment" and rel_path not in _NON_STORE_COMMENT_MODULES:
            violations.append(f"{rel_path}:{node.lineno}: direct `.comment()` call outside writer")
    return violations


def scan_source_marker_literals(tree: ast.AST, rel_path: str) -> list[str]:
    """Return AST violations for `<!-- devops roadmap ... -->` literals outside the registry."""
    if rel_path in _REGISTRY_MARKER_PATHS:
        return []
    ignored = _docstring_nodes(tree)
    violations: list[str] = []
    for node in ast.walk(tree):
        if id(node) in ignored:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if _ROADMAP_MARKER_PREFIX in node.value:
                violations.append(
                    f"{rel_path}:{node.lineno}: roadmap comment marker literal outside registry"
                )
        elif isinstance(node, ast.JoinedStr):
            joined = "".join(
                part.value
                if isinstance(part, ast.Constant) and isinstance(part.value, str)
                else "{}"
                for part in node.values
            )
            if _ROADMAP_MARKER_PREFIX in joined:
                violations.append(
                    f"{rel_path}:{node.lineno}: f-string roadmap comment marker outside registry"
                )
    return violations


def test_no_direct_comment_calls_outside_writer() -> None:
    """No production module outside the central writer and person commands calls raw comment methods."""
    violations: list[str] = []
    for path in sorted(SRC_ROOT.rglob("*.py")):
        rel = path.relative_to(REPO_ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        violations.extend(scan_source_comment_calls(tree, rel))
    assert violations == []


def test_no_stray_roadmap_marker_literals_outside_registry() -> None:
    """No production module outside `constants.py` and `comment_registry.py` defines a roadmap marker literal."""
    violations: list[str] = []
    for path in sorted(SRC_ROOT.rglob("*.py")):
        rel = path.relative_to(REPO_ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        violations.extend(scan_source_marker_literals(tree, rel))
    assert violations == []


def test_invariant_detects_fixture_violations() -> None:
    """Synthetic snippet with `store.comment()` and stray marker literal triggers both checks."""
    sample = (
        "def post_it(store, client):\n"
        "    body = '<!-- devops roadmap stray -->\\nhi'\n"
        "    store.comment(1, body)\n"
        "    client.create_issue_comment('o/r', 1, body)\n"
    )
    tree = ast.parse(sample)
    call_hits = scan_source_comment_calls(tree, "src/devops_cli/roadmap/example.py")
    marker_hits = scan_source_marker_literals(tree, "src/devops_cli/roadmap/example.py")
    assert len(call_hits) == 2
    assert len(marker_hits) == 1
