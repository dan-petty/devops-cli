"""The stage agent is stock `Coder` with the one check of the plan (#6705, #8039).

The agent is one pydantic-ai `Agent`: `LocalWorkspace` at the clone of `prepare` with the
environment of the install of the git hooks, `Coder` with no repository context and no
`delegate_task`, `RequireVerification` with the one check and no exempt path, and `Hooks`. It has
no tool of its own.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic_ai import Agent
from pydantic_ai.capabilities import Hooks, LocalWorkspace
from pydantic_ai.models import Model
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.coder import Coder
from pydantic_ai_harness.repo_context import RepoContext
from pydantic_ai_harness.require_verification import RequireVerification
from pydantic_ai_harness.shell import MAX_FOREGROUND_WAIT, Shell
from pydantic_ai_harness.sub_agents import SubAgents

from devops_cli.ai.spend.ledger import SpendLedger
from devops_cli.roadmap.stage.stage_agent import StageRunLog, build_stage_agent
from tests.support.fakes.clock import ClockFake
from tests.support.model_script import ModelScript, say

CHANGE = "1-the-job-drops-a-comment"
ENV = {"HOME": "/home/scratch", "PRE_COMMIT_HOME": "/cache/pre-commit", "GIT_TERMINAL_PROMPT": "0"}


def _agent(tmp_path: Path, script: ModelScript) -> Agent[None, str]:
    return build_stage_agent(
        script.model(),
        tmp_path / "clone",
        env=ENV,
        instructions="Plan the item.",
        window=200_000,
        log=StageRunLog(),
    )


def _leaves(agent: Agent[None, str]) -> list[Any]:
    found: list[Any] = []
    agent.root_capability.apply(found.append)
    return found


def _verification(tmp_path: Path) -> RequireVerification[None]:
    (tmp_path / "clone").mkdir(exist_ok=True)
    (check,) = [
        leaf
        for leaf in _leaves(_agent(tmp_path, ModelScript(say("done"))))
        if isinstance(leaf, RequireVerification)
    ]
    return check


def test_the_stage_agent_is_coder_on_the_clone_with_the_one_check_and_no_stage_tool(
    tmp_path: Path,
) -> None:
    (tmp_path / "clone").mkdir()
    script = ModelScript(say("done"))
    agent = _agent(tmp_path, script)

    top = list(getattr(agent.root_capability, "capabilities", ()))
    workspaces = [cap for cap in top if isinstance(cap, LocalWorkspace)]
    assert [(Path(w.working_dir), dict(w.env or {})) for w in workspaces] == [
        (tmp_path / "clone", ENV)
    ]
    leaves = _leaves(agent)
    stock_leaves: list[Any] = []
    Coder(repo_context=False, sub_agents=False).apply(stock_leaves.append)
    # The agent holds every part of `Coder`, and its model reports the window of the task, which
    # the threshold of the clearing reads.
    assert {type(leaf) for leaf in stock_leaves} <= {type(leaf) for leaf in leaves}
    assert isinstance(agent.model, Model)
    assert agent.model.context_window == 200_000
    assert not [leaf for leaf in leaves if isinstance(leaf, RepoContext | SubAgents)]
    shells = [leaf for leaf in leaves if isinstance(leaf, Shell)]
    assert [(list(shell.tools), shell.default_timeout) for shell in shells] == [
        (["shell"], MAX_FOREGROUND_WAIT)
    ]
    (check,) = [leaf for leaf in leaves if isinstance(leaf, RequireVerification)]
    assert tuple(check.exempt_paths) == ()
    assert len(check.verification_commands) == 1

    stock = ModelScript(say("done"))
    Agent(
        stock.model(),
        capabilities=[
            LocalWorkspace(tmp_path / "clone"),
            Coder(repo_context=False, sub_agents=False),
        ],
    ).run_sync("go")
    agent.run_sync("go")
    assert script.tools_offered == stock.tools_offered
    assert "delegate_task" not in script.tools_offered[0]


@pytest.mark.parametrize(
    ("command", "counts"),
    [
        pytest.param(f"openspec validate {CHANGE} --strict", True, id="validate"),
        pytest.param(f"npx openspec validate {CHANGE} --strict", True, id="validate-npx"),
        pytest.param("devops openspec check", False, id="openspec-check"),
        pytest.param("openspec validate --help", False, id="probe"),
        pytest.param(f"openspec validate {CHANGE}", False, id="validate-not-strict"),
        pytest.param(f"openspec validate {CHANGE} --strict | tail -5", False, id="piped"),
    ],
)
def test_only_openspec_validate_with_strict_counts_as_the_check(
    tmp_path: Path, command: str, counts: bool
) -> None:
    verification = _verification(tmp_path)

    assert verification._verifies(command) is counts


def _coder_capability_types() -> set[type[Any]]:
    """The types of the capabilities that the `Coder` of the stage agent contributes."""
    leaves: list[Any] = []
    Coder[None](instructions="Go", repo_context=False, sub_agents=False).apply(leaves.append)
    return {type(leaf) for leaf in leaves}


def test_the_stage_agent_lists_the_hooks_after_coder(tmp_path: Path) -> None:
    """The tool call hooks follow `Coder`, so their `after_tool_execute` reads the answer before
    `ToolOutputLimits` cuts it and their wrap reads the answer that the model reads (#9200). A
    hooks capability before `Coder` counts no cut, with no error."""
    (tmp_path / "clone").mkdir()
    top = list(_agent(tmp_path, ModelScript(say("done"))).root_capability.capabilities)

    coder_types = _coder_capability_types()
    hooks_at = next(
        index
        for index, capability in enumerate(top)
        if isinstance(capability, Hooks) and "wrap_tool_execute" in capability._registry
    )
    assert max(index for index, cap in enumerate(top) if type(cap) in coder_types) < hooks_at


def test_build_stage_agent_records_spend_for_each_model_request(
    tmp_path: Path, spend_ledger: SpendLedger
) -> None:
    """`build_stage_agent` writes one `stage` spend record per completed model request (#8894)."""
    import contextlib
    import sqlite3

    clone = tmp_path / "clone"
    clone.mkdir()
    agent = build_stage_agent(
        TestModel(custom_output_text="done", call_tools=[]),
        clone,
        env=ENV,
        instructions="Plan the item.",
        window=200_000,
        log=StageRunLog(),
    )

    agent.run_sync("First request")
    agent.run_sync("Second request")

    with contextlib.closing(sqlite3.connect(spend_ledger.db_path)) as conn:
        rows = conn.execute(
            "SELECT request_type, stage, model FROM ai_spend_records ORDER BY id"
        ).fetchall()
    assert rows == [("agent_run", "stage", "test"), ("agent_run", "stage", "test")]


@pytest.mark.parametrize("refused", [(), (2,)], ids=["answered", "rate-limited"])
def test_stage_agent_runs_a_tool_turn_on_the_gateway_model(
    tmp_path: Path,
    web: Any,
    clock: ClockFake,
    monkeypatch: pytest.MonkeyPatch,
    refused: tuple[int, ...],
) -> None:
    """`build_stage_agent` completes a tool call and reply on `get_task_model('stage')` against
    a fake HTTP gateway (#9853). An HTTP 429 of the request limit after the tool call makes the
    run wait, and its work stays (#11247)."""
    import json

    import httpx2

    from devops_cli.ai import pydantic_ai_bridge
    from devops_cli.ai.client.factory import get_task_model
    from devops_cli.config.settings import Settings
    from tests.support.llm_stream_fakes import as_requested

    clone = tmp_path / "clone"
    clone.mkdir()
    (clone / "note.txt").write_text("hello\n", encoding="utf-8")

    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _settings: "sk-test")
    settings = Settings()
    settings.ai.provider = "gateway"
    settings.ai.gateway_url = "http://example.com:4000/v1"

    replies = [
        {
            "id": "chatcmpl-1",
            "model": "devops-coder",
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "read_file",
                                    "arguments": json.dumps({"path": "note.txt"}),
                                },
                            }
                        ],
                    },
                    "finish_reason": "tool_calls",
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        },
        {
            "id": "chatcmpl-2",
            "model": "devops-coder",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "done"},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 20, "completion_tokens": 2, "total_tokens": 22},
        },
    ]
    calls: list[httpx2.Request] = []
    bodies = iter(replies)

    def serve(request: httpx2.Request) -> httpx2.Response | None:
        if not request.url.path.endswith("/chat/completions"):
            return None
        calls.append(request)
        if len(calls) in refused:
            error = {"error": {"message": "Limit type: requests. Current limit: 120"}}
            return httpx2.Response(429, headers={"retry-after": "60"}, json=error)
        return as_requested(request, httpx2.Response(200, json=next(bodies)))

    web.serve(serve)

    model = get_task_model("stage", settings=settings)
    agent = build_stage_agent(
        model,
        clone,
        env=ENV,
        instructions="Plan the item.",
        window=200_000,
        log=StageRunLog(),
    )

    with Agent.using_sleep(clock.sleep_async):
        result = agent.run_sync("Read note.txt and reply done.")

    assert (result.output, len(calls)) == ("done", 2 + len(refused))
    assert clock.waits == [60.0] * len(refused)
