"""Unit and integration test suite for local model prewarming and VRAM eviction."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake
    from tests.support.fakes.otlp import FakeCollector

import httpx2
import pytest

from devops_cli.ai.client.ollama import OllamaProviderMixin
from devops_cli.ai.endpoints import resolve_prewarm_urls
from devops_cli.commands.ai import render_prewarm_results
from devops_cli.config.settings import AIConfig
from devops_cli.exceptions import ValidationError
from devops_cli.telemetry.instruments import AI_PREWARMS_TOTAL
from tests.support.fakes.http import WebFake


class DummyOllamaProvider(OllamaProviderMixin):
    """Dummy provider implementation for isolating OllamaProviderMixin methods."""

    def __init__(self, config: AIConfig) -> None:
        self._config = config

    def _validate_base_url(self, base_url: str, purpose: str = "API") -> str:
        return base_url.rstrip("/")

    def _request_timeout(self) -> httpx2.Timeout:
        return httpx2.Timeout(5.0)


class TestOllamaProviderPrewarm:
    """Test suite for OllamaProviderMixin prewarm and VRAM eviction methods."""

    def test_preload_single_ollama_url_succeeds(self) -> None:
        """Verify successful single-node prewarm dispatches to /api/generate with 200."""
        config = AIConfig(provider="ollama", model="gemma4:26b")
        provider = DummyOllamaProvider(config)

        mock_http = MagicMock()
        mock_http.post.return_value = MagicMock(status_code=200)
        with patch.object(type(provider), "_shared_client", return_value=mock_http):
            url, ok = provider._preload_single_ollama_url(
                "http://example.com:11434",
                model="gemma4:26b",
                keep_alive="1h",
            )
            assert (url, ok) == ("http://example.com:11434", True)

            # The timeout is now a per-request argument: the client is shared, so it
            # cannot carry one caller's timeout.
            assert mock_http.post.call_args.args == ("http://example.com:11434/api/generate",)
            assert mock_http.post.call_args.kwargs["json"] == {
                "model": "gemma4:26b",
                "prompt": "",
                "keep_alive": "1h",
            }

    def test_preload_single_ollama_url_reports_error(self) -> None:
        """Verify failing status code or connection exception returns ok=False."""
        config = AIConfig(provider="ollama", model="gemma4:26b")
        provider = DummyOllamaProvider(config)

        mock_http = MagicMock()
        mock_http.post.side_effect = ConnectionError("Connection refused")
        with patch.object(type(provider), "_shared_client", return_value=mock_http):
            url, ok = provider._preload_single_ollama_url(
                "http://example.com:11434",
                model="gemma4:26b",
                keep_alive="1h",
            )
            assert (url, ok) == ("http://example.com:11434", False)

    def test_preload_single_ollama_url_eviction_payload(self) -> None:
        """Verify VRAM eviction payload sends keep_alive=0 to /api/generate."""
        config = AIConfig(provider="ollama", model="gemma4:26b")
        provider = DummyOllamaProvider(config)

        mock_http = MagicMock()
        mock_http.post.return_value = MagicMock(status_code=200)
        with patch.object(type(provider), "_shared_client", return_value=mock_http):
            url, ok = provider._preload_single_ollama_url(
                "http://example.com:11434",
                model="qwen2.5-coder:7b",
                keep_alive=0,
            )
            assert (url, ok) == ("http://example.com:11434", True)
            # The timeout is now a per-request argument: the client is shared, so it
            # cannot carry one caller's timeout.
            assert mock_http.post.call_args.args == ("http://example.com:11434/api/generate",)
            assert mock_http.post.call_args.kwargs["json"] == {
                "model": "qwen2.5-coder:7b",
                "prompt": "",
                "keep_alive": 0,
            }

    def test_execute_preload_all_and_callback(self) -> None:
        """Verify concurrent multi-node prewarm execution and on_complete callback dispatch."""
        config = AIConfig(
            provider="ollama",
            model="gemma4:26b",
            ollama_urls=["http://localhost:11434", "http://example.com:11434"],
        )
        provider = DummyOllamaProvider(config)
        callback_results: dict[str, bool] = {}

        def record_callback(res: dict[str, bool]) -> None:
            callback_results.update(res)

        with patch.object(
            provider,
            "_preload_single_ollama_url",
            side_effect=[("http://localhost:11434", True), ("http://example.com:11434", True)],
        ):
            results = provider._execute_preload_all(
                ["http://localhost:11434", "http://example.com:11434"],
                on_complete=record_callback,
                model="gemma4:26b",
                keep_alive="1h",
            )
            expected = {"http://localhost:11434": True, "http://example.com:11434": True}
            assert (results, callback_results) == (expected, expected)

    def test_execute_preload_all_callback_failure_handled(self) -> None:
        """Verify exception raised in on_complete callback is caught and logged."""
        config = AIConfig(provider="ollama", model="gemma4:26b")
        provider = DummyOllamaProvider(config)

        def bad_callback(_: dict[str, bool]) -> None:
            raise RuntimeError("Callback crashed")

        with patch.object(
            provider,
            "_preload_single_ollama_url",
            return_value=("http://localhost:11434", True),
        ):
            results = provider._execute_preload_all(
                ["http://localhost:11434"],
                on_complete=bad_callback,
                model="gemma4:26b",
                keep_alive="1h",
            )
            assert results == {"http://localhost:11434": True}

    def test_preload_models_provider_guard(self) -> None:
        """Verify preload_models exits early when provider is not ollama or urls are empty."""
        non_ollama = DummyOllamaProvider(AIConfig(provider="openai", model="gpt-4o"))
        provider = DummyOllamaProvider(AIConfig(provider="ollama", model="gemma4:26b"))

        res_provider = non_ollama.preload_models()
        res_urls = provider.preload_models(urls=[])
        assert (res_provider, res_urls) == ({}, {})

    def test_preload_models_non_blocking_starts_thread(self) -> None:
        """Verify non-blocking preload launches daemon background thread and returns immediately."""
        config = AIConfig(
            provider="ollama",
            model="gemma4:26b",
            ollama_urls=["http://localhost:11434"],
        )
        provider = DummyOllamaProvider(config)

        with patch("threading.Thread") as mock_thread_cls:
            mock_thread = MagicMock()
            mock_thread_cls.return_value = mock_thread

            res = provider.preload_models(blocking=False)
            assert res == {}
            assert (mock_thread_cls.called, mock_thread.start.called) == (True, True)


class TestCLIPrewarmHelpers:
    """Test suite for URL resolution and output rendering helpers."""

    def test_resolve_prewarm_urls(self) -> None:
        """Verify URL resolution logic across explicit overrides and all-nodes flags."""
        configured = ["http://localhost:11434", "http://example.com:11434"]

        res_override = resolve_prewarm_urls("http://example.com:11434", True, configured)
        res_all = resolve_prewarm_urls(None, True, configured)
        res_single = resolve_prewarm_urls(None, False, configured)
        res_empty = resolve_prewarm_urls(None, False, [])

        assert (res_override, res_all, res_single, res_empty) == (
            ["http://example.com:11434"],
            configured,
            ["http://localhost:11434"],
            [],
        )

    def test_render_prewarm_results_console_and_json(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Verify console and JSON formatting for prewarm and eviction results."""
        results = {"http://localhost:11434": True, "http://example.com:11434": False}

        json_success = render_prewarm_results(
            results=results,
            model="gemma4:26b",
            keep_alive="1h",
            is_evict=False,
            json_output=True,
        )
        assert json_success is False
        captured = capsys.readouterr()
        written = json.loads(captured.out)
        assert (written["action"], written["model"], written["success"]) == (
            "prewarming",
            "gemma4:26b",
            False,
        )

        console_success = render_prewarm_results(
            results={"http://localhost:11434": True},
            model="gemma4:26b",
            keep_alive="1h",
            is_evict=False,
            json_output=False,
        )
        assert console_success is True
        captured_console = capsys.readouterr()
        assert (
            "Prewarming model" in captured_console.out,
            "confirmed HTTP 200" in captured_console.out,
        ) == (True, True)


