"""No roadmap listing holds the onboarding issue of the Service (#8469).

The `onboard` row opens one issue for each repository that misses an onboarding dependency, and
writes `<!-- devops roadmap onboard -->` as the first line of its body
(`src/devops_cli/github/onboard/service_onboard.py`). That issue is a status record and names no
change that an agent can build, so `roadmap_issues` leaves it out, as it leaves out the
Dependency Dashboard of Renovate (`roadmap.skip_authors`). The test is the start of the body, after
the leading whitespace: a body that quotes the marker after other text stays a listing entry. The
roadmap is the in-memory store, and no model runs.
"""

from __future__ import annotations

from devops_cli.config.constants import CONST_ROADMAP_ONBOARD_ISSUE_MARKER
from devops_cli.roadmap.stores.store import (
    ItemField,
    roadmap_issues,
    select_candidates,
    select_items,
)
from tests.support.roadmap_intake import Roadmap

REPORT = "This repository is missing one or more onboarding dependencies checked by the Service.\n"
_PLACED = {ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"}


def test_the_listing_leaves_out_the_onboarding_issue() -> None:
    store = Roadmap().store
    store.seed_issue(
        "chore(repo): onboard repository dependencies",
        body=f"{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n\n{REPORT}",
        fields=_PLACED,
    )
    person = store.seed_issue("fix(roadmap): the inbox names a stale line", body="The body.")

    assert [issue.number for issue in roadmap_issues(store.issues())] == [person]


def test_leading_whitespace_before_the_marker_hides_the_issue() -> None:
    store = Roadmap().store
    store.seed_issue(
        "chore(repo): onboard repository dependencies",
        body=f"\n  {CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n",
        fields=_PLACED,
    )
    person = store.seed_issue("fix(roadmap): the inbox names a stale line", body="The body.")

    assert [issue.number for issue in roadmap_issues(store.issues())] == [person]


def test_the_item_and_candidate_lists_hold_no_onboarding_issue() -> None:
    store = Roadmap().store
    store.seed_issue(
        "chore(repo): onboard repository dependencies",
        body=f"{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n\n{REPORT}",
        fields=_PLACED,
    )
    store.seed_issue(
        "chore(repo): onboard repository dependencies",
        body=f"{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n\n{REPORT}",
    )

    assert (select_items(store.issues()), select_candidates(store.issues())) == ([], [])


def test_a_body_that_quotes_the_marker_stays_a_listing_entry() -> None:
    store = Roadmap().store
    quoting = store.seed_issue(
        "fix(roadmap): leave the onboarding issue out of intake and refine",
        body=f"The body.\n\n{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n",
        fields=_PLACED,
    )
    store.seed_issue(
        "chore(repo): onboard repository dependencies",
        body=f"{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n\n{REPORT}",
        fields=_PLACED,
    )

    assert (
        [issue.number for issue in roadmap_issues(store.issues())],
        [item.number for item in select_items(store.issues())],
    ) == ([quoting], [quoting])
