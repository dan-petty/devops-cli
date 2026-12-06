"""Self-contained dashboard widgets.

The dashboard previously declared every banner and table inline in one `compose`, then
addressed them from five near-identical `_refresh_*` methods that each queried the app by
widget id. Adding a domain meant editing a compose block, a column initialiser, a binding
table and a refresh method, and any of those could be forgotten independently.

A domain is now one widget that knows its own columns and renders its own snapshot, so the
app composes a panel per domain and holds no per-domain rendering code at all.
"""

from __future__ import annotations

import contextlib
import contextvars
import queue
import threading
import time
from collections.abc import Callable, Iterable
from typing import Any, ClassVar, Protocol, runtime_checkable

from textual import work
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.css.query import NoMatches
from textual.widgets import DataTable, Input, Static, TabbedContent, TabPane

from devops_cli.config.constants import (
    CONST_DASHBOARD_DOMAIN_DOCKER,
    CONST_DASHBOARD_DOMAIN_LABELS,
    CONST_DASHBOARD_DOMAIN_TELEMETRY,
    CONST_DOCKER_RESOURCE_CONTAINERS,
    CONST_DOCKER_RESOURCE_LABELS,
    CONST_DOCKER_RESOURCES,
    CONST_LOG_STREAM_QUEUE_SIZE,
)
from devops_cli.config.defaults import (
    DEFAULT_LOG_REDRAW_INTERVAL_SECONDS,
    DEFAULT_LOG_STREAM_POLL_SECONDS,
)
from devops_cli.exceptions import ValidationError
from devops_cli.exceptions.k8s import KubernetesLoggingError
from devops_cli.k8s.logql import execute_logql_query
from devops_cli.output import Text
from devops_cli.ui.data_providers import TelemetrySummary
from devops_cli.ui.highlighters import LogQLHighlighter
from devops_cli.ui.log_buffer import VirtualLogBuffer
from devops_cli.ui.projections import (
    DOCKER_RESOURCE_COLUMNS,
    DOMAIN_COLUMNS,
    docker_resource_keys,
    docker_resource_label,
    docker_resource_rows,
    loading_banner,
    render_banner,
    render_domain,
    render_keys,
)
from devops_cli.ui.sparklines import render_gauge, render_sparkline
from devops_cli.ui.state import DomainSnapshot
from devops_cli.ui.waterfall_modal import TraceWaterfallModal


def _highlighted_key(table: DataTable[Any]) -> str | None:
    """Return the key of the row under the cursor, or None when the table is empty."""
    if not table.row_count:
        return None
    return table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value


def _body_rows_shown(table: DataTable[Any]) -> int:
    """Count the rows a table shows below its header; none while it is not displayed.

    The dashboard's rows are one line high, so a row's index is its line in the body.
    """
    header = table.header_height if table.show_header else 0
    return max(0, table.scrollable_content_region.height - header)


def _offset_showing(row: int, scroll_y: float, shown: int) -> float:
    """Return the offset nearest `scroll_y` whose window of `shown` rows includes `row`."""
    return min(max(scroll_y, row - shown + 1), row)


def redraw_table(
    table: DataTable[Any],
    rows: list[tuple[str, ...]],
    keys: list[str],
) -> None:
    """Replace a table's rows, keeping the operator's place.

    `DataTable.clear` puts the cursor on the first row and scrolls to the top, so redrawing
    every table on each refresh tick sent the operator back to row one every few seconds.
    The cursor returns to the row with the same key or, when that record is gone, stays at
    its index on the shorter table. Both scroll offsets are restored after the next
    refresh: moving the cursor schedules its own scroll into view, which would otherwise
    undo them, and a table narrower than its columns is read scrolled to the right.

    A highlighted row that was on screen stays on screen: when a filter or new rows above
    it move it out of the old window, the view scrolls the least distance that shows it.
    One the operator had scrolled away from is left where it is.
    """
    key, index = _highlighted_key(table), table.cursor_row
    scroll_x, scroll_y = table.scroll_x, table.scroll_y
    shown = _body_rows_shown(table)
    on_screen = scroll_y <= index < scroll_y + shown
    table.clear()
    for row_key, cells in zip(keys, rows, strict=True):
        table.add_row(*cells, key=row_key)
    if not table.row_count:
        return
    restored = table.get_row_index(key) if key is not None and key in table.rows else index
    restored = min(restored, table.row_count - 1)
    table.move_cursor(row=restored, scroll=False)
    if on_screen:
        scroll_y = _offset_showing(restored, scroll_y, shown)
    table.call_after_refresh(table.scroll_to, x=scroll_x, y=scroll_y, animate=False)


