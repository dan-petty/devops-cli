"""Manage AI provider configuration (Ollama, Claude, Copilot/OpenAI)."""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

import typer

from devops_cli.ai.endpoints import resolve_prewarm_urls, results_by_server
from devops_cli.ai.instruction_generator import (
    DEFAULT_AGENT_FILES,
    ProjectMetadata,
    collect_project_context,
)
from devops_cli.ai.jev_ask_models import JevAskKind
from devops_cli.ai.personas import Persona
from devops_cli.ai.pydantic_ai_bridge import managed_thread_event_loop
from devops_cli.ai.run_store import Mechanism, record_run
from devops_cli.commands.ai_agent_audit import run_agent_audit_cmd
from devops_cli.commands.ai_ast import app as ast_app
from devops_cli.commands.ai_cache import app as cache_app
from devops_cli.commands.ai_chaos import run_chaos_model_cmd
from devops_cli.commands.ai_controller import (
    run_constellation_cmd,
    run_failover_cmd,
    run_quiesce_cmd,
    run_resume_cmd,
)
from devops_cli.commands.ai_cost import app as cost_app
from devops_cli.commands.ai_gateway import app as gateway_app
from devops_cli.commands.ai_harness import app as harness_app
from devops_cli.commands.ai_ingest import app as ingest_app
from devops_cli.commands.ai_research import app as research_app
from devops_cli.commands.ai_runs import announce_run
from devops_cli.commands.ai_runs import app as runs_app
from devops_cli.commands.analyze import app as analyze_app
from devops_cli.commands.benchmark import app as benchmark_app
from devops_cli.commands.rag import app as rag_app
from devops_cli.commands.review import app as review_app
from devops_cli.config.constants import (
    CONST_AGENTS_MD_FILENAME,
    CONST_AGENTS_MD_MAX_CHARS,
    CONST_AI_PROVIDER_IDS,
    CONST_OUTPUT_FORMAT_TABLE,
)
from devops_cli.config.defaults import (
    DEFAULT_AI_EVICT_KEEP_ALIVE,
    DEFAULT_AI_PREWARM_KEEP_ALIVE,
    DEFAULT_AI_TEST_PROMPT,
    DEFAULT_DIFF_CHUNK_BUDGET,
    DEFAULT_TABLE_FORMAT,
    DEFAULT_TIKTOKEN_MODEL,
)
from devops_cli.config.env import env_var_for_option
from devops_cli.config.os_keyring import SecretStorageError, has_keyring_secret
from devops_cli.config.settings import (
    dotted_set,
    load_settings,
    save_settings,
)
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.dry_run.requests import render_request_plan
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    escape_text,
    format_duration,
    get_console,
    print_error,
    print_info,
    print_section,
    print_success,
    print_table,
    print_warning,
    render_chat_response,
    write_stdout,
    write_text_file,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.telemetry.instruments import AI_PREWARMS_TOTAL, bounded_model_label, emit
from devops_cli.telemetry.tracer import trace_span


class ReadFormat(StrEnum):
    """Supported output formats for `devops ai read`."""

    TEXT = "text"
    MARKDOWN = "markdown"
    JSON = "json"


logger = logging.getLogger(__name__)

app = new_typer(
    help=HELP.ai.app,
    no_args_is_help=True,
)
app.add_typer(
    review_app,
    name="review",
    help=HELP.ai.review,
)
app.add_typer(
    analyze_app,
    name="analyze",
    help=HELP.ai.analyze,
)
app.add_typer(
    rag_app,
    name="rag",
    help=HELP.ai.rag,
)
app.add_typer(
    benchmark_app,
    name="benchmark",
    help=HELP.ai.benchmark,
)
app.add_typer(
    cache_app,
    name="cache",
    help=HELP.ai.cache,
)
app.add_typer(
    harness_app,
    name="harness",
    help=HELP.ai.harness,
)
app.add_typer(
    ingest_app,
    name="ingest",
    help=HELP.ai.ingest,
)
app.add_typer(
    ast_app,
    name="ast",
    help=HELP.ai.ast,
)
app.add_typer(
    gateway_app,
    name="gateway",
    help="LLM Gateway and distributed inference mesh management.",
)
app.add_typer(
    runs_app,
    name="runs",
    help="Benchmark and evaluation runs, kept in the data directory and shared through Valkey.",
)
app.add_typer(
    cost_app,
    name="cost",
    help="Track approximate lifetime spend and manage model pricing.",
)
app.add_typer(
    cost_app,
    name="spend",
    help="Alias for 'cost' command.",
)
app.add_typer(
    research_app,
    name="research",
    help=HELP.ai.research,
)


