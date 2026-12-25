"""Findings for functions over the complexity cap, from `core.code_metrics`.

Ruff's PLR1702 caps nesting in `ruff check` (#1876), so the scanner reports no nesting depth.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from devops_cli.ai.review_schema import Finding
from devops_cli.config.constants import CONST_COMPLEXITY_SOURCE
from devops_cli.config.defaults import DEFAULT_MAX_COMPLEXITY
from devops_cli.core.code_metrics import FunctionComplexity, measure_tree
from devops_cli.core.repo import find_worktree_root, list_repo_files
from devops_cli.exceptions.security import ScanTargetMissingError


def _evaluate_function_findings(
    fn: FunctionComplexity,
    rel_path: str,
    max_complexity: int,
) -> list[Finding]:
    """Generate Finding objects for functions violating the complexity limit."""
    findings: list[Finding] = []
    loc = f"{rel_path}:{fn.line_number}-{fn.end_line_number}"

    if fn.cyclomatic_complexity > max_complexity:
        findings.append(
            Finding(
                severity="HIGH" if fn.cyclomatic_complexity > max_complexity * 1.5 else "MEDIUM",
                location=loc,
                title=f"High Cyclomatic Complexity in `{fn.name}` ({fn.cyclomatic_complexity} > {max_complexity})",
                description=(
                    f"Function `{fn.name}` has a Cyclomatic Complexity of {fn.cyclomatic_complexity}, "
                    f"which exceeds the configured threshold of {max_complexity}."
                ),
                fix="Decompose function into smaller helper functions or functional pipelines.",
            )
        )

    return findings


@dataclass(frozen=True)
class ComplexityScanResult:
    """Findings of a complexity scan, files it read, and files it could not parse."""

    findings: list[Finding]
    files_read: int
    unparseable: tuple[str, ...]


def _python_files(target: Path) -> list[Path]:
    """Return the Python files of a file or directory target, with no symlink."""
    if target.is_file() and target.suffix == ".py":
        return [target]
    if target.is_dir():
        return [p for p in list_repo_files(target) if p.suffix == ".py" and not p.is_symlink()]
    return []


def _read_and_parse(py_file: Path) -> tuple[ast.Module | None, bool]:
    """Return the syntax tree and whether the scan read the text of the file."""
    try:
        text = py_file.read_text(encoding="utf-8")
    except OSError, ValueError:
        return None, False
    try:
        return ast.parse(text, filename=str(py_file)), True
    except SyntaxError, ValueError, RecursionError, MemoryError:
        # ValueError covers a file that is not UTF-8; the scan still read the text.
        return None, True


def _display_path(py_file: Path, root: Path) -> str:
    """Return the path of a file relative to the worktree root, or its name."""
    try:
        return str(py_file.resolve().relative_to(root))
    except ValueError:
        return py_file.name


def run_complexity_scan(
    target_path: Path,
    *,
    max_complexity: int = DEFAULT_MAX_COMPLEXITY,
) -> ComplexityScanResult:
    """Scan a target path (file or directory) for complexity violations."""
    if not target_path.exists():
        raise ScanTargetMissingError(target_path)

    target = target_path.resolve()
    if target_path.is_symlink():
        return ComplexityScanResult(findings=[], files_read=0, unparseable=())

    files = _python_files(target)
    root = find_worktree_root(target)
    findings: list[Finding] = []
    files_read = 0
    unparseable: list[str] = []
    for py_file in files:
        tree, read = _read_and_parse(py_file)
        files_read += int(read)
        if tree is None:
            unparseable.append(_display_path(py_file, root))
            continue
        rel_path = _display_path(py_file, root)
        for fn in measure_tree(tree):
            findings.extend(_evaluate_function_findings(fn, rel_path, max_complexity))

    return ComplexityScanResult(
        findings=findings,
        files_read=files_read,
        unparseable=tuple(unparseable),
    )


def measure_python_text_complexity(
    source_code: str, filename: str = "<source>"
) -> dict[str, FunctionComplexity]:
    """Measure McCabe complexity of all functions in Python source string."""
    try:
        tree = ast.parse(source_code, filename=filename)
        return {fn.name: fn for fn in measure_tree(tree)}
    except SyntaxError, ValueError, RecursionError, MemoryError:
        return {}


def evaluate_single_function_delta(
    rel_path: str,
    name: str,
    base_fn: FunctionComplexity | None,
    head_fn: FunctionComplexity | None,
    cap: int,
    max_increase: int | None,
) -> tuple[dict[str, Any] | None, Finding | None]:
    """Evaluate complexity delta and possible finding for one function across base and head."""
    if base_fn is not None and head_fn is not None:
        before = base_fn.cyclomatic_complexity
        after = head_fn.cyclomatic_complexity
        if before == after:
            return None, None
        delta = {
            "file": rel_path,
            "function": name,
            "before": before,
            "after": after,
            "source": CONST_COMPLEXITY_SOURCE,
        }
        crossed = after > cap
        increase_hit = max_increase is not None and (after - before) >= max_increase
        if crossed or increase_hit:
            loc = f"{rel_path}:{head_fn.line_number}"
            finding = Finding(
                severity="HIGH" if after > cap * 1.5 else "MEDIUM",
                location=loc,
                title=f"High Cyclomatic Complexity in `{name}` ({after} > {cap})",
                description=(
                    f"Function `{name}` complexity rose to {after} (was {before}), "
                    f"exceeding the project cap of {cap}."
                ),
                fix="Decompose function into smaller helper functions or functional pipelines.",
            )
            return delta, finding
        return delta, None

    if head_fn is not None and base_fn is None:
        after = head_fn.cyclomatic_complexity
        delta = {
            "file": rel_path,
            "function": name,
            "before": None,
            "after": after,
            "source": CONST_COMPLEXITY_SOURCE,
        }
        if after > cap:
            loc = f"{rel_path}:{head_fn.line_number}"
            finding = Finding(
                severity="HIGH" if after > cap * 1.5 else "MEDIUM",
                location=loc,
                title=f"High Cyclomatic Complexity in `{name}` ({after} > {cap})",
                description=(
                    f"Added function `{name}` has a Cyclomatic Complexity of {after}, "
                    f"exceeding the project cap of {cap}."
                ),
                fix="Decompose function into smaller helper functions or functional pipelines.",
            )
            return delta, finding
        return delta, None

    if base_fn is not None and head_fn is None:
        delta = {
            "file": rel_path,
            "function": name,
            "before": base_fn.cyclomatic_complexity,
            "after": None,
            "source": CONST_COMPLEXITY_SOURCE,
        }
        return delta, None

    return None, None


def compute_complexity_deltas(
    base_files: dict[str, str],
    head_files: dict[str, str],
    *,
    cap: int = DEFAULT_MAX_COMPLEXITY,
    max_increase: int | None = None,
) -> tuple[list[dict[str, Any]], list[Finding]]:
    """Compute per-function complexity deltas before/after for changed functions (#873)."""
    deltas: list[dict[str, Any]] = []
    findings: list[Finding] = []

    all_files = sorted(set(base_files.keys()) | set(head_files.keys()))
    for rel_path in all_files:
        base_src = base_files.get(rel_path)
        head_src = head_files.get(rel_path)

        base_funcs = measure_python_text_complexity(base_src, rel_path) if base_src else {}
        head_funcs = measure_python_text_complexity(head_src, rel_path) if head_src else {}

        all_names = sorted(set(base_funcs.keys()) | set(head_funcs.keys()))
        for name in all_names:
            delta, finding = evaluate_single_function_delta(
                rel_path,
                name,
                base_funcs.get(name),
                head_funcs.get(name),
                cap,
                max_increase,
            )
            if delta is not None:
                deltas.append(delta)
            if finding is not None:
                findings.append(finding)

    return deltas, findings
