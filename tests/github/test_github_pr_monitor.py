"""The monitor's own reads: the pull request of a branch, Copilot's review state and the
reviewers' verdicts (#983, #1345).

The monitor judges the rest through the merge-readiness verdict; its loop and exit codes are
tested over GitHub's two edges in `tests/commands/test_pr.py`.
"""

from __future__ import annotations

import json

import pytest

from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.github.pr_monitor import (
    CopilotTimeline,
    fetch_raw_reviews,
    query_timeline_copilot_state,
    resolve_branch_pr_number,
)
from devops_cli.github.pr_threads import ReviewComment, ReviewThread
from tests.support.copilot_review_payloads import (
    FIRST_REVIEW_ID,
    MAINTAINER,
    NO_CHANGES,
    SECOND_REVIEW_ID,
    TIMELINE_COPILOT,
    copilot_pass,
    copilot_review,
    review_requested,
    reviewed,
    work_started,
)
from tests.support.fakes.github import GitHubApiFake, github_json, next_page
from tests.support.fakes.process import ProcessAnswer, ProcessFake

# The timeline and the reviews of PR #168, as the GitHub session reads them (#983).
_TIMELINE_168 = "/repos/dan-petty/devops-cli/issues/168/timeline?per_page=100"
_REVIEWS_168 = "/repos/dan-petty/devops-cli/pulls/168/reviews?per_page=100"
_CHECK_RUNS_7316135 = "/repos/dan-petty/devops-cli/commits/7316135/check-runs?per_page=100"


class TestResolveBranchPrNumber:
    """Test resolving PR number from branch."""

    @pytest.fixture(autouse=True)
    def setup_rate_limit(self, process_fake: ProcessFake) -> None:
        import time

        fresh_quota = {"limit": 5000, "remaining": 5000, "reset": time.time() + 60}
        payload = json.dumps({"resources": {"core": fresh_quota, "graphql": fresh_quota}})
        process_fake.answer(["gh", "api", "rate_limit"], ProcessAnswer(stdout=payload))

    def test_resolves_pr_number_from_branch(self, process_fake: ProcessFake) -> None:
        process_fake.answer(
            [
                "gh",
                "api",
                "repos/example-org/app/pulls?head=example-org:feat/test&state=open",
                "--jq",
                ".[0].number",
            ],
            ProcessAnswer(returncode=0, stdout="168\n"),
        )
        num = resolve_branch_pr_number("feat/test", owner="example-org", repo="app")
        assert num == 168

    def test_raises_when_git_branch_cannot_be_determined(self, process_fake: ProcessFake) -> None:
        process_fake.answer(
            ["git", "branch", "--show-current"], ProcessAnswer(returncode=1, stderr="git error")
        )
        with pytest.raises(GitHubOperationError, match="Unable to determine current git branch"):
            resolve_branch_pr_number(owner="example-org", repo="app")

    def test_raises_when_no_open_pull_request_found(self, process_fake: ProcessFake) -> None:
        process_fake.answer(
            [
                "gh",
                "api",
                "repos/example-org/app/pulls?head=example-org:feat/untracked&state=open",
                "--jq",
                ".[0].number",
            ],
            ProcessAnswer(returncode=0, stdout="null\n"),
        )
        process_fake.answer(
            [
                "gh",
                "pr",
                "view",
                "feat/untracked",
                "--json",
                "number",
                "--jq",
                ".number",
                "-R",
                "example-org/app",
            ],
            ProcessAnswer(returncode=1, stderr="no pull requests found"),
        )
        with pytest.raises(GitHubOperationError, match="No open pull request found"):
            resolve_branch_pr_number("feat/untracked", owner="example-org", repo="app")


