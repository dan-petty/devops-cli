"""The guide text of arm B of the stage eval (#5501).

Arm A plans from the input of the job. Arm B adds the text of `docs/roadmap/stage-guide.md` to the
instructions of the planner call, so the eval tests the guide text where the planner reads it. The
text comes from one file and does not depend on the case. `render_change` and the live planner stay
as they are: only the eval run wraps its planner client.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from pydantic import BaseModel

from devops_cli.core.repo import find_repo_root
from devops_cli.exceptions import ConfigurationError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stage.stage import StageClient
from devops_cli.roadmap.stage.stage_change import StageProposal

# The default guide file, relative to the root of the repository.
GUIDE_PATH: Final[str] = "docs/roadmap/stage-guide.md"


def load_guide(path: Path | None = None) -> str:
    """The guide text in `path`, or in the default guide file of the repository. A file that
    cannot be read raises `ConfigurationError` that names it."""
    target = path or find_repo_root() / GUIDE_PATH
    try:
        text = target.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigurationError(
            MESSAGES.roadmap.stage_eval_guide_unreadable.format(path=target, reason=exc),
            details={"path": str(target)},
        ) from exc
    return text.strip()


class GuideClient:
    """A stage client that adds the guide text to the instructions of each plan call. It adds
    nothing to the other calls, such as the split of the groups, and it keeps the request text as
    it is, so the cache break of the request stays where the planner puts it."""

    def __init__(self, inner: StageClient, guide: str) -> None:
        self._inner = inner
        self._guide = guide

    @property
    def reads_specs(self) -> bool:
        """Whether the inner client reads the specs with `read_spec`, as the job does."""
        return bool(getattr(self._inner, "reads_specs", False))

    def chat_structured[M: BaseModel](
        self, system: str, prompt: str, schema: type[M], *, max_retries: int
    ) -> M:
        """The reply of the inner client, with the guide text after the instructions of a plan."""
        if schema is StageProposal:
            system = f"{system}\n\n{self._guide}"
        return self._inner.chat_structured(system, prompt, schema, max_retries=max_retries)


__all__ = ["GUIDE_PATH", "GuideClient", "load_guide"]
