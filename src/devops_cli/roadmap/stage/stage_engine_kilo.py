"""Headless Kilo CLI stage engine adapter behind `stage_job_phases` (#7269)."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from devops_cli.ai.client.models import spend_limit_error
from devops_cli.ai.pydantic_ai_bridge import _resolve_remote_provider_endpoint
from devops_cli.config.constants import CONST_GITHUB_AGENT_REFUSED_ENV
from devops_cli.config.settings import Settings, get_ai_api_key
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions.tools import DependencyError
from devops_cli.lang import MESSAGES
from devops_cli.output import print_muted
from devops_cli.roadmap.agent_run import ToolOutcome
from devops_cli.roadmap.stage.stage_end import StageEnd
from devops_cli.security.sanitizer import mask_secrets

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
    if resolved_name.startswith("openai-chat:"):
        model_id = resolved_name.removeprefix("openai-chat:")
    elif ":" in resolved_name:
        model_id = resolved_name.partition(":")[2]
    else:
        model_id = model_name
    api_key = get_ai_api_key(task_settings)
    return model_id, base_url, api_key


def _kilo_config_json(model_id: str, base_url: str | None, api_key: str | None) -> str:
    """Build isolated `KILO_CONFIG_CONTENT` targeting the stage OpenAI-compatible gateway."""
    options: dict[str, str] = {}
    if base_url:
        options["baseURL"] = base_url
    if api_key:
        options["apiKey"] = api_key
    config = {
        "$schema": "https://app.kilo.ai/config.json",
        "mcp": {"devops-cli": {"enabled": False}},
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


def _event_tokens(event: dict[str, object]) -> tuple[int, int]:
    tokens = event.get("tokens")
    if not isinstance(tokens, dict):
        return 0, 0
    inp = tokens.get("input") or tokens.get("input_tokens") or 0
    out = tokens.get("output") or tokens.get("output_tokens") or 0
    return (
        inp if isinstance(inp, int) and inp > 0 else 0,
        out if isinstance(out, int) and out > 0 else 0,
    )


def _parse_json_events(stdout: str) -> tuple[int, int, int, int, int | None, str]:
    """Extract `(requests, tool_calls, input_tokens, output_tokens, http_status, error_text)`.

    Never trusts arbitrary model prose; aggregates only numeric event fields and HTTP status.
    """
    requests = 0
    tool_calls = 0
    input_tokens = 0
    output_tokens = 0
    http_status: int | None = None
    error_text = ""
    for line in stdout.splitlines():
        event = _decode_event(line)
        if event is None:
            continue
        kind = str(event.get("type") or "")
        requests += int(kind == "step_finish")
        tool_calls += int(kind == "tool_use")
        if kind == "error":
            status = event.get("status") or event.get("statusCode")
            if isinstance(status, int):
                http_status = status
            msg = event.get("message") or event.get("error")
            if isinstance(msg, str):
                error_text = msg
        inp, out = _event_tokens(event)
        input_tokens += inp
        output_tokens += out
    return requests, tool_calls, input_tokens, output_tokens, http_status, error_text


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
    except subprocess.TimeoutExpired:
        return KiloRunMetrics(end=StageEnd.TIMEOUT)
    except FileNotFoundError, DependencyError:
        return KiloRunMetrics(end=StageEnd.SETUP)

    requests, tool_calls, input_tokens, output_tokens, http_status, error_text = _parse_json_events(
        completed.stdout
    )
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
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    combined_error = f"{error_text}\n{completed.stderr}".strip()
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
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
