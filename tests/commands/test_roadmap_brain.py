"""CLI command tests for `devops roadmap brain` (`daily`, `repair`, `consolidate`, `evaluate`) (#4687)."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey
from typer.testing import CliRunner

from devops_cli.ai.spend import ledger
from devops_cli.commands import roadmap_brain
from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.config.constants import CONST_EXIT_TEMPFAIL
from devops_cli.config.settings import load_settings
from devops_cli.core.repo import resolve_data_path
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap import brain_review, brain_upkeep, brain_weekly
from devops_cli.roadmap import consolidate as consolidate_job
from devops_cli.roadmap.brain_audit import BrainRunResult
from devops_cli.roadmap.brain_store import OWNER_SCOPE
from devops_cli.roadmap.consolidate import Edges
from devops_cli.roadmap.consolidate_judge import (
    Action,
    Judgement,
    MemberVerdict,
    Refutation,
    Shape,
    ShortlistCase,
)
from devops_cli.roadmap.resolve_answer import SpendCap
from devops_cli.roadmap.stores.store import ItemField
from devops_cli.roadmap.stores.visibility import visibility_of
from tests.support.fakes.model import ModelFake, deterministic_embedding
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import stderr_result_fields

runner = CliRunner()

REPO = "example/roadmap"
REPO_REF = RepoRef(REPO)
PRIVATE_RULES = Path(__file__).parents[1] / "roadmap" / "fixtures" / "private-rules.toml"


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
def _configured_repos(keyring_store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The repository list of the Service, which `brain daily --all-scopes` runs, and an empty
    keyring, because the command looks up the key of the models in each mode."""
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


def _weekly_report(repo: str) -> brain_weekly.WeeklyReport:
    """A weekly report with mode `plan` and no signal or proposal."""
    return brain_weekly.WeeklyReport(
        mode="plan",
        aggregate=brain_weekly.AggregateReport(repo=repo, signals=()),
        improve=brain_weekly.ImproveReport(repo=repo, mode="plan"),
    )


