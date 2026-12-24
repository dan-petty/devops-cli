"""Each item of an alternatives row runs in a trace of its own (#9476).

The row trace holds the row and no item, so a row of many items stays under the trace size limit
of Tempo. Each item span is the root of its own trace, with one link to the `service.row
alternatives` span, and it records the result of its item. A check of the command line starts no
item span, so the trace of the command holds the work of each item.

The roadmap is the in-memory store, a scripted `FunctionModel` answers the model edge, and
Firecrawl is answered at the HTTP edge.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

import pytest
from pydantic_ai.messages import ModelMessage, ToolReturnPart, UserPromptPart

from devops_cli.config.constants import CONST_ROADMAP_ALTERNATIVES_REFUSED_ERROR
from devops_cli.config.defaults import DEFAULT_FIRECRAWL_SEARCH_URL
from devops_cli.roadmap.alternatives import (
    AlternativesReply,
    AlternativesWriter,
    Verdict,
    plan_alternatives,
)
from devops_cli.roadmap.run import _row_span
from devops_cli.roadmap.stores.store import ItemField
from devops_cli.telemetry import trace_span
from devops_cli.telemetry.library_spans import install_library_spans
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.scripted_model import Script, call

if TYPE_CHECKING:
    from tests.support.fakes.http import WebFake
    from tests.support.fakes.otlp import ExportedSpan, FakeCollector

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/roadmap"
REASON = "No open tool covers the need."
SEARCH = call("search_web", query="scanner")
FITS = AlternativesReply(reason=REASON, verdict=Verdict.NONE)
REFUSED = AlternativesReply(
    reason=REASON, verdict=Verdict.NONE, sources=["https://example.com/tool"]
)


def _prompt_of(messages: list[ModelMessage]) -> dict[str, Any]:
    text = next(
        part.content
        for message in messages
        for part in getattr(message, "parts", ())
        if isinstance(part, UserPromptPart)
    )
    document: dict[str, Any] = json.loads(str(text))
    return document


def _searched(messages: list[ModelMessage]) -> bool:
    return any(
        isinstance(part, ToolReturnPart) and part.tool_name == "search_web"
        for message in messages
        for part in getattr(message, "parts", ())
    )


class _Model:
    """A model that searches once for each item and then answers it with the reply of that item.
    It keeps the numbers of the items it was asked about, in order."""

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, replies: Sequence[AlternativesReply]
    ) -> None:
        self.replies = list(replies)
        self.asked: list[int] = []
        self.script = Script(self._answer)
        monkeypatch.setattr(
            "devops_cli.roadmap.alternatives.get_task_model", lambda _task: self.script.model()
        )

    def _answer(self, messages: list[ModelMessage]) -> Any:
        number = _prompt_of(messages)["number"]
        if number not in self.asked:
            self.asked.append(number)
        if _searched(messages):
            return self.replies[self.asked.index(number)]
        return SEARCH


@pytest.fixture(autouse=True)
def web_key(config: Callable[..., Any], monkeypatch: pytest.MonkeyPatch, web: WebFake) -> None:
    """A Firecrawl key in the settings, and a Firecrawl that answers each search with one result."""
    for name in ("DEVOPS_CLI_FIRECRAWL_API_KEY", "FIRECRAWL_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    config(search={"providers": ["firecrawl"]}, firecrawl={"api_key": "fc-test"})
    results = [
        {"title": "Result", "url": "https://example.com/scanner", "description": "A scanner."}
    ]
    web.content(
        DEFAULT_FIRECRAWL_SEARCH_URL,
        json.dumps({"success": True, "data": {"web": results}}).encode(),
    )


def _two_items() -> tuple[InMemoryRoadmapStore, list[int]]:
    """A public roadmap with two open items that have no check, and their numbers."""
    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    numbers = [
        store.seed_issue(
            f"Scan a directory {n}",
            body=f"The job needs to read every file of directory {n}.",
            fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        )
        for n in range(2)
    ]
    return store, numbers


def _item_spans(otlp: FakeCollector) -> list[ExportedSpan]:
    return [span for span in otlp.spans if span.name == "service.item alternatives"]


def test_each_alternatives_item_runs_as_the_root_of_its_own_trace_linked_to_the_row(
    monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """The alternatives row starts one trace for each item. The root span of each item holds one
    link to the `service.row alternatives` span, and the trace of the row holds no item span."""
    store, numbers = _two_items()
    _Model(monkeypatch, [FITS, FITS])

    with _row_span(REPO, "alternatives"):
        plan_alternatives(
            store, repo=REPO, writer=AlternativesWriter(store, REPO), item_traces=True
        )

    (row,) = [span for span in otlp.spans if span.name == "service.row alternatives"]
    items = _item_spans(otlp)
    assert [
        (
            span.attributes.get("service.item"),
            span.parent_span_id,
            span.trace_id == row.trace_id,
            span.links,
            span.attributes.get("service.result"),
        )
        for span in items
    ] == [
        (str(number), None, False, ((row.trace_id, row.span_id),), "success") for number in numbers
    ]
    assert (
        len({span.trace_id for span in items}),
        [span.name for span in otlp.spans if span.trace_id == row.trace_id and "item" in span.name],
    ) == (len(numbers), [])


def test_a_failed_check_ends_the_item_span_with_an_error(
    monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """The `service.item alternatives` span of an item whose check is refused holds
    `service.result` `error` and the error status, and the span of the other item holds
    `success`."""
    store, numbers = _two_items()
    _Model(monkeypatch, [REFUSED, FITS])

    with _row_span(REPO, "alternatives"):
        plan_alternatives(
            store, repo=REPO, writer=AlternativesWriter(store, REPO), item_traces=True
        )

    assert [
        (
            span.attributes.get("service.item"),
            span.attributes.get("service.result"),
            span.status_code,
            span.status_message,
        )
        for span in _item_spans(otlp)
    ] == [
        (str(numbers[0]), "error", "STATUS_CODE_ERROR", CONST_ROADMAP_ALTERNATIVES_REFUSED_ERROR),
        (str(numbers[1]), "success", "STATUS_CODE_OK", ""),
    ]


def test_a_check_of_the_command_line_keeps_each_item_in_its_trace(
    monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """A plan with no `item_traces`, as the command `devops roadmap alternatives` runs it, starts
    no `service.item alternatives` span. The trace of the command holds each item's work, and the
    steps of each investigation are in a trace that links to it (#11236)."""
    store, numbers = _two_items()
    model = _Model(monkeypatch, [FITS, FITS])
    install_library_spans()

    with trace_span("cli.alternatives"):
        plan_alternatives(store, repo=REPO)

    (command,) = [span for span in otlp.spans if span.name == "cli.alternatives"]
    steps = [span for span in otlp.spans if span.trace_id != command.trace_id]
    roots = [span for span in steps if span.parent_span_id is None]
    assert (
        [span.name for span in otlp.spans if span.name.startswith("service.")],
        [(root.name, [trace_id for trace_id, _ in root.links]) for root in roots],
        {root.trace_id for root in roots} == {step.trace_id for step in steps},
        model.asked,
    ) == ([], [("agent_step", [command.trace_id])] * 2, True, numbers)
