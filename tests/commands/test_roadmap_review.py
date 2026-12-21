"""`devops roadmap review run` (#4686): its dry run, its refusals, and the data.json that a run
writes, through the command layer with git answered from the recorded scenario `review_window`."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.settings import load_settings
from devops_cli.core.repo import resolve_data_path
from devops_cli.roadmap.project_review.catalog import load_catalog
from tests.support.fakes.git import GitFake
from tests.support.fakes.github import GitHubApiFake
from tests.support.fakes.process import ProcessFake

VERSION = "v1.0.0..v1.1.1"


@pytest.fixture
def checkout(git_fake: GitFake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The working directory in the repository of the scenario `review_window`."""
    git_fake.replay("review_window")
    repo = tmp_path / "project"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.chdir(repo)
    return repo


def test_a_dry_run_starts_no_program_and_lists_the_git_commands(
    cli: Callable[..., Any], process_fake: ProcessFake
) -> None:
    result = cli("roadmap", "review", "run", "--version", VERSION, "--dry-run")

    assert result.exit_code == 0, result.output
    assert process_fake.calls == []
    assert "log -1 --format=%H%x09%ct --end-of-options 'v1.0.0^{commit}'" in result.stdout
    assert (
        "log --first-parent -M --numstat -z --format=%x1e%H%x1f%ct%x1f%an%x1f%s "
        "'<base commit>..<head commit>'"
    ) in result.stdout


def test_a_dry_run_of_a_week_lists_the_commits_before_each_time(
    cli: Callable[..., Any], process_fake: ProcessFake
) -> None:
    result = cli("roadmap", "review", "run", "--week", "2026-W40", "--dry-run")

    assert result.exit_code == 0, result.output
    assert process_fake.calls == []
    assert "--before=@1790553600" in result.stdout
    assert "--before=@1791158400" in result.stdout


@pytest.mark.usefixtures("refuse_requests")
def test_a_dry_run_of_seven_days_lists_each_fact_of_the_catalog_and_sends_no_request(
    cli: Callable[..., Any], process_fake: ProcessFake
) -> None:
    """The plan lists each fact id with its reader kind and its rendered query (#4692)."""
    result = cli(
        "roadmap", "review", "run", "--last", "7d", "--repo", "example/project", "--dry-run"
    )

    assert result.exit_code == 0, result.output
    assert process_fake.calls == []
    missing = [
        fact.id
        for fact in load_catalog().facts
        if f"{fact.reader} {fact.id}: " not in result.stdout
    ]
    assert missing == []
    assert "{repo}" not in result.stdout
    assert "{range}" not in result.stdout


@pytest.mark.usefixtures("refuse_requests")
def test_a_dry_run_lists_the_path_checks_at_the_base_and_the_head_commits(
    cli: Callable[..., Any], process_fake: ProcessFake
) -> None:
    """A path condition reads the commits of the window, not the working tree (#6612)."""
    result = cli(
        "roadmap", "review", "run", "--last", "7d", "--repo", "example/project", "--dry-run"
    )

    assert result.exit_code == 0, result.output
    assert process_fake.calls == []
    shown = [
        f"ls-tree --name-only --end-of-options '{commit}' openspec/specs" in result.stdout
        for commit in ("<base commit>", "<head commit>")
    ]
    assert shown == [True, True]


def test_a_dry_run_prints_the_project_namespaces_of_the_setting_and_sends_no_request(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    config: Callable[..., Path],
    refuse_requests: list[str],
) -> None:
    """A fact that names workloads reads only the project namespaces (#6615)."""
    config(roadmap={"project_review": {"namespaces": ["devops", "agents"]}})

    result = cli(
        "roadmap", "review", "run", "--last", "7d", "--repo", "example/project", "--dry-run"
    )

    assert result.exit_code == 0, result.output
    assert ('namespace=~"devops|agents"' in result.stdout, "{namespaces}" in result.stdout) == (
        True,
        False,
    )
    assert "kube_namespace_labels" not in result.stdout
    assert (process_fake.calls, refuse_requests) == ([], [])


