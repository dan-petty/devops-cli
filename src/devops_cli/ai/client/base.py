"""Base provider mixin protocol and common interfaces."""

from __future__ import annotations

import re
from typing import cast

import httpx2

from devops_cli.ai.client.models import KEY_STOP_STATUSES, AIClientError, spend_limit_error
from devops_cli.config.constants import CONST_AI_GATEWAY_PROVIDER
from devops_cli.config.settings import AIConfig
from devops_cli.http.egress import EgressLevel, configured_level
from devops_cli.http.entry import http_client
from devops_cli.http.retry import ConnectRetryPolicy


def _reply_text(response: httpx2.Response) -> str:
    """The text of `response`, or empty for a reply that the transport closed without a read of
    its body."""
    try:
        return response.text
    except httpx2.ResponseNotRead:
        return ""


def _clean_http_error_body(raw_body: str) -> str:
    """Extract clean error text from HTTP response bodies, stripping HTML markup and title tags."""
    if not raw_body:
        return ""
    clean = raw_body.strip()
    if any(tag in clean.lower() for tag in ("<html", "<!doctype", "<head", "<body", "<div")):
        title_match = re.search(r"<title[^>]*>(.*?)</title>", clean, re.IGNORECASE)
        if title_match:
            title_text = title_match.group(1).strip()
            if title_text:
                return f"({title_text})"
        stripped = re.sub(r"<[^>]+>", " ", clean).strip()
        stripped = " ".join(stripped.split())
        return f"({stripped[:120]})" if stripped else "(HTML error response)"
    return clean[:256].replace("\n", " ")


class BaseLLMProviderMixin:
    """Base mixin declaring common client properties and methods for provider backends."""

    _config: AIConfig
    _api_key: str
    _request_timeout_seconds: float | None
    _transport: httpx2.BaseTransport | None
    _http_client: httpx2.Client | None
    _transport_client: httpx2.Client | None

    @property
    def backend_type(self) -> str:
        raise NotImplementedError

    @property
    def backend_host(self) -> str:
        raise NotImplementedError

    def _validate_base_url(self, base_url: str, purpose: str = "API") -> str:
        raise NotImplementedError

    def _request_timeout(self) -> httpx2.Timeout:
        raise NotImplementedError

    def _max_attempts(self) -> int:
        """Attempts per request: the configured `max_retries` plus the first, or five."""
        cfg = getattr(self, "_config", None)
        retries = getattr(cfg, "max_retries", None) if cfg is not None else None
        return int(retries) + 1 if retries is not None and int(retries) >= 0 else 5

    def _retries(self) -> int | ConnectRetryPolicy:
        """The retry rule of the client's transport. The LLM gateway retries a call and tries its
        fallbacks itself, so a gateway call goes again only when it did not reach the gateway
        (#5965). A call to another provider goes again after any transient failure."""
        if getattr(self._config, "provider", None) == CONST_AI_GATEWAY_PROVIDER:
            return ConnectRetryPolicy(self._max_attempts())
        return self._max_attempts()

    def _egress_level(self) -> EgressLevel:
        """The provider's URL comes from configuration: loopback, or private with the flag."""
        return configured_level(self._config)

    def _create_http_client(self, timeout: httpx2.Timeout | None = None) -> httpx2.Client:
        """Create a client of its own with the standard timeout and the native retry transport.

        The HTTP entry point builds it at the configured egress level; an error building it is raised,
        never answered with a client that skips the check.
        """
        if getattr(self, "_http_client", None) is not None:
            return cast("httpx2.Client", self._http_client)
        if getattr(self, "_transport", None) is not None:
            return http_client(
                level=self._egress_level(),
                transport=cast("httpx2.BaseTransport", self._transport),
                timeout=timeout or self._request_timeout(),
            )
        return http_client(
            level=self._egress_level(),
            timeout=timeout or self._request_timeout(),
            http2=True,
            retries=self._retries(),
        )

    def _shared_client(self) -> httpx2.Client:
        """Return the pooled HTTP client for this provider.

        Inference calls were each building their own connection pool, so every request
        paid for a fresh TCP handshake and TLS negotiation -- 247 ms per request against a
        remote endpoint, against 61 ms once the connection is reused.

        The client is shared and deliberately never closed by the caller; per-request
        concerns such as timeouts are passed to the request itself.
        """
        if getattr(self, "_http_client", None) is not None:
            return cast("httpx2.Client", self._http_client)
        if getattr(self, "_transport", None) is not None:
            if getattr(self, "_transport_client", None) is None:
                self._transport_client = http_client(
                    level=self._egress_level(),
                    transport=cast("httpx2.BaseTransport", self._transport),
                    timeout=self._request_timeout(),
                )
            return cast("httpx2.Client", self._transport_client)
        try:
            b_type = self.backend_type
        except Exception:  # noqa: BLE001
            b_type = "default"
        key = f"llm:{type(self).__name__}:{b_type}"
        return http_client(self._egress_level(), key=key, retries=self._retries())

    def _format_status_error(self, exc: httpx2.HTTPError, status: int) -> AIClientError:
        """Extract response body preview for HTTP status errors."""
        detail = ""
        try:
            from devops_cli.security.sanitizer import mask_secrets

            resp = getattr(exc, "response", None)
            raw_body = resp.text if resp is not None else ""
            cleaned = _clean_http_error_body(raw_body)
            if cleaned:
                detail = f": {mask_secrets(cleaned)}"
        except Exception:  # noqa: BLE001, S110
            pass
        return AIClientError(f"Provider request failed with HTTP {status}{detail}", status=status)

    def _format_network_error(self, exc: httpx2.HTTPError, failure: str) -> AIClientError:
        """Format network and transport errors with exception details."""
        from devops_cli.security.sanitizer import mask_secrets

        exc_msg = mask_secrets(str(exc)[:256])
        timed_out = isinstance(exc, httpx2.TimeoutException)
        if exc_msg:
            return AIClientError(
                f"{failure} ({exc.__class__.__name__}: {exc_msg})", timed_out=timed_out
            )
        return AIClientError(failure, timed_out=timed_out)

    def _provider_http_error(self, exc: httpx2.HTTPError, failure: str) -> AIClientError:
        """Format informative provider HTTP error with status code and sanitized detail."""
        from devops_cli.ai.client.models import credentials_error

        response = exc.response if isinstance(exc, httpx2.HTTPStatusError) else None
        status = response.status_code if response is not None else None
        if response is not None and status is not None:
            if (spent := spend_limit_error(status, _reply_text(response))) is not None:
                return spent
        if response is not None and status in KEY_STOP_STATUSES:
            provider_name = getattr(self._config, "provider", "AI")
            has_key = bool(getattr(self, "_api_key", None))
            return credentials_error(
                f"The {provider_name} provider", has_key=has_key, status=status
            )
        if status is not None:
            return self._format_status_error(exc, status)
        return self._format_network_error(exc, failure)

    def _connection_error(self, exc: Exception) -> AIClientError:
        raise NotImplementedError

    def _completion_limit(self) -> int | None:
        """Reply token limit: the smaller of the configured `max_tokens` and the call's cap."""
        from devops_cli.ai.client.network import completion_cap

        limits = [v for v in (getattr(self._config, "max_tokens", None), completion_cap.get()) if v]
        return int(min(limits)) if limits else None

    def _strip_think_blocks(self, text: str) -> str:
        raise NotImplementedError

    @classmethod
    def _load_and_increment_rr_index(cls, n: int) -> int:
        from devops_cli.ai.client.network import load_and_increment_rr_index

        return load_and_increment_rr_index(n)
