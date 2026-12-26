"""PydanticAI Standardized Agent Framework adapter and bridge."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, cast

from pydantic_ai.concurrency import AnyConcurrencyLimit
from pydantic_ai.exceptions import UserError
from pydantic_ai.models.concurrency import limit_model_concurrency
from pydantic_ai.models.fallback import FallbackModel

from devops_cli.config.constants import (
    CONST_AI_CASCADE_PROVIDERS,
    CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS,
    CONST_AI_GATEWAY_DEFAULT_ROUTE,
    CONST_AI_GATEWAY_PROVIDER,
    CONST_AI_GATEWAY_URL_SETTINGS,
    CONST_AI_JEV_DEFAULT_BOOLEAN_THRESHOLD,
    CONST_AI_JEV_DEFAULT_ROUTE_THRESHOLD,
    CONST_AI_JEV_MODEL,
    CONST_AI_JEV_SYSTEM_ONE_PREFIXES,
    CONST_AI_PYDANTIC_MODEL_PREFIXES,
    CONST_URL_GITHUB_COPILOT_API_BASE,
    CONST_URL_TYPESAFE_API_BASE,
)
from devops_cli.config.settings import (
    AIConfig,
    Settings,
    get_ai_api_key,
    is_decision_model_name,
    is_jev_model_target,
    load_settings,
)
from devops_cli.exceptions import ConfigurationError

if TYPE_CHECKING:
    from openai.types.shared import ReasoningEffort

logger = logging.getLogger(__name__)


def _gateway_prefix(model_str: str) -> str | None:
    """The gateway (`litellm`) a model name's prefix names, or None."""
    prefix, sep, _ = model_str.partition(":")
    return prefix if sep and prefix in CONST_AI_GATEWAY_URL_SETTINGS else None


def _model_prefix_and_target(model_str: str, ai_cfg: AIConfig) -> tuple[str, str]:
    """The pydantic-ai prefix a remote model is inferred with, and the name it is sent under.

    A gateway prefix (`litellm:`) is kept. Under provider `gateway` every other
    name is a route of `ai.gateway_provider`'s gateway, sent whole as `LLMClient` sends it,
    even one whose text before its first colon names a provider (`mistral:7b` is an Ollama
    tag). Otherwise a name prefixed with a provider's name keeps that prefix, and any other
    name, as `devops-review` or `qwen3.8:27b`, takes the prefix `ai.provider` maps to.
    """
    from devops_cli.ai.providers import is_pydantic_ai_provider

    prefix, sep, target = model_str.partition(":")
    if sep and prefix in CONST_AI_GATEWAY_URL_SETTINGS:
        return prefix, target
    if ai_cfg.provider == CONST_AI_GATEWAY_PROVIDER:
        return ai_cfg.gateway_provider, model_str
    if sep and is_pydantic_ai_provider(prefix):
        return prefix, target
    if is_jev_model_target(model_str) and ai_cfg.provider == "ollama":
        return ai_cfg.gateway_provider, model_str
    return CONST_AI_PYDANTIC_MODEL_PREFIXES.get(ai_cfg.provider, ""), model_str


def _resolve_remote_provider_endpoint(
    model_str: str, active_settings: Settings
) -> tuple[str, str | None]:
    """The name pydantic-ai infers a remote model from, and its base URL.

    A gateway's model is inferred as an OpenAI chat model sent to that gateway's URL; any
    other is sent to `ai.api_base_url`, or to Copilot's API for provider `copilot` when that
    is unset.
    """
    ai_cfg = active_settings.ai
    prefix, target = _model_prefix_and_target(model_str, ai_cfg)
    if setting := CONST_AI_GATEWAY_URL_SETTINGS.get(prefix):
        gateway_url = getattr(ai_cfg, setting)
        if not gateway_url:
            raise ConfigurationError(
                f"No AI gateway URL configured. Run: devops config set ai.{setting} <url>",
                key=f"ai.{setting}",
            )
        return f"openai-chat:{target}", gateway_url
    copilot_base = CONST_URL_GITHUB_COPILOT_API_BASE if ai_cfg.provider == "copilot" else None
    typesafe_base = (
        CONST_URL_TYPESAFE_API_BASE if prefix in CONST_AI_JEV_SYSTEM_ONE_PREFIXES else None
    )
    name = f"{prefix}:{target}" if prefix else target
    return name, ai_cfg.api_base_url or copilot_base or typesafe_base