@dry_run_class("no-external-request")
@app.callback(invoke_without_command=True)
def ai_main(
    ctx: typer.Context,
    explain: Annotated[
        bool,
        typer.Option(
            "--explain",
            "-e",
            help=HELP.ai.explain_all,
        ),
    ] = False,
) -> None:
    """Manage AI provider configuration (Ollama, Claude, Copilot/OpenAI) and agent tools."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("benchmark")
        raise typer.Exit(0)


# =============================================================================
# Constants & File Targets
# =============================================================================

# The tasks a provider and model can be set for on their own (`ai.tasks.<task>`).
_AI_TASKS = ("chat", "metadata", "analysis", "verification", "compose", "embedding", "implement")


def _agents_system_prompt(meta: ProjectMetadata) -> str:
    """The system prompt of the AGENTS.md task: the size cap, the detected toolchains and
    pre-push checks, and the documents that exist for the table to route to."""
    from devops_cli.ai.task_loader import load_task_prompt

    facts = {
        "{toolchains}": ", ".join(
            f"{language} `{version}`" if version else language
            for language, version in meta.toolchains
        ),
        "{checks}": ", ".join(f"`{command}`" for command in meta.check_commands),
        "{documents}": ", ".join(f"`{path}`" for path in meta.routed_documents),
        "{max_chars}": str(CONST_AGENTS_MD_MAX_CHARS),
    }
    task = load_task_prompt("generate_agents.md")
    for placeholder, value in facts.items():
        task = task.replace(placeholder, value or "none")
    return task


# =============================================================================
# Context Gathering & RAG Helpers
# =============================================================================


def retrieve_rag_context(
    query: str,
    *,
    persona: str | None = None,
    category: str | None = None,
    project: str | None = None,
    top_k: int | None = None,
) -> str | None:
    """Attempt to retrieve relevant semantic context from RAG vector store."""
    try:
        from devops_cli.config.settings import load_settings

        if not load_settings().ai.rag.enabled:
            return None

        from devops_cli.ai.rag.indexer import resolve_rag_components
        from devops_cli.ai.rag.investigator import investigate_rag_context
        from devops_cli.ai.rag.kb_sync import ensure_knowledge_base_ready

        components = resolve_rag_components()
        ensure_knowledge_base_ready(
            components.qdrant,
            components.embedder,
            components.docs_collection,
            components.code_collection,
        )

        ctx = investigate_rag_context(
            query,
            persona=persona,
            category=category,
            project=project,
            top_k=top_k,
        )
        if ctx and ctx.has_results:
            return ctx.formatted_text
    except (
        DevOpsCLIError,
        OSError,
        ValueError,
        RuntimeError,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:
        logger.debug("RAG context retrieval failed: %s", exc)
    return None


_try_retrieve_rag_context = retrieve_rag_context


def _agent_prompt(context: str, target_file: str) -> str:
    """The project context for the model, with retrieved architecture context when RAG has it."""
    rag_info = retrieve_rag_context(
        f"project architecture design guidelines coding standards {target_file}",
        persona="architect",
        top_k=3,
    )
    rag_block = f"\n\n### Grounding Architectural Context:\n{rag_info}\n" if rag_info else ""
    return f"{context}{rag_block}"


# =============================================================================
# Command: devops ai config
# =============================================================================


def _print_task_override(task: str, override: Any) -> None:
    """Show the settings one task overrides; unset ones fall back to the AI settings."""
    rows = [
        [name, "(from ai)" if value is None else str(value)]
        for name, value in override.model_dump().items()
    ]
    print_table(
        title=f"AI Configuration: {task} task",
        columns=[("Setting", "accent"), "Value"],
        rows=rows,
    )


@dry_run_class("no-external-request")
@app.command()
def config(
    provider: Annotated[
        str | None,
        typer.Option("--provider", "-p", help=f"Provider: {', '.join(CONST_AI_PROVIDER_IDS)}"),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option("--model", "-m", help=HELP.options.model),
    ] = None,
    ollama_urls: Annotated[
        str | None,
        typer.Option("--ollama-urls", help=HELP.ai.ollama_urls),
    ] = None,
    ollama_max_parallel: Annotated[
        int | None,
        typer.Option(
            "--ollama-max-parallel",
            help=HELP.ai.max_parallel,
        ),
    ] = None,
    api_base_url: Annotated[
        str | None,
        typer.Option("--api-base-url", help=HELP.ai.api_base_url),
    ] = None,
    api_key: Annotated[
        str | None,
        typer.Option("--api-key", help=HELP.ai.api_key),
    ] = None,
    max_retries: Annotated[
        int | None,
        typer.Option("--max-retries", help=HELP.ai.max_retries),
    ] = None,
    task: Annotated[
        str | None,
        typer.Option("--task", "-t", help=HELP.ai.config_task),
    ] = None,
) -> None:
    """Show or update AI provider configuration."""
    settings = load_settings()
    if task is not None and task not in _AI_TASKS:
        print_error(f"Unknown task {task!r}. Choose: {', '.join(_AI_TASKS)}", prefix=False)
        raise typer.Exit(1)

    if not any(
        [
            provider,
            model,
            ollama_urls,
            ollama_max_parallel is not None,
            api_base_url,
            api_key,
            max_retries is not None,
        ]
    ):
        if task:
            _print_task_override(task, getattr(settings.ai.tasks, task))
            return
        import os

        from devops_cli.config.env import credential

        ai = settings.ai
        has_key = bool(
            os.environ.get(credential("ai.api_key").env_vars[0])
            or os.environ.get("OPENAI_API_KEY")
            or has_keyring_secret(credential("ai.api_key").keyring_name)
        )
        key_display = "[status.ok]***set***[/status.ok]" if has_key else "[muted](not set)[/muted]"
        rows = [
            ["provider", ai.provider],
            ["model", ai.model],
            ["ollama_urls", ", ".join(ai.get_ollama_urls)],
            ["ollama_max_parallel", str(ai.ollama_max_parallel)],
            ["api_base_url", ai.api_base_url or "(default)"],
            ["api_key", key_display],
            ["max_retries", str(ai.max_retries)],
        ]
        print_table(
            title="AI Configuration",
            columns=[("Setting", "accent"), "Value"],
            rows=rows,
        )
        return

    if provider and provider not in CONST_AI_PROVIDER_IDS:
        print_error(
            f"Unknown provider {provider!r}. Choose: {', '.join(CONST_AI_PROVIDER_IDS)}",
            prefix=False,
        )
        raise typer.Exit(1)
    target = getattr(settings.ai.tasks, task) if task else settings.ai
    try:
        _apply_ai_settings(
            target,
            provider=provider,
            model=model,
            ollama_urls=ollama_urls,
            ollama_max_parallel=ollama_max_parallel,
            api_base_url=api_base_url,
            max_retries=max_retries,
        )
    except (AttributeError, ValueError) as exc:
        print_error(f"Failed to configure AI settings: {exc}", prefix=False)
        raise typer.Exit(1) from exc
    if api_key:
        try:
            dotted_set(settings, "ai.api_key", api_key)
            print_success("API key saved to keyring")
        except SecretStorageError as exc:
            print_error(f"Could not store ai.api_key: {exc}", prefix=False)
            env_var = env_var_for_option("ai.api_key")
            if env_var:
                print_warning(
                    f"Use environment variable fallback: export {env_var}=<value>",
                    prefix=False,
                )
            raise typer.Exit(1) from exc

    save_settings(settings)
    print_success(f"AI configuration saved{f' for the {task} task' if task else ''}")


def _apply_ai_settings(
    target: Any,
    *,
    provider: str | None,
    model: str | None,
    ollama_urls: str | None,
    ollama_max_parallel: int | None,
    api_base_url: str | None,
    max_retries: int | None,
) -> None:
    """Set the given fields on the AI settings or on one task's override of them."""
    if provider:
        target.provider = provider
    if model:
        target.model = model
    if ollama_urls:
        target.ollama_urls = [u.strip() for u in ollama_urls.split(",") if u.strip()]
    if ollama_max_parallel is not None:
        target.ollama_max_parallel = max(1, ollama_max_parallel)
    if api_base_url:
        target.api_base_url = api_base_url
    if max_retries is not None:
        target.max_retries = max_retries


# =============================================================================
# Command: devops ai models
# =============================================================================