def test_a_dry_run_with_no_namespace_setting_plans_the_label_read(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    config: Callable[..., Path],
    refuse_requests: list[str],
) -> None:
    """With no setting, the plan names the namespaces that the label read gives, and lists that
    read before the reads of the catalog (#10852)."""
    config(
        prometheus={"url": "http://prometheus.example.com:9090"},
        roadmap={"project_review": {"namespaces": []}},
    )

    result = cli(
        "roadmap", "review", "run", "--last", "7d", "--repo", "example/project", "--dry-run"
    )

    assert result.exit_code == 0, result.output
    labels = (
        'kube_namespace_labels{label_roadmap_devops_cli_owner="example",'
        'label_roadmap_devops_cli_repo="project"}'
    )
    assert (
        'namespace=~"<namespaces of the repository labels>"' in result.stdout,
        labels in result.stdout,
        'namespace=~""' in result.stdout,
        "{namespaces}" in result.stdout,
    ) == (True, True, False, False)
    assert result.stdout.index(labels) < result.stdout.index("prometheus.restarts: ")
    assert (process_fake.calls, refuse_requests) == ([], [])


def test_two_windows_are_refused_before_any_read(
    cli: Callable[..., Any], process_fake: ProcessFake
) -> None:
    result = cli("roadmap", "review", "run", "--version", VERSION, "--last", "7d")

    assert result.exit_code == 1
    assert "Give one window" in result.output
    assert process_fake.calls == []


def test_a_run_writes_data_json_under_the_data_directory_and_prints_it(
    cli: Callable[..., Any], checkout: Path, github_api: GitHubApiFake
) -> None:
    result = cli("roadmap", "review", "run", "--version", VERSION, "--json")

    assert result.exit_code == 0, result.output
    folder = resolve_data_path(load_settings().data.dir) / "project-review/example/project"
    written = json.loads((folder / VERSION / "data.json").read_text(encoding="utf-8"))
    schema = json.loads((folder / VERSION / "data.schema.json").read_text(encoding="utf-8"))
    assert json.loads(result.stdout) == written
    assert (written["repo"], written["window"]["id"], schema["title"]) == (
        "example/project",
        VERSION,
        "ReviewData",
    )
    assert [fact["id"] for fact in written["facts"]] == [
        "git.commits",
        "git.commit_types",
        "git.net_change",
        "git.churn",
        "git.releases",
        "git.release_tags",
        "git.hotspots",
        "lizard.complexity",
        "functional.change",
        *(fact.id for fact in load_catalog().facts),
    ]
    assert all(fact["reason"] for fact in written["facts"] if fact["status"] != "ok")


@pytest.mark.usefixtures("refuse_requests")
def test_a_dry_run_with_no_window_lists_each_repository_of_service_repos(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    config: Callable[..., Path],
) -> None:
    """A dry run with no window lists every repository of `service.repos` with its sections and
    conditions, without starting git or sending requests (#4730)."""
    repos = [
        "dan-petty/devops-cli",
        "dan-petty/homelab",
        "dan-petty/infra",
        "dan-petty/devtools",
        "dan-petty/docs",
        "dan-petty/charts",
        "dan-petty/scripts",
    ]
    config(service={"repos": repos})

    result = cli("roadmap", "review", "run", "--dry-run")

    assert result.exit_code == 0, result.output
    assert (process_fake.calls) == []
    catalog = load_catalog()
    sections_blocks = [
        part for part in result.stdout.split("\n\n") if part.strip().startswith("Repository ")
    ]
    assert len(sections_blocks) == 7
    for repo_name, block in zip(repos, sections_blocks, strict=True):
        assert repo_name in block
        for section in catalog.sections:
            assert section.title in block
        for fact in catalog.facts:
            lines = [line for line in block.splitlines() if f"{fact.id}:" in line]
            assert len(lines) == 1
            if fact.reader == "prometheus":
                assert "The setting prometheus.url has no value." in lines[0]
            if fact.reader == "openspec":
                assert "the base and the head commits hold openspec/specs" in lines[0]

    config(service={"repos": repos[:3]})
    short = cli("roadmap", "review", "run", "--dry-run")
    assert short.exit_code == 0, short.output
    short_blocks = [
        part for part in short.stdout.split("\n\n") if part.strip().startswith("Repository ")
    ]
    assert len(short_blocks) == 3

    config(service={"repos": []})
    empty = cli("roadmap", "review", "run", "--dry-run")
    assert empty.exit_code == 0, empty.output
    assert "no repository" in empty.stdout.lower()


