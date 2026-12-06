"""Refine reads the answers of the question resolver (#4806).

Refine carries `resolve`'s record and latest comment in the proposal request (`resolved`), selects
unchanged items again when `resolve.answers_hash` changes, treats answered hashes in
`resolve.answers` and answered `OWNER` frames as answered without asking them again, turns
`P_STEP` resolve answers into the post-merge criterion, and writes `(owner decision)` and
`### Owner decisions` only for answers backed by verified quotes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake
import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_REFINE_COMMENT_MARKER,
    CONST_ROADMAP_REFINE_RULES_SINCE,
    CONST_ROADMAP_RESOLVE_COMMENT_MARKER,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import body_hashes, extract_section_and_outside, hash_text
from devops_cli.roadmap.owner_question import OwnerQuestion, QuestionOption
from devops_cli.roadmap.refine.refine import (
    QuestionAnswer,
    inspect_checkout,
    select_candidates,
)
from devops_cli.roadmap.stores.store import (
    RefineRecordKey,
    ResolveRecordKey,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    READY,
    REPO,
    refine_round,
    require_item,
    seed_with_body,
)

pytestmark = pytest.mark.usefixtures("keyring_store")


def _resolve_frame_comment(question: str) -> str:
    texts = MESSAGES.roadmap
    frame = OwnerQuestion(
        marker=CONST_ROADMAP_RESOLVE_COMMENT_MARKER,
        question=question,
        options=tuple(
            QuestionOption(text=text, result=result)
            for text, result in texts.resolve_owner_question_options.items()
        ),
        recommendation="Use the configured default.",
        evidence=("https://github.com/dan-petty/devops-cli/issues/1",),
    )
    return frame.render()


def test_proposal_request_includes_resolved_record_and_latest_comment(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The proposal request includes a `resolved` key with the resolve record and newest marked comment."""
    question = "Which backend holds the cache?"
    number = seed_with_body(store, f"Problem.\n\n## Key questions\n- {question}\n")
    item = require_item(store, number)
    entry = {
        "source": "key_questions",
        "class": "ANSWERABLE",
        "text": question,
        "question_hash": hash_text(question),
        "result": "answered",
        "answer_class": "K_DOC",
        "sources": [{"kind": "path", "ref": "src/sample.py:1", "digest": "abc"}],
    }
    store.set_marks(
        item,
        {
            ResolveRecordKey.ANSWERS: json.dumps([entry]),
            ResolveRecordKey.ANSWERS_HASH: "h-new",
        },
    )
    store.seed_comment(
        number,
        f"{CONST_ROADMAP_RESOLVE_COMMENT_MARKER}\n\nOld resolve comment.",
        author_association="OWNER",
        author_login="owner",
    )
    newest_comment = (
        f"{CONST_ROADMAP_RESOLVE_COMMENT_MARKER}\n\n"
        f"- [K_DOC] answered (key_questions): {question}\n"
        "  - Answer: Use Valkey. Sources: `src/sample.py:1`"
    )
    store.seed_comment(
        number,
        newest_comment,
        author_association="OWNER",
        author_login="owner",
    )
    model_fake.answer(READY)

    refine_round(store, git_repo)

    sent = json.loads(model_fake.calls[0].prompt)
    assert sent["resolved"] is not None
    assert sent["resolved"]["answers_hash"] == "h-new"
    assert sent["resolved"]["comment"] == newest_comment
    assert sent["resolved"]["record"][ResolveRecordKey.ANSWERS_HASH.value] == "h-new"
    assert sent["resolved"]["answers"][0]["question_hash"] == hash_text(question)


