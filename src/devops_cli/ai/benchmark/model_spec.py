"""Model spec parsing for benchmark commands and runners."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from devops_cli.config.settings import AIConfig

# The text that makes a model part a URL with a scheme. A model name holds no such text, so an
# entry whose model part holds it is a URL whose userinfo password reads as a model name (#12161).
_SCHEME_SEPARATOR: Final[str] = "://"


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


def _has_at_sign_after_authority(endpoint: str) -> bool:
    """Whether an endpoint holds an at-sign in the text after its authority.

    The authority is the text after `://` up to the first `/`, `?` or `#`. An at-sign after it
    means the authority ended inside a password-like part, so the text before the slash can pass
    as a host and a port (#12193).
    """
    scheme_end = endpoint.find(_SCHEME_SEPARATOR)
    if scheme_end < 0:
        return False
    rest = endpoint[scheme_end + len(_SCHEME_SEPARATOR) :]
    for index, char in enumerate(rest):
        if char in "/?#":
            return "@" in rest[index:]
    return False


def _refuse_unsafe_entry(entry: str, position: int, *, default: bool = False) -> None:
    """Refuse an entry that can carry a comma of a URL, or a URL in its model part.

    The error is a `ValidationError`, which is a `ValueError`. Its message names the position of
    the entry, or `ai.model` when `default` is true, and holds no text of the value (#12161,
    #12193).
    """
    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.http.urls import validate_http_url
    from devops_cli.lang import ERRORS

    if default:
        message, query_message, field = (
            ERRORS.ai.benchmark_default_model,
            ERRORS.ai.benchmark_default_model_endpoint_query,
            "ai.model",
        )
    else:
        message, query_message, field = (
            ERRORS.ai.benchmark_model_entry.format(position=position),
            ERRORS.ai.benchmark_model_endpoint_query.format(position=position),
            "models",
        )

    model, endpoint = parse_model_spec(entry)
    if _SCHEME_SEPARATOR in model:
        raise ValidationError(message, field=field)
    if not endpoint:
        return
    if validate_http_url(endpoint) is None or _has_at_sign_after_authority(endpoint):
        raise ValidationError(message, field=field)
    if "?" in endpoint or "#" in endpoint:
        raise ValidationError(query_message, field=field)


def parse_model_list(models: str | None, default_model: str | None = None) -> list[str]:
    """Parse comma-separated model string into list of models.

    Refuse an entry whose model part holds a URL, and an entry whose endpoint is not an HTTP or
    HTTPS URL with no query and no fragment. The default model takes the same checks. The check
    reads the URL only and sends no request.
    """
    if models:
        entries: list[str] = []
        for position, raw in enumerate(models.split(","), 1):
            entry = raw.strip()
            if not entry:
                continue
            _refuse_unsafe_entry(entry, position)
            entries.append(entry)
        if entries:
            return entries
    if default_model is not None:
        _refuse_unsafe_entry(default_model, 1, default=True)
        return [default_model]
    return []


__all__ = [
    "configured_provider",
    "parse_model_list",
    "parse_model_spec",
]
