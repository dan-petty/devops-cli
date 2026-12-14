"""Deterministic claims audit for `docs-audit`: specs, accepted ADRs, and guides (#5158)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Final

import yaml

from devops_cli.core.command_resolver import CommandReferenceDefect
from devops_cli.core.repo import list_repo_files
from devops_cli.docs.inventory import explicit_classes
from devops_cli.docs.markdown_argv_collector import collect_markdown_argv_references
from devops_cli.docs.path_collector import (
    TrackedTree,
    inline_code_spans,
    missing_path_for_span,
    tracked_tree_from_files,
)
from devops_cli.docs.source_argv_collector import describe_unresolved_references
from devops_cli.roadmap.finding_issues import (
    FindingCategory,
    FindingEntry,
    FindingIssueGroup,
    FindingKind,
)

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings
    from devops_cli.roadmap.decision_point import Registry

_CLAIMS_CHECK: Final[str] = "claims"
_SPEC_FIX: Final[str] = (
    "Implement the missing behavior in code, or update the specification with an OpenSpec delta."
)
_ADR_FIX: Final[str] = "Implement the claimed behavior in code, or update or supersede the ADR."
_DOCS_FIX: Final[str] = "Update the document or implement the documented target."

_FRONT_MATTER_RE: Final[re.Pattern[str]] = re.compile(
    r"\A---\s*\n(.*?)\n---(?:\s*\n|\Z)", re.DOTALL
)
_REQUIREMENT_HEADING_RE: Final[re.Pattern[str]] = re.compile(r"^\s*###\s+Requirement:\s*(.+?)\s*$")
_DEVOPS_CMD_RE: Final[re.Pattern[str]] = re.compile(r"^(?:uv\s+run\s+)?devops(?:\s+.*|$)")
_CLAIM_COMMAND_DEFECTS: Final[frozenset[CommandReferenceDefect]] = frozenset(
    {
        CommandReferenceDefect.UNKNOWN_COMMAND,
        CommandReferenceDefect.UNKNOWN_OPTION,
        CommandReferenceDefect.INVALID_CHOICE,
        CommandReferenceDefect.UNEXPECTED_ARGUMENT,
    }
)


@dataclass(frozen=True)
class _ClaimDocument:
    rel_path: str
    path: Path
    kind: FindingKind
    category: FindingCategory
    is_spec: bool
    proposed_fix: str


def _is_accepted_adr(text: str) -> bool:
    match = _FRONT_MATTER_RE.match(text)
    if match is None:
        return False
    try:
        loaded = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        return False
    if not isinstance(loaded, dict):
        return False
    status = str(loaded.get("status") or "").strip().lower()
    superseded_by = loaded.get("superseded-by") or loaded.get("superseded_by")
    return status == "accepted" and not superseded_by


def _requirement_headings(content: str) -> dict[int, str]:
    headings: dict[int, str] = {}
    current = ""
    for line_no, line in enumerate(content.splitlines(), 1):
        match = _REQUIREMENT_HEADING_RE.match(line)
        if match is not None:
            current = match.group(1).strip()
        if current:
            headings[line_no] = current
    return headings


def _collect_claim_documents(
    clone_dir: Path, guide_rel_paths: tuple[str, ...]
) -> list[_ClaimDocument]:
    docs: list[_ClaimDocument] = []
    seen: set[str] = set()

    specs_dir = clone_dir / "openspec" / "specs"
    if specs_dir.is_dir():
        for spec_path in sorted(specs_dir.rglob("spec.md")):
            rel = spec_path.relative_to(clone_dir).as_posix()
            seen.add(rel)
            docs.append(
                _ClaimDocument(
                    rel_path=rel,
                    path=spec_path,
                    kind=FindingKind.FEAT,
                    category=FindingCategory.MISSING_FUNCTIONALITY,
                    is_spec=True,
                    proposed_fix=_SPEC_FIX,
                )
            )

    adr_dir = clone_dir / "docs" / "adr"
    if adr_dir.is_dir():
        for adr_path in sorted(adr_dir.glob("[0-9]*.md")):
            rel = adr_path.relative_to(clone_dir).as_posix()
            text = adr_path.read_text(encoding="utf-8", errors="replace")
            if _is_accepted_adr(text):
                seen.add(rel)
                docs.append(
                    _ClaimDocument(
                        rel_path=rel,
                        path=adr_path,
                        kind=FindingKind.FEAT,
                        category=FindingCategory.MISSING_FUNCTIONALITY,
                        is_spec=False,
                        proposed_fix=_ADR_FIX,
                    )
                )
            else:
                seen.add(rel)

    for rel in guide_rel_paths:
        if rel in seen or explicit_classes(rel):
            continue
        candidate = clone_dir / rel
        if not candidate.is_file():
            continue
        seen.add(rel)
        docs.append(
            _ClaimDocument(
                rel_path=rel,
                path=candidate,
                kind=FindingKind.DOCS,
                category=FindingCategory.STALE_DOCS,
                is_spec=False,
                proposed_fix=_DOCS_FIX,
            )
        )
    return docs


def _load_tracked_tree(clone_dir: Path) -> TrackedTree:
    resolved_clone = clone_dir.resolve()
    rel_files: list[str] = []
    for path in list_repo_files(resolved_clone):
        if not path.is_file():
            continue
        try:
            rel_files.append(path.resolve().relative_to(resolved_clone).as_posix())
        except ValueError:
            continue
    return tracked_tree_from_files(rel_files)


def _format_claim_text(
    base: str,
    *,
    doc: _ClaimDocument,
    req_headings: dict[int, str],
    line_no: int,
) -> str:
    req_name = req_headings.get(line_no, "") if doc.is_spec else ""
    return f"Requirement '{req_name}': {base}" if req_name else base


def _doc_needs_repo_index(spans: list[tuple[int, str, bool]]) -> bool:
    for _line_no, span, marked in spans:
        if marked or not span or _DEVOPS_CMD_RE.match(span):
            continue
        if "/" in span:
            return True
    return False


def _audit_span(
    span: str,
    line_no: int,
    *,
    doc: _ClaimDocument,
    req_headings: dict[int, str],
    tree: TrackedTree,
    check_commands: bool = True,
) -> list[FindingEntry]:
    loc = f"{doc.rel_path}:{line_no}"
    if _DEVOPS_CMD_RE.match(span):
        if not check_commands:
            return []
        refs = [
            ref.model_copy(update={"line": line_no})
            for ref in collect_markdown_argv_references(f"`{span}`", doc.rel_path)
        ]
        return [
            FindingEntry(
                location=loc,
                rule="missing-command-claim",
                text=_format_claim_text(
                    f"{msg} (`{span}`)", doc=doc, req_headings=req_headings, line_no=line_no
                ),
                proposed_fix=doc.proposed_fix,
            )
            for msg in describe_unresolved_references(refs, defects=_CLAIM_COMMAND_DEFECTS)
        ]

    if missing_path_for_span(tree, span, False) is not None:
        return [
            FindingEntry(
                location=loc,
                rule="missing-path-claim",
                text=_format_claim_text(
                    f"Claimed path `{span}` does not exist in repository.",
                    doc=doc,
                    req_headings=req_headings,
                    line_no=line_no,
                ),
                proposed_fix=doc.proposed_fix,
            )
        ]
    return []


def collect_claim_groups(
    repo: str,
    clone_dir: Path,
    guide_rel_paths: tuple[str, ...],
    *,
    check_commands: bool = True,
    now: datetime | None = None,
    settings: Settings | None = None,
    registry: Registry | None = None,
) -> list[FindingIssueGroup]:
    """Collect missing spec, ADR, README, and guide claims for `docs-audit` (#5158, #8648, #9535)."""
    from devops_cli.roadmap.steps.docs_audit_prose_claim import collect_prose_claim_groups

    claim_docs = _collect_claim_documents(clone_dir, guide_rel_paths)
    if not claim_docs:
        return []

    parsed_spans: list[tuple[_ClaimDocument, dict[int, str], list[tuple[int, str, bool]]]] = []
    needs_repo_index = False
    for doc in claim_docs:
        text = doc.path.read_text(encoding="utf-8", errors="replace")
        spans = list(inline_code_spans(text))
        if not spans:
            continue
        req_headings = _requirement_headings(text) if doc.is_spec else {}
        parsed_spans.append((doc, req_headings, spans))
        needs_repo_index = needs_repo_index or _doc_needs_repo_index(spans)

    groups: list[FindingIssueGroup] = []
    if parsed_spans:
        tree = _load_tracked_tree(clone_dir) if needs_repo_index else tracked_tree_from_files(())
        for doc, req_headings, spans in parsed_spans:
            entries = [
                entry
                for line_no, span, marked in spans
                if not marked and span
                for entry in _audit_span(
                    span,
                    line_no,
                    doc=doc,
                    req_headings=req_headings,
                    tree=tree,
                    check_commands=check_commands,
                )
            ]
            if entries:
                groups.append(
                    FindingIssueGroup(
                        repo=repo,
                        job="docs-audit",
                        check=_CLAIMS_CHECK,
                        key=doc.rel_path,
                        kind=doc.kind,
                        category=doc.category,
                        title=f"fix missing claim in {doc.rel_path}",
                        findings=tuple(entries),
                    )
                )

    groups.extend(
        collect_prose_claim_groups(
            repo,
            clone_dir,
            claim_docs,
            settings=settings,
            now=now,
            registry=registry,
        )
    )
    return groups


__all__ = ["collect_claim_groups"]
