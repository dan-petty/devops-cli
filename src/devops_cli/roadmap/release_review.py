"""Render and apply weekly project review links for GitHub release bodies (#4741)."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime

from devops_cli.exceptions.validation import ValidationError

REVIEW_MARKER = "<!-- devops-project-review -->"


def _utc_iso_week(published_at: datetime | str) -> str:
    """Return ``<ISO year>-W<ISO week>`` in UTC for ``published_at``."""
    moment = datetime.fromisoformat(published_at) if isinstance(published_at, str) else published_at
    utc_moment = moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)
    year, week, _ = utc_moment.isocalendar()
    return f"{year}-W{week:02d}"


def render_review_line(base_url: str, published_at: datetime | str) -> str:
    """Render one marked Markdown link line for the release's ISO week. The marker is at the end:
    Markdown reads a line that starts with an HTML comment as raw HTML, and shows no link."""
    base = base_url.strip().rstrip("/")
    if not base:
        raise ValidationError("PROJECT_REVIEW_URL must not be empty", field="PROJECT_REVIEW_URL")
    week_id = _utc_iso_week(published_at)
    return f"[Project review for {week_id}]({base}/{week_id}/) {REVIEW_MARKER}"


def update_release_body(body: str, line: str) -> str:
    """Remove every existing marked line from ``body`` and append ``line``."""
    kept = [existing for existing in body.splitlines() if REVIEW_MARKER not in existing]
    while kept and kept[-1] == "":
        kept.pop()
    if not kept:
        return f"{line}\n"
    return "\n".join([*kept, "", line]) + "\n"


def main() -> int:
    """Read ``gh release view --json body,publishedAt`` stdin and write updated body."""
    base_url = os.environ.get("PROJECT_REVIEW_URL", "").strip()
    if not base_url:
        print("PROJECT_REVIEW_URL is empty.", file=sys.stderr)
        return 1
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        print(f"Invalid release JSON on stdin: {exc}", file=sys.stderr)
        return 1
    if not isinstance(payload, dict):
        print("Release JSON on stdin must be an object.", file=sys.stderr)
        return 1
    published_at = payload.get("publishedAt")
    if not isinstance(published_at, str) or not published_at.strip():
        print("Release JSON is missing publishedAt.", file=sys.stderr)
        return 1
    body = payload.get("body")
    body_text = body if isinstance(body, str) else ""
    try:
        line = render_review_line(base_url, published_at)
    except ValueError as exc:
        print(f"Invalid release review input: {exc}", file=sys.stderr)
        return 1
    sys.stdout.write(update_release_body(body_text, line))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