class TestCLIPrewarmCommand:
    """Test suite for 'devops ai prewarm' CLI command."""

    def test_cli_prewarm_success_default_args(
        self, cli: Callable[..., Any], model_fake: ModelFake
    ) -> None:
        """Verify devops ai prewarm succeeds with default configured model and urls."""
        result = cli("ai", "prewarm")

        assert result.exit_code == 0
        assert "prewarmed into VRAM" in result.stdout
        assert "confirmed HTTP 200" in result.stdout

    def test_cli_prewarm_evict_and_json_flag(
        self, cli: Callable[..., Any], model_fake: ModelFake
    ) -> None:
        """Verify devops ai prewarm --evict --json passes keep_alive=0 and emits structured json."""
        result = cli("ai", "prewarm", "--evict", "--json")

        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        assert (payload["action"], payload["keep_alive"], payload["success"]) == (
            "eviction",
            0,
            True,
        )

    def test_cli_prewarm_keep_alive_minus_one_sends_numeric_value(
        self, cli: Callable[..., Any], config: Callable[..., Any], model_fake: ModelFake
    ) -> None:
        """`devops ai prewarm --keep-alive -1` sends integer `-1` to servers and dry-run plan."""
        config(
            ai={
                "provider": "ollama",
                "ollama_urls": ["http://example.com:11434", "http://example.org:11434"],
            }
        )
        model_fake.set_preload_results(
            {"http://example.com:11434": True, "http://example.org:11434": True}
        )

        dry = cli("ai", "prewarm", "--keep-alive", "-1", "--dry-run", "--format", "json")
        assert dry.exit_code == 0, dry.output
        dry_requests = json.loads(dry.stdout)["requests"]
        assert len(dry_requests) == 2
        for req in dry_requests:
            payload = json.loads(req["stdin"])
            assert payload["keep_alive"] == -1
            assert type(payload["keep_alive"]) is int

        res = cli("ai", "prewarm", "--keep-alive", "-1")
        assert res.exit_code == 0, res.output
        assert model_fake.preload_calls[-1]["keep_alive"] == -1
        assert type(model_fake.preload_calls[-1]["keep_alive"]) is int

    def test_cli_prewarm_failure_exits_code_1(
        self, cli: Callable[..., Any], model_fake: ModelFake
    ) -> None:
        """Verify devops ai prewarm exits with code 1 when node prewarming fails."""
        model_fake.set_preload_results({"http://localhost:11434": False})
        result = cli("ai", "prewarm")

        assert result.exit_code == 1
        assert "request failed or timed out" in (result.stdout + result.stderr)

    def test_cli_prewarm_single_node_flag(
        self, cli: Callable[..., Any], model_fake: ModelFake
    ) -> None:
        """Verify devops ai prewarm --single-node targets only primary node."""
        result = cli("ai", "prewarm", "--single-node")

        assert result.exit_code == 0
        assert model_fake.preload_calls[-1]["urls"] == ["http://localhost:11434"]

    @pytest.mark.parametrize(
        ("node_ok", "exit_code", "outcome"), [(True, 0, "ok"), (False, 1, "failed")]
    )
    def test_a_prewarm_run_counts_once_by_model_evict_and_outcome(
        self,
        cli: Callable[..., Any],
        model_fake: ModelFake,
        otlp: FakeCollector,
        node_ok: bool,
        exit_code: int,
        outcome: str,
    ) -> None:
        """Verify devops ai prewarm counts its run one time, by model, evict and outcome."""
        model_fake.set_preload_results({"http://localhost:11434": node_ok})
        model_fake.set_available_models(["gemma4:26b"])

        result = cli("ai", "prewarm", "--model", "gemma4:26b", "--single-node")

        assert (result.exit_code, otlp.points(AI_PREWARMS_TOTAL.name)) == (
            exit_code,
            [({"model": "gemma4:26b", "evict": "false", "outcome": outcome}, 1.0)],
        )