@dry_run_class("request-plan")
@app.command()
def models(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List available models for the configured provider."""
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_models

        planned = plan_ai_models()
        render_request_plan("Plan for listing AI models", planned)
        return

    from devops_cli.ai.client import get_llm_client
    from devops_cli.config.settings import load_settings

    settings = load_settings()
    client = get_llm_client(settings=settings)
    try:
        model_list = client.list_models()
    except Exception as exc:
        print_error(f"Failed to list models: {exc}", prefix=False)
        raise typer.Exit(1) from exc

    print_table(
        title=f"Available Models — {settings.ai.provider}",
        columns=[("Model", "accent")],
        rows=[[m] for m in model_list],
    )


# =============================================================================
# Command: devops ai test
# =============================================================================


def probe_single_ollama_endpoint(
    u: str, test_sys_prompt: str, prompt: str, settings: Any
) -> tuple[str, bool, str, str]:
    """Execute test chat prompt against a specific Ollama endpoint URL."""
    from devops_cli.ai.client import get_llm_client

    sub_cfg = settings.ai.model_copy(update={"ollama_urls": [u]})
    sub_client = get_llm_client(config=sub_cfg, settings=settings, cache_enabled=False)
    try:
        resp = sub_client.chat(system=test_sys_prompt, user=prompt, use_cache=False)
        wall_sec = (
            format_duration(resp.wall_seconds)
            if getattr(resp, "wall_seconds", None) is not None
            else "0.00s"
        )
        return (u, True, str(resp).strip(), wall_sec)
    except Exception as exc:  # noqa: BLE001
        return (u, False, str(exc), "0.0s")


test_single_ollama_endpoint = probe_single_ollama_endpoint
_test_single_ollama_endpoint = probe_single_ollama_endpoint


def print_chat_thought(th: str) -> None:
    """Print thinking block stream during interactive chat."""
    print_info(
        f"\n[muted][accent]💭 Thinking...[/accent][/muted]\n"
        f"[italic][muted]{escape_text(th)}[/muted][/italic]\n"
        f"[muted][accent]✓ Thought complete[/accent][/muted]\n",
        prefix=False,
    )


_print_chat_thought = print_chat_thought


def print_chat_tool(t_name: str, t_args: dict[str, Any], t_res: Any) -> None:
    """Print tool invocation and result during interactive chat."""
    args_str = ", ".join(f"{k}={v!r}" for k, v in t_args.items())
    if len(args_str) > 60:
        args_str = args_str[:57] + "..."
    print_info(
        f"\n[muted][status.warn]🔧 Tool: [bold]{t_name}[/bold]({args_str})[/status.warn][/muted]",
        prefix=False,
    )
    res_str = str(t_res).strip()
    if len(res_str) > 200:
        res_str = res_str[:197] + "..."
    print_info(f"[muted][status.ok]✓ Result: {res_str}[/status.ok][/muted]\n", prefix=False)


_print_chat_tool = print_chat_tool


def run_ollama_server_tests(
    urls: list[str], test_sys_prompt: str, prompt: str, settings: Any
) -> None:
    """Execute parallel tests against multiple Ollama endpoints."""
    from concurrent.futures import as_completed

    from devops_cli.telemetry import ContextPropagatingThreadPoolExecutor as ThreadPoolExecutor

    all_passed = True
    with ThreadPoolExecutor(max_workers=len(urls)) as executor:
        futures = {
            executor.submit(test_single_ollama_endpoint, u, test_sys_prompt, prompt, settings): u
            for u in urls
        }
        for f in as_completed(futures):
            u, ok, ans, wall = f.result()
            if ok:
                print_info(
                    MESSAGES.ai.ollama_endpoint_pass.format(url=u, ans=ans, wall=wall), prefix=False
                )
            else:
                all_passed = False
                print_error(MESSAGES.ai.ollama_endpoint_fail.format(url=u, ans=ans), prefix=False)

    if not all_passed:
        raise typer.Exit(1)


_run_ollama_server_tests = run_ollama_server_tests


@dry_run_class("request-plan")
@app.command()
def test(
    prompt: Annotated[
        str,
        typer.Option("--prompt", "-p", help=HELP.ai.prompt),
    ] = DEFAULT_AI_TEST_PROMPT,
    url: Annotated[
        str | None,
        typer.Option("--url", "-u", help=HELP.ai.url),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Send a test prompt to verify AI provider connectivity across configured servers."""
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_test

        planned = plan_ai_test(prompt=prompt, url=url)
        render_request_plan("Plan for AI connectivity test", planned)
        return

    from devops_cli.ai.client import get_llm_client
    from devops_cli.ai.task_loader import load_task_prompt
    from devops_cli.config.settings import load_settings

    settings = load_settings()
    from devops_cli.ai.endpoints import resolve_ai_endpoint
    from devops_cli.exceptions import ConfigurationError

    cfg = settings.ai
    if url and settings.ai.provider == "ollama":
        cfg = settings.ai.model_copy(update={"ollama_urls": [url]})

    try:
        endpoint = resolve_ai_endpoint(cfg)
    except ConfigurationError as exc:
        print_error(f"AI configuration error: {exc.message} ({exc.key})", prefix=False)
        raise typer.Exit(1) from exc

    test_sys_prompt = load_task_prompt("test_assistant.md")

    if settings.ai.provider == "ollama":
        urls = [url] if url else list(endpoint.urls)
        if len(urls) > 1:
            print_info(
                MESSAGES.ai.testing_ollama_servers.format(count=len(urls), model=settings.ai.model),
                prefix=False,
            )
            _run_ollama_server_tests(urls, test_sys_prompt, prompt, settings)
            return

    client = get_llm_client(config=cfg, settings=settings, cache_enabled=False)
    print_info(
        f"Testing provider: [accent]{client.backend_info}[/accent] | "
        f"model: [accent]{settings.ai.model}[/accent]...",
        prefix=False,
    )
    try:
        resp = client.chat(system=test_sys_prompt, user=prompt, use_cache=False)
        handled = getattr(resp, "backend_info", None) or client.backend_info
        wall_sec = (
            f" in {format_duration(resp.wall_seconds)}"
            if getattr(resp, "wall_seconds", None) is not None
            else ""
        )
        print_success(f"{str(resp).strip()} [muted](handled by {handled}{wall_sec})[/muted]")
    except Exception as exc:
        print_error(f"AI provider test failed: {exc}", prefix=False)
        raise typer.Exit(1) from exc


_resolve_prewarm_urls = resolve_prewarm_urls
_results_by_server = results_by_server


def render_prewarm_results(
    results: dict[str, bool],
    model: str,
    keep_alive: str | int,
    is_evict: bool,
    output_format: str = DEFAULT_TABLE_FORMAT,
    json_output: bool = False,
) -> bool:
    """Render prewarm or eviction results to console or serialized output."""
    action = "Eviction" if is_evict else "Prewarming"
    results = _results_by_server(results)
    all_ok = bool(results) and all(results.values())
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        payload = {
            "action": action.lower(),
            "model": model,
            "keep_alive": keep_alive,
            "success": all_ok,
            "nodes": results,
        }
        emit_serialized(payload, resolved)
        return all_ok

    if not results:
        print_warning("No candidate Ollama nodes configured for prewarming.")
        return False

    status_word = "evicted from" if is_evict else "prewarmed into"
    print_info(f"{action} model [accent]{model}[/accent] ({status_word} VRAM)...", prefix=False)
    for endpoint, ok in results.items():
        if ok:
            print_success(
                f"  ✓ {endpoint}: confirmed HTTP 200 (keep_alive={keep_alive})",
                prefix=False,
            )
        else:
            print_error(f"  ✗ {endpoint}: request failed or timed out", prefix=False)
    return all_ok


_render_prewarm_results = render_prewarm_results


# =============================================================================
# Command: devops ai prewarm
# =============================================================================


@dry_run_class("request-plan")
@app.command("prewarm", help=HELP.ai.prewarm_cmd)
def prewarm(
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            "-m",
            help=HELP.ai.prewarm_model,
        ),
    ] = None,
    keep_alive: Annotated[
        str,
        typer.Option(
            "--keep-alive",
            "-k",
            help=HELP.ai.prewarm_keep_alive,
        ),
    ] = DEFAULT_AI_PREWARM_KEEP_ALIVE,
    all_nodes: Annotated[
        bool,
        typer.Option(
            "--all-nodes/--single-node",
            "-a",
            help=HELP.ai.prewarm_all_nodes,
        ),
    ] = True,
    evict: Annotated[
        bool,
        typer.Option(
            "--evict",
            help=HELP.ai.prewarm_evict,
        ),
    ] = False,
    url: Annotated[
        str | None,
        typer.Option(
            "--url",
            "-u",
            help="Specific Ollama node URL to target instead of all candidate nodes.",
        ),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option(
            "--format",
            "-f",
            help=HELP.options.format_type,
            case_sensitive=False,
        ),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option(
            "--json",
            help="Output results as structured JSON.",
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help=HELP.options.dry_run,
        ),
    ] = False,
) -> None:
    """Prewarm local LLM models into GPU VRAM or proactively evict them to free memory."""
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import parse_keep_alive, plan_ai_prewarm
        from devops_cli.config.settings import load_settings

        settings = load_settings()
        urls = _resolve_prewarm_urls(url, all_nodes, settings.ai.get_ollama_urls)
        target_model = model or settings.ai.model
        target_keep_alive = DEFAULT_AI_EVICT_KEEP_ALIVE if evict else parse_keep_alive(keep_alive)
        planned = plan_ai_prewarm(model=target_model, keep_alive=target_keep_alive, urls=urls)
        resolved = resolve_format(output_format, json_output=json_output)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized(
                {"dry_run": True, "model": target_model, "requests": [r.__dict__ for r in planned]},
                resolved,
            )
            return
        render_request_plan(f"Plan for prewarming model '{target_model}'", planned)
        return

    from devops_cli.ai.ai_plans import parse_keep_alive
    from devops_cli.ai.client import (
        AIClientError,
        RequestPriority,
        get_llm_client,
        request_priority_scope,
    )
    from devops_cli.config.settings import load_settings
    from devops_cli.exceptions import ConfigurationError

    settings = load_settings()
    target_model = model or settings.ai.model
    target_keep_alive = DEFAULT_AI_EVICT_KEEP_ALIVE if evict else parse_keep_alive(keep_alive)
    urls = _resolve_prewarm_urls(url, all_nodes, settings.ai.get_ollama_urls)

    with (
        request_priority_scope(RequestPriority.AS_AVAILABLE),
        trace_span(
            "ai.prewarm",
            attributes={
                "ai.evict": evict,
                "ai.keep_alive": str(target_keep_alive),
                "ai.all_nodes": all_nodes,
            },
        ) as span_h,
    ):
        client = get_llm_client(settings=settings, cache_enabled=False)
        allowed_models: set[str] = {settings.ai.model}
        if settings.ai.provider == "ollama":
            for server in urls:
                try:
                    allowed_models.update(client.list_models(urls=[server]))
                except AIClientError, ConfigurationError:
                    pass

        label_model = bounded_model_label(str(target_model), allowed_models)
        span_h.set_attribute("ai.model", label_model)

        results = client.preload_models(
            model=target_model,
            keep_alive=target_keep_alive,
            urls=urls,
            blocking=True,
        )

        success = _render_prewarm_results(
            results=results,
            model=target_model,
            keep_alive=target_keep_alive,
            is_evict=evict,
            output_format=output_format,
            json_output=json_output,
        )
        emit(
            AI_PREWARMS_TOTAL,
            1.0,
            {
                "model": label_model,
                "evict": str(evict).lower(),
                "outcome": "ok" if success else "failed",
            },
        )
        if not success:
            raise typer.Exit(1)


# =============================================================================
# Command: devops ai agents
# =============================================================================


def _write_stubs(repo: Path, stubs: list[str]) -> list[Path]:
    """Scaffold and render pointer stubs, printing section and path info."""
    from devops_cli.ai.instruction_generator import scaffold_agent_instructions
    from devops_cli.lang import MESSAGES

    if not stubs:
        return []
    written = scaffold_agent_instructions(repo, force=True, template=True, files=stubs)
    for path in written:
        print_section(f" {path.relative_to(repo)} ", style="accent")
        print_info(MESSAGES.ai.written_file.format(path=path.relative_to(repo)), prefix=False)
    return written


