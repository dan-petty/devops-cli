"""Finding locations keep paths with `+`, `@`, `~`, `%`, a space and non-ASCII letters.

Location patterns matched paths with `[a-zA-Z0-9_\\-./\\\\]` only. A path outside that class fell
through to a fallback that kept its first path-like fragment, so every finding under a corpus
named `playbooks+core+...` was saved as `.data/reviews/corpora/playbooks`, with no file and no
lines (#498). A path with a space was read as model prose and lost its start (#8530).
"""

from __future__ import annotations

import json

import pytest

from devops_cli.ai.review_schema import (
    Finding,
    canonicalize_finding_location,
    canonicalize_model_finding_location,
    parse_review_response,
)

_PATHS = [
    ".data/reviews/corpora/playbooks+core+security-1/files/core/audit.py",
    "include/c++/vector.hpp",
    "node_modules/@scope/pkg/index.js",
    "assets/logo@2x.svg",
    "~/.config/devops/config.yaml",
    "docs/100%-coverage.md",
    "docs/café/résumé.md",
]


@pytest.mark.parametrize("path", _PATHS)
def test_a_path_keeps_every_character_with_its_lines(path: str) -> None:
    """Verify the whole path survives, alone, with a line and with a range."""
    canonical = tuple(
        canonicalize_finding_location(loc) for loc in (path, f"{path}:7", f"{path}:12-20")
    )

    assert canonical == (path, f"{path}:7", f"{path}:12-20")


@pytest.mark.parametrize("path", _PATHS)
def test_a_path_is_normalized_like_any_other(path: str) -> None:
    """Verify reversed ranges, `#L` anchors, backticks and `, lines` apply to these paths."""
    canonical = tuple(
        canonicalize_finding_location(loc)
        for loc in (f"{path}:20-12", f"{path}#L7", f"`{path}:7`", f"{path}, lines 12-20")
    )

    assert canonical == (f"{path}:12-20", f"{path}:7", f"{path}:7", f"{path}:12-20")


@pytest.mark.parametrize("path", _PATHS)
def test_a_path_embedded_in_prose_is_extracted_whole(path: str) -> None:
    """Verify a location the model buried in a sentence keeps its full path."""
    location = canonicalize_model_finding_location(f"We need the lines. So location: {path}:12-20.")

    assert location == f"{path}:12-20"


def test_a_scanner_path_with_a_space_keeps_its_whole_path() -> None:
    """Verify the exact canonicalizer keeps each space inside a path (#8530)."""
    canonical = tuple(
        canonicalize_finding_location(loc)
        for loc in ("sub dir/b.py:21", "sub dir/b.py#L7", "sub dir/b.py, lines 12-20")
    )

    assert canonical == ("sub dir/b.py:21", "sub dir/b.py:7", "sub dir/b.py:12-20")


def test_a_finding_at_a_path_with_a_space_keeps_its_location() -> None:
    """Verify the display finding keeps the whole scanner path with a space (#8530)."""
    finding = Finding(severity="HIGH", location="sub dir/b.py:21", title="t")

    assert (finding.location, finding.is_empty) == ("sub dir/b.py:21", False)


def test_a_model_location_with_an_embedded_path_is_extracted() -> None:
    """Verify the model canonicalizer extracts a location from prose and rejects text with none."""
    prose = canonicalize_model_finding_location("the defect is in src/a.py:12")
    no_path = canonicalize_model_finding_location("We need to examine the query parser closely")

    assert (prose, no_path) == ("src/a.py:12", "")


def test_the_model_parser_extracts_a_prose_location() -> None:
    """Verify the model parser extracts a prose location before it builds a finding (#8530)."""
    reply = {
        "findings": [{"severity": "HIGH", "location": "the defect is in src/a.py:12", "title": "t"}]
    }
    findings = [{"severity": "HIGH", "location": "the defect is in src/a.py:12", "title": "t"}]

    parsed = (parse_review_response(json.dumps(reply)), parse_review_response(json.dumps(findings)))

    assert [r.findings[0].location for r in parsed if r is not None] == [
        "src/a.py:12",
        "src/a.py:12",
    ]


def test_a_dependency_target_keeps_a_scoped_package_path() -> None:
    """Verify `file:target` locations accept the same path characters."""
    location = canonicalize_finding_location("packages/@scope/web/package.json:lodash")

    assert location == "packages/@scope/web/package.json:lodash"


def test_a_finding_under_a_plus_named_corpus_keeps_its_file_and_lines() -> None:
    """Verify the #415 corpus case end to end through the Finding model."""
    finding = Finding(
        severity="HIGH",
        location=".data/reviews/corpora/playbooks+core+security+crypto/files/crypto/kh.py:248-250",
        title="Directory created world-writable",
        description="mkdir(mode=0o777)",
    )

    assert (finding.location, finding.is_empty) == (
        ".data/reviews/corpora/playbooks+core+security+crypto/files/crypto/kh.py:248-250",
        False,
    )
