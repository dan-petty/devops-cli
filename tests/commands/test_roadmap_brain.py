"""CLI command tests for `devops roadmap brain` (`daily`, `repair`, `consolidate`, `evaluate`) (#4687)."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey
from typer.testing import CliRunner

from devops_cli.commands import roadmap_brain
from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.config.constants import CONST_EXIT_TEMPFAIL
from devops_cli.config.settings import load_settings
from devops_cli.core.repo import resolve_data_path
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap import brain_upkeep
from devops_cli.roadmap import consolidate as consolidate_job
from devops_cli.roadmap.consolidate import Edges
from devops_cli.roadmap.consolidate_judge import (
    Action,
    Judgement,
    MemberVerdict,
    Refutation,
    Shape,
    ShortlistCase,
)
from devops_cli.roadmap.stores.store import ItemField
from tests.support.fakes.model import deterministic_embedding
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import stderr_result_fields

runner = CliRunner()

REPO = "example/roadmap"
REPO_REF = RepoRef(REPO)


class Source:
    """The files of a commit: a fake of the edge of `git show <sha>:<path>`."""

    sha: str | None = None

    def read(self, path: str) -> str | None:
        return None


class Judge:
    """A scripted judge: it records the cases and keeps each group with its members."""

    def __init__(self) -> None:
        self.cases: list[ShortlistCase] = []

    def judge(self, case: ShortlistCase) -> Judgement:
        self.cases.append(case)
        return Judgement(
            anchor=case.anchor.number,
            shape=Shape.MERGE,
            theme="parser rows",
            root_cause="the parser drops a row",
            consistency_gained="one issue for one fault",
            risks=(),
            confidence=0.8,
            verdict=Refutation.KEPT,
            reasons=("same fault",),
            members=tuple(
                MemberVerdict(number=m.number, action=Action.MERGE, reason="same fault")
                for m in case.members
            ),
        )


def twelve_pairs(store: InMemoryRoadmapStore) -> None:
    """12 shortlists: 24 open items in pairs whose two bodies are the same, so the twin of each
    item is its nearest one and each pair is one group."""
    for index in range(12):
        body = f"The module src/m{index}.py drops a row in `parse_row_{index}`."
        for _ in range(2):
            store.seed_issue(
                "Parser drops a row",
                body=body,
                fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "Ready"},
            )


@pytest.fixture
def judge() -> Judge:
    return Judge()


@pytest.fixture
def brain_edges(judge: Judge, monkeypatch: pytest.MonkeyPatch) -> Edges:
    """The edges of the consolidate job, with the scripted judge and a fake embedder and source."""

    def embed(texts: Sequence[str]) -> list[list[float]]:
        return [deterministic_embedding(text, dimension=8) for text in texts]

    edges = Edges(judge=judge, embed=embed, source=Source())
    monkeypatch.setattr(consolidate_job, "edges_for", lambda _target, _ref=None: edges)
    return edges


@pytest.fixture
def brain_tier(roadmap_state_valkey: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The one `valkey-roadmap` tier of the run, which `open_brain_tiers` gives for both tiers."""
    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", lambda: (roadmap_state_valkey,) * 2)
    return roadmap_state_valkey


def plan_folder() -> Path:
    return resolve_data_path(load_settings().data.dir) / "roadmap/consolidate"


def drop_plan_files() -> None:
    for path in plan_folder().glob("*.json"):
        path.unlink()


def run_record(valkey_server: FakeServer) -> dict[bytes, bytes]:
    key = REPO_REF.valkey_key("brain-run", "consolidate")
    return FakeValkey(server=valkey_server).hgetall(key)


def judged_keys(valkey_server: FakeServer) -> list[str]:
    return sorted(FakeValkey(server=valkey_server).scan_iter("roadmap:v1:brain-judged:*"))


