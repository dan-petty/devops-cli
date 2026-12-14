"""The owner question that refine asks (#3077).

A refine step that needs an owner decision posts one owner-question frame: the place of the first
open question in refine's section of the body, two options with their results, a recommendation,
the evidence and the hidden block with the question hash (#6196). The other open questions wait for a later round, so one run asks one question. When
an older open item already holds the frame of the same question, the item gets a link comment to it
instead of a second frame, and both records hold the same hash.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake
import pytest

from devops_cli.config import constants
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import extract_section_and_outside
from devops_cli.roadmap.owner_question import frame_hash
from devops_cli.roadmap.refine.refine import QuestionAnswer
from devops_cli.roadmap.stores.store import OwnerQuestionRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    READY,
    comment_bodies,
    refine_round,
    require_item,
    seed_item,
)

pytestmark = pytest.mark.usefixtures("keyring_store")


FIRST_QUESTION = "Which store holds the record?"
SECOND_QUESTION = "Should the job keep the old name?"
FIRST_OPEN = f"{FIRST_QUESTION} (a person decides)"
MARKER = constants.CONST_ROADMAP_REFINE_COMMENT_MARKER

# The body of a comment that asks a person a question, and of one that asks nobody (#9819).
FRAME = f"{MARKER}\n**Owner question:** {FIRST_QUESTION}\n\n<!-- owner-question:{'a' * 64} -->"
LINK = (
    f"{MARKER}\nThe owner question of this item is on #4605: "
    "https://example.com/issues/4605#issuecomment-1\n\nAnswer it there."
)
STATUS = (
    f"{MARKER}\nNext step: the stage job writes the plan of the item.\n"
    "See the section Proposed design of the body."
)
WAIT = f"{MARKER}\nNext step: wait until 2026-12-15."


def test_a_comment_asks_a_person_a_question_only_as_a_frame_or_a_link() -> None:
    """The cap on the comments of a P0 or P1 item counts only the comments that ask a person a
    question (#9819). A frame asks the owner, and a link asks the owner to answer the frame of
    another item. A status comment and a wait comment ask nobody."""
    from devops_cli.roadmap.owner_question import asks_a_person

    assert (
        asks_a_person(FRAME),
        asks_a_person(LINK),
        asks_a_person(STATUS),
        asks_a_person(WAIT),
    ) == (True, True, False, False)


def _two_questions() -> object:
    """A proposal that leaves two questions to a person: the first is the one that a round asks."""
    return READY.model_copy(
        update={
            "key_questions": [
                QuestionAnswer(question=FIRST_QUESTION, answer="A person picks it.", kind="person"),
                QuestionAnswer(
                    question=SECOND_QUESTION, answer="A person picks it.", kind="person"
                ),
            ]
        }
    )


def _open_item(store: InMemoryRoadmapStore) -> int:
    """A New backlog P1 on a private repository."""
    store.seed_visibility(is_private=True)
    return seed_item(store, "New", "P1-High")


def test_a_refine_step_posts_one_frame_for_the_first_question_of_the_run(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The comment of a wait on a person is one owner-question frame: the place of the first open
    question in the section, the two options with their results, the recommendation, the evidence
    link and the hidden block with the hash that the record keeps. The section holds the question,
    and the frame does not repeat it (#6196). The second question waits for a later round."""
    number = _open_item(store)
    model_fake.answer(_two_questions())

    refine_round(store, git_repo)

    (comment,) = comment_bodies(store, number)
    record = require_item(store, number).job_record
    options = MESSAGES.roadmap.refine_owner_question_options
    _, section = extract_section_and_outside(store.read_issue_body(number))
    assert (
        comment.startswith(MARKER),
        comment.count(FIRST_QUESTION),
        FIRST_QUESTION in (section or ""),
        SECOND_QUESTION in comment,
        len(options),
        [text in comment and result in comment for text, result in options.items()],
        MESSAGES.roadmap.refine_owner_question_recommendation in comment,
        require_item(store, number).url in comment,
        frame_hash(comment),
        record.get(OwnerQuestionRecordKey.HASH),
        record.get(OwnerQuestionRecordKey.TEXT),
        record.get(OwnerQuestionRecordKey.ANSWER),
    ) == (
        True,
        0,
        True,
        False,
        2,
        [True, True],
        True,
        True,
        record.get(OwnerQuestionRecordKey.HASH),
        frame_hash(comment),
        FIRST_OPEN,
        None,
    )


def test_a_second_item_that_asks_the_same_question_links_the_frame_of_the_older_item(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """Two items that ask one question post one frame: the older item holds it, the second item
    gets a link to it, and both records hold its hash."""
    store.seed_visibility(is_private=True)
    older = seed_item(store, "New", "P1-High")
    newer = seed_item(store, "New", "P1-High")
    model_fake.answer(_two_questions())

    refine_round(store, git_repo, limit=2)

    (frame,) = comment_bodies(store, older)
    (link,) = comment_bodies(store, newer)
    question_hash = require_item(store, older).job_record.get(OwnerQuestionRecordKey.HASH)
    assert (
        frame_hash(frame),
        frame_hash(link),
        question_hash,
        require_item(store, newer).job_record.get(OwnerQuestionRecordKey.HASH),
        link.startswith(MARKER),
        f"on #{older}:" in link,
        require_item(store, older).url in link,
    ) == (question_hash, None, question_hash, question_hash, True, True, True)
