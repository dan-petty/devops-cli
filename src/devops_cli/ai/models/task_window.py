"""A model whose context window is the window of its task.

pydantic-ai reads the window of a model from its registry, or knows none. The window that a run
may use is the setting `ai.context_window` of the task, so an agent that compacts its history at a
share of the window needs that value. `Coder` of pydantic-ai-harness has no argument for the window:
it reads `Model.context_window`.
"""

from __future__ import annotations

from typing import Any

from pydantic_ai.models.wrapper import WrapperModel


class TaskWindowModel(WrapperModel):
    """`wrapped` with `window` as its context window, whatever window `wrapped` reports."""

    def __init__(self, wrapped: Any, window: int) -> None:
        super().__init__(wrapped)
        self._window = window

    @property
    def context_window(self) -> int | None:
        return self._window


__all__ = ["TaskWindowModel"]
