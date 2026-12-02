"""The rewrite of a pull request body (#3599): the stage job asks this prompt, with `BodyReply`,
for a shorter text of a plan body over its room (#6319).
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict

# The prompt of the rewrite.
BODY_TASK: Final[str] = "roadmap_implement_body.md"


class BodyReply(BaseModel):
    """The reply of the model for a rewritten pull request body."""

    model_config = ConfigDict(extra="forbid")

    text: str = ""


__all__ = [
    "BODY_TASK",
    "BodyReply",
]