def _is_claude_group_name(name: str) -> bool:
    """Whether the prefixed `name` names a Claude group of a gateway (#7910).

    The last segment of the route names the model, so the alias (`claude-sonnet-5-5`), the
    provider-prefixed name (`anthropic/claude-sonnet-5-5`) and the gateway-prefixed name
    (`litellm:claude-sonnet-5-5`) all match.
    """
    _, _, route = name.partition(":")
    return route.rpartition("/")[2].startswith("claude-")


def served_by_claude_group(name: str) -> bool:
    """Whether `name`, the model that answered, names a Claude group (#8057). The answered name
    can hold no gateway prefix, so a name with no colon is read by its last segment."""
    if ":" in name:
        return _is_claude_group_name(name)
    return name.rpartition("/")[2].startswith("claude-")


def request_output_limit(name: str, ai_cfg: AIConfig) -> int | None:
    """The output token limit sent on a gateway request to `name` under `ai_cfg` (#8057):
    `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS` for a Claude group, else `ai_cfg.max_tokens`."""
    if served_by_claude_group(name):
        return CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS
    return ai_cfg.max_tokens


def gateway_reasoning_effort(model_str: str, ai_cfg: AIConfig) -> str | None:
    """The reasoning effort that a request of `model_str` under `ai_cfg` sends (#9214).

    It is the effort of the task, or of `ai`, for a chat model of a gateway: provider `gateway`, or
    a name with a gateway prefix. A decision model, a model of another provider and a config with
    no effort get None. The bridge sends this value and the reply cache key holds it, so a reply
    made at one effort never answers a call at another."""
    name = model_str.strip()
    to_gateway = ai_cfg.provider == CONST_AI_GATEWAY_PROVIDER or _gateway_prefix(name)
    if not to_gateway or is_decision_model_name(name):
        return None
    return ai_cfg.reasoning_effort or None


def _send_task_reasoning_effort(model_obj: Any, effort: str | None) -> None:
    """Set `effort`, from `gateway_reasoning_effort`, on the settings of a gateway chat model.

    The request sends the setting as `reasoning_effort`, and none when the task and `ai` set none,
    so the model then takes its own default (#7974). A structured call and an agent run both read
    the setting of the model, so each caller sends it with no branch of its own."""
    if not effort:
        return
    from pydantic_ai.models.openai import OpenAIChatModelSettings
    from pydantic_ai.settings import merge_model_settings

    model_obj._settings = merge_model_settings(
        model_obj.settings,
        OpenAIChatModelSettings(openai_reasoning_effort=cast("ReasoningEffort", effort)),
    )


def _claude_group_model(name: str, provider_factory: Any) -> Any:
    """The chat model of a Claude group on a gateway, with the profile that forbids a forced tool
    choice. A Claude model answers 400 to `tool_choice` `required`, which an agent with a tool
    output sends, and a gateway fallback then hides the 400 (#4205). With the profile, the agent
    sends `auto` and offers the same tools.

    The request sets `max_tokens`: a request that sets none gets the Anthropic default of 4096
    tokens, which cuts the reply of a stage plan before it holds a part (#4220).

    The request sets `parallel_tool_calls` false. The gateway maps it to the Anthropic setting
    `disable_parallel_tool_use`, so the model makes one tool call in a reply and the gateway
    joins no arguments of several calls into one JSON text that does not parse (#4228).

    A `CachePoint` of a user prompt becomes `cache_control` on the part before it (#7922).
    `_send_task_reasoning_effort` adds the reasoning effort of the task to these settings."""
    from pydantic_ai.models.openai import OpenAIChatModelSettings

    from devops_cli.ai.models.claude_group import ClaudeGroupChatModel

    settings = OpenAIChatModelSettings(
        max_tokens=CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS, parallel_tool_calls=False
    )
    provider_name, _, target = name.partition(":")
    return ClaudeGroupChatModel(
        target,
        provider=provider_factory(provider_name),
        profile={"supports_forced_tool_choice": False},
        settings=settings,
    )


def _is_jev_decision_name(name: str) -> bool:
    """Whether the prefixed `name` names a TypeSafe Jev or System One decision model."""
    return ":" in name and is_decision_model_name(name)


