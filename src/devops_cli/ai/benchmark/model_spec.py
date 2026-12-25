"""Model spec parsing for benchmark commands and runners."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from devops_cli.config.settings import AIConfig


def parse_model_spec(entry: str) -> tuple[str, str | None]:
    """Parse a 'model[@endpoint]' specification.

    Returns (model, endpoint) where endpoint is None if '@' is not present in entry.
    """
    if "@" not in entry:
        return entry, None
    model, _, endpoint = entry.partition("@")
    return model, endpoint


def configured_provider(ai: AIConfig, endpoint: str) -> str | None:
    """The provider, `ollama` or `gateway`, of the configured server with the origin of
    `endpoint`, or None when the configuration names no such server."""
    from devops_cli.http.urls import get_url_origin

    origin = get_url_origin(endpoint)
    if origin is None:
        return None
    if origin in [get_url_origin(url) for url in ai.ollama_urls]:
        return "ollama"
    return "gateway" if origin == get_url_origin(ai.gateway_url or "") else None


def parse_model_list(models: str | None, default_model: str | None = None) -> list[str]:
    """Parse comma-separated model string into list of models."""
    if models:
        return [m.strip() for m in models.split(",") if m.strip()]
    if default_model is not None:
        return [default_model]
    return []


__all__ = [
    "configured_provider",
    "parse_model_list",
    "parse_model_spec",
]
