"""CLI tests for `devops roadmap step docs-audit` (#5155)."""

from __future__ import annotations

import ctypes
import hashlib
import json
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest

from devops_cli.config.constants import CONST_ROADMAP_FINDING_ISSUE_MARKER
from devops_cli.github import rate_limiter
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.roadmap_job_result import stderr_result_fields

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]


def test_roadmap_step_help_lists_docs_audit(cli: Cli) -> None:
    """Verify `devops roadmap step --help` lists `docs-audit` (#5155)."""
    result = cli("roadmap", "step", "--help")

    assert result.exit_code == 0
    assert "docs-audit" in result.output


def test_docs_audit_cli_dry_run_sends_no_requests_and_starts_no_tools(
    cli: Cli,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Verify `--dry-run` prints planned requests and sends 0 network/process calls (#5155)."""
    result = cli("roadmap", "step", "docs-audit", "--repo", "example/project", "--dry-run")

    assert result.exit_code == 0
    assert github_api.requested == []
    assert process_fake.calls == []
    assert "example/project" in result.output


def test_docs_audit_cli_refuses_dry_run_and_confirm(cli: Cli) -> None:
    """Verify `--dry-run` with `--confirm` exits 1 without sending requests (#5155)."""
    result = cli(
        "roadmap", "step", "docs-audit", "--repo", "example/project", "--dry-run", "--confirm"
    )

    assert result.exit_code == 1


def test_docs_audit_cli_refuses_invalid_repo(cli: Cli) -> None:
    """Verify invalid `--repo` without owner/name exits 1 (#5155)."""
    result = cli("roadmap", "step", "docs-audit", "--repo", "invalid-repo")

    assert result.exit_code == 1
    assert "owner/name" in result.output


def test_docs_audit_cli_runs_on_clone_and_writes_json_line(
    cli: Cli,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Verify live CLI invocation clones via process runner and prints one JSON line (#5155)."""
    rate_limiter.get_github_rate_limiter().update_quota(
        "search", remaining=30, limit=30, reset_epoch=time.time() + 600.0
    )
    query = f'"{CONST_ROADMAP_FINDING_ISSUE_MARKER}" in:body is:issue repo:example/project'
    github_api.route(
        "GET",
        f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}",
        github_json({"total_count": 0, "incomplete_results": False, "items": []}),
    )

    def _clone_side_effect(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        if call.argv[1] == "clone":
            dest = Path(call.argv[-1])
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "README.md").write_text("# Project\n", encoding="utf-8")
        return subprocess.CompletedProcess(call.argv, 0, stdout="", stderr="")

    process_fake.answer("git", ProcessAnswer(side_effect=_clone_side_effect))
    process_fake.answer(
        lambda call: Path(call.argv[0]).name == "rumdl",
        ProcessAnswer(
            returncode=1,
            stdout=json.dumps(
                [
                    {
                        "file": "README.md",
                        "line": 2,
                        "column": 1,
                        "rule": "MD057",
                        "message": "Broken relative link",
                        "severity": "error",
                    }
                ]
            ),
        ),
    )

    result = cli("roadmap", "step", "docs-audit", "--repo", "example/project")

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["repo"] == "example/project"
    assert isinstance(payload["groups"], list)
    assert [g["check"] for g in payload["groups"]] == ["links"]
    assert [
        {
            name: line[name]
            for name in ("job", "repo", "result", "groups", "filed", "edited", "closed")
        }
        for line in stderr_result_fields(result.stderr)
    ] == [
        {
            "job": "docs_audit",
            "repo": "example/project",
            "result": "planned",
            "groups": "1",
            "filed": "0",
            "edited": "0",
            "closed": "0",
        }
    ]


def test_docs_audit_cli_exits_1_on_clone_failure(cli: Cli, process_fake: ProcessFake) -> None:
    """Verify CLI catches DevOpsCLIError (e.g. git clone failure) and exits 1 (#5155)."""
    process_fake.answer("git", ProcessAnswer(returncode=128, stderr="fatal: repository not found"))

    result = cli("roadmap", "step", "docs-audit", "--repo", "example/project")

    assert result.exit_code == 1
    assert "clone" in result.output.lower()
    assert [(line["job"], line["result"]) for line in stderr_result_fields(result.stderr)] == [
        ("docs_audit", "failed")
    ]


def _route_finding_search(github_api: GitHubApiFake) -> None:
    rate_limiter.get_github_rate_limiter().update_quota(
        "search", remaining=30, limit=30, reset_epoch=time.time() + 600.0
    )
    query = f'"{CONST_ROADMAP_FINDING_ISSUE_MARKER}" in:body is:issue repo:example/project'
    github_api.route(
        "GET",
        f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}",
        github_json({"total_count": 0, "incomplete_results": False, "items": []}),
    )


def _answer_clone_and_rumdl(process_fake: ProcessFake) -> None:
    """git clones a repository with one page, and rumdl finds one broken link and one lint
    defect on it."""

    def clone(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        if call.argv[1] == "clone":
            dest = Path(call.argv[-1])
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "README.md").write_text("# Project\n", encoding="utf-8")
        return subprocess.CompletedProcess(call.argv, 0, stdout="", stderr="")

    findings = [
        {"file": "README.md", "line": 2, "rule": "MD057", "message": "Broken relative link"},
        {"file": "README.md", "line": 3, "rule": "MD038", "message": "Spaces in code span"},
    ]
    process_fake.answer("git", ProcessAnswer(side_effect=clone))
    process_fake.answer(
        lambda call: Path(call.argv[0]).name == "rumdl",
        ProcessAnswer(returncode=1, stdout=json.dumps(findings)),
    )


# `PR_GET_DUMPABLE` and `PR_SET_DUMPABLE` of <linux/prctl.h>.
_PR_GET_DUMPABLE = 3
_PR_SET_DUMPABLE = 4


@pytest.fixture
def dumpable() -> Iterator[Callable[[], int]]:
    """The dumpable flag of this process. The agent phase clears it, so the fixture sets it back
    to 1 after the test, for the next test of the worker."""
    if sys.platform != "linux":
        pytest.skip("prctl is Linux only, as the pod of a runner Job is")
    libc = ctypes.CDLL(None, use_errno=True)
    yield lambda: int(libc.prctl(_PR_GET_DUMPABLE, 0, 0, 0, 0))
    libc.prctl(_PR_SET_DUMPABLE, 1, 0, 0, 0)


def _files(folder: Path) -> dict[str, str]:
    """The SHA-256 of each file of `folder`, by its path in the folder."""
    return {
        path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def test_docs_audit_phases_on_one_run_folder_give_the_result_of_one_run(
    cli: Cli,
    config: Callable[..., Path],
    dumpable: Callable[[], int],
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """`prepare`, `agent` and `publish` on one `--work` folder print the groups and the issue plan
    of one run with no `--phase`. `prepare`, which holds the App key, starts only the clone. The
    agent phase runs code of the clone, so it sends no GitHub request and clears its dumpable
    flag, so that a check cannot read the model key in its `/proc` environment. `publish`
    changes no file of the run folder (#9270, #2667)."""
    config(roadmap={"implement": {"in_runner": True}})
    _route_finding_search(github_api)
    _answer_clone_and_rumdl(process_fake)
    step = ("roadmap", "step", "docs-audit", "--repo", "example/project")
    run = tmp_path / "run"
    work = str(run)

    one_run = cli(*step)
    calls_before_prepare = len(process_fake.calls)
    prepared = cli(*step, "--phase", "prepare", "--work", work)
    prepare_programs = [c.argv[:2] for c in process_fake.calls[calls_before_prepare:]]
    requests_before_agent = list(github_api.requested)
    dumpable_before_agent = dumpable()
    collected = cli(*step, "--phase", "agent", "--work", work)
    dumpable_after_agent = dumpable()
    requests_after_agent = list(github_api.requested)
    files_after_agent = _files(run)
    published = cli(*step, "--phase", "publish", "--work", work)

    expected = json.loads(one_run.stdout)
    expected["requests"] = [r for r in expected["requests"] if r["method"] != "git"]
    assert (
        [one_run.exit_code, prepared.exit_code, collected.exit_code, published.exit_code],
        prepared.output,
        prepare_programs,
        collected.output,
        requests_after_agent == requests_before_agent,
        (dumpable_before_agent, dumpable_after_agent),
        _files(run) == files_after_agent,
        json.loads(published.stdout),
        [
            [line["result"] for line in stderr_result_fields(each.stderr)]
            for each in (one_run, prepared, collected, published)
        ],
    ) == (
        [0, 0, 0, 0],
        "",
        [("git", "clone")],
        "",
        True,
        (1, 0),
        True,
        expected,
        [["planned"], [], [], ["planned"]],
    )
    assert "out/groups.json" in files_after_agent
    assert [g["check"] for g in expected["groups"]] == ["links", "markdown-lint"]


def test_a_docs_audit_phase_needs_a_run_folder(cli: Cli, process_fake: ProcessFake) -> None:
    """`--phase` with no `--work` exits 1 and clones nothing (#9270)."""
    result = cli("roadmap", "step", "docs-audit", "--repo", "example/project", "--phase", "prepare")

    assert (result.exit_code, "--work" in result.output, process_fake.calls) == (1, True, [])


@pytest.mark.usefixtures("dumpable")
def test_the_docs_audit_agent_phase_refuses_a_github_token(
    cli: Cli,
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """The agent phase runs code of the clone, so it refuses to start with a GitHub token in its
    environment and runs no check (#9270)."""
    config(roadmap={"implement": {"in_runner": True}})
    monkeypatch.setenv("GH_TOKEN", "x")
    step = ("roadmap", "step", "docs-audit", "--repo", "example/project")

    result = cli(*step, "--phase", "agent", "--work", str(tmp_path / "run"))

    assert (result.exit_code, "GH_TOKEN" in result.output, process_fake.calls) == (1, True, [])
