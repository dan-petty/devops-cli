"""Why the stage job leaves an item out, as a bounded kind (#4521).

The kind is the `reason` label of `devops_cli_roadmap_stage_total`, so the metric shows why a
repository is idle. `devops roadmap explain <n>` gives the reason of one item with its text.
"""

from __future__ import annotations

from enum import StrEnum


class LeftOutKind(StrEnum):
    """The rule that left an item out of a stage round. `NONE` is the label of an item that the
    round handled with another result."""

    NOT_ITEM = "not_item"
    CLOSED = "closed"
    NOT_READY = "not_ready"
    CLAIMED = "claimed"
    NO_OPENSPEC = "no_openspec"
    NEEDS_SPLIT = "needs_split"
    TRACKER = "tracker"
    TASK = "task"
    AUTHOR = "author"
    UNJUDGED = "unjudged"
    TITLE_TYPE = "title_type"
    TITLE_LONG = "title_long"
    TITLE_SLUG = "title_slug"
    DEPENDENCY = "dependency"
    BLOCKED = "blocked"
    PLANNED = "planned"
    REJECTED = "rejected"
    HELD = "held"
    STAGE_JOB = "stage_job"
    REDACTED = "redacted"
    RECORDED_SPLIT = "recorded_split"
    FAILED_LATELY = "failed_lately"
    FLAGGED = "flagged"
    QUEUE_FULL = "queue_full"
    RETURNED = "returned"
    OTHER = "other"
    NONE = "none"
