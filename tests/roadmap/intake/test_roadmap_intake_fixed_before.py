"""The fixed-before search of intake: a candidate that a merged pull request or an issue closed as
completed already fixed gets the flag `intake.duplicate_of`, and nothing is closed (#5509).
"""

from __future__ import annotations

from datetime import timedelta

from devops_cli.roadmap.intake.intake_flag import recorded_flag
from devops_cli.roadmap.stores.store import GitHubState
from tests.support.roadmap_intake import NOW, FakeModel, Roadmap

COMPLETED = "completed"


def _merged(roadmap: Roadmap, title: str, *paths: str, days: int = 10) -> int:
    """A pull request that merged `days` days before `NOW` and changed `paths`."""
    number = roadmap.issue(
        title,
        pull_request=True,
        state=GitHubState.CLOSED,
        merged_at=NOW - timedelta(days=days),
        closed_at=NOW - timedelta(days=days),
    )
    roadmap.store.seed_pull_files(number, *paths)
    return number


def test_a_merged_pull_request_that_changed_the_same_path_flags_a_new_item(
    roadmap: Roadmap,
) -> None:
    """The model names a merged pull request as the same change, and the pull request changed a
    path that the candidate names: the item holds the flag with the number of the pull request,
    and intake closes nothing."""
    merged = _merged(roadmap, "Cache embeddings on disk", "src/app/cache.py")
    candidate = roadmap.issue("Cache embeddings", "Keep them in `src/app/cache.py`.")

    roadmap.run(FakeModel(duplicates={"Cache embeddings": "Cache embeddings on disk"}), now=NOW)

    flag = recorded_flag(roadmap.item(candidate))
    assert (
        flag and (flag.number, flag.time),
        roadmap.store.closures(candidate),
        roadmap.fields(candidate)[0],
    ) == ((merged, NOW), [], "New")


def test_a_merged_pull_request_that_shares_no_path_flags_nothing(roadmap: Roadmap) -> None:
    """The model names the pull request, but it changed no path that the candidate names: the
    candidate is placed with no flag."""
    _merged(roadmap, "Cache embeddings on disk", "src/app/store.py")
    candidate = roadmap.issue("Cache embeddings", "Keep them in `src/app/cache.py`.")

    roadmap.run(FakeModel(duplicates={"Cache embeddings": "Cache embeddings on disk"}), now=NOW)

    assert (recorded_flag(roadmap.item(candidate)), roadmap.fields(candidate)[0]) == (None, "New")


def test_a_shared_path_alone_flags_nothing(roadmap: Roadmap) -> None:
    """The model names no duplicate, and a merged pull request changed the path that the candidate
    names: the candidate is placed with no flag."""
    _merged(roadmap, "Retry the upload", "src/app/cache.py")
    candidate = roadmap.issue("Cache embeddings", "Keep them in `src/app/cache.py`.")

    roadmap.run(FakeModel(), now=NOW)

    assert recorded_flag(roadmap.item(candidate)) is None


def test_an_issue_closed_as_completed_flags_a_new_item(roadmap: Roadmap) -> None:
    """A completed issue that is no Item is a candidate of the duplicate search, and a match
    flags with no path check: an issue holds no changed paths."""
    fixed = roadmap.issue(
        "Warm the cache",
        state=GitHubState.CLOSED,
        state_reason=COMPLETED,
        closed_at=NOW - timedelta(days=30),
    )
    candidate = roadmap.issue("Cache warm-up")

    roadmap.run(FakeModel(duplicates={"Cache warm-up": "Warm the cache"}), now=NOW)

    flag = recorded_flag(roadmap.item(candidate))
    assert flag
    assert flag.number == fixed


def test_only_a_fix_of_the_last_90_days_is_a_candidate(roadmap: Roadmap) -> None:
    """A pull request merged 89 days ago and an issue closed 89 days ago are on the shortlist. A
    pull request merged 91 days ago and an issue closed 91 days ago are not."""
    recent_pull = _merged(roadmap, "Recent pull", days=89)
    old_pull = _merged(roadmap, "Old pull", days=91)
    recent_issue = roadmap.issue(
        "Recent issue",
        state=GitHubState.CLOSED,
        state_reason=COMPLETED,
        closed_at=NOW - timedelta(days=89),
    )
    old_issue = roadmap.issue(
        "Old issue",
        state=GitHubState.CLOSED,
        state_reason=COMPLETED,
        closed_at=NOW - timedelta(days=91),
    )
    roadmap.issue("Something new")
    model = FakeModel()

    roadmap.run(model, now=NOW)

    (request,) = model.requests
    listed = {neighbour.number for neighbour in request.shortlist}
    assert (
        {recent_pull, recent_issue} <= listed,
        {old_pull, old_issue} & listed,
    ) == (True, set())


def test_a_flagged_candidate_is_not_closed_and_keeps_its_place(roadmap: Roadmap) -> None:
    """The flag is a mark: the candidate stays open, with the Priority that intake placed."""
    _merged(roadmap, "Cache embeddings on disk", "src/app/cache.py")
    candidate = roadmap.issue("Cache embeddings", "Keep them in `src/app/cache.py`.")

    writes = roadmap.run(
        FakeModel(duplicates={"Cache embeddings": "Cache embeddings on disk"}), now=NOW
    )

    issue = next(found for found in roadmap.store.issues() if found.number == candidate)
    assert (
        issue.state,
        roadmap.fields(candidate)[1],
        [write for write in writes if "close" in write.operation],
    ) == (GitHubState.OPEN, "P2-Medium", [])