class DomainPanel(Vertical):
    """A status banner and data table for one dashboard domain."""

    DEFAULT_CSS = """
    DomainPanel {
        height: 1fr;
    }
    DomainPanel > Static {
        padding: 0 1;
        margin-bottom: 1;
        background: $boost;
        color: $text;
    }
    DomainPanel > DataTable {
        height: 1fr;
    }
    """

    def __init__(self, domain: str, *, stale_after: float | None = None) -> None:
        super().__init__(id=f"panel-{domain}")
        self.domain = domain
        self.stale_after = stale_after
        self._pending_snapshot: DomainSnapshot | None = None

    @property
    def label(self) -> str:
        """Human-readable name for this domain."""
        return CONST_DASHBOARD_DOMAIN_LABELS.get(self.domain, self.domain.title())

    def compose(self) -> ComposeResult:
        yield Static(loading_banner(self.domain), id=f"{self.domain}-banner")
        yield DataTable(id=f"{self.domain}-table")

    def on_mount(self) -> None:
        """Install the column headers this domain declares."""
        table = self.query_one(DataTable)
        # Row selection, not cell selection: these tables are chosen from by record.
        table.cursor_type = "row"
        table.add_columns(*DOMAIN_COLUMNS[self.domain])
        if self._pending_snapshot is not None:
            snapshot = self._pending_snapshot
            self._pending_snapshot = None
            self.apply(snapshot)

    def apply(self, snapshot: DomainSnapshot) -> None:
        """Render a snapshot into the banner and table.

        Called from the UI thread only; workers hand snapshots across via the app.
        """
        if not self.is_mounted:
            self._pending_snapshot = snapshot
            return
        try:
            banner, rows = render_domain(snapshot, stale_after=self.stale_after)
            self.query_one(Static).update(banner)
            redraw_table(self.query_one(DataTable), rows, render_keys(snapshot))
            self._pending_snapshot = None
        except NoMatches:
            self._pending_snapshot = snapshot


__all__ = [
    "DockerPanel",
    "DomainPanel",
    "LogPane",
    "TelemetryPanel",
    "redraw_table",
]


class LokiLogSource:
    """A closable LogQL query line source for LogPane."""

    def __init__(self, query: str, poll_interval: float = DEFAULT_LOG_STREAM_POLL_SECONDS) -> None:
        self.query = query
        self.poll_interval = poll_interval
        self._stop = threading.Event()

    def __call__(self) -> Iterable[str]:
        seen: set[str] = set()
        try:
            result = execute_logql_query(self.query)
            for entry in result.entries:
                if self._stop.is_set():
                    return
                key = f"{entry.timestamp}_{entry.line}"
                seen.add(key)
                label_str = " ".join(f"{k}={v}" for k, v in entry.stream_labels.items())
                prefix = f"[{label_str}] " if label_str else ""
                yield f"{entry.timestamp} {prefix}{entry.line}"
        except (KubernetesLoggingError, ValidationError, OSError, ValueError, RuntimeError) as exc:
            yield f"[ERROR] Loki query failed: {exc}"
            return

        while not self._stop.is_set():
            self._stop.wait(self.poll_interval)
            if self._stop.is_set():
                break
            try:
                res = execute_logql_query(self.query, since="10s")
                for entry in res.entries:
                    if self._stop.is_set():
                        break
                    key = f"{entry.timestamp}_{entry.line}"
                    if key not in seen:
                        seen.add(key)
                        label_str = " ".join(f"{k}={v}" for k, v in entry.stream_labels.items())
                        prefix = f"[{label_str}] " if label_str else ""
                        yield f"{entry.timestamp} {prefix}{entry.line}"
            except KubernetesLoggingError, ValidationError, OSError, ValueError, RuntimeError:
                break

    def close(self) -> None:
        """Stop the LogQL polling loop immediately."""
        self._stop.set()


