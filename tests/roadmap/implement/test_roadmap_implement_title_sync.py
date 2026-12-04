"""Unit tests for delivery pull request title and Conventional Commit type derivation (#4127),
and for the scope that the title check of the target repository refuses (#8179)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.roadmap.implement.implement_phases import (
    _declared_labels,
    _PublishStop,
    _title,
    plan_commit_type,
    proposal_summary,
    valid_scope_labels,
)
from devops_cli.roadmap.phases.publish import NewTree
from devops_cli.roadmap.stage.stage_change import delivery_title
from devops_cli.roadmap.stores.store import Item
from devops_cli.roadmap.title_labels import declared_label_names
from tests.support.paths import REPO_ROOT

_TESTS_ONLY = ("tests/roadmap/implement/test_roadmap_implement_title_sync.py",)
_SOURCE_ONLY = ("src/devops_cli/roadmap/implement/implement_phases.py",)


def test_plan_commit_type_test_only() -> None:
    """A plan that changes only paths under tests/ uses test."""
    paths = [
        "tests/roadmap/stage/test_roadmap_stage_eval_gates.py",
        "openspec/changes/archive/2026-11-08-4057-cache-registry-table-in-stage-eval/proposal.md",
        "openspec/changes/archive/2026-11-08-4057-cache-registry-table-in-stage-eval/tasks.md",
    ]
    assert plan_commit_type(paths, "perf") == "test"


def test_plan_commit_type_docs_only() -> None:
    """A plan that changes only docs/, openspec/ or markdown files uses docs."""
    paths = [
        "docs/roadmap/guide.md",
        "openspec/specs/roadmap/spec.md",
        "README.md",
    ]
    assert plan_commit_type(paths, "feat") == "docs"


def test_plan_commit_type_ci_only() -> None:
    """A plan that changes only .github/workflows/ or .github/actions/ uses ci."""
    paths = [
        ".github/workflows/ci.yml",
        ".github/actions/setup-python/action.yml",
    ]
    assert plan_commit_type(paths, "fix") == "ci"


def test_plan_commit_type_mixed_paths_keeps_issue_type() -> None:
    """Any other set of paths keeps the issue title type."""
    paths = [
        "src/devops_cli/roadmap/stage/stage_change.py",
        "tests/roadmap/stage/test_roadmap_stage_title.py",
    ]
    assert plan_commit_type(paths, "perf") == "perf"


def test_plan_commit_type_empty_paths() -> None:
    """Empty paths keep the issue type."""
    assert plan_commit_type([], "feat") == "feat"
    assert plan_commit_type(["openspec/changes/foo/tasks.md"], "fix") == "fix"


def test_plan_commit_type_none_issue_type() -> None:
    """None issue type returns None."""
    assert plan_commit_type(["tests/roadmap/test_job.py"], None) is None


def test_proposal_summary_from_summary_section(tmp_path: Path) -> None:
    """The summary comes from the first non-empty line of the ## Summary section."""
    proposal = tmp_path / "proposal.md"
    proposal.write_text(
        "# Proposal\n\n## Summary\n\npin a single registry read\n\n## What Changes\n\n- Add two regression tests\n",
        encoding="utf-8",
    )
    text = proposal.read_text(encoding="utf-8")
    assert proposal_summary(text) == "pin a single registry read"
    assert proposal_summary(text, section="changes") == "Add two regression tests"


def test_proposal_summary_nonexistent_file() -> None:
    """A tree with no `proposal.md` gives no text and no summary."""
    assert proposal_summary(None) is None


def test_proposal_summary_fallback_to_what_changes(tmp_path: Path) -> None:
    """The summary falls back to the first bullet of ## What Changes when ## Summary is missing."""
    proposal = tmp_path / "proposal.md"
    proposal.write_text(
        "# Proposal\n\n## Why\n\nSome reason\n\n## What Changes\n\n- Add two regression tests\n- Second change\n",
        encoding="utf-8",
    )
    assert proposal_summary(proposal.read_text(encoding="utf-8")) == "Add two regression tests"


def test_proposal_summary_none_when_both_missing(tmp_path: Path) -> None:
    """None is returned when neither ## Summary nor ## What Changes has usable text."""
    proposal = tmp_path / "proposal.md"
    proposal.write_text("# Proposal\n\n## Why\n\nSome reason\n", encoding="utf-8")
    assert proposal_summary(proposal.read_text(encoding="utf-8")) is None