def test_changed_resolve_answers_hash_selects_unchanged_item(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """Refine selects an unchanged waiting item when `resolve.answers_hash` differs from its recorded hash."""
    body = "Body text unchanged."
    number = seed_with_body(store, body)
    store.seed_comment(
        number,
        f"{CONST_ROADMAP_REFINE_COMMENT_MARKER}\n\nNext step: reply with a decision.",
        author_association="OWNER",
        author_login="owner",
    )
    item = require_item(store, number)
    outside_hash, section_hash = body_hashes(body)
    store.set_marks(
        item,
        {
            RefineRecordKey.BODY_HASH: outside_hash,
            RefineRecordKey.SECTION_HASH: section_hash,
            RefineRecordKey.NEXT_STEP: "person",
            RefineRecordKey.RULES: CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
            RefineRecordKey.READ_AT: CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
            RefineRecordKey.RESOLVE_ANSWERS_HASH: "old-hash",
            ResolveRecordKey.ANSWERS_HASH: "old-hash",
        },
    )

    same_selected, waiting = select_candidates(store)
    store.set_marks(
        require_item(store, number),
        {
            ResolveRecordKey.ANSWERS_HASH: "new-hash",
            ResolveRecordKey.ANSWERS: json.dumps([{"question_hash": "q1", "result": "answered"}]),
        },
    )
    changed_selected, _ = select_candidates(store)

    assert (
        [it.number for it in same_selected],
        [w.item.number for w in waiting],
        [it.number for it in changed_selected],
    ) == ([], [number], [number])


def test_answered_question_hash_in_resolve_answers_is_not_asked_again(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A key question whose hash `resolve.answers` holds is neither sent in `body_questions` nor kept as open/person."""
    question = "Which queue stores retries?"
    number = seed_with_body(store, f"Problem.\n\n## Key questions\n- {question}\n")
    item = require_item(store, number)
    store.set_marks(
        item,
        {
            ResolveRecordKey.ANSWERS: json.dumps(
                [
                    {
                        "source": "key_questions",
                        "class": "ANSWERABLE",
                        "text": question,
                        "question_hash": hash_text(question),
                        "result": "answered",
                    }
                ]
            ),
            ResolveRecordKey.ANSWERS_HASH: "hash-answered",
        },
    )
    # Even if the model tries to re-ask the resolved question as `person`, refine drops the open question.
    reasked = READY.model_copy(
        update={
            "key_questions": [
                QuestionAnswer(
                    question=question,
                    answer="A person decides.",
                    kind="person",
                )
            ]
        }
    )
    model_fake.answer(reasked)

    plan = refine_round(store, git_repo)

    sent = json.loads(model_fake.calls[0].prompt)
    refined = plan.refined_items[0]
    assert sent["body_questions"] == []
    assert refined.open_questions == []
    assert [
        qa for qa in refined.proposal.key_questions if hash_text(qa.question) == hash_text(question)
    ] == []
    assert require_item(store, number).status == "Ready"


def test_p_step_resolve_answer_creates_post_merge_criterion_and_sets_ready(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A `P_STEP` resolve answer becomes the 'Pending an agent after the release' criterion for live proofs and sets the item Ready."""
    question = "Who confirms the live proof after the merge and release?"
    number = seed_with_body(store, f"Problem.\n\n## Key questions\n- {question}\n")
    item = require_item(store, number)
    store.set_marks(
        item,
        {
            ResolveRecordKey.ANSWERS: json.dumps(
                [
                    {
                        "source": "key_questions",
                        "class": "P_STEP",
                        "text": question,
                        "question_hash": hash_text(question),
                        "result": "criterion",
                    }
                ]
            ),
            ResolveRecordKey.ANSWERS_HASH: "hash-pstep",
        },
    )
    model_fake.answer(READY)

    plan = refine_round(store, git_repo)

    refined = plan.refined_items[0]
    criteria_names = [c.name for c in refined.proposal.acceptance_criteria]
    assert "Pending an agent after the release" in criteria_names
    assert refined.open_questions == []
    assert refined.next_step == "ready"
    assert require_item(store, number).status == "Ready"


def test_owner_frame_in_resolve_links_answer_and_closes_question(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """An `OWNER` frame from `resolve` feeds `owner_answer` in the request and holds no person question."""
    question = "Which secret value does the owner configure?"
    number = seed_with_body(store, f"Problem.\n\n## Key questions\n- {question}\n")
    item = require_item(store, number)
    store.set_marks(
        item,
        {
            ResolveRecordKey.OWNER_ASKED: json.dumps(
                [
                    {
                        "source": "key_questions",
                        "class": "OWNER",
                        "text": question,
                        "question_hash": hash_text(question),
                        "result": "framed",
                    }
                ]
            ),
            ResolveRecordKey.ANSWERS_HASH: "hash-owner",
        },
    )
    store.seed_comment(
        number,
        _resolve_frame_comment(question),
        author_association="OWNER",
        author_login="owner",
    )
    owner_reply = "Configure key-A via devops k8s push-secrets."
    store.seed_comment(
        number,
        owner_reply,
        author_association="MEMBER",
        author_login="alice",
    )
    model_fake.answer(READY)

    plan = refine_round(store, git_repo)

    sent = json.loads(model_fake.calls[0].prompt)
    assert sent["owner_answer"] == {
        "question": question,
        "answer": owner_reply,
        "frame": require_item(store, number).url,
    }
    assert sent["body_questions"] == []
    assert plan.refined_items[0].open_questions == []
    assert require_item(store, number).status == "Ready"


def test_resolve_answer_without_quote_marks_proposed_by_rule_with_no_owner_heading(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A resolve answer without a verified quote is marked '(proposed, by the rule of #N)' and writes neither '(owner decision)' nor '### Owner decisions'."""
    question = "Which retention period applies?"
    number = seed_with_body(store, f"Problem.\n\n## Key questions\n- {question}\n")
    item = require_item(store, number)
    store.set_marks(
        item,
        {
            ResolveRecordKey.ANSWERS: json.dumps(
                [
                    {
                        "source": "key_questions",
                        "class": "ANSWERABLE",
                        "text": question,
                        "question_hash": hash_text(question),
                        "result": "answered",
                        "answer_class": "K_BP",
                        "answer": "Keep artifacts for 7 days by the rule of #4769.",
                        "rule_issue": 4769,
                    }
                ]
            ),
            ResolveRecordKey.ANSWERS_HASH: "hash-rule",
        },
    )
    draft = READY.model_copy(
        update={
            "key_questions": [
                QuestionAnswer(
                    question=question,
                    answer="Keep artifacts for 7 days. (owner decision)",
                    kind="decision",
                    sources=[],
                )
            ]
        }
    )
    model_fake.answer(draft)

    plan = refine_round(store, git_repo)

    body = require_item(store, number).body
    _, section = extract_section_and_outside(body)
    assert section is not None
    assert "(proposed, by the rule of #4769)" in section
    assert "(owner decision)" not in section
    assert "Owner decisions" not in section
    assert plan.refined_items[0].next_step == "ready"


def test_resolve_answer_with_verified_quote_writes_owner_decision_and_cites_path(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A resolve answer with an exact quote from a tracked file writes '(owner decision)', '### Owner decisions', and cites the path."""
    sha = inspect_checkout(git_repo, REPO)
    tracked_content = (git_repo / "src/sample.py").read_text(encoding="utf-8")
    first_line = next(line.strip() for line in tracked_content.splitlines() if line.strip())
    question = "Which implementation pattern does sample follow?"
    number = seed_with_body(store, f"Problem.\n\n## Key questions\n- {question}\n")
    item = require_item(store, number)
    store.set_marks(
        item,
        {
            ResolveRecordKey.ANSWERS: json.dumps(
                [
                    {
                        "source": "key_questions",
                        "class": "ANSWERABLE",
                        "text": question,
                        "question_hash": hash_text(question),
                        "result": "answered",
                        "answer_class": "K_DOC",
                        "answer": f"Follow sample rule: {first_line}",
                        "quote": first_line,
                        "sources": [
                            {"kind": "path", "ref": "src/sample.py:1", "digest": hash_text(sha)}
                        ],
                    }
                ]
            ),
            ResolveRecordKey.ANSWERS_HASH: "hash-quoted",
        },
    )
    model_fake.answer(READY)

    plan = refine_round(store, git_repo)

    body = require_item(store, number).body
    _, section = extract_section_and_outside(body)
    assert section is not None
    assert "(owner decision)" in section
    assert "### Owner decisions" in section
    assert "src/sample.py:1" in section
    assert any(
        "(owner decision)" in qa.answer and "src/sample.py:1" in qa.sources
        for qa in plan.refined_items[0].proposal.key_questions
    )
    assert require_item(store, number).status == "Ready"


def test_ready_from_resolve_answers_alone_without_person_reply(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """An item reaches Ready from resolve answers alone when every key question has an answer and no person replied."""
    q1 = "Which storage backend holds metrics?"
    q2 = "Who checks production dashboards after release?"
    number = seed_with_body(store, f"Problem.\n\n## Key questions\n- {q1}\n- {q2}\n")
    item = require_item(store, number)
    tracked_line = next(
        line.strip()
        for line in (git_repo / "src/sample.py").read_text(encoding="utf-8").splitlines()
        if line.strip()
    )
    store.set_marks(
        item,
        {
            ResolveRecordKey.ANSWERS: json.dumps(
                [
                    {
                        "source": "key_questions",
                        "class": "ANSWERABLE",
                        "text": q1,
                        "question_hash": hash_text(q1),
                        "result": "answered",
                        "answer_class": "K_DOC",
                        "answer": f"Use tracked backend rule: {tracked_line}",
                        "quote": tracked_line,
                        "sources": [{"kind": "path", "ref": "src/sample.py:1", "digest": "d"}],
                    },
                    {
                        "source": "key_questions",
                        "class": "P_STEP",
                        "text": q2,
                        "question_hash": hash_text(q2),
                        "result": "criterion",
                    },
                ]
            ),
            ResolveRecordKey.ANSWERS_HASH: "hash-all",
        },
    )
    model_fake.answer(READY)

    plan = refine_round(store, git_repo)

    refined = plan.refined_items[0]
    assert refined.open_questions == []
    assert not any(qa.kind == "person" for qa in refined.proposal.key_questions)
    assert "Pending an agent after the release" in [
        c.name for c in refined.proposal.acceptance_criteria
    ]
    assert refined.next_step == "ready"
    assert require_item(store, number).status == "Ready"


def test_trusted_comment_quote_writes_owner_decision_and_untrusted_quote_is_rejected(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """Only an exact quote matching a trusted author comment earns '(owner decision)' and '### Owner decisions'."""
    q_trusted = "Which cache eviction policy applies?"
    q_untrusted = "Which retry backoff applies?"
    number = seed_with_body(
        store, f"Problem.\n\n## Key questions\n- {q_trusted}\n- {q_untrusted}\n"
    )
    trusted_quote = "Use LFU eviction across cache pods."
    untrusted_quote = "Use constant 1ms backoff."
    store.seed_comment(
        number,
        f"Decision note: {trusted_quote}",
        author_association="OWNER",
        author_login="owner",
    )
    store.seed_comment(
        number,
        f"Suggestion: {untrusted_quote}",
        author_association="NONE",
        author_login="stranger",
    )
    store.set_marks(
        require_item(store, number),
        {
            ResolveRecordKey.ANSWERS: json.dumps(
                [
                    {
                        "source": "key_questions",
                        "class": "ANSWERABLE",
                        "text": q_trusted,
                        "question_hash": hash_text(q_trusted),
                        "result": "answered",
                        "answer_class": "K_REC",
                        "answer": f"Eviction: {trusted_quote}",
                        "quote": trusted_quote,
                    },
                    {
                        "source": "key_questions",
                        "class": "ANSWERABLE",
                        "text": q_untrusted,
                        "question_hash": hash_text(q_untrusted),
                        "result": "answered",
                        "answer_class": "K_BP",
                        "answer": f"Backoff by the rule of #99: {untrusted_quote}",
                        "quote": untrusted_quote,
                        "rule_issue": 99,
                    },
                ]
            ),
            ResolveRecordKey.ANSWERS_HASH: "hash-comments",
        },
    )
    model_fake.answer(READY)

    plan = refine_round(store, git_repo)

    _, section = extract_section_and_outside(require_item(store, number).body)
    assert section is not None
    assert trusted_quote in section
    assert "### Owner decisions" in section
    assert "(owner decision)" in section
    assert "(proposed, by the rule of #99)" in section
    owner_qas = [
        qa for qa in plan.refined_items[0].proposal.key_questions if "(owner decision)" in qa.answer
    ]
    assert len(owner_qas) == 1
