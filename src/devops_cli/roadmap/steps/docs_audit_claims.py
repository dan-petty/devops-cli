"""Deterministic claims audit for `docs-audit`: specs, accepted ADRs, and guides (#5158)."""

from __future__ import annotations

import re
from collections.abc import Sequence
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
from devops_cli.roadmap.steps.docs_audit_claim_scope import (
    DocScope,
    belongs_to_another_party,
    is_pinned_to_commit,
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
_SCENARIO_HEADING_RE: Final[re.Pattern[str]] = re.compile(r"^\s*####\s+Scenario:")
_SECTION_HEADING_RE: Final[re.Pattern[str]] = re.compile(r"^\s*#{1,3}\s+")
_DEVOPS_CMD_RE: Final[re.Pattern[str]] = re.compile(r"^(?:uv\s+run\s+)?devops(?:\s+.*|$)")
_PROHIBITION: Final[str] = r"shall\s+not|must\s+not|should\s+not|may\s+not"
_PROHIBITION_RE: Final[re.Pattern[str]] = re.compile(rf"\b(?:{_PROHIBITION})\b", re.IGNORECASE)
_NEGATIVE_CLAUSE_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?:^no\s+|\b(?:"
    rf"{_PROHIBITION}|and\s+no"
    r"|no\s+longer|lack(?:s|ed|ing)?|(?:holds?|keeps?|contains?|carries?|carry|takes?|routes?|writes?|reads?|creates?|adds?|leaves?|has|have)\s+no"
    r"|is\s+deleted|was\s+deleted|are\s+deleted"
    r"|deleted\s+(?:prompt|file|path|dir|directory|module)"
    r"|is\s+removed|was\s+removed|are\s+removed|removed\b"
    r"|does\s+not\s+exist|do\s+not\s+exist|not\s+exist|never\s+exists?"
    r"|absent|gitignored|untracked|not\s+tracked|ignored\s+by\s+git"
    r"|nonexistent|non-existent"
    r")\b)",
    re.IGNORECASE,
)
_CROSS_REPO_PHRASE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:"
    r"(?:via|through)\s+(?:the\s+)?ref\b|caller[- ]repo(?:sitory)?|calling\s+repo(?:sitory)?"
    r"|consumer\s+(?:environment[- ])?repo(?:sitory)?|environment[- ]repo(?:sitory)?"
    r"|target\s+repo(?:sitory)?|another\s+repo(?:sitory)?|other\s+repo(?:sitory)?"
    r"|upstream|infra\s+(?:layout|checkout|repo(?:sitory)?)"
    r"|homelab\s+(?:layout|checkout|repo(?:sitory)?)|product\s+repo(?:sitory)?"
    r"|service\s+repo(?:sitory)?|in\s+each\s+(?:caller|consumer|target|service)\b"
    r")\b",
    re.IGNORECASE,
)
_REF_KEY_RE: Final[re.Pattern[str]] = re.compile(r"\bref:\s*[A-Za-z0-9_.-]+")
_OTHER_REPO_SLUG_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:of|in|from|on)\s+`?([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)`?"
)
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
    is_adr: bool = False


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


def _scenario_lines(content: str) -> frozenset[int]:
    """Return 1-based line numbers inside OpenSpec `#### Scenario:` blocks (#10067)."""
    in_scenario = False
    lines: set[int] = set()
    for line_no, line in enumerate(content.splitlines(), 1):
        if _SCENARIO_HEADING_RE.match(line):
            in_scenario = True
        elif _SECTION_HEADING_RE.match(line):
            in_scenario = False
        if in_scenario:
            lines.add(line_no)
    return frozenset(lines)


def _line_context(lines: Sequence[str], line_no: int) -> str:
    """Return the enclosing paragraph (bounded by blank lines or headings) around `line_no`."""
    idx = line_no - 1
    if idx < 0 or idx >= len(lines):
        return ""
    start = idx
    while start > 0 and lines[start - 1].strip() and not lines[start - 1].lstrip().startswith("#"):
        start -= 1
    end = idx
    while (
        end + 1 < len(lines)
        and lines[end + 1].strip()
        and not lines[end + 1].lstrip().startswith("#")
    ):
        end += 1
    return " ".join(part.strip() for part in lines[start : end + 1])


