"""The run of the refine review has its own small budget and counts its tool calls (#9194)."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.client.models import AIClientError
from devops_cli.config.constants import (
    CONST_ROADMAP_REFINE_INVESTIGATION_MAX_REQUESTS,
    CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS,
    CONST_ROADMAP_REFINE_JUDGE_MAX_TOOL_CALLS,
)
from devops_cli.roadmap.refine import refine_investigation
from devops_cli.roadmap.refine.refine import CannotBuild
from devops_cli.roadmap.refine.refine_judge import judge
from devops_cli.roadmap.stage.stage_verify import Verification
from devops_cli.roadmap.stores.store import JudgeVerdict
from devops_cli.telemetry.instruments import ROADMAP_TOOL_CALLS_TOTAL
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import result_fields
from tests.support.roadmap_refine import REPO, seed_item
from tests.support.scripted_model import Script, call

pytestmark = pytest.mark.usefixtures("keyring_store")

_CANNOT_BUILD = CannotBuild(reason="Missing helper", evidence="No helper in the code.")


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def _source(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "README.md").write_text("# Project\n", encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.email", "ci@example.com"), ("user.name", "CI")):
        _git(repo, "config", key, value)
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    return repo


def _run_judge(store: InMemoryRoadmapStore, source: Path, script: Script) -> Any:
    item = store.item(seed_item(store, "New", "P1-High"))
    assert item is not None
    return judge(
        lambda: script.model(),
        item,
        "Body.",
        None,
        source,
        unchanged=False,
        repo=REPO,
        cannot_build=_CANNOT_BUILD,
    )


def test_a_judge_that_calls_tools_without_end_stops_at_its_own_limit(
    tmp_path: Path, store: InMemoryRoadmapStore
) -> None:
    """The review stops at the requests of the judge, not at the requests of an investigation,
    and a stopped review approves no item (#9194)."""
    script = Script(call("read_file", path="README.md"))

    with pytest.raises(AIClientError, match="stopped with no verdict"):
        _run_judge(store, _source(tmp_path), script)

    assert 0 < len(script.seen) <= CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS
    assert CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS < CONST_ROADMAP_REFINE_INVESTIGATION_MAX_REQUESTS
    assert CONST_ROADMAP_REFINE_JUDGE_MAX_TOOL_CALLS >= CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS


def test_the_result_line_of_the_judge_counts_its_tool_calls(
    tmp_path: Path,
    store: InMemoryRoadmapStore,
    caplog: pytest.LogCaptureFixture,
    otlp: FakeCollector,
) -> None:
    """A review that makes 2 tool calls logs `tool_calls=2` and counts each call for the toolset
    `judge` of the row refine (#9194)."""
    script = Script(
        call("read_file", path="README.md"),
        call("search_code", pattern="Project"),
        Verification(findings=[]),
    )

    with caplog.at_level(logging.INFO):
        verdict, _ = _run_judge(store, _source(tmp_path), script)

    lines = [line for line in result_fields(caplog) if line["job"] == "refine_judge"]
    points = otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
    counted = {
        attrs["tool"]
        for attrs, value in points
        if attrs["row"] == "refine" and attrs["toolset"] == "judge" and value > 0
    }
    assert (verdict, [line["tool_calls"] for line in lines], counted) == (
        JudgeVerdict.APPROVED,
        ["2"],
        {"read_file", "search_code"},
    )


def test_the_spend_of_the_judge_keeps_its_type_and_stage(
    tmp_path: Path, store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The review runs through `investigate`, and its spend records keep the type `judge`, the
    stage `refine` and the agent name `refine_judge` (#9194, #9215)."""
    built: list[dict[str, Any]] = []
    real = refine_investigation.build_agent

    def _spy(*args: Any, **kwargs: Any) -> Any:
        built.append({key: kwargs.get(key) for key in ("request_type", "stage", "name")})
        return real(*args, **kwargs)

    monkeypatch.setattr(refine_investigation, "build_agent", _spy)

    _run_judge(store, _source(tmp_path), Script(Verification(findings=[])))

    assert built == [{"request_type": "judge", "stage": "refine", "name": "refine_judge"}]
