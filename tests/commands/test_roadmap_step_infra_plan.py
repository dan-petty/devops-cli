"""CLI tests for `devops roadmap step infra-plan` (#9286).

The runner Job runs the step on the three phases of the template. `prepare` clones the infra
repository with the App key, `agent` plans on that clone with the SSH key and no GitHub request, and
`publish` posts the marked comment. On one `--work` folder, the three phases give the result of one
run with no `--phase`. The repo is the homelab-shaped fixture, and `ansible-runner` writes the
events of a recorded run.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from devops_cli.models.infra import InfraPlan, PlanStatus, ReadCommit
from devops_cli.roadmap.steps import infra_plan
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.infra import (
    ORIGIN_COMMIT,
    answer_default_branch,
    answer_keyscan,
    answer_runner,
    git_command,
    git_words,
    in_export,
    recorded_read,
)
from tests.support.roadmap_job_result import stderr_result_fields

REPO = "example-org/infra"
PLAYBOOK = "ansible/playbooks/03_k3s.yaml"
PULL = 1
_STEP = ("roadmap", "step", "infra-plan", "--repo", REPO, "--pull", str(PULL), "--head", "main")


class Lab:
    """The command, the answers of the tools, and a way to write the entry with a key folder."""

    def __init__(self, cli: Callable[..., Any], config: Callable[..., Path], infra_repo: Path):
        self.cli = cli
        self.config = config
        self.infra_repo = infra_repo

    def entry(self, key_dir: Path) -> None:
        """Write the entry of the repo at the agent access level plan, with `key_dir`."""
        self.config(
            infra={
                "repos": [
                    {"repo": REPO, "path": str(self.infra_repo), "agent_access": "plan"},
                ]
            },
            ssh={"key_dir": str(key_dir)},
            roadmap={"implement": {"in_runner": True}},
        )

    def __call__(self, *args: str) -> Any:
        return self.cli(*args)


@pytest.fixture
def lab(
    cli: Callable[..., Any],
    infra_repo: Path,
    ansible_installed: Path,
    ssh_key_dir: Path,
    process_fake: ProcessFake,
    config: Callable[..., Path],
    tmp_path: Path,
) -> Lab:
    """The repo at the head of origin/main, a clone of it, the key of `devops ssh`, the reads of
    its inventory, and an entry at the agent access level plan."""
    clone = tmp_path / "run" / "work" / "infra"

    def answer_clone(call: ProcessCall) -> ProcessAnswer:
        shutil.copytree(infra_repo, Path(call.argv[-1]))
        return ProcessAnswer()

    process_fake.answer(["git", "clone"], answer_clone)
    for checkout in (infra_repo, clone):
        answer_default_branch(process_fake, checkout, tree=infra_repo)
        process_fake.answer(git_command(checkout, "check-ref-format"), ProcessAnswer())
        process_fake.answer(
            git_command(checkout, "rev-parse", "--verify"),
            ProcessAnswer(stdout=f"{ORIGIN_COMMIT}\n"),
        )
    raw_inventory = recorded_read("inventory", infra_repo)
    listing = json.dumps(raw_inventory)
    process_fake.answer(
        [str(ansible_installed / "ansible-inventory")], in_export(listing, infra_repo)
    )
    process_fake.answer(
        [str(ansible_installed / "ansible-config")],
        in_export(json.dumps(recorded_read("config", infra_repo)), infra_repo),
    )
    default_hosts = sorted(raw_inventory["_meta"]["hostvars"])
    process_fake.answer(
        [str(ansible_installed / "ansible-playbook")],
        ProcessAnswer(
            stdout=f"  play #1:\n    hosts ({len(default_hosts)}):\n"
            + "".join(f"      {host}\n" for host in default_hosts)
        ),
    )
    process_fake.answer([str(ansible_installed / "ansible-galaxy")], ProcessAnswer())
    answer_keyscan(process_fake)
    answer_runner(process_fake, ansible_installed, "agent")

    made = Lab(cli, config, infra_repo)
    made.entry(ssh_key_dir)
    return made


def _comment_routes(github_api: GitHubApiFake) -> None:
    """GitHub answers the comment listing of the pull request and its new comment."""
    github_api.route("GET", f"/repos/{REPO}/issues/{PULL}/comments", github_json([]))
    github_api.route(
        "POST",
        f"/repos/{REPO}/issues/{PULL}/comments",
        github_json({"id": 1, "body": "posted", "html_url": "https://example.com/c/1"}),
    )


def _posted(github_api: GitHubApiFake) -> list[str]:
    """The body of each comment that a request posted."""
    return [
        json.loads(request.content)["body"]
        for request in github_api.sent
        if request.method == "POST" and request.url.path.endswith("/comments")
    ]


def _programs(calls: list[ProcessCall]) -> list[str]:
    return [Path(call.argv[0]).name for call in calls]


def test_the_three_phases_on_one_run_folder_give_the_comment_of_one_run(
    lab: Lab,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """`prepare`, `agent` and `publish` post the marked comment of one run with no `--phase`, and
    each phase sends only the requests that it needs. `prepare` starts only git: it holds the App
    key and runs no code of the clone. `agent` sends no GitHub request and reads the commit that
    `prepare` resolved, so it makes no fetch. `publish` runs no tool and no playbook (#9286)."""
    _comment_routes(github_api)
    run = tmp_path / "run"
    work = str(run)

    one_run = lab(*_STEP)
    bodies_before = len(_posted(github_api))
    start = len(process_fake.calls)
    prepared = lab(*_STEP, "--phase", "prepare", "--work", work)
    prepare_calls = process_fake.calls[start:]
    requests_before_agent = list(github_api.requested)
    start = len(process_fake.calls)
    collected = lab(*_STEP, "--phase", "agent", "--work", work)
    agent_calls = process_fake.calls[start:]
    requests_after_agent = list(github_api.requested)
    start = len(process_fake.calls)
    published = lab(*_STEP, "--phase", "publish", "--work", work)
    publish_calls = process_fake.calls[start:]

    assert [one_run.exit_code, prepared.exit_code, collected.exit_code, published.exit_code] == [
        0,
        0,
        0,
        0,
    ], (one_run.output, prepared.output, collected.output, published.output)
    assert (
        [one_run.exit_code, prepared.exit_code, collected.exit_code, published.exit_code],
        [prepared.stdout, collected.stdout, published.stdout],
        _programs(prepare_calls),
        [git_words(call)[:1] for call in agent_calls if call.argv[:2] == ("git", "-C")],
        requests_after_agent == requests_before_agent,
        publish_calls,
    ) == (
        [0, 0, 0, 0],
        ["", "", ""],
        ["git", "git", "git", "git"],
        [("archive",)],
        True,
        [],
    )
    assert _posted(github_api)[bodies_before] == _posted(github_api)[0]
    assert "infra-plan" in _posted(github_api)[0]
    assert (run / "work" / "infra-state.json").is_file()
    assert (run / "out" / "infra-plan.json").is_file()
    state = json.loads((run / "work" / "infra-state.json").read_text(encoding="utf-8"))
    assert (state["repo"], state["ref"], state["commit"]) == (REPO, "origin/main", ORIGIN_COMMIT)


def test_a_phase_needs_a_run_folder(lab: Lab, process_fake: ProcessFake) -> None:
    """`--phase` with no `--work` exits 1 and starts no process (#9286)."""
    result = lab(*_STEP, "--phase", "prepare")

    assert (result.exit_code, "--work" in result.output, process_fake.calls) == (1, True, [])


def test_the_agent_phase_names_the_key_folder_when_it_holds_no_key(
    lab: Lab, process_fake: ProcessFake, tmp_path: Path
) -> None:
    """With no key in `ssh.key_dir` and no `ANSIBLE_SSH_PRIVATE_KEY_FILE`, the agent phase exits 1
    and names the folder and Secret `infra-ssh-key` (#9286)."""
    empty = tmp_path / "empty-keys"
    empty.mkdir()
    lab.entry(empty)
    work = str(tmp_path / "run")
    prepared = lab(*_STEP, "--phase", "prepare", "--work", work)

    result = lab(*_STEP, "--phase", "agent", "--work", work)

    assert (prepared.exit_code, result.exit_code, "infra-ssh-key" in result.output) == (0, 1, True)
    assert str(empty) in result.output
    assert _programs([call for call in process_fake.calls if call.argv[:2] != ("git", "-C")]) == [
        "git"
    ]


def test_the_one_run_form_plans_the_commit_of_a_head_sha(
    lab: Lab, github_api: GitHubApiFake, process_fake: ProcessFake
) -> None:
    """The webhook gives a commit SHA, and the one run with no `--phase` plans that commit
    (#9286)."""
    _comment_routes(github_api)
    process_fake.answer(
        git_command(
            lab.infra_repo,
            "rev-parse",
            "--verify",
            "--end-of-options",
            f"{ORIGIN_COMMIT}^{{commit}}",
        ),
        ProcessAnswer(stdout=f"{ORIGIN_COMMIT}\n"),
    )

    result = lab(
        "roadmap",
        "step",
        "infra-plan",
        "--repo",
        REPO,
        "--pull",
        str(PULL),
        "--head",
        ORIGIN_COMMIT,
    )

    assert result.exit_code == 0, result.output
    [body] = _posted(github_api)
    assert ORIGIN_COMMIT in body


def test_the_agent_phase_refuses_a_github_token(
    lab: Lab,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """The agent phase runs code of the clone, so it refuses to start with a GitHub token in its
    environment and runs no playbook (#9286)."""
    monkeypatch.setenv("GH_TOKEN", "x")

    result = lab(*_STEP, "--phase", "agent", "--work", str(tmp_path / "run"))

    assert (result.exit_code, "GH_TOKEN" in result.output) == (1, True)
    assert [call for call in process_fake.calls if call.argv[0] != "git"] == []


def test_publish_refuses_an_output_of_another_repository(
    lab: Lab, github_api: GitHubApiFake, process_fake: ProcessFake, tmp_path: Path
) -> None:
    """`publish` reads the output of the agent phase as data, and it refuses an output that names
    another repository (#9286)."""
    _comment_routes(github_api)
    work = str(tmp_path / "run")
    lab(*_STEP, "--phase", "prepare", "--work", work)
    lab(*_STEP, "--phase", "agent", "--work", work)
    output = tmp_path / "run" / "out" / "infra-plan.json"
    payload = json.loads(output.read_text(encoding="utf-8"))
    payload["repo"] = "example/other"
    output.write_text(json.dumps(payload), encoding="utf-8")

    result = lab(*_STEP, "--phase", "publish", "--work", work)

    assert (result.exit_code, "another repository" in result.output) == (1, True)
    assert _posted(github_api) == []


def test_publish_refuses_an_output_that_it_cannot_read(
    lab: Lab, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """`publish` reads the output with a size limit, and it stops with exit 1 and names the file
    when the read fails (#9286)."""
    _comment_routes(github_api)
    work = str(tmp_path / "run")
    lab(*_STEP, "--phase", "prepare", "--work", work)
    lab(*_STEP, "--phase", "agent", "--work", work)
    output = tmp_path / "run" / "out" / "infra-plan.json"
    output.chmod(0o000)

    result = lab(*_STEP, "--phase", "publish", "--work", work)

    assert (result.exit_code, "infra-plan.json" in result.output) == (1, True)
    assert _posted(github_api) == []


@pytest.mark.parametrize("phase", ["prepare", "agent", "publish"])
def test_a_phase_with_dry_run_sends_no_request_and_lists_its_requests(
    lab: Lab, github_api: GitHubApiFake, process_fake: ProcessFake, tmp_path: Path, phase: str
) -> None:
    """`--dry-run` with `--phase` lists the requests of the phase and starts no process, no clone,
    no fetch and no GitHub request, as the one-run form does (#9286)."""
    result = lab(*_STEP, "--phase", phase, "--work", str(tmp_path / "run"), "--dry-run")

    assert (result.exit_code, process_fake.calls, list(github_api.requested)) == (0, [], []), (
        result.output
    )
    assert "Dry run: no request was made" in result.output
    assert not (tmp_path / "run").exists()


@pytest.mark.parametrize("phase", ["prepare", "agent", "publish"])
def test_a_phase_below_the_access_level_does_nothing_and_exits_0(
    lab: Lab,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    config: Callable[..., Path],
    tmp_path: Path,
    phase: str,
) -> None:
    """With `agent_access: none`, every phase exits 0 with no clone, no process and no comment, as
    the one-run form does, so the Job of a refused repository does not fail (#9286)."""
    config(infra={"repos": [{"repo": REPO, "path": str(lab.infra_repo), "agent_access": "none"}]})

    result = lab(*_STEP, "--phase", phase, "--work", str(tmp_path / "run"))

    assert (result.exit_code, process_fake.calls, list(github_api.requested)) == (0, [], []), (
        result.output
    )
    assert "Agent access" in result.output or "agent access" in result.output
    assert not (tmp_path / "run").exists()


def _line(result: str, success: str, failure: str) -> dict[str, str]:
    """The fields of the result line of a publish of the pull request, by name."""
    return {
        "job": "infra_plan",
        "repo": REPO,
        "item": f"#{PULL}",
        "result": result,
        "success": success,
        "class": failure,
        "playbook": "site.yaml",
    }


def test_each_publish_writes_one_result_line_and_no_other_phase_writes_one(
    lab: Lab, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """The publish phase writes one result line on stderr, and `prepare` and `agent` write none:
    they post no comment (#10277)."""
    _comment_routes(github_api)
    work = str(tmp_path / "run")

    prepared = lab(*_STEP, "--phase", "prepare", "--work", work)
    collected = lab(*_STEP, "--phase", "agent", "--work", work)
    published = lab(*_STEP, "--phase", "publish", "--work", work)

    [line] = stderr_result_fields(published.stderr)
    assert (
        stderr_result_fields(prepared.stderr),
        stderr_result_fields(collected.stderr),
        {name: line[name] for name in _line("planned", "true", "none")},
    ) == ([], [], _line("planned", "true", "none"))


def _failed_plan() -> tuple[InfraPlan, ReadCommit]:
    """A plan with the status `failed` and the commit that its plan read."""
    plan = InfraPlan(
        repo=REPO,
        ref="origin/main",
        commit=ORIGIN_COMMIT,
        playbook="site.yaml",
        limit=None,
        host_pattern="all",
        tags=None,
        inventory_hash="abcdef123456",
        status=PlanStatus.FAILED,
        error="node-1.example.com failed",
        hosts=(),
        id="plan123",
        created=datetime.now(UTC),
        runner_ident="ident123",
        folder="/var/run/devops-cli/plan",
    )
    read = ReadCommit(
        ref="origin/main",
        commit=ORIGIN_COMMIT,
        checkout_branch=None,
        checkout_commit=ORIGIN_COMMIT,
    )
    return plan, read


def test_a_publish_of_a_failed_plan_exits_0_and_names_the_plan_class(
    lab: Lab, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A plan with the status `failed` exits 0 after it posts the comment, and the result line
    keeps the plan outcome with the class `infra_plan` (#10489)."""
    _comment_routes(github_api)
    work = str(tmp_path / "run")
    lab(*_STEP, "--phase", "prepare", "--work", work)
    lab(*_STEP, "--phase", "agent", "--work", work)
    output = tmp_path / "run" / "out" / "infra-plan.json"
    payload = json.loads(output.read_text(encoding="utf-8"))
    payload["plan"]["status"] = "failed"
    output.write_text(json.dumps(payload), encoding="utf-8")

    result = lab(*_STEP, "--phase", "publish", "--work", work)

    [line] = stderr_result_fields(result.stderr)
    assert result.exit_code == 0, result.output
    assert len(_posted(github_api)) == 1
    assert {name: line[name] for name in _line("failed", "false", "infra_plan")} == _line(
        "failed", "false", "infra_plan"
    )


def test_the_one_run_form_of_a_failed_plan_exits_0_and_names_the_plan_class(
    lab: Lab, github_api: GitHubApiFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The one-run form posts the same comment, so it exits 0 for a plan with status `failed`
    and writes `class=infra_plan` (#10489)."""
    _comment_routes(github_api)
    plan, read = _failed_plan()
    monkeypatch.setattr(infra_plan, "run_plan", lambda *_, **__: (plan, read))

    result = lab(*_STEP)

    [line] = stderr_result_fields(result.stderr)
    assert result.exit_code == 0, result.output
    assert len(_posted(github_api)) == 1
    assert {name: line[name] for name in _line("failed", "false", "infra_plan")} == _line(
        "failed", "false", "infra_plan"
    )


def test_a_publish_that_cannot_post_with_no_typed_error_names_infra_plan_publish(
    lab: Lab,
    github_api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A publish phase that cannot post the comment with no typed error exits non-zero and
    writes `class=infra_plan_publish` (#10489)."""
    _comment_routes(github_api)
    work = str(tmp_path / "run")
    lab(*_STEP, "--phase", "prepare", "--work", work)
    lab(*_STEP, "--phase", "agent", "--work", work)

    def fail(*_: Any, **__: Any) -> Any:
        raise RuntimeError("cannot post the comment")

    monkeypatch.setattr(infra_plan, "publish_infra_plan", fail)

    result = lab(*_STEP, "--phase", "publish", "--work", work)

    [line] = stderr_result_fields(result.stderr)
    assert result.exit_code != 0, result.output
    assert (line["result"], line["success"], line["class"], line["infra"]) == (
        "failed",
        "false",
        "infra_plan_publish",
        "false",
    )


def test_a_publish_that_an_error_stops_names_the_class_of_the_error(
    lab: Lab, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A typed error keeps its own class on the result line (#10277)."""
    _comment_routes(github_api)
    work = str(tmp_path / "run")
    lab(*_STEP, "--phase", "prepare", "--work", work)
    lab(*_STEP, "--phase", "agent", "--work", work)
    output = tmp_path / "run" / "out" / "infra-plan.json"
    payload = json.loads(output.read_text(encoding="utf-8"))
    payload["repo"] = "example/other"
    output.write_text(json.dumps(payload), encoding="utf-8")

    result = lab(*_STEP, "--phase", "publish", "--work", work)

    [line] = stderr_result_fields(result.stderr)
    assert (result.exit_code, line["result"], line["success"], line["class"]) == (
        1,
        "failed",
        "false",
        "ci_infra",
    )
