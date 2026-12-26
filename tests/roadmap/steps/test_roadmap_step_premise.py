"""Tests for the triage premise step (`devops roadmap step premise`, #5508)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from devops_cli.config.constants import (
    CONST_AI_JEV_MODEL,
    CONST_ROADMAP_PREMISE_CAP,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
)
from devops_cli.config.settings import Settings
from devops_cli.main import app
from devops_cli.roadmap.body_hash import body_hashes, issue_references
from devops_cli.roadmap.decision_point import Resolver
from devops_cli.roadmap.decision_step import Band
from devops_cli.roadmap.due import DueSubject, Job, due_jobs
from devops_cli.roadmap.phase import has_person_cause
from devops_cli.roadmap.steps.premise import (
    PREMISE_VERDICT,
    PremiseRuleResult,
    evaluate_premise_decision,
    is_premise_due,
    premise_verdict_rule,
    resolve_premise_rule,
    run_premise,
)
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    Item,
    PremiseRecordKey,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

if TYPE_CHECKING:
    from tests.support.fakes.jev import JevFake
    from tests.support.fakes.otlp import FakeCollector
    from tests.support.fakes.process import ProcessFake

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
REPO = "example/repo"
runner = CliRunner()


def _seed_triage_item(
    store: InMemoryRoadmapStore,
    *,
    title: str = "fix(cli): update handler",
    body: str = "Update handler behavior in `src/devops_cli/app.py`.",
    status: str = "status/new",
    priority: str | None = "priority/p2-medium",
    marks: dict[str, str] | None = None,
) -> int:
    labels = [status]
    if priority is not None:
        labels.append(priority)
    number = store.seed_issue(title, body=body, labels=labels)
    item = store.item(number)
    assert item is not None
    if marks:
        store.set_marks(item, marks)
    return number


def test_due_rule_skips_item_already_judged_for_outside_hash() -> None:
    """An item with `status/new`, `priority/*`, and `premise.verdict` for current outside hash is not due."""
    store = InMemoryRoadmapStore()
    body = "Check `src/devops_cli/ok.py`.\n"
    outside, _ = body_hashes(body)
    num = _seed_triage_item(
        store,
        body=body,
        marks={
            PremiseRecordKey.VERDICT: "pass",
            PremiseRecordKey.RULE: "none",
            PremiseRecordKey.AT: NOW.isoformat(),
            PremiseRecordKey.BODY_HASH: outside,
        },
    )
    item = store.item(num)
    assert item is not None
    assert is_premise_due(item) is False
    assert Job.PREMISE not in due_jobs(DueSubject(item=item))

    # Without verdict (or different status/no priority):
    due_num = _seed_triage_item(store, body=body)
    due_item = store.item(due_num)
    assert due_item is not None
    assert is_premise_due(due_item) is True
    assert Job.PREMISE in due_jobs(DueSubject(item=due_item))

    # Ready item is not due for triage premise step:
    ready_num = _seed_triage_item(store, body=body, status="status/ready")
    ready_item = store.item(ready_num)
    assert ready_item is not None
    assert is_premise_due(ready_item) is False


def test_refine_write_preserves_outside_hash_and_keeps_verdict() -> None:
    """A refine block update preserves outside hash so premise step stays not due."""
    store = InMemoryRoadmapStore()
    body = "Fix bug in `src/devops_cli/ok.py`."
    outside, _ = body_hashes(body)
    num = _seed_triage_item(
        store,
        body=body,
        marks={
            PremiseRecordKey.VERDICT: "pass",
            PremiseRecordKey.RULE: "none",
            PremiseRecordKey.AT: NOW.isoformat(),
            PremiseRecordKey.BODY_HASH: outside,
        },
    )
    refined_body = (
        f"{body}\n\n{CONST_ROADMAP_REFINE_START_MARKER}\n"
        "## Proposed design\nRefined text.\n"
        f"{CONST_ROADMAP_REFINE_END_MARKER}\n"
    )
    store.write_issue_body(num, refined_body)
    refetched = store.item(num)
    assert refetched is not None
    assert body_hashes(refetched.body)[0] == outside
    assert is_premise_due(refetched) is False


@pytest.mark.parametrize(
    ("name", "body_template", "files", "extra_issues", "expected_verdict", "expected_rule"),
    [
        (
            "empty_body",
            "   \n",
            {},
            {},
            "reject",
            "empty_body",
        ),
        (
            "self_dependency",
            "Fix issue.\n\n### Dependencies\n\n- #{self_num}\n",
            {},
            {},
            "reject",
            "self_dependency",
        ),
        (
            "closed_not_planned_dependency",
            "Fix issue.\n\n### Dependencies\n\n- #99\n",
            {},
            {99: ("closed", "not_planned")},
            "reject",
            "closed_dependency_not_planned",
        ),
        (
            "closed_completed_dependency",
            "Fix issue.\n\n### Dependencies\n\n- #88\n",
            {},
            {88: ("closed", "completed")},
            "reject",
            "closed_dependency_completed",
        ),
        (
            "absence_phrase_beside_a_method_that_exists",
            "`RoundPause.before_round` in `src/devops_cli/service.py` has no caller.",
            {"src/devops_cli/service.py": "class RoundPause:\n    def before_round(self): ...\n"},
            {},
            "pass",
            "none",
        ),
        (
            "closed_completed_dependency_before_a_not_planned_one",
            "Fix issue.\n\n### Dependencies\n\n- #88\n- #99\n",
            {},
            {88: ("closed", "completed"), 99: ("closed", "not_planned")},
            "reject",
            "closed_dependency_not_planned",
        ),
        (
            "valid_item",
            "Update `src/devops_cli/model.py` cleanly.",
            {"src/devops_cli/model.py": "class PullStatus:\n    pass\n"},
            {},
            "pass",
            "none",
        ),
    ],
)
def test_rule_table_verdict_and_rule(
    name: str,
    body_template: str,
    files: dict[str, str],
    extra_issues: dict[int, tuple[str, str]],
    expected_verdict: str,
    expected_rule: str,
) -> None:
    """Table test verifying expected verdict and rule across premise fixtures."""
    store = InMemoryRoadmapStore()
    for path, content in files.items():
        store.seed_file(path, content)
    seeded_map: dict[int, int] = {}
    for wanted_num, (state_name, reason) in extra_issues.items():
        created = store.seed_issue(
            f"Dep {wanted_num}",
            body="Dep body",
            state=GitHubState.CLOSED if state_name == "closed" else GitHubState.OPEN,
            state_reason=reason,
        )
        seeded_map[wanted_num] = created

    num = _seed_triage_item(store, body="placeholder")
    rendered_body = body_template.replace("{self_num}", str(num))
    for old_n, real_n in seeded_map.items():
        rendered_body = rendered_body.replace(f"#{old_n}", f"#{real_n}")
    store.write_issue_body(num, rendered_body)
    item = store.item(num)
    assert item is not None

    result: PremiseRuleResult = resolve_premise_rule(store, item)
    assert result.verdict == expected_verdict, name
    assert result.rule == expected_rule, name


def test_cap_of_five_items_and_zero_clones(process_fake: ProcessFake) -> None:
    """One pass judges at most 5 items via GitHub API with zero `git clone` subprocesses."""
    store = InMemoryRoadmapStore()
    store.seed_file("src/devops_cli/app.py", "def ok(): pass\n")
    numbers = [_seed_triage_item(store, title=f"fix: item {i}") for i in range(8)]

    summary = run_premise(store, repo=REPO, mode="plan", limit=CONST_ROADMAP_PREMISE_CAP, now=NOW)

    assert len(summary.lines) == 5
    judged = [store.item(n) for n in numbers]
    judged_count = sum(
        1 for it in judged if it is not None and PremiseRecordKey.VERDICT in it.job_record
    )
    assert judged_count == 5
    due_remaining = sum(1 for it in judged if it is not None and is_premise_due(it))
    assert due_remaining == 3
    assert process_fake.calls == []


def test_rule_before_jev_returns_rule_band_and_records_shadow(jev: JevFake) -> None:
    """When a rule matches and Jev returns the other band, rule wins and Jev is shadow only."""
    # Proven reject rule (`empty_body`), while Jev returns p=0.05 (CONTINUE):
    settings = Settings(
        ai={"decision_model": CONST_AI_JEV_MODEL},
        roadmap={"decisions": {"premise.verdict": "shadow"}},
    )
    jev.picks = {"premise_false": 0.05}
    outcome = evaluate_premise_decision(
        PREMISE_VERDICT,
        rule_result=PremiseRuleResult(verdict="reject", rule="empty_body", reason="Empty body."),
        settings=settings,
        model=jev.model,
        subject=f"{REPO}#10",
    )
    assert premise_verdict_rule({"rule_verdict": "reject"}) is Band.REVIEW
    assert outcome.band is Band.REVIEW
    assert outcome.resolver is Resolver.RULE
    assert outcome.shadow_band is Band.CONTINUE
    assert len(jev.requests) == 1


def test_reject_writes_marks_no_close_and_plan_mode_skips_cause() -> None:
    """In `plan` mode, reject writes marks and sends no close request and no `premise_reject`."""
    store = InMemoryRoadmapStore()
    num = _seed_triage_item(store, body="   ")

    summary = run_premise(store, repo=REPO, mode="plan", now=NOW)

    assert len(summary.lines) == 1
    assert summary.lines[0].verdict == "reject"
    assert summary.lines[0].rule == "empty_body"
    item = store.item(num)
    assert item is not None
    assert item.state is GitHubState.OPEN
    assert item.job_record.get(PremiseRecordKey.VERDICT) == "reject"
    assert item.job_record.get(PremiseRecordKey.RULE) == "empty_body"
    assert item.job_record.get(PremiseRecordKey.AT) == NOW.isoformat()
    assert PremiseRecordKey.CAUSE not in item.job_record
    assert "close_item" not in store.writes


def test_one_repair_clears_fixable_reject_and_prevents_premise_reject() -> None:
    """Fixable self-dependency repairs in 1 round -> verdict pass and no `premise_reject`."""
    store = InMemoryRoadmapStore()
    num = _seed_triage_item(store, body="placeholder")
    store.write_issue_body(num, f"Fix bug.\n\n### Dependencies\n\n- #{num}\n")

    run_premise(store, repo=REPO, mode="on", now=NOW)

    item = store.item(num)
    assert item is not None
    assert item.job_record.get(PremiseRecordKey.VERDICT) == "pass"
    assert item.job_record.get(PremiseRecordKey.REPAIRED) == "true"
    assert PremiseRecordKey.CAUSE not in item.job_record
    assert has_person_cause(item) is False


def test_one_repair_removes_each_completed_dependency() -> None:
    """An item with two completed dependencies stayed refused after its one repair (#11696)."""
    store = InMemoryRoadmapStore()
    done = [
        store.seed_issue(f"Dep {n}", state=GitHubState.CLOSED, state_reason="completed")
        for n in range(2)
    ]
    waits = store.seed_issue("Dep open")
    lines = "\n".join(f"- #{n}" for n in (done[0], waits, done[1]))
    num = _seed_triage_item(store, body=f"Fix bug.\n\n### Dependencies\n\n{lines}\n")
    refused = store.item(num)
    assert refused is not None
    assert (
        resolve_premise_rule(store, refused).reason
        == f"Closed dependencies: #{done[0]}, #{done[1]}."
    )

    (line,) = run_premise(store, repo=REPO, mode="on", now=NOW).lines

    item = store.item(num)
    assert item is not None
    assert (line.verdict, line.rule, line.repaired) == ("pass", "closed_dependency_completed", True)
    assert issue_references(item.body) == (waits,)
    assert item.job_record.get(PremiseRecordKey.REASON) is None
    assert PremiseRecordKey.CAUSE not in item.job_record


def test_the_return_of_a_refused_item_names_what_is_false() -> None:
    """The comment of the stage job named the rule only, so nobody saw which text to change
    (#11696)."""
    from devops_cli.roadmap.stage.stage import StageTarget, _return_premise
    from devops_cli.roadmap.stage.stage_job_phases import guard_recorded_premise

    store = InMemoryRoadmapStore()
    dropped = store.seed_issue("Dep", state=GitHubState.CLOSED, state_reason="not_planned")
    num = _seed_triage_item(store, body=f"Fix bug.\n\n### Dependencies\n\n- #{dropped}\n")
    run_premise(store, repo=REPO, mode="plan", now=NOW)
    item = store.item(num)
    assert item is not None

    premise = guard_recorded_premise(StageTarget(item, "fix", "test-slug"))
    assert premise is not None
    _return_premise(store, premise, repo=REPO)

    (comment,) = store.comments_on(num)
    assert f"Dependency #{dropped} closed as not planned." in comment.body
    assert "class field" not in comment.body


def test_the_return_of_an_item_refused_before_the_reason_was_recorded_names_its_rule() -> None:
    """A record of an earlier version holds no reason. The comment and the line of the report then
    name the rule and the triage (#11696)."""
    from devops_cli.roadmap.stage.stage import (
        StagePlan,
        StageTarget,
        _return_premise,
        render_stage_plan,
    )
    from devops_cli.roadmap.stage.stage_job_phases import guard_recorded_premise

    store = InMemoryRoadmapStore()
    marks = {PremiseRecordKey.VERDICT: "reject", PremiseRecordKey.RULE: "field_present"}
    num = _seed_triage_item(store, title="fix: old refusal", marks=marks)
    item = store.item(num)
    assert item is not None

    premise = guard_recorded_premise(StageTarget(item, "fix", "test-slug"))
    assert premise is not None
    _return_premise(store, premise, repo=REPO)
    report = render_stage_plan(StagePlan(repo=REPO, sha="", premise=[premise]))

    (comment,) = store.comments_on(num)
    assert "The triage refused this item: rule `field_present`." in comment.body
    assert f"- #{num} fix: old refusal: the triage refused the item." in report


def test_the_recorded_reason_is_the_one_that_stays_after_the_repair() -> None:
    """The repair removes the own number of the item, and the dependency that nobody plans still
    refuses it, so the record holds the second reason (#11696)."""
    store = InMemoryRoadmapStore()
    dropped = store.seed_issue("Dep", state=GitHubState.CLOSED, state_reason="not_planned")
    num = _seed_triage_item(store)
    store.write_issue_body(num, f"Fix bug.\n\n### Dependencies\n\n- #{num}\n- #{dropped}\n")

    (line,) = run_premise(store, repo=REPO, mode="plan", now=NOW).lines

    item = store.item(num)
    assert item is not None
    assert (line.verdict, line.repaired) == ("reject", True)
    assert (
        item.job_record.get(PremiseRecordKey.REASON)
        == f"Dependency #{dropped} closed as not planned."
    )


def test_a_pass_after_a_refusal_removes_the_recorded_reason() -> None:
    """A person corrects a refused item, and the next judgment passes it: no old reason stays for
    a comment (#11696)."""
    store = InMemoryRoadmapStore()
    dropped = store.seed_issue("Dep", state=GitHubState.CLOSED, state_reason="not_planned")
    num = _seed_triage_item(store, body=f"Fix bug.\n\n### Dependencies\n\n- #{dropped}\n")
    run_premise(store, repo=REPO, mode="plan", now=NOW)
    refused = store.item(num)
    store.write_issue_body(num, "Fix bug.\n\n### Dependencies\n\nNone\n")
    run_premise(store, repo=REPO, mode="plan", now=NOW)
    passed = store.item(num)

    assert refused is not None
    assert passed is not None
    assert [
        (
            item.job_record.get(PremiseRecordKey.VERDICT),
            item.job_record.get(PremiseRecordKey.REASON),
        )
        for item in (refused, passed)
    ] == [("reject", f"Dependency #{dropped} closed as not planned."), ("pass", None)]


@pytest.mark.parametrize("change", ["edited", "closed"])
def test_a_pass_reads_each_due_item_again_before_its_verdict(
    change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The listing of a store with a snapshot is as old as the start of the pass, and the model
    calls of intake run after it. A verdict or a repair from that record would write the old text
    over the edit of a person, or write to an issue that closed (#11348)."""
    store = InMemoryRoadmapStore()
    num = _seed_triage_item(store, body="placeholder")
    store.write_issue_body(num, f"Old text.\n\n### Dependencies\n\n- #{num}\n")
    listed = store.open_items()
    monkeypatch.setattr(store, "open_items", lambda: listed)
    read, fresh_reads = store.item, []

    def _item(number: int, *, fresh: bool = False) -> Item | None:
        fresh_reads.append((number, fresh))
        return read(number, fresh=fresh)

    monkeypatch.setattr(store, "item", _item)
    if change == "edited":
        store.write_issue_body(num, f"New text.\n\n### Dependencies\n\n- #{num}\n")
    else:
        store.close_by_hand(num, CloseReason.COMPLETED)
    before = store.issue(num)

    summary = run_premise(store, repo=REPO, mode="on", now=NOW)

    after = store.issue(num)
    assert before is not None
    assert after is not None
    if change == "edited":
        assert ("New text." in after.body, "Old text." in after.body) == (True, False)
        assert [line.repaired for line in summary.lines] == [True]
    else:
        assert (summary.lines, after) == ((), before)
    assert (num, True) in fresh_reads


def test_unfixed_reject_in_on_mode_writes_premise_reject_without_closing() -> None:
    """When 1 repair cannot fix a reject in `on` mode, `premise_reject` is set with no close."""
    store = InMemoryRoadmapStore()
    num = _seed_triage_item(store, body="   ")

    run_premise(store, repo=REPO, mode="on", now=NOW)

    item = store.item(num)
    assert item is not None
    assert item.state is GitHubState.OPEN
    assert item.job_record.get(PremiseRecordKey.VERDICT) == "reject"
    assert item.job_record.get(PremiseRecordKey.CAUSE) == "premise_reject"
    assert has_person_cause(item) is True
    assert "close_item" not in store.writes


def test_stage_guard_reads_recorded_verdict_without_model_call(tmp_path: Path) -> None:
    """Stage start treats recorded `premise.verdict` as a guard with no premise model call."""
    from devops_cli.roadmap.stage.stage import FalsePremise, StageTarget
    from devops_cli.roadmap.stage.stage_job_phases import guard_recorded_premise

    store = InMemoryRoadmapStore()
    body = "Fix bug in `src/devops_cli/ok.py`."
    outside, _ = body_hashes(body)
    rej_num = _seed_triage_item(
        store,
        body=body,
        status="status/ready",
        marks={
            PremiseRecordKey.VERDICT: "reject",
            PremiseRecordKey.RULE: "closed_dependency_not_planned",
            PremiseRecordKey.BODY_HASH: outside,
        },
    )
    rej_item = store.item(rej_num)
    assert rej_item is not None
    guarded = guard_recorded_premise(StageTarget(rej_item, "fix", "test-slug"))
    assert isinstance(guarded, FalsePremise)

    pass_num = _seed_triage_item(
        store,
        body=body,
        status="status/ready",
        marks={
            PremiseRecordKey.VERDICT: "pass",
            PremiseRecordKey.RULE: "none",
            PremiseRecordKey.BODY_HASH: outside,
        },
    )
    pass_item = store.item(pass_num)
    assert pass_item is not None
    assert guard_recorded_premise(StageTarget(pass_item, "fix", "test-slug")) is None


def test_cli_step_premise_dry_run_outputs_json() -> None:
    """`devops roadmap step premise --repo example/repo --dry-run` emits valid JSON cleanly."""
    result = runner.invoke(app, ["roadmap", "step", "premise", "--repo", REPO, "--dry-run"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output.strip())
    assert data["job"] == "premise"
    assert data["dry_run"] is True


def test_premise_cli_error_and_installed_store_and_helper_branches(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Cover CLI option validation/live store/error paths, stage guard hash mismatch, and helper
    branches for diff coverage (#5508)."""
    from devops_cli.exceptions import GitHubOperationError
    from devops_cli.roadmap.stage.stage import FalsePremise, StageTarget
    from devops_cli.roadmap.stage.stage_job_phases import _decide, guard_recorded_premise
    from devops_cli.roadmap.steps.premise import (
        PremiseLineResult,
        PremiseRunSummary,
        _remove_dependency_numbers,
    )
    from devops_cli.roadmap.stores.store import install_roadmap_store, reset_roadmap_store

    # 1. Invalid --repo and --dry-run + --confirm conflicts in CLI:
    bad_repo = runner.invoke(app, ["roadmap", "step", "premise", "--repo", "noslash"])
    assert bad_repo.exit_code == 1
    both = runner.invoke(
        app, ["roadmap", "step", "premise", "--repo", REPO, "--dry-run", "--confirm"]
    )
    assert both.exit_code == 1

    # 2. Installed store path + non-empty JSON lines + DevOpsCLIError exit 1:
    store = InMemoryRoadmapStore()
    num = _seed_triage_item(store, body="   ")
    install_roadmap_store(lambda *_args, **_kwargs: store)
    try:
        ok = runner.invoke(app, ["roadmap", "step", "premise", "--repo", REPO, "--confirm"])
        assert ok.exit_code == 0, ok.output
        payload = json.loads(ok.output.strip())
        assert payload["item"] == num
        assert payload["verdict"] == "reject"

        def _fail_run(*args: object, **kwargs: object) -> PremiseRunSummary:
            raise GitHubOperationError("simulated failure")

        monkeypatch.setattr("devops_cli.roadmap.steps.premise.run_premise", _fail_run)
        err = runner.invoke(app, ["roadmap", "step", "premise", "--repo", REPO, "--confirm"])
        assert err.exit_code == 1
    finally:
        reset_roadmap_store()

    # 3. Serialization with optional cause/shadow_band/reason:
    summary = PremiseRunSummary(
        repo=REPO,
        mode="shadow",
        dry_run=False,
        lines=(
            PremiseLineResult(
                number=42,
                verdict="reject",
                rule="empty_body",
                repaired=True,
                cause="premise_reject",
                shadow_band="review",
                reason="Body is empty.",
            ),
        ),
    )
    parsed = json.loads(summary.to_json_lines())
    assert parsed["cause"] == "premise_reject"
    assert parsed["shadow_band"] == "review"
    assert parsed["reason"] == "Body is empty."

    # 4. Closed / claimed items are not due; helper edge cases:
    closed_item = store.item(num)
    assert closed_item is not None
    store.close(num, CloseReason.NOT_PLANNED)
    assert is_premise_due(store.item(num)) is False  # type: ignore[arg-type]

    claimed = _seed_triage_item(store, body="Fix bug.")
    store.add_label(claimed, "owner/human")
    assert is_premise_due(store.item(claimed)) is False  # type: ignore[arg-type]

    partial_dep = "Fix bug.\n\n### Dependencies\n\n- #99 and still blocked by #100\n"
    cleaned = _remove_dependency_numbers(partial_dep, {99})
    assert "#100" in cleaned
    assert "#99" not in cleaned
    only_dep = "Fix bug.\n\n### Dependencies\n\n- #99\n"
    assert "None" in _remove_dependency_numbers(only_dep, {99})

    # 5. stage_job_phases guard hash mismatch and _decide returning FalsePremise:
    body = "Fix bug in `src/devops_cli/ok.py`."
    stale_num = _seed_triage_item(
        store,
        body=body,
        status="status/ready",
        marks={
            PremiseRecordKey.VERDICT: "reject",
            PremiseRecordKey.RULE: "empty_body",
            PremiseRecordKey.BODY_HASH: "stale-hash",
        },
    )
    stale_item = store.item(stale_num)
    assert stale_item is not None
    assert guard_recorded_premise(StageTarget(stale_item, "fix", "s")) is None

    outside, _ = body_hashes(body)
    cur_num = _seed_triage_item(
        store,
        body=body,
        status="status/ready",
        marks={
            PremiseRecordKey.VERDICT: "reject",
            PremiseRecordKey.RULE: "empty_body",
            PremiseRecordKey.BODY_HASH: outside,
        },
    )
    cur_item = store.item(cur_num)
    assert cur_item is not None
    decided = _decide(store, REPO, tmp_path, None, None, StageTarget(cur_item, "fix", "s"))  # type: ignore[arg-type]
    assert isinstance(decided, FalsePremise)


def test_a_premise_round_in_mode_on_starts_its_inflow_series(otlp: FakeCollector) -> None:
    """Test first for #9153: a premise round in mode `on` starts a zero person cause inflow
    series for its repository and the cause `premise_reject` before the first item."""
    from devops_cli.telemetry.instruments import ROADMAP_PERSON_CAUSE_INFLOW_TOTAL

    store = InMemoryRoadmapStore()
    _seed_triage_item(store)

    run_premise(store, repo=REPO, mode="on", now=NOW)

    assert otlp.points(ROADMAP_PERSON_CAUSE_INFLOW_TOTAL.name) == [
        ({"repo": REPO, "cause": "premise_reject"}, 0.0)
    ]


def test_a_premise_round_in_mode_plan_starts_no_inflow_series(otlp: FakeCollector) -> None:
    """Test first for #9153: a premise round in mode `plan` can emit no cause, so it starts no
    person cause inflow series."""
    from devops_cli.telemetry.instruments import ROADMAP_PERSON_CAUSE_INFLOW_TOTAL

    store = InMemoryRoadmapStore()
    _seed_triage_item(store, body="   ")

    run_premise(store, repo=REPO, mode="plan", now=NOW)

    assert otlp.points(ROADMAP_PERSON_CAUSE_INFLOW_TOTAL.name) == []
