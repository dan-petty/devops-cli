"""Verify that each Built schedule row in `docs/ROADMAP_WORKFLOW.md` names an existing manifest (#9686)."""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

from devops_cli.docs.defects import RULE_SCHEDULE_ROW, DocDefect

_WORKFLOW_DOC_REL = Path("docs") / "ROADMAP_WORKFLOW.md"
_MANIFEST_DIR_REL = Path("k8s") / "devops"
_PIPELINE_HEADING = "Pipeline table"
_MANIFEST_KINDS = frozenset({"CronWorkflow", "CronJob"})
_TABLE_MARKDOWN = MarkdownIt("commonmark").enable("table")

_CLOCK_UTC_RE = re.compile(r"\b\d{1,2}:\d{2}\s*UTC\b")
_CRON_FIELD = r"(?:\*(?:/\d+)?|\d+(?:-\d+)?(?:/\d+)?(?:,\d+(?:-\d+)?)*)"
_CRON_EXPR_RE = re.compile(rf"(?<![\w/-])(?:{_CRON_FIELD}\s+){{4}}{_CRON_FIELD}(?![\w/-])")
_MANIFEST_REF_RE = re.compile(r"\b(CronWorkflow|CronJob)\s+([a-zA-Z0-9][a-zA-Z0-9._-]*)")


def _cell_text(cell: SyntaxTreeNode) -> str:
    """Return the raw inline content of a Markdown table cell."""
    if not cell.children:
        return ""
    return cell.children[0].content.strip()


def _load_manifest_names(manifest_dir: Path) -> set[tuple[str, str]]:
    """Return `(kind, metadata.name)` pairs for every CronWorkflow and CronJob under `manifest_dir`."""
    if not manifest_dir.is_dir():
        return set()
    found: set[tuple[str, str]] = set()
    for path in sorted(manifest_dir.rglob("*.yaml")) + sorted(manifest_dir.rglob("*.yml")):
        try:
            docs = yaml.safe_load_all(path.read_text(encoding="utf-8"))
            for doc in docs:
                if not isinstance(doc, dict):
                    continue
                kind = doc.get("kind")
                metadata = doc.get("metadata")
                if (
                    isinstance(kind, str)
                    and kind in _MANIFEST_KINDS
                    and isinstance(metadata, dict)
                    and isinstance(metadata.get("name"), str)
                    and metadata["name"].strip()
                ):
                    found.add((kind, metadata["name"].strip()))
        except OSError, yaml.YAMLError:
            continue
    return found


def _find_pipeline_table(markdown_text: str) -> SyntaxTreeNode | None:
    """Return the first Markdown table node under `## Pipeline table`, or None."""
    nodes = SyntaxTreeNode(_TABLE_MARKDOWN.parse(markdown_text)).children
    heading_idx = next(
        (
            idx
            for idx, node in enumerate(nodes)
            if node.tag == "h2"
            and node.children
            and node.children[0].content.strip() == _PIPELINE_HEADING
        ),
        None,
    )
    if heading_idx is None:
        return None
    for node in nodes[heading_idx + 1 :]:
        if node.tag == "h2":
            return None
        if node.type == "table":
            return node
    return None


def _is_manifest_schedule(due_predicate: str) -> bool:
    """Whether `due_predicate` states an `HH:MM UTC` clock time or a 5-field cron expression."""
    return bool(_CLOCK_UTC_RE.search(due_predicate) or _CRON_EXPR_RE.search(due_predicate))


def _column_indices(table: SyntaxTreeNode) -> tuple[int, int, int]:
    """Return `(row_idx, due_idx, issue_idx)` from the table header, defaulting to `(0, 1, -1)`."""
    thead = next((child for child in table.children if child.type == "thead"), None)
    if thead is None or not thead.children:
        return 0, 1, -1
    headers = [_cell_text(cell).lower() for cell in thead.children[0].children]
    row_idx = headers.index("job row") if "job row" in headers else 0
    due_idx = headers.index("due predicate") if "due predicate" in headers else 1
    issue_idx = headers.index("issue") if "issue" in headers else -1
    return row_idx, due_idx, issue_idx


def _row_findings(
    *,
    row: SyntaxTreeNode,
    row_idx: int,
    due_idx: int,
    issue_idx: int,
    manifests: set[tuple[str, str]],
) -> list[DocDefect]:
    """Validate one data row of the Pipeline table and return any findings."""
    cells = row.children
    if len(cells) <= max(row_idx, due_idx):
        return []
    issue_cell = _cell_text(cells[issue_idx]) if issue_idx < len(cells) else ""
    if issue_cell != "Built":
        return []
    due_predicate = _cell_text(cells[due_idx])
    if not _is_manifest_schedule(due_predicate):
        return []

    line = (row.map[0] + 1) if row.map else 1
    row_name = _cell_text(cells[row_idx]).strip("`")
    doc_path = _WORKFLOW_DOC_REL.as_posix()
    refs = _MANIFEST_REF_RE.findall(due_predicate)
    if not refs:
        return [
            DocDefect(
                path=doc_path,
                line=line,
                rule=RULE_SCHEDULE_ROW,
                message=(
                    f"{doc_path}:{line}: Built schedule row '{row_name}' names no "
                    "CronWorkflow or CronJob manifest."
                ),
            )
        ]

    findings: list[DocDefect] = []
    for kind, name in refs:
        if (kind, name) not in manifests:
            findings.append(
                DocDefect(
                    path=doc_path,
                    line=line,
                    rule=RULE_SCHEDULE_ROW,
                    message=(
                        f"{doc_path}:{line}: Built schedule row '{row_name}' names "
                        f"missing {kind} '{name}' (not found in {_MANIFEST_DIR_REL}/)."
                    ),
                )
            )
    return findings


def check_schedule_rows(root_dir: Path | None = None) -> list[DocDefect]:
    """Report Built schedule rows in `docs/ROADMAP_WORKFLOW.md` lacking an existing manifest."""
    base = root_dir if root_dir is not None else Path.cwd()
    workflow_doc = base / _WORKFLOW_DOC_REL
    if not workflow_doc.is_file():
        return []

    doc_path = _WORKFLOW_DOC_REL.as_posix()
    table = _find_pipeline_table(workflow_doc.read_text(encoding="utf-8"))
    if table is None:
        return [
            DocDefect(
                path=doc_path,
                line=1,
                rule=RULE_SCHEDULE_ROW,
                message=f"{doc_path}:1: missing Pipeline table under '## {_PIPELINE_HEADING}'.",
            )
        ]

    tbody = next((child for child in table.children if child.type == "tbody"), None)
    if tbody is None:
        return []

    row_idx, due_idx, issue_idx = _column_indices(table)
    manifests = _load_manifest_names(base / _MANIFEST_DIR_REL)
    findings: list[DocDefect] = []
    for row in tbody.children:
        findings.extend(
            _row_findings(
                row=row,
                row_idx=row_idx,
                due_idx=due_idx,
                issue_idx=issue_idx,
                manifests=manifests,
            )
        )
    return findings


__all__ = ["check_schedule_rows"]
