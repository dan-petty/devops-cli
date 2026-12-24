"""The steps of a long agent run go in traces of their own (#11236).

A run sends about 24 KB of spans for each model request, and Tempo refuses the spans of a trace
past its size limit. `StepTraces` starts a new trace for each
`CONST_AI_TRACE_MODEL_REQUESTS` model requests of a run. Its root is an `agent_step` span with one
link to the `invoke_agent` span, which stays in the trace of the job.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic_ai import ModelRequestNode, RunContext
from pydantic_ai.capabilities import (
    AbstractCapability,
    AgentNode,
    NodeResult,
    WrapNodeRunHandler,
)
from pydantic_ai.tools import SpanReference

from devops_cli.config.constants import CONST_AI_TRACE_MODEL_REQUESTS


@dataclass
class StepTraces(AbstractCapability[Any]):
    """Run each step in an `agent_step` span of the current trace of the steps.

    A step is a model request, or the tool calls of its reply. The tool calls stay in the trace of
    their request. Give this capability to each agent that calls tools in a loop.
    """

    _requests: int = field(default=0, init=False, repr=False)
    _root: SpanReference | None = field(default=None, init=False, repr=False)

    async def for_run(self, ctx: RunContext[Any]) -> StepTraces:
        """A copy for each run, so runs at the same time do not share a count."""
        return StepTraces()

    async def wrap_node_run(
        self, ctx: RunContext[Any], *, node: AgentNode[Any], handler: WrapNodeRunHandler[Any]
    ) -> NodeResult[Any]:
        if isinstance(node, ModelRequestNode):
            if self._requests % CONST_AI_TRACE_MODEL_REQUESTS == 0:
                self._root = None
            self._requests += 1
        elif self._root is None:
            return await handler(node)
        run = ctx.instrumentation.run_span
        links = [run.link()] if self._root is None and run is not None else []
        with ctx.instrumentation.open_span("agent_step", parent=self._root, links=links) as span:
            if self._root is None:
                self._root = SpanReference.of(span)
            return await handler(node)


__all__ = ["StepTraces"]