def test_brain_weekly_without_repo_outside_a_checkout_uses_service_repos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A pod with no checkout and no `--repo` runs `brain weekly` on the first repository of
    `service.repos` (#11967)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps(["acme/one", "acme/two"]))
    seen: list[str] = []

    def _weekly(repo: str, *, confirm: bool = False) -> brain_weekly.WeeklyReport:
        del confirm
        seen.append(repo)
        return _weekly_report(repo)

    monkeypatch.setattr(brain_weekly, "run_weekly", _weekly)

    result = runner.invoke(roadmap_app, ["brain", "weekly", "--confirm"])

    assert result.exit_code == 0, result.output
    assert seen == ["acme/one"]


def test_brain_weekly_without_repo_or_service_repos_exits_1(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A pod with no checkout, no `--repo` and no `service.repos` names both sources (#11967)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([]))

    result = runner.invoke(roadmap_app, ["brain", "weekly", "--confirm"])

    assert result.exit_code == 1
    assert "--repo" in result.output
    assert "service.repos" in result.output


def test_brain_weekly_repo_overrides_service_repos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`--repo` wins over `service.repos` for `brain weekly` (#11967)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps(["acme/setting"]))
    seen: list[str] = []

    def _weekly(repo: str, *, confirm: bool = False) -> brain_weekly.WeeklyReport:
        del confirm
        seen.append(repo)
        return _weekly_report(repo)

    monkeypatch.setattr(brain_weekly, "run_weekly", _weekly)

    result = runner.invoke(roadmap_app, ["brain", "weekly", "--repo", "acme/explicit", "--confirm"])

    assert result.exit_code == 0, result.output
    assert seen == ["acme/explicit"]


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
    from devops_cli.exceptions.valkey import ValkeyConnectionError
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
    from devops_cli.exceptions.valkey import ValkeyConnectionError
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


def test_brain_daily_valkey_timeout_exits_75(monkeypatch: pytest.MonkeyPatch) -> None:
    """A cache store that gives no answer ends the daily run with exit 75 (EX_TEMPFAIL)."""
    from devops_cli.exceptions.valkey import ValkeyTimeoutError
    from devops_cli.roadmap import brain_upkeep

    def slow_connect(*_a: Any, **_kw: Any) -> Any:
        raise ValkeyTimeoutError("timed out")

    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", slow_connect)
    result = runner.invoke(roadmap_app, ["brain", "daily", "--all-scopes", "--confirm"])

    assert result.exit_code == CONST_EXIT_TEMPFAIL


def test_brain_repair_valkey_refused_counts_tempfail(
    monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """A repair run with no cache store counts one `tempfail` run for `BrainTaskFailing`."""
    from devops_cli.exceptions.valkey import ValkeyConnectionError
    from devops_cli.telemetry.instruments import BRAIN_TASK_RUNS_TOTAL

    def fail_connect(*_a: Any, **_kw: Any) -> Any:
        raise ValkeyConnectionError("connection refused")

    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", fail_connect)
    result = runner.invoke(roadmap_app, ["brain", "repair", "--repo", "acme/widgets", "--confirm"])

    tempfail = [
        value
        for attributes, value in otlp.points(BRAIN_TASK_RUNS_TOTAL.name)
        if attributes == {"task": "repair", "result": "tempfail"}
    ]
    assert (result.exit_code, tempfail[-1]) == (CONST_EXIT_TEMPFAIL, 1.0)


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


@dataclass
class DailySteps:
    """What the steps of one `brain daily` run got from the command, in order."""

    order: list[str] = field(default_factory=list)
    spent: list[float] = field(default_factory=list)
    pairs: dict[str, Any] = field(default_factory=dict)
    caps: list[SpendCap] = field(default_factory=list)
    results: dict[str, str] = field(default_factory=dict)


@pytest.fixture
def daily_steps(brain_tier: Any, brain_edges: Edges, monkeypatch: pytest.MonkeyPatch) -> DailySteps:
    """Two repositories with scripted steps. Each repository step picks one pair and pays for one
    model call of 0.03 USD. `results` gives the result of a repository step, by default `ok`."""
    steps = DailySteps()
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps(["acme/one", "acme/two"]))

    def _daily_step(
        repo: str, *, mode: str, review_fn: Any, spent_usd: float, **_kw: Any
    ) -> BrainRunResult:
        steps.order.append(repo)
        steps.spent.append(spent_usd)
        review_fn((f"pair of {repo}",))
        ledger._notify_call_observers({"cost_usd": 0.03})
        result = steps.results.get(repo, "ok")
        code = 0 if result == "ok" else CONST_EXIT_TEMPFAIL
        return BrainRunResult(task="daily", mode=mode, result=result, exit_code=code)

    def _proposals(scope: str, *, mode: str, **_kw: Any) -> BrainRunResult:
        steps.order.append(f"proposals {scope}")
        return BrainRunResult(task="proposals", mode=mode, result="ok")

    def _owner_pairs(scope: str, _embed: Any, **_kw: Any) -> tuple[str, ...]:
        return (f"pair of {scope}",)

    def _review(
        scopes: Sequence[str], pairs: Any, *, mode: str, cap: SpendCap, **_kw: Any
    ) -> BrainRunResult:
        steps.order.append(f"review {' '.join(scopes)}")
        steps.pairs |= pairs
        steps.caps.append(cap)
        return BrainRunResult(task="review", mode=mode, result="ok")

    monkeypatch.setattr(brain_upkeep, "run_daily", _daily_step)
    monkeypatch.setattr(brain_upkeep, "run_proposals", _proposals)
    monkeypatch.setattr(brain_upkeep, "entry_pairs", _owner_pairs)
    monkeypatch.setattr(brain_review, "run_review", _review)
    return steps


def test_the_review_runs_once_after_the_steps_of_all_scopes(daily_steps: DailySteps) -> None:
    """Test first for #11723: one review judges all scopes, so its slots are those of the whole
    run. It gets the pairs of each repository and of the owner scope."""
    result = _daily()

    assert result.exit_code == 0, result.output
    assert daily_steps.order == [
        "acme/one",
        "acme/two",
        f"proposals {OWNER_SCOPE}",
        f"review acme/one acme/two {OWNER_SCOPE}",
    ]
    assert daily_steps.pairs == {
        scope: (f"pair of {scope}",) for scope in ("acme/one", "acme/two", OWNER_SCOPE)
    }


@pytest.mark.parametrize("extra", [(), ("--confirm",)], ids=["plan", "on"])
def test_one_spend_cap_holds_all_steps_of_the_daily_run(
    daily_steps: DailySteps, monkeypatch: pytest.MonkeyPatch, extra: tuple[str, ...]
) -> None:
    """Test first for #11723: the cap of 0.10 USD is the cap of the day in both modes. Each step
    gets the spend of the steps before it, and the review gets the rest."""
    _on(monkeypatch)

    assert _daily(*extra).exit_code == 0

    (cap,) = daily_steps.caps
    assert daily_steps.spent == [0.0, pytest.approx(0.03)]
    assert (cap.limit_usd, cap.spent_usd) == (0.1, pytest.approx(0.06))


def test_a_daily_run_that_fails_leaves_the_review_to_its_retry(daily_steps: DailySteps) -> None:
    """Test first for #11723: the Workflow runs a step with the exit code 75 again, so a run that
    fails pays for no review. The other repository still gets its steps."""
    daily_steps.results["acme/one"] = "tempfail"

    result = _daily()

    assert result.exit_code == CONST_EXIT_TEMPFAIL
    assert daily_steps.order == ["acme/one", "acme/two", f"proposals {OWNER_SCOPE}"]


def test_a_plan_run_writes_its_verdicts_to_the_container_log(
    brain_tier: Any,
    brain_edges: Edges,
    valkey_server: FakeServer,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test first for #11723: the container log holds the stderr of the command, so the verdict
    lines of mode `plan` must be there."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", str(PRIVATE_RULES))
    visibility_of(REPO, lambda: False)
    entry = {
        "schema": 1,
        "rev": "a" * 64,
        "kind": "insight",
        "review_state": "pending_review",
        "gate_private": False,
        "marks": [],
        "title": "Parser drops a row",
        "body": "The parser drops a row that ends with a comma.",
        "scope": REPO,
    }
    store = FakeValkey(server=valkey_server, decode_responses=True)
    store.hset(REPO_REF.valkey_key("brain-entries"), "in-parser", json.dumps(entry))
    model_fake.answer(
        lambda prompt: json.dumps(
            {"case": json.loads(prompt)["case"], "verdict": "publish", "findings": []}
        )
    )

    result = _daily("--confirm")

    assert result.exit_code == 0, result.output
    messages = [json.loads(line)["message"] for line in result.stderr.splitlines()]
    lines = [json.loads(text) for text in messages if text.startswith("{")]
    assert [
        (line["event"], line["mode"], line.get("verdict"))
        for line in lines
        if line["event"].startswith("brain_review")
    ] == [("brain_review", "plan", "publish"), ("brain_review_run", "plan", None)]