class TestCopilotAndReviewState:
    """Copilot's review state and the reviewers' verdict, the monitor's review gate."""

    def testdetect_copilot_status_detects_changes_recommended_in_body(
        self, github_api: GitHubApiFake
    ) -> None:
        reviews_data = [
            {
                "user": {"login": "copilot-pull-request-reviewer[bot]"},
                "state": "COMMENTED",
                "body": "### 🟡 Changes recommended\n\nUnresolved concerns remain.",
                "submitted_at": "2026-09-12T14:00:00Z",
            }
        ]
        from devops_cli.github.pr_monitor import detect_copilot_status

        github_api.route("GET", _TIMELINE_168, github_json([]))
        status = detect_copilot_status("dan-petty", "devops-cli", 168, reviews_data)
        assert status.state == "changes_requested"
        assert status.is_active is False
        assert "recommended changes" in status.message

    def testdetect_copilot_status_completed_when_zero_unresolved_threads(
        self, github_api: GitHubApiFake
    ) -> None:
        reviews_data = [
            {
                "user": {"login": "copilot-pull-request-reviewer[bot]"},
                "state": "COMMENTED",
                "body": "### 🟡 Changes recommended\n\nUnresolved concerns remain.",
                "submitted_at": "2026-09-12T14:00:00Z",
            }
        ]
        from devops_cli.github.pr_monitor import detect_copilot_status

        github_api.route("GET", _TIMELINE_168, github_json([]))
        status = detect_copilot_status(
            "dan-petty", "devops-cli", 168, reviews_data, unresolved_threads=[]
        )
        assert status.state == "completed"
        assert status.is_active is False
        assert "resolved" in status.message

    def testdetect_copilot_status_retains_changes_requested_when_unresolved_threads_exist(
        self, github_api: GitHubApiFake
    ) -> None:
        reviews_data = [
            {
                "user": {"login": "copilot-pull-request-reviewer[bot]"},
                "state": "COMMENTED",
                "body": "### 🟡 Changes recommended\n\nUnresolved concerns remain.",
                "submitted_at": "2026-09-12T14:00:00Z",
            }
        ]
        unresolved = [
            ReviewThread(
                id="PRRT_123",
                is_resolved=False,
                path="src/main.py",
                line=10,
                comments=[ReviewComment(id="PRRC_1", body="Fix this", author="copilot")],
            )
        ]
        from devops_cli.github.pr_monitor import detect_copilot_status

        github_api.route("GET", _TIMELINE_168, github_json([]))
        status = detect_copilot_status(
            "dan-petty", "devops-cli", 168, reviews_data, unresolved_threads=unresolved
        )
        assert status.state == "changes_requested"
        assert status.is_active is False
        assert "recommended changes" in status.message

    def testdetect_copilot_status_unread_when_timeline_read_fails(
        self, github_api: GitHubApiFake
    ) -> None:
        reviews_data = [
            {
                "user": {"login": "copilot-pull-request-reviewer[bot]"},
                "state": "COMMENTED",
                "body": "### 🟢 No changes recommended\n\nLooks good!",
                "submitted_at": "2026-09-12T14:00:00Z",
            }
        ]
        from devops_cli.github.pr_monitor import detect_copilot_status

        github_api.route(
            "GET", _TIMELINE_168, github_json({"message": "Resource not accessible"}, status=403)
        )
        status = detect_copilot_status("dan-petty", "devops-cli", 168, reviews_data)
        assert (
            status.state,
            "HTTP 403" in status.unread_reason,
            status.is_active,
            f"could not be read: {status.unread_reason}" in status.message,
        ) == ("unread", True, False, True)

    def testdetect_copilot_status_unread_wins_over_changes_requested(
        self, github_api: GitHubApiFake
    ) -> None:
        reviews_data = [
            {
                "user": {"login": "copilot-pull-request-reviewer[bot]"},
                "state": "COMMENTED",
                "body": "### 🟡 Changes recommended\n\nFix this.",
                "submitted_at": "2026-09-12T14:00:00Z",
            }
        ]
        from devops_cli.github.pr_monitor import detect_copilot_status

        github_api.route("GET", _TIMELINE_168, github_json({"message": "Server Error"}, status=500))
        status = detect_copilot_status("dan-petty", "devops-cli", 168, reviews_data)
        assert (status.state, "HTTP 500" in status.unread_reason, status.is_active) == (
            "unread",
            True,
            False,
        )

    def testdetect_copilot_status_excludes_no_changes_recommended(
        self, github_api: GitHubApiFake
    ) -> None:
        reviews_data = [
            {
                "user": {"login": "copilot-pull-request-reviewer[bot]"},
                "state": "COMMENTED",
                "body": "### 🟢 No changes recommended\n\nAll automated checks look clean.",
                "submitted_at": "2026-09-12T14:00:00Z",
            }
        ]
        from devops_cli.github.pr_monitor import detect_copilot_status

        github_api.route("GET", _TIMELINE_168, github_json([]))
        status = detect_copilot_status("dan-petty", "devops-cli", 168, reviews_data)
        assert status.state == "completed"
        assert status.is_active is False

    def testdetect_copilot_status_uses_latest_review_state(self, github_api: GitHubApiFake) -> None:
        reviews_data = [
            {
                "user": {"login": "copilot-pull-request-reviewer[bot]"},
                "state": "CHANGES_REQUESTED",
                "submitted_at": "2026-09-12T13:00:00Z",
            },
            {
                "user": {"login": "copilot-pull-request-reviewer[bot]"},
                "state": "APPROVED",
                "submitted_at": "2026-09-12T14:00:00Z",
            },
        ]
        from devops_cli.github.pr_monitor import detect_copilot_status

        github_api.route("GET", _TIMELINE_168, github_json([]))
        status = detect_copilot_status("dan-petty", "devops-cli", 168, reviews_data)
        assert status.state == "completed"
        assert status.is_active is False

    def testdetect_copilot_status_human_review_does_not_clear_copilot(
        self, github_api: GitHubApiFake
    ) -> None:
        reviews_data = [copilot_review(FIRST_REVIEW_ID)]
        timeline = json.dumps(
            [*copilot_pass(FIRST_REVIEW_ID), work_started(), reviewed(5444000001, MAINTAINER)]
        )
        from devops_cli.github.pr_monitor import detect_copilot_status

        github_api.route("GET", _TIMELINE_168, github_json(json.loads(timeline)))
        status = detect_copilot_status("dan-petty", "devops-cli", 168, reviews_data)
        assert (status.is_active, status.state) == (True, "working")

    def testresolve_review_decision_latest_per_reviewer(self) -> None:
        from devops_cli.github.pr_monitor import resolve_review_decision

        raw_reviews = [
            {"user": {"login": "alice"}, "state": "CHANGES_REQUESTED", "commit_id": "sha_head"},
            {"user": {"login": "bob"}, "state": "COMMENTED", "commit_id": "sha_head"},
            {"user": {"login": "alice"}, "state": "APPROVED", "commit_id": "sha_head"},
            {"user": {"login": "carol"}, "state": "APPROVED", "commit_id": "sha_head"},
        ]
        assert resolve_review_decision(raw_reviews, head_sha="sha_head") == "APPROVED"

    def testresolve_review_decision_ignores_copilot_bot_reviews(self) -> None:
        from devops_cli.github.pr_monitor import resolve_review_decision

        raw_reviews = [
            {
                "user": {"login": "copilot-pull-request-reviewer[bot]"},
                "state": "CHANGES_REQUESTED",
                "commit_id": "sha_head",
            },
            {"user": {"login": "alice"}, "state": "APPROVED", "commit_id": "sha_head"},
            {"user": {"login": "bob"}, "state": "APPROVED", "commit_id": "sha_head"},
        ]
        assert resolve_review_decision(raw_reviews, head_sha="sha_head") == "APPROVED"

    def testis_copilot_changes_recommended_heading_only(self) -> None:
        """Verify heading extraction correctly flags changes recommended even if body mentions no changes."""
        from devops_cli.github.pr_monitor import is_copilot_changes_recommended

        body = (
            "### 🟡 Changes recommended\n\n"
            "Summary of changes:\n"
            "- File A: Needs fix\n"
            "- File B: No changes requested\n"
        )
        assert is_copilot_changes_recommended(body) is True

        no_changes_body = "### 🟢 No changes recommended\n\nLooks great to me!\n"
        assert is_copilot_changes_recommended(no_changes_body) is False

    def testresolve_review_decision_stale_commit_id(self) -> None:
        """Verify resolve_review_decision requires 2 clean reviews on head_sha and rejects stale ones (#9793)."""
        from devops_cli.github.pr_monitor import resolve_review_decision

        one_head_one_stale = [
            {"user": {"login": "alice"}, "state": "APPROVED", "commit_id": "commit_sha_2"},
            {"user": {"login": "bob"}, "state": "APPROVED", "commit_id": "commit_sha_1"},
        ]
        assert resolve_review_decision(one_head_one_stale, head_sha="commit_sha_2") == (
            "REVIEW_REQUIRED"
        )

        two_on_head = [
            {"user": {"login": "alice"}, "state": "APPROVED", "commit_id": "commit_sha_2"},
            {"user": {"login": "bob"}, "state": "APPROVED", "commit_id": "commit_sha_2"},
        ]
        assert resolve_review_decision(two_on_head, head_sha="commit_sha_2") == "APPROVED"

    def testresolve_review_decision_same_reviewer_counts_once_and_empty_head_fails_closed(
        self,
    ) -> None:
        """One reviewer approving twice counts once, and an empty head_sha fails closed (#9793)."""
        from devops_cli.github.pr_monitor import resolve_review_decision

        same_reviewer = [
            {"user": {"login": "alice"}, "state": "APPROVED", "commit_id": "sha_head"},
            {"user": {"login": "alice"}, "state": "APPROVED", "commit_id": "sha_head"},
        ]
        assert resolve_review_decision(same_reviewer, head_sha="sha_head") == "REVIEW_REQUIRED"

        two_reviewers = [
            {"user": {"login": "alice"}, "state": "APPROVED", "commit_id": "sha_head"},
            {"user": {"login": "bob"}, "state": "APPROVED", "commit_id": "sha_head"},
        ]
        assert resolve_review_decision(two_reviewers, head_sha="") == "REVIEW_REQUIRED"
        assert resolve_review_decision(two_reviewers, head_sha=None) == "REVIEW_REQUIRED"


