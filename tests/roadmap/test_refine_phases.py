"""Tests for the five-phase refine unit (`prepare`, `agent`, `read`, `judge`, `publish`) (#10265)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from devops_cli.exceptions.roadmap import PhaseOutputError, RoadmapImplementError
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.refine.refine_phases import (
    REFINE_INPUT_FILE,
    REFINE_JUDGE_FILE,
    REFINE_PROPOSAL_FILE,
    REFINE_READ_FILE,
    REFINE_STATE_FILE,
    RefineAgentOutput,
    RefineJudgeOutput,
    RefinePrepareInput,
    RefineReadOutput,
    RefineWriteKind,
    RefineWriteOp,
    run_agent_phase,
    run_judge_phase,
    run_prepare_phase,
    run_refine_phases,
)
from tests.support.paths import REPO_ROOT

REPO = "example-org/project"
ITEM = 42


def test_five_phases_run_in_order_with_typed_files(tmp_path: Path) -> None:
    folders = RunFolders(tmp_path / "run")
    order: list[str] = []
    applied: list[RefineWriteOp] = []

    def read_context() -> tuple[RefinePrepareInput, str]:
        order.append("prepare")
        return (
            RefinePrepareInput(repo=REPO, item=ITEM, title="feat: test", body="Issue body"),
            "abc123",
        )

    def propose(inp: RefinePrepareInput) -> RefineAgentOutput:
        order.append("agent")
        assert inp.item == ITEM
        return RefineAgentOutput(item=inp.item, status="proposed")

    def read_deps(state: Any, proposal: RefineAgentOutput) -> RefineReadOutput:
        order.append("read")
        assert state.item == ITEM
        assert proposal.item == ITEM
        return RefineReadOutput(item=ITEM, open_dependencies=(), ready_for_judge=True)

    def judge(
        inp: RefinePrepareInput, proposal: RefineAgentOutput, read_out: RefineReadOutput
    ) -> RefineJudgeOutput:
        order.append("judge")
        assert inp.item == proposal.item == read_out.item == ITEM
        return RefineJudgeOutput(
            item=ITEM,
            approved=True,
            verdict="approved",
            writes=(
                RefineWriteOp(
                    item=ITEM,
                    kind=RefineWriteKind.COMMENT,
                    payload={"body": "Ready"},
                ),
            ),
        )

    res = run_refine_phases(
        folders,
        repo=REPO,
        item=ITEM,
        read_context=read_context,
        propose_fn=propose,
        read_deps_fn=read_deps,
        judge_fn=judge,
        apply_op_fn=applied.append,
        declared_writes=(RefineWriteKind.COMMENT, RefineWriteKind.RESULT_SECTION),
    )

    assert order == ["prepare", "agent", "read", "judge"]
    assert res.item == ITEM
    assert len(applied) == 1
    assert applied[0].kind is RefineWriteKind.COMMENT
    assert (folders.work / REFINE_INPUT_FILE).is_file()
    assert (folders.state / REFINE_STATE_FILE).is_file()
    assert (folders.out / REFINE_PROPOSAL_FILE).is_file()
    assert (folders.work / REFINE_READ_FILE).is_file()
    assert (folders.out / REFINE_JUDGE_FILE).is_file()


@pytest.mark.parametrize(
    "env_var",
    ["DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "GH_TOKEN", "GITHUB_TOKEN"],
)
def test_agent_and_judge_stop_before_model_call_with_github_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, env_var: str
) -> None:
    folders = RunFolders(tmp_path / "run")
    run_prepare_phase(
        folders,
        repo=REPO,
        item=ITEM,
        read_context=lambda: (
            RefinePrepareInput(repo=REPO, item=ITEM, title="feat: t", body="b"),
            "hash",
        ),
    )
    monkeypatch.setenv(env_var, "dummy-token-value")
    calls = 0

    def spy_propose(inp: RefinePrepareInput) -> RefineAgentOutput:
        nonlocal calls
        calls += 1
        return RefineAgentOutput(item=inp.item)

    with pytest.raises(RoadmapImplementError, match=env_var):
        run_agent_phase(folders, propose_fn=spy_propose)
    assert calls == 0

    def spy_judge(
        inp: RefinePrepareInput, _p: RefineAgentOutput, _r: RefineReadOutput
    ) -> RefineJudgeOutput:
        nonlocal calls
        calls += 1
        return RefineJudgeOutput(item=inp.item)

    with pytest.raises(RoadmapImplementError, match=env_var):
        run_judge_phase(folders, judge_fn=spy_judge)
    assert calls == 0


def test_agent_phase_makes_no_github_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    gh_calls: list[str] = []
    from devops_cli.github import session as gh_session

    monkeypatch.setattr(
        gh_session,
        "get_github_session",
        lambda: gh_calls.append("called") or (_ for _ in ()).throw(AssertionError("GitHub called")),
    )
    folders = RunFolders(tmp_path / "run")
    run_prepare_phase(
        folders,
        repo=REPO,
        item=ITEM,
        read_context=lambda: (
            RefinePrepareInput(repo=REPO, item=ITEM, title="feat: t", body="b"),
            "hash",
        ),
    )
    out = run_agent_phase(folders, propose_fn=lambda inp: RefineAgentOutput(item=inp.item))
    assert out.item == ITEM
    assert gh_calls == []


def test_publish_refuses_other_item_or_undeclared_write_kind(tmp_path: Path) -> None:
    folders_other = RunFolders(tmp_path / "other")
    applied: list[RefineWriteOp] = []
    with pytest.raises(PhaseOutputError, match="item 999"):
        run_refine_phases(
            folders_other,
            repo=REPO,
            item=ITEM,
            read_context=lambda: (
                RefinePrepareInput(repo=REPO, item=ITEM, title="feat: t", body="b"),
                "hash",
            ),
            propose_fn=lambda inp: RefineAgentOutput(item=inp.item),
            read_deps_fn=lambda state, _p: RefineReadOutput(item=state.item, ready_for_judge=True),
            judge_fn=lambda inp, _p, _r: RefineJudgeOutput(
                item=inp.item,
                approved=True,
                verdict="approved",
                writes=(RefineWriteOp(item=999, kind=RefineWriteKind.COMMENT, payload={}),),
            ),
            declared_writes=(RefineWriteKind.COMMENT,),
            apply_op_fn=applied.append,
        )
    assert applied == []

    folders_kind = RunFolders(tmp_path / "kind")
    with pytest.raises(PhaseOutputError, match="undeclared write kind"):
        run_refine_phases(
            folders_kind,
            repo=REPO,
            item=ITEM,
            read_context=lambda: (
                RefinePrepareInput(repo=REPO, item=ITEM, title="feat: t", body="b"),
                "hash",
            ),
            propose_fn=lambda inp: RefineAgentOutput(item=inp.item),
            read_deps_fn=lambda state, _p: RefineReadOutput(item=state.item, ready_for_judge=True),
            judge_fn=lambda inp, _p, _r: RefineJudgeOutput(
                item=inp.item,
                approved=True,
                verdict="approved",
                writes=(RefineWriteOp(item=ITEM, kind=RefineWriteKind.LABEL, payload={}),),
            ),
            declared_writes=(RefineWriteKind.COMMENT,),
            apply_op_fn=applied.append,
        )
    assert applied == []


def test_workflowtemplate_has_five_ordered_phases_with_isolated_model_containers() -> None:
    wt = yaml.safe_load(
        (REPO_ROOT / "k8s/devops/workflowtemplate-roadmap-refine.yaml").read_text(encoding="utf-8")
    )
    tmpl = wt["spec"]["templates"][0]
    inits = tmpl["initContainers"]
    main = tmpl["container"]
    assert [c["name"] for c in inits] + [main["name"]] == [
        "prepare",
        "agent",
        "read",
        "judge",
        "publish",
    ]
    for model_container in (inits[1], inits[3]):
        assert model_container["name"] in ("agent", "judge")
        assert "envFrom" not in model_container
        value_from_envs = [e for e in model_container["env"] if "valueFrom" in e]
        assert len(value_from_envs) == 1
        assert value_from_envs[0]["name"] == "DEVOPS_CLI_AI_API_KEY"
        assert value_from_envs[0]["valueFrom"]["secretKeyRef"]["name"] == "devops-jobs-llm-key"
        assert value_from_envs[0]["valueFrom"]["secretKeyRef"]["key"] == "api-key"
        mount_names = {m["name"] for m in model_container["volumeMounts"]}
        assert "state" not in mount_names


def test_run_refine_phase_cli_dispatch_and_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    from devops_cli.commands import roadmap_jobs
    from devops_cli.core.cli import new_typer
    from devops_cli.roadmap.refine.refine_phases import serialize_refined_item

    for var in ("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(var, raising=False)

    app = new_typer()
    app.command("refine")(roadmap_jobs.refine_cmd)
    runner = CliRunner()
    work = tmp_path / "run"

    # Missing companion flag
    assert (
        runner.invoke(app, ["--repo", REPO, "--job-item", "42", "--phase", "agent"]).exit_code != 0
    )
    assert (
        runner.invoke(app, ["--repo", REPO, "--phase", "agent", "--work", str(work)]).exit_code != 0
    )
    assert (
        runner.invoke(
            app, ["--repo", REPO, "--job-item", "42", "--phase", "bogus", "--work", str(work)]
        ).exit_code
        != 0
    )

    class _FakeStore:
        def read_issue_body(self, number: int) -> str:
            assert number == ITEM
            return "Issue body"

    monkeypatch.setattr(roadmap_jobs, "_open_store", lambda _repo: (None, _FakeStore()))

    for ph in ("prepare", "agent", "read", "judge", "publish"):
        res = runner.invoke(
            app,
            [
                "--repo",
                REPO,
                "--job-item",
                str(ITEM),
                "--phase",
                ph,
                "--work",
                str(work),
            ],
        )
        assert res.exit_code == 0, f"{ph}: {res.output}"

    # Exercise serialize_refined_item helper
    from types import SimpleNamespace

    summary = serialize_refined_item(
        SimpleNamespace(
            item=SimpleNamespace(number=ITEM, title="feat: t"),
            next_step=SimpleNamespace(value="ready"),
            proposal=None,
        )  # type: ignore[arg-type]
    )
    assert summary == {
        "number": ITEM,
        "title": "feat: t",
        "next_step": "ready",
        "has_proposal": False,
    }
