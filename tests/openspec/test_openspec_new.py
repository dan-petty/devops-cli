"""Acceptance tests for `devops openspec new` (#3203)."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_OPENSPEC_SCAFFOLD_MARKER,
    CONST_OPENSPEC_SPECS_DIR,
)
from devops_cli.openspec.gate import GateCheck, check_openspec
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.openspec import OpenSpecFake
from tests.support.paths import REPO_ROOT

Cli = Callable[..., Any]
TITLE = "feat(openspec): scaffold the change folder"
CHANGE_NAME = "3203-scaffold-the-change-folder"
BRANCH = "feat/3203-scaffold-the-change-folder"


def _clean_tree(openspec_fake: OpenSpecFake) -> Path:
    """Build a clean checkout from the empty scenario."""
    return openspec_fake.tree("empty")


def test_new_creates_the_four_files_with_title(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: The command creates the change folder."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result = cli("openspec", "new", "3203", "--title", TITLE)

    assert result.exit_code == 0, result.output
    change_folder = tree / "openspec/changes" / CHANGE_NAME
    assert change_folder.is_dir()
    for filename in (".openspec.yaml", "proposal.md", "design.md", "tasks.md"):
        assert (change_folder / filename).is_file()


def test_new_reads_issue_title_from_github_when_title_absent(
    cli: Cli,
    openspec_fake: OpenSpecFake,
    github_api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Requirement: The command reads the issue title."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)
    github_api.route(
        "GET",
        "/repos/unknown/repo/issues/3203",
        github_json({"number": 3203, "title": TITLE, "body": "", "state": "open"}),
    )

    result = cli("openspec", "new", "3203")

    assert result.exit_code == 0, result.output
    change_folder = tree / "openspec/changes" / CHANGE_NAME
    assert change_folder.is_dir()
    assert BRANCH in result.output


def test_proposal_holds_six_headings_and_cites_issue(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: The proposal holds the project sections."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result = cli("openspec", "new", "3203", "--title", TITLE)
    assert result.exit_code == 0, result.output

    proposal = (tree / "openspec/changes" / CHANGE_NAME / "proposal.md").read_text(encoding="utf-8")
    headings = [
        "## Why",
        "## What Changes",
        "## Capabilities",
        "## Impact",
        "## Feasibility",
        "## Existing Tool Considered",
    ]
    last_pos = -1
    for heading in headings:
        pos = proposal.find(heading)
        assert pos != -1, f"Missing {heading}"
        assert pos > last_pos, f"{heading} out of order"
        last_pos = pos

    why_section = proposal[proposal.find("## Why") : proposal.find("## What Changes")]
    assert "#3203" in why_section


def test_proposal_why_comment_has_no_closing_keyword() -> None:
    """`scaffold_proposal` cites the issue without any closing keyword (#5398)."""
    from devops_cli.openspec.scaffold import scaffold_proposal
    from devops_cli.roadmap.stage.stage_change import closing_keyword_in

    proposal = scaffold_proposal(5345)
    why_section = proposal[proposal.find("## Why") : proposal.find("## What Changes")]
    assert "#5345" in why_section
    assert "Closes #5345" not in proposal
    assert closing_keyword_in(why_section) is None


def test_design_holds_decisions_and_rejected_alternatives_with_marker(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: The design file holds decisions and rejected alternatives."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result = cli("openspec", "new", "3203", "--title", TITLE)
    assert result.exit_code == 0, result.output

    design = (tree / "openspec/changes" / CHANGE_NAME / "design.md").read_text(encoding="utf-8")
    assert "## Decisions" in design
    assert "## Rejected alternatives" in design
    for section in (
        design[design.find("## Decisions") : design.find("## Rejected alternatives")],
        design[design.find("## Rejected alternatives") :],
    ):
        lines = [
            line.strip()
            for line in section.splitlines()
            if line.strip() and not line.startswith("#")
        ]
        assert lines, "Section is empty"
        assert all(line.endswith(CONST_OPENSPEC_SCAFFOLD_MARKER) for line in lines)


def test_tasks_holds_behavior_and_documents_groups(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: The tasks file holds a behavior group and a documents group."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result = cli("openspec", "new", "3203", "--title", TITLE)
    assert result.exit_code == 0, result.output

    tasks = (tree / "openspec/changes" / CHANGE_NAME / "tasks.md").read_text(encoding="utf-8")
    assert "## 1. Behavior" in tasks
    assert "## 2. Documents" in tasks
    assert "uv run devops ci docs" in tasks
    assert "uv run devops ci test" in tasks

    pos_behavior = tasks.find("## 1. Behavior")
    pos_documents = tasks.find("## 2. Documents")
    assert pos_behavior < pos_documents

    behavior_section = tasks[pos_behavior:pos_documents]
    pos_test = behavior_section.find("Write failing test")
    pos_impl = behavior_section.find("Implement the behavior")
    assert pos_test != -1
    assert pos_impl != -1
    assert pos_test < pos_impl


def test_folder_and_branch_share_one_slug(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: The folder and the branch share one slug."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result = cli("openspec", "new", "3203", "--title", TITLE)
    assert result.exit_code == 0, result.output

    assert CHANGE_NAME in result.output
    assert BRANCH in result.output


def test_existing_folder_stops_the_command(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: An existing folder stops the command."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result1 = cli("openspec", "new", "3203", "--title", TITLE)
    assert result1.exit_code == 0

    result2 = cli("openspec", "new", "3203", "--title", TITLE)
    assert result2.exit_code == 1
    assert CHANGE_NAME in result2.output


def test_two_runs_write_the_same_bytes(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: Two runs write the same bytes."""
    tree1 = openspec_fake.trees / "run1"
    tree1.mkdir()
    tree2 = openspec_fake.trees / "run2"
    tree2.mkdir()

    from tests.support.openspec_scenarios import build_scenario

    build_scenario("empty", tree1, openspec_fake.committed_skills)
    build_scenario("empty", tree2, openspec_fake.committed_skills)

    monkeypatch.chdir(tree1)
    res1 = cli("openspec", "new", "3203", "--title", TITLE)
    assert res1.exit_code == 0

    monkeypatch.chdir(tree2)
    res2 = cli("openspec", "new", "3203", "--title", TITLE)
    assert res2.exit_code == 0

    folder1 = tree1 / "openspec/changes" / CHANGE_NAME
    folder2 = tree2 / "openspec/changes" / CHANGE_NAME

    for filename in ("proposal.md", "design.md", "tasks.md"):
        assert (folder1 / filename).read_bytes() == (folder2 / filename).read_bytes()

    yaml1 = re.sub(r"created:.*\n", "", (folder1 / ".openspec.yaml").read_text(encoding="utf-8"))
    yaml2 = re.sub(r"created:.*\n", "", (folder2 / ".openspec.yaml").read_text(encoding="utf-8"))
    assert yaml1 == yaml2


def test_gate_refuses_scaffold_marker(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: The gate refuses the scaffold marker."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result = cli("openspec", "new", "3203", "--title", TITLE)
    assert result.exit_code == 0

    findings = check_openspec(tree)
    scaffold_findings = [f for f in findings if f.check == GateCheck.SCAFFOLD]
    assert scaffold_findings
    assert any("proposal.md" in f.detail for f in scaffold_findings)


def test_delta_chooses_modified_or_added_from_base_spec(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: The delta chooses ADDED or MODIFIED from the base spec."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    # Copy the nested roadmap-refine/selection base spec into the fake tree
    base_spec_dir = tree / CONST_OPENSPEC_SPECS_DIR / "roadmap-refine/selection"
    base_spec_dir.mkdir(parents=True, exist_ok=True)
    real_spec = REPO_ROOT / CONST_OPENSPEC_SPECS_DIR / "roadmap-refine/selection/spec.md"
    (base_spec_dir / "spec.md").write_text(real_spec.read_text(encoding="utf-8"), encoding="utf-8")

    result = cli(
        "openspec",
        "new",
        "3203",
        "--title",
        TITLE,
        "--capability",
        "roadmap-refine/selection:Only the limit stops a refine round",
    )
    assert result.exit_code == 0, result.output

    delta = (
        tree / "openspec/changes" / CHANGE_NAME / "specs/roadmap-refine/selection/spec.md"
    ).read_text(encoding="utf-8")
    assert "## MODIFIED Requirements" in delta
    assert "Only the limit stops a refine round" in delta
    assert "Scenario: A backlog full of Ready items" in delta


def test_new_capability_gets_purpose_and_added(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: A new capability gets a Purpose."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result = cli(
        "openspec",
        "new",
        "3203",
        "--title",
        TITLE,
        "--capability",
        "openspec-scaffold:Command creates the change folder",
    )
    assert result.exit_code == 0, result.output

    delta = (tree / "openspec/changes" / CHANGE_NAME / "specs/openspec-scaffold/spec.md").read_text(
        encoding="utf-8"
    )
    assert "## Purpose" in delta
    purpose_line = delta[delta.find("## Purpose") : delta.find("## ADDED Requirements")].strip()
    assert len(purpose_line) >= 50
    assert "## ADDED Requirements" in delta
    assert "Command creates the change folder" in delta


def test_skip_specs_follows_paths(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: skip_specs follows the named paths."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    # 1. Non-observable paths -> skip_specs: true
    result_non_obs = cli(
        "openspec",
        "new",
        "3203",
        "--title",
        TITLE,
        "--paths",
        "tests/test_openspec_new.py",
        "--paths",
        "docs/openspec.md",
    )
    assert result_non_obs.exit_code == 0
    yaml_content = (tree / "openspec/changes" / CHANGE_NAME / ".openspec.yaml").read_text(
        encoding="utf-8"
    )
    assert "skip_specs: true" in yaml_content


def test_skip_specs_false_when_observable_paths(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: skip_specs is false when observable paths given."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result_obs = cli(
        "openspec",
        "new",
        "3204",
        "--title",
        "feat: add new feature",
        "--paths",
        "src/devops_cli/foo.py",
    )
    assert result_obs.exit_code == 0
    yaml_content = (tree / "openspec/changes/3204-add-new-feature/.openspec.yaml").read_text(
        encoding="utf-8"
    )
    assert "skip_specs: false" in yaml_content


def test_dry_run_makes_no_request_and_writes_nothing(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: A dry run makes no request."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result = cli("openspec", "new", "3203", "--title", TITLE, "--dry-run")
    assert result.exit_code == 0, result.output
    assert not (tree / "openspec/changes" / CHANGE_NAME).exists()
    assert CHANGE_NAME in result.output
    assert BRANCH in result.output


def test_dry_run_requires_title(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: A dry run without title is refused."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result = cli("openspec", "new", "3203", "--dry-run")
    assert result.exit_code == 1
    assert "--title" in result.output


def test_output_names_next_steps(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement: The command prints the next steps."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)

    result = cli("openspec", "new", "3203", "--title", TITLE)
    assert result.exit_code == 0
    assert BRANCH in result.output
    assert "uv run devops ci" in result.output
    assert f"uv run devops openspec archive {CHANGE_NAME}" in result.output


def test_the_output_names_the_branch_of_the_checkout_and_its_slug(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The folder takes the slug of the branch of the same issue, and the output names that
    branch (#4593)."""
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)
    monkeypatch.setattr(
        "devops_cli.openspec.scaffold.current_branch", lambda root: "fix/3203-alpha"
    )

    result = cli("openspec", "new", "3203", "--title", "fix(openspec): beta")

    assert "Created openspec/changes/3203-alpha on branch fix/3203-alpha." in result.output
    assert "3203-beta" not in result.output


def test_a_branch_of_another_issue_is_a_suggestion(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)
    current = "docs/5225-adr-front-matter-and-rules"
    monkeypatch.setattr("devops_cli.openspec.scaffold.current_branch", lambda root: current)

    result = cli("openspec", "new", "3203", "--title", "fix(openspec): alpha")

    assert f"Branch:  {current}" in result.output
    assert (
        "The branch fix/3203-alpha is a suggestion for this change. This checkout is not on it."
        in result.output
    )


def test_a_detached_head_names_no_branch(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)
    monkeypatch.setattr("devops_cli.openspec.scaffold.current_branch", lambda root: "")

    result = cli("openspec", "new", "3203", "--title", "fix(openspec): alpha")

    assert "Branch:  HEAD detached" in result.output
    assert "on branch" not in result.output
    assert (tree / "openspec/changes/3203-alpha").is_dir()


def test_the_dry_run_names_the_folder_and_branch_of_a_real_run(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = _clean_tree(openspec_fake)
    monkeypatch.chdir(tree)
    monkeypatch.setattr(
        "devops_cli.openspec.scaffold.current_branch", lambda root: "fix/3203-alpha"
    )

    result = cli("openspec", "new", "3203", "--dry-run", "--title", "fix(openspec): beta")

    assert "Would create openspec/changes/3203-alpha on branch fix/3203-alpha." in result.output
    assert "Branch: fix/3203-alpha" in result.output
    assert not (tree / "openspec/changes/3203-alpha").exists()


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _init_git_repo(path: Path, *, origin: str | None = None) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q")
    _git(path, "config", "user.email", "tester@example.com")
    _git(path, "config", "user.name", "Tester")
    if origin is not None:
        _git(path, "remote", "add", "origin", origin)
    _git(path, "commit", "--allow-empty", "-q", "-m", "init")


def test_new_writes_linked_worktree_of_nested_clone(
    cli: Cli,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`devops openspec new` writes inside a linked worktree of another repository below a workspace."""
    outer = tmp_path / "outer"
    _init_git_repo(outer)
    (outer / "pyproject.toml").write_text('[project]\nname = "outer"\n', encoding="utf-8")

    clone = outer / "repos" / "dan-petty" / "homelab"
    _init_git_repo(clone, origin="https://github.com/dan-petty/homelab.git")
    wt = outer / ".data" / "agent" / "worktrees" / "h-284"
    wt.parent.mkdir(parents=True, exist_ok=True)
    _git(clone, "worktree", "add", "-q", "-b", "feat/284-fit-ollama", str(wt))

    monkeypatch.chdir(wt)
    result = cli(
        "openspec",
        "new",
        "284",
        "--repo",
        "dan-petty/homelab",
        "--title",
        "feat: fit ollama",
    )

    assert result.exit_code == 0, result.output
    assert (wt / "openspec/changes/284-fit-ollama").is_dir()
    assert not (outer / "openspec").exists()


def test_new_with_repo_mismatch_stops_before_writing(
    cli: Cli,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`devops openspec new --repo` refuses when the working checkout origin names another repo."""
    checkout = tmp_path / "homelab"
    _init_git_repo(checkout, origin="https://github.com/dan-petty/homelab.git")

    monkeypatch.chdir(checkout)
    result = cli("openspec", "new", "284", "--repo", "dan-petty/other")

    assert result.exit_code == 1
    assert "dan-petty/other" in result.output
    assert "dan-petty/homelab" in result.output
    assert not (checkout / "openspec").exists()


def test_new_with_repo_and_no_origin_stops_before_writing(
    cli: Cli,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`devops openspec new --repo` refuses when the working checkout has no origin remote."""
    checkout = tmp_path / "local-only"
    _init_git_repo(checkout, origin=None)

    monkeypatch.chdir(checkout)
    result = cli("openspec", "new", "284", "--repo", "dan-petty/homelab")

    assert result.exit_code == 1
    assert "dan-petty/homelab" in result.output
    assert "no origin" in result.output.lower()
    assert not (checkout / "openspec").exists()