@pytest.fixture(autouse=True)
def _configured_repos(monkeypatch: pytest.MonkeyPatch) -> None:
    """The repository list of the Service, which `brain daily --all-scopes` runs."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))


@pytest.mark.parametrize("subcommand", ("daily", "repair", "consolidate", "evaluate"))
def test_brain_subcommands_parse_help(subcommand: str) -> None:
    """Each `devops roadmap brain` subcommand prints help and exits 0."""
    result = runner.invoke(roadmap_app, ["brain", subcommand, "--help"])
    assert result.exit_code == 0, result.output
    assert subcommand in result.output


def test_brain_daily_help_lists_all_scopes_and_no_repo() -> None:
    """`brain daily --help` lists `--all-scopes` and no `--repo` (#9640)."""
    result = runner.invoke(roadmap_app, ["brain", "daily", "--help"])
    assert result.exit_code == 0, result.output
    assert "--all-scopes" in result.output
    assert "--repo" not in result.output


@pytest.mark.parametrize("task", ("repair", "consolidate", "evaluate"))
def test_other_brain_subcommands_keep_repo(task: str) -> None:
    """The `repair`, `consolidate` and `evaluate` subcommands keep `--repo` (#9640)."""
    result = runner.invoke(roadmap_app, ["brain", task, "--help"])
    assert result.exit_code == 0, result.output
    assert "--repo" in result.output


@pytest.mark.parametrize("task", ("repair", "consolidate", "evaluate"))
def test_brain_without_repo_outside_a_checkout_exits_1(
    task: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A pod with no checkout and no `--repo` cannot name the repository, so a run exits 1 (#6596)."""
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(roadmap_app, ["brain", task, "--confirm"])
    assert result.exit_code == 1
    assert "Cannot resolve the repository" in result.output


def test_brain_daily_without_all_scopes_exits_1() -> None:
    """`brain daily` needs `--all-scopes` (#9640)."""
    result = runner.invoke(roadmap_app, ["brain", "daily", "--confirm"])
    assert result.exit_code == 1
    assert "--all-scopes" in result.output


def test_brain_daily_all_scopes_runs_each_repo_and_owner_proposals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`brain daily --all-scopes --confirm` runs `run_daily` for each configured repository and
    `run_proposals` once for the owner scope (#9640)."""
    from devops_cli.roadmap import brain_audit, brain_upkeep
    from devops_cli.roadmap.brain_store import OWNER_SCOPE

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps(["acme/one", "acme/two"]))
    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", lambda: ("b", "d"))
    daily: list[str] = []
    proposals: list[str] = []

    def _daily(repo: str, **_kw: Any) -> brain_audit.BrainRunResult:
        daily.append(repo)
        return brain_audit.BrainRunResult(task="daily", mode="on", result="ok")

    def _proposals(scope: str, **_kw: Any) -> brain_audit.BrainRunResult:
        proposals.append(scope)
        return brain_audit.BrainRunResult(task="proposals", mode="on", result="ok")

    monkeypatch.setattr(brain_upkeep, "run_daily", _daily)
    monkeypatch.setattr(brain_upkeep, "run_proposals", _proposals)

    result = runner.invoke(roadmap_app, ["brain", "daily", "--all-scopes", "--confirm"])

    assert result.exit_code == 0, result.output
    assert daily == ["acme/one", "acme/two"]
    assert proposals == [OWNER_SCOPE]


def test_brain_daily_writes_the_result_line_of_each_repository_to_stderr(
    cli: Callable[..., Any],
    brain_tier: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The log of the container `main` holds the stderr of the command, and the job grades read
    that log. A line that only the OpenTelemetry handler takes is in no container log (#11250)."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps(["acme/one", "acme/two"]))

    result = cli("roadmap", "brain", "daily", "--all-scopes", "--skip-if-paused")

    assert result.exit_code == 0, result.output
    assert [
        (line["job"], line["repo"], line["result"]) for line in stderr_result_fields(result.stderr)
    ] == [("brain_daily", "acme/one", "planned"), ("brain_daily", "acme/two", "planned")]


def test_brain_daily_names_a_planned_tombstone_on_stderr(
    cli: Callable[..., Any],
    brain_tier: Any,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test first for #11736: mode `plan` applies no tombstone, so a person reads in the container
    log which ones wait. That log holds the stderr of the command."""
    from devops_cli.roadmap.brain_store import WORKSTATION_CALLER, ProposalRequest, propose

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    entry = {"schema": 1, "state": "active", "provenance": {"client": WORKSTATION_CALLER.client}}
    key = REPO_REF.valkey_key("brain-entries")
    FakeValkey(server=valkey_server).hset(key, "e" * 16, json.dumps(entry))
    sent = propose(WORKSTATION_CALLER, ProposalRequest("tombstone", "", REPO, identifier="e" * 16))

    result = cli("roadmap", "brain", "daily", "--all-scopes", "--skip-if-paused")

    assert (result.exit_code, sent.status) == (0, "pending")
    planned = [line for line in result.stderr.splitlines() if "brain_plan" in line]
    assert len(planned) == 1
    assert "e" * 16 in planned[0]


def test_the_cli_fixture_refuses_a_result_line_that_is_not_on_stderr(
    cli: Callable[..., Any],
    brain_tier: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pod command with no `job_lines_to_stderr` fails each test that runs it with `cli`
    (#11250)."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps(["acme/one"]))
    monkeypatch.setattr(roadmap_brain, "job_lines_to_stderr", nullcontext)

    with pytest.raises(AssertionError, match="job_lines_to_stderr"):
        cli("roadmap", "brain", "daily", "--all-scopes", "--skip-if-paused")


def test_brain_daily_all_scopes_exits_75_when_one_repo_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`brain daily --all-scopes` exits 75 when one repository run fails (#9640)."""
    from devops_cli.roadmap import brain_audit, brain_upkeep

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps(["acme/one", "acme/two"]))
    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", lambda: ("b", "d"))
    calls: list[str] = []

    def _daily(repo: str, **_kw: Any) -> brain_audit.BrainRunResult:
        calls.append(repo)
        code = CONST_EXIT_TEMPFAIL if repo == "acme/one" else 0
        return brain_audit.BrainRunResult(
            task="daily", mode="on", result="tempfail" if code else "ok", exit_code=code
        )

    monkeypatch.setattr(brain_upkeep, "run_daily", _daily)
    monkeypatch.setattr(
        brain_upkeep,
        "run_proposals",
        lambda *_a, **_kw: brain_audit.BrainRunResult(task="proposals", mode="on", result="ok"),
    )

    result = runner.invoke(roadmap_app, ["brain", "daily", "--all-scopes", "--confirm"])

    assert result.exit_code == CONST_EXIT_TEMPFAIL
    assert calls == ["acme/one", "acme/two"]


def test_brain_repair_dry_run_sends_zero_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    """`devops roadmap brain repair --dry-run` sends 0 GitHub and Valkey requests."""
    from devops_cli.roadmap import brain_upkeep

    called = False

    def fail_run(*_a: Any, **_kw: Any) -> Any:
        nonlocal called
        called = True
        raise AssertionError("dry-run must not execute upkeep")

    monkeypatch.setattr(brain_upkeep, "run_repair", fail_run)
    result = runner.invoke(roadmap_app, ["brain", "repair", "--repo", "acme/widgets", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert not called
    assert "repair" in result.output.lower()


def test_brain_command_starts_the_task_series_before_the_task(
    monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """Test first for #9153: `devops roadmap brain repair` starts the zero run counter of each
    (task, result) pair before its task runs."""
    from devops_cli.roadmap import brain_audit
    from devops_cli.telemetry.instruments import BRAIN_TASK_RUNS_TOTAL

    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", lambda: ("b", "d"))
    seen: list[set[tuple[str, str]]] = []

    def _stub(repo: str, **_kw: Any) -> brain_audit.BrainRunResult:
        seen.append(
            {
                (attributes["task"], attributes["result"])
                for attributes, _value in otlp.points(BRAIN_TASK_RUNS_TOTAL.name)
            }
        )
        return brain_audit.BrainRunResult(task="repair", mode="plan", result="ok")

    monkeypatch.setattr(brain_upkeep, "run_repair", _stub)
    result = runner.invoke(roadmap_app, ["brain", "repair", "--repo", "acme/widgets", "--confirm"])

    assert (result.exit_code, seen) == (0, [set(brain_audit.TASK_RESULT_PAIRS)])


def test_brain_repair_valkey_refused_exits_75(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Valkey connection failure exits 75 (EX_TEMPFAIL) with 0 GitHub requests."""
    from valkey.exceptions import ConnectionError as ValkeyConnectionError

    from devops_cli.roadmap import brain_upkeep

    def fail_connect(*_a: Any, **_kw: Any) -> Any:
        raise ValkeyConnectionError("connection refused")

    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", fail_connect)
    result = runner.invoke(roadmap_app, ["brain", "repair", "--repo", "acme/widgets", "--confirm"])
    assert result.exit_code == CONST_EXIT_TEMPFAIL


def test_brain_valkey_refused_counts_tempfail_and_keeps_the_success_gauge(
    monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """Test first for #9153: a start with no Valkey exits 75, counts one `tempfail` run so that
    `BrainTaskFailing` sees it, and does not set the last success gauge, so that `BrainTaskLate`
    still counts the time since the last success."""
    from valkey.exceptions import ConnectionError as ValkeyConnectionError

    from devops_cli.telemetry.instruments import (
        BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS,
        BRAIN_TASK_RUNS_TOTAL,
    )

    def fail_connect(*_a: Any, **_kw: Any) -> Any:
        raise ValkeyConnectionError("connection refused")

    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", fail_connect)
    result = runner.invoke(roadmap_app, ["brain", "daily", "--all-scopes", "--confirm"])

    tempfail = [
        value
        for attributes, value in otlp.points(BRAIN_TASK_RUNS_TOTAL.name)
        if attributes == {"task": "daily", "result": "tempfail"}
    ]
    assert (
        result.exit_code,
        tempfail[-1],
        otlp.points(BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS.name),
    ) == (CONST_EXIT_TEMPFAIL, 1.0, [])


@pytest.mark.parametrize("task", ["repair", "consolidate", "evaluate", "daily"])
def test_brain_task_that_raises_counts_a_tempfail_run_and_reraises(
    monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector, task: str
) -> None:
    """Test first for #9153: a task that raises after the gauge start counts one `tempfail` run, so
    that `BrainTaskFailing` sees the failure, and the error still ends the command."""
    from devops_cli.telemetry.instruments import BRAIN_TASK_RUNS_TOTAL

    def boom(*_a: Any, **_kw: Any) -> Any:
        raise RuntimeError("scan failed")

    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", lambda: ("b", "d"))
    monkeypatch.setattr(brain_upkeep, f"run_{task}", boom)
    args = (
        ["brain", "daily", "--all-scopes"]
        if task == "daily"
        else ["brain", task, "--repo", "acme/widgets"]
    )
    result = runner.invoke(roadmap_app, args)

    tempfail = [
        value
        for attributes, value in otlp.points(BRAIN_TASK_RUNS_TOTAL.name)
        if attributes == {"task": task, "result": "tempfail"}
    ]
    assert (type(result.exception), tempfail[-1]) == (RuntimeError, 1.0)


def test_brain_cli_dispatches_each_task_json_and_table(monkeypatch: pytest.MonkeyPatch) -> None:
    """`devops roadmap brain <task>` dispatches cleanly for JSON, table, and nonzero exit."""
    from devops_cli.roadmap import brain_audit, brain_upkeep

    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", lambda: ("b", "d"))
    calls: list[tuple[str, str]] = []

    def _stub(task: str):
        def _inner(repo: str, *, mode: str = "plan", **_kw: Any) -> brain_audit.BrainRunResult:
            calls.append((task, mode))
            return brain_audit.BrainRunResult(task=task, mode=mode, result="ok", exit_code=0)

        return _inner

    monkeypatch.setattr(brain_upkeep, "run_daily", _stub("daily"))
    monkeypatch.setattr(brain_upkeep, "run_proposals", _stub("proposals"))
    monkeypatch.setattr(brain_upkeep, "run_repair", _stub("repair"))
    monkeypatch.setattr(brain_upkeep, "run_consolidate", _stub("consolidate"))
    monkeypatch.setattr(brain_upkeep, "run_evaluate", _stub("evaluate"))

    for task in ("daily", "repair", "consolidate", "evaluate"):
        args = (
            ["brain", "daily", "--all-scopes", "--confirm", "--format", "json"]
            if task == "daily"
            else ["brain", task, "--repo", "acme/widgets", "--confirm", "--format", "json"]
        )
        res_json = runner.invoke(roadmap_app, args)
        assert res_json.exit_code == 0, res_json.output
        parsed = json.loads(res_json.stdout)
        assert (parsed[0] if isinstance(parsed, list) else parsed)["task"] == task

    res_table = runner.invoke(roadmap_app, ["brain", "daily", "--all-scopes"])
    assert res_table.exit_code == 0, res_table.output
    assert "mode=plan" in res_table.output

    def _tempfail(*_a: Any, **_kw: Any) -> brain_audit.BrainRunResult:
        return brain_audit.BrainRunResult(
            task="evaluate", mode="on", result="tempfail", exit_code=CONST_EXIT_TEMPFAIL
        )

    monkeypatch.setattr(brain_upkeep, "run_evaluate", _tempfail)
    res_fail = runner.invoke(
        roadmap_app, ["brain", "evaluate", "--repo", "acme/widgets", "--confirm"]
    )
    assert res_fail.exit_code == CONST_EXIT_TEMPFAIL


def _daily(*extra: str) -> Any:
    return runner.invoke(roadmap_app, ["brain", "daily", "--all-scopes", *extra])


def _on(monkeypatch: pytest.MonkeyPatch, value: str = "on") -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_MODE", value)


def test_daily_judges_ten_shortlists_and_counts_the_rest(
    roadmap_store: InMemoryRoadmapStore,
    brain_tier: Any,
    brain_edges: Edges,
    judge: Judge,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`brain daily --confirm` judges at most 10 shortlists and records the 2 it leaves (#6596)."""
    twelve_pairs(roadmap_store)
    _on(monkeypatch)

    result = _daily("--confirm")

    assert result.exit_code == 0, result.output
    assert len(judge.cases) == 10
    assert run_record(valkey_server)[b"unjudged"] == b"2"


def test_a_second_daily_run_judges_the_rest_only(
    roadmap_store: InMemoryRoadmapStore,
    brain_tier: Any,
    brain_edges: Edges,
    judge: Judge,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A second daily run makes no judge call for a judged case and judges the 2 others (#6596)."""
    twelve_pairs(roadmap_store)
    _on(monkeypatch)
    assert _daily("--confirm").exit_code == 0
    first = [case.anchor.number for case in judge.cases]
    drop_plan_files()

    result = _daily("--confirm")

    assert result.exit_code == 0, result.output
    assert first == [1, 3, 5, 7, 9, 11, 13, 15, 17, 19]
    assert [case.anchor.number for case in judge.cases[10:]] == [21, 23]
    assert run_record(valkey_server)[b"unjudged"] == b"0"


def test_the_daily_ceiling_stops_the_judge(
    roadmap_store: InMemoryRoadmapStore,
    brain_tier: Any,
    brain_edges: Edges,
    judge: Judge,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The daily ceiling of 0.05 USD stops the judge at 5 calls and the run is `partial` (#6596)."""
    twelve_pairs(roadmap_store)
    _on(monkeypatch)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_DAILY_CAP_USD", "0.05")

    result = _daily("--confirm")

    assert result.exit_code == 0, result.output
    assert len(judge.cases) == 5
    assert run_record(valkey_server)[b"unjudged"] == b"7"
    assert "result=partial" in result.output


def test_the_mode_gate_makes_no_judge_call(
    roadmap_store: InMemoryRoadmapStore,
    brain_tier: Any,
    brain_edges: Edges,
    judge: Judge,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No `--confirm`, or a `plan` setting behind `--confirm`, makes no judge call (#6596)."""
    twelve_pairs(roadmap_store)

    without_confirm = _daily()
    _on(monkeypatch, "plan")
    with_confirm = _daily("--confirm")

    assert (without_confirm.exit_code, with_confirm.exit_code) == (0, 0)
    assert judge.cases == []
    assert judged_keys(valkey_server) == []


def test_a_run_by_hand_reads_the_daily_judgements(
    roadmap_store: InMemoryRoadmapStore,
    brain_tier: Any,
    brain_edges: Edges,
    judge: Judge,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops roadmap consolidate` makes no judge call for a case of the daily run (#6596)."""
    twelve_pairs(roadmap_store)
    _on(monkeypatch)
    assert _daily("--confirm").exit_code == 0
    judged = {case.anchor.number for case in judge.cases}
    drop_plan_files()

    result = runner.invoke(roadmap_app, ["consolidate", "--repo", REPO])

    assert result.exit_code == 0, result.output
    assert {case.anchor.number for case in judge.cases[10:]} == {21, 23}
    assert not judged & {case.anchor.number for case in judge.cases[10:]}