def test_a_run_records_the_functional_change_of_a_checkout_without_openspec(
    cli: Callable[..., Any], checkout: Path, github_api: GitHubApiFake
) -> None:
    """When no openspec fact is ok, `functional.change` follows `lizard.complexity` (#4730)."""
    (checkout / "CHANGELOG.md").write_text(
        "# Changelog\n\n"
        "## [1.1.1](https://example.com/compare/v1.1.0...v1.1.1) (2026-10-05)\n\n"
        "### Features\n\n"
        "* **pkg:** grow the helper ([#1](https://example.com/issues/1))\n\n"
        "### Bug Fixes\n\n"
        "* fix startup check\n",
        encoding="utf-8",
    )

    result = cli("roadmap", "review", "run", "--version", VERSION, "--json")

    assert result.exit_code == 0, result.output
    written = json.loads(result.stdout)
    fact_ids = [fact["id"] for fact in written["facts"]]
    assert fact_ids == [
        "git.commits",
        "git.commit_types",
        "git.net_change",
        "git.churn",
        "git.releases",
        "git.release_tags",
        "git.hotspots",
        "lizard.complexity",
        "functional.change",
        *(fact.id for fact in load_catalog().facts),
    ]
    [change] = [fact for fact in written["facts"] if fact["id"] == "functional.change"]
    assert (change["section"], change["source"], change["status"], change["n"]) == (
        "changes",
        "changelog",
        "ok",
        2,
    )
    assert change["value"] == ["pkg: grow the helper (#1)", "fix startup check"]


def test_a_run_prints_the_window_and_one_line_for_each_fact(
    cli: Callable[..., Any], checkout: Path, tmp_path: Path, github_api: GitHubApiFake
) -> None:
    result = cli("roadmap", "review", "run", "--version", VERSION, "--out", str(tmp_path / "out"))

    assert result.exit_code == 0, result.output
    assert "Window v1.0.0..v1.1.1 (version)" in result.stdout
    assert "from 2026-09-25T10:00:00+00:00 (out) to 2026-10-05T06:30:00+00:00 (in)" in result.stdout
    assert "Previous window: none." in result.stdout
    assert "  git.commits: 4 commits" in result.stdout
    assert (tmp_path / "out" / "data.json").is_file()


def test_a_repository_that_is_not_the_origin_is_refused(
    cli: Callable[..., Any], checkout: Path, tmp_path: Path
) -> None:
    result = cli(
        "roadmap",
        "review",
        "run",
        "--version",
        VERSION,
        "--repo",
        "example/other",
        "--out",
        str(tmp_path / "out"),
    )

    assert result.exit_code == 1
    assert "The origin of the checkout is example/project" in result.output
    assert not (tmp_path / "out").exists()


@pytest.mark.usefixtures("refuse_requests")
def test_a_dry_run_of_a_window_lists_both_spend_facts_with_no_spend_disagreement(
    cli: Callable[..., Any], process_fake: ProcessFake
) -> None:
    """Both spend facts remain separate in `--dry-run` output (#6660)."""
    result = cli(
        "roadmap",
        "review",
        "run",
        "--since",
        "2026-11-16T12:00Z",
        "--until",
        "2026-11-17T12:00Z",
        "--repo",
        "example/project",
        "--dry-run",
    )

    assert result.exit_code == 0, result.output
    assert process_fake.calls == []
    assert "prometheus prometheus.cli_spend: " in result.stdout
    assert "prometheus prometheus.gateway_spend: " in result.stdout
    assert "spend" not in {pair.id for pair in load_catalog().disagreements}
