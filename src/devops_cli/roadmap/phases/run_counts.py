"""The counts of one runner Job run (#4589).

The agent phase counts the model requests and their tokens from the spend ledger, and writes them
with the tool calls, the stop reason and the limit that stopped the run to `out/counts.json`.
`publish`, the last container of the Job, writes them as the termination message of its pod, which
the Service reads into the record of the run (`roadmap.run_record`). The model takes numbers and
names only, so no text of a prompt, a tool answer or a log line can pass.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from devops_cli.ai.spend.ledger import observe_llm_calls
from devops_cli.config.constants import (
    CONST_K8S_TERMINATION_MESSAGE_MAX_BYTES,
    CONST_ROADMAP_PHASE_COUNTS_FILE,
)
from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.roadmap.phases.files import RunFolders, read_output, write_json

logger = logging.getLogger(__name__)

_Count = Annotated[int, Field(ge=0, le=10**15)]
# A value of an enum or the name of a setting. A sentence does not fit.
_Name = Annotated[str, Field(pattern=r"^[a-z0-9_-]{0,64}$")]


class RunCounts(BaseModel):
    """The counts of one run, as `counts.json` and as the termination message."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    requests: _Count = 0
    input_tokens: _Count = 0
    output_tokens: _Count = 0
    tool_calls: _Count = 0
    stop_reason: _Name = ""
    limit: _Name = ""


@dataclass
class RunTally:
    """The model requests and tokens of one run, from each call that the spend ledger records."""

    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def observe(self, call: dict[str, Any]) -> None:
        """Add one recorded call. A reply from the response cache is no request."""
        if call["cached"]:
            return
        with self._lock:
            self.requests += call["request_count"]
            self.input_tokens += call["prompt_tokens"]
            self.output_tokens += call["completion_tokens"]

    def counts(self, *, stop_reason: str, limit: str = "", tool_calls: int = 0) -> RunCounts:
        """The counts of the run, which stopped for `stop_reason` at the limit `limit`."""
        return RunCounts(
            requests=self.requests,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            limit=limit,
        )


@contextmanager
def tallied_run() -> Iterator[RunTally]:
    """Count each model call that the block records in the spend ledger."""
    tally = RunTally()
    with observe_llm_calls(tally.observe):
        yield tally


def write_run_counts(out: Path, counts: RunCounts) -> None:
    """Write the counts of the agent phase to the output folder `out`."""
    write_json(out / CONST_ROADMAP_PHASE_COUNTS_FILE, counts)


def report_run_counts(folders: RunFolders) -> None:
    """Write the counts of the agent phase as the termination message of this container.

    It does nothing when the agent phase wrote no counts, or outside a pod, where no kubelet made
    the file of the message. The agent can write the run folder, so the counts are read as data.
    A file that cannot be read is a warning: it never fails the round.
    """
    message = folders.termination_message
    if not (folders.out / CONST_ROADMAP_PHASE_COUNTS_FILE).exists() or not message.exists():
        return
    try:
        data = read_output(
            folders,
            CONST_ROADMAP_PHASE_COUNTS_FILE,
            limit=CONST_K8S_TERMINATION_MESSAGE_MAX_BYTES,
        )
        message.write_text(RunCounts.model_validate_json(data).model_dump_json(), encoding="utf-8")
    except (PhaseOutputError, ValidationError, OSError) as error:
        logger.warning(
            "The counts of the run are not in the termination message: %s", type(error).__name__
        )


__all__ = [
    "RunCounts",
    "RunTally",
    "report_run_counts",
    "tallied_run",
    "write_run_counts",
]
