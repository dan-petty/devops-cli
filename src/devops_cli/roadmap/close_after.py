"""The close-after marker of an issue (#10579).

An owner comment `<!-- devops-close-after 2026-12-18T23:04Z -->` says that the Service closes the
issue only after that UTC time. The latest valid marker of a comment by a person with write access
wins. A marker of any other author, and a marker that is not a time in the form
`YYYY-MM-DDTHH:MMZ`, has no effect. The marker sets a not-before time: the alert must be quiet
too, and an issue with no marker follows the rule of 24 quiet hours.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any, Final

CLOSE_AFTER_FORMAT: Final[str] = "<!-- devops-close-after <ISO-8601 UTC timestamp> -->"
_MARKER: Final[re.Pattern[str]] = re.compile(
    r"<!--\s*devops-close-after\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z)\s*-->"
)
_TIME_FORMAT: Final[str] = "%Y-%m-%dT%H:%MZ"
_WRITE_ASSOCIATIONS: Final[frozenset[str]] = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})


def parse_close_after(body: str) -> datetime | None:
    """The UTC time of the first close-after marker in `body`, or None for no valid marker."""
    found = _MARKER.search(body)
    if found is None:
        return None
    try:
        return datetime.strptime(found.group(1), _TIME_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        return None


def render_close_after(when: datetime) -> str:
    """The comment that sets the marker for `when`."""
    stamp = when.astimezone(UTC).strftime(_TIME_FORMAT)
    return f"Close after {stamp}.\n\n<!-- devops-close-after {stamp} -->"


def close_after_time(comments: Iterable[Any]) -> datetime | None:
    """The time of the latest valid marker among `comments` (oldest first) by a person with write
    access, or None. Each comment has `body` and `author_association`."""
    latest: datetime | None = None
    for comment in comments:
        if getattr(comment, "author_association", None) not in _WRITE_ASSOCIATIONS:
            continue
        found = parse_close_after(comment.body or "")
        if found is not None:
            latest = found
    return latest