def _is_cross_repo_context(context: str, repo: str) -> bool:
    if _CROSS_REPO_PHRASE_RE.search(context) or _REF_KEY_RE.search(context):
        return True
    repo_owner = repo.split("/", 1)[0].lower() if "/" in repo else ""
    repo_lower = repo.lower()
    for match in _OTHER_REPO_SLUG_RE.finditer(context):
        slug = match.group(1).strip("`.,:;()")
        slug_lower = slug.lower()
        if repo_owner and slug_lower.startswith(f"{repo_owner}/") and slug_lower != repo_lower:
            return True
    return False


def _should_skip_path_claim(
    span: str,
    line_no: int,
    *,
    doc: _ClaimDocument,
    repo: str,
    lines: Sequence[str],
    req_headings: dict[int, str],
    scenario_lines: frozenset[int],
    scope: DocScope,
) -> bool:
    """Skip non-actionable path claims: frozen ADRs, globs, spec scenarios, negations, and the paths of another party (#10067, #10246)."""
    if doc.is_adr:
        return True
    if "*" in span or "?" in span:
        return True
    if doc.is_spec and line_no in scenario_lines:
        return True
    line_text = lines[line_no - 1] if 1 <= line_no <= len(lines) else ""
    req_heading = req_headings.get(line_no, "") if doc.is_spec else ""
    if _NEGATIVE_CLAUSE_RE.search(line_text) or (
        req_heading and _NEGATIVE_CLAUSE_RE.search(req_heading)
    ):
        return True
    context = _line_context(lines, line_no)
    if _NEGATIVE_CLAUSE_RE.search(context):
        return True
    claim_scope = scope.scope(line_no, span)
    return (
        is_pinned_to_commit(claim_scope)
        or belongs_to_another_party(span, claim_scope, scope.foreign_spans)
        or _is_cross_repo_context(f"{req_heading} {context}", repo)
    )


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
                        is_adr=True,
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
    repo: str,
    lines: Sequence[str],
    req_headings: dict[int, str],
    scenario_lines: frozenset[int],
    scope: DocScope,
    tree: TrackedTree,
    check_commands: bool = True,
) -> list[FindingEntry]:
    loc = f"{doc.rel_path}:{line_no}"
    if _DEVOPS_CMD_RE.match(span):
        if not check_commands or _PROHIBITION_RE.search(scope.scope(line_no, span).sentence):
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

    if _should_skip_path_claim(
        span,
        line_no,
        doc=doc,
        repo=repo,
        lines=lines,
        req_headings=req_headings,
        scenario_lines=scenario_lines,
        scope=scope,
    ):
        return []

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
    """Collect missing spec, ADR, README, and guide claims for `docs-audit` (#5158, #8648, #9535, #10067, #10246)."""
    from devops_cli.roadmap.steps.docs_audit_prose_claim import collect_prose_claim_groups

    claim_docs = _collect_claim_documents(clone_dir, guide_rel_paths)
    if not claim_docs:
        return []

    parsed_spans: list[
        tuple[
            _ClaimDocument,
            list[str],
            dict[int, str],
            frozenset[int],
            DocScope,
            list[tuple[int, str, bool]],
        ]
    ] = []
    needs_repo_index = False
    for doc in claim_docs:
        text = doc.path.read_text(encoding="utf-8", errors="replace")
        spans = list(inline_code_spans(text))
        if not spans:
            continue
        req_headings = _requirement_headings(text) if doc.is_spec else {}
        scenario_lines = _scenario_lines(text) if doc.is_spec else frozenset()
        parsed_spans.append(
            (doc, text.splitlines(), req_headings, scenario_lines, DocScope(text), spans)
        )
        needs_repo_index = needs_repo_index or _doc_needs_repo_index(spans)

    groups: list[FindingIssueGroup] = []
    if parsed_spans:
        tree = _load_tracked_tree(clone_dir) if needs_repo_index else tracked_tree_from_files(())
        for doc, lines, req_headings, scenario_lines, scope, spans in parsed_spans:
            entries = [
                entry
                for line_no, span, marked in spans
                if not marked and span
                for entry in _audit_span(
                    span,
                    line_no,
                    doc=doc,
                    repo=repo,
                    lines=lines,
                    req_headings=req_headings,
                    scenario_lines=scenario_lines,
                    scope=scope,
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
