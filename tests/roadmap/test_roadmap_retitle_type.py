"""`retitle` + `intake` fix unlisted types (`security(...)` -> `fix(security)`), preserve a
person's edit across body edits (#4620), and leave unlisted types in `NewCandidate` (#4508, #5507)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from devops_cli.config.constants import CONST_ROADMAP_LABELS_PATH
from devops_cli.roadmap.commit_title import commit_type
from devops_cli.roadmap.intake.intake import NewCandidate, apply_intake, plan_intake
from devops_cli.roadmap.intake.intake_model import (
    ModelProposal,
    ProposalRequest,
    publish_fallback_count,
)
from devops_cli.roadmap.run import MODEL_ROWS, NO_MODEL_ROWS
from devops_cli.roadmap.steps.retitle import RULE_UNLISTED_TYPE, run_retitle_step
from devops_cli.roadmap.stores.store import ItemField, RetitleRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT

REPO = "example/roadmap"
SHORT = "security(ssh): verify node host keys"
LONG_SUMMARY = (
    "source aliases.zsh from the dotfiles checkout, not from the directory a shell starts in"
)
LONG = f"security(zsh): {LONG_SUMMARY}"
NEW_SUMMARY = "source aliases.zsh from the dotfiles checkout"
UNKNOWN = "wip(cli): finish the half-done work"
JOB_COMMENT = "<!-- devops roadmap intake: reason -->\nPlaced."


class Clock:
    """A clock that a test moves, so that the order of events is exact."""

    def __init__(self) -> None:
        self.now = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


class _StubModel:
    def __init__(self, summary: str = NEW_SUMMARY) -> None:
        self.requests: list[ProposalRequest] = []
        self._summary = summary

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def propose(self, request: ProposalRequest) -> ModelProposal:
        self.requests.append(request)
        publish_fallback_count(0)
        return ModelProposal(
            shared_change="",
            duplicate_of=None,
            duplicate_reason="unique",
            related_to=None,
            related_reason="",
            type="type/bug",
            type_reason="bug report",
            priority="P2-Medium",
            priority_reason="normal",
            value="Medium",
            value_reason="normal",
            effort="Low",
            effort_reason="small",
            title_summary=self._summary,
        )


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    s = InMemoryRoadmapStore(repo=REPO, clock=Clock())
    s.seed_file(
        CONST_ROADMAP_LABELS_PATH,
        (REPO_ROOT / CONST_ROADMAP_LABELS_PATH).read_text(encoding="utf-8"),
    )
    return s


def _item(store: InMemoryRoadmapStore, title: str) -> int:
    return store.seed_issue(
        title,
        body="It asks for one change.",
        fields={ItemField.PRIORITY: "P1-High", ItemField.STATUS: "Ready"},
    )


def _title(store: InMemoryRoadmapStore, number: int) -> str:
    item = store.item(number)
    assert item is not None
    return item.title


def test_security_title_gets_fault_then_intake_rewrites_to_fix_security(
    store: InMemoryRoadmapStore,
) -> None:
    short_num = _item(store, SHORT)
    long_num = _item(store, LONG)

    run_retitle_step(store, repo=REPO)
    assert (
        store.item(short_num).job_record.get(RetitleRecordKey.FAULT) or ""
    ) == RULE_UNLISTED_TYPE  # type: ignore[union-attr]
    assert RULE_UNLISTED_TYPE in (store.item(long_num).job_record.get(RetitleRecordKey.FAULT) or "")  # type: ignore[union-attr]

    model = _StubModel()
    plan = plan_intake(store, repo=REPO, model=model)
    apply_intake(store, plan, repo=REPO)

    assert _title(store, short_num) == "fix(security): verify node host keys"
    assert commit_type(_title(store, short_num)) == "fix"
    assert _title(store, long_num) == f"fix(security): {NEW_SUMMARY}"


def test_retitle_is_in_status_lane_and_out_of_model_lane(
    store: InMemoryRoadmapStore,
) -> None:
    number = _item(store, SHORT)
    assert all(row.name != "retitle" for row in MODEL_ROWS)
    row = next(row for row in NO_MODEL_ROWS if row.name == "retitle")
    row.runner(store=store, repo=REPO)

    item = store.item(number)
    assert item is not None
    assert item.job_record.get(RetitleRecordKey.FAULT) == RULE_UNLISTED_TYPE


@pytest.mark.parametrize("title", [SHORT, LONG, UNKNOWN])
def test_intake_keeps_a_new_candidate_with_an_unlisted_title_type(title: str) -> None:
    """`NewCandidate` keeps an unlisted type for `retitle` + `intake`."""
    assert NewCandidate(title=title, body="Body.").refuse_long_summary() is None


REFINE_NEXT_STEP = "<!-- devops roadmap refine: next step -->\nNext step: the open items close."


def test_a_refine_comment_and_a_body_edit_after_a_person_rename_keep_the_title(
    store: InMemoryRoadmapStore,
) -> None:
    """A job comment after a person's rename does not make the rename a bot's (#5627)."""
    number = _item(store, "fix(ssh): verify node host keys")
    store.rename_by_hand(number, SHORT)
    store.comment(number, REFINE_NEXT_STEP)
    store.edit_body_by_hand(number, "It asks for one more change.")

    run_retitle_step(store, repo=REPO)

    assert _title(store, number) == SHORT
    item = store.item(number)
    assert item is not None
    assert item.job_record.get(RetitleRecordKey.FAULT) is None
    assert item.job_record.get(RetitleRecordKey.SKIPPED) is not None


def test_a_rename_by_the_app_is_no_person_edit(store: InMemoryRoadmapStore) -> None:
    """The App's own rename of a title with an unlisted type gets the fault, not a skip (#5627)."""
    number = _item(store, "fix(ssh): verify node host keys")
    store.set_title(number, SHORT)

    run_retitle_step(store, repo=REPO)

    item = store.item(number)
    assert item is not None
    assert item.job_record.get(RetitleRecordKey.FAULT) == RULE_UNLISTED_TYPE
    assert item.job_record.get(RetitleRecordKey.SKIPPED) is None


def test_a_person_title_survives_a_body_edit(store: InMemoryRoadmapStore) -> None:
    """A person-edited unlisted title stays skipped across subsequent body edits (#4620)."""
    number = _item(store, "fix(ssh): verify node host keys")
    store.comment(number, JOB_COMMENT)
    store.rename_by_hand(number, SHORT)
    run_retitle_step(store, repo=REPO)

    store.edit_body_by_hand(number, "It asks for one more change.")
    run_retitle_step(store, repo=REPO)

    assert _title(store, number) == SHORT
    item = store.item(number)
    assert item is not None
    assert item.job_record.get(RetitleRecordKey.FAULT) is None
