"""CLI tests for `devops roadmap step infra-apply` (#9286).

The runner Job runs the step on the three phases of the template. `prepare` clones the infra
repository and checks that `origin` holds the commit, `agent` plans and applies on that clone with
the SSH key and no GitHub request, and `publish` posts the marked comment and writes the
`infra_apply` result line. On one `--work` folder, the three phases give the result of one run with
no `--phase`. `publish` writes the result line that `RESULT_LINE_SELECTOR` reads.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.roadmap.job_grade_report import RESULT_LINE_SELECTOR
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.infra import (
    KUBE_CONTEXT,
    ORIGIN_COMMIT,
    FakeCluster,
    FakeNode,
    answer_default_branch,
    answer_keyscan,
    answer_runs,
    git_command,
    git_words,
    in_export,
    recorded_read,
)
from tests.support.roadmap_job_result import stderr_result_fields

REPO = "example-org/infra"
PLAYBOOK = "ansible/playbooks/03_k3s.yaml"
PULL = 1
_STEP = (
    "roadmap",
    "step",
    "infra-apply",
    "--repo",
    REPO,
    "--pull",
    str(PULL),
    "--commit",
    ORIGIN_COMMIT,
)


class Lab:
    """The command, the entry, the cluster and the steps of one test."""

    def __init__(
        self,
        cli: Callable[..., Any],
        config: Callable[..., Path],
        infra_repo: Path,
        cluster: FakeCluster,
        steps: list[str],
    ) -> None:
        self.cli = cli
        self.config = config
        self.infra_repo = infra_repo
        self.cluster = cluster
        self.steps = steps

    def entry(self, key_dir: Path) -> None:
        """Write the entry of the repo at the agent access level full, with `key_dir`."""
        self.config(
            infra={
                "repos": [
                    {
                        "repo": REPO,
                        "path": str(self.infra_repo),
                        "kube_context": KUBE_CONTEXT,
                        "agent_access": "full",
                    }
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
    clock: Any,
    tmp_path: Path,
) -> Lab:
    """The repo at the head of origin/main, a clone of it, the key of `devops ssh`, nodes node-1 to
    node-4 in the kube context, and an entry at the agent access level full."""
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
        process_fake.answer(git_command(checkout, "merge-base", "--is-ancestor"), ProcessAnswer())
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
    steps: list[str] = []
    cluster = FakeCluster.of(*(FakeNode(f"node-{n}") for n in range(1, 5)))
    cluster.steps = steps
    cluster.install(process_fake)
    answer_runs(process_fake, ansible_installed, steps=steps)

    made = Lab(cli, config, infra_repo, cluster, steps)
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


def _masked(body: str) -> str:
    """`body` with the id of the apply in place of its hex value, which a run makes anew."""
    return re.sub(r"[0-9a-f]{32}", "<apply-id>", body)


def _programs(calls: list[ProcessCall]) -> list[str]:
    return [Path(call.argv[0]).name for call in calls]


def test_the_three_phases_on_one_run_folder_give_the_report_of_one_run(
    lab: Lab,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    """`prepare`, `agent` and `publish` post the marked comment of one run with no `--phase`, and
    each phase sends only the requests that it needs. `prepare` starts only git: it holds the App
    key and runs no code of the clone, and it checks the hold of the commit. `agent` sends no
    GitHub request and reads the commit that `prepare` resolved, so it makes no fetch. `publish`
    runs no tool and no playbook, and it writes the `infra_apply` line once (#9286)."""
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
    assert _masked(_posted(github_api)[bodies_before]) == _masked(_posted(github_api)[0])
    assert "infra-apply" in _posted(github_api)[0]
    assert (
        _programs(prepare_calls),
        [git_words(call)[:1] for call in agent_calls if call.argv[:2] == ("git", "-C")],
        requests_after_agent == requests_before_agent,
        publish_calls,
        _programs([call for call in prepare_calls if call.argv[0] != "git"]),
    ) == (
        ["git", "git", "git", "git", "git"],
        [("archive",), ("archive",)],
        True,
        [],
        [],
    )
    state = json.loads((run / "work" / "infra-state.json").read_text(encoding="utf-8"))
    assert (state["repo"], state["ref"], state["commit"], state["origin_hold"]) == (
        REPO,
        ORIGIN_COMMIT,
        ORIGIN_COMMIT,
        "default branch",
    )
    assert (run / "out" / "infra-apply.json").is_file()
    assert not any(node.cordoned for node in lab.cluster.nodes.values())


def test_publish_writes_the_infra_apply_line_that_the_selector_reads(
    lab: Lab, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """The `infra_apply` line is on stderr of `publish`, the container that `RESULT_LINE_SELECTOR`
    reads, and the selector matches it (#9286). A line that only the OpenTelemetry handler takes
    is in no container log (#11212). `prepare` and `agent` write no line."""
    _comment_routes(github_api)
    work = str(tmp_path / "run")
    prepared = lab(*_STEP, "--phase", "prepare", "--work", work)
    applied = lab(*_STEP, "--phase", "agent", "--work", work)

    published = lab(*_STEP, "--phase", "publish", "--work", work)

    [line] = stderr_result_fields(published.stderr)
    assert (stderr_result_fields(prepared.stderr), stderr_result_fields(applied.stderr)) == ([], [])
    container = "publish"
    selector = re.search(r'container=~"([^"]+)"', RESULT_LINE_SELECTOR)
    assert selector is not None
    assert re.fullmatch(selector.group(1), container)
    assert (line["job"], line["result"], line["repo"]) == ("infra_apply", "applied", REPO)
    assert line["item"] == f"#{PULL}"


def test_prepare_refuses_a_commit_that_origin_does_not_hold(
    lab: Lab, process_fake: ProcessFake, tmp_path: Path
) -> None:
    """`prepare` exits 1 when no ref of `origin` holds the commit, and it writes no state (#9286)."""
    process_fake.answer(
        git_command(tmp_path / "run" / "work" / "infra", "merge-base", "--is-ancestor"),
        ProcessAnswer(returncode=1),
    )
    work = str(tmp_path / "run")

    result = lab(*_STEP, "--phase", "prepare", "--work", work)

    assert (result.exit_code, "origin" in result.output) == (1, True)
    assert not (tmp_path / "run" / "work" / "infra-state.json").exists()


def test_a_phase_needs_a_run_folder(lab: Lab, process_fake: ProcessFake) -> None:
    """`--phase` with no `--work` exits 1 and starts no process (#9286)."""
    result = lab(*_STEP, "--phase", "agent")

    assert (result.exit_code, "--work" in result.output, process_fake.calls) == (1, True, [])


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


@pytest.mark.parametrize(
    ("target_fn", "expected_result"),
    [
        ("check_plan", "refused"),
        ("_apply", "stopped"),
    ],
)
def test_phased_apply_records_a_refused_or_stopped_apply_in_publish(
    lab: Lab,
    github_api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    target_fn: str,
    expected_result: str,
) -> None:
    """When `apply_saved_plan` refuses or raises mid-change during the phased `agent` step,
    `agent` writes `out/infra-apply.json` and exits 0 so `publish` posts the comment, writes the
    audit record and `infra_apply` result line, opens the failure issue, and exits 1 (#11193)."""
    import time

    from devops_cli.exceptions.infra import InfraApplyRefusedError
    from devops_cli.github import rate_limiter
    from devops_cli.infra import apply as apply_mod

    rate_limiter.get_github_rate_limiter().update_quota(
        "search", remaining=30, limit=30, reset_epoch=time.time() + 600.0
    )
    _comment_routes(github_api)
    github_api.serve(
        lambda req: (
            github_json({"total_count": 0, "incomplete_results": False, "items": []})
            if req.method == "GET" and req.url.path == "/search/issues"
            else (
                github_json(
                    {"number": 77, "html_url": f"https://github.com/{REPO}/issues/77"}, status=201
                )
                if req.method == "POST" and req.url.path == f"/repos/{REPO}/issues"
                else None
            )
        )
    )

    def fail(*args: Any, **kwargs: Any) -> Any:
        if target_fn == "_apply":
            progress = args[6]
            progress.changing = True
            progress.changed = 2
            raise RuntimeError("mid-apply failure")
        raise InfraApplyRefusedError("plan refused by check_plan")

    monkeypatch.setattr(apply_mod, target_fn, fail)
    run = tmp_path / "run"
    work = str(run)
    lab(*_STEP, "--phase", "prepare", "--work", work)

    agent = lab(*_STEP, "--phase", "agent", "--work", work)
    assert agent.exit_code == 0, agent.output
    out_file = run / "out" / "infra-apply.json"
    assert out_file.is_file()
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert payload["report"]["result"] == expected_result

    publish = lab(*_STEP, "--phase", "publish", "--work", work)
    assert publish.exit_code == 1
    [line] = stderr_result_fields(publish.stderr)
    assert (line["job"], line["result"], line["repo"]) == ("infra_apply", "failed", REPO)
    if target_fn == "_apply":
        assert line["changed"] == "2"
    assert any(
        req.method == "POST" and req.url.path.endswith("/comments") for req in github_api.sent
    )
    assert any(req.method == "POST" and req.url.path.endswith("/issues") for req in github_api.sent)
