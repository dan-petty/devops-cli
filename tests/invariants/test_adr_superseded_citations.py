"""Code, tests and workflows cite the ADR in force (#5238).

An ADR that a later record supersedes keeps its history in `docs/adr/`, the archived change
folders and `CHANGELOG.md`. A citation outside those places is a rule that the reader follows, so
it names the record in force.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from devops_cli.roadmap.adr import AdrStatus, adr_of
from tests.support.paths import REPO_ROOT

_ADR = re.compile(r"\bADR(?:[ -]|[ \t]*\n[ \t]*(?:(?:#|//|\*|>)[ \t]*)?)?0*(?P<number>\d{1,4})\b")
_SCANNED = ("src", "tests", ".github", "k8s/devops", "docs", ".agents/skills")
_SCANNED_SUFFIXES = frozenset({".py", ".md", ".yml", ".yaml", ".conf"})
# `test_docs_adr_records.py` writes temporary records with arbitrary numbers, and
# `test_roadmap_adr.py` records the warning of the oldest records; neither cites a rule.
_SKIPPED = (
    "openspec/changes/archive",
    "CHANGELOG.md",
    "docs/adr",
    "tests/fixtures",
    "tests/docs/test_docs_adr_records.py",
    "tests/roadmap/test_roadmap_adr.py",
)
# Historical citations kept by (relative_path, adr_number) with reason, never skipping the whole
# file or using line numbers (#8552).
_HISTORY_EXCEPTIONS: dict[tuple[str, int], str] = {
    ("docs/SELF_IMPROVEMENT.md", 1): "Past session history record citing record 0001.",
}


def _superseded_numbers() -> set[int]:
    numbers: set[int] = set()
    for path in sorted((REPO_ROOT / "docs/adr").glob("*.md")):
        adr = adr_of(path.name, path.read_text(encoding="utf-8"))
        if adr is not None and adr.front_matter.status is AdrStatus.SUPERSEDED:
            numbers.add(adr.number)
    return numbers


def _paths() -> Iterator[tuple[Path, str]]:
    seen: set[str] = set()
    explicit = [REPO_ROOT / "k8s/README.md", *sorted(REPO_ROOT.glob("*.md"))]
    for path in explicit:
        if not path.is_file():
            continue
        relative = path.relative_to(REPO_ROOT).as_posix()
        if relative not in seen and not relative.startswith(_SKIPPED):
            seen.add(relative)
            yield path, relative
    for root in _SCANNED:
        for path in sorted((REPO_ROOT / root).rglob("*")):
            relative = path.relative_to(REPO_ROOT).as_posix()
            if (
                relative not in seen
                and path.is_file()
                and path.suffix in _SCANNED_SUFFIXES
                and not relative.startswith(_SKIPPED)
            ):
                seen.add(relative)
                yield path, relative


def _cited(text: str, superseded: set[int], *, relative: str = "") -> list[str]:
    """Each citation of a superseded record in `text`, as `<line>: <match>`."""
    return [
        f"{text.count(chr(10), 0, match.start()) + 1}: {match.group(0)}"
        for match in _ADR.finditer(text)
        if (number := int(match.group("number"))) in superseded
        and (relative, number) not in _HISTORY_EXCEPTIONS
    ]


def _citations() -> list[str]:
    superseded = _superseded_numbers()
    return [
        f"{relative}:{cited}"
        for path, relative in _paths()
        for cited in _cited(path.read_text(errors="ignore"), superseded, relative=relative)
    ]


def test_scan_scope_covers_k8s_docs_skills_and_root_markdown() -> None:
    """Widened scan roots cover k8s/devops, docs, .agents/skills, k8s/README.md, root *.md, and .conf (#8552)."""
    assert {"k8s/devops", "docs", ".agents/skills"} <= set(_SCANNED)
    assert ".conf" in _SCANNED_SUFFIXES
    collected = {relative for _, relative in _paths()}
    assert {"README.md", "CONTEXT.md", "AGENTS.md", "k8s/README.md"} <= collected
    assert any(path.endswith(".conf") for path in collected)
    assert not any(path.startswith("docs/adr") for path in collected)
    sample = f"See ADR {1:04d} and ADR {15:04d}."
    assert _cited(sample, {1, 15}, relative="docs/SELF_IMPROVEMENT.md") == [f"1: ADR {15:04d}"]


def test_a_citation_that_wraps_after_adr_is_found() -> None:
    wrapped = "(ADR\n    # 0016)"

    assert _cited(wrapped, {16}) == ["1: ADR\n    # 0016"]
    assert _cited(wrapped, set()) == []


def test_code_tests_and_workflows_cite_no_superseded_adr() -> None:
    assert _citations() == []