class TelemetryPanel(DomainPanel):
    """The Telemetry domain: metrics sparklines, LogQL streaming console, and trace waterfalls."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("w", "show_waterfall", "Trace Waterfall", show=True),
        Binding("slash", "focus_logql", "Query LogQL", show=False),
    ]

    DEFAULT_CSS = """
    TelemetryPanel {
        height: 1fr;
    }
    TelemetryPanel > #telemetry-banner {
        padding: 0 1;
        margin-bottom: 1;
        background: $boost;
        color: $text;
    }
    TelemetryPanel > #telemetry-sparklines {
        padding: 0 1;
        margin-bottom: 1;
        background: $surface;
        color: $text;
        height: auto;
    }
    TelemetryPanel > #logql-query-input {
        margin-bottom: 1;
    }
    TelemetryPanel > #logql-log-pane {
        height: 1fr;
        min-height: 6;
        margin-bottom: 1;
    }
    TelemetryPanel > #telemetry-table {
        height: 1fr;
        min-height: 5;
    }
    """

    def __init__(
        self,
        domain: str = CONST_DASHBOARD_DOMAIN_TELEMETRY,
        *,
        stale_after: float | None = None,
    ) -> None:
        super().__init__(domain, stale_after=stale_after)
        self._summary: TelemetrySummary | None = None
        self._recent_traces: list[dict[str, Any]] = []

    def compose(self) -> ComposeResult:
        yield Static(loading_banner(self.domain), id=f"{self.domain}-banner")
        yield Static("Initializing performance sparklines...", id="telemetry-sparklines")
        yield Input(
            placeholder='LogQL query (e.g. {namespace="default"} |= "error")',
            highlighter=LogQLHighlighter(),
            id="logql-query-input",
        )
        yield LogPane(id="logql-log-pane", title="Loki Query Stream")
        yield DataTable(id="telemetry-table")

    def apply(self, snapshot: DomainSnapshot) -> None:
        """Render snapshot metrics, sparklines, and update table."""
        super().apply(snapshot)

        summary = snapshot.data
        if not isinstance(summary, TelemetrySummary):
            return

        self._summary = summary
        self._recent_traces = summary.recent_traces

        lat_spark = render_sparkline(summary.latency_samples, width=12)
        tok_spark = render_sparkline(summary.token_throughput_samples, width=12)
        gauge_bar = render_gauge(summary.cache_hit_ratio, width=10)

        latest_lat = f"{summary.latency_samples[-1]:.1f} ms" if summary.latency_samples else "—"
        latest_tok = (
            f"{summary.token_throughput_samples[-1]:.1f} tok/s"
            if summary.token_throughput_samples
            else "—"
        )

        sparklines_text = (
            f"Command Latency:   {lat_spark}  {latest_lat}  │  "
            f"Token Throughput: {tok_spark}  {latest_tok}  │  "
            f"Cache Hit Ratio: {gauge_bar}"
        )
        try:
            self.query_one("#telemetry-sparklines", Static).update(sparklines_text)
        except NoMatches:
            pass

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Start streaming logs when the user submits a LogQL query."""
        if event.input.id != "logql-query-input":
            return
        query_text = event.value.strip()
        if not query_text:
            return

        log_pane = self.query_one("#logql-log-pane", LogPane)
        log_pane.title = f"LogQL Stream: {query_text}"
        log_pane.start_stream(LokiLogSource(query_text))

    def action_focus_logql(self) -> None:
        """Focus the LogQL query input widget."""
        self.query_one("#logql-query-input", Input).focus()

    def action_show_waterfall(self) -> None:
        """Open the trace waterfall modal for the highlighted or newest trace."""
        table = self.query_one("#telemetry-table", DataTable)
        target_id = _highlighted_key(table)
        target_spans = None
        if target_id and self._recent_traces:
            target_spans = next(
                (t.get("spans") for t in self._recent_traces if t.get("trace_id") == target_id),
                None,
            )
        elif self._recent_traces:
            target_id = self._recent_traces[0].get("trace_id")
            target_spans = self._recent_traces[0].get("spans")

        self.app.push_screen(TraceWaterfallModal(trace_id=target_id, spans=target_spans))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        """Open waterfall modal when selecting a row in the telemetry table."""
        if event.data_table.id != "telemetry-table":
            return
        event.stop()
        self.action_show_waterfall()


