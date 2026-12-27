"""Tests for `devops_cli.roadmap.priority_eval` and `intake_priority_cases.json` (#9557)."""

from __future__ import annotations

import ipaddress
import json
import re
from collections import Counter

from devops_cli.roadmap.duplicate_eval import checkout_labels
from devops_cli.roadmap.intake.intake_model import ModelEvidence, ModelPriorityFact, ModelProposal
from devops_cli.roadmap.priority_eval import (
    PRIORITY_CASES,
    PriorityCase,
    PriorityRoadmap,
    evaluate_priorities,
    load_priority_cases,
)
from devops_cli.roadmap.stores.store import Evidence, EvidenceKind, field_values
from tests.support.roadmap_intake import DEFAULT_PROPOSAL, FakeModel

_IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_RFC5737 = (
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
)


def test_load_priority_cases_validates_17_cases_about_quotes_and_privacy() -> None:
    """load_priority_cases loads 17 clean cases with RFC 5737 hygiene, quotes, and evidence."""
    raw = json.loads(PRIORITY_CASES.read_text(encoding="utf-8"))
    about = raw["about"].casefold()
    assert "13 cases of dan-petty/devops-cli are agent-filed items, open or closed" in about
    assert "corrected priority is the priority after an agent check" in about
    assert "4 cases of example/platform are invented" in about

    cases = load_priority_cases()
    assert Counter(case.repository for case in cases) == {
        "dan-petty/devops-cli": 13,
        "example/platform": 4,
    }

    evidence_cases = {case.name for case in cases if case.model_evidence is not None}
    assert evidence_cases == {"dan-petty/devops-cli#9486", "example/platform#104"}

    for case in cases:
        assert not ("<!--" in case.body and "stage." in case.body), case.name
        haystack = f"{case.title}\n{case.body}"
        for fact in case.model_facts:
            assert fact.quote in haystack, f"quote missing in {case.name}: {fact.quote!r}"
        if case.model_evidence is not None:
            assert case.model_evidence in case.confirmed_evidence
        for candidate_ip in _IP_RE.findall(case.body):
            try:
                addr = ipaddress.ip_address(candidate_ip)
            except ValueError:
                continue
            assert any(addr in net for net in _RFC5737), (
                f"non-RFC5737 IP {candidate_ip} in {case.name}"
            )


def test_seeded_priority_roadmap_answers_evidence_and_blocked_priorities_and_evaluates() -> None:
    """PriorityRoadmap serves confirmed_evidence and blocked_priorities; evaluate_priorities matches."""
    cases = load_priority_cases()
    by_name = {case.name: case for case in cases}
    labels = checkout_labels()

    ev_case = by_name["dan-petty/devops-cli#9486"]
    ev_road = PriorityRoadmap(case=ev_case, labels=labels)
    assert ev_case.model_evidence is not None
    assert ev_road.evidence_holds(
        Evidence(kind=EvidenceKind(ev_case.model_evidence.kind), value=ev_case.model_evidence.value)
    )
    assert not ev_road.evidence_holds(
        Evidence(kind=EvidenceKind.REGRESSION_COMMIT, value="0000000")
    )

    blk_case = by_name["dan-petty/devops-cli#9518"]
    blk_road = PriorityRoadmap(case=blk_case, labels=labels)
    issues = blk_road.issues()
    assert [(i.number, field_values(i.labels, {}).get("priority")) for i in issues] == [
        (5161, "P2-Medium")
    ]

    def _proposal_for(case: PriorityCase) -> dict[str, object]:
        payload: dict[str, object] = {
            **DEFAULT_PROPOSAL,
            "priority": case.model_priority,
            "priority_facts": [
                {"criterion": f.criterion, "quote": f.quote} for f in case.model_facts
            ],
        }
        if case.model_evidence is not None:
            payload["evidence"] = {
                "kind": case.model_evidence.kind,
                "value": case.model_evidence.value,
            }
        return payload

    model = FakeModel(proposals={case.title: _proposal_for(case) for case in cases})
    score = evaluate_priorities(cases, model, labels)

    assert score.failed == 0
    assert score.matched == 17
    assert score.passed
    # Ensure ModelPriorityFact and ModelEvidence serialize cleanly through ModelProposal
    sample = ModelProposal.model_validate(_proposal_for(ev_case))
    assert sample.priority_facts == [
        ModelPriorityFact(criterion=f.criterion, quote=f.quote) for f in ev_case.model_facts
    ]
    assert sample.evidence == ModelEvidence(
        kind=ev_case.model_evidence.kind, value=ev_case.model_evidence.value
    )
