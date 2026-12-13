"""The lines that name the commit that a `devops infra` command read, and where the checkout is
(#5162). The read itself runs through the onboarding (`tests/infra/test_onboard.py`)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.infra.repo_tree import (
    OriginHold,
    is_commit_sha,
    origin_holds,
    ref_name,
    ref_steps,
    render_read,
    resolve_ref,
)
from devops_cli.models.infra import ReadCommit
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.infra import DEFAULT_BRANCH, OLD_COMMIT, ORIGIN_COMMIT, git_command

_READ = f"Reads {DEFAULT_BRANCH} at {ORIGIN_COMMIT}, not the working tree of the checkout."


@pytest.mark.parametrize(
    ("branch", "commit", "lines"),
    [
        pytest.param("main", ORIGIN_COMMIT, [_READ], id="at-the-commit"),
        pytest.param(
            "main",
            OLD_COMMIT,
            [_READ, f"The checkout is on the branch main at {OLD_COMMIT}, not on origin/main."],
            id="behind-origin",
        ),
        pytest.param(
            None,
            OLD_COMMIT,
            [_READ, f"The checkout is on a detached HEAD at {OLD_COMMIT}, not on origin/main."],
            id="detached",
        ),
        pytest.param(
            None,
            None,
            [_READ, "The checkout has no commit."],
            id="no-commit",
        ),
    ],
)
def test_the_read_names_the_commit_and_a_checkout_at_another_commit(
    branch: str | None, commit: str | None, lines: list[str]
) -> None:
    read = ReadCommit(
        ref=DEFAULT_BRANCH, commit=ORIGIN_COMMIT, checkout_branch=branch, checkout_commit=commit
    )

    assert render_read(read) == lines


@pytest.mark.parametrize(
    ("ref", "expected"),
    [
        pytest.param("0123456789abcdef0123456789abcdef01234567", True, id="sha"),
        pytest.param("0123456789ABCDEF0123456789ABCDEF01234567", True, id="sha-upper"),
        pytest.param("main", False, id="branch"),
        pytest.param("0123456789abcdef0123456789abcdef0123456", False, id="short"),
        pytest.param("0123456789abcdef0123456789abcdef012345678", False, id="long"),
        pytest.param("0123456789abcdef0123456789abcdef0123456g", False, id="not-hex"),
    ],
)
def test_a_commit_sha_is_forty_hexadecimal_characters(ref: str, expected: bool) -> None:
    """The webhook gives a commit SHA where a command names a ref, and the read tells it from a
    branch and from the head of a pull request (#9286)."""
    assert is_commit_sha(ref) is expected


def test_a_commit_sha_is_fetched_and_checked_and_named_as_given() -> None:
    """The steps of a commit SHA fetch that commit from `origin` and check it, and the read names
    the SHA as given (#9286)."""
    commit = "0123456789abcdef0123456789abcdef01234567"

    assert ref_steps(commit) == [
        (
            f"the fetch of the commit {commit} from origin",
            ("fetch", "--quiet", "origin", commit),
        ),
        (
            f"the commit {commit}",
            ("rev-parse", "--verify", "--end-of-options", f"{commit}^{{commit}}"),
        ),
    ]
    assert ref_name(commit) == commit


def test_resolve_ref_gives_the_commit_of_a_sha_that_origin_holds(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`resolve_ref` fetches `origin` and gives the commit of a SHA, as the head of an apply (#9286)."""
    commit = "0123456789abcdef0123456789abcdef01234567"
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    process_fake.answer(
        git_command(checkout, "fetch", "--quiet", "origin"),
        ProcessAnswer(),
    )
    process_fake.answer(
        git_command(checkout, "rev-parse", "--verify"),
        ProcessAnswer(stdout=f"{commit}\n"),
    )

    assert resolve_ref(checkout, commit) == commit


def test_origin_holds_a_sha_on_the_default_branch(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """With `fetch` false, `origin_holds` reads the commits that `prepare` fetched, and a SHA ref
    counts only on the default branch (#9286)."""
    commit = "0123456789abcdef0123456789abcdef01234567"
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    process_fake.answer(
        git_command(checkout, "merge-base", "--is-ancestor"),
        ProcessAnswer(),
    )

    assert origin_holds(checkout, commit, commit, fetch=False) is OriginHold.DEFAULT_BRANCH
    assert not [call for call in process_fake.calls if "fetch" in call.argv]
