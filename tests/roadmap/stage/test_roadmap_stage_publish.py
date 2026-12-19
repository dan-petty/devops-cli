"""`publish` of the stage Job on its phases (#6705): the plan, the texts and the end of the run.

`publish` clones the repository at the base into a home of its own and gives that clone to the
stage writer. It builds the fixed title and body of the plan pull request from the issue title and
removes each control character but the line feed. It trusts no end that the agent reports: its
checks decide `ended` and `unverified`, it takes `timeout` only after the end time of the budget,
and only a `ci_infra` end of the agent counts toward the split limit.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import stat
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config.constants import CONST_ROADMAP_PHASE_STATE_FILE
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.stage.stage import plan_body_hash
from devops_cli.roadmap.stage.stage_change import closing_keyword_in
from devops_cli.roadmap.stage.stage_job import JobCheckIn, StageJobExit
from devops_cli.roadmap.stage.stage_job_phases import (
    clean_text,
    publish_stage_job,
    run_stage_agent,
)
from devops_cli.roadmap.stores.store import StageRecordKey
from tests.support.fakes.github import github_json
from tests.support.fakes.process import ProcessAnswer
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.github_identity import fail_the_github_lookup
from tests.support.model_script import ModelScript, say
from tests.support.roadmap_job_result import result_fields
from tests.support.roadmap_stage import (
    STAGE_REPO,
    VALID_REPORT,
    StageRepo,
    validate_args,
)
from tests.support.roadmap_stage_phases import (
    PHASE_CHANGE,
    PHASE_ROOT,
    PreCommit,
    agent_clone,
    hand_over,
    plan_files,
    prepare_run,
)

if TYPE_CHECKING:
    from devops_cli.roadmap.phases.files import RunFolders
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.openspec import OpenSpecFake
    from tests.support.fakes.process import ProcessFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

JOB = "devops-cli-stage-roadmap-1-0123456789"
BRANCH = "fix/1-the-job-drops-a-comment"
PULLS = f"/repos/{STAGE_REPO}/pulls"
COMMIT_TIME = "2026-11-23T12:00:00+00:00"


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


@pytest.fixture
def gate_repo(
    stage_repo: StageRepo, openspec_fake: OpenSpecFake, github_api: GitHubApiFake
) -> StageRepo:
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    openspec_fake.script(validate_args(PHASE_CHANGE), 0, VALID_REPORT)
    github_api.route(
        "POST",
        PULLS,
        github_json({"number": 5, "html_url": "https://example.com/pull/5"}, status=201),
    )
    github_api.route(
        "POST",
        f"{PULLS}/5/requested_reviewers",
        github_json({"requested_reviewers": []}),
    )
    return stage_repo


@pytest.fixture
def git_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A `git` first on PATH that commits at `COMMIT_TIME` and logs the folder and the arguments
    of each call, then runs the git of the host."""
    real = shutil.which("git")
    assert real is not None
    folder = tmp_path / "bin"
    folder.mkdir()
    log = tmp_path / "git.log"
    wrapper = folder / "git"
    wrapper.write_text(
        "#!/bin/sh\n"
        f'printf "%s\\t%s\\n" "$PWD" "$*" >> "{log}"\n'
        f'GIT_AUTHOR_DATE="{COMMIT_TIME}" GIT_COMMITTER_DATE="{COMMIT_TIME}" exec "{real}" "$@"\n',
        encoding="utf-8",
    )
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    return log


def _check_out(store: InMemoryRoadmapStore, number: int, now: datetime) -> None:
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.JOB: JOB,
            StageRecordKey.JOB_AT: now.isoformat(),
            StageRecordKey.JOB_DEADLINE: (now + timedelta(hours=3)).isoformat(),
        },
    )


def _record(store: InMemoryRoadmapStore, number: int) -> dict[str, str]:
    item = store.item(number)
    assert item is not None
    return {str(key): value for key, value in item.job_record.items() if value is not None}


def test_publish_runs_no_git_command_under_the_work_folder(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, git_log: Path, tmp_path: Path
) -> None:
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now)
    hand_over(folders, plan_files(now.date()))
    git_log.write_text("", encoding="utf-8")

    run = publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    assert run.exit_code is StageJobExit.RESULT
    work = str(folders.work)
    calls = git_log.read_text(encoding="utf-8").splitlines()
    assert calls
    assert [call for call in calls if work in call] == []