# ── Timeline and reviews through the GitHub session (#983) ───────────────────────────────────────

_TIMELINE = "/repos/octo/repo/issues/168/timeline?per_page=100"
_TIMELINE_PAGE_2 = "/repositories/1/issues/168/timeline?per_page=100&page=2"
_REVIEWS = "/repos/octo/repo/pulls/168/reviews?per_page=100"
_REVIEWS_PAGE_2 = "/repositories/1/pulls/168/reviews?per_page=100&page=2"


def test_a_two_page_timeline_gives_both_copilot_events(github_api: GitHubApiFake) -> None:
    """Copilot starting on page 1 and finishing on page 2 reads as finished: every page is read."""
    github_api.route(
        "GET",
        _TIMELINE,
        github_json([work_started(), {"event": "commented"}], headers=next_page(_TIMELINE_PAGE_2)),
    )
    github_api.route("GET", _TIMELINE_PAGE_2, github_json([reviewed(FIRST_REVIEW_ID)]))
    state = query_timeline_copilot_state("octo", "repo", 168, frozenset({FIRST_REVIEW_ID}))
    assert (state, len(github_api.sent)) == (CopilotTimeline(event="reviewed"), 2)


def test_a_timeline_page_that_is_no_list_leaves_the_copilot_state_unread(
    github_api: GitHubApiFake,
) -> None:
    """A malformed second page is a read failure, never a timeline that ends early."""
    github_api.route(
        "GET", _TIMELINE, github_json([work_started()], headers=next_page(_TIMELINE_PAGE_2))
    )
    github_api.route("GET", _TIMELINE_PAGE_2, github_json({"message": "Server Error"}))
    state = query_timeline_copilot_state("octo", "repo", 168, frozenset())
    assert (state.working, state.event, "page 2" in state.error) == (False, "", True)