class DockerPanel(Vertical):
    """The Docker domain: one banner over nested tabs for each kind of resource.

    Containers, images, networks, volumes and registries are all Docker state, so they live
    under one header rather than competing with Kubernetes and Valkey for a top-level tab.
    Every view is projected from the same snapshot, so the whole panel costs one set of
    daemon queries per refresh.
    """

    DEFAULT_CSS = """
    DockerPanel {
        height: 1fr;
    }
    DockerPanel > Static {
        padding: 0 1;
        margin-bottom: 1;
        background: $boost;
        color: $text;
    }
    DockerPanel TabbedContent {
        height: 1fr;
    }
    DockerPanel DataTable {
        height: 1fr;
    }
    """

    def __init__(
        self, domain: str = CONST_DASHBOARD_DOMAIN_DOCKER, *, stale_after: float | None = None
    ) -> None:
        super().__init__(id=f"panel-{domain}")
        self.domain = domain
        self.stale_after = stale_after
        self._pending_snapshot: DomainSnapshot | None = None

    @property
    def label(self) -> str:
        """Human-readable name for this domain."""
        return CONST_DASHBOARD_DOMAIN_LABELS.get(self.domain, self.domain.title())

    def compose(self) -> ComposeResult:
        yield Static(loading_banner(self.domain), id=f"{self.domain}-banner")
        with TabbedContent(id="docker-resources"):
            for resource in CONST_DOCKER_RESOURCES:
                with TabPane(CONST_DOCKER_RESOURCE_LABELS[resource], id=f"docker-{resource}"):
                    # The containers table keeps its historical id so existing selection
                    # handling and tests continue to address it.
                    table_id = (
                        "docker-table"
                        if resource == CONST_DOCKER_RESOURCE_CONTAINERS
                        else f"docker-{resource}-table"
                    )
                    yield DataTable(id=table_id)

    def on_mount(self) -> None:
        """Install each resource view's column headers."""
        for resource in CONST_DOCKER_RESOURCES:
            table = self.query_one(f"#{self._table_id(resource)}", DataTable)
            table.cursor_type = "row"
            table.add_columns(*DOCKER_RESOURCE_COLUMNS[resource])
        if self._pending_snapshot is not None:
            snapshot = self._pending_snapshot
            self._pending_snapshot = None
            self.apply(snapshot)

    @staticmethod
    def _table_id(resource: str) -> str:
        """Return the table id for a resource view."""
        if resource == CONST_DOCKER_RESOURCE_CONTAINERS:
            return "docker-table"
        return f"docker-{resource}-table"

    def apply(self, snapshot: DomainSnapshot) -> None:
        """Render a snapshot into the banner and every resource table."""
        if not self.is_mounted:
            self._pending_snapshot = snapshot
            return
        try:
            self.query_one(Static).update(render_banner(snapshot, stale_after=self.stale_after))
            tabs = self.query_one("#docker-resources", TabbedContent)
            for resource in CONST_DOCKER_RESOURCES:
                redraw_table(
                    self.query_one(f"#{self._table_id(resource)}", DataTable),
                    docker_resource_rows(resource, snapshot),
                    docker_resource_keys(resource, snapshot),
                )
                # The count rides on the tab label so it is readable without opening the tab.
                with contextlib.suppress(Exception):
                    tabs.get_tab(f"docker-{resource}").label = docker_resource_label(
                        resource, snapshot
                    )
            self._pending_snapshot = None
        except NoMatches:
            self._pending_snapshot = snapshot


@runtime_checkable
class _ClosableSource(Protocol):
    """A log source that can stop a read blocked in its producer, as a pod's can."""

    def close(self) -> None:
        """Stop the stream, from any thread."""


