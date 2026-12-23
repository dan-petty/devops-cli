"""Throughput sweep against LLM gateway backends, run inside the gateway pod.

The inference backends admit traffic only from the gateway, so `devops ai gateway tune` runs this
module's source in an ephemeral Python container attached to the gateway pod, where it shares the
pod's network identity. It therefore uses the standard library alone: that container has none of
this project's dependencies installed.

Each deployment is measured on its own, directly through its OpenAI-compatible chat API, so the
gateway's routing does not decide which backend a request reaches. Two passes separate what the
server can do from what the model chooses to do:

- Capacity: fixed-length replies (`ignore_eos`, honoured by vLLM) at rising concurrency, as
  completion tokens per second.
- Cost: natural-length replies, as completion tokens per request.

Every request starts with a unique prefix. Identical prompts would let vLLM's prefix cache skip
prompt processing, which real review pages never get, and overstate its throughput.
"""

from __future__ import annotations

import json
import re
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable

# The module runs in a container that has only the standard library, so it imports no devops_cli code (gateway_tune.py).
from concurrent.futures import ThreadPoolExecutor  # noqa: TID251
from typing import Any

Post = Callable[[str, dict[str, Any], float], dict[str, Any]]
Get = Callable[[str, float], tuple[int, str]]

# Provider prefixes of LiteLLM model strings whose backends speak the OpenAI chat API.
_PREFIXES = ("openai/", "ollama_chat/", "ollama/", "hosted_vllm/")


def chat_target(model: str, api_base: str) -> tuple[str, str]:
    """Return the chat completions URL and the backend's own model name for a deployment.

    vLLM's api_base already ends in /v1; Ollama's is the server root, where the OpenAI-compatible
    API lives under /v1.
    """
    name = next((model[len(p) :] for p in _PREFIXES if model.startswith(p)), model)
    base = api_base.rstrip("/")
    if not base.endswith("/v1"):
        base = f"{base}/v1"
    return f"{base}/chat/completions", name


def _server_root(api_base: str) -> str:
    base = api_base.rstrip("/")
    return base.removesuffix("/v1")