def _jev_decision_model(name: str, provider_factory: Any) -> Any:
    """The System One decision model for TypeSafe Jev (`typesafe/jev-1.14`), with its profile."""
    from pydantic_ai.models.system_one import SystemOneModel
    from pydantic_ai.profiles.typesafe import typesafe_model_profile

    _, _, target = name.partition(":")
    return SystemOneModel(
        target,
        provider=provider_factory("system-one"),
        profile=typesafe_model_profile(target),
    )


def _resolve_remote_inferred_model(
    model_str: str,
    active_settings: Settings,
    *,
    api_key: str | None = None,
) -> Any:
    """Infer a remote model that is sent to the endpoint its settings name.

    The provider's client dials at the configured level, and the connect checks each address:
    a request to an address that the level refuses raises SSRFBlockedError. Raises
    ConfigurationError naming the endpoint's setting when it has no URL, and naming
    `ai.provider` and `ai.model` when pydantic-ai cannot infer the model, rather than leaving
    pydantic-ai to send the prompts to the vendor's own endpoint.
    """
    from pydantic_ai.models import infer_model

    from devops_cli.ai.providers import create_pydantic_ai_provider

    name, base_url = _resolve_remote_provider_endpoint(model_str, active_settings)
    resolved_api_key = (
        (api_key or ("api-key-not-set" if base_url else None))
        if api_key is not None
        else get_ai_api_key(active_settings)
    )
    allow_private = active_settings.ai.allow_private_network
    to_gateway = bool(
        active_settings.ai.provider == CONST_AI_GATEWAY_PROVIDER or _gateway_prefix(model_str)
    )

    def _provider_factory(prov_name: str) -> Any:
        return create_pydantic_ai_provider(
            prov_name,
            base_url=base_url,
            api_key=resolved_api_key,
            allow_private_network=allow_private,
            gateway_caller=to_gateway,
        )

    try:
        if _is_jev_decision_name(name):
            model_obj = _jev_decision_model(name, _provider_factory)
        elif to_gateway and _is_claude_group_name(name):
            model_obj = _claude_group_model(name, _provider_factory)
        elif active_settings.ai.provider in ("copilot", "github_copilot"):
            from pydantic_ai.models.openai import OpenAIChatModel
            from pydantic_ai.profiles import ModelProfile
            from pydantic_ai.profiles.openai import openai_model_profile

            target_name = name.partition(":")[2] if ":" in name else name
            copilot_profile = cast(
                "ModelProfile",
                dict(openai_model_profile(target_name))
                | {"supports_json_schema_output": False, "supports_json_object_output": False},
            )
            model_obj = OpenAIChatModel(
                target_name,
                provider=_provider_factory("openai"),
                profile=copilot_profile,
            )
        else:
            model_obj = infer_model(name, provider_factory=_provider_factory)
        if to_gateway:
            if not _is_jev_decision_name(name):
                _send_task_reasoning_effort(
                    model_obj, gateway_reasoning_effort(model_str, active_settings.ai)
                )
                model_obj = _gateway_call_model(model_obj, active_settings.ai)
            setattr(model_obj, "served_by", base_url)
        elif "max_retries" not in getattr(model_obj, "unsupported_settings", ()):
            from pydantic_ai.settings import ModelSettings, merge_model_settings

            model_obj._settings = merge_model_settings(
                ModelSettings(max_retries=0), model_obj.settings
            )
        return model_obj
    except (UserError, ValueError, ImportError) as exc:
        # UserError: pydantic-ai knows no such model or has no key for it. ValueError: a name
        # left unprefixed, under a provider that maps to none, reads its tag's base as one.
        # ImportError: the prefix names a provider whose optional package is not installed.
        prefix = name.partition(":")[0] if ":" in name else "<none>"
        logger.debug("pydantic-ai cannot infer a model prefixed %r: %s", prefix, type(exc).__name__)
        raise ConfigurationError(
            f"ai.model {model_str!r} cannot be resolved for ai.provider "
            f"{active_settings.ai.provider!r}: {str(exc)[:256]}",
            key="ai.model",
        ) from exc


def _resolve_ollama_model(model_str: str, active_settings: Settings) -> Any:
    """Resolve an Ollama model on the configured cluster URLs, parameters and timeout.

    Its client dials at the configured level of these settings.
    """
    from devops_cli.ai.models.ollama import create_ollama_model

    ai_cfg = active_settings.ai
    return create_ollama_model(
        model_str,
        urls=ai_cfg.get_ollama_urls,
        temperature=ai_cfg.temperature,
        max_tokens=ai_cfg.max_tokens,
        reasoning_effort=ai_cfg.reasoning_effort,
        timeout=ai_cfg.timeout,
        ai_config=ai_cfg,
    )


