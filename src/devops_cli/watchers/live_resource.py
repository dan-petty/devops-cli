"""Generic live terminal resource state watcher powered by Rich Live."""

from __future__ import annotations

from collections.abc import Callable

from devops_cli.config.defaults import (
    DEFAULT_RESOURCE_WATCHER_INTERVAL_SECONDS,
    DEFAULT_RESOURCE_WATCHER_NAME,
)
from devops_cli.core import clock
from devops_cli.output import Console, Live, RenderableType, get_console
from devops_cli.telemetry import trace_span


class LiveResourceWatcher:
    """Continuous terminal state watcher with auto-refresh and graceful cancellation.

    With no `console`, the watcher writes to the console of devops-cli, whose theme holds the role
    styles of `roles.ini`, so a view can name a role such as `heading` (#9768).
    """

    def __init__(
        self,
        render_fn: Callable[[], RenderableType],
        *,
        interval_seconds: float = DEFAULT_RESOURCE_WATCHER_INTERVAL_SECONDS,
        console: Console | None = None,
        name: str = DEFAULT_RESOURCE_WATCHER_NAME,
    ) -> None:
        self.render_fn = render_fn
        self.interval_seconds = max(0.1, interval_seconds)
        self.console = console or get_console()
        self.name = name
        self._running = False

    def stop(self) -> None:
        """Signal the live watcher loop to stop."""
        self._running = False

    def _run_loop(self, live: Live, max_iterations: int | None) -> int:
        """Run update loop within active Live context."""
        iterations = 0
        while self._running:
            live.update(self.render_fn(), refresh=True)
            iterations += 1
            if max_iterations is not None and iterations >= max_iterations:
                break
            clock.sleep(self.interval_seconds)
        return iterations

    def watch(self, *, max_iterations: int | None = None) -> None:
        """Run the live watcher loop until stopped or cancelled via keyboard interrupt."""
        with trace_span(
            f"watcher.{self.name}",
            attributes={
                "watcher.name": self.name,
                "watcher.interval_seconds": self.interval_seconds,
            },
        ) as span_h:
            self._running = True
            iterations = 0
            try:
                with Live(
                    self.render_fn(),
                    console=self.console,
                    refresh_per_second=min(30, max(1, int(1.0 / max(0.01, self.interval_seconds)))),
                    auto_refresh=False,
                ) as live:
                    iterations = self._run_loop(live, max_iterations)
            except KeyboardInterrupt:
                self._running = False
                span_h.add_event("watcher_cancelled_by_user", {"iterations": iterations})
            finally:
                self._running = False
                span_h.set_attribute("watcher.total_iterations", iterations)
