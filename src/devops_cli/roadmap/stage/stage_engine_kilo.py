"""Headless Kilo CLI stage engine adapter behind `stage_job_phases` (#7269)."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

from devops_cli.ai.client.models import spend_limit_error
from devops_cli.ai.providers import is_pydantic_ai_provider
from devops_cli.ai.pydantic_ai_bridge import _resolve_remote_provider_endpoint
from devops_cli.ai.spend.ledger import track_request_spend
from devops_cli.config.constants import CONST_AI_GATEWAY_PROVIDER, CONST_GITHUB_AGENT_REFUSED_ENV
from devops_cli.config.settings import Settings, get_ai_api_key
from devops_cli.core.process import run_subprocess, stopped_child_stdout
from devops_cli.exceptions.tools import DependencyError
from devops_cli.lang import MESSAGES
from devops_cli.output import print_muted
from devops_cli.roadmap.agent_run import ToolOutcome
from devops_cli.roadmap.attempt_kill import AttemptKilled
from devops_cli.roadmap.stage.stage_end import StageEnd
from devops_cli.security.sanitizer import mask_secrets
from devops_cli.telemetry.instruments import AI_CALL_PATH_KILO_CLI

_KILO_BIN: Final[str] = "kilo"
_PROVIDER_ID: Final[str] = "gateway"


@dataclass(frozen=True)
class KiloRunMetrics:
    """Fixed end state and counts from one headless Kilo CLI stage invocation."""

    end: StageEnd
    requests: int = 0
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


def _gateway_endpoint(settings: Settings) -> tuple[str, str | None, str | None]:
    """Return `(model_name, base_url, api_key)` from the `stage` AI task configuration."""
    stage_ai = settings.ai.for_task("stage")
    model_name = stage_ai.model
    task_settings = settings.model_copy(update={"ai": stage_ai})
    resolved_name, base_url = _resolve_remote_provider_endpoint(model_name, task_settings)
    # A tag, as in `qwen3.8:27b`, is part of the name: only a provider prefix goes (#10341).
    prefix, separator, target = resolved_name.partition(":")
    model_id = target if separator and is_pydantic_ai_provider(prefix) else resolved_name
    api_key = get_ai_api_key(task_settings)
    return model_id, base_url, api_key


def _kilo_config_json(model_id: str, base_url: str, api_key: str | None) -> str:
    """Build isolated `KILO_CONFIG_CONTENT` targeting the stage OpenAI-compatible gateway."""
    options: dict[str, str] = {"baseURL": base_url}
    if api_key:
        options["apiKey"] = api_key
    config = {
        "$schema": "https://app.kilo.ai/config.json",
        "mcp": {"devops-cli": {"enabled": False}},
        # A subagent of the `task` tool sends model calls that print no `step_finish` event, so
        # the run would record no spend for them (#10289).
        "permission": {"task": "deny"},
        "provider": {
            _PROVIDER_ID: {
                "npm": "@ai-sdk/openai-compatible",
                "options": options,
                "models": {model_id: {"name": model_id}},
            }
        },
        "model": f"{_PROVIDER_ID}/{model_id}",
    }
    return json.dumps(config, separators=(",", ":"))


def _kilo_env(base_env: Mapping[str, str], config_content: str) -> dict[str, str]:
    """Build subprocess environment from the isolated clone env with GitHub secrets stripped."""
    cleaned = {
        key: value for key, value in base_env.items() if key not in CONST_GITHUB_AGENT_REFUSED_ENV
    }
    home = cleaned.get("HOME", "")
    if home:
        cleaned.setdefault("XDG_CONFIG_HOME", f"{home}/.config")
        cleaned.setdefault("XDG_DATA_HOME", f"{home}/.local/share")
        cleaned.setdefault("XDG_CACHE_HOME", f"{home}/.cache")
        cleaned.setdefault("XDG_STATE_HOME", f"{home}/.local/state")
    cleaned["KILO_CONFIG_CONTENT"] = config_content
    cleaned["KILO_TELEMETRY_LEVEL"] = "off"
    return cleaned


def _decode_event(line: str) -> dict[str, object] | None:
    stripped = line.strip()
    if not stripped.startswith("{"):
        return None
    try:
        parsed = json.loads(stripped)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


@dataclass(frozen=True)
class _StepTokens:
    """The tokens of one model reply in the terms of the spend ledger: the prompt count holds the
    cached tokens and the completion count holds the reasoning tokens."""

    prompt: int = 0
    completion: int = 0
    reasoning: int = 0
    cache_read: int = 0
    cache_write: int = 0


@dataclass(frozen=True)
class _KiloEvents:
    """What the JSON event lines of one Kilo run say. `steps` holds one entry for each reply."""

    steps: tuple[_StepTokens, ...] = ()
    tool_calls: int = 0
    http_status: int | None = None
    error_text: str = ""

    @property
    def input_tokens(self) -> int:
        return sum(step.prompt for step in self.steps)

    @property
    def output_tokens(self) -> int:
        return sum(step.completion for step in self.steps)


def _mapping(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def _count(value: object) -> int:
    return value if isinstance(value, int) and value > 0 else 0


def _step_tokens(event: dict[str, object]) -> _StepTokens:
    """The tokens of the `step_finish` event `event`, from `part.tokens`. Kilo counts the cached
    prompt tokens apart from `input`, and the reasoning tokens apart from `output` (#10289)."""
    tokens = _mapping(_mapping(event.get("part")).get("tokens"))
    cache = _mapping(tokens.get("cache"))
    cache_read, cache_write = _count(cache.get("read")), _count(cache.get("write"))
    reasoning = _count(tokens.get("reasoning"))
    return _StepTokens(
        prompt=_count(tokens.get("input")) + cache_read + cache_write,
        completion=_count(tokens.get("output")) + reasoning,
        reasoning=reasoning,
        cache_read=cache_read,
        cache_write=cache_write,
    )


def _parse_json_events(stdout: str) -> _KiloEvents:
    """Read the event lines of `stdout`.

    Never trusts arbitrary model prose; aggregates only numeric event fields and HTTP status.
    """
    steps: list[_StepTokens] = []
    tool_calls = 0
    http_status: int | None = None
    error_text = ""
    for line in stdout.splitlines():
        event = _decode_event(line)
        if event is None:
            continue
        kind = str(event.get("type") or "")
        if kind == "step_finish":
            steps.append(_step_tokens(event))
        tool_calls += int(kind == "tool_use")
        if kind == "error":
            status = event.get("status") or event.get("statusCode")
            if isinstance(status, int):
                http_status = status
            msg = event.get("message") or event.get("error")
            if isinstance(msg, str):
                error_text = msg
    return _KiloEvents(tuple(steps), tool_calls, http_status, error_text)


def _record_gateway_spend(events: _KiloEvents, *, model_id: str, base_url: str) -> None:
    """Record the spend of each model reply of the run. The `kilo` binary sends the requests, so
    no hook of a devops-cli client sees them (#10289)."""
    server = urlsplit(base_url).netloc or "unknown"
    for step in events.steps:
        track_request_spend(
            provider=CONST_AI_GATEWAY_PROVIDER,
            model=model_id,
            server=server,
            prompt_tokens=step.prompt,
            completion_tokens=step.completion,
            reasoning_tokens=step.reasoning,
            cache_read_tokens=step.cache_read,
            cache_write_tokens=step.cache_write,
            request_type="agent_run",
            stage="stage",
            call_path=AI_CALL_PATH_KILO_CLI,
        )


def _output_text(output: str | bytes | None) -> str:
    """The text that a stopped child wrote: a `TimeoutExpired` of the runner holds bytes."""
    if isinstance(output, bytes):
        return output.decode("utf-8", errors="replace")
    return output or ""


def run_kilo_stage_agent(
    clone: Path,
    *,
    env: dict[str, str],
    prompt: str,
    deadline: datetime,
    settings: Settings,
) -> KiloRunMetrics:
    """Execute `kilo run --auto --pure --format json` in `clone` until `deadline`."""
    remaining = int((deadline - datetime.now(UTC)).total_seconds())
    if remaining <= 0:
        return KiloRunMetrics(end=StageEnd.TIMEOUT)

    model_id, base_url, api_key = _gateway_endpoint(settings)
    if base_url is None:
        print_muted(
            MESSAGES.roadmap.stage_agent_stopped.format(
                end=StageEnd.SETUP.value, error="ConfigurationError", status="none"
            ),
            safe=True,
        )
        return KiloRunMetrics(end=StageEnd.SETUP)
    kilo_env = _kilo_env(env, _kilo_config_json(model_id, base_url, api_key))
    cmd = [
        _KILO_BIN,
        "run",
        "--auto",
        "--pure",
        "--format",
        "json",
        "--dir",
        str(clone),
        "--model",
        f"{_PROVIDER_ID}/{model_id}",
        prompt,
    ]
    try:
        completed = run_subprocess(
            cmd,
            cwd=clone,
            env=kilo_env,
            timeout=remaining,
            capture_output=True,
            text=True,
            check=False,
        )
    except subprocess.TimeoutExpired as expired:
        # The gateway billed each step that finished before the stop.
        partial = _parse_json_events(_output_text(expired.output))
        _record_gateway_spend(partial, model_id=model_id, base_url=base_url)
        return KiloRunMetrics(
            end=StageEnd.TIMEOUT,
            requests=len(partial.steps),
            tool_calls=partial.tool_calls,
            input_tokens=partial.input_tokens,
            output_tokens=partial.output_tokens,
        )
    except FileNotFoundError, DependencyError:
        return KiloRunMetrics(end=StageEnd.SETUP)
    except AttemptKilled as killed:
        # The gateway billed each step that finished before the SIGTERM (#10355).
        partial = _parse_json_events(_output_text(stopped_child_stdout(killed)))
        _record_gateway_spend(partial, model_id=model_id, base_url=base_url)
        raise

    events = _parse_json_events(completed.stdout)
    _record_gateway_spend(events, model_id=model_id, base_url=base_url)
    requests, tool_calls = len(events.steps), events.tool_calls
    if tool_calls > 0:
        line = MESSAGES.roadmap.agent_tool_call.format(
            number=tool_calls,
            tool=_KILO_BIN,
            outcome=ToolOutcome.OK.value,
        )
        print_muted(mask_secrets(line), safe=True)

    if completed.returncode == 0:
        return KiloRunMetrics(
            end=StageEnd.ENDED,
            requests=max(requests, 1),
            tool_calls=tool_calls,
            input_tokens=events.input_tokens,
            output_tokens=events.output_tokens,
        )

    http_status = events.http_status
    combined_error = f"{events.error_text}\n{completed.stderr}".strip()
    if spend_limit_error(http_status or 0, combined_error):
        end = StageEnd.SPEND_LIMIT
    elif requests == 0 and "not found" in combined_error.lower():
        end = StageEnd.SETUP
    else:
        end = StageEnd.PROVIDER
    print_muted(
        MESSAGES.roadmap.stage_agent_stopped.format(
            end=end.value,
            error="KiloCLIError",
            status="none" if http_status is None else http_status,
        ),
        safe=True,
    )
    return KiloRunMetrics(
        end=end,
        requests=requests,
        tool_calls=tool_calls,
        input_tokens=events.input_tokens,
        output_tokens=events.output_tokens,
    )