class LogPane(Vertical, can_focus=True):
    """A virtualized log tail bound to a bounded buffer.

    Only the lines currently on screen are rendered, and only the most recent
    ``max_lines`` are retained, so a tail of a busy pod costs a fixed amount of memory and
    a fixed amount of work per frame no matter how long it runs.

    The pane takes focus so its scroll keys reach it: Textual looks for a key's binding
    only on the focused widget and its ancestors.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("up", "scroll_lines(-1)", "Up", show=False),
        Binding("down", "scroll_lines(1)", "Down", show=False),
        Binding("pageup", "scroll_pages(-1)", "Page Up", show=False),
        Binding("pagedown", "scroll_pages(1)", "Page Down", show=False),
        Binding("end", "follow", "Follow", show=True),
    ]

    DEFAULT_CSS = """
    LogPane {
        height: 1fr;
    }
    LogPane > #log-status {
        padding: 0 1;
        background: $boost;
        color: $text;
    }
    LogPane:focus > #log-status {
        text-style: bold;
    }
    LogPane > #log-body {
        height: 1fr;
        padding: 0 1;
    }
    """

    def __init__(
        self,
        buffer: VirtualLogBuffer | None = None,
        *,
        title: str = "Logs",
        id: str | None = None,
        redraw_interval: float = DEFAULT_LOG_REDRAW_INTERVAL_SECONDS,
    ) -> None:
        super().__init__(id=id)
        self.buffer = buffer if buffer is not None else VirtualLogBuffer()
        self.title = title
        self.redraw_interval = redraw_interval
        # The current stream's stop flag and queue. Each stream gets its own, so stopping
        # one can never be undone by starting the next.
        self._stop = threading.Event()
        self._lines: queue.Queue[str | None] = queue.Queue(maxsize=CONST_LOG_STREAM_QUEUE_SIZE)
        self._producer: threading.Thread | None = None
        # The current stream's source, closed when the stream is replaced or stopped.
        self._source: Callable[[], Iterable[str]] | None = None
        # Held across a buffer write and the stop check before it, and across stopping a
        # stream and clearing the buffer, so a stopped stream cannot write one more line.
        self._write_lock = threading.Lock()

    def compose(self) -> ComposeResult:
        yield Static("", id="log-status", markup=False)
        yield Static("", id="log-body", markup=False)

    def on_mount(self) -> None:
        """Size the viewport to the pane and draw the empty state."""
        self.refresh_view()

    def on_resize(self) -> None:
        """Track the terminal size so the viewport matches what is actually visible."""
        visible = max(1, self.size.height - 1)
        self.buffer.resize_viewport(visible)
        self.refresh_view()

    def refresh_view(self) -> None:
        """Redraw from the buffer's current viewport.

        The cost of this is bounded by the viewport, not the stream, which is what lets it
        keep up with a log producing far more lines than a terminal can display.
        """
        lines = self.buffer.viewport_lines()
        self.query_one("#log-body", Static).update(
            Text.from_ansi("\n".join(line.text for line in lines))
        )
        self.query_one("#log-status", Static).update(f"{self.title} — {self.buffer.status()}")

    # -- Streaming ------------------------------------------------------------

    def start_stream(self, source: Callable[[], Iterable[str]]) -> None:
        """Consume a line source, redrawing as lines arrive, in place of any previous one.

        The previous stream is stopped by its own flag, which its producer and consumer
        both watch, so neither reads or writes again once the new stream starts. Its source
        is closed too, when it can be: a producer blocked reading a quiet container sees no
        flag, and would hold its connection and thread until the container wrote again.
        """
        with self._write_lock:
            self._stop.set()
            self.buffer.clear()
        self._close_source()
        self._source = source
        self._stop = threading.Event()
        self._lines = queue.Queue(maxsize=CONST_LOG_STREAM_QUEUE_SIZE)
        # The reader polls until the dashboard exits. An empty context makes each poll its own
        # short trace; a copy would hang every poll under the span that calls `start_stream`.
        self._producer = threading.Thread(
            target=self._produce,
            args=(source, self._stop, self._lines),
            daemon=True,
            context=contextvars.Context(),
        )
        self._producer.start()
        self._consume(self._stop, self._lines)

    def stop_stream(self) -> None:
        """Ask the stream to finish, closing its source if it can be closed."""
        self._stop.set()
        self._close_source()

    def _close_source(self) -> None:
        """Close the current stream's source, once."""
        source, self._source = self._source, None
        if isinstance(source, _ClosableSource):
            source.close()

    def on_unmount(self) -> None:
        """Stop streaming when the pane goes away.

        The pane owns the stream, so it stops it. Doing this from the application instead
        does not work: by the time the app unmounts, the widget tree has been torn down and
        a query for the pane returns nothing, leaving the consumer spinning and the
        interpreter unable to exit.
        """
        self.stop_stream()

    @staticmethod
    def _produce(
        source: Callable[[], Iterable[str]],
        stop: threading.Event,
        lines: queue.Queue[str | None],
    ) -> None:
        """Read the stream on a daemon thread, handing lines to the consumer.

        A followed log never ends, and the read blocks until the next line arrives -- which
        for a quiet pod may be never. Textual waits for its thread workers on shutdown, so
        doing this read inside the worker meant pressing `q` hung the application until the
        process was killed.

        This thread is a daemon and is never joined: it may be blocked in a socket read
        that only closing its source ends, and a source that cannot be closed leaves it
        blocked, so nothing waits for it. A closed source ends the read with an end of
        stream or an error, and the thread returns.
        """
        try:
            for text in source():
                if stop.is_set():
                    break
                # Backpressure rather than dropping. The queue is bounded so a producer
                # faster than the terminal cannot grow it without limit, but discarding
                # here would break the buffer's count of everything the stream produced --
                # the figure the status line reports true position from. Waiting in slices
                # keeps the stop flag observable while the consumer catches up.
                while not stop.is_set():
                    try:
                        lines.put(text, timeout=DEFAULT_LOG_STREAM_POLL_SECONDS)
                        break
                    except queue.Full:
                        continue
        except Exception as exc:  # noqa: BLE001
            with contextlib.suppress(queue.Full):
                lines.put_nowait(f"stream ended: {type(exc).__name__}: {exc}")
        with contextlib.suppress(queue.Full):
            # Sentinel: tells the consumer the stream ended rather than merely paused.
            lines.put(None, timeout=DEFAULT_LOG_STREAM_POLL_SECONDS)

    @work(thread=True, group="log-stream")
    def _consume(self, stop: threading.Event, lines: queue.Queue[str | None]) -> None:
        """Drain one stream's lines, coalescing redraws as they arrive.

        Waits with a timeout rather than blocking, so the stop flag is observed promptly
        even when the stream is silent, and the worker Textual waits for on shutdown is
        always one that can return. Cancelling a thread worker does not stop its thread,
        so the stream's own flag is what ends it.
        """
        last_draw = 0.0
        while not stop.is_set():
            try:
                text = lines.get(timeout=DEFAULT_LOG_STREAM_POLL_SECONDS)
            except queue.Empty:
                continue
            if text is None or not self._append(stop, text):
                break
            now = time.monotonic()
            if now - last_draw >= self.redraw_interval:
                last_draw = now
                self._schedule_redraw()
        # A final redraw guarantees the last lines are shown even if the stream ended
        # inside a coalescing window.
        self._schedule_redraw()

    def _append(self, stop: threading.Event, text: str) -> bool:
        """Add a stream's line to the buffer unless the stream was stopped meanwhile."""
        with self._write_lock:
            if stop.is_set():
                return False
            self.buffer.append(text.rstrip("\n"))
            return True

    def _schedule_redraw(self) -> None:
        """Ask the UI thread to redraw, tolerating an app that is shutting down."""
        try:
            self.app.call_from_thread(self.refresh_view)
        except Exception:  # noqa: BLE001
            # The app stopped while the stream was still running; nothing left to draw.
            return

    # -- Actions --------------------------------------------------------------

    def action_scroll_lines(self, delta: int) -> None:
        """Scroll the viewport by a number of lines."""
        self.buffer.scroll(delta)
        self.refresh_view()

    def action_scroll_pages(self, delta: int) -> None:
        """Scroll the viewport by whole pages."""
        self.buffer.scroll(delta * self.buffer.viewport)
        self.refresh_view()

    def action_follow(self) -> None:
        """Jump to the newest lines and resume following the stream."""
        self.buffer.scroll_to_end()
        self.refresh_view()