def _validate_http_url(url: str) -> None:
    """Validate that url is a well-formed http or https endpoint."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        # The standard library's ValueError, not InvalidURLError: this module runs in a container
        # without devops_cli, and `_get_text` and `run_level` catch the error. Its text goes into
        # the sweep's `last_error`, so it does not name the URL, whose userinfo or query can hold
        # a credential.
        # ast-grep-ignore: no-bare-builtin-raise
        raise ValueError("Backend URL is not an http or https URL with a host.")


def _get_text(url: str, timeout: float) -> tuple[int, str]:
    try:
        _validate_http_url(url)
        # The module runs as source in the gateway pod's slim Python container, which has no
        # devops-cli package, so it cannot use devops_cli.http.entry (#595).
        # ast-grep-ignore: net-raw-http-client
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310  # nosec B310 # _validate_http_url allows only http and https
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except OSError, ValueError:
        return 0, ""


_VLLM_CACHE = re.compile(r"^vllm:cache_config_info\{(?P<labels>[^}]*)\}", re.MULTILINE)


def engine_info(api_base: str, get: Get = _get_text, timeout: float = 10.0) -> dict[str, Any]:
    """Identify the serving engine and, for vLLM, its KV-cache capacity in tokens."""
    root = _server_root(api_base)
    status, text = get(f"{root}/metrics", timeout)
    match = _VLLM_CACHE.search(text) if status == 200 else None
    if match:
        labels = dict(re.findall(r'(\w+)="([^"]*)"', match.group("labels")))
        blocks, size = labels.get("num_gpu_blocks", ""), labels.get("block_size", "")
        tokens = int(blocks) * int(size) if blocks.isdigit() and size.isdigit() else None
        return {"engine": "vllm", "kv_cache_tokens": tokens}
    status, _ = get(f"{root}/api/version", timeout)
    return {"engine": "ollama" if status == 200 else "unknown", "kv_cache_tokens": None}


def _post_json(url: str, body: dict[str, Any], timeout: float) -> dict[str, Any]:
    # The URL is a backend api_base from the gateway's own configuration, always http(s).
    _validate_http_url(url)
    request = urllib.request.Request(  # noqa: S310  # _validate_http_url allows only http and https
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    # The module runs as source in the gateway pod's slim Python container, which has no
    # devops-cli package, so it cannot use devops_cli.http.entry (#595).
    # ast-grep-ignore: net-raw-http-client
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310  # nosec B310 # _validate_http_url allows only http and https
        result: dict[str, Any] = json.load(response)
        return result


def run_level(
    url: str,
    model: str,
    prompt: str,
    max_tokens: int,
    *,
    concurrency: int,
    total: int,
    timeout: float,
    fixed_length: bool = False,
    post: Post = _post_json,
    return_replies: bool = False,
) -> dict[str, Any]:
    """Send ``total`` requests, ``concurrency`` at a time; report rate, tokens and latency.

    ``fixed_length`` asks the server to ignore end-of-sequence and always generate
    ``max_tokens``, so the level measures the server rather than the model's verbosity.
    """
    base: dict[str, Any] = {"model": model, "max_tokens": max_tokens, "temperature": 0}
    if fixed_length:
        base["ignore_eos"] = True

    def one(_: int) -> tuple[float, int | None, str | None, str | None]:
        content = f"Request {uuid.uuid4().hex}.\n{prompt}"
        body = {**base, "messages": [{"role": "user", "content": content}]}
        start = time.monotonic()
        try:
            resp = post(url, body, timeout)
            usage = resp.get("usage") or {}
            choices = resp.get("choices") or []
            reply = ""
            if choices and isinstance(choices, list) and isinstance(choices[0], dict):
                msg = choices[0].get("message") or {}
                reply = str(msg.get("content") or "")
        except (OSError, ValueError) as exc:
            return time.monotonic() - start, None, f"{type(exc).__name__}: {exc}"[:200], None
        return time.monotonic() - start, int(usage.get("completion_tokens") or 0), None, reply

    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        outcomes = list(pool.map(one, range(total)))
    wall = time.monotonic() - start

    succeeded = [(lat, tok, rep) for lat, tok, _, rep in outcomes if tok is not None]
    result: dict[str, Any] = {
        "concurrency": concurrency,
        "requests": total,
        "errors": total - len(succeeded),
        "wall_seconds": round(wall, 3),
        "requests_per_second": round(len(succeeded) / wall, 4) if wall > 0 else 0.0,
        "p50_latency_seconds": (
            round(statistics.median(latency for latency, _, _ in succeeded), 3)
            if succeeded
            else None
        ),
        "completion_tokens": sum(tokens for _, tokens, _ in succeeded),
        "last_error": next((error for *_, error, _ in reversed(outcomes) if error), None),
    }
    if return_replies:
        result["replies"] = [rep for _, _, rep in succeeded if rep is not None]
    return result


def measure(
    deployments: list[dict[str, Any]],
    levels: list[int],
    rounds: int,
    prompt: str,
    max_tokens: int,
    timeout: float = 300.0,
    post: Post = _post_json,
    get: Get = _get_text,
    include_cost: bool = True,
    probes: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Measure each deployment in turn: its engine, capacity at every level, then its cost."""
    results: list[dict[str, Any]] = []
    for deployment in deployments:
        url, name = chat_target(deployment["model"], deployment["api_base"])
        engine = engine_info(deployment["api_base"], get)
        capacity = [
            run_level(
                url,
                name,
                prompt,
                max_tokens,
                concurrency=level,
                total=level * rounds,
                timeout=timeout,
                fixed_length=True,
                post=post,
            )
            for level in levels
        ]
        cost = (
            run_level(
                url,
                name,
                prompt,
                max_tokens,
                concurrency=1,
                total=rounds,
                timeout=timeout,
                post=post,
            )
            if include_cost
            else None
        )
        probes_result = None
        if probes:
            probes_result = {}
            for p in probes:
                p_name = p["name"]
                p_prompt = p["prompt"]
                p_max = p.get("max_tokens", max_tokens)
                p_rounds = p.get("rounds", rounds)
                probes_result[p_name] = run_level(
                    url,
                    name,
                    p_prompt,
                    p_max,
                    concurrency=1,
                    total=p_rounds,
                    timeout=timeout,
                    post=post,
                    return_replies=True,
                )
        results.append(
            {
                "deployment_id": deployment["deployment_id"],
                "engine": engine,
                "capacity": capacity,
                "cost": cost,
                "probes": probes_result,
            }
        )
    return results


def main(spec_json: str) -> None:
    """Entry point for the gateway pod: print the sweep's results as JSON."""
    print(json.dumps(measure(**json.loads(spec_json))))
