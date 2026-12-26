"""Tests for deriving Copier template answers of an existing repository (#7406), and for the
reason and the log of a failed render (#8949)."""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from devops_cli.config.constants import CONST_MAX_ERROR_DETAIL_LENGTH
from devops_cli.config.settings import load_settings
from devops_cli.github.onboard import baseline
from devops_cli.github.onboard.baseline import (
    BaselineUnreadableError,
    derive_answers,
    render_answers,
)
from devops_cli.github.onboard.model import OnboardOptions, RowState
from devops_cli.github.onboard.run import onboard_repository
from devops_cli.github.repo_ref import RepoRef
from devops_cli.github.session import get_github_session
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.github_repository import REPO, OnboardHarness

# The template of a failed render, as the reason text names it.
TEMPLATE = "example/template"
# The text of a plumbum `ProcessExecutionError` that copier let escape, as the issue reports it
# (#8949): copier refreshes its `--mirror` clone with `git remote update --prune`, whose last
# stderr line is a fetched ref.
PLUMBUM_FAILURE = (
    "Traceback (most recent call last):\n"
    '  File "/app/.venv/lib/python3.13/site-packages/copier/_cli.py", line 84, in _handle\n'
    "    raise\n"
    "plumbum.commands.processes.ProcessExecutionError: Unexpected exit code: 128\n"
    "Command line: | git remote update --prune\n"
    "Stderr: | error: cannot lock ref 'refs/remotes/origin/pr/180': is at 0a1b2c\n"
    "              | * [new ref]         refs/pull/180/merge -> refs/pull/180/merge\n"
)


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
    row9 = next(row for row in report.rows if row.number == 9)
    assert row9.state is RowState.NOT_READABLE
    assert "--release-type" in str(row9.reason)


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


# ── The reason and the log of a failed render (#8949) ─────────────────────────────────────


def _answer_render(monkeypatch: pytest.MonkeyPatch, output: str, *, returncode: int = 128) -> None:
    """Answer the `copier copy` child of `_render` with `output` on stderr."""
    monkeypatch.setattr(
        baseline,
        "run_subprocess",
        lambda *args, **kwargs: subprocess.CompletedProcess([], returncode, "", output),
    )


