"""Tests for deriving Copier template answers of an existing repository (#7406)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devops_cli.config.settings import load_settings
from devops_cli.github.onboard.baseline import (
    BaselineUnreadableError,
    derive_answers,
    render_answers,
)
from devops_cli.github.onboard.model import OnboardOptions, RowState
from devops_cli.github.onboard.run import onboard_repository
from devops_cli.github.repo_ref import RepoRef
from devops_cli.github.session import get_github_session
from tests.support.github_repository import REPO, OnboardHarness


def _options(*, scopes: tuple[str, ...] = (), release_type: str | None = None) -> OnboardOptions:
    return OnboardOptions(
        repo=RepoRef(REPO),
        confirm=False,
        workdir=Path("."),
        scopes=scopes,
        release_type=release_type,
    )


def _commit_files(harness: OnboardHarness, files: dict[str, str]) -> None:
    state = harness.state
    sha = f"seed{len(state.commits)}"
    state.commits[sha] = {**state.commits[state.refs["main"]], **files}
    state.refs["main"] = sha


def test_derive_answers_reads_release_type_from_config() -> None:
    config = json.dumps({"release-type": "python"})
    assert derive_answers(config, []) == {"release_type": "python"}


def test_derive_answers_reads_sorted_scopes_from_labels() -> None:
    assert derive_answers(None, ["type/bug", "scope/roadmap", "scope/cli", "scope/cli"]) == {
        "scopes": "cli,roadmap"
    }


def test_derive_answers_returns_empty_for_new_repository() -> None:
    assert (derive_answers(None, []), derive_answers("{}", [])) == ({}, {})


@pytest.mark.parametrize("bad_config", ["{", "[]"])
def test_derive_answers_rejects_unreadable_config(bad_config: str) -> None:
    with pytest.raises(BaselineUnreadableError) as raised:
        derive_answers(bad_config, [])

    assert raised.value.error_code == "ONBOARD_BASELINE_UNREADABLE"
    assert "--release-type" in raised.value.message


def test_render_answers_prefers_flags_over_derived_and_keeps_unflagged_derived() -> None:
    overridden = render_answers(
        None,
        _options(release_type="node", scopes=("worker",)),
        plan_limited=False,
        derived={"release_type": "python", "scopes": "cli,roadmap"},
    )
    kept = render_answers(
        None,
        _options(),
        plan_limited=False,
        derived={"release_type": "python", "scopes": "cli,roadmap"},
    )
    assert overridden == {"scopes": "worker", "release_flow": True, "release_type": "node"}
    assert kept == {"scopes": "cli,roadmap", "release_flow": True, "release_type": "python"}


def test_onboard_derives_answers_from_existing_repo_and_flags_override(
    onboard_github: OnboardHarness,
) -> None:
    _commit_files(onboard_github, {"release-please-config.json": '{"release-type": "python"}\n'})
    onboard_github.state.labels = [
        {"name": "scope/roadmap", "color": "DCDCD6", "description": "roadmap"},
        {"name": "scope/cli", "color": "DCDCD6", "description": "cli"},
    ]
    options = OnboardOptions(repo=RepoRef(REPO), confirm=False, workdir=onboard_github.workdir)

    report = onboard_repository(options, session=get_github_session(), settings=load_settings())

    assert report.template_ref is not None
    assert onboard_github.calls("scopes=cli,roadmap")
    assert onboard_github.calls("release_type=python")

    onboard_github.processes.calls.clear()
    override = OnboardOptions(
        repo=RepoRef(REPO),
        confirm=False,
        workdir=onboard_github.workdir,
        scopes=("api",),
        release_type="node",
    )
    onboard_repository(override, session=get_github_session(), settings=load_settings())
    assert onboard_github.calls("scopes=api")
    assert onboard_github.calls("release_type=node")


def test_onboard_keeps_defaults_on_empty_repo_and_stops_on_invalid_release_config(
    onboard_github: OnboardHarness,
) -> None:
    options = OnboardOptions(repo=RepoRef(REPO), confirm=False, workdir=onboard_github.workdir)
    onboard_repository(options, session=get_github_session(), settings=load_settings())
    assert onboard_github.calls("scopes=")
    assert not onboard_github.calls("release_type=")

    _commit_files(onboard_github, {"release-please-config.json": "{"})
    report = onboard_repository(options, session=get_github_session(), settings=load_settings())
    row2 = next(row for row in report.rows if row.number == 2)
    assert row2.state is RowState.NOT_READABLE
    assert "--release-type" in str(row2.reason)


def test_onboard_reads_scopes_from_labels_file_excluding_template_scopes_and_prints_sources(
    onboard_github: OnboardHarness,
) -> None:
    """`onboard` reads `scope/*` from `.github/labels.yml` without template scopes and prints each
    answer with its source in the plan report (#7309)."""
    from devops_cli.github.onboard.run import render_report

    labels_yml = (
        '- name: "scope/ci"\n'
        '- name: "scope/deps"\n'
        '- name: "scope/docs"\n'
        '- name: "scope/infra"\n'
        '- name: "scope/k8s"\n'
        '- name: "type/bug"\n'
    )
    _commit_files(
        onboard_github,
        {
            ".github/labels.yml": labels_yml,
            "release-please-config.json": '{"release-type": "python"}\n',
        },
    )
    options = OnboardOptions(repo=RepoRef(REPO), confirm=False, workdir=onboard_github.workdir)

    report = onboard_repository(options, session=get_github_session(), settings=load_settings())
    text = render_report(report)

    assert onboard_github.calls("scopes=infra,k8s")
    assert "scopes: infra,k8s (source: repository)" in text
    assert "release_type: python (source: repository)" in text
    assert "release_flow: true (source: default)" in text

    override = OnboardOptions(
        repo=RepoRef(REPO),
        confirm=False,
        workdir=onboard_github.workdir,
        scopes=("api",),
        release_type="simple",
        release_flow=False,
    )
    override_text = render_report(
        onboard_repository(override, session=get_github_session(), settings=load_settings())
    )
    assert "scopes: api (source: option)" in override_text
    assert "release_flow: false (source: option)" in override_text


def test_labels_from_yaml_handles_absent_invalid_and_non_list_inputs() -> None:
    """`labels_from_yaml` returns `()` on None, invalid YAML, or non-list mappings (#7309)."""
    from devops_cli.github.onboard.baseline import labels_from_yaml

    assert labels_from_yaml(None) == ()
    assert labels_from_yaml("{") == ()
    assert labels_from_yaml("foo: bar") == ()