def _generate_agents_content(repo: Path, template: bool) -> str:
    """Generate AGENTS.md content via LLM or fallback template."""
    from devops_cli.ai.client import get_llm_client
    from devops_cli.ai.instruction_generator import generate_agents_md, parse_project_metadata
    from devops_cli.config.settings import load_settings
    from devops_cli.lang import MESSAGES

    meta = parse_project_metadata(repo)
    if template:
        return generate_agents_md(meta)

    settings = load_settings()
    try:
        client = get_llm_client("metadata", settings=settings)
        context = collect_project_context(repo)
    except Exception as exc:  # noqa: BLE001
        print_warning(f"LLM unavailable ({exc}), falling back to template.", prefix=False)
        return generate_agents_md(meta)

    print_info(
        MESSAGES.ai.generating_agents.format(target=f"[accent]{CONST_AGENTS_MD_FILENAME}[/accent]"),
        prefix=False,
    )
    system = _agents_system_prompt(meta)
    try:
        content = client.chat(system=system, user=_agent_prompt(context, CONST_AGENTS_MD_FILENAME))
    except Exception as exc:  # noqa: BLE001
        msg = MESSAGES.messages.llm_failed_template_fallback.format(exc=exc)
        print_warning(msg, prefix=False)
        return generate_agents_md(meta)
    if len(content) > CONST_AGENTS_MD_MAX_CHARS:
        msg = MESSAGES.ai.agents_md_over_cap.format(
            chars=len(content), cap=CONST_AGENTS_MD_MAX_CHARS
        )
        print_warning(msg, prefix=False)
        return generate_agents_md(meta)
    return content


