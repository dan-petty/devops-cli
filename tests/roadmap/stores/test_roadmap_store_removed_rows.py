"""A record or a comment that the removed plan repair step wrote is read without an error after the step is
gone (#8039): the keys and the marker stay in stored data, and no code reads them."""

from __future__ import annotations

from datetime import UTC, datetime

from devops_cli.roadmap.item_comments import held_comments
from devops_cli.roadmap.stores.store import IssueComment, decode_job_record, encode_job_record

_OLD_RECORD = {
    "fix_plan.key": "9:abc1234",
    "fix_plan.attempts": "2",
    "fix_plan.revisions": "1",
    "fix_plan.at": "2026-11-20T10:00:00+00:00",
    "fix_plan.result": "revised",
    "fix_plan.version": "0.250.0",
    "fix_plan.evicted": "0",
}
_OLD_COMMENT = "<!-- devops roadmap fix-plan -->\nThe step revised the plan on head abc1234."


def test_a_record_with_fix_plan_keys_reads_without_an_error_and_keeps_the_keys() -> None:
    held = {"stage.pr": "9", **_OLD_RECORD}

    record = decode_job_record(held)
    written = encode_job_record(held, {"stage.pr": "10"})

    assert ([str(key) for key in record], all(key in written for key in _OLD_RECORD)) == (
        ["stage.pr"],
        True,
    )


def test_a_comment_of_the_step_fix_plan_still_reads_as_a_comment_of_a_job() -> None:
    comment = IssueComment(
        body=_OLD_COMMENT,
        author_association="OWNER",
        created_at=datetime(2026, 11, 20, tzinfo=UTC),
    )

    (held,) = held_comments([comment])

    assert (held.job, held.text) == ("fix_plan", _OLD_COMMENT)
