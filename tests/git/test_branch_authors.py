"""The one predicate that picks the author that is not the App, and its callers (#11293).

The watch row and the guard of the fix Jobs' `prepare` container read the authors of a branch with
the same function and pick the person's author with the same predicate. A clean merge by a person
is no commit of a person.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from devops_cli.exceptions import DevOpsCLIError
from devops_cli.git.branch_authors import other_author
from devops_cli.git.worktree_add import check_authors
from devops_cli.roadmap.clone_git import branch_authors, branch_person_author
from tests.support.roadmap_stage import STAGE_NAME, StageRepo

pytestmark = pytest.mark.live("git")

APP_ONLY = "app-only"
PERSON_BRANCH = "person-branch"
CLEAN_MERGE = "clean-merge"


@pytest.mark.parametrize(
    ("authors", "bot", "expected"),
    [
        ([STAGE_NAME, STAGE_NAME], STAGE_NAME, None),
        ([STAGE_NAME, "Person"], STAGE_NAME, "Person"),
        (["Person", STAGE_NAME], STAGE_NAME, "Person"),
        (["Person"], None, "Person"),
        ([], STAGE_NAME, None),
    ],
    ids=["app-only", "person", "person-first", "no-bot", "empty"],
)
def test_other_author_gives_the_first_author_that_is_not_the_app(
    authors: list[str], bot: str | None, expected: str | None
) -> None:
    """`other_author` gives the first author that is not the App, and None when the App wrote
    every commit. With no configured App it gives the first author."""
    assert other_author(authors, bot) == expected


def test_branch_person_author_reads_the_branch_and_leaves_a_clean_merge_out(
    stage_repo: StageRepo, config: Callable[..., object]
) -> None:
    """`branch_person_author` gives None for an App-only branch and for a branch with an App
    commit and a clean merge by a person, and the person's name for a branch with a person's
    commit. The watch row's operation names the read."""
    config(service={"github_app": {"slug": "devops-roadmap"}})
    stage_repo.push_branch(APP_ONLY, author=STAGE_NAME)
    stage_repo.push_branch(PERSON_BRANCH, author="Person")
    stage_repo.push_branch(CLEAN_MERGE, author=STAGE_NAME)
    stage_repo.push_merge(CLEAN_MERGE, author="Person")

    assert (
        branch_person_author(stage_repo.clone, APP_ONLY, operation="roadmap.watch"),
        branch_person_author(stage_repo.clone, PERSON_BRANCH, operation="roadmap.watch"),
        branch_person_author(stage_repo.clone, CLEAN_MERGE, operation="roadmap.watch"),
    ) == (None, "Person", None)


def test_the_watch_row_and_the_prepare_guard_agree_on_both_branches(
    stage_repo: StageRepo, config: Callable[..., object]
) -> None:
    """The watch row and `check_authors` give the same person-commit answer on a branch with a
    person's commit and on a branch with only App commits and a clean merge by a person."""
    config(service={"github_app": {"slug": "devops-roadmap"}})
    stage_repo.push_branch(PERSON_BRANCH, author="Person")
    stage_repo.push_branch(CLEAN_MERGE, author=STAGE_NAME)
    stage_repo.push_merge(CLEAN_MERGE, author="Person")

    row_person = branch_person_author(stage_repo.clone, PERSON_BRANCH, operation="roadmap.watch")
    with pytest.raises(DevOpsCLIError, match="has a commit by Person"):
        check_authors(
            1,
            PERSON_BRANCH,
            branch_authors(stage_repo.clone, PERSON_BRANCH, operation="roadmap.watch"),
        )
    row_app = branch_person_author(stage_repo.clone, CLEAN_MERGE, operation="roadmap.watch")
    check_authors(
        1,
        CLEAN_MERGE,
        branch_authors(stage_repo.clone, CLEAN_MERGE, operation="roadmap.watch"),
    )

    assert (row_person is not None, row_app is None) == (True, True)