class TestFastMCPPrewarmTool:
    """Test suite for FastMCP ai_prewarm tool."""

    def test_ai_prewarm_tool_dispatch(self, model_fake: ModelFake) -> None:
        """Verify ai_prewarm tool invokes devops ai prewarm with safe arguments."""
        from devops_cli.ai.mcp.server import ai_prewarm

        res = ai_prewarm(
            model="qwen2.5-coder:7b",
            keep_alive="24h",
            evict=True,
            all_nodes=True,
        )
        assert ("qwen2.5-coder:7b" in res, "evict" in res.lower()) == (True, True)

    def test_ai_prewarm_tool_flag_injection_rejected(self) -> None:
        """Verify ai_prewarm rejects hyphen-prefixed model or keep-alive argument."""
        from devops_cli.ai.mcp.server import ai_prewarm

        with pytest.raises(ValidationError) as raised:
            ai_prewarm(model="--injected-flag")
        assert raised.value.error_code == "VALIDATION_ERROR"

        with pytest.raises(ValidationError) as raised:
            ai_prewarm(keep_alive="--bad-duration")
        assert raised.value.error_code == "VALIDATION_ERROR"


PREWARM_TOOL_PARAMETERS = [
    "model",
    "keep_alive",
    "all_nodes",
    "evict",
    "output_format",
    "json_output",
]
"""The parameters that the MCP tool of `devops ai prewarm` publishes: no URL."""