def _published_body(api: GitHubApiFake) -> dict[str, Any]:
    opened = [
        request for request in api.sent if request.method == "POST" and request.url.path == PULLS
    ]
    body: dict[str, Any] = json.loads(opened[-1].content)
    return body


def test_the_plan_pull_request_has_the_fixed_title_and_body_of_the_issue(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now)
    hand_over(folders, plan_files(now.date()))

    run = publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    assert run.exit_code is StageJobExit.RESULT
    body = _published_body(github_api)
    assert body["title"] == "docs(spec): plan #1 the job drops a comment"
    assert body["body"] == (
        f"the job drops a comment\n\nPlans #1\n\nChange: `openspec/changes/{PHASE_CHANGE}/`"
    )
    assert closing_keyword_in(f"{body['title']}\n{body['body']}") is None


def test_a_neutral_plan_is_pushed_with_the_lease_of_prepare(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    """A plan with a delta, a proposal and `make test` tasks, and with no `design.md`, no `Reads`
    line and no `Changes` line, reaches the branch of the item: the push meets the lease that
    `prepare` recorded, so a branch that moved since refuses it."""
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now)
    files = plan_files(now.date())
    assert not any(path.endswith("design.md") for path in files)
    assert "Reads" not in files[f"{PHASE_ROOT}/tasks.md"]
    hand_over(folders, files)

    run = publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    assert run.exit_code is StageJobExit.RESULT
    pushed = gate_repo.origin_git("ls-tree", "-r", "--name-only", BRANCH).split()
    assert sorted(path for path in pushed if path.startswith(PHASE_ROOT)) == sorted(files)
    item = store.item(number)
    assert item is not None
    assert item.job_record[StageRecordKey.BRANCH] == BRANCH
    assert item.job_record[StageRecordKey.SHA] == gate_repo.origin_git("rev-parse", BRANCH).strip()


def test_clean_text_removes_each_control_character_but_the_line_feed() -> None:
    assert clean_text("a\x1bb\x07c\nd\re\tf\x7f") == "abc\ndef"


def test_publish_does_not_replay_prepare_request_count(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now)
    hand_over(folders, plan_files(now.date()))
    path = folders.state / CONST_ROADMAP_PHASE_STATE_FILE
    state = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**state, "requests": 7}), encoding="utf-8")

    run = publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    assert run.exit_code is StageJobExit.RESULT


@pytest.mark.parametrize("end", [StageJobExit.RESULT, StageJobExit.EVICTED, StageJobExit.FAILURE])
def test_publish_keeps_the_exit_code_of_a_run_that_prepare_ended(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, end: StageJobExit
) -> None:
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now)
    path = folders.state / CONST_ROADMAP_PHASE_STATE_FILE
    state = json.loads(path.read_text(encoding="utf-8"))
    ended = {**state, "ended": True, "end": int(end), "result": "skipped"}
    path.write_text(json.dumps(ended), encoding="utf-8")

    run = publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    assert (run.exit_code, run.result) == (end, "skipped")


def _ended_agent(
    store: InMemoryRoadmapStore,
    repo: StageRepo,
    tmp_path: Path,
    config: Callable[..., Path],
    end: str,
    *,
    now: datetime,
    before: Callable[[int], None] | None = None,
    requests: int = 0,
) -> tuple[Any, int]:
    config(roadmap={"stage": {"job": JOB}})
    folders, number = prepare_run(store, repo, tmp_path, now=now)
    _check_out(store, number, now)
    if before is not None:
        before(number)
    hand_over(
        folders,
        plan_files(now.date()),
        outcome={"end": end, "requests": requests},
    )
    return publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now), number


@pytest.mark.parametrize(
    ("end", "exit_code"),
    [
        pytest.param("provider", StageJobExit.EVICTED, id="provider"),
        pytest.param("spend_limit", StageJobExit.FAILURE, id="spend-limit"),
    ],
)
def test_a_provider_end_records_its_class_and_no_count(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
    config: Callable[..., Path],
    end: str,
    exit_code: StageJobExit,
) -> None:
    run, number = _ended_agent(store, gate_repo, tmp_path, config, end, now=datetime.now(UTC))

    assert run.exit_code is exit_code
    record = _record(store, number)
    assert (record["stage.failed_class"], record.get("stage.plan_defects")) == (end, None)
    assert gate_repo.origin_git("branch", "--format=%(refname:short)").split() == ["main"]


