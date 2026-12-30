"""Tests that the MCP tool `ai_benchmark` takes no server URL and no file path from the calling
model (#2638, #2704)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.lang import ERRORS
from tests.support.fakes.http import WebFake
from tests.support.fakes.mcp_dispatcher import DispatcherFake

BENCHMARK_TOOL_PARAMETERS = [
    "models",
    "provider",
    "benchmark_type",
    "tasks_filter",
    "concurrency",
    "format_type",
    "dry_run",
    "explain",
    "samples",
]
"""The parameters that the MCP tool of `devops ai benchmark` publishes: no `servers`, no `output`,
no `document` and no `code`."""

_LOOPBACK_URL = "http://127.0.0.1:8200/v1/sys/seal-status?x="
_DEFAULT_MODEL_WORD = "SYNTHETIC12193WORD"


def _default_model_url() -> str:
    """A default model that is an HTTP URL with userinfo, from parts (#12193)."""
    return f"https://bob:{_DEFAULT_MODEL_WORD}@example.com:11434"


_GRADE = {
    "accuracy_score": 9.0,
    "security_score": 9.5,
    "completeness_score": 8.0,
    "clarity_score": 9.5,
    "total_score": 36.0,
    "percentage": 90.0,
    "strengths": ["Strong defense"],
    "weaknesses": [],
    "feedback": "Great job",
}


def _graded_chat(request: httpx2.Request) -> httpx2.Response:
    """A canned Ollama chat answer that is a valid peer grade."""
    return httpx2.Response(200, json={"message": {"content": json.dumps(_GRADE)}})


async def _call_benchmark_tool(arguments: dict[str, object]) -> tuple[bool, str]:
    """Call the tool the way an MCP client does: whether the call failed, and its reply."""
    from fastmcp import Client

    from devops_cli.ai.mcp.server import mcp

    async with Client(mcp) as client:
        result = await client.call_tool("ai_benchmark", arguments, raise_on_error=False)
    return bool(result.is_error), "\n".join(getattr(block, "text", "") for block in result.content)


@pytest.mark.usefixtures("keyring_store")
class TestBenchmarkToolTakesNoServerUrlFromTheModel:
    """The MCP tool `ai_benchmark` sends its chat requests to the servers of `ai.ollama_urls`,
    never to a URL that the calling model gives (#2638)."""

    async def test_the_tool_publishes_no_servers_and_no_path_parameter(self) -> None:
        """The schema of the tool holds its own options, no server list and no file path."""
        from fastmcp import Client

        from devops_cli.ai.mcp.server import mcp

        async with Client(mcp) as client:
            tools = await client.list_tools()

        assert {
            tool.name: list(tool.input_schema["properties"])
            for tool in tools
            if tool.name == "ai_benchmark"
        } == {"ai_benchmark": BENCHMARK_TOOL_PARAMETERS}

    async def test_a_servers_argument_is_refused_and_reaches_no_socket(
        self, monkeypatch: pytest.MonkeyPatch, config: Callable[..., Any], web: WebFake
    ) -> None:
        """A call that gives `servers` fails and sends no request.

        On `origin/main` each call dialled `127.0.0.1:8200` and wrote
        `POST /v1/sys/seal-status?x=/api/chat`.
        """
        monkeypatch.setenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", "false")
        config(ai={"provider": "ollama", "ollama_urls": ["http://example.com:11434"]})
        web.serve(_graded_chat)

        failed, reply = await _call_benchmark_tool(
            {"servers": _LOOPBACK_URL, "models": "qwen3:0.6b"}
        )

        assert (
            failed,
            "1. Parameter: `servers`\n   Kind: HALLUCINATED_PARAM\n" in reply,
            web.sent,
        ) == (True, True, [])

    @pytest.mark.parametrize(
        "models",
        [f"qwen3:0.6b@{_LOOPBACK_URL}", f"qwen3:0.6b, other:1b@{_LOOPBACK_URL}"],
        ids=["one entry", "second entry"],
    )
    async def test_a_model_endpoint_is_refused_and_reaches_no_socket(
        self, monkeypatch: pytest.MonkeyPatch, config: Callable[..., Any], models: str, web: WebFake
    ) -> None:
        """A `model@url` entry fails the call and sends no request.

        On `origin/main` each call dialled `127.0.0.1:8200` and wrote
        `POST /v1/sys/seal-status?x=/api/chat`.
        """
        monkeypatch.setenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", "false")
        config(ai={"provider": "ollama", "ollama_urls": ["http://example.com:11434"]})
        web.serve(_graded_chat)

        failed, reply = await _call_benchmark_tool({"models": models})

        assert (
            failed,
            ERRORS.mcp.model_names_endpoint in reply,
            web.sent,
        ) == (
            True,
            True,
            [],
        )

    @pytest.mark.parametrize("option", ["output", "document", "code"])
    async def test_a_path_argument_is_refused_and_touches_no_file_and_no_socket(
        self,
        config: Callable[..., Any],
        tmp_path: Path,
        option: str,
        web: WebFake,
    ) -> None:
        """A call that gives `output`, `document` or `code` fails before the command runs.

        On `origin/main` the call with `output` wrote a report to that path. The call with
        `document` or `code` read the file and sent its text to the model server.
        """
        config(ai={"provider": "ollama", "ollama_urls": ["http://example.com:11434"]})
        web.serve(_graded_chat)
        target = tmp_path / "target"
        target.mkdir()
        (target / "secret.py").write_text("SECRET_MARKER = 1\n")
        value = str(target / "report.json") if option == "output" else str(target)

        failed, reply = await _call_benchmark_tool(
            {"benchmark_type": "embedding", "models": "m1", option: value}
        )

        assert (
            failed,
            f"1. Parameter: `{option}`\n   Kind: HALLUCINATED_PARAM\n" in reply,
            sorted(path.name for path in target.iterdir()),
            web.sent,
        ) == (True, True, ["secret.py"], [])

    async def test_the_tool_hands_the_benchmark_command_to_the_dispatcher(
        self, mcp_dispatcher: DispatcherFake
    ) -> None:
        """With plain model names, the tool hands `ai benchmark` to the dispatcher and returns its
        reply. The servers that the command then posts to, at each egress level, are proven in
        `tests/commands/test_ai_cmd.py`."""
        mcp_dispatcher.answer("m1: total_score 36.0 (90.0%)")

        failed, reply = await _call_benchmark_tool(
            {"models": "m1,m2", "tasks_filter": "sec-ssrf-remediation"}
        )

        assert (failed, "total_score" in reply) == (False, True)
        assert mcp_dispatcher.last.sub_args == (
            "ai",
            "benchmark",
            "--models",
            "m1,m2",
            "--type",
            "auto",
            "--tasks",
            "sec-ssrf-remediation",
            "--concurrency",
            "4",
            "--format",
            "table",
            "--samples",
            "5",
        )

    @pytest.mark.usefixtures("outside_git")
    @pytest.mark.parametrize(
        ("option", "value"),
        [
            ("--servers", "http://example.com:11435"),
            ("--models", "m1@http://example.com:11435"),
        ],
        ids=["servers", "model endpoint"],
    )
    def test_the_command_runs_on_the_server_that_a_person_types(
        self,
        config: Callable[..., Any],
        cli: Callable[..., Any],
        option: str,
        value: str,
        web: WebFake,
    ) -> None:
        """A person types the URL, and no model gives it, so the command posts to that host."""
        config(ai={"provider": "ollama", "ollama_urls": ["http://example.org:11434"]})
        web.serve(_graded_chat)
        arguments = ["ai", "benchmark", "--tasks", "sec-ssrf-remediation", option, value]
        if option == "--servers":
            arguments += ["--models", "m1"]

        result = cli(*arguments)

        assert (
            result.exit_code,
            {f"{request.url.host}:{request.url.port}" for request in web.sent},
        ) == (0, {"example.com:11435"})


@pytest.mark.usefixtures("keyring_store")
class TestBenchmarkToolRefusesAnUnsafeDefaultModel:
    """The tool `ai_benchmark` refuses an unsafe default model of `ai.model` when a call gives
    no `models` value (#12193)."""

    async def test_an_unsafe_default_model_is_refused_and_reaches_no_socket(
        self, config: Callable[..., Any], web: WebFake
    ) -> None:
        """A call with no `models` value fails and sends no request when `ai.model` is a URL."""
        config(ai={"provider": "ollama", "model": _default_model_url()})
        web.serve(_graded_chat)

        failed, reply = await _call_benchmark_tool({})

        assert (
            failed,
            "ai.model" in reply,
            _DEFAULT_MODEL_WORD in reply,
            "bob" in reply,
            web.sent,
        ) == (True, True, False, False, [])

    @pytest.mark.parametrize("models", [" ", ","])
    async def test_a_blank_models_value_refuses_an_unsafe_default_model(
        self, config: Callable[..., Any], models: str, web: WebFake
    ) -> None:
        """A blank `models` value fails and sends no request when `ai.model` is a URL."""
        config(ai={"provider": "ollama", "model": _default_model_url()})
        web.serve(_graded_chat)

        failed, reply = await _call_benchmark_tool({"models": models})

        assert (
            failed,
            "ai.model" in reply,
            _DEFAULT_MODEL_WORD in reply,
            "bob" in reply,
            web.sent,
        ) == (True, True, False, False, [])

    async def test_explain_with_an_unsafe_default_model_is_not_refused(
        self, config: Callable[..., Any], mcp_dispatcher: DispatcherFake
    ) -> None:
        """The tool sends an explain call to the command, which returns before reading ai.model."""
        config(ai={"provider": "ollama", "model": _default_model_url()})
        mcp_dispatcher.answer("explanation")

        failed, reply = await _call_benchmark_tool({"explain": True})

        assert (failed, "explanation" in reply) == (False, True)


@pytest.mark.usefixtures("keyring_store")
class TestBenchmarkToolPublishesPlainModelNames:
    """The `models` description in the schema of `ai_benchmark` names plain models, because the
    tool refuses a `model@url` (#2743)."""

    async def test_the_published_description_gives_an_example_that_the_tool_accepts(self) -> None:
        """The description holds no `model@url` and no key rule, and its example passes the check
        of the tool for a model endpoint.

        On `origin/main` the description quoted `llama3.1:8b@http://gpu2:11434`.
        """
        from fastmcp import Client

        from devops_cli.ai.mcp.generator import _check_model_endpoints
        from devops_cli.ai.mcp.server import mcp

        async with Client(mcp) as client:
            tools = await client.list_tools()
        text = next(t for t in tools if t.name == "ai_benchmark").input_schema["properties"][
            "models"
        ]["description"]
        quoted = re.search(r"'([^']+)'", text)

        assert quoted is not None
        assert [word for word in ("@", "api_base_url", "gateway_url", "key") if word in text] == []
        _check_model_endpoints(("ai", "benchmark"), {"models": quoted.group(1)})