def _gateway_call_model(model_obj: Any, ai_cfg: AIConfig) -> Any:
    """The chat model of a gateway group with the one retry layer of a gateway call (#5965): it
    goes to the gateway at most `ai.max_retries` + 1 times, under one deadline of
    `ai.request_timeout_seconds`. The gateway retries every other failure, except a call over the
    request limit of the key, which `RateLimitWait` sends again after a wait (#11247)."""
    from devops_cli.ai.models.gateway import GatewayCallModel

    return GatewayCallModel(
        model_obj,
        max_retries=ai_cfg.max_retries,
        request_timeout=ai_cfg.request_timeout_seconds,
        max_tokens=ai_cfg.max_tokens,
    )


def _resolve_string_model(
    model_str: str,
    active_settings: Settings,
    *,
    api_key: str | None = None,
) -> Any:
    """Resolve a model name: a gateway-prefixed one at its gateway under any provider, an
    `ollama:` one or any other under provider `ollama` on Ollama, the rest remotely."""
    if (
        not _gateway_prefix(model_str)
        and not is_decision_model_name(model_str)
        and (model_str.startswith("ollama:") or active_settings.ai.provider == "ollama")
    ):
        return _resolve_ollama_model(model_str, active_settings)
    return _resolve_remote_inferred_model(model_str, active_settings, api_key=api_key)


def _wrap_model_concurrency(model_obj: Any, model_concurrency: AnyConcurrencyLimit) -> Any:
    """Optionally wrap model instance with concurrency limiting."""
    return limit_model_concurrency(model_obj, model_concurrency) if model_concurrency else model_obj


def resolve_pydantic_ai_model(
    model: str | Any | None = None,
    settings: Settings | None = None,
    model_concurrency: AnyConcurrencyLimit = None,
    *,
    api_key: str | None = None,
) -> Any:
    """Resolve and configure native PydanticAI Model instance.

    Supports OllamaProvider with dynamic cluster URLs, fallback cascade models, Jev auto tool-call
    models (`auto` or `auto:<fallback_model>`), and automatic model inference across providers.
    """
    if model is None:
        return None

    from devops_cli.telemetry.library_spans import install_library_spans

    install_library_spans()
    if isinstance(model, (list, tuple)) or model == "cascade":
        seq = model if isinstance(model, (list, tuple)) else CONST_AI_CASCADE_PROVIDERS
        return build_fallback_cascade_model(
            seq, settings=settings, model_concurrency=model_concurrency
        )

    if not isinstance(model, str):
        return _wrap_model_concurrency(model, model_concurrency)

    active_settings = settings or load_settings()
    cleaned = model.strip()
    if cleaned == "auto" or cleaned.startswith("auto:"):
        fallback_target = (
            cleaned.split(":", 1)[1].strip()
            if cleaned.startswith("auto:")
            else active_settings.ai.model
        )
        if (
            not fallback_target
            or fallback_target == "auto"
            or is_decision_model_name(fallback_target)
        ):
            fallback_target = CONST_AI_GATEWAY_DEFAULT_ROUTE
        return build_auto_tool_model(
            fallback_target,
            settings=active_settings,
            model_concurrency=model_concurrency,
        )
    resolved = _resolve_string_model(cleaned, active_settings, api_key=api_key)
    return _wrap_model_concurrency(resolved, model_concurrency)


def _cascade_member(item: str | Any, ai_cfg: AIConfig) -> str | Any:
    """The model a cascade member names: a bare `litellm` is that gateway's default
    chat route, a bare `ollama` is `ai.model` on Ollama, and anything else is a model already."""
    if not isinstance(item, str):
        return item
    if item in CONST_AI_GATEWAY_URL_SETTINGS:
        return f"{item}:{CONST_AI_GATEWAY_DEFAULT_ROUTE}"
    if item == "ollama":
        return f"ollama:{ai_cfg.model.removeprefix('ollama:')}"
    return item