def test_delivery_title_with_derived_type_and_summary() -> None:
    """delivery_title combines the derived Conventional Commit type, scope, and summary."""
    title = delivery_title(
        "perf(roadmap): cache registry_table in stage eval replay",
        summary="pin a single registry read",
        commit_type="test",
    )
    assert title == "test(roadmap): pin a single registry read"


def test_delivery_title_without_summary_uses_issue_summary() -> None:
    """delivery_title preserves the issue summary when summary is None."""
    title = delivery_title(
        "perf(roadmap): cache registry_table in stage eval replay",
        commit_type="test",
    )
    assert title == "test(roadmap): cache registry_table in stage eval replay"


def test_delivery_title_keeps_unlisted_issue_type_when_commit_type_is_none() -> None:
    """delivery_title keeps unlisted issue type when commit_type is None."""
    title = delivery_title(
        "wip(cli): add a flag",
        summary="add a flag",
        commit_type=None,
    )
    assert title == "wip(cli): add a flag"


def test_delivery_title_strips_exclamation() -> None:
    """delivery_title strips exclamation from breaking change."""
    title = delivery_title(
        "feat(roadmap)!: breaking change",
        summary="breaking change",
        commit_type="feat",
    )
    assert title == "feat(roadmap): breaking change"


def _item(title: str) -> Item:
    """An item of the repository with the title `title`."""
    return Item(number=8179, title=title, url="https://example.com/8179")


def test_an_undeclared_scope_goes() -> None:
    """`_title` drops a scope that the title check of the target repository refuses (#8179)."""
    title = _title(
        _item("fix(test): mock HTTP in IPv6 zone probe test"),
        "mock HTTP in the IPv6 zone probe test",
        _TESTS_ONLY,
        "push",
        ("scope/roadmap", "scope/tests"),
    )
    assert title == "test: mock HTTP in the IPv6 zone probe test"


def test_a_declared_scope_stays() -> None:
    """`_title` keeps a scope that the label file of the target repository declares (#8179)."""
    title = _title(
        _item("fix(roadmap): keep the delivery scope"),
        "keep the delivery scope",
        _SOURCE_ONLY,
        "push",
        ("scope/roadmap",),
    )
    assert title == "fix(roadmap): keep the delivery scope"


@pytest.mark.parametrize("scope", ["ci", "deps", "docs", "main", "spec"])
def test_a_special_scope_stays(scope: str) -> None:
    """`_title` keeps a scope that the title check accepts with no label (#8179)."""
    title = _title(
        _item(f"fix({scope}): keep the delivery scope"),
        "keep the delivery scope",
        _SOURCE_ONLY,
        "push",
        (),
    )
    assert title == f"fix({scope}): keep the delivery scope"


def test_a_tree_with_no_labels_file_declares_no_label(tmp_path: Path) -> None:
    """A new tree that holds no `.github/labels.yml` declares no label, so `_title` keeps only a
    special scope (#8179)."""
    assert _declared_labels(NewTree(tmp_path, ()), "push") == ()


@pytest.mark.parametrize("text", ["a: [", "- foo: 1\n"])
def test_a_labels_file_that_is_no_label_list_stops_the_item(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    """A `.github/labels.yml` that is not YAML or not a label list is a stop of the item with a
    reason, not an error out of the publish phase (#8179)."""
    monkeypatch.setattr(NewTree, "text", lambda _tree, _path: text)
    with pytest.raises(_PublishStop) as stop:
        _declared_labels(NewTree(tmp_path, ()), "push")
    assert stop.value.stop.step == "push"
    assert ".github/labels.yml" in stop.value.stop.reason


def _title_check_scopes() -> tuple[str, ...]:
    """The scopes of the input `scopes` of `.github/workflows/pr-title.yml`."""
    text = (REPO_ROOT / ".github" / "workflows" / "pr-title.yml").read_text(encoding="utf-8")
    lines = text.splitlines()
    start = lines.index("      scopes: |") + 1
    return tuple(line.strip() for line in lines[start:] if line.startswith("        "))


def test_every_scope_of_the_title_check_is_valid() -> None:
    """Each scope of the title check of this repository is valid by the rule of `_title`, and
    `test` is not (#8179)."""
    labels = (REPO_ROOT / ".github" / "labels.yml").read_text(encoding="utf-8")
    valid = valid_scope_labels(declared_label_names(labels))
    refused = [scope for scope in _title_check_scopes() if f"scope/{scope}" not in valid]
    assert refused == []
    assert "scope/test" not in valid