# A person's review and one by the coding agent, which the timeline also names `Copilot`.
_PERSON_REVIEW_ID = 5444000001
_CODING_AGENT_EVENT_ID = 5444000002
_BOT_REVIEWER = {"login": "github-actions[bot]", "type": "Bot", "id": 41898282}


@pytest.mark.parametrize(
    ("events", "state"),
    [
        pytest.param([], CopilotTimeline(), id="no-events"),
        pytest.param(
            [work_started(), reviewed(_PERSON_REVIEW_ID, _BOT_REVIEWER)],
            CopilotTimeline(working=True, event="copilot_work_started"),
            id="another-reviewer-leaves-copilot-working",
        ),
        pytest.param(
            copilot_pass(FIRST_REVIEW_ID),
            CopilotTimeline(event="reviewed"),
            id="copilot-review-ends-the-work",
        ),
        pytest.param(
            [work_started(), reviewed(_PERSON_REVIEW_ID, MAINTAINER)],
            CopilotTimeline(working=True, event="copilot_work_started"),
            id="a-persons-review-leaves-copilot-working",
        ),
        pytest.param(
            [work_started(), reviewed(_CODING_AGENT_EVENT_ID, TIMELINE_COPILOT)],
            CopilotTimeline(working=True, event="copilot_work_started"),
            id="a-copilot-event-that-is-no-copilot-review-leaves-copilot-working",
        ),
        pytest.param(
            ["not an event", work_started()],
            CopilotTimeline(working=True, event="copilot_work_started"),
            id="non-object-entries-skipped",
        ),
        pytest.param(
            [review_requested()],
            CopilotTimeline(),
            id="a-request-copilot-has-not-started-is-no-pass",
        ),
        pytest.param(
            [*copilot_pass(FIRST_REVIEW_ID), review_requested()],
            CopilotTimeline(event="reviewed"),
            id="a-request-after-a-finished-pass-starts-none",
        ),
    ],
)
def test_the_timeline_events_give_the_copilot_state(
    events: list[object], state: CopilotTimeline
) -> None:
    """Copilot works from its start event until the `reviewed` event of one of its own reviews,
    named by the review's id, since the timeline names the account `Copilot` (#1345). A request
    to it starts no pass."""
    from devops_cli.github.pr_monitor import timeline_copilot_state

    assert timeline_copilot_state(events, frozenset({FIRST_REVIEW_ID})) == state


