"""The chat model of a Claude group on a gateway.

The gateway speaks the OpenAI chat API, whose user prompt has no cache break of Anthropic. LiteLLM
passes the `cache_control` of a content part on to Anthropic.
"""

from __future__ import annotations

from typing import Any, cast

from pydantic_ai.messages import CachePoint, UserContent
from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel


class ClaudeGroupChatModel(OpenAIChatModel):
    """An `OpenAIChatModel` whose `CachePoint` marks the part before it with `cache_control`, so
    Anthropic caches the request up to that part (#7922)."""

    async def _map_user_prompt_content_item(self, item: UserContent, content: list[Any]) -> None:
        """Map one item of a user prompt through the hook of pydantic-ai for subclasses. A
        `CachePoint` that opens a prompt has no part to mark, and pydantic-ai drops it."""
        if isinstance(item, CachePoint) and content:
            cast("dict[str, Any]", content[-1])["cache_control"] = {"type": "ephemeral"}
            return
        await super()._map_user_prompt_content_item(item, content)


def takes_cache_breaks(model: Model) -> bool:
    """Whether `model`, or the model that it wraps, sends a `CachePoint` on to Anthropic."""
    while isinstance(model, WrapperModel):
        model = model.wrapped
    return isinstance(model, ClaudeGroupChatModel)