def _prewarm_ok(request: httpx2.Request) -> httpx2.Response:
    """The answer of an Ollama server to a prewarm request."""
    return httpx2.Response(200, json={})


async def _call_prewarm_tool(arguments: dict[str, object]) -> tuple[bool, str]:
    """Call the tool the way an MCP client does: whether the call failed, and its reply."""
    from fastmcp import Client

    from devops_cli.ai.mcp.server import mcp

    async with Client(mcp) as client:
        result = await client.call_tool("ai_prewarm", arguments, raise_on_error=False)
    return bool(result.is_error), "\n".join(getattr(block, "text", "") for block in result.content)


@pytest.mark.usefixtures("keyring_store")
class TestPrewarmToolTakesNoUrlFromTheModel:
    """The MCP tool `ai_prewarm` posts to the servers of `ai.ollama_urls`, never to a URL that the
    calling model gives (#2637)."""

    async def test_the_tool_publishes_no_url_parameter(self) -> None:
        """The schema of the tool holds its own options and no URL."""
        from fastmcp import Client

        from devops_cli.ai.mcp.server import mcp

        async with Client(mcp) as client:
            tools = await client.list_tools()

        assert {
            tool.name: list(tool.input_schema["properties"])
            for tool in tools
            if tool.name == "ai_prewarm"
        } == {"ai_prewarm": PREWARM_TOOL_PARAMETERS}

    async def test_a_url_argument_is_refused_and_reaches_no_socket(
        self, monkeypatch: pytest.MonkeyPatch, config: Callable[..., Any], web: WebFake
    ) -> None:
        """A call that gives a URL fails and sends no request.

        On `origin/main` the client dialled `127.0.0.1:8200` with no flag and wrote
        `POST /v1/sys/seal-status?x=/api/generate`, and the tool replied "confirmed HTTP 200".
        """
        monkeypatch.setenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", "false")
        config(ai={"provider": "ollama", "ollama_urls": ["http://example.com:11434"]})
        web.serve(_prewarm_ok)

        failed, reply = await _call_prewarm_tool(
            {"url": "http://127.0.0.1:8200/v1/sys/seal-status?x="}
        )

        assert (
            failed,
            "1. Parameter: `url`\n   Kind: HALLUCINATED_PARAM\n" in reply,
            web.sent,
        ) == (True, True, [])

    async def test_the_tool_prewarms_each_configured_server(
        self, config: Callable[..., Any], web: WebFake
    ) -> None:
        """With no URL, the tool posts the model and the keep-alive value to every configured server."""
        config(
            ai={
                "provider": "ollama",
                "model": "gemma4:26b",
                "ollama_urls": ["http://example.com:11434", "http://example.org:11434"],
            }
        )
        web.serve(_prewarm_ok)

        failed, reply = await _call_prewarm_tool({"keep_alive": "24h"})

        post_sent = [request for request in web.sent if request.method == "POST"]
        post_recorded = [request for request in web.recorded if request.method == "POST"]

        assert (
            failed,
            sorted(f"{request.url.host}:{request.url.port}" for request in post_sent),
            [(request.method, request.url.path) for request in post_sent],
            [request.json for request in post_recorded],
            reply.count("confirmed HTTP 200 (keep_alive=24h)"),
        ) == (
            False,
            ["example.com:11434", "example.org:11434"],
            [("POST", "/api/generate")] * 2,
            [{"model": "gemma4:26b", "prompt": "", "keep_alive": "24h"}] * 2,
            2,
        )

    @pytest.mark.parametrize(
        ("address", "flag", "dialled"),
        [
            ("127.0.0.1", False, True),
            ("192.0.2.10", False, False),
            ("192.0.2.10", True, True),
        ],
        ids=["loopback without the flag", "private without the flag", "private with the flag"],
    )
    async def test_the_tool_dials_the_configured_server_at_the_configured_level(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config: Callable[..., Any],
        address: str,
        flag: bool,
        dialled: bool,
        web: WebFake,
    ) -> None:
        """Loopback, and private addresses with `ai.allow_private_network`, as for the CLI.

        The floor sets the flag with its environment variable, which outranks the config file, so
        the test sets the variable.
        """
        monkeypatch.setenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", str(flag).lower())
        config(ai={"provider": "ollama", "ollama_urls": [f"http://{address}:11434"]})
        web.serve(_prewarm_ok)

        await _call_prewarm_tool({})

        assert {str(request.url) for request in web.sent if request.method == "POST"} == (
            {f"http://{address}:11434/api/generate"} if dialled else set()
        )

    def test_the_url_option_of_the_command_prewarms_the_host_that_a_person_types(
        self,
        config: Callable[..., Any],
        cli: Callable[..., Any],
        web: WebFake,
    ) -> None:
        """A person types `--url`, and no model gives it, so the command posts to that host."""
        config(ai={"provider": "ollama", "ollama_urls": ["http://example.org:11434"]})
        web.serve(_prewarm_ok)

        result = cli("ai", "prewarm", "--url", "http://example.com:11434")

        assert (
            result.exit_code,
            [
                f"{request.url.host}:{request.url.port}"
                for request in web.sent
                if request.method == "POST"
            ],
        ) == (0, ["example.com:11434"])


