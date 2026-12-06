"""Native Pydantic Logfire structured AI observability bridge for devops-cli.

The bridge runs Logfire as a local SDK: its spans go to the cluster collector through the exporter
seam (`library_spans.library_span_processor`) and never to Logfire's cloud.
"""

from __future__ import annotations

import contextlib
import logging
import os
import threading

from pydantic import BaseModel

from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions.telemetry import LogfireConfigurationError
from devops_cli.security.sanitizer import PRIVATE_HOST_PATTERNS

logger = logging.getLogger(__name__)

_GLOBAL_LOGFIRE_BRIDGE: LogfireBridge | None = None
_BRIDGE_LOCK = threading.Lock()


class LogfireStatus(BaseModel):
    """Status model reporting the state of the Logfire bridge."""

    enabled: bool = False
    active_spans_count: int = 0


class LogfireBridge:
    """Manages the configuration, instrumentation and status of the local Logfire SDK."""

    def __init__(self) -> None:
        self._enabled: bool = False

    def configure(self, settings: Settings | None = None, console: bool = False) -> None:
        """Configure Logfire as a local SDK and activate the bridge.

        The bridge sets `send_to_logfire=False` and passes no token, so nothing goes to Logfire's
        cloud. It refuses to start while an `OTEL_EXPORTER_OTLP_*ENDPOINT` variable is set,
        because Logfire then adds a stock OTLP exporter beside the seam.
        """
        active_settings = settings or load_settings()
        from opentelemetry.sdk.environment_variables import (
            OTEL_EXPORTER_OTLP_ENDPOINT,
            OTEL_EXPORTER_OTLP_LOGS_ENDPOINT,
            OTEL_EXPORTER_OTLP_METRICS_ENDPOINT,
            OTEL_EXPORTER_OTLP_TRACES_ENDPOINT,
        )

        # When one of these names an endpoint, `logfire.configure` adds the stock OTLP exporter
        # of that signal, which skips the egress-checked client and the dry-run rule (#412).
        endpoints = (
            OTEL_EXPORTER_OTLP_ENDPOINT,
            OTEL_EXPORTER_OTLP_TRACES_ENDPOINT,
            OTEL_EXPORTER_OTLP_METRICS_ENDPOINT,
            OTEL_EXPORTER_OTLP_LOGS_ENDPOINT,
        )
        stock = [name for name in endpoints if os.getenv(name)]
        if stock:
            raise LogfireConfigurationError(
                f"The Logfire bridge did not start: with {', '.join(stock)} set, Logfire adds its "
                "own OTLP exporter, which skips the egress check and the dry-run rule. Unset "
                "the variable and set `telemetry.endpoint`, or run without --logfire."
            )

        try:
            import logfire

            from devops_cli.telemetry.library_spans import library_span_processor
            from devops_cli.telemetry.propagation import confine_api_propagation

            # Logfire wraps the global propagator, so it also sends no trace context.
            confine_api_propagation()

            # The cluster collector gets the agent spans too, through the exporter seam.
            seam = library_span_processor()
            processors = [seam] if seam is not None else []
            logfire.configure(
                send_to_logfire=False,
                console=None if console else False,
                additional_span_processors=processors,
                inspect_arguments=False,
                distributed_tracing=True,
                scrubbing=logfire.ScrubbingOptions(extra_patterns=PRIVATE_HOST_PATTERNS),
            )

            capture_llm_content = getattr(
                getattr(active_settings, "telemetry", None), "capture_llm_content", False
            )
            with contextlib.suppress(Exception):
                logfire.instrument_pydantic_ai(include_content=capture_llm_content)

            self._enabled = True
        except Exception as exc:
            logger.warning("Failed to configure Logfire bridge: %s", exc)
            self._enabled = False
            raise LogfireConfigurationError(f"Failed to configure Logfire bridge: {exc}") from exc

    def is_active(self) -> bool:
        """Return True if Logfire is configured and active."""
        return self._enabled

    def flush(self) -> None:
        """Flush pending Logfire spans."""
        if not self._enabled:
            return
        try:
            import logfire

            logfire.force_flush()
        except Exception as exc:  # noqa: BLE001
            logger.debug("Logfire flush error suppressed: %s", exc)

    def shutdown(self) -> None:
        """Shut down Logfire runtime."""
        if not self._enabled:
            return
        try:
            import logfire

            logfire.shutdown()
        except Exception as exc:  # noqa: BLE001
            logger.debug("Logfire shutdown error suppressed: %s", exc)
        finally:
            self._enabled = False

    def get_status(self) -> LogfireStatus:
        """Return current status of the Logfire bridge."""
        from devops_cli.telemetry.tracer import get_recent_spans

        return LogfireStatus(enabled=self._enabled, active_spans_count=len(get_recent_spans()))


def get_logfire_bridge() -> LogfireBridge:
    """Retrieve or initialize the global LogfireBridge instance."""
    global _GLOBAL_LOGFIRE_BRIDGE
    with _BRIDGE_LOCK:
        if _GLOBAL_LOGFIRE_BRIDGE is None:
            _GLOBAL_LOGFIRE_BRIDGE = LogfireBridge()
        return _GLOBAL_LOGFIRE_BRIDGE


def reset_logfire_bridge() -> None:
    """Reset the global LogfireBridge instance (used for testing)."""
    global _GLOBAL_LOGFIRE_BRIDGE
    with _BRIDGE_LOCK:
        if _GLOBAL_LOGFIRE_BRIDGE is not None:
            _GLOBAL_LOGFIRE_BRIDGE.shutdown()
        _GLOBAL_LOGFIRE_BRIDGE = None
