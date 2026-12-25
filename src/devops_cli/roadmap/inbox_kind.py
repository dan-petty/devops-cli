"""The kinds of the lines of the inbox, in the order the inbox lists them (#3494).

The command module builds the `--kind` option from this enum. It lives apart from `inbox.py`,
which imports the refine module and so the agent framework, and `devops roadmap --help` must not
load that framework.
"""

from enum import StrEnum


class InboxKind(StrEnum):
    """What a line of the inbox is. The members are in the order the inbox lists them."""

    PLAN = "plan"
    IMPLEMENT = "implement"
    RELEASE = "release"
    BLOCKED = "blocked"
    REFINE = "refine"
    SPLIT = "split"
    ALTERNATIVES = "alternatives"
    TASK = "task"
    FAILED = "failed"
    STAGE_RETRY = "stage_retry"
    DUPLICATE_FLAG = "duplicate_flag"
    DRAFT = "draft"
    CLAIM = "claim"
    STALLED = "stalled"
    LABELS = "labels"
    QUEUE = "queue"
    STALE_CHANGE = "stale_change"
    DIGEST = "digest"
    AGENT = "agent"
    PERSON = "person"
    OWNER = "owner"


COUNTED_KINDS: tuple[InboxKind, ...] = (
    InboxKind.BLOCKED,
    InboxKind.REFINE,
    InboxKind.SPLIT,
    InboxKind.ALTERNATIVES,
    InboxKind.FAILED,
    InboxKind.STAGE_RETRY,
    InboxKind.CLAIM,
    InboxKind.LABELS,
)
"""The kinds that the inbox gauge counts, in the order of the classes (#2968).

`queue` stays out: it is a state of the queue, and it has no line for each item. Eight kinds over
the seven repositories of a Service add 56 series, below the cap of 63 (#3077 adds the ninth)."""
