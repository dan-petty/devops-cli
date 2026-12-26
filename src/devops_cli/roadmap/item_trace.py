"""The span of one item of a row that works on many items (#9266, #9476).

A row that loops over items runs each item in a `service.item <lane>` span, the root of a trace of
its own with one link to the `service.row` span of the row. Tempo refuses the spans of a trace past
its size limit, and a root span ends last, so a row of many items that ran in one trace lost its
root span (#9266, #9476). The refine row and the alternatives row share this helper, so neither job
reads the private code of the other.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

from devops_cli.config.constants import (
    CONST_SERVICE_JOB_RESULT_ERROR,
    CONST_SERVICE_JOB_RESULT_SUCCESS,
)
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.work_span import work_span

if TYPE_CHECKING:
    from devops_cli.telemetry.tracer import SpanHandle


def item_span(
    lane: str, repo: str, number: int, *, own_trace: bool
) -> contextlib.AbstractContextManager[SpanHandle | None]:
    """The span of one item of the `lane` row. With `own_trace`, the item runs in a
    `service.item <lane>` span, the root of a trace of its own that links to the row span. Else the
    item runs in no span of its own, and its work stays in the trace of the caller."""
    if not own_trace:
        return contextlib.nullcontext()
    return work_span(
        f"service.item {lane}",
        {**RepoRef(repo).span_attributes, "service.row": lane, "service.item": number},
    )


def end_item_span(span: SpanHandle | None, error: str | None) -> None:
    """Record the result of an item on its span. `error` is the class of the error of the item, or
    None when the item is done."""
    if span is None:
        return
    if error is None:
        span.set_attribute("service.result", CONST_SERVICE_JOB_RESULT_SUCCESS)
        return
    span.set_attribute("service.result", CONST_SERVICE_JOB_RESULT_ERROR)
    span.set_status("ERROR", error)
