"""Helpers for validating gate module case collection (#7315)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence


def empty_gate_modules(cases_by_module: Mapping[str, Sequence[object]]) -> tuple[str, ...]:
    """Return the names of gate modules that supplied zero cases."""
    return tuple(module for module, cases in cases_by_module.items() if not cases)


__all__ = ["empty_gate_modules"]
