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
_SCANNED = ("src", "tests", ".github", "k8s/devops", "docs", ".agents/skills", "openspec/specs")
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
# A living spec cites the record in force for each rule (#8974). These citations are scenario
# inputs of the ADR checks and records of past consolidations, so they keep their numbers. The key
# of each is a spec, a record and a reason. A test checks that the spec still cites the record.
_SPEC_HISTORY: dict[str, dict[int, str]] = {
    "adr-0060-renovate-pins": {
        27: "Purpose: the record that ADR 0060 superseded.",
        40: "Purpose: the record that ADR 0060 superseded.",
    },
    "adr-records": {
        1: "Heading: the record that ADR 0042 consolidated.",
        3: "Scenario input: a source file that cites a superseded record.",
        5: "Scenario input: the front matter status `superseded by` with a record.",
        13: "Heading: the record that the pin policy record amended.",
        16: "Scenario input: a wrapped citation. Heading: the record that ADR 0042 consolidated.",
        19: "Heading and outcome: the record that ADR 0044 consolidated.",
        20: "Heading and outcome: the record that ADR 0044 consolidated.",
    },
    "adr-rumdl-hook": {
        10: "Scenario input: an ADR file that the hook skips.",
    },
    "merge-gate-adr": {
        4: "Purpose and requirement: the record that ADR 0043 superseded.",
        14: "Purpose and requirement: the record that ADR 0043 superseded.",
    },
    "roadmap-alternatives/adr": {
        1: "Scenario input: a record that a later record supersedes.",
        2: "Scenario input: a record that supersedes an older record.",
        4: "Scenario input: a record that another record supersedes or amends.",
        5: "Scenario input: a record that supersedes an older record.",
        7: "Scenario input: a record that a later record supersedes.",
        14: "Scenario input: a record that amends another record.",
    },
    "roadmap-alternatives/inventory": {
        14: "Scenario input of `validate_reply`.",
    },
    "roadmap-alternatives/verdicts": {
        4: "Scenario input of `validate_reply`.",
        5: "Scenario input of `validate_reply` and `rejects()`.",
        7: "Scenario input of `validate_reply`.",
        21: "Scenario input of `rejects()`.",
    },
    "roadmap-resolve": {
        21: "Scenario: the records that superseded record 0021.",
    },
}
_HISTORY_EXCEPTIONS |= {
    (f"openspec/specs/{capability}/spec.md", number): reason
    for capability, records in _SPEC_HISTORY.items()
    for number, reason in records.items()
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


def test_scan_reads_the_living_specs() -> None:
    """A living spec states a rule that a reader follows, so the scan reads it (#8974)."""
    collected = {relative for _, relative in _paths()}
    assert "openspec/specs/decision-steps/spec.md" in collected
    assert "openspec/specs" in _SCANNED
    assert not any(path.startswith("openspec/changes") for path in collected)


def test_history_exceptions_of_a_living_spec_name_a_cited_record() -> None:
    """Each exception under `openspec/specs/` names a file that cites the record, with a reason (#8974)."""
    for (relative, number), reason in _HISTORY_EXCEPTIONS.items():
        if not relative.startswith("openspec/specs/"):
            continue
        path = REPO_ROOT / relative
        assert path.is_file(), f"{relative}: the file of the exception does not exist"
        text = path.read_text(errors="ignore")
        cited = {int(match.group("number")) for match in _ADR.finditer(text)}
        assert number in cited, f"{relative}: the file no longer cites record {number:04d}"
        assert reason.strip(), f"{relative}: the exception for record {number:04d} has no reason"


def test_a_citation_that_wraps_after_adr_is_found() -> None:
    wrapped = "(ADR\n    # 0016)"

    assert _cited(wrapped, {16}) == ["1: ADR\n    # 0016"]
    assert _cited(wrapped, set()) == []


def test_code_tests_and_workflows_cite_no_superseded_adr() -> None:
    assert _citations() == []