def test_renders_of_one_process_do_not_run_at_the_same_time(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Copier refreshes one shared mirror with no lock, so two renders at once lose a ref (#10890)."""
    running: list[int] = []
    most: list[int] = []

    def fake(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        running.append(1)
        most.append(len(running))
        threading.Event().wait(0.05)
        running.pop()
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(baseline, "run_subprocess", fake)
    renders = [
        threading.Thread(
            target=baseline._render, args=("copier", TEMPLATE, "v0.7.0", {}, tmp_path / name)
        )
        for name in ("one", "two")
    ]
    for render in renders:
        render.start()
    for render in renders:
        render.join()

    assert most == [1, 1]


def test_render_reports_the_error_line_and_the_failed_command(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """copier does not catch a failed git call, so the last line of its plumbum text is a fetched
    ref: the reason names the `error:` line and the `Command line:` instead (#8949)."""
    _answer_render(monkeypatch, PLUMBUM_FAILURE)

    with pytest.raises(BaselineUnreadableError) as raised:
        baseline._render("copier", TEMPLATE, "v0.7.0", {}, tmp_path / "render")

    message = raised.value.message
    assert "error: cannot lock ref 'refs/remotes/origin/pr/180'" in message
    assert "Command line: git remote update --prune" in message
    assert "| " not in message
    assert "[new ref]" not in message
    assert raised.value.output == PLUMBUM_FAILURE.strip()


def test_render_cuts_the_detail_at_the_bound_and_keeps_the_error_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The error line comes before the cut, so a long command line does not push it out, and the
    constant bounds the detail only, not the fixed prefix of the message (#8949)."""
    error = "error: no space left on device"
    command = "Command line: | git remote update --prune " + "x" * CONST_MAX_ERROR_DETAIL_LENGTH
    _answer_render(monkeypatch, f"Unexpected exit code: 128\n{command}\nStderr: | {error}\n")

    with pytest.raises(BaselineUnreadableError) as raised:
        baseline._render("copier", TEMPLATE, "v0.7.0", {}, tmp_path / "render")

    detail = raised.value.message.split("(exit 128): ", 1)[1]
    assert len(detail) == CONST_MAX_ERROR_DETAIL_LENGTH
    assert detail.startswith(error)
    assert "Command line: git remote update --prune" in detail
    assert command.removeprefix("Command line: | ") not in detail


def test_render_keeps_the_last_line_when_no_line_names_the_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A program that writes no `error:`, `fatal:` or `Command line:` line keeps the rule of the
    last line (#8949)."""
    _answer_render(monkeypatch, "Unexpected exit code: 1\nthe template is not found\n")

    with pytest.raises(BaselineUnreadableError) as raised:
        baseline._render("copier", TEMPLATE, "v0.7.0", {}, tmp_path / "render")

    assert raised.value.message.endswith("the template is not found")


def test_render_keeps_a_pipe_inside_the_text_of_an_error_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Only the marker of plumbum at the start of a line goes: a `| ` inside the text of an
    `error:` line, or inside the last line, stays (#8949)."""
    _answer_render(monkeypatch, "error: pathspec 'a | b' did not match\n")
    with pytest.raises(BaselineUnreadableError) as raised:
        baseline._render("copier", TEMPLATE, "v0.7.0", {}, tmp_path / "render")
    assert raised.value.message.endswith("error: pathspec 'a | b' did not match")

    _answer_render(monkeypatch, "Unexpected exit code: 1\nthe a | b template is not found\n")
    with pytest.raises(BaselineUnreadableError) as raised:
        baseline._render("copier", TEMPLATE, "v0.7.0", {}, tmp_path / "render")
    assert raised.value.message.endswith("the a | b template is not found")


def _copier_answer(output: str, *, returncode: int = 128) -> ProcessAnswer:
    """The answer of the `copier copy` child: `output` on stderr and `returncode`."""
    return ProcessAnswer(
        side_effect=lambda call: subprocess.CompletedProcess(
            list(call.argv), returncode, "", output
        )
    )


def _is_copier_copy(call: ProcessCall) -> bool:
    return Path(call.argv[0]).name == "copier" and call.argv[1:2] == ("copy",)


def test_onboard_logs_the_full_copier_output_once(
    onboard_github: OnboardHarness, caplog: pytest.LogCaptureFixture
) -> None:
    """The onboarding issue keeps the cut detail, and the layer that handles the error logs the
    full masked output once at WARNING, so the Service log keeps the cause (#8949)."""
    secret = "ghp_" + "a" * 36
    output = PLUMBUM_FAILURE.replace("0a1b2c", secret)
    onboard_github.processes.answer(_is_copier_copy, _copier_answer(output))
    caplog.set_level(logging.WARNING, logger="devops_cli.github.onboard.run")

    report = onboard_repository(
        OnboardOptions(repo=RepoRef(REPO), confirm=False, workdir=onboard_github.workdir),
        session=get_github_session(),
        settings=load_settings(),
    )

    warnings = [
        record
        for record in caplog.records
        if record.name == "devops_cli.github.onboard.run" and record.levelno == logging.WARNING
    ]
    row9 = next(row for row in report.rows if row.number == 9)
    assert len(warnings) == 1
    assert "[new ref]" in warnings[0].getMessage()
    assert secret not in warnings[0].getMessage()
    assert "[new ref]" not in str(row9.reason)
    assert "error: cannot lock ref" in str(row9.reason)


def test_onboard_logs_no_warning_when_copier_is_not_on_path(
    onboard_github: OnboardHarness,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A render that fails before it writes output gives no WARNING: the agent step that installs
    `copier` is the record of that failure (#8949)."""
    real_which = shutil.which
    monkeypatch.setattr(
        shutil,
        "which",
        lambda name, *args, **kwargs: (
            None if name == "copier" else real_which(name, *args, **kwargs)
        ),
    )
    caplog.set_level(logging.WARNING, logger="devops_cli.github.onboard.run")

    report = onboard_repository(
        OnboardOptions(repo=RepoRef(REPO), confirm=False, workdir=onboard_github.workdir),
        session=get_github_session(),
        settings=load_settings(),
    )

    row9 = next(row for row in report.rows if row.number == 9)
    records = [
        record for record in caplog.records if record.name == "devops_cli.github.onboard.run"
    ]
    assert records == []
    assert row9.state is RowState.NOT_READABLE
    assert row9.agent_steps
