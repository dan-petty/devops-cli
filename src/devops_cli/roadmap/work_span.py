"""The span of one unit of work of a Service round: a row, or an item of a row (#5415, #9266).

Each unit is the root of a trace of its own, with one link to the span that started it: the
`service.job` span of the round for a row, the `service.row` span for an item. Tempo refuses the
spans of a trace past its size limit, and a root span ends last, so a round that held each row
lost its root span (#9266). A unit that ends because the Service stops is no failure: its span
records `service.result="stopped"` and no error status, as the `service.job` span does (#9282).
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from devops_cli.config.constants import (
    CONST_SERVICE_JOB_RESULT_ERROR,
    CONST_SERVICE_JOB_RESULT_HELD,
    CONST_SERVICE_JOB_RESULT_STOPPED,
)
from devops_cli.exceptions import DevOpsCLIError, SharedStateUnavailableError, ended_by_stop
from devops_cli.roadmap.failure import FailureClass, failure_class_of
from devops_cli.telemetry import trace_span
from devops_cli.telemetry.severity import Severity, run_severity

if TYPE_CHECKING:
    from devops_cli.telemetry.tracer import SpanHandle


def failed_result(exc: BaseException) -> str:
    """The `result` of a job that ended with `exc`: a stop of the Service is no failure (#2753),
    and a shared-state outage is held, not an error of the row (#10638)."""
    if ended_by_stop(exc):
        return CONST_SERVICE_JOB_RESULT_STOPPED
    if isinstance(exc, SharedStateUnavailableError):
        return CONST_SERVICE_JOB_RESULT_HELD
    return CONST_SERVICE_JOB_RESULT_ERROR


def failed_severity(exc: BaseException) -> Severity:
    """The `severity` of a job that ended with `exc`: a stop and a `DevOpsCLIError`, which covers
    the stop and `SharedStateUnavailableError`, are handled; any other exception is not
    (#10631)."""
    return run_severity(handled=ended_by_stop(exc) or isinstance(exc, DevOpsCLIError))


# The `class` of a job that ended with no error, a stop of the Service or a hold (#10640).
NO_FAILURE_CLASS = "none"


def failed_class(exc: BaseException) -> str:
    """The `class` of a job that ended with `exc`: the value of its failure class, as the stage job
    and the failure ledger read it. An error that is no `DevOpsCLIError` is `ci_infra`, as
    `_count_failure` reads it. A stop and a hold are no error, so they have none (#10640)."""
    if failed_result(exc) != CONST_SERVICE_JOB_RESULT_ERROR:
        return NO_FAILURE_CLASS
    klass = failure_class_of(exc) if isinstance(exc, DevOpsCLIError) else FailureClass.CI_INFRA
    return klass.value


@contextlib.contextmanager
def work_span(name: str, attributes: dict[str, Any]) -> Iterator[SpanHandle]:
    """Run one unit of work in the span `name`, the root of a new trace that links to the active
    span. An error sets `service.result` from `failed_result`. A stop of the Service leaves the
    block of the span, so the span ends with no error status, and the stop is raised again after
    the span ends. A call to `set_status("OK")` before a raise is not enough: the tracer then
    still writes `error=true` for the exit code of the stop (#9282)."""
    stop: Exception | None = None
    with trace_span(name, attributes=attributes, new_trace=True) as span:
        try:
            yield span
        except Exception as exc:
            span.set_attribute("service.result", failed_result(exc))
            if not ended_by_stop(exc):
                raise
            stop = exc
    if stop is not None:
        raise stop