def test_an_agent_ci_infra_end_counts_toward_the_split_limit(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, config: Callable[..., Path]
) -> None:
    run, number = _ended_agent(
        store, gate_repo, tmp_path, config, "ci_infra", now=datetime.now(UTC)
    )

    assert run.exit_code is StageJobExit.FAILURE
    record = _record(store, number)
    assert (record["stage.failed_class"], record["stage.plan_defects"]) == ("ci_infra", "1")
    assert record.get("stage.job") is None


def test_agent_ci_infra_ends_up_to_the_limit_return_the_item_for_a_split(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, config: Callable[..., Path]
) -> None:
    def two_earlier(number: int) -> None:
        item = store.item(number)
        assert item is not None
        store.set_marks(
            item,
            {
                StageRecordKey.PLAN_DEFECTS: "2",
                StageRecordKey.PLAN_DEFECTS_BODY: plan_body_hash(item),
            },
        )

    config(roadmap={"stage": {"plan_defect_limit": 3}})
    run, number = _ended_agent(
        store, gate_repo, tmp_path, config, "ci_infra", now=datetime.now(UTC), before=two_earlier
    )

    assert run.exit_code is StageJobExit.FAILURE
    item = store.item(number)
    assert item is not None
    assert item.status == "New"
    assert "split it into smaller items" in store.comments_on(number)[-1].body
    assert _record(store, number)["stage.failed_class"] == FailureClass.PLAN_DEFECT.value


def test_a_setup_end_never_returns_the_item_for_a_split(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, config: Callable[..., Path]
) -> None:
    def two_earlier(number: int) -> None:
        item = store.item(number)
        assert item is not None
        store.set_marks(
            item,
            {
                StageRecordKey.PLAN_DEFECTS: "2",
                StageRecordKey.PLAN_DEFECTS_BODY: plan_body_hash(item),
            },
        )

    config(roadmap={"stage": {"plan_defect_limit": 3}})
    run, number = _ended_agent(
        store, gate_repo, tmp_path, config, "setup", now=datetime.now(UTC), before=two_earlier
    )

    assert run.exit_code is StageJobExit.FAILURE
    item = store.item(number)
    assert item is not None
    assert item.status != "New"
    assert store.comments_on(number) == []
    record = _record(store, number)
    assert (record["stage.failed_class"], record["stage.plan_defects"]) == ("ci_infra", "2")


def test_a_timeout_after_the_end_time_checks_in_the_deadline(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, config: Callable[..., Path]
) -> None:
    now = datetime.now(UTC) - timedelta(days=1)

    run, number = _ended_agent(store, gate_repo, tmp_path, config, "timeout", now=now)

    assert run.exit_code is StageJobExit.DEADLINE
    item = store.item(number)
    assert item is not None
    check_in = JobCheckIn.model_validate_json(item.job_record[StageRecordKey.JOB_RESULT])
    assert check_in.result == "deadline"


@pytest.mark.parametrize("end", ["timeout", "unverified"])
def test_an_early_timeout_or_an_unverified_end_with_good_files_is_pushed(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
    config: Callable[..., Path],
    end: str,
) -> None:
    run, number = _ended_agent(store, gate_repo, tmp_path, config, end, now=datetime.now(UTC))

    assert run.exit_code is StageJobExit.RESULT
    assert _record(store, number)["stage.pr"] == "5"