_SERVER_URL_WITH_SECRETS = "http://FAKE-2676-user@example.com:11434/?x=FAKE-2676-query"
_SECRET_TEXT = ("FAKE-2676-user", "FAKE-2676-query", "http://")


@pytest.mark.usefixtures("keyring_store")
class TestPrewarmNamesEachServerByHostAndPort:
    """A reply names a server as `host[:port]`, never as the URL in `ai.ollama_urls` (#2676)."""

    @pytest.fixture
    def served(self, config: Callable[..., Any], web: WebFake) -> None:
        """One configured server whose URL holds a user name and a query value, and a 200 reply."""
        config(ai={"provider": "ollama", "ollama_urls": [_SERVER_URL_WITH_SECRETS]})
        web.serve(_prewarm_ok)

    @pytest.mark.usefixtures("served")
    @pytest.mark.parametrize("json_output", [False, True], ids=["table", "json"])
    async def test_the_tool_reply_shows_no_url_text(self, json_output: bool) -> None:
        """The reply of `ai_prewarm` holds `example.com:11434` and none of the URL text."""
        failed, reply = await _call_prewarm_tool({"json_output": json_output})

        assert (
            failed,
            "example.com:11434" in reply,
            [text for text in _SECRET_TEXT if text in reply],
        ) == (False, True, [])

    @pytest.mark.usefixtures("served")
    def test_the_json_nodes_are_keyed_by_host_and_port(self, cli: Callable[..., Any]) -> None:
        """`devops ai prewarm --json` keys `nodes` by `host:port`."""
        result = cli("ai", "prewarm", "--json")

        assert (result.exit_code, json.loads(result.output)["nodes"]) == (
            0,
            {"example.com:11434": True},
        )

    @pytest.mark.parametrize(
        ("nodes", "outcome"),
        [
            ({"http://u@example.com:1/?a=b": True, "http://example.com:1/c": False}, "failed"),
            ({"http://u@example.com:1/?a=b": True, "http://example.com:1/c": True}, "ok"),
        ],
        ids=["one failed", "both ok"],
    )
    def test_two_urls_of_one_server_make_one_node_that_holds_an_error(
        self,
        cli: Callable[..., Any],
        model_fake: ModelFake,
        nodes: dict[str, bool],
        outcome: str,
    ) -> None:
        """Two URLs with one host and port show as one node, which is ok only if both are ok."""
        model_fake.set_preload_results(nodes)

        result = cli("ai", "prewarm", "--json")

        assert (result.exit_code, json.loads(result.output)["nodes"]) == (
            0 if outcome == "ok" else 1,
            {"example.com:1": outcome == "ok"},
        )