def build_fallback_cascade_model(
    models_or_providers: Sequence[str | Any] = CONST_AI_CASCADE_PROVIDERS,
    settings: Settings | None = None,
    model_concurrency: AnyConcurrencyLimit = None,
) -> Any:
    """Build a FallbackModel cascading across multiple providers or models.

    Tries each resolved model in sequence upon errors, by default LiteLLM's
    default chat route and then `ai.model` on Ollama (`_cascade_member`).
    """
    active_settings = settings or load_settings()
    resolved_models: list[Any] = []
    for item in models_or_providers:
        m = resolve_pydantic_ai_model(
            _cascade_member(item, active_settings.ai), settings=active_settings
        )
        if m is not None:
            resolved_models.append(m)

    if not resolved_models:
        return None
    if len(resolved_models) == 1:
        first = resolved_models[0]
        return limit_model_concurrency(first, model_concurrency) if model_concurrency else first

    fallback_model = FallbackModel(resolved_models[0], *resolved_models[1:])
    return (
        limit_model_concurrency(fallback_model, model_concurrency)
        if model_concurrency
        else fallback_model
    )


def build_auto_tool_model(
    language_model: str | Any,
    *,
    jev_model: str | Any | None = None,
    route_threshold: float = CONST_AI_JEV_DEFAULT_ROUTE_THRESHOLD,
    boolean_threshold: float = CONST_AI_JEV_DEFAULT_BOOLEAN_THRESHOLD,
    settings: Settings | None = None,
    model_concurrency: AnyConcurrencyLimit = None,
) -> Any:
    """Build an auto tool-call model that pairs TypeSafe Jev with a language model.

    Jev (`typesafe/jev-1.14`) handles closed-set tool calls and typed decisions in one System One
    request. When a route probability falls below `route_threshold` (`UnsureRoute`) or a route
    requires free-form text arguments (`UnfillableRoute`), `FallbackModel` hands the turn to
    `language_model`.
    """
    from pydantic_ai.exceptions import ModelAPIError
    from pydantic_ai.models.decision import DecisionHandOff, DecisionModelSettings

    active_settings = settings or load_settings()
    resolved_lm = resolve_pydantic_ai_model(language_model, settings=active_settings)
    decision_model = (
        resolve_pydantic_ai_model(CONST_AI_JEV_MODEL, settings=active_settings)
        if jev_model is None
        else resolve_pydantic_ai_model(jev_model, settings=active_settings)
    )
    if hasattr(decision_model, "_settings"):
        merged = dict(getattr(decision_model, "_settings", None) or {})
        merged.update(
            DecisionModelSettings(
                decision_route_threshold=route_threshold,
                decision_boolean_threshold=boolean_threshold,
            )
        )
        decision_model._settings = merged
    auto_model = FallbackModel(
        decision_model,
        resolved_lm,
        fallback_on=(DecisionHandOff, ModelAPIError, UserError),
    )
    return _wrap_model_concurrency(auto_model, model_concurrency)


def _has_current_thread_event_loop() -> bool:
    """Return whether the current thread already has a running or set event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        return True
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        return False
    return True


def close_thread_event_loop() -> None:
    """Close any non-running, non-closed event loop bound to the current thread."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        return
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        return
    if loop.is_running():
        return
    if not loop.is_closed():
        try:
            loop.run_until_complete(loop.shutdown_asyncgens())
            loop.run_until_complete(loop.shutdown_default_executor())
        finally:
            loop.close()
    asyncio.set_event_loop(None)


def close_model_http_client(model_obj: Any) -> None:
    """Close the HTTP clients of `model_obj` on the event loop of the thread. The next run of the
    model gets a new client (`provider_of_own_client`).

    A model closes the client of its provider when its context ends, and a fallback or wrapped
    model closes the clients of the models that it holds."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        return
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        return
    if loop.is_closed():
        return

    async def _enter_and_leave() -> None:
        async with model_obj:
            pass

    loop.run_until_complete(_enter_and_leave())


@contextmanager
def managed_thread_event_loop() -> Iterator[None]:
    """Close any thread-local event loop opened within the block by synchronous agent runs.

    Third-party `pydantic_graph._utils.get_event_loop()` binds a new event loop to the thread
    without closing it. A later `asyncio.run` resets the thread loop to `None`, leaving the old
    loop and its async generators unclosed until garbage collection.
    """
    had_loop = _has_current_thread_event_loop()
    try:
        yield
    finally:
        if not had_loop:
            close_thread_event_loop()


__all__ = [
    "build_auto_tool_model",
    "build_fallback_cascade_model",
    "close_model_http_client",
    "close_thread_event_loop",
    "managed_thread_event_loop",
    "resolve_pydantic_ai_model",
]
