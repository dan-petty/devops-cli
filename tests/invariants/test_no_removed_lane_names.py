"""Ensure due-table row groups no longer carry removed lane names (#5560)."""

from __future__ import annotations

import re

from tests.support.paths import REPO_ROOT

_REMOVED_LANE_RE = re.compile(r"\b(?:status|model|triage)[ -]lane\b", re.IGNORECASE)


def test_no_lane_rows_constants_remain_in_src_or_tests() -> None:
    hits: list[str] = []
    for folder in ("src", "tests"):
        for path in sorted((REPO_ROOT / folder).rglob("*.py")):
            if path.name == "test_no_removed_lane_names.py":
                continue
            text = path.read_text(encoding="utf-8")
            if "_LANE_ROWS" in text:
                hits.append(str(path.relative_to(REPO_ROOT)))
    assert hits == []


def test_source_specs_and_non_adr_docs_name_no_removed_lane() -> None:
    hits: list[str] = []
    targets = [
        REPO_ROOT / "src" / "devops_cli" / "roadmap" / "run.py",
        REPO_ROOT / "src" / "devops_cli" / "server" / "counter_series.py",
        *sorted((REPO_ROOT / "openspec" / "specs").rglob("*.md")),
        *(
            p
            for p in sorted((REPO_ROOT / "docs").rglob("*.md"))
            if "adr" not in p.relative_to(REPO_ROOT).parts
        ),
    ]
    for path in targets:
        text = path.read_text(encoding="utf-8")
        if _REMOVED_LANE_RE.search(text):
            hits.append(str(path.relative_to(REPO_ROOT)))
    assert hits == []


def test_roadmap_service_prometheus_fixture_uses_no_removed_lane_labels() -> None:
    fixture = REPO_ROOT / "tests" / "fixtures" / "prometheus_rules" / "roadmap_service_tests.yaml"
    text = fixture.read_text(encoding="utf-8")
    assert 'lane="model"' not in text
    assert 'lane="status"' not in text
    assert 'lane="refine"' not in text
    assert 'lane="metrics"' not in text