@dry_run_class("request-plan")
@app.command()
def agents(
    repo: Annotated[
        Path,
        typer.Option("--repo", "-r", help=HELP.options.repo),
    ] = Path("."),
    template: Annotated[
        bool,
        typer.Option("--template", help=HELP.ai.template),
    ] = False,
    force: Annotated[
        bool,
        typer.Option("--force", help=HELP.ai.force),
    ] = False,
    files: Annotated[
        list[str] | None,
        typer.Option(
            "--file",
            "-f",
            show_default=", ".join(DEFAULT_AGENT_FILES),
            help=HELP.ai.generate_file,
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Generate LLM/Agent instruction files (AGENTS.md, CLAUDE.md, GEMINI.md, copilot-instructions.md)."""
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_agents

        planned = plan_ai_agents(repo=repo, template=template)
        render_request_plan("Plan for generating AI agent files", planned)
        return

    from devops_cli.lang import MESSAGES

    repo = repo.resolve()
    target_files = files if files is not None else list(DEFAULT_AGENT_FILES)

    valid_targets: list[str] = []
    for target in target_files:
        dest = (repo / target).resolve()
        if not (dest == repo or dest.is_relative_to(repo)):
            msg = MESSAGES.messages.target_path_outside_repo.format(dest=dest)
            print_error(msg, prefix=False)
            continue
        valid_targets.append(target)

    agents_dest = (repo / CONST_AGENTS_MD_FILENAME).resolve()
    has_agents = CONST_AGENTS_MD_FILENAME in valid_targets
    stub_targets = [t for t in valid_targets if t != CONST_AGENTS_MD_FILENAME]

    if has_agents and agents_dest.is_file() and not force:
        print_error(
            f"Refusing to overwrite existing {CONST_AGENTS_MD_FILENAME} without --force.",
            prefix=False,
        )
        _write_stubs(repo, stub_targets)
        raise typer.Exit(code=1)

    _write_stubs(repo, stub_targets)

    if has_agents:
        print_section(f" {CONST_AGENTS_MD_FILENAME} ", style="accent")
        content = _generate_agents_content(repo, template)
        if not content.endswith("\n"):
            content += "\n"
        write_text_file(agents_dest, content)
        print_info(
            MESSAGES.ai.written_file.format(path=agents_dest.relative_to(repo)), prefix=False
        )


_PERSONA_NAMES = [p.value for p in Persona]


def _handle_stream_part_delta(event: Any, processor: Any) -> None:
    """Handle thinking or text deltas from streaming events."""
    from pydantic_ai.messages import TextPartDelta, ThinkingPartDelta

    if isinstance(event.delta, ThinkingPartDelta):
        if not processor.in_think:
            processor.feed("<think>")
        if event.delta.content_delta:
            processor.feed(event.delta.content_delta)
    elif isinstance(event.delta, TextPartDelta):
        if processor.in_think:
            processor.feed("</think>")
        if event.delta.content_delta:
            processor.feed(event.delta.content_delta)


def _handle_stream_tool_call(
    event: Any,
    processor: Any,
    active_tool_calls: dict[str, tuple[str, dict[str, Any]]],
) -> None:
    """Track a tool call event during streaming."""
    if processor.in_think:
        processor.feed("</think>")
    part = event.part
    t_name = getattr(part, "tool_name", "")
    t_args = (
        getattr(part, "args_as_dict", lambda: {})()
        if hasattr(part, "args_as_dict")
        else getattr(part, "args", {})
    )
    call_id = getattr(part, "tool_call_id", t_name)
    active_tool_calls[call_id] = (
        t_name,
        t_args if isinstance(t_args, dict) else {},
    )


def _handle_stream_tool_result(
    event: Any,
    active_tool_calls: dict[str, tuple[str, dict[str, Any]]],
) -> None:
    """Print the completed tool execution and its result."""
    part = event.part
    call_id = getattr(part, "tool_call_id", "")
    t_name, t_args = active_tool_calls.pop(call_id, (getattr(part, "tool_name", "tool"), {}))
    res_content = getattr(part, "content", "")
    _print_chat_tool(t_name, t_args, res_content)


def stream_interactive_chat_turn(
    agent: Any,
    effective_prompt: str,
    message_history: list[Any],
    thinking: bool,
) -> None:
    """Execute streaming response with live thinking and output filtering."""
    import asyncio

    from pydantic_ai import AgentRunResultEvent
    from pydantic_ai.messages import (
        FunctionToolCallEvent,
        FunctionToolResultEvent,
        PartDeltaEvent,
    )

    from devops_cli.ai.thinking_stream import ThinkingStreamProcessor, strip_think_blocks

    processor = ThinkingStreamProcessor(
        show_thinking=thinking,
        console=get_console(),
    )
    active_tool_calls: dict[str, tuple[str, dict[str, Any]]] = {}

    async def _stream() -> None:
        async with agent.run_stream_events(
            effective_prompt, message_history=message_history
        ) as stream:
            async for event in stream:
                if isinstance(event, PartDeltaEvent):
                    _handle_stream_part_delta(event, processor)
                elif isinstance(event, FunctionToolCallEvent):
                    _handle_stream_tool_call(event, processor, active_tool_calls)
                elif isinstance(event, FunctionToolResultEvent):
                    _handle_stream_tool_result(event, active_tool_calls)
                elif isinstance(event, AgentRunResultEvent):
                    pass
            if processor.in_think:
                processor.feed("</think>")
            processor.flush()
            message_history.clear()
            message_history.extend(stream.all_messages())

    asyncio.run(_stream())
    reply = processor.clean_content
    if not reply.strip() and processor.thinking_content:
        # Model put all output in thinking tags; retrieve summary
        with managed_thread_event_loop():
            agent_res = agent.run_sync(effective_prompt, message_history=message_history)
        reply = strip_think_blocks(str(agent_res.output))
        if reply.strip():
            render_chat_response(reply.strip())
        message_history.clear()
        message_history.extend(agent_res.all_messages())
        return
    write_stdout("\n\n")


# =============================================================================
# Command: devops ai chat
# =============================================================================


def _run_interactive_chat_turn(
    agent: Any,
    thinking: bool,
    effective_prompt: str,
    message_history: list[Any],
    *,
    stream: bool,
) -> None:
    """Send one interactive chat turn and print its reply: streamed, or whole after the agent run."""
    from devops_cli.ai.thinking_stream import strip_think_blocks

    if stream:
        stream_interactive_chat_turn(agent, effective_prompt, message_history, thinking)
        return
    with managed_thread_event_loop():
        agent_res = agent.run_sync(
            effective_prompt,
            message_history=message_history,
        )
    for msg in agent_res.new_messages():
        if hasattr(msg, "parts"):
            for part in msg.parts:
                part_type = type(part).__name__
                if part_type == "ThinkingPart" and thinking:
                    _print_chat_thought(getattr(part, "content", ""))
                elif part_type == "ToolCallPart":
                    t_name = getattr(part, "tool_name", "")
                    t_args = (
                        getattr(part, "args_as_dict", lambda: {})()
                        if hasattr(part, "args_as_dict")
                        else getattr(part, "args", {})
                    )
                    _print_chat_tool(t_name, t_args if isinstance(t_args, dict) else {}, "")
    reply = strip_think_blocks(str(agent_res.output))
    if reply.strip():
        render_chat_response(reply.strip())
    message_history.clear()
    message_history.extend(agent_res.all_messages())


def _git_changed_paths(root: Path) -> tuple[str, ...]:
    """Return working-tree changed and untracked repository-relative paths."""
    from devops_cli.core.process import run_subprocess

    proc = run_subprocess(
        ["git", "-C", str(root), "status", "--porcelain"],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return ()
    paths: list[str] = []
    for raw_line in proc.stdout.splitlines():
        if len(raw_line) < 4:
            continue
        entry = raw_line[3:].strip()
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1].strip()
        if entry:
            paths.append(entry)
    return tuple(paths)


def resolve_chat_lens(
    persona: str | None,
    *,
    repo_dir: Path | None = None,
    changed_paths: Sequence[str] | None = None,
) -> tuple[Persona, Any]:
    """Resolve `--persona` (`auto`, explicit name, or omitted default) to Persona and LensChoice."""
    from devops_cli.ai.personas.lens import LensChoice, LensEvidence, select_lens

    if persona is None:
        return Persona.ARCHITECT, LensChoice(lens=Persona.ARCHITECT, rule_id="", source="default")
    if persona == "auto":
        paths = (
            tuple(changed_paths)
            if changed_paths is not None
            else _git_changed_paths(repo_dir or Path.cwd())
        )
        choice = select_lens(LensEvidence(paths=paths))
        if choice.lens is not None:
            return choice.lens, choice
        return Persona.ARCHITECT, LensChoice(lens=Persona.ARCHITECT, rule_id="", source="default")
    if persona not in _PERSONA_NAMES:
        print_error(
            f"Unknown persona {persona!r}. Choose: {', '.join(_PERSONA_NAMES)}, auto",
            prefix=False,
        )
        raise typer.Exit(1)
    choice = select_lens(LensEvidence(explicit_persona=persona))
    return choice.lens or Persona(persona), choice


def _run_chat_loop(
    agent: Any,
    *,
    persona_name: str,
    persona_title: str,
    thinking: bool,
    rag: bool,
    stream: bool,
    tools: bool,
    message_history: list[Any],
) -> None:
    """Run the interactive chat input/response loop."""
    import sys

    from devops_cli.lang import MESSAGES

    while True:
        try:
            user_input = get_console().input("[bold][accent]You:[/accent][/bold] ").strip()
        except EOFError, KeyboardInterrupt:
            print_info(f"\n[muted]{MESSAGES.messages.goodbye}[/muted]", prefix=False)
            break

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit", "/exit", "/quit"}:
            print_info("[muted]Goodbye.[/muted]", prefix=False)
            break

        effective_prompt = user_input
        if rag:
            rag_snippet = retrieve_rag_context(user_input, persona=persona_name)
            if rag_snippet:
                effective_prompt = f"{rag_snippet}\n\nUser Question: {user_input}"

        try:
            get_console().print(
                f"\n[bold][status.warn]{persona_title}:[/status.warn][/bold] ", end=""
            )
            sys.stdout.flush()
            _run_interactive_chat_turn(
                agent,
                thinking,
                effective_prompt,
                message_history,
                stream=stream and not tools,
            )
        except KeyboardInterrupt:
            print_info("\n[muted]Interrupted.[/muted]\n", prefix=False)
        except Exception as exc:  # noqa: BLE001
            print_error(f"\nError: {exc}\n", prefix=False)
            continue


@dry_run_class("request-plan")
@app.command()
def chat(
    persona: Annotated[
        str | None,
        typer.Option(
            "--persona",
            "-p",
            help=f"Persona to chat with: {', '.join(_PERSONA_NAMES)}, auto (default: architect)",
        ),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            "-m",
            help=HELP.options.model,
        ),
    ] = None,
    context_file: Annotated[
        Path | None,
        typer.Option(
            "--context",
            "-c",
            help=HELP.ai.context_file,
            exists=True,
            readable=True,
        ),
    ] = None,
    rag: Annotated[bool, typer.Option("--rag/--no-rag", help=HELP.ai.rag_context)] = True,
    stream: Annotated[bool, typer.Option("--stream/--no-stream", help=HELP.ai.stream)] = True,
    tools: Annotated[bool, typer.Option("--tools/--no-tools", help=HELP.ai.tools)] = True,
    thinking: Annotated[
        bool, typer.Option("--thinking/--no-thinking", help=HELP.ai.thinking)
    ] = True,
    prewarm: Annotated[bool, typer.Option("--prewarm/--no-prewarm", help=HELP.ai.prewarm)] = True,
    explain: Annotated[
        bool,
        typer.Option("--explain", "-e", help=HELP.ai.explain_chat),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Start an interactive chat with a Pydantic AI persona (tools, thinking, streaming, RAG)."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("rag")
        return

    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_chat

        planned_persona = Persona.ARCHITECT.value if persona is None else persona
        planned = plan_ai_chat(persona=planned_persona, model=model)
        render_request_plan(f"Plan for AI chat with persona '{planned_persona}'", planned)
        return

    from devops_cli.ai.client import (
        RequestPriority,
        current_request_priority,
        get_llm_client,
    )
    from devops_cli.ai.client.factory import build_agent
    from devops_cli.ai.personas import PERSONAS, chat_prompt_digest
    from devops_cli.ai.personas.lens import record_lens_choice
    from devops_cli.ai.tools import get_persona_tools
    from devops_cli.config.defaults import DEFAULT_CHAT_INVARIANTS
    from devops_cli.config.settings import load_settings

    resolved_persona, lens_choice = resolve_chat_lens(persona)
    persona_name = resolved_persona.value
    persona_def = PERSONAS[resolved_persona]
    prompt_digest = chat_prompt_digest(persona_def.chat_prompt)
    system = persona_def.chat_prompt
    if context_file is not None:
        system = system + "\n\n## Project Context\n\n" + context_file.read_text(encoding="utf-8")

    inv_section = "## Invariants\n" + "\n".join(f"- {inv}" for inv in DEFAULT_CHAT_INVARIANTS)
    system = f"{inv_section}\n\n{system}"

    settings = load_settings()
    task_config = settings.ai.for_task("chat")
    if model:
        task_config = task_config.model_copy(update={"model": model})
    client = get_llm_client(config=task_config, settings=settings)

    if prewarm and client._config.provider == "ollama":
        ollama_urls = client._config.get_ollama_urls
        if ollama_urls:
            n_nodes = len(ollama_urls)
            print_info(
                f"[muted]Prewarming model '{client.model}' in background across "
                f"{n_nodes} node(s)...[/muted]",
                prefix=False,
            )
            client.preload_models(blocking=False)

    agent_tools = get_persona_tools(persona_name) if tools else []
    agent = build_agent(
        task="chat",
        model=model,
        system_prompt=system,
        tools=agent_tools,
        settings=settings,
        name="chat",
    )
    message_history: list[Any] = []

    print_section(
        f" [bold][status.warn]{persona_def.title}[/status.warn][/bold] (Pydantic Agent)  "
        f"[muted]{client.backend_info} / {client.model}[/muted] ",
        style="status.warn",
    )
    print_info(
        "[muted]Type your message and press Enter. Ctrl+C or [bold]exit[/bold] to quit.[/muted]\n",
        prefix=False,
    )

    with trace_span("ai.chat") as chat_span:
        record_lens_choice(
            lens_choice,
            caller="chat",
            span=chat_span,
            chat_prompt_digest=prompt_digest,
        )
        p_token = current_request_priority.set(RequestPriority.HIGH)
        try:
            _run_chat_loop(
                agent,
                persona_name=persona_name,
                persona_title=persona_def.title,
                thinking=thinking,
                rag=rag,
                stream=stream,
                tools=tools,
                message_history=message_history,
            )
        finally:
            current_request_priority.reset(p_token)


# =============================================================================
# Command: devops ai bundle-models
# =============================================================================


@dry_run_class("no-external-request")
@app.command("bundle-models")
def bundle_models(
    output_dir: Annotated[
        Path | None,
        typer.Option("--output", "-o", help=HELP.ai.bundle_output_dir),
    ] = None,
) -> None:
    """Bundle Ollama model metadata into tarball for air-gapped DevContainers."""
    from devops_cli.ai.model_bundler import bundle_ollama_models

    count, manifest_path = bundle_ollama_models(output_dir=output_dir)
    print_success(f"Bundled {count} model(s) → [bold]{manifest_path}[/bold]")


# =============================================================================
# Command: devops ai token-count
# =============================================================================


@dry_run_class("no-external-request")
@app.command("token-count")
def token_count(
    target: Annotated[
        str | None,
        typer.Argument(help=HELP.ai.token_target),
    ] = None,
    model: Annotated[
        str,
        typer.Option("--model", "-m", help=HELP.options.model),
    ] = DEFAULT_TIKTOKEN_MODEL,
    budget: Annotated[
        int,
        typer.Option("--budget", "-b", help=HELP.ai.budget),
    ] = DEFAULT_DIFF_CHUNK_BUDGET,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> Any:
    """Calculate exact BPE tokens for text or files using tiktoken context budgeting."""
    from devops_cli.ai.context_budget import TokenBudgetReport, count_file_tokens, count_tokens

    content = target or ""
    p = Path(content)
    if p.exists() and p.is_file():
        num_tokens = count_file_tokens(p, model=model)
        raw_len = len(p.read_text(encoding="utf-8", errors="replace"))
        desc = f"File: {p}"
    else:
        num_tokens = count_tokens(content, model=model)
        raw_len = len(content)
        desc = f"Text snippet ({raw_len} chars)"

    fits = num_tokens <= budget
    report = TokenBudgetReport(
        text_length=raw_len,
        estimated_tokens=num_tokens,
        max_budget=budget,
        fits_budget=fits,
        model=model,
        chunk_count=max(1, math.ceil(num_tokens / max(1, budget))),
    )

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved)
        return report

    rows = [
        ["Target", desc],
        ["Model Encoding", model],
        ["Character Length", str(raw_len)],
        ["Estimated Tokens", str(num_tokens)],
        ["Token Budget Limit", str(budget)],
        [
            "Fits Budget",
            MESSAGES.ai.fits_budget_yes if fits else MESSAGES.ai.fits_budget_no,
        ],
    ]

    print_table(
        title=MESSAGES.ai.token_budget_title,
        columns=[("Property", "bold"), ("Value", "green" if fits else "red")],
        rows=rows,
        border_style="accent",
    )
    return report


# =============================================================================
# Command: devops ai spec
# =============================================================================


@dry_run_class("no-external-request")
@app.command("spec")
def spec_verify_cmd(
    spec_path: Annotated[
        Path | None,
        typer.Argument(help=HELP.ai.spec_path),
    ] = None,
    target_dir: Annotated[
        Path | None,
        typer.Option("--target", "-t", help=HELP.ai.target_dir),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Verify codebase against executable markdown architecture specification contracts."""
    from devops_cli.ai.spec import verify_architecture_spec

    report = verify_architecture_spec(
        spec_path=spec_path,
        target_dir=target_dir,
    )

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved)
        if report.failed_rules > 0:
            raise typer.Exit(1)
        return

    if report.failed_rules == 0:
        print_success(
            f"Architecture specification verified: {report.passed_rules} invariants satisfied."
        )
        return

    rows = []
    for r in report.rule_results:
        st_style = "green" if r.passed else "bold red"
        st_text = "PASS" if r.passed else "FAIL"
        rows.append([r.name, r.target_path, f"[{st_style}]{st_text}[/{st_style}]", r.details])

    print_table(
        title=f"Architecture Spec Invariants: {report.spec_name}",
        columns=["Rule", "Location", "Status", "Details"],
        rows=rows,
        border_style="status.error",
    )
    raise typer.Exit(1)


# =============================================================================
# Command: devops ai repomap
# =============================================================================


@dry_run_class("no-external-request")
@app.command("repomap")
def repomap_cmd(
    target_dir: Annotated[
        Path | None,
        typer.Option("--target", "-t", "--dir", "-d", help=HELP.ai.target_dir),
    ] = None,
    max_files: Annotated[
        int,
        typer.Option("--max-files", "-n", help=HELP.ai.max_files),
    ] = 100,
    include_tests: Annotated[
        bool,
        typer.Option("--include-tests", help=HELP.ai.include_tests),
    ] = False,
    multilingual: Annotated[
        bool,
        typer.Option("--multilingual", "-m", help=HELP.ai.multilingual),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Generate compact whole-repository AST symbol and relationship map."""
    from devops_cli.ai.repomap import generate_repo_map, render_repo_map_text

    maps = generate_repo_map(
        target_dir,
        max_files=max_files,
        include_tests=include_tests,
        multilingual=multilingual,
    )
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        payload = {"files_count": len(maps), "files": [f.to_dict() for f in maps]}
        emit_serialized(payload, resolved)
        return

    text = render_repo_map_text(maps)
    print_info(
        f"[bold]Repository AST Symbol Map[/bold] ({len(maps)} files mapped):\n",
        prefix=False,
    )
    write_stdout(text + "\n")


# =============================================================================
# Command: devops ai audit-library-usage
# =============================================================================


def _render_drift_report(
    report: Any,
    output_format: str = DEFAULT_TABLE_FORMAT,
    json_output: bool = False,
) -> None:
    """Render library drift findings to stdout in requested format or rich text format."""
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.to_dict(), resolved)
        return
    print_info(
        f"[bold]Library API Drift Audit[/bold] ({report.files_scanned} files, {report.total_calls_checked} calls, {report.breaking_count} breaking, {report.warning_count} warnings):\n",
        prefix=False,
    )
    for f in report.findings:
        color = "red" if f.is_breaking else "yellow"
        tag = "[BREAKING]" if f.is_breaking else "[WARNING]"
        write_stdout(f"[{color}]{tag}[/{color}] {f.file_path}:{f.line_number} {f.message}\n")


@dry_run_class("no-external-request")
@app.command("audit-library-usage")
def audit_library_usage_cmd(
    package: Annotated[
        str | None,
        typer.Option("--package", "-p", help=HELP.ai.package_name),
    ] = None,
    target_dir: Annotated[
        Path | None,
        typer.Option("--target", "-t", "--dir", "-d", help=HELP.ai.target_dir),
    ] = None,
    contracts_dir: Annotated[
        Path | None,
        typer.Option("--contracts-dir", help=HELP.ai.contracts_dir),
    ] = None,
    fail_on_breaking: Annotated[
        bool,
        typer.Option("--fail-on-breaking", help=HELP.ai.fail_on_breaking),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Audit workspace code for library API drift and deprecated calls."""
    from devops_cli.ai.analyze.cache import analysis_directory
    from devops_cli.ai.library.drift_auditor import LibraryDriftAuditor

    auditor = LibraryDriftAuditor(contracts_dir=contracts_dir)
    ws_dir = target_dir or Path.cwd()
    default_report_path = analysis_directory(Path.cwd()) / "api_drift_report.json"
    report = auditor.audit_workspace(
        ws_dir, package_filter=package, save_report_path=default_report_path
    )
    resolved = resolve_format(output_format, json_output=json_output)
    is_structured = resolved != CONST_OUTPUT_FORMAT_TABLE
    _render_drift_report(report, output_format=output_format, json_output=json_output)
    if report.save_error is not None:
        print_warning(
            f"Could not write the drift report to {default_report_path}: {report.save_error}",
            to_stderr=is_structured,
        )
    elif not is_structured:
        print_info(f"Drift report saved to {default_report_path}", prefix=False)

    if fail_on_breaking and report.breaking_count > 0:
        raise typer.Exit(code=1)


# =============================================================================
# Command: devops ai pack-context
# =============================================================================


@dry_run_class("no-external-request")
@app.command("pack-context")
def pack_context_cmd(
    target_path: Annotated[
        Path,
        typer.Argument(help=HELP.ai.pack_target_file),
    ],
    referenced: Annotated[
        str | None,
        typer.Option("--referenced", "-r", help=HELP.ai.referenced_symbols),
    ] = None,
    max_tokens: Annotated[
        int,
        typer.Option("--max-tokens", help=HELP.ai.max_tokens),
    ] = 1500,
    strip_private: Annotated[
        bool,
        typer.Option("--strip-private/--no-strip-private", help=HELP.ai.strip_private),
    ] = True,
    skeletonize: Annotated[
        bool,
        typer.Option("--skeletonize/--no-skeletonize", help=HELP.ai.skeletonize),
    ] = True,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Pack and prune source code context to fit token budget while preserving signatures."""
    from devops_cli.ai.context_packer import ContextPacker, PackingConfig

    ref_symbols = [s.strip() for s in referenced.split(",") if s.strip()] if referenced else None
    config = PackingConfig(
        max_tokens=max_tokens,
        strip_private=strip_private,
        skeletonize=skeletonize,
    )
    packer = ContextPacker(default_config=config)
    packed = packer.pack_file(target_path, referenced_symbols=ref_symbols)

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(packed.model_dump(), resolved)
    else:
        print_info(
            f"[bold]Packed Context[/bold]: {packed.original_tokens} -> {packed.packed_tokens} tokens "
            f"({int(packed.reduction_ratio * 100)}% reduction, "
            f"pruned: {len(packed.pruned_symbols)}, preserved: {len(packed.preserved_symbols)})\n",
            prefix=False,
        )
        write_stdout(packed.content + "\n")


# =============================================================================
# Command: devops ai read
# =============================================================================


def _handle_inspect_read(
    target_path: Path,
    level: int | None,
    lines: str | None,
    symbol: str | None,
    format_type: str,
    as_json: bool,
    repo: Path | None = None,
) -> None:
    import json

    from devops_cli.ai.inspection import FocalLevel, generate_semantic_outline

    if level is not None:
        focal_level = FocalLevel(level)
    elif symbol or lines:
        focal_level = FocalLevel.DEEP_FOCAL
    else:
        focal_level = FocalLevel.STRUCTURAL

    outline = generate_semantic_outline(
        target_path,
        level=focal_level,
        lines=lines or "",
        symbol=symbol or "",
        repo_root=repo,
    )
    if as_json or format_type.lower() == "json":
        write_stdout(json.dumps(outline.model_dump(), indent=2) + "\n")
    else:
        write_stdout(outline.to_display_text() + "\n")


def _handle_raw_read(
    target_path: Path,
    lines: str | None,
    format_type: str,
    as_json: bool,
    repo: Path | None = None,
) -> None:
    import json

    from devops_cli.ai.inspection import (
        _parse_line_range_arg,
        _validate_inspect_path,
        estimate_tokens,
    )

    resolved, _ = _validate_inspect_path(target_path, repo_root=repo)
    content = resolved.read_text(encoding="utf-8", errors="replace")
    all_lines = content.splitlines()

    if lines:
        start, end = _parse_line_range_arg(lines, len(all_lines))
        sliced = all_lines[start - 1 : end]
        content = "\n".join(sliced) + "\n"

    if as_json or format_type.lower() == "json":
        data = {
            "path": str(target_path),
            "lines": len(content.splitlines()),
            "tokens": estimate_tokens(content),
            "content": content,
        }
        write_stdout(json.dumps(data, indent=2) + "\n")
    else:
        write_stdout(content + ("\n" if not content.endswith("\n") else ""))


@dry_run_class("no-external-request")
@app.command("read", help=HELP.ai.read_cmd)
def read_cmd(
    target_path: Annotated[
        Path,
        typer.Argument(help=HELP.ai.read_path),
    ],
    inspect: Annotated[
        bool,
        typer.Option("--inspect", "-i", help=HELP.ai.read_inspect),
    ] = False,
    level: Annotated[
        int | None,
        typer.Option("--level", "-l", help=HELP.ai.read_level),
    ] = None,
    lines: Annotated[
        str | None,
        typer.Option("--lines", "-L", help=HELP.ai.read_lines),
    ] = None,
    symbol: Annotated[
        str | None,
        typer.Option("--symbol", "-s", help=HELP.ai.read_symbol),
    ] = None,
    format: Annotated[
        ReadFormat,
        typer.Option(
            "--format",
            "-f",
            help="Output format: 'text', 'markdown', or 'json'.",
            case_sensitive=False,
        ),
    ] = ReadFormat.MARKDOWN,
    repo: Annotated[
        Path | None,
        typer.Option("--repo", "-r", help="Repository or workspace root directory."),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Inspect and read source code across 3 multi-scale focal zoom levels."""
    is_inspect = inspect or (level is not None) or (symbol is not None)
    if is_inspect:
        _handle_inspect_read(target_path, level, lines, symbol, format, json_output, repo=repo)
    else:
        _handle_raw_read(target_path, lines, format, json_output, repo=repo)


# =============================================================================
# Command: devops ai fetch-page
# =============================================================================


@dry_run_class("request-plan")
@app.command("fetch-page", help=HELP.ai.fetch_page_cmd)
def fetch_page_cmd(
    url: Annotated[str, typer.Argument(help=HELP.ai.fetch_page_url)],
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Read the text of one page through the browser server."""
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_fetch_page

        render_request_plan("Plan for fetching a page", plan_ai_fetch_page(url), described=True)
        return

    from devops_cli.ai.page_text import fetch_page_text
    from devops_cli.config.defaults import DEFAULT_PAGE_TEXT_MAX_CHARS

    page = fetch_page_text(url)
    header = [
        MESSAGES.ai.fetch_page_source.format(url=page.source_url),
        MESSAGES.ai.fetch_page_fetched.format(time=page.fetched_at.isoformat()),
    ]
    if page.truncated:
        header.append(MESSAGES.ai.fetch_page_truncated.format(limit=DEFAULT_PAGE_TEXT_MAX_CHARS))
    header.append(MESSAGES.ai.fetch_page_untrusted)
    write_stdout("\n".join(header) + "\n\n" + page.text + "\n")


# =============================================================================
# Command: devops ai ask-jev
# =============================================================================


def _format_jev_answer_lines(answer: Any) -> list[str]:
    """Format one JevAnswer into printable CLI output lines."""
    lines = [
        MESSAGES.ai.ask_jev_kind.format(kind=answer.kind.value),
        MESSAGES.ai.ask_jev_answer.format(answer=answer.answer),
    ]
    if answer.probability is not None:
        lines.append(MESSAGES.ai.ask_jev_probability.format(probability=answer.probability))
    if answer.score is not None:
        lines.append(MESSAGES.ai.ask_jev_score.format(score=answer.score))
    if answer.confidence is not None:
        lines.append(MESSAGES.ai.ask_jev_confidence.format(confidence=answer.confidence))
    lines.append(
        MESSAGES.ai.ask_jev_probabilities.format(
            probabilities=", ".join(f"{name}={p:.2f}" for name, p in answer.probabilities.items())
        )
    )
    lines.append(
        MESSAGES.ai.ask_jev_tokens.format(
            input_tokens=answer.input_tokens,
            output_tokens=answer.output_tokens,
            model=answer.model,
        )
    )
    lines.append(MESSAGES.ai.ask_jev_evidence)
    return lines


@dry_run_class("request-plan")
@app.command("ask-jev", help=HELP.ai.ask_jev)
def ask_jev_cmd(
    kind: Annotated[JevAskKind, typer.Argument(help=HELP.ai.ask_jev_kind)],
    question: Annotated[list[str], typer.Argument(help=HELP.ai.ask_jev_question)],
    context: Annotated[
        str,
        typer.Option("--context", "-c", help=HELP.ai.ask_jev_context),
    ],
    option: Annotated[
        list[str] | None,
        typer.Option("--option", "-o", help=HELP.ai.ask_jev_option),
    ] = None,
    level: Annotated[
        list[str] | None,
        typer.Option("--level", "-l", help=HELP.ai.ask_jev_level),
    ] = None,
    yes: Annotated[str, typer.Option("--yes", help=HELP.ai.ask_jev_yes)] = "",
    no: Annotated[str, typer.Option("--no", help=HELP.ai.ask_jev_no)] = "",
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Ask TypeSafe Jev one or more closed questions about required context evidence."""
    if len(question) > 1 and kind is not JevAskKind.NOUL:
        raise typer.BadParameter(
            MESSAGES.ai.ask_jev_single_question_kind.format(kind=kind.value),
            param_hint="'QUESTION'",
        )
    resolved = resolve_format(output_format, json_output=json)
    options, levels = option or [], level or []
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_ask_jev

        render_request_plan(
            MESSAGES.ai.ask_jev_plan_title,
            plan_ai_ask_jev(
                kind, question, context=context, options=options, levels=levels, yes=yes, no=no
            ),
            described=True,
        )
        return

    from devops_cli.ai.jev_ask import ask_jev

    result = ask_jev(
        kind, question, context=context, options=options, levels=levels, yes=yes, no=no
    )
    if resolved != DEFAULT_TABLE_FORMAT:
        payload = (
            [item.model_dump(mode="json") for item in result]
            if isinstance(result, list)
            else result.model_dump(mode="json")
        )
        emit_serialized(payload, resolved)
        return
    answers = result if isinstance(result, list) else [result]
    blocks = ["\n".join(_format_jev_answer_lines(item)) for item in answers]
    write_stdout("\n\n".join(blocks) + "\n")


# =============================================================================
# Command: devops ai diagram
# =============================================================================


@dry_run_class("no-external-request")
@app.command("diagram")
def diagram_cmd(
    diagram_type: Annotated[
        str,
        typer.Argument(help=HELP.ai.diagram_type),
    ] = "arch",
    target_dir: Annotated[
        Path | None,
        typer.Option("--target", "-t", "--dir", "-d", help=HELP.ai.target_dir),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Generate visual Mermaid architecture topology or STRIDE threat modeling diagrams."""
    from devops_cli.ai.diagram import generate_architecture_diagram, generate_threat_diagram

    if diagram_type.lower() == "threat":
        diag = generate_threat_diagram(target_dir)
    else:
        diag = generate_architecture_diagram(target_dir)

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(diag.to_dict(), resolved)
        return

    print_info(f"[bold]{diag.title}[/bold] (Mermaid Diagram):\n", prefix=False)
    write_stdout(f"```mermaid\n{diag.mermaid_code}\n```\n")


# =============================================================================
# Command: devops ai prompt-eval
# =============================================================================


@dry_run_class("request-plan")
@app.command("prompt-eval")
def prompt_eval_cmd(
    producer: Annotated[
        str,
        typer.Option("--producer", "-p", help=HELP.ai.eval_review),
    ] = "devsecops",
    dataset: Annotated[
        Path | None,
        typer.Option("--dataset", "-d", help=HELP.ai.dataset_path),
    ] = None,
    include_deterministic: Annotated[
        bool,
        typer.Option("--include-deterministic", help=HELP.ai.include_deterministic),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Count the review verdicts the feedback dataset records for one producer's findings.

    The counts are reported for each labeller, and a label a deterministic check wrote is left
    out unless --include-deterministic: it is a machine's label, not a person's.
    """
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_prompt_eval

        planned = plan_ai_prompt_eval(producer=producer, dataset=dataset)
        resolved = resolve_format(output_format, json_output=json_output)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized(
                {"dry_run": True, "producer": producer, "requests": [r.__dict__ for r in planned]},
                resolved,
            )
            return
        render_request_plan(
            f"Plan for AI prompt evaluation for '{producer}' (BENCHMARK_DRY_RUN)", planned
        )
        return

    from devops_cli.ai.prompt_eval import evaluate_persona_prompts

    res = evaluate_persona_prompts(
        producer=producer, dataset_path=dataset, include_deterministic=include_deterministic
    )
    saved = record_run(
        Mechanism.PROMPT_EVAL,
        setup={"producer": res.producer, "include_deterministic": include_deterministic},
        subject={"dataset_digest": res.dataset_digest, "records": res.total_cases},
        results=res.to_dict(),
    )
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(res.to_dict(), resolved)
        announce_run(saved, to_stderr=True)
        return

    print_info(
        f"[bold]Recorded Verdicts — {res.producer}[/bold] ({res.total_cases} records)",
        prefix=False,
    )
    print_table(
        columns=["Metric", "Result"],
        rows=[
            ["Recorded invalidations", str(res.labelled_invalidated)],
            ["Recorded verifications", str(res.labelled_verified)],
            *(
                [f"Excluded: labelled by {labeller}", str(count)]
                for labeller, count in res.excluded_labels.items()
            ),
        ],
        border_style="accent",
    )
    print_table(
        title="By labeller",
        columns=["Labeller", "Invalidated", "Verified"],
        rows=[
            [labeller, *(str(counts[field]) for field in counts)]
            for labeller, counts in res.by_labeller.items()
        ],
        border_style="accent",
    )
    announce_run(saved)


# =============================================================================
# Command: devops ai chat-eval
# =============================================================================


@dry_run_class("request-plan")
@app.command("chat-eval")
def chat_eval_cmd(
    corpus: Annotated[
        Path | None,
        typer.Option("--corpus", "-c", help="Path to a JSON chat evaluation corpus manifest."),
    ] = None,
    check_corpus: Annotated[
        bool,
        typer.Option("--check-corpus", help="Validate the corpus manifest and print item counts."),
    ] = False,
    model: Annotated[
        str | None,
        typer.Option("--model", "-m", help=HELP.options.model),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Measure selected persona lens chat prompts against the generic prompt on a fixed corpus."""
    from devops_cli.ai.personas.chat_eval import load_chat_eval_corpus

    manifest = load_chat_eval_corpus(corpus)
    resolved = resolve_format(output_format, json_output=json_output)

    if check_corpus:
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized(
                {
                    "threshold": manifest.threshold,
                    "items": [
                        {"id": item.id, "expected_facts": len(item.expected_facts)}
                        for item in manifest.items
                    ],
                },
                resolved,
            )
            return
        print_table(
            title=f"Chat Eval Corpus ({len(manifest.items)} items, threshold {manifest.threshold:.2f})",
            columns=["Item ID", "Expected Facts"],
            rows=[[item.id, str(len(item.expected_facts))] for item in manifest.items],
            border_style="accent",
        )
        return

    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_chat_eval

        planned = plan_ai_chat_eval(corpus=corpus, model=model)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized(
                {"dry_run": True, "requests": [r.__dict__ for r in planned]},
                resolved,
            )
            return
        render_request_plan("Plan for AI persona chat evaluation (BENCHMARK_DRY_RUN)", planned)
        return

    from devops_cli.ai.client import get_llm_client
    from devops_cli.ai.personas.chat_eval import evaluate_chat_corpus
    from devops_cli.ai.personas.lens import load_lens_rules
    from devops_cli.ai.run_store import digest as content_digest
    from devops_cli.config.settings import load_settings

    settings = load_settings()
    task_config = settings.ai.for_task("chat")
    if model:
        task_config = task_config.model_copy(update={"model": model})
    client = get_llm_client(config=task_config, settings=settings)

    report = evaluate_chat_corpus(manifest, client=client)
    rules_digest = content_digest([rule.__dict__ for rule in load_lens_rules()])
    saved = record_run(
        Mechanism.CHAT_EVAL,
        setup={
            "model": client.model,
            "temperature": getattr(task_config, "temperature", None),
            "threshold": manifest.threshold,
            "selector_rules_digest": rules_digest,
        },
        subject={"corpus_digest": report.corpus_digest, "items": report.items},
        results=report.model_dump(mode="json"),
    )

    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(mode="json"), resolved)
        announce_run(saved, to_stderr=True)
        return

    print_table(
        title=f"Chat Eval Results ({report.items} items)",
        columns=["Metric", "Value"],
        rows=[
            ["Generic pass rate", f"{report.generic_pass_rate:.1%}"],
            ["Lens pass rate", f"{report.lens_pass_rate:.1%}"],
            ["Difference", f"{report.difference:+.3f}"],
            ["Threshold", f"{report.threshold:.2f}"],
            ["Verdict", report.summary],
        ],
        border_style="accent",
    )
    announce_run(saved)


# =============================================================================
# Command: devops ai test-gen
# =============================================================================


@dry_run_class("no-external-request")
@app.command("test-gen")
def test_gen_cmd(
    target_file: Annotated[
        Path,
        typer.Argument(help=HELP.ai.target_file),
    ],
    function_name: Annotated[
        str | None,
        typer.Option("--function", "-f", help=HELP.ai.test_function),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Generate failing pytest unit test scaffolds for functions or source files."""
    from devops_cli.ai.test_gen import synthesize_unit_tests

    res = synthesize_unit_tests(target_file, function_filter=function_name)
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(res.to_dict(), resolved)
        return

    print_success(f"Generated {res.test_count} unit test scaffold(s) for {res.target_file}:")
    write_stdout(f"```python\n{res.test_code}\n```\n")


# =============================================================================
# Command: devops ai chaos-model
# =============================================================================

app.command("chaos-model", help=HELP.ai.chaos_model)(run_chaos_model_cmd)

# =============================================================================
# Command: devops ai constellation, quiesce, failover, resume
# =============================================================================

app.command("quiesce", help=HELP.ai.quiesce)(run_quiesce_cmd)
app.command("failover", help=HELP.ai.failover)(run_failover_cmd)
app.command("resume", help=HELP.ai.resume)(run_resume_cmd)
app.command("constellation", help=HELP.ai.constellation)(run_constellation_cmd)
app.command("agent-audit", help=HELP.ai.agent_audit)(run_agent_audit_cmd)
