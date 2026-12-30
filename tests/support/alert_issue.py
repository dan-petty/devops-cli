"""An alert issue as the incident step writes it, for the tests of the alert investigation (#12183)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from devops_cli.roadmap.incident import INCIDENT_BODY_HEADING, INCIDENT_SEARCH_MARKER
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    CommentTarget,
    JobComment,
)
from devops_cli.roadmap.stores.store import Item, ItemField
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

CLASS_KEY = "warning:LokiRequestErrors:ns=logging"
BODY = (
    f"{INCIDENT_BODY_HEADING}warning_alert)\n\n"
    "Warning alert `LokiRequestErrors` active for 20 min (>= 15 min).\n\n"
    "Labels: {'alertname': 'LokiRequestErrors', 'namespace': 'logging'}\n\n"
    f"<!-- {INCIDENT_SEARCH_MARKER} -->\n<!-- {INCIDENT_SEARCH_MARKER}: {CLASS_KEY} -->\n"
)


def seed_alert(store: InMemoryRoadmapStore, **changes: Any) -> int:
    """A New alert issue that the incident step opened."""
    given: dict[str, Any] = {
        "body": BODY,
        "labels": ["type/bug"],
        "fields": {ItemField.STATUS: "New", ItemField.PRIORITY: "P2-Medium"},
    }
    return store.seed_issue("fix(monitoring): warning alert LokiRequestErrors", **(given | changes))


def alert_item(store: InMemoryRoadmapStore, number: int) -> Item:
    item = store.item(number)
    assert item is not None
    return item


def fire_again(store: InMemoryRoadmapStore, number: int, started: datetime) -> None:
    """The event comment of the incident step for an alert that started at `started`."""
    text = f"Incident trigger `{CLASS_KEY}` remains active. The alert started at {started.isoformat()}."
    store.job_comment(
        CommentTarget.issue(number),
        JobComment(
            job=CommentJob.INCIDENT,
            key=CLASS_KEY,
            kind=CommentKind.EVENT,
            body=text,
            facts={"class_key": CLASS_KEY, "episode": started.isoformat()},
        ),
    )
