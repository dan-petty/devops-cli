"""The calls of one function in a block, which `sys.monitoring` (PEP 669) reports, so a test
counts how often the code under test calls the function and replaces no function (#6516)."""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import CodeType

# PEP 669 gives six tool ids, 0 to 5.
_MONITORING_TOOL_IDS = range(6)


def _mutmut_code_objects(raw: object) -> tuple[CodeType, ...] | None:
    """When `raw` is a mutmut `_trampoline_wrapper`, return the code objects of its wrapped
    original and mutant callables instead of the shared trampoline wrapper (#7905)."""
    code = getattr(raw, "__code__", None)
    if getattr(code, "co_name", None) != "_trampoline_wrapper":
        return None
    for cell in getattr(raw, "__closure__", None) or ():
        inner = cell.cell_contents
        if not callable(inner):
            continue
        for inner_cell in getattr(inner, "__closure__", None) or ():
            mutants = inner_cell.cell_contents
            if isinstance(mutants, dict) and "_mutmut_orig" in mutants:
                codes = tuple(fn.__code__ for fn in mutants.values() if hasattr(fn, "__code__"))
                if codes:
                    return codes
    return None


@contextmanager
def calls_of(function: Callable[..., object]) -> Iterator[list[CodeType]]:
    """The code of `function` once for each call that starts it in the block. A bound method, such
    as a classmethod read from its class, counts the calls of the function that it binds."""
    raw = getattr(function, "__func__", function)
    codes = _mutmut_code_objects(raw) or (raw.__code__,)
    monitoring = sys.monitoring
    tool = next(tool for tool in _MONITORING_TOOL_IDS if monitoring.get_tool(tool) is None)
    calls: list[CodeType] = []

    def on_start(started: CodeType, _offset: int) -> None:
        calls.append(started)

    monitoring.use_tool_id(tool, "call-counts")
    monitoring.register_callback(tool, monitoring.events.PY_START, on_start)
    for code in codes:
        monitoring.set_local_events(tool, code, monitoring.events.PY_START)
    try:
        yield calls
    finally:
        for code in codes:
            monitoring.set_local_events(tool, code, monitoring.events.NO_EVENTS)
        monitoring.register_callback(tool, monitoring.events.PY_START, None)
        monitoring.free_tool_id(tool)
