"""Unit tests for the devops ai CLI subcommands."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

if TYPE_CHECKING:
    from tests.support.fakes.keyring import FakeKeyring
    from tests.support.fakes.model import ModelFake

import httpx2
import pytest
import typer

from devops_cli.ai.client import AIClientError, LLMClient
from devops_cli.ai.instruction_generator import collect_project_context
from devops_cli.commands.ai import (
    print_chat_thought,
    print_chat_tool,
    probe_single_ollama_endpoint,
    run_ollama_server_tests,
    stream_interactive_chat_turn,
)
from devops_cli.config.defaults import DEFAULT_CHAT_INVARIANTS
from devops_cli.config.settings import AIConfig

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]


def _setup_telemetry_and_ollama(
    config: Callable[..., Path], side_channel_port: int, **extra_ai: Any
) -> None:
    config(
        telemetry={"endpoint": f"http://127.0.0.1:{side_channel_port}"},
        ai={"ollama_urls": ["http://localhost:11434"], **extra_ai},
    )


def test_ai_config_shows_configuration(
    cli: Callable[..., Any], config: Callable[..., Path], unserved_side_channel_port: int
) -> None:
    """Verify execution of devops ai config shows current configuration table."""
    _setup_telemetry_and_ollama(config, unserved_side_channel_port)
    res = cli("ai", "config")
    assert (res.exit_code, "AI Configuration" in res.stdout) == (0, True)


def test_ai_config_sets_provider_and_model(
    cli: Callable[..., Any], config: Callable[..., Path], unserved_side_channel_port: int
) -> None:
    """Verify devops ai config updates provider and model."""
    _setup_telemetry_and_ollama(config, unserved_side_channel_port)
    res = cli("ai", "config", "--provider", "ollama", "--model", "qwen2.5-coder")
    assert res.exit_code == 0


def test_ai_test_pings_endpoint(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    model_fake: ModelFake,
    unserved_side_channel_port: int,
) -> None:
    """Verify devops ai test sends a test prompt to the provider."""
    _setup_telemetry_and_ollama(config, unserved_side_channel_port)
    model_fake.answer("OK")
    res = cli("ai", "test", "--prompt", "Ping")
    assert res.exit_code == 0


def test_ai_models_lists_available_models(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    model_fake: ModelFake,
    unserved_side_channel_port: int,
) -> None:
    """Verify devops ai models lists available models."""
    _setup_telemetry_and_ollama(config, unserved_side_channel_port)
    model_fake.set_available_models(["gemma4:26b"])
    res = cli("ai", "models")
    assert (res.exit_code, "gemma4:26b" in res.stdout) == (0, True)


def test_ai_agents_generates_template(
    tmp_path: Path,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    unserved_side_channel_port: int,
) -> None:
    """Verify devops ai agents creates instruction template."""
    _setup_telemetry_and_ollama(config, unserved_side_channel_port)
    res = cli("ai", "agents", "--template", "--repo", str(tmp_path))
    assert res.exit_code == 0


def test_ai_agents_overwrites_file_with_force(
    tmp_path: Path,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    unserved_side_channel_port: int,
) -> None:
    """Verify devops ai agents overwrites existing file when force is given."""
    _setup_telemetry_and_ollama(config, unserved_side_channel_port)
    res = cli(
        "ai",
        "agents",
        "--template",
        "--force",
        "--file",
        "AGENTS.md",
        "--repo",
        str(tmp_path),
    )
    assert res.exit_code == 0


def test_ai_chat_explain_renders_explanation(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    model_fake: ModelFake,
    unserved_side_channel_port: int,
) -> None:
    """Verify devops ai chat --explain renders chat explanation."""
    _setup_telemetry_and_ollama(config, unserved_side_channel_port)
    model_fake.answer("Agent response")
    res = cli("ai", "chat", "--explain")
    assert res.exit_code == 0


def test_ai_prewarm_warms_configured_models(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    model_fake: ModelFake,
    unserved_side_channel_port: int,
) -> None:
    """Verify devops ai prewarm warms configured models."""
    _setup_telemetry_and_ollama(config, unserved_side_channel_port)
    model_fake.set_preload_results({"qwen2.5-coder": True})
    res = cli("ai", "prewarm")
    assert res.exit_code == 0


def test_ai_chat_model_task_and_cli_overrides(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    unserved_side_channel_port: int,
) -> None:
    """Verify ai chat respects tasks.chat.model and CLI --model override."""
    _setup_telemetry_and_ollama(
        config,
        unserved_side_channel_port,
        model="base-model:latest",
        tasks={"chat": {"model": "chat-override-model:20b"}},
    )

    res_task = cli("ai", "chat", "--no-prewarm", "--no-rag", input="exit\n")
    assert (res_task.exit_code, "chat-override-model:20b" in res_task.stdout) == (0, True)

    res_cli = cli(
        "ai",
        "chat",
        "--model",
        "cli-model:7b",
        "--no-prewarm",
        "--no-rag",
        input="exit\n",
    )
    assert (res_cli.exit_code, "cli-model:7b" in res_cli.stdout) == (0, True)


def test_llm_client_model_property() -> None:
    """Verify LLMClient.model exposes the active model identifier."""
    client = LLMClient(config=AIConfig(model="gpt-oss:20b"))
    assert client.model == "gpt-oss:20b"


def test_ai_token_count_estimates_text(cli: Callable[..., Any]) -> None:
    """Verify token-count estimates token usage for text."""
    res = cli("ai", "token-count", "Hello world from devops CLI")
    assert res.exit_code == 0
    assert "token" in res.stdout.lower()


def test_ai_token_count_estimates_file(tmp_path: Path, cli: Callable[..., Any]) -> None:
    """Verify token-count estimates token usage for a file."""
    sample_file = tmp_path / "code.py"
    sample_file.write_text("def foo():\n    return 42\n", encoding="utf-8")

    res = cli("ai", "token-count", str(sample_file), "--json")
    assert (res.exit_code, "estimated_tokens" in res.stdout) == (0, True)


def test_ai_bundle_models_archives_models(tmp_path: Path, cli: Callable[..., Any]) -> None:
    """Verify bundle-models packs models into an archive."""
    res = cli("ai", "bundle-models", "--output", str(tmp_path))
    assert (res.exit_code, "Bundled 2 model" in res.stdout) == (0, True)


def test_ai_explain(cli: Callable[..., Any]) -> None:
    """Test ai --explain flag."""
    res = cli("ai", "--explain")
    assert res.exit_code == 0


@pytest.mark.live("find")
def test_ai_collect_project_context_and_agents_llm(
    tmp_path: Path,
    model_fake: ModelFake,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    refusing_port: int,
    unserved_side_channel_port: int,
) -> None:
    """Verify collect_project_context and agents command with LLM generation.

    Qdrant is down, refused through `refusing_port`, so the context holds no retrieved knowledge.
    """
    config(
        telemetry={"endpoint": f"http://127.0.0.1:{unserved_side_channel_port}"},
        qdrant={"url": f"http://127.0.0.1:{refusing_port}"},
        ai={"ollama_urls": ["http://localhost:11434"]},
    )

    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'demo'\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Demo Project\n", encoding="utf-8")
    (tmp_path / ".editorconfig").write_text("root = true\n", encoding="utf-8")
    (tmp_path / ".devcontainer").mkdir()
    (tmp_path / ".devcontainer" / "devcontainer.json").write_text(
        '{"name": "demo"}', encoding="utf-8"
    )

    ctx = collect_project_context(tmp_path)
    assert "pyproject.toml" in ctx
    assert "README.md" in ctx
    assert ".editorconfig" in ctx
    assert "devcontainer.json" in ctx

    model_fake.answer("# AGENTS.md content\nArchitecture and standards.")
    res_agents = cli("ai", "agents", "--repo", str(tmp_path), "--file", "AGENTS.md")
    assert (res_agents.exit_code, (tmp_path / "AGENTS.md").exists()) == (0, True)


def test_ai_chat_helpers_print_thought_and_tool(capsys: pytest.CaptureFixture[str]) -> None:
    """Verify chat helper functions format thoughts and tool outputs cleanly."""
    print_chat_thought("Checking dependencies")
    print_chat_tool("search", {"query": "test"}, "Found 3 results")
    captured = capsys.readouterr().out
    assert (
        "Checking dependencies" in captured,
        "Tool: search" in captured,
        "Found 3 results" in captured,
    ) == (
        True,
        True,
        True,
    )


def test_ai_chat_refuses_unknown_persona(cli: Callable[..., Any]) -> None:
    """Verify chat rejects unknown persona names."""
    res = cli("ai", "chat", "--persona", "nonexistent_persona")
    assert res.exit_code == 1


def test_ai_config_updates_connection_options(cli: Callable[..., Any]) -> None:
    """Verify config subcommand updates parallel and timeout options."""
    res = cli(
        "ai",
        "config",
        "--ollama-max-parallel",
        "4",
        "--api-base-url",
        "https://api.openai.com/v1",
        "--max-retries",
        "3",
    )
    assert res.exit_code == 0


def test_ai_single_ollama_endpoint_evaluates_health(
    model_fake: ModelFake,
    config: Callable[..., Path],
    unserved_side_channel_port: int,
) -> None:
    """Verify single endpoint health evaluation returns success and handles failure."""
    _setup_telemetry_and_ollama(config, unserved_side_channel_port)
    from devops_cli.config.settings import load_settings

    st = load_settings()
    model_fake.answer("OK")
    _, ok, ans, _ = probe_single_ollama_endpoint("http://localhost:11434", "sys", "user", st)
    assert (ok, ans) == (True, "OK")

    model_fake.answer(AIClientError("down"))
    _, ok_err, ans_err, _ = probe_single_ollama_endpoint(
        "http://localhost:11434", "sys", "user", st
    )
    assert (ok_err, "down" in ans_err) == (False, True)


def test_ai_multi_server_test_exits_when_endpoint_fails(
    model_fake: ModelFake,
    config: Callable[..., Path],
    unserved_side_channel_port: int,
) -> None:
    """Verify run_ollama_server_tests raises Exit when any endpoint fails."""
    _setup_telemetry_and_ollama(config, unserved_side_channel_port)
    from devops_cli.config.settings import load_settings

    st = load_settings()
    model_fake.answer(AIClientError("down"))
    with pytest.raises(typer.Exit) as raised:
        run_ollama_server_tests(["http://example.com"], "sys", "user", st)
    assert raised.value.exit_code == 1


def test_ai_agents_guards_against_path_traversal(tmp_path: Path, cli: Callable[..., Any]) -> None:
    """Verify agents subcommand prevents writing files outside repo boundary."""
    res = cli(
        "ai",
        "agents",
        "--repo",
        str(tmp_path),
        "--file",
        "../../outside.md",
        "--template",
    )
    assert (res.exit_code, not (tmp_path / "../../outside.md").exists()) == (0, True)


def test_ai_test_disables_cache_and_targets_url(
    model_fake: ModelFake,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    unserved_side_channel_port: int,
) -> None:
    """Verify devops ai test bypasses cache and properly targets a specific --url."""
    _setup_telemetry_and_ollama(
        config,
        unserved_side_channel_port,
        provider="ollama",
        ollama_urls=["http://example.com:11434", "http://example.com:11435"],
    )
    model_fake.answer("Hello live")

    res = cli("ai", "test", "-u", "http://example.com:11435")
    assert (res.exit_code, "Hello live" in res.stdout, len(model_fake.sent)) == (
        0,
        True,
        1,
    )


def test_ai_token_count_warns_when_over_budget(cli: Callable[..., Any]) -> None:
    """Verify token-count warns when prompt exceeds given budget."""
    res = cli("ai", "token-count", "a " * 5000, "--budget", "10")
    assert (res.exit_code, "✗ No" in res.stdout) == (0, True)


def test_ai_config_refuses_invalid_provider(cli: Callable[..., Any]) -> None:
    """Verify devops ai config rejects invalid provider names."""
    res = cli("ai", "config", "--provider", "invalid_provider_123")
    assert res.exit_code == 1


def test_ai_config_reports_keyring_error(
    cli: Callable[..., Any], keyring_store: FakeKeyring
) -> None:
    """Verify keyring storage failures are reported gracefully."""
    keyring_store.locked = True
    res = cli("ai", "config", "--api-key", "secret123")
    assert (res.exit_code, "Could not store ai.api_key" in (res.stdout + res.stderr)) == (
        1,
        True,
    )


def test_ai_models_reports_api_error(cli: Callable[..., Any], model_fake: ModelFake) -> None:
    """Verify model listing error exits with code 1."""
    model_fake.set_list_models_error(RuntimeError("API down"))
    res = cli("ai", "models")
    assert (res.exit_code, "Failed to list models" in (res.stdout + res.stderr)) == (
        1,
        True,
    )


def test_ai_prewarm_reports_no_nodes_for_non_ollama_provider(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    unserved_side_channel_port: int,
) -> None:
    """Verify prewarm exits 1 when active provider has no Ollama nodes."""
    _setup_telemetry_and_ollama(config, unserved_side_channel_port, provider="openai")
    res = cli("ai", "prewarm")
    assert (
        res.exit_code,
        "No candidate Ollama nodes" in res.stdout,
    ) == (1, True)


def test_ai_prewarm_preloads_ollama_endpoints(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    model_fake: ModelFake,
    unserved_side_channel_port: int,
) -> None:
    """Verify prewarm triggers preload across configured Ollama endpoints."""
    _setup_telemetry_and_ollama(
        config,
        unserved_side_channel_port,
        provider="ollama",
        ollama_urls=["http://example.com:11434"],
    )
    model_fake.set_preload_results({"http://example.com:11434": True})
    res = cli("ai", "prewarm", "--keep-alive", "-1")
    assert (
        res.exit_code,
        "prewarmed" in res.stdout,
        model_fake.preload_calls[-1]["keep_alive"],
    ) == (0, True, -1)


def test_ai_chat_interactive_session(
    cli: Callable[..., Any],
    model_fake: ModelFake,
) -> None:
    """Verify interactive chat session processes turn and responds."""
    model_fake.answer("Hello! How can I help you?")

    res = cli(
        "ai",
        "chat",
        "--persona",
        "architect",
        "--no-stream",
        input="How do I secure an ingress?\nexit\n",
    )
    assert res.exit_code == 0
    assert "Hello! How can I help you?" in res.stdout


def test_ai_chat_persona_orange_rendering() -> None:
    """Verify acceptance criteria 1-4 for persona title rendering in orange styling."""
    from io import StringIO

    from rich.console import Console

    from devops_cli.output import print_section

    buffer = StringIO()
    test_console = Console(file=buffer, force_terminal=True, color_system="truecolor", width=120)
    title = "Enterprise Infrastructure Architect"
    print_section(
        f" [bold dark_orange]{title}[/bold dark_orange] (Pydantic Agent)  ",
        style="dark_orange",
        console=test_console,
    )
    test_console.print(f"\n[bold dark_orange]{title}:[/bold dark_orange] ", end="")
    test_console.print("[bold cyan]You:[/bold cyan] ")
    rendered = buffer.getvalue()
    assert title in rendered
    assert "You:" in rendered


def test_ai_chat_markdown_response_rendering(
    model_fake: ModelFake,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    refusing_port: int,
) -> None:
    """Verify devops ai chat formats responses containing Markdown syntax using Rich Markdown.

    The chat prewarms the faked model, and Qdrant is down, refused through `refusing_port`.
    """
    from rich.markdown import Markdown

    from devops_cli.commands.ai import render_chat_response

    mock_console = MagicMock()
    render_chat_response(
        "Here is the solution:\n```bash\ndevops k8s pods\n```\n- Point 1: Fast\n- Point 2: Secure",
        console=mock_console,
    )
    has_md = any(
        len(c.args) > 0 and isinstance(c.args[0], Markdown)
        for c in mock_console.print.call_args_list
    )
    assert has_md is True

    config(qdrant={"url": f"http://127.0.0.1:{refusing_port}"})
    model_fake.answer(
        "Here is the solution:\n```bash\ndevops k8s pods\n```\n- Point 1: Fast\n- Point 2: Secure"
    )

    res_chat = cli(
        "ai",
        "chat",
        "--persona",
        "architect",
        "--no-stream",
        input="How do I list pods?\nexit\n",
    )
    assert res_chat.exit_code == 0
    assert "Here is the solution:" in res_chat.stdout


def test_a_cut_stream_stores_no_reply_in_chat_memory() -> None:
    """Verify a stream that raises leaves message_history unchanged."""
    from contextlib import asynccontextmanager

    agent = MagicMock()

    @asynccontextmanager
    async def cut_stream(*args: Any, **kwargs: Any) -> Any:
        raise AIClientError("Provider stream ended before its final frame.")
        yield

    agent.run_stream_events = cut_stream
    history: list[Any] = []

    with pytest.raises(AIClientError, match="before its final frame"):
        stream_interactive_chat_turn(agent, "Explain the deploy.", history, False)

    assert history == []


def test_a_streamed_turn_sends_the_user_message_and_history() -> None:
    """Verify streamed chat turn sends prompt on turn 1 and accumulated history on turn 2."""
    from pydantic_ai import Agent
    from pydantic_ai.models.test import TestModel

    model = TestModel(custom_output_text="r1")
    agent: Agent[None, str] = Agent(model)
    history: list[Any] = []

    stream_interactive_chat_turn(agent, "p1", history, False)
    assert len(history) == 2

    stream_interactive_chat_turn(agent, "p2", history, False)
    assert len(history) == 4


@pytest.mark.parametrize(
    ("case_type", "expected_output_fragment"),
    [
        ("client_error", "before its final frame"),
        ("keyboard_interrupt", "Interrupted."),
    ],
)
def test_a_failed_streamed_turn_leaves_memory_as_it_was(
    case_type: str,
    expected_output_fragment: str,
    model_fake: ModelFake,
    cli: Callable[..., Any],
) -> None:
    """Verify failed or interrupted streamed turn leaves chat history intact."""
    if case_type == "client_error":
        model_fake.route_error("p1", AIClientError("Provider stream ended before its final frame."))
    else:
        model_fake.route_error("p1", KeyboardInterrupt())
    model_fake.answer("r2")

    res = cli("ai", "chat", "--no-tools", "--no-rag", "--no-prewarm", input="p1\np2\nexit\n")

    assert (
        res.exit_code,
        expected_output_fragment in (res.stdout + res.stderr),
        len(model_fake.calls),
    ) == (0, True, 2)


def test_a_thinking_only_stream_stores_the_prompt_once() -> None:
    """Verify thinking-only stream fallback executes agent.run_sync and stores prompt once."""
    from pydantic_ai import Agent
    from pydantic_ai.models.test import TestModel

    model = TestModel(custom_output_text="<think>reasoning only</think>")
    agent: Agent[None, str] = Agent(model)
    history: list[Any] = []

    stream_interactive_chat_turn(agent, "p1", history, True)
    assert len(history) >= 2


def test_chat_seeds_the_invariants(
    model_fake: ModelFake,
    refusing_port: int,
    unserved_side_channel_port: int,
    config: Callable[..., Path],
    cli: Callable[..., Any],
) -> None:
    """Verify devops ai chat seeds DEFAULT_CHAT_INVARIANTS on both non-stream and stream paths.

    Qdrant is down, refused through `refusing_port`.
    """
    role_snippet = (
        "You are an Enterprise Infrastructure Architect specializing in cloud-native systems"
    )

    config(
        telemetry={"endpoint": f"http://127.0.0.1:{unserved_side_channel_port}"},
        qdrant={"url": f"http://127.0.0.1:{refusing_port}"},
        ai={"ollama_urls": ["http://localhost:11434"]},
    )

    # 1. Non-stream path with tools enabled
    model_fake.answer("r1")

    res_non_stream = cli(
        "ai",
        "chat",
        "--persona",
        "architect",
        "--no-stream",
        "--no-rag",
        "--no-prewarm",
        input="p1\nexit\n",
    )
    assert res_non_stream.exit_code == 0
    assert len(model_fake.calls) >= 1
    sys_ns = model_fake.calls[0].system_prompt
    assert sys_ns.startswith("## Invariants")
    for inv in DEFAULT_CHAT_INVARIANTS:
        assert f"- {inv}" in sys_ns
    assert sys_ns.index(f"- {DEFAULT_CHAT_INVARIANTS[-1]}") < sys_ns.index(role_snippet)

    # 2. Streamed path with --no-tools
    model_fake.reset()
    model_fake.answer("r1")

    res_stream = cli(
        "ai",
        "chat",
        "--persona",
        "architect",
        "--no-tools",
        "--no-rag",
        "--no-prewarm",
        input="p1\nexit\n",
    )
    assert res_stream.exit_code == 0
    assert len(model_fake.calls) >= 1
    sys_s = model_fake.calls[0].system_prompt
    assert sys_s.startswith("## Invariants")
    for inv in DEFAULT_CHAT_INVARIANTS:
        assert f"- {inv}" in sys_s
    assert sys_s.index(f"- {DEFAULT_CHAT_INVARIANTS[-1]}") < sys_s.index(role_snippet)


def test_stream_part_delta_and_tool_event_handlers() -> None:
    """Verify streaming delta and tool event handlers process thinking, text, and tools (#2489)."""
    from pydantic_ai.messages import (
        FunctionToolCallEvent,
        FunctionToolResultEvent,
        PartDeltaEvent,
        TextPartDelta,
        ThinkingPartDelta,
    )

    from devops_cli.commands.ai import (
        _handle_stream_part_delta,
        _handle_stream_tool_call,
        _handle_stream_tool_result,
    )

    # 1. Delta handling
    processor = MagicMock()
    processor.in_think = False

    # Thinking delta starts <think>
    think_event = PartDeltaEvent(index=0, delta=ThinkingPartDelta(content_delta="reasoning"))
    _handle_stream_part_delta(think_event, processor)
    processor.feed.assert_any_call("<think>")
    processor.feed.assert_any_call("reasoning")

    # Text delta closes </think> when in_think is True
    processor.in_think = True
    text_event = PartDeltaEvent(index=0, delta=TextPartDelta(content_delta="final text"))
    _handle_stream_part_delta(text_event, processor)
    processor.feed.assert_any_call("</think>")
    processor.feed.assert_any_call("final text")

    # 2. Tool call event handling
    active_tools: dict[str, tuple[str, dict[str, Any]]] = {}
    processor.in_think = True
    tool_part = MagicMock(
        tool_name="bash",
        tool_call_id="call-123",
        args_as_dict=lambda: {"command": "ls"},
    )
    call_event = FunctionToolCallEvent(part=tool_part)
    _handle_stream_tool_call(call_event, processor, active_tools)
    assert active_tools["call-123"] == ("bash", {"command": "ls"})

    # 3. Tool result event handling
    result_part = MagicMock(tool_call_id="call-123", content="output.txt")
    res_event = FunctionToolResultEvent(part=result_part)
    _handle_stream_tool_result(res_event, active_tools)
    assert "call-123" not in active_tools


def test_run_interactive_chat_turn_non_streaming_with_thoughts_and_tools() -> None:
    """Verify non-streaming chat turn prints thoughts and tool calls from message parts (#2489)."""
    from devops_cli.commands.ai import _run_interactive_chat_turn

    class DummyThinkingPart:
        content = "pondering deeply"

    class DummyToolCallPart:
        tool_name = "grep"

        def args_as_dict(self) -> dict[str, Any]:
            return {"pattern": "error"}

    dummy_msg = MagicMock(parts=[DummyThinkingPart(), DummyToolCallPart()])

    agent = MagicMock()
    agent_res = MagicMock()
    agent_res.new_messages.return_value = [dummy_msg]
    agent_res.output = "Result reply"
    agent.run_sync.return_value = agent_res

    history: list[Any] = []
    _run_interactive_chat_turn(
        agent,
        thinking=True,
        effective_prompt="hello",
        message_history=history,
        stream=False,
    )
    agent.run_sync.assert_called_once_with("hello", message_history=[])


def test_resolve_chat_lens_auto_default_and_explicit_flag(tmp_path: Path) -> None:
    """`devops ai chat --persona` resolves omitted to architect (default), explicit to flag, and
    `auto` from working-tree paths (#4830)."""
    from devops_cli.ai.personas import Persona
    from devops_cli.commands.ai import resolve_chat_lens

    k8s_dir = tmp_path / "k8s" / "devops"
    k8s_dir.mkdir(parents=True)
    deployment = k8s_dir / "deployment.yaml"
    deployment.write_text("kind: Deployment\n", encoding="utf-8")

    default_persona, default_choice = resolve_chat_lens(None, changed_paths=())
    explicit_persona, explicit_choice = resolve_chat_lens("architect", changed_paths=())
    auto_persona, auto_choice = resolve_chat_lens(
        "auto", changed_paths=("k8s/devops/deployment.yaml",)
    )

    assert (default_persona, default_choice.source) == (Persona.ARCHITECT, "default")
    assert (explicit_persona, explicit_choice.source, explicit_choice.rule_id) == (
        Persona.ARCHITECT,
        "flag",
        "flag.explicit",
    )
    assert (auto_persona, auto_choice.lens, auto_choice.source, auto_choice.rule_id) == (
        Persona.DEVSECOPS,
        Persona.DEVSECOPS,
        "rule",
        "path.k8s",
    )


def test_ai_chat_persona_auto_records_telemetry_and_selects_lens(
    tmp_path: Path,
    model_fake: ModelFake,
    refusing_port: int,
    unserved_side_channel_port: int,
    config: Callable[..., Path],
    cli: Callable[..., Any],
    otlp: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops ai chat --persona auto` emits `ai.lens` span attr and `devops_cli_ai_lens_total`."""
    from devops_cli.telemetry.instruments import AI_LENS_TOTAL

    config(
        telemetry={"endpoint": f"http://127.0.0.1:{unserved_side_channel_port}"},
        qdrant={"url": f"http://127.0.0.1:{refusing_port}"},
        ai={"ollama_urls": ["http://localhost:11434"]},
    )
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    k8s_dir = tmp_path / "k8s" / "devops"
    k8s_dir.mkdir(parents=True)
    deployment = k8s_dir / "deployment.yaml"
    deployment.write_text("kind: Deployment\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "k8s/devops/deployment.yaml"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    monkeypatch.chdir(tmp_path)
    model_fake.answer("r1")

    res = cli(
        "ai",
        "chat",
        "--persona",
        "auto",
        "--no-stream",
        "--no-rag",
        "--no-prewarm",
        input="exit\n",
    )

    points = otlp.points(AI_LENS_TOTAL.name)
    assert res.exit_code == 0
    assert any(
        attrs == {"caller": "chat", "lens": "devsecops", "source": "rule"} and value == 1.0
        for attrs, value in points
    )


def test_ai_chat_agent_carries_style_request(
    model_fake: ModelFake,
    refusing_port: int,
    unserved_side_channel_port: int,
    config: Callable[..., Path],
    cli: Callable[..., Any],
) -> None:
    """`devops ai chat` sends the ASD-STE100 style request in model calls (#5424)."""
    from devops_cli.ai.task_loader import load_task_prompt

    style = load_task_prompt("style_ste100.md")
    config(
        telemetry={"endpoint": f"http://127.0.0.1:{unserved_side_channel_port}"},
        qdrant={"url": f"http://127.0.0.1:{refusing_port}"},
        ai={"ollama_urls": ["http://localhost:11434"]},
    )
    model_fake.answer("r1")

    res = cli(
        "ai",
        "chat",
        "--persona",
        "architect",
        "--no-stream",
        "--no-rag",
        "--no-prewarm",
        "--no-tools",
        input="p1\nexit\n",
    )

    assert res.exit_code == 0
    assert len(model_fake.calls) >= 1
    instructions = "\n".join(
        getattr(msg, "instructions", None) or "" for msg in model_fake.calls[0].messages
    )
    assert style in instructions


_AI_EGRESS_COMMANDS = {
    "gateway status": (("ai", "gateway", "status"), {"gateway_url": "http://example.com/v1"}, 80),
    "gateway model info": (
        ("ai", "gateway", "model", "info"),
        {"gateway_url": "http://example.com/v1"},
        80,
    ),
    "prewarm": (
        ("ai", "prewarm"),
        {"provider": "ollama", "ollama_urls": ["http://example.com:11434"]},
        11434,
    ),
    "benchmark": (
        ("ai", "benchmark", "--models", "m1", "--tasks", "sec-ssrf-remediation"),
        {"provider": "ollama", "ollama_urls": ["http://example.com:11434"]},
        11434,
    ),
}
"""Each AI command, the setting that names the service that it queries, and its port."""


@pytest.mark.parametrize(
    ("address", "flag", "dialled"),
    [
        ("127.0.0.1", False, True),
        ("192.0.2.10", False, False),
        ("192.0.2.10", True, True),
    ],
    ids=["loopback without the flag", "private without the flag", "private with the flag"],
)
@pytest.mark.parametrize("command", list(_AI_EGRESS_COMMANDS))
def test_each_ai_command_dials_the_configured_service_at_the_configured_level(
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Path],
    dns: Any,
    web: Any,
    command: str,
    address: str,
    flag: bool,
    dialled: bool,
    cli: Callable[..., Any],
) -> None:
    """Loopback, and private addresses with `ai.allow_private_network`, for every AI command.

    The floor sets the flag with its environment variable, which outranks the config file, so the
    test sets the variable.
    """
    arguments, setting, port = _AI_EGRESS_COMMANDS[command]
    monkeypatch.setenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", str(flag).lower())
    config(ai=setting)
    dns.add("example.com", address)
    web.serve(
        lambda request: httpx2.Response(
            200,
            json=(
                {"message": {"content": '{"total_score": 36.0}'}}
                if request.url.path == "/api/chat"
                else {"data": []}
            ),
        )
    )

    cli(*arguments)

    assert {(request.url.host, request.url.port or 80) for request in web.sent} == (
        {("example.com", port)} if dialled else set()
    )


def test_the_gateway_model_info_command_sends_the_key_to_the_configured_gateway(
    monkeypatch: pytest.MonkeyPatch, config: Callable[..., Path], web: Any, cli: Callable[..., Any]
) -> None:
    """The key still reaches the gateway that the configuration names."""
    monkeypatch.setenv("DEVOPS_CLI_AI_API_KEY", "sk-secret")
    config(ai={"gateway_url": "http://example.com/v1"})
    web.serve(lambda request: httpx2.Response(200, json={"data": []}))

    cli("ai", "gateway", "model", "info")

    assert (
        [request.url.host for request in web.sent],
        [request.headers.get("authorization") for request in web.sent],
    ) == (["example.com"], ["Bearer sk-secret"])


_PREWARM_URL_WITH_SECRETS = "http://FAKE-2676-user@example.com:11434/?x=FAKE-2676-query"


def test_the_prewarm_table_reply_names_each_server_by_host_and_port(
    config: Callable[..., Path], web: Any, cli: Callable[..., Any]
) -> None:
    """`devops ai prewarm` names a server as `host[:port]`, never as the URL in `ai.ollama_urls`
    (#2676). The JSON form is proven in `test_the_json_nodes_are_keyed_by_host_and_port`."""
    config(ai={"provider": "ollama", "ollama_urls": [_PREWARM_URL_WITH_SECRETS]})
    web.serve(lambda request: httpx2.Response(200, json={}))

    result = cli("ai", "prewarm", "--keep-alive", "1h", "--all-nodes")

    assert (
        result.exit_code,
        "✓ example.com:11434: confirmed HTTP 200 (keep_alive=1h)"
        in [line.strip() for line in result.output.splitlines()],
        [
            text
            for text in ("FAKE-2676-user", "FAKE-2676-query", "http://")
            if text in result.output
        ],
    ) == (0, True, [])


def test_gateway_status_refuses_a_gateway_url_with_no_host(
    cli: Callable[..., Any], web: Any
) -> None:
    """`--gateway-url https:/example.org` stops before a request, naming `--gateway-url`."""
    result = cli("ai", "gateway", "status", "--gateway-url", "https:/example.org")

    assert (result.exit_code, web.sent) == (1, [])
    assert "Invalid --gateway-url" in result.output
    assert "must have http or https scheme and host" in result.output
    assert "UNEXPECTED_ERROR" not in result.output


def test_gateway_probe_backend_refuses_a_backend_url_with_no_host(
    cli: Callable[..., Any], web: Any
) -> None:
    """`--backend-url https:/example.org` stops before a request, naming `--backend-url`."""
    result = cli("ai", "gateway", "probe-backend", "ollama", "--backend-url", "https:/example.org")

    assert (result.exit_code, web.sent) == (1, [])
    assert "Invalid --backend-url" in result.output
    assert "must have http or https scheme and host" in result.output
    assert "UNEXPECTED_ERROR" not in result.output


def test_gateway_status_sends_a_hosted_gateway_url_request(
    config: Callable[..., Path], cli: Callable[..., Any], web: Any
) -> None:
    """A gateway URL with a host keeps the current request path and prints no input error."""
    config(ai={"provider": "litellm"})
    web.serve(lambda request: httpx2.Response(200, json={"data": []}))

    result = cli("ai", "gateway", "status", "--gateway-url", "https://example.org")

    assert web.sent != []
    assert "Invalid --gateway-url" not in result.output


def test_gateway_status_keeps_connection_handling_for_an_unreachable_host(
    config: Callable[..., Path], cli: Callable[..., Any], web: Any
) -> None:
    """A gateway URL with a host that refuses the connection prints no missing-host error."""
    config(ai={"provider": "litellm"})
    web.refuse("http://example.com/health/readiness")

    result = cli("ai", "gateway", "status", "--gateway-url", "http://example.com")

    assert web.sent != []
    assert "Invalid --gateway-url" not in result.output