def test_an_agent_run_with_many_requests_is_one_plan_call_and_a_first_pass(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The agent of the three-container Job is one plan call, however many model requests it
    sends, so a staged attempt with no fix round is a first pass (#8205)."""
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        run, _ = _ended_agent(
            store, gate_repo, tmp_path, config, "ended", now=datetime.now(UTC), requests=154
        )

    assert run.exit_code is StageJobExit.RESULT
    (fields,) = result_fields(caplog)
    assert [
        fields[key] for key in ("result", "first_pass", "plan_calls", "unit", "model_calls")
    ] == [
        "staged",
        "true",
        "1",
        JOB,
        "154",
    ]
    # The line holds no count of a group, a finding or a trace.
    assert not {"returns", "verify_rounds", "groups", "findings", "trace"} & set(fields)


def test_the_usage_of_the_outcome_reaches_the_result_line_and_a_run_with_none_adds_nothing(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The line holds `cost_usd_micros`, `models`, the input token counts, `model` and `route` of
    the outcome, as the line of refine does, and holds none of them for an outcome without (#9645)."""
    config(roadmap={"stage": {"job": JOB}})
    now = datetime.now(UTC)
    usage = {
        "cost_usd_micros": 4200,
        "models": 1,
        "input_tokens_p50": 900,
        "input_tokens_max": 1500,
        "model": "served-model",
        "route": "gateway/route",
    }
    with_usage = prepare_run(store, gate_repo, tmp_path / "with", now=now)
    _check_out(store, with_usage[1], now)
    hand_over(
        with_usage[0],
        plan_files(now.date()),
        outcome={"end": "ended", "requests": 2, **usage},
    )

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        publish_stage_job(store, with_usage[0], repo=STAGE_REPO, item=with_usage[1], now=now)

    (fields,) = result_fields(caplog)
    assert {key: fields[key] for key in usage} == {key: str(value) for key, value in usage.items()}

    caplog.clear()
    without, number = prepare_run(store, gate_repo, tmp_path / "without", now=now)
    _check_out(store, number, now)
    hand_over(without, plan_files(now.date()), outcome={"end": "ended", "requests": 2})

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        publish_stage_job(store, without, repo=STAGE_REPO, item=number, now=now)

    (fields,) = result_fields(caplog)
    assert not set(usage) & set(fields)


def test_an_outcome_file_that_publish_refuses_gives_no_model_calls(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A line with no count of model requests leaves `model_calls` out and does not write 0, as it
    does for `plan_calls` (#8205, #5166)."""
    config(roadmap={"stage": {"job": JOB}})
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now)
    _check_out(store, number, now)
    hand_over(folders, plan_files(now.date()), outcome={"end": "ended", "requests": -1})

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    (fields,) = result_fields(caplog)
    assert (fields["result"], "model_calls" in fields) == ("failed", False)


def _write_plan(folders: RunFolders, files: dict[str, str]) -> None:
    """What the shell of the agent does in the clone of `prepare`: write each file of the plan."""
    clone = agent_clone(folders)
    for path, text in files.items():
        (clone / path).parent.mkdir(parents=True, exist_ok=True)
        (clone / path).write_text(text, encoding="utf-8")


def test_one_job_runs_the_branch_check_the_pre_commit_version_and_openspec_validate_only(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
    process_fake: ProcessFake,
    openspec_fake: OpenSpecFake,
) -> None:
    """The commands of one Job after `prepare` are the branch check and `pre-commit --version` of
    the agent phase, and `openspec validate --strict` of `publish`: no `devops openspec check`, no
    recheck and no read of the plan (#8039)."""
    pre_commit = PreCommit(process_fake)
    process_fake.answer(
        "openspec",
        ProcessAnswer(
            side_effect=lambda call: openspec_fake.run(
                list(call.argv), cwd=call.cwd, env=call.env or {}, text=True
            )
        ),
    )
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now)
    process_fake.calls.clear()
    openspec_fake.calls.clear()
    files = plan_files(now.date())
    script = ModelScript(say("done"), effects={1: lambda: _write_plan(folders, files)})
    with pytest.MonkeyPatch.context() as patch:
        fail_the_github_lookup(patch)
        outcome = run_stage_agent(folders, model=script.model())
    assert outcome is not None

    run = publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    assert run.exit_code is StageJobExit.RESULT, _record(store, number)
    assert [call[0] for call in pre_commit.calls] == ["--version"]
    branch_checks = [
        call.argv
        for call in process_fake.calls
        if call.argv[0] == "git" and "--abbrev-ref" in call.argv
    ]
    assert [argv[-3:] for argv in branch_checks] == [("rev-parse", "--abbrev-ref", "HEAD")]
    runs = [call.argv for call in openspec_fake.calls if call.argv[0] != "config"]
    assert runs == [validate_args(PHASE_CHANGE)]


def test_a_branch_that_origin_gained_after_prepare_refuses_the_push_of_the_plan(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    """`prepare` records the tip of the branch (the lease): a branch that appeared since refuses
    the push, and the plan overwrites nothing."""
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now)
    hand_over(folders, plan_files(now.date()))
    gate_repo.push_branch(BRANCH, author="Person")
    tip = gate_repo.origin_git("rev-parse", BRANCH)

    run = publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    record = _record(store, number)
    assert (run.exit_code, record["stage.failed_class"]) == (StageJobExit.EVICTED, "ci_infra")
    assert "stale info" in record["stage.failed_detail"]
    assert gate_repo.origin_git("rev-parse", BRANCH) == tip
    assert StageRecordKey.PR.value not in _record(store, number)
