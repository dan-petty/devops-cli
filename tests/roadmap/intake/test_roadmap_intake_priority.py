"""Priority derivation from checked urgency facts, blocker priority, and P0 evidence parity (#9557)."""

from __future__ import annotations

from devops_cli.roadmap.intake.intake import Filer, NewCandidate
from devops_cli.roadmap.intake.intake_model import intake_system_prompt
from devops_cli.roadmap.stores.store import Evidence, EvidenceKind
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_intake import FakeModel, Roadmap


def test_quote_not_in_text_is_refused_and_passing_p1_fact_sets_p1(roadmap: Roadmap) -> None:
    """An absent P0 quote is refused and a passing P1 quote sets P1-High."""
    body = "Retry storm burns 3x tokens on every timeout."
    candidate = NewCandidate(title="fix(ai): cap retries", body=body, filed_by=Filer.AGENT)
    proposal = {
        "type": "type/bug",
        "priority": "P0-Critical",
        "priority_reason": "which is a CI failure.",
        "priority_facts": [
            {"criterion": "ci_fails", "quote": "Required check CI failed on main."},
            {"criterion": "retries", "quote": "Retry storm burns 3x tokens on every timeout."},
        ],
    }

    plan = roadmap.plan(FakeModel(proposals={"fix(ai): cap retries": proposal}), new=candidate)
    (decision,) = plan.decisions

    assert decision.priority == "P1-High"
    assert decision.comment is not None
    assert "ci_fails" in decision.comment
    assert "Retry storm burns 3x tokens on every timeout." in decision.comment


def test_criterion_p0_fact_and_ci_slow_set_p0_critical(roadmap: Roadmap) -> None:
    """A passing P0 fact and a passing ci_slow fact each set P0-Critical."""
    first = NewCandidate(
        title="fix(ci): required check red",
        body="Required check Tests & Coverage fails on every pull request.",
        filed_by=Filer.AGENT,
    )
    slow = NewCandidate(
        title="fix(ci): slow check",
        body="Required check DevContainer Image averages 7 minutes, over the 6 minute budget.",
        filed_by=Filer.AGENT,
    )
    model = FakeModel(
        proposals={
            "fix(ci): required check red": {
                "type": "type/bug",
                "priority": "P0-Critical",
                "priority_facts": [
                    {
                        "criterion": "ci_fails",
                        "quote": "Required check Tests & Coverage fails on every pull request.",
                    }
                ],
            },
            "fix(ci): slow check": {
                "type": "type/bug",
                "priority": "P0-Critical",
                "priority_facts": [
                    {
                        "criterion": "ci_slow",
                        "quote": "Required check DevContainer Image averages 7 minutes, over the 6 minute budget.",
                    }
                ],
            },
        }
    )

    first_decision = roadmap.plan(model, new=first).decisions[0]
    slow_decision = roadmap.plan(model, new=slow).decisions[0]

    assert (first_decision.priority, slow_decision.priority) == ("P0-Critical", "P0-Critical")


def test_blocker_fact_requires_blocked_issue_under_dependencies_at_matching_priority(
    roadmap: Roadmap,
) -> None:
    """blocks_p1 passes only when Dependencies says this item blocks a P1-or-higher issue."""
    p1_num = roadmap.finished("feat(k8s): p1 target", priority="P1-High")
    p2_num = roadmap.finished("feat(k8s): p2 target", priority="P2-Medium")

    blocks_p1 = NewCandidate(
        title="fix: unblocks p1",
        body=f"### Dependencies\n\nThis item blocks #{p1_num}.\n",
        filed_by=Filer.AGENT,
    )
    blocks_p2 = NewCandidate(
        title="fix: unblocks p2",
        body=f"### Dependencies\n\nThis item blocks #{p2_num}.\n",
        filed_by=Filer.AGENT,
    )
    depends_p1 = NewCandidate(
        title="fix: depends on p1",
        body=f"### Dependencies\n\nDepends on #{p1_num}.\n",
        filed_by=Filer.AGENT,
    )
    model = FakeModel(
        proposals={
            "fix: unblocks p1": {
                "type": "type/bug",
                "priority": "P1-High",
                "priority_facts": [
                    {"criterion": "blocks_p1", "quote": f"This item blocks #{p1_num}."}
                ],
            },
            "fix: unblocks p2": {
                "type": "type/bug",
                "priority": "P1-High",
                "priority_facts": [
                    {"criterion": "blocks_p1", "quote": f"This item blocks #{p2_num}."}
                ],
            },
            "fix: depends on p1": {
                "type": "type/bug",
                "priority": "P1-High",
                "priority_facts": [{"criterion": "blocks_p1", "quote": f"Depends on #{p1_num}."}],
            },
        }
    )

    assert (
        roadmap.plan(model, new=blocks_p1).decisions[0].priority,
        roadmap.plan(model, new=blocks_p2).decisions[0].priority,
        roadmap.plan(model, new=depends_p1).decisions[0].priority,
    ) == ("P1-High", "P2-Medium", "P2-Medium")