def test_the_reviews_are_read_from_every_page(github_api: GitHubApiFake) -> None:
    """Both pages of a pull request's reviews are read, in order."""
    github_api.route(
        "GET",
        _REVIEWS,
        github_json(
            [{"user": {"login": "user1"}, "state": "APPROVED"}],
            headers=next_page(_REVIEWS_PAGE_2),
        ),
    )
    github_api.route(
        "GET", _REVIEWS_PAGE_2, github_json([{"user": {"login": "user2"}, "state": "COMMENTED"}])
    )
    reviews = fetch_raw_reviews("octo", "repo", 168)
    assert ([review["user"]["login"] for review in reviews], reviews.error) == (
        ["user1", "user2"],
        "",
    )


def test_a_failed_reviews_read_is_reported_with_no_reviews(github_api: GitHubApiFake) -> None:
    """A reviews read that fails gives no reviews and the reason, not a shorter list."""
    github_api.route("GET", _REVIEWS, github_json({"message": "Bad Gateway"}, status=502))
    reviews = fetch_raw_reviews("octo", "repo", 168)
    assert (list(reviews), "HTTP 502" in reviews.error) == ([], True)


def test_a_review_by_a_user_whose_login_contains_copilot_is_not_copilots(
    github_api: GitHubApiFake,
) -> None:
    """Only Copilot's own logins make a review Copilot's (#1345): a person named copilot-fan who
    recommends changes and approves is a person reviewing, so Copilot is idle and the approval
    counts."""
    from devops_cli.github.pr_monitor import detect_copilot_status, resolve_review_decision

    reviews = [
        {
            "user": {"login": "copilot-fan", "type": "User"},
            "state": "APPROVED",
            "commit_id": "7316135",
            "body": "### Changes recommended\n\nRename this.",
            "submitted_at": "2026-10-18T10:00:00Z",
        },
        {
            "user": {"login": "second-reviewer", "type": "User"},
            "state": "APPROVED",
            "commit_id": "7316135",
            "body": "Looks good.",
            "submitted_at": "2026-10-18T10:05:00Z",
        },
    ]
    github_api.route("GET", _TIMELINE_168, github_json([]))
    status = detect_copilot_status("dan-petty", "devops-cli", 168, reviews)
    assert (status.state, resolve_review_decision(reviews, head_sha="7316135")) == (
        "idle",
        "APPROVED",
    )


@pytest.mark.parametrize(
    ("required_approvals", "named"),
    [
        (0, False),
        (1, True),
        (None, True),
    ],
    ids=["no-approval-required", "one-approval-required", "rules-unread"],
)
def test_the_review_gate_names_the_approval_only_when_the_rules_require_one(
    required_approvals: int | None, named: bool
) -> None:
    """The review gate names the approval of the head commit only when the rules of the base
    branch ask for one approval, or when their read failed (#10974)."""
    from devops_cli.github.pr_monitor import CopilotReviewStatus, _review_blockers

    blockers = _review_blockers(
        168,
        CopilotReviewStatus(state="idle"),
        "REVIEW_REQUIRED",
        True,
        required_approvals,
    )

    assert any(
        b.startswith("PR #168 requires review approval before merging") for b in blockers
    ) == (named)


