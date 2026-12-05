"""Render the generated `QUALITY_LIMITS` block for `CONTRIBUTING.md` (#4915).

Reads the five TOML limits directly from `pyproject.toml` with `tomllib` and
imports `CONST_AGENTS_MD_MAX_CHARS` from `src/devops_cli/config/constants.py`, so
`CONTRIBUTING.md` holds the single generated copy and other documents link here.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any, Final

from devops_cli.config.constants import CONST_AGENTS_MD_MAX_CHARS, CONST_PYPROJECT_FILENAME

CONTRIBUTING_PAGE: Final[str] = "CONTRIBUTING.md"
QUALITY_LIMITS_MARKER: Final[str] = "QUALITY_LIMITS"
QUALITY_LIMITS_START: Final[str] = f"<!-- {QUALITY_LIMITS_MARKER}_START -->"
QUALITY_LIMITS_END: Final[str] = f"<!-- {QUALITY_LIMITS_MARKER}_END -->"


def _tool_section(data: dict[str, Any], *keys: str) -> Any:
    """Traverse nested `[tool.*]` tables in `data`."""
    cur: Any = data.get("tool", {})
    for key in keys:
        cur = cur[key]
    return cur


def _fallback_pyproject() -> Path:
    """Return the repository `pyproject.toml` when a minimal fixture omits its own copy."""
    cur = Path(__file__).resolve().parent
    while cur != cur.parent:
        candidate = cur / CONST_PYPROJECT_FILENAME
        if candidate.is_file():
            return candidate
        cur = cur.parent
    return Path(CONST_PYPROJECT_FILENAME)


def render_quality_limits_block(pyproject_path: Path | None = None) -> str:
    """Render the `QUALITY_LIMITS` Markdown table and no-copy rule from live sources."""
    resolved = pyproject_path if pyproject_path is not None else _fallback_pyproject()
    if not resolved.is_file():
        resolved = _fallback_pyproject()
    data = tomllib.loads(resolved.read_text(encoding="utf-8"))

    tree_cov = _tool_section(data, "coverage", "report", "fail_under")
    diff_cov = _tool_section(data, "diff_cover", "fail_under")
    line_length = _tool_section(data, "ruff", "line-length")
    max_complexity = _tool_section(data, "ruff", "lint", "mccabe", "max-complexity")
    max_nested_blocks = _tool_section(data, "ruff", "lint", "pylint", "max-nested-blocks")

    lines = [
        "| Limit | Value | Source |",
        "| :--- | :--- | :--- |",
        f"| Coverage floor of the tree | {tree_cov} | `pyproject.toml`, `[tool.coverage.report] fail_under` |",
        f"| Coverage floor of the changed lines | {diff_cov} | `pyproject.toml`, `[tool.diff_cover] fail_under` |",
        f"| Complexity cap (Ruff `C901`) | {max_complexity} | `pyproject.toml`, `[tool.ruff.lint.mccabe] max-complexity` |",
        f"| Nesting cap (Ruff `PLR1702`) | {max_nested_blocks} | `pyproject.toml`, `[tool.ruff.lint.pylint] max-nested-blocks` |",
        f"| Line length | {line_length} | `pyproject.toml`, `[tool.ruff] line-length` |",
        f"| Size cap of `AGENTS.md` | {CONST_AGENTS_MD_MAX_CHARS:,} | `src/devops_cli/config/constants.py`, `CONST_AGENTS_MD_MAX_CHARS` |",
        "",
        "Name the source, link to [Quality limits](CONTRIBUTING.md#quality-limits), and do not copy a value.",
    ]
    return "\n".join(lines)


__all__ = [
    "CONTRIBUTING_PAGE",
    "QUALITY_LIMITS_END",
    "QUALITY_LIMITS_MARKER",
    "QUALITY_LIMITS_START",
    "render_quality_limits_block",
]
