"""Tests for intake rewriting titles of candidates and placed items with title-rule
`retitle.fault` marks, while leaving body-only faults and clean items untouched (#5507)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from devops_cli.config.constants import CONST_ROADMAP_LABELS_PATH
from devops_cli.roadmap.intake.intake import apply_intake, plan_intake
from devops_cli.roadmap.intake.intake_model import (
    ModelProposal,
    ProposalRequest,
    UnusableProposalError,
    publish_fallback_count,
)
from devops_cli.roadmap.retitle import skip_hash
from devops_cli.roadmap.steps.retitle import run_retitle_step
from devops_cli.roadmap.stores.store import ItemField, RetitleRecordKey, item_of
from devops_cli.telemetry.instruments import (
    ROADMAP_RETITLE_FIX_LAG_SECONDS,
    ROADMAP_RETITLE_FIXES_TOTAL,
)
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT

REPO = "example/roadmap"
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


class _StubIntakeModel:
    def __init__(self, summary: str) -> None:
        self._summary = summary

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def propose(self, _request: ProposalRequest) -> ModelProposal:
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


def test_intake_rewrites_title_faults_only_and_emits_fix_metrics(otlp: FakeCollector) -> None:
    """Candidate and placed item with title-rule `retitle.fault` get new valid titles; body-fault
    and clean items keep their titles; fixes counter and lag histogram record fixes (#5507)."""
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_file(
        CONST_ROADMAP_LABELS_PATH,
        (REPO_ROOT / CONST_ROADMAP_LABELS_PATH).read_text(encoding="utf-8"),
    )
    edited_at = NOW - timedelta(hours=1)

    cand_title_fault = store.seed_issue(
        "security(ssh): " + "excessively verbose summary exceeding the sixty character limit",
        body="### Problem Description\n\nNeeds key fix.",
        updated_at=edited_at,
    )
    cand_issue = store.issue(cand_title_fault)
    assert cand_issue is not None
    store.set_marks(item_of(cand_issue), {RetitleRecordKey.FAULT: "unlisted_type,title_length"})

    placed_title_fault = store.seed_issue(
        "fix(roadmap): " + "another overly long summary exceeding sixty characters easily",
        body="### Problem Description\n\nPlaced.",
        fields={ItemField.PRIORITY: "P2-Medium"},
        updated_at=edited_at,
    )
    p_item = store.item(placed_title_fault)
    assert p_item is not None
    store.set_marks(
        p_item,
        {RetitleRecordKey.FAULT: "title_length", RetitleRecordKey.CHECKED: skip_hash(p_item)},
    )

    body_fault_title = "fix(roadmap): keep valid short title"
    body_fault_num = store.seed_issue(
        body_fault_title,
        body="Incomplete body",
        updated_at=edited_at,
    )
    b_issue = store.issue(body_fault_num)
    assert b_issue is not None
    store.set_marks(
        item_of(b_issue), {RetitleRecordKey.FAULT: "missing_section:Problem Description"}
    )

    clean_title = "feat(roadmap): keep untouched clean title"
    clean_num = store.seed_issue(clean_title, body="Clean body", updated_at=edited_at)

    model = _StubIntakeModel("shorten title cleanly")
    plan = plan_intake(store, repo=REPO, model=model, now=NOW)
    apply_intake(store, plan, repo=REPO)

    cand_after = store.item(cand_title_fault)
    placed_after = store.item(placed_title_fault)
    body_after = store.item(body_fault_num)
    clean_after = store.item(clean_num)
    assert cand_after
    assert placed_after
    assert body_after
    assert clean_after
    assert cand_after.title == "fix(security): shorten title cleanly"
    assert placed_after.title == "fix(roadmap): shorten title cleanly"
    assert cand_after.job_record.get(RetitleRecordKey.FAULT) is None
    assert placed_after.job_record.get(RetitleRecordKey.FAULT) is None
    assert body_after.title == body_fault_title
    assert clean_after.title == clean_title
    assert (
        sum(
            val
            for attrs, val in otlp.points(ROADMAP_RETITLE_FIXES_TOTAL.name)
            if attrs == {"repo": REPO}
        )
        == 2
    )
    assert any(m["name"] == ROADMAP_RETITLE_FIX_LAG_SECONDS.name for m in otlp.metrics)


_LONG_PLACED_TITLE = (
    "fix(roadmap): " + "another overly long summary exceeding sixty characters easily"
)


def _placed_long_title(store: InMemoryRoadmapStore) -> int:
    store.seed_file(
        CONST_ROADMAP_LABELS_PATH,
        (REPO_ROOT / CONST_ROADMAP_LABELS_PATH).read_text(encoding="utf-8"),
    )
    return store.seed_issue(
        _LONG_PLACED_TITLE,
        body="### Problem Description\n\nPlaced.",
        fields={ItemField.PRIORITY: "P2-Medium"},
        updated_at=NOW - timedelta(hours=1),
    )


def test_intake_leaves_a_placed_title_that_a_person_renamed_after_its_fault_mark() -> None:
    """A `retitle.fault` mark for an older title does not rewrite the title a person set (#5627)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _placed_long_title(store)
    run_retitle_step(store, repo=REPO)
    person_title = "fix(roadmap): a short title the person set"
    store.rename_by_hand(number, person_title)

    plan = plan_intake(store, repo=REPO, model=_StubIntakeModel("shorten title cleanly"), now=NOW)
    apply_intake(store, plan, repo=REPO)

    item = store.item(number)
    assert item is not None
    assert item.title == person_title


def test_intake_rewrites_a_title_that_the_app_set_when_its_fault_mark_is_current() -> None:
    """The App's rename is no person edit, so its fault mark is current and intake rewrites it
    (#5627)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _placed_long_title(store)
    store.set_title(number, _LONG_PLACED_TITLE)
    run_retitle_step(store, repo=REPO)

    plan = plan_intake(store, repo=REPO, model=_StubIntakeModel("shorten title cleanly"), now=NOW)
    apply_intake(store, plan, repo=REPO)

    item = store.item(number)
    assert item is not None
    assert item.title == "fix(roadmap): shorten title cleanly"


_UNTYPED_TITLE = "The effects table shows an issue number as 7,001"
_UNTYPED_LONG_TITLE = (
    "The effects table shows an issue number as 7,001 and it repeats the last row many times"
)


def _placed_untyped(
    store: InMemoryRoadmapStore,
    title: str = _UNTYPED_TITLE,
    *,
    labels: tuple[str, ...] = ("type/bug",),
    sub_issues: int = 0,
) -> int:
    """A placed open item whose title has no type and whose `missing_type` fault mark is
    current (#12357)."""
    store.seed_file(
        CONST_ROADMAP_LABELS_PATH,
        (REPO_ROOT / CONST_ROADMAP_LABELS_PATH).read_text(encoding="utf-8"),
    )
    number = store.seed_issue(
        title,
        body="### Problem Description\n\nPlaced.",
        labels=labels,
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P2-Medium"},
        sub_issues=sub_issues,
        updated_at=NOW - timedelta(hours=1),
    )
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {RetitleRecordKey.FAULT: "missing_type", RetitleRecordKey.CHECKED: skip_hash(item)},
    )
    return number


def _title_after_intake(
    store: InMemoryRoadmapStore, number: int, summary: str = "short summary"
) -> str:
    plan = plan_intake(store, repo=REPO, model=_StubIntakeModel(summary), now=NOW)
    apply_intake(store, plan, repo=REPO)
    item = store.item(number)
    assert item is not None
    return item.title


def test_intake_rewrites_a_missing_type_title_from_the_type_and_scope_labels() -> None:
    """A `type/bug` item with `scope/roadmap` and a short untyped title gets the `fix(roadmap)`
    head, and the summary starts in lower case (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _placed_untyped(store, labels=("type/bug", "scope/roadmap"))

    assert (
        _title_after_intake(store, number)
        == "fix(roadmap): the effects table shows an issue number as 7,001"
    )
    item = store.item(number)
    assert item is not None
    assert item.job_record.get(RetitleRecordKey.FAULT) is None


def test_intake_keeps_a_first_word_with_two_capitals_or_a_digit() -> None:
    """A first word such as `SLO`, `GitHub` or `A11y` stays as it is (#12357)."""
    for word in ("SLO", "GitHub", "A11y"):
        store = InMemoryRoadmapStore(repo=REPO)
        number = _placed_untyped(store, f"{word} labels are wrong", labels=("type/bug",))

        assert _title_after_intake(store, number) == f"fix: {word} labels are wrong"


def test_intake_maps_type_feature_and_writes_no_empty_scope() -> None:
    """`type/feature` gives `feat`, and an item with no `scope/*` label gets no scope (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _placed_untyped(store, "Add the new report", labels=("type/feature",))

    assert _title_after_intake(store, number) == "feat: add the new report"


def test_intake_keeps_a_missing_type_title_with_no_type_label() -> None:
    """An item with no `type/*` label keeps its title and its fault, and the item beside it with
    `type/bug` gets a new title (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    unlabeled = _placed_untyped(store, labels=("scope/roadmap",))
    typed = _placed_untyped(store)

    plan = plan_intake(store, repo=REPO, model=_StubIntakeModel("short summary"), now=NOW)
    apply_intake(store, plan, repo=REPO)

    kept = store.item(unlabeled)
    fixed = store.item(typed)
    assert kept is not None
    assert fixed is not None
    assert kept.title == _UNTYPED_TITLE
    assert kept.job_record.get(RetitleRecordKey.FAULT) == "missing_type"
    assert fixed.title == "fix: the effects table shows an issue number as 7,001"


def test_intake_uses_the_triage_summary_for_a_long_missing_type_title() -> None:
    """A missing-type title over the limit takes the summary of the triage call (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _placed_untyped(store, _UNTYPED_LONG_TITLE)

    assert _title_after_intake(store, number) == "fix: short summary"


class _UnusableIntakeModel(_StubIntakeModel):
    def __init__(self) -> None:
        super().__init__("short summary")
        self.calls = 0

    def propose(self, request: ProposalRequest) -> ModelProposal:
        self.calls += 1
        raise UnusableProposalError("the reply is no JSON")


def test_intake_rewrites_a_short_missing_type_title_without_a_model_call() -> None:
    """A short missing_type title is determined by the labels and the old title, so intake does
    not need a triage reply and an unusable reply does not skip the rewrite (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _placed_untyped(store, labels=("type/bug", "scope/roadmap"))
    model = _UnusableIntakeModel()

    plan = plan_intake(store, repo=REPO, model=model, now=NOW)
    apply_intake(store, plan, repo=REPO)

    item = store.item(number)
    assert item is not None
    assert item.title == "fix(roadmap): the effects table shows an issue number as 7,001"
    assert model.calls == 0


def test_intake_keeps_a_typed_title_with_a_stale_missing_type_mark() -> None:
    """A missing_type mark beside a title that already has a type does not make fix: fix: ..."""
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_file(
        CONST_ROADMAP_LABELS_PATH,
        (REPO_ROOT / CONST_ROADMAP_LABELS_PATH).read_text(encoding="utf-8"),
    )
    title = "fix(roadmap): a typed title"
    number = store.seed_issue(
        title,
        body="### Problem Description\n\nPlaced.",
        labels=("type/bug",),
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P2-Medium"},
        updated_at=NOW - timedelta(hours=1),
    )
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {RetitleRecordKey.FAULT: "missing_type", RetitleRecordKey.CHECKED: skip_hash(item)},
    )

    assert _title_after_intake(store, number) == title


def test_intake_does_not_rewrite_a_candidate_title_after_a_person_edit() -> None:
    """A candidate whose title a person renamed after a missing_type mark keeps the person
    title when intake places it (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_file(
        CONST_ROADMAP_LABELS_PATH,
        (REPO_ROOT / CONST_ROADMAP_LABELS_PATH).read_text(encoding="utf-8"),
    )
    number = store.seed_issue(
        _UNTYPED_TITLE,
        body="### Problem Description\n\nPlaced.",
        labels=("type/bug",),
        fields={ItemField.PRIORITY: "P2-Medium"},
        updated_at=NOW - timedelta(hours=1),
    )
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {RetitleRecordKey.FAULT: "missing_type", RetitleRecordKey.CHECKED: skip_hash(item)},
    )
    person_title = "fix: a title the person set"
    store.rename_by_hand(number, person_title)

    plan = plan_intake(store, repo=REPO, model=_StubIntakeModel("short summary"), now=NOW)
    apply_intake(store, plan, repo=REPO)

    after = store.item(number)
    assert after is not None
    assert after.title == person_title


def test_intake_keeps_the_title_of_a_parent_tracker_with_a_missing_type_fault() -> None:
    """A placed parent tracker keeps its untyped title, and the item beside it is rewritten
    (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    tracker = _placed_untyped(store, sub_issues=1)
    typed = _placed_untyped(store)

    plan = plan_intake(store, repo=REPO, model=_StubIntakeModel("short summary"), now=NOW)
    apply_intake(store, plan, repo=REPO)

    kept = store.item(tracker)
    fixed = store.item(typed)
    assert kept is not None
    assert fixed is not None
    assert kept.title == _UNTYPED_TITLE
    assert fixed.title == "fix: the effects table shows an issue number as 7,001"