class TestPrewarmCounterModelLabel:
    """The label `model` of `devops_cli_ai_prewarms_total` is short and holds only safe characters,
    because the calling model sets it (#2676)."""

    @pytest.mark.parametrize(
        ("model", "label"),
        [
            ("gemma4:26b", "gemma4:26b"),
            ("hf.co/org/repo:Q4_K_M", "hf.co/org/repo:Q4_K_M"),
            ("my/model`@v2`.0!beta", "my/model__v2_.0_beta"),
            ("name\nwith line\tbreaks", "name_with_line_breaks"),
            ("m" * 300, "m" * 128),
        ],
        ids=["tag", "registry path", "symbols", "control characters", "long"],
    )
    def test_the_label_is_bounded(
        self,
        cli: Callable[..., Any],
        model_fake: ModelFake,
        otlp: FakeCollector,
        model: str,
        label: str,
    ) -> None:
        """The counter holds the model as a label of safe characters and at most 128 of them."""
        model_fake.set_available_models([model])
        result = cli("ai", "prewarm", "--model", model, "--single-node")

        (span,) = [s for s in otlp.spans if s.name == "ai.prewarm"]
        assert (
            result.exit_code,
            [a["model"] for a, _ in otlp.points(AI_PREWARMS_TOTAL.name)],
            span.attributes["ai.model"],
        ) == (
            0,
            [label],
            label,
        )

    def test_unreported_model_gives_other_in_counter_and_span(
        self,
        cli: Callable[..., Any],
        model_fake: ModelFake,
        otlp: FakeCollector,
    ) -> None:
        """A model that no server reports gives 'other' in the counter label and the span attribute."""
        model_fake.set_available_models([])
        result = cli("ai", "prewarm", "--model", "unreported-model:latest", "--single-node")

        (span,) = [s for s in otlp.spans if s.name == "ai.prewarm"]
        assert (
            result.exit_code,
            [a["model"] for a, _ in otlp.points(AI_PREWARMS_TOTAL.name)],
            span.attributes["ai.model"],
        ) == (
            0,
            ["other"],
            "other",
        )

    def test_configured_model_passes_without_server_report(
        self,
        config: Callable[..., Any],
        cli: Callable[..., Any],
        model_fake: ModelFake,
        otlp: FakeCollector,
    ) -> None:
        """The configured ai.model passes even when no server reports it."""
        config(ai={"provider": "ollama", "model": "my-default-model"})
        model_fake.set_available_models([])
        result = cli("ai", "prewarm", "--model", "my-default-model", "--single-node")

        (span,) = [s for s in otlp.spans if s.name == "ai.prewarm"]
        assert (
            result.exit_code,
            [a["model"] for a, _ in otlp.points(AI_PREWARMS_TOTAL.name)],
            span.attributes["ai.model"],
        ) == (
            0,
            ["my-default-model"],
            "my-default-model",
        )

    def test_reported_model_passes(
        self,
        cli: Callable[..., Any],
        model_fake: ModelFake,
        otlp: FakeCollector,
    ) -> None:
        """A reported model passes to the counter label and span attribute."""
        model_fake.set_available_models(["custom-reported:26b"])
        result = cli("ai", "prewarm", "--model", "custom-reported:26b", "--single-node")

        (span,) = [s for s in otlp.spans if s.name == "ai.prewarm"]
        assert (
            result.exit_code,
            [a["model"] for a, _ in otlp.points(AI_PREWARMS_TOTAL.name)],
            span.attributes["ai.model"],
        ) == (
            0,
            ["custom-reported:26b"],
            "custom-reported:26b",
        )

    def test_failing_list_models_gives_other_and_prewarm_runs(
        self,
        cli: Callable[..., Any],
        model_fake: ModelFake,
        otlp: FakeCollector,
    ) -> None:
        """A failing list_models call results in 'other' and the prewarm still runs."""
        from devops_cli.ai.client import AIClientError

        model_fake.set_list_models_error(AIClientError("connection refused"))
        result = cli("ai", "prewarm", "--model", "some-unlisted-model", "--single-node")

        (span,) = [s for s in otlp.spans if s.name == "ai.prewarm"]
        assert (
            result.exit_code,
            [a["model"] for a, _ in otlp.points(AI_PREWARMS_TOTAL.name)],
            span.attributes["ai.model"],
            len(model_fake.preload_calls),
        ) == (
            0,
            ["other"],
            "other",
            1,
        )

    def test_url_option_queries_only_named_server(
        self,
        config: Callable[..., Any],
        cli: Callable[..., Any],
        model_fake: ModelFake,
    ) -> None:
        """The --url option queries only the named server for models."""
        config(ai={"provider": "ollama", "ollama_urls": ["http://example.org:11434"]})
        result = cli("ai", "prewarm", "--url", "http://example.com:11434", "--model", "gemma4:26b")

        assert result.exit_code == 0
        assert model_fake.list_models_calls == [["http://example.com:11434"]]

    def test_non_ollama_provider_queries_no_server_for_models(
        self,
        config: Callable[..., Any],
        cli: Callable[..., Any],
        model_fake: ModelFake,
    ) -> None:
        """A provider other than ollama does not query servers for models."""
        config(ai={"provider": "openai", "model": "gpt-4o", "api_key": "test"})
        result = cli("ai", "prewarm", "--model", "gpt-4o")

        assert result.exit_code == 0
        assert model_fake.list_models_calls == []