def test_get_pr_monitoring_status_blocks_with_only_one_clean_review(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`get_pr_monitoring_status` blocks when `fetch_raw_reviews` returns only 1 APPROVED review (#9793)."""
    from devops_cli.github import pr_monitor
    from devops_cli.github.merge_readiness import MergeReadiness

    head = "a" * 40
    _api, gh = github_api_and_gh
    pr_payload = {
        "number": 168,
        "state": "open",
        "draft": False,
        "merged": False,
        "mergeable": True,
        "mergeable_state": "clean",
        "head": {"ref": "feat/x", "sha": head},
        "base": {"ref": "main", "sha": "b" * 40},
    }
    gh.answer(
        lambda call: " ".join(call.argv).endswith("api repos/octo/repo/pulls/168"),
        ProcessAnswer(stdout=json.dumps(pr_payload)),
    )
    monkeypatch.setattr(pr_monitor, "assess_merge_readiness", lambda *a, **kw: MergeReadiness())
    monkeypatch.setattr(
        pr_monitor,
        "fetch_raw_reviews",
        lambda *a, **kw: pr_monitor.RawReviewsList(
            [{"user": {"login": "alice"}, "state": "APPROVED", "commit_id": head}],
            error="",
        ),
    )
    monkeypatch.setattr(
        pr_monitor,
        "detect_copilot_status",
        lambda *a, **kw: pr_monitor.CopilotReviewStatus(state="idle"),
    )

    status = pr_monitor.get_pr_monitoring_status("octo", "repo", 168)

    assert any(
        b.startswith("PR #168 requires review approval before merging") for b in status.blockers
    ), status.blockers


# ── #1283's first two Copilot passes, as GitHub recorded them (#1345) ─────────────────────────────

_REVIEWS_1283 = "/repos/dan-petty/devops-cli/pulls/1283/reviews?per_page=100"
_TIMELINE_1283 = "/repos/dan-petty/devops-cli/issues/1283/timeline?per_page=100"
_HEAD_1283 = "1d2c3b4a5f6e"


def _route_1283(github_api: GitHubApiFake, *, second_body: str, then: list[object]) -> list[object]:
    """Route #1283's reviews and timeline: two finished Copilot passes, the second with
    `second_body`, a person's approval of the head, and the events in `then` after them."""
    reviews = [
        copilot_review(FIRST_REVIEW_ID),
        copilot_review(SECOND_REVIEW_ID, body=second_body, submitted_at="2026-10-07T15:35:57Z"),
        {"id": 5444999999, "user": MAINTAINER, "state": "APPROVED", "commit_id": _HEAD_1283},
    ]
    timeline = [*copilot_pass(FIRST_REVIEW_ID), *copilot_pass(SECOND_REVIEW_ID), *then]
    github_api.route("GET", _REVIEWS_1283, github_json(reviews))
    github_api.route("GET", _TIMELINE_1283, github_json(timeline))
    return reviews


def test_two_finished_copilot_passes_read_as_completed(github_api: GitHubApiFake) -> None:
    """Each `reviewed` event names one of Copilot's reviews, so both passes have ended."""
    from devops_cli.github.pr_monitor import detect_copilot_status

    reviews = _route_1283(github_api, second_body=NO_CHANGES, then=[])
    status = detect_copilot_status("dan-petty", "devops-cli", 1283, reviews, unresolved_threads=[])
    assert (status.is_active, status.state) == (False, "completed")


def test_a_pending_copilot_request_leaves_the_monitor_waiting_on_nothing(
    github_api: GitHubApiFake,
) -> None:
    """A request Copilot has not started is no running pass: the monitor never waits on a
    request Copilot may never take up (#1566, #1581 and #1615 got no Copilot review)."""
    from devops_cli.github.pr_monitor import detect_copilot_status

    github_api.route("GET", _TIMELINE_168, github_json([review_requested()]))
    status = detect_copilot_status("dan-petty", "devops-cli", 168, [])
    assert (status.is_active, status.state) == (False, "idle")


# ── The pull request state of each poll (#2530) ──────────────────────────────────────────────────

_CLOSED_168 = {"number": 168, "state": "closed", "merged": False}


def test_a_closed_pull_request_is_read_before_the_verdict(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
) -> None:
    """A closed pull request can no longer become ready, so the poll reads its state and returns
    before the check, review and timeline reads of the verdict (#2530)."""
    from devops_cli.github.pr_monitor import get_pr_monitoring_status

    api, gh = github_api_and_gh
    gh.answer(
        lambda call: " ".join(call.argv).endswith("api repos/octo/repo/pulls/168"),
        ProcessAnswer(stdout=json.dumps(_CLOSED_168)),
    )
    status = get_pr_monitoring_status("octo", "repo", 168)
    assert (status.state, status.checks, status.blockers, api.requested, len(gh.calls)) == (
        "closed",
        [],
        [],
        [],
        1,
    )