def test_evidence_parity_and_model_caps_without_facts(roadmap: Roadmap) -> None:
    """Confirmed evidence beats no-evidence P0, combines with a P1 fact as P0, and caps P0/P1."""
    roadmap.store.seed_evidence(Evidence(kind=EvidenceKind.REGRESSION_COMMIT, value="abc1234"))
    with_evidence = NewCandidate(
        title="fix: agent evidence", body="Introduced by abc1234.", filed_by=Filer.AGENT
    )
    no_evidence = NewCandidate(
        title="fix: agent bare p0", body="Something broke.", filed_by=Filer.AGENT
    )
    p1_and_evidence = NewCandidate(
        title="fix: agent p1 and evidence",
        body="Retries doubled. Introduced by abc1234.",
        filed_by=Filer.AGENT,
    )
    bare_p1 = NewCandidate(title="fix: agent bare p1", body="Minor slowdown.", filed_by=Filer.AGENT)
    model = FakeModel(
        proposals={
            "fix: agent evidence": {
                "type": "type/bug",
                "priority": "P0-Critical",
                "evidence": {"kind": "regression_commit", "value": "abc1234"},
            },
            "fix: agent bare p0": {"type": "type/bug", "priority": "P0-Critical"},
            "fix: agent p1 and evidence": {
                "type": "type/bug",
                "priority": "P1-High",
                "priority_facts": [{"criterion": "retries", "quote": "Retries doubled."}],
                "evidence": {"kind": "regression_commit", "value": "abc1234"},
            },
            "fix: agent bare p1": {"type": "type/bug", "priority": "P1-High"},
        }
    )

    ev_dec = roadmap.plan(model, new=with_evidence).decisions[0]
    bare_p0_dec = roadmap.plan(model, new=no_evidence).decisions[0]
    p1_ev_dec = roadmap.plan(model, new=p1_and_evidence).decisions[0]
    bare_p1_dec = roadmap.plan(model, new=bare_p1).decisions[0]

    assert (ev_dec.priority, bare_p0_dec.priority, p1_ev_dec.priority, bare_p1_dec.priority) == (
        "P0-Critical",
        "P1-High",
        "P0-Critical",
        "P2-Medium",
    )
    assert bare_p0_dec.comment is not None
    assert "capped" in bare_p0_dec.comment.casefold()
    assert bare_p1_dec.comment is not None
    assert "capped" in bare_p1_dec.comment.casefold()


def test_prompt_defines_exact_criteria_and_counterexamples() -> None:
    """The intake system prompt holds the three definitions, four counterexamples, and manual-check note."""
    text = intake_system_prompt().casefold()
    for needle in (
        "ci_fails",
        "ci_slow",
        "service_jobs_fail",
        "5 min",
        "1 min",
        "required check",
        "audit job",
        "manual",
        "latent risk",
        "never worked",
        "incident",
        "working fallback",
    ):
        assert needle in text, f"missing {needle!r} in intake system prompt"


def test_intake_page_defines_exact_criteria_and_counterexamples() -> None:
    """docs/roadmap/intake.md holds the three definitions and the four counterexamples."""
    text = (REPO_ROOT / "docs/roadmap/intake.md").read_text(encoding="utf-8").casefold()
    for needle in (
        "ci_fails",
        "ci_slow",
        "service_jobs_fail",
        "required check",
        "6 min",
        "audit job",
        "manual",
        "latent risk",
        "never worked",
        "incident",
        "working fallback",
    ):
        assert needle in text, f"missing {needle!r} in docs/roadmap/intake.md"
