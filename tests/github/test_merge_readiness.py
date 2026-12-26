"""The merge-readiness verdict of a pull request, read from GitHub (#998, #2442).

`assess_merge_readiness` reads a pull request's checks and changed files through the GitHub
session, which `GitHubApiFake` answers, and its review threads, the base's change directory and
the issues it closes through gh, which `process_fake` answers (`github_api_and_gh`). Everything
between runs for real. The item rules themselves are tested in `tests/test_item_grounding.py`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_GITHUB_COMPARE_FILES_LIMIT,
    CONST_PR_REVIEW_RECORD_MARKER,
)
from devops_cli.github.check_verdict import CheckBucket
from devops_cli.github.client import PullRequestFile
from devops_cli.github.merge_readiness import (
    Advisory,
    AdvisoryLevel,
    Blocker,
    BlockerKind,
    MergeReadiness,
    ReadinessOptions,
    assess_merge_readiness,
    closing_issues_args,
    code_scanning_blockers,
    read_changed_files,
)
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    route_compare_files,
    route_file,
)
from tests.support.fakes.process import ProcessAnswer, ProcessFake

_OWNER, _NAME, _PR = "dan-petty", "devops-cli", 335
_REPO = f"{_OWNER}/{_NAME}"
# `_BASE` is the payload's `base.sha`. GitHub does not move it when a merge commit moves the merge
# base, so the compare answers `_MERGE_BASE`, another commit (#2530).
_HEAD, _BASE, _MERGE_BASE = "a" * 40, "b" * 40, "c" * 40
_COMPARE = f"/repos/{_REPO}/compare/main...{_HEAD}?per_page=1"
_PR_CHECKS = f"gh pr checks {_PR} --json name,state,bucket,workflow,link --repo {_REPO}"
_RULES = f"/repos/{_REPO}/rules/branches/main?per_page=100"
_CHECK_RUNS = f"/repos/{_REPO}/commits/{_HEAD}/check-runs?per_page=100"
_CHANGES_DIR = f"repos/{_REPO}/contents/openspec/changes?ref={_BASE}"
# The `pull_request` event of dan-petty/homelab's `k8s.yml`, cut to one `paths` pattern (#5408).
_THREADS = "GetReviewThreads"
_CLOSING = "closingIssuesReferences"
_ARCHIVE_704 = {
    "filename": "openspec/changes/archive/2026-10-23-704-x/proposal.md",
    "status": "added",
}
_SERVER_ERROR = ProcessAnswer(returncode=1, stderr="gh: Server Error (HTTP 500)")
_NOT_FOUND = ProcessAnswer(
    returncode=1, stdout='{"message": "Not Found"}', stderr="gh: Not Found (HTTP 404)"
)
_TEXT = "Check the readiness of the pull request against the form of its body."
_CLOSES = "Closes #704"
_CHANGE = "Change: `openspec/changes/archive/2026-10-23-704-x/`"
_BODY = f"{_TEXT}\n\n{_CLOSES}\n{_CHANGE}"


def _pr(**overrides: object) -> dict[str, Any]:
    """PR #335's REST payload: open, mergeable and into the default branch, unless overridden."""
    repo = {"full_name": _REPO, "default_branch": "main"}
    payload: dict[str, Any] = {
        "merged": False,
        "state": "open",
        "draft": False,
        "mergeable": True,
        "mergeable_state": "clean",
        "base": {"ref": "main", "sha": _BASE, "repo": repo},
        "head": {"ref": "feat/x", "sha": _HEAD, "repo": repo},
        "body": _BODY,
    }
    payload.update(overrides)
    return payload


def _check(name: str, state: str = "SUCCESS", bucket: str = "pass") -> dict:
    """One entry of the list that `gh pr checks --json name,state,bucket,workflow,link` prints."""
    return {"name": name, "state": state, "bucket": bucket, "workflow": "CI", "link": ""}


def _thread(thread_id: str, *authors: str, resolved: bool = False) -> dict[str, Any]:
    """A review thread node whose comments are by `authors`, in order."""
    comments = [
        {"id": f"{thread_id}-{n}", "body": f"Comment {n}", "author": {"login": author}}
        for n, author in enumerate(authors)
    ]
    return {
        "id": thread_id,
        "isResolved": resolved,
        "path": "src/main.py",
        "line": 10,
        "comments": {"nodes": comments, "pageInfo": {"hasNextPage": False}},
    }


def _issue(number: int = 704, labels: tuple[str, ...] = ("priority/p2-medium",)) -> dict:
    """An open issue of the repository that the PR closes; a roadmap Item by default."""
    return {
        "number": number,
        "state": "OPEN",
        "repository": {"nameWithOwner": _REPO},
        "labels": {"nodes": [{"name": label} for label in labels]},
    }


class _GitHub:
    """GitHub as readiness reads it, scripted per test: by default every check passes, no
    review thread is open, the base keeps change folders, the PR archives #704's change and it
    closes open Item #704."""

    def __init__(self, api: GitHubApiFake, gh: ProcessFake) -> None:
        self.api, self.gh = api, gh
        self.checks(_check("CI"))
        self.rules("CI")
        self.files(_ARCHIVE_704)
        self.threads()
        self.comments()
        self.answer(_CHANGES_DIR, ProcessAnswer())
        self.closing(_issue())

    def answer(self, route: str, answer: ProcessAnswer) -> None:
        """Answer each gh command whose arguments contain `route`."""
        self.gh.answer(lambda call, key=route: key in " ".join(call.argv), answer)

    def checks(self, *listed: dict) -> None:
        """Answer `gh pr checks` with `listed`, or as gh answers a head with no check."""
        answer = (
            ProcessAnswer(stdout=json.dumps(list(listed)))
            if listed
            else ProcessAnswer(returncode=1, stderr="no checks reported on the 'feat/x' branch\n")
        )
        self.answer(_PR_CHECKS, answer)

    def rules(self, *required: str) -> None:
        """Answer the rules of `main`: a pull request rule, and a rule that requires the checks
        `required` when it names any."""
        self._rules: list[dict[str, Any]] = [{"type": "pull_request", "parameters": {}}]
        if required:
            checks = [{"context": name} for name in required]
            self._rules.append(
                {"type": "required_status_checks", "parameters": {"required_status_checks": checks}}
            )
        self.api.route("GET", _RULES, github_json(self._rules))

    def code_scanning(
        self,
        *tools: str,
        results: tuple[tuple[str, str], ...] = (),
        conclusion: str = "success",
    ) -> None:
        """Answer the rules of `main` with a code scanning rule that requires `tools`, and the
        check runs of the head with one run for each (name, app slug) of `results`."""
        entries = [{"tool": tool} for tool in tools]
        rule = {"type": "code_scanning", "parameters": {"code_scanning_tools": entries}}
        self.api.route("GET", _RULES, github_json([*self._rules, rule]))
        runs = [
            {"name": name, "status": "completed", "conclusion": conclusion, "app": {"slug": app}}
            for name, app in results
        ]
        self.api.route(
            "GET", _CHECK_RUNS, github_json({"total_count": len(runs), "check_runs": runs})
        )

    def files(self, *files: object) -> None:
        route_compare_files(self.api, _REPO, "main", _HEAD, *files, merge_base=_MERGE_BASE)

    def comments(self, *items: dict[str, Any]) -> None:
        self.api.route(
            "GET", f"/repos/{_REPO}/issues/{_PR}/comments?per_page=100", github_json(list(items))
        )

    def threads(self, *threads: dict[str, Any]) -> None:
        page = {"nodes": list(threads), "pageInfo": {"hasNextPage": False, "endCursor": None}}
        payload = {"data": {"repository": {"pullRequest": {"reviewThreads": page}}}}
        self.answer(_THREADS, ProcessAnswer(stdout=json.dumps(payload)))

    def closing(self, *issues: dict[str, Any], total: int | None = None) -> None:
        references = {"totalCount": len(issues) if total is None else total, "nodes": list(issues)}
        payload = {"data": {"repository": {"pullRequest": {"closingIssuesReferences": references}}}}
        self.answer(_CLOSING, ProcessAnswer(stdout=json.dumps(payload)))

    def gh_sent(self) -> list[str]:
        """Each gh command run, as one string."""
        return [" ".join(call.argv) for call in self.gh.calls]


@pytest.fixture
def github(github_api_and_gh: tuple[GitHubApiFake, ProcessFake]) -> _GitHub:
    return _GitHub(*github_api_and_gh)


def _assess(
    tmp_path: Path,
    pr: dict[str, Any] | None = None,
    **options: bool,
) -> MergeReadiness:
    """PR #335's verdict, with `options` excused, its review.toml read from `tmp_path`."""
    return assess_merge_readiness(
        _pr() if pr is None else pr,
        _OWNER,
        _NAME,
        _PR,
        options=ReadinessOptions(**options),
        review_root=tmp_path,
    )


def _warning(text: str) -> Advisory:
    return Advisory(AdvisoryLevel.WARNING, text)


def test_a_clean_grounded_pull_request_is_ready(github: _GitHub, tmp_path: Path) -> None:
    """Adding rules must not make every pull request unmergeable."""
    verdict = _assess(tmp_path)
    assert (verdict.is_ready, verdict.blockers, verdict.advisories) == (True, (), ())


def test_the_verdict_judges_no_form_of_a_delivery_body(github: _GitHub, tmp_path: Path) -> None:
    """The check `Semantic PR title` and the item rules gate the merge; no rule judges the text of
    a delivery body (#8045), apart from a `Refs #` line of its final paragraph (#9517)."""
    assert _assess(tmp_path, _pr(body="x")).blockers == ()


def test_the_verdict_blocks_a_refs_footer_of_the_final_paragraph(
    github: _GitHub, tmp_path: Path
) -> None:
    """release-please writes the footer line as a closing reference in the release pull request,
    and GitHub then closes the issue it names (#9517)."""
    verdict = _assess(tmp_path, _pr(body=f"{_BODY}\n\nRefs #8889"))

    assert (
        verdict.is_ready,
        len(verdict.blocking),
        verdict.blocking[0].kind is BlockerKind.GROUNDING,
        "Refs #8889" in verdict.blocking[0].text,
    ) == (False, 1, True, True)


def test_a_merged_pull_request_is_ready_and_nothing_is_read(
    github: _GitHub, tmp_path: Path
) -> None:
    verdict = _assess(tmp_path, _pr(merged=True, state="closed"))
    assert (verdict, github.gh.calls, github.api.sent) == (MergeReadiness(), [], [])


@pytest.mark.parametrize(
    ("overrides", "options", "blockers", "advisories"),
    [
        (
            {"state": "closed"},
            {},
            ["PR #335 is closed without being merged."],
            [],
        ),
        (
            {"mergeable": False, "mergeable_state": "dirty"},
            {},
            ["PR #335 has merge conflicts with base branch 'main'."],
            [],
        ),
        (
            {"mergeable": None, "mergeable_state": "unknown"},
            {},
            [
                "PR #335 mergeability is unresolved or still calculating on GitHub "
                "(mergeable: None, state: 'unknown')."
            ],
            [],
        ),
        (
            {"mergeable_state": "blocked"},
            {},
            [
                "PR #335 merge state is blocked by GitHub branch protection or checks "
                "(state: 'blocked')."
            ],
            [],
        ),
        (
            {"mergeable_state": "blocked"},
            {"allow_blocked_state": True},
            [],
            [
                _warning(
                    "PR #335 merge state is currently 'blocked' by branch protection or pending "
                    "checks."
                )
            ],
        ),
        (
            {"draft": True},
            {},
            ["PR #335 is in draft status; GitHub refuses to merge a draft."],
            [],
        ),
        (
            {"draft": True},
            {"allow_draft": True},
            [],
            [_warning("PR #335 is in draft status and cannot be merged as-is.")],
        ),
    ],
    ids=[
        "closed",
        "conflicts",
        "mergeability-unknown",
        "blocked",
        "blocked-excused",
        "draft",
        "draft-excused",
    ],
)
def test_the_pull_request_state_blocks_unless_excused(
    github: _GitHub,
    tmp_path: Path,
    overrides: dict[str, object],
    options: dict[str, bool],
    blockers: list[str],
    advisories: list[Advisory],
) -> None:
    """GitHub refuses to merge a closed, conflicting or draft PR, and still reports
    `mergeable_state: clean` for a draft: PR #335 was once called ready while it was a draft."""
    verdict = _assess(tmp_path, _pr(**overrides), **options)
    assert (list(verdict.blockers), list(verdict.advisories)) == (blockers, advisories)


def test_a_green_draft_is_a_blocker_without_allow_draft_and_no_blocker_with_it(
    github: _GitHub, tmp_path: Path
) -> None:
    """A draft that passes every check is a blocker, so `devops pr monitor` exits 2 for a green
    draft. `ReadinessOptions(allow_draft=True)` turns the draft into an advisory, so
    `devops pr monitor --allow-draft` exits 0 (#9220)."""
    blocked, allowed = (
        _assess(tmp_path, _pr(draft=True)),
        _assess(tmp_path, _pr(draft=True), allow_draft=True),
    )

    assert (
        [blocker.kind for blocker in blocked.blocking],
        [blocker.kind for blocker in allowed.blocking],
        [advisory.level for advisory in allowed.advisories],
        allowed.is_ready,
    ) == ([BlockerKind.DRAFT], [], [AdvisoryLevel.WARNING], True)


@pytest.mark.parametrize(
    ("runs", "options", "blockers", "advisories", "pending"),
    [
        (
            [_check("CodeQL", "FAILURE", "fail"), _check("CI")],
            {},
            ["PR #335 has 1 failing check(s): CodeQL."],
            [],
            [],
        ),
        (
            [_check("Tests & Coverage", "IN_PROGRESS", "pending")],
            {},
            ["PR #335 has 1 check(s) still running: Tests & Coverage."],
            [],
            ["Tests & Coverage"],
        ),
        (
            [_check("Tests & Coverage", "IN_PROGRESS", "pending")],
            {"allow_pending_checks": True},
            [],
            [_warning("PR #335 has 1 check(s) still running: Tests & Coverage.")],
            ["Tests & Coverage"],
        ),
        (
            [_check("zizmor", "CANCELLED", "cancel"), _check("audit", "TIMED_OUT", "fail")],
            {},
            ["PR #335 has 2 failing check(s): audit, zizmor."],
            [],
            [],
        ),
    ],
    ids=["failing", "running", "running-excused", "cancelled-and-timed-out"],
)
def test_checks_that_failed_or_still_run_block(
    github: _GitHub,
    tmp_path: Path,
    runs: list[dict],
    options: dict[str, bool],
    blockers: list[str],
    advisories: list[Advisory],
    pending: list[str],
) -> None:
    """Branch protection refuses a red pull request, and an unfinished check is not a passing
    one. A CI job checking its own pull request excuses the running ones, since it cannot wait
    for itself."""
    github.checks(*runs)
    verdict = _assess(tmp_path, **options)
    assert (list(verdict.blockers), list(verdict.advisories), list(verdict.pending_checks)) == (
        blockers,
        advisories,
        pending,
    )


@pytest.mark.parametrize(
    ("setup", "overrides", "kinds"),
    [
        (None, {"state": "closed"}, [BlockerKind.CLOSED]),
        (None, {"mergeable": False, "mergeable_state": "dirty"}, [BlockerKind.CONFLICT]),
        (None, {"mergeable": None, "mergeable_state": "unknown"}, [BlockerKind.MERGEABILITY]),
        (None, {"mergeable_state": "blocked"}, [BlockerKind.BRANCH_PROTECTION]),
        (None, {"draft": True}, [BlockerKind.DRAFT]),
        (
            lambda g: g.checks(_check("CodeQL", "FAILURE", "fail")),
            {},
            [BlockerKind.CHECKS_FAILING],
        ),
        (lambda g: g.answer(_PR_CHECKS, _SERVER_ERROR), {}, [BlockerKind.CHECKS_UNREAD]),
        (
            lambda g: g.checks(_check("Tests & Coverage", "IN_PROGRESS", "pending")),
            {},
            [BlockerKind.CHECKS_PENDING],
        ),
        (lambda g: g.threads(_thread("PRRT_1", "copilot")), {}, [BlockerKind.THREADS]),
        (lambda g: g.answer(_THREADS, _SERVER_ERROR), {}, [BlockerKind.THREADS_UNREAD]),
        (lambda g: g.closing(_issue(labels=())), {}, [BlockerKind.GROUNDING]),
        (None, {"mergeable_state": "behind"}, []),
    ],
    ids=[
        "closed",
        "conflict",
        "mergeability",
        "branch-protection",
        "draft",
        "checks-failing",
        "checks-unread",
        "checks-pending",
        "threads",
        "threads-unread",
        "grounding",
        "behind",
    ],
)
def test_each_blocker_keeps_its_kind(
    github: _GitHub,
    tmp_path: Path,
    setup: Any,
    overrides: dict[str, object],
    kinds: list[BlockerKind],
) -> None:
    """A command maps each kind to its own exit code, and prints the same text check-readiness
    prints. GitHub merges a branch behind its base when the ruleset does not require an
    up-to-date branch, so `behind` blocks nothing."""
    if setup is not None:
        setup(github)
    verdict = _assess(tmp_path, _pr(**overrides))
    assert ([blocker.kind for blocker in verdict.blocking], len(verdict.blockers)) == (
        kinds,
        len(kinds),
    )


def test_the_verdict_keeps_the_checks_it_read(github: _GitHub, tmp_path: Path) -> None:
    """The monitor shows its check table from the verdict's own read, with no second read."""
    github.checks(_check("CodeQL", "FAILURE", "fail"), _check("CI"))
    checks = _assess(tmp_path).checks
    assert checks is not None
    assert sorted((item.name, item.bucket) for item in checks.items) == [
        ("CI", CheckBucket.PASS),
        ("CodeQL", CheckBucket.FAIL),
    ]


def test_the_verdict_reads_the_checks_with_gh_pr_checks(github: _GitHub, tmp_path: Path) -> None:
    """gh reads the check runs and the commit statuses of the head and keeps the newest run of
    each check, so the verdict sends one `gh pr checks`, one read of the rules of the base branch
    and no REST read of the check runs (#7508, #10974)."""
    _assess(tmp_path)
    assert (
        [command for command in github.gh_sent() if "checks" in command],
        [request for request in github.api.requested if "rules" in request],
        [request for request in github.api.requested if "check-runs" in request],
    ) == ([_PR_CHECKS], [f"GET https://api.github.com{_RULES}"], [])


def test_a_failed_read_of_the_checks_is_one_unread_blocker(github: _GitHub, tmp_path: Path) -> None:
    github.answer(_PR_CHECKS, _SERVER_ERROR)
    assert _assess(tmp_path).blockers == (
        "PR #335 check verification failed closed: gh pr checks failed: "
        "gh: Server Error (HTTP 500)",
    )


def test_a_head_with_no_check_waits_while_the_base_branch_requires_a_check(
    github: _GitHub, tmp_path: Path
) -> None:
    """GitHub does not merge until each required check reports, so a head with no check waits
    (#7508)."""
    github.checks()
    verdict = _assess(tmp_path)
    assert (verdict.blockers, verdict.no_ci, verdict.advisories) == (
        ("PR #335 has 1 check(s) still running: no checks reported.",),
        False,
        (),
    )


def test_a_head_with_no_check_has_no_ci_when_the_base_branch_requires_none(
    github: _GitHub, tmp_path: Path
) -> None:
    """GitHub merges a pull request with no check when the rules of its base branch require
    none, so the verdict has nothing to wait for and says why (#5144, #5408, #7508)."""
    github.checks()
    github.rules()
    verdict = _assess(tmp_path)
    assert (verdict.kinds, verdict.pending_checks, verdict.no_ci, verdict.advisories) == (
        frozenset(),
        (),
        True,
        (
            Advisory(
                AdvisoryLevel.INFO,
                "The rules of main of dan-petty/devops-cli require no check, and PR #335 "
                "reports none, so there is nothing to wait for.",
            ),
        ),
    )


def test_rules_that_cannot_be_read_keep_the_pending_check(github: _GitHub, tmp_path: Path) -> None:
    """Unread rules are no proof that the base branch requires no check, so the head waits."""
    github.checks()
    github.api.route("GET", _RULES, github_json({"message": "Forbidden"}, status=403))
    verdict = _assess(tmp_path)
    assert (BlockerKind.CHECKS_PENDING in verdict.kinds, verdict.no_ci) == (True, False)


def test_a_required_code_scanning_tool_with_no_result_blocks_the_verdict(
    github: _GitHub, tmp_path: Path
) -> None:
    """GitHub blocks a pull request whose rules require a code scanning result that the head
    holds not one of. All its visible checks pass, so no other blocker names it (#10974)."""
    github.code_scanning("CodeQL", results=(("Analyze (python)", "github-actions"),))

    verdict = _assess(tmp_path)

    assert (
        [blocker for blocker in verdict.blocking if blocker.kind is BlockerKind.CODE_SCANNING],
        "CodeQL" in verdict.blockers[0],
        "Push a new head, with an empty commit or an amended commit, to start the run of CodeQL."
        in verdict.blockers[0],
    ) == (
        [
            Blocker(
                BlockerKind.CODE_SCANNING,
                "PR #335 has no code scanning result from the required tool CodeQL for its head. "
                "Push a new head, with an empty commit or an amended commit, to start the run of "
                "CodeQL.",
            )
        ],
        True,
        True,
    )


def test_a_code_scanning_result_check_of_the_advanced_security_app_satisfies_the_rule(
    github: _GitHub, tmp_path: Path
) -> None:
    """The check run that holds the result of a tool has the name of the tool and the app
    `github-advanced-security` (#10974)."""
    github.code_scanning("CodeQL", results=(("CodeQL", "github-advanced-security"),))

    assert BlockerKind.CODE_SCANNING not in _assess(tmp_path).kinds


def test_a_failed_code_scanning_result_check_is_no_absent_result(
    github: _GitHub, tmp_path: Path
) -> None:
    """The head holds a result of the tool, so the tool is present: the failed check blocks it
    through the check verdict alone (#10974)."""
    github.code_scanning(
        "CodeQL",
        results=(("CodeQL", "github-advanced-security"),),
        conclusion="failure",
    )

    assert BlockerKind.CODE_SCANNING not in _assess(tmp_path).kinds


def test_pending_checks_defer_the_code_scanning_result_check(
    github: _GitHub, tmp_path: Path
) -> None:
    """While a check is still running, GitHub may not have posted the result check run yet, so
    the verdict waits instead of blaming a missing tool (#10974)."""
    github.checks(_check("Analyze (python)", bucket="pending", state="IN_PROGRESS"))
    github.code_scanning("CodeQL", results=(("Analyze (python)", "github-actions"),))

    verdict = _assess(tmp_path)

    assert (
        BlockerKind.CHECKS_PENDING in verdict.kinds,
        BlockerKind.CODE_SCANNING in verdict.kinds,
        [request for request in github.api.requested if "check-runs" in request],
    ) == (True, False, [])


def test_a_head_with_no_code_scanning_rule_reads_no_check_run(
    github: _GitHub, tmp_path: Path
) -> None:
    """A repository whose rules require no code scanning result reads no check run (#10974)."""
    github.rules("CI")

    verdict = _assess(tmp_path)

    assert (
        [request for request in github.api.requested if "check-runs" in request],
        verdict.kinds,
    ) == ([], frozenset())


def test_a_failed_read_of_the_head_check_runs_blocks_the_verdict(
    github: _GitHub, tmp_path: Path
) -> None:
    """A failed read is no proof that a required tool holds a result, and it names no tool."""
    github.code_scanning("CodeQL")
    github.api.route("GET", _CHECK_RUNS, github_json({"message": "Server Error"}, status=500))

    verdict = _assess(tmp_path)
    unread = [
        blocker for blocker in verdict.blocking if blocker.kind is BlockerKind.CODE_SCANNING_UNREAD
    ]

    assert (
        len(unread),
        "code scanning verification failed closed" in unread[0].text,
        "CodeQL" in unread[0].text,
        BlockerKind.CODE_SCANNING in verdict.kinds,
    ) == (1, True, False, False)


def test_rules_that_cannot_be_read_name_no_code_scanning_tool(
    github: _GitHub, tmp_path: Path
) -> None:
    """A read of the rules that fails names no tool, so the code scanning judge blocks nothing."""
    github.api.route("GET", _RULES, github_json({"message": "Forbidden"}, status=403))

    verdict = _assess(tmp_path)

    assert verdict.kinds & {BlockerKind.CODE_SCANNING, BlockerKind.CODE_SCANNING_UNREAD} == set()


def test_code_scanning_blockers_answers_the_blockers_of_the_verdict(
    github: _GitHub, tmp_path: Path
) -> None:
    """`devops pr ready` reads the same blocker of a pull request that is already ready, and a
    merged pull request blocks nothing (#10974)."""
    github.code_scanning("CodeQL")

    assert (
        code_scanning_blockers(_pr(), _OWNER, _NAME, _PR),
        code_scanning_blockers(_pr(merged=True), _OWNER, _NAME, _PR),
    ) == (
        (
            Blocker(
                BlockerKind.CODE_SCANNING,
                "PR #335 has no code scanning result from the required tool CodeQL for its head. "
                "Push a new head, with an empty commit or an amended commit, to start the run of "
                "CodeQL.",
            ),
        ),
        (),
    )


def test_a_payload_with_no_head_commit_fails_closed(github: _GitHub, tmp_path: Path) -> None:
    """A pull request payload that names no head commit is no read of the checks, so the verdict
    blocks instead of reporting ready (#4927)."""
    verdict = _assess(tmp_path, _pr(head={"ref": "feat/x"}))

    assert (
        BlockerKind.CHECKS_UNREAD in verdict.kinds,
        verdict.is_ready,
        verdict.checks,
        verdict.blockers[0],
    ) == (
        True,
        False,
        None,
        "PR #335 check verification failed closed: the pull request read gave no head commit.",
    )


def test_unresolved_review_threads_block_and_are_shown(github: _GitHub, tmp_path: Path) -> None:
    github.threads(_thread("T1", "copilot"), _thread("T2", "copilot", resolved=True))
    verdict = _assess(tmp_path)
    assert (verdict.blockers, [thread.id for thread in verdict.threads_to_show]) == (
        ("PR #335 has 1 unresolved review discussion thread(s).",),
        ["T1"],
    )


def test_with_replied_threads_allowed_only_unreplied_threads_block(
    github: _GitHub, tmp_path: Path
) -> None:
    """A reply by someone other than the opener awaits the reviewer; a follow-up by the opener
    alone, as a review probe posts, is still unreplied."""
    github.threads(
        _thread("T1", "copilot", "developer"),
        _thread("T2", "copilot"),
        _thread("T3", "copilot", "copilot"),
    )
    verdict = _assess(tmp_path, allow_replied_threads=True)
    assert (
        verdict.blockers,
        verdict.advisories,
        [thread.id for thread in verdict.threads_to_show],
    ) == (
        ("PR #335 has 2 unreplied review discussion thread(s).",),
        (
            Advisory(
                AdvisoryLevel.INFO,
                "PR #335 has 1 review discussion thread(s) with replies awaiting reviewer "
                "resolution.",
            ),
        ),
        ["T2", "T3"],
    )


def test_replied_threads_alone_do_not_block_when_allowed(github: _GitHub, tmp_path: Path) -> None:
    github.threads(_thread("T1", "copilot", "developer"))
    verdict = _assess(tmp_path, allow_replied_threads=True)
    assert (verdict.is_ready, verdict.threads_to_show) == (True, ())


def test_review_threads_that_cannot_be_read_block_naming_the_error(
    github: _GitHub, tmp_path: Path
) -> None:
    """A failed thread read is no proof that no thread is open (#797)."""
    github.answer(_THREADS, ProcessAnswer(returncode=1, stderr="GraphQL 502 Bad Gateway"))
    assert _assess(tmp_path).blockers == (
        "Could not retrieve review threads for PR #335: GitHub GraphQL query failed: "
        "GraphQL 502 Bad Gateway",
    )


def test_readiness_reads_the_files_the_base_and_the_closing_issues_once_each(
    github: _GitHub, tmp_path: Path
) -> None:
    """The files are one compare of the base branch and the head commit, then gh reads the base's
    change directory and the issues the PR closes, with their labels, in one GraphQL request. No
    project board and no pulls files request is read (#2530)."""
    verdict = _assess(tmp_path)
    sent = github.gh_sent()
    assert (
        [request for request in github.api.requested if "/compare/" in request],
        [request for request in github.api.requested if request.endswith(f"pulls/{_PR}/files")],
        [command for command in sent if "contents/openspec" in command],
        [command for command in sent if _CLOSING in command],
        any("projectItems" in command for command in sent),
        verdict.grounding is not None and bool(verdict.grounding.own_issues),
    ) == (
        [f"GET https://api.github.com{_COMPARE}"],
        [],
        [f"gh api --silent {_CHANGES_DIR}"],
        [" ".join(closing_issues_args(_OWNER, _NAME, _PR))],
        False,
        True,
    )


def test_a_pr_into_another_branch_reads_no_closing_issues(github: _GitHub, tmp_path: Path) -> None:
    """GitHub closes an issue only when its PR merges into the default branch."""
    base = {
        "ref": "feat/stacked",
        "sha": _BASE,
        "repo": {"full_name": _REPO, "default_branch": "main"},
    }
    route_compare_files(
        github.api, _REPO, "feat/stacked", _HEAD, _ARCHIVE_704, merge_base=_MERGE_BASE
    )
    verdict = _assess(tmp_path, _pr(base=base))
    assert (verdict.blockers, any(_CLOSING in command for command in github.gh_sent())) == (
        (
            "PR #335 is not grounded: it targets feat/stacked, not the default branch main. "
            "Change its base with devops pr edit 335 --base main.",
        ),
        False,
    )


def test_a_base_without_change_folders_holds_no_item_rule(github: _GitHub, tmp_path: Path) -> None:
    """A 404 for `openspec/changes` means the repository keeps none, so nothing is required, and
    a file list that can't be read there is a warning, not a blocker."""
    github.answer(_CHANGES_DIR, _NOT_FOUND)
    github.api.route("GET", _COMPARE, github_json({"message": "Server Error"}, status=500))
    verdict = _assess(tmp_path)
    assert (
        verdict.blockers,
        verdict.grounding,
        [
            advisory.text.startswith("Could not read the files PR #335 changes")
            for advisory in verdict.advisories
        ],
    ) == ((), None, [True])


def test_a_change_directory_lookup_that_fails_blocks_naming_it(
    github: _GitHub, tmp_path: Path
) -> None:
    """Only a 404 rules the item rules out; any other failure is a blocker that names it."""
    github.answer(_CHANGES_DIR, _SERVER_ERROR)
    assert _assess(tmp_path).blockers == (
        "PR #335 is not grounded: openspec/changes/ could not be read at its base "
        "(gh: Server Error (HTTP 500)).",
    )


@pytest.mark.parametrize(
    ("answer", "cause"),
    [
        (_SERVER_ERROR, "(gh: Server Error (HTTP 500))"),
        (
            ProcessAnswer(stdout=json.dumps({"errors": [{"message": "Something went wrong"}]})),
            "(Something went wrong)",
        ),
        (ProcessAnswer(stdout=json.dumps({"data": {"repository": None}})), "(malformed reply:"),
        (ProcessAnswer(stdout="not json"), "(malformed reply:"),
    ],
    ids=["gh-failure", "graphql-error", "no-pull-request", "not-json"],
)
def test_closing_issues_that_cannot_be_read_are_one_blocker(
    github: _GitHub, tmp_path: Path, answer: ProcessAnswer, cause: str
) -> None:
    github.answer(_CLOSING, answer)
    blockers = _assess(tmp_path).blockers
    assert [
        blocker.startswith("PR #335 is not grounded: the issues it closes could not be read ")
        and cause in blocker
        for blocker in blockers
    ] == [True], blockers


@pytest.mark.parametrize(
    "entry",
    [
        pytest.param("not an object", id="non-object"),
        pytest.param({"filename": "a.py"}, id="no-status"),
    ],
)
def test_a_malformed_files_entry_fails_read(github: _GitHub, tmp_path: Path, entry: object) -> None:
    github.files(entry)
    blockers = _assess(tmp_path).blockers
    assert ["compare/main" in b and "1 invalid field(s)" in b for b in blockers] == [True], blockers


def test_the_changed_files_are_read_from_the_compare_of_the_base_branch_and_head(
    github: _GitHub, tmp_path: Path
) -> None:
    """A merge commit moves the merge base, and the pulls files list keeps the base of the last
    push, so the files are the compare of the base branch and the head commit (#2530)."""
    github.files(_ARCHIVE_704)
    verdict = _assess(tmp_path)
    assert (
        verdict.is_ready,
        verdict.blockers,
        [request for request in github.api.requested if "/compare/" in request],
        [request for request in github.api.requested if request.endswith(f"pulls/{_PR}/files")],
    ) == (True, (), [f"GET https://api.github.com{_COMPARE}"], [])


def test_the_stale_base_sha_of_the_payload_is_not_compared(github: _GitHub, tmp_path: Path) -> None:
    """GitHub does not move `base.sha` when a merge commit moves the merge base. PR #2509 kept
    base.sha 0137f231: its compare gave 184 files with the archived changes of other issues,
    and the compare from `main` gave merge base 5c4d24ee and 11 files. So no session read names
    the stale sha, and the archives of other issues give no blocker (#2530)."""
    stale = [
        {"filename": "openspec/changes/archive/2026-10-01-1024-x/proposal.md", "status": "added"},
        {"filename": "openspec/changes/archive/2026-10-02-1652-y/proposal.md", "status": "added"},
        _ARCHIVE_704,
    ]
    route_compare_files(github.api, _REPO, _BASE, _HEAD, *stale, merge_base=_BASE)
    verdict = _assess(tmp_path)
    assert (
        verdict.is_ready,
        verdict.blockers,
        [request for request in github.api.requested if _BASE in request],
    ) == (True, (), [])


def test_a_fork_head_is_compared_by_its_commit_sha(github: _GitHub, tmp_path: Path) -> None:
    """GitHub keeps the head commit of a fork's pull request in the base repository, so the
    compare names the head commit that the checks were read for, and not a branch that can move
    (#2530)."""
    fork = _pr(head={"ref": "feat/x", "sha": _HEAD, "repo": {"full_name": "octocat/devops-cli"}})
    verdict = _assess(tmp_path, fork)
    compared = [request for request in github.api.requested if "/compare/" in request]
    assert (verdict.is_ready, compared) == (True, [f"GET https://api.github.com{_COMPARE}"])


_AT_THE_LIMIT = [
    {"filename": f"src/m{n}.py", "status": "modified"}
    for n in range(CONST_GITHUB_COMPARE_FILES_LIMIT)
]


def test_a_compare_answer_at_the_file_limit_is_one_blocker_naming_the_limit(
    github: _GitHub, tmp_path: Path
) -> None:
    """GitHub lists at most 300 files of one comparison, so a change folder beyond that list is no
    proof that the PR is not grounded. The rules that read the list give no blocker, and one
    blocker names the limit and a command that lists every file (#2530)."""
    github.files(*_AT_THE_LIMIT)
    verdict = _assess(tmp_path)
    assert (
        len(verdict.blockers),
        [blocker.kind for blocker in verdict.blocking],
        ["300 files" in blocker for blocker in verdict.blockers],
        ["git diff --stat origin/main...HEAD" in blocker for blocker in verdict.blockers],
    ) == (1, [BlockerKind.GROUNDING], [True], [True])


def test_a_compare_answer_at_the_file_limit_keeps_the_rules_that_read_no_file(
    github: _GitHub, tmp_path: Path
) -> None:
    """A truncated file list stops only the rules that read it: the issues the PR closes are still
    judged (#2530, #8310)."""
    github.files(*_AT_THE_LIMIT)
    github.closing(_issue(), _issue(705, labels=("type/feature",)))
    verdict = _assess(tmp_path)
    assert (
        [blocker.kind for blocker in verdict.blocking],
        sum("300 files" in blocker for blocker in verdict.blockers),
        sum("#705 is not a roadmap item" in blocker for blocker in verdict.blockers),
    ) == ([BlockerKind.GROUNDING] * 2, 1, 1), verdict.blockers


def test_a_compare_answer_at_the_file_limit_names_no_suppression(
    github: _GitHub, tmp_path: Path
) -> None:
    """The perimeter advisory reads the file list, so it does not judge a list that can be
    incomplete, and where no item rule applies, a warning names the limit instead (#2530)."""
    (tmp_path / ".devops").mkdir()
    (tmp_path / ".devops" / "review.toml").write_text(_REVIEW_TOML, encoding="utf-8")
    github.answer(_CHANGES_DIR, _NOT_FOUND)
    github.files({"filename": "src/a.py", "status": "modified"}, *_AT_THE_LIMIT[1:])
    verdict = _assess(tmp_path)
    text = " ".join(advisory.text for advisory in verdict.advisories)
    assert (verdict.blockers, len(verdict.advisories), "300 files" in text, "B602" in text) == (
        (),
        1,
        True,
        False,
    ), verdict.advisories


def test_a_plan_whose_compare_answer_is_at_the_file_limit_keeps_its_body_rules(
    github: _GitHub, tmp_path: Path
) -> None:
    """A plan's body rules read no file, so a truncated list leaves them, and one blocker names
    the limit in place of the rules of its change folder (#2530)."""
    github.files(*_AT_THE_LIMIT)
    verdict = _assess(tmp_path, _pr(title=_PLAN_TITLE, body="Why and what."))
    assert (
        len(verdict.blockers),
        sum("no single line Plans #3183" in blocker for blocker in verdict.blockers),
        sum("300 files" in blocker for blocker in verdict.blockers),
        sum("3183-<slug>" in blocker for blocker in verdict.blockers),
    ) == (2, 1, 1, 0), verdict.blockers


def test_readiness_completes_compare_at_limit_with_local_three_dot_diff(
    github: _GitHub, tmp_path: Path
) -> None:
    """When GitHub's compare hits the 300-file limit, readiness completes the list via the local
    three-dot diff at the compare's merge base instead of hitting pulls/{n}/files (#7321)."""
    github.files(*_AT_THE_LIMIT)
    diff_entries = [f"M\0src/m{n}.py" for n in range(502)]
    diff_entries.append(f"A\0{_ARCHIVE_704['filename']}")
    stdout = "\0".join(diff_entries) + "\0"
    github.gh.answer(
        lambda call: call.argv[:3] == ("git", "diff", "--name-status"),
        ProcessAnswer(stdout=stdout),
    )

    verdict = _assess(tmp_path)

    git_calls = [call.argv for call in github.gh.calls if call.argv[:2] == ("git", "diff")]
    assert (
        verdict.is_ready,
        verdict.blockers,
        [request for request in github.api.requested if request.endswith(f"pulls/{_PR}/files")],
        git_calls,
    ) == (
        True,
        (),
        [],
        [
            (
                "git",
                "diff",
                "--name-status",
                "-z",
                "--find-renames",
                f"{_MERGE_BASE}...{_HEAD}",
                "--",
            )
        ],
    )


def test_readiness_keeps_truncation_blocker_when_local_three_dot_diff_fails(
    github: _GitHub, tmp_path: Path
) -> None:
    """When the compare hits 300 files and local git diff fails with no output, keep the 300-file
    truncation blocker instead of reporting a missing change folder (#7321)."""
    github.files(*_AT_THE_LIMIT)
    github.gh.answer(
        lambda call: call.argv[:3] == ("git", "diff", "--name-status"),
        ProcessAnswer(returncode=128, stdout="", stderr="fatal: bad object"),
    )

    verdict = _assess(tmp_path)

    assert (
        len(verdict.blockers),
        [blocker.kind for blocker in verdict.blocking],
        ["300 files" in blocker for blocker in verdict.blockers],
        ["adds no openspec/changes/archive/" in blocker for blocker in verdict.blockers],
    ) == (1, [BlockerKind.GROUNDING], [True], [False]), verdict.blockers


def test_local_diff_completion_maps_deleted_to_removed_and_keeps_rename_previous_filename(
    github: _GitHub, tmp_path: Path
) -> None:
    """Local diff completion maps git `D` -> `removed` and retains rename `old_path` (#7321)."""
    github.files(*_AT_THE_LIMIT)
    diff_stdout = (
        "\0".join(
            [
                "D\0openspec/changes/704-x/proposal.md",
                f"A\0{_ARCHIVE_704['filename']}",
                "R100\0src/before.py\0src/after.py",
                *[f"M\0src/m{n}.py" for n in range(300)],
            ]
        )
        + "\0"
    )
    github.gh.answer(
        lambda call: call.argv[:3] == ("git", "diff", "--name-status"),
        ProcessAnswer(stdout=diff_stdout),
    )

    verdict = _assess(tmp_path)

    assert verdict.grounding is not None
    files = verdict.grounding.changed.files
    assert (
        verdict.is_ready,
        verdict.blockers,
        files[0],
        files[1],
        files[2],
    ) == (
        True,
        (),
        PullRequestFile(filename="openspec/changes/704-x/proposal.md", status="removed"),
        PullRequestFile(filename=str(_ARCHIVE_704["filename"]), status="added"),
        PullRequestFile(
            filename="src/after.py", status="renamed", previous_filename="src/before.py"
        ),
    )


def test_one_compare_answer_holds_more_files_than_a_page_of_the_pulls_files(
    github: _GitHub,
) -> None:
    """PR #738 changed 51 files, and a read that stops at GitHub's default page of 30 missed the
    rest. The compare answer lists every file of the diff in one answer (#2530)."""
    files = [{"filename": f"src/m{n}.py", "status": "modified"} for n in range(100)]
    github.files(*files, _ARCHIVE_704)
    read = read_changed_files(_OWNER, _NAME, "main", _HEAD)
    assert (len(read.files), read.files[-1], read.error, read.truncated) == (
        101,
        PullRequestFile(filename=_ARCHIVE_704["filename"], status="added"),
        "",
        False,
    )


def test_a_changed_files_page_that_is_no_list_fails_read(github: _GitHub) -> None:
    """A compare answer whose files are no list is the read's failure, not a shorter file list."""
    github.api.route(
        "GET", _COMPARE, github_json({"merge_base_commit": {"sha": _MERGE_BASE}, "files": "bad"})
    )
    read = read_changed_files(_OWNER, _NAME, "main", _HEAD)
    assert (read.files, "1 invalid field(s)" in read.error) == ([], True)


def test_the_closing_issues_read_asks_for_the_pr_and_both_page_sizes() -> None:
    argv = closing_issues_args(_OWNER, _NAME, _PR)
    assert (argv[:3], argv[-10:], "projectItems" in " ".join(argv)) == (
        ["gh", "api", "graphql"],
        [
            "-f",
            "owner=dan-petty",
            "-f",
            "name=devops-cli",
            "-F",
            "number=335",
            "-F",
            "issues=10",
            "-F",
            "labels=100",
        ],
        False,
    )


_REVIEW_TOML = """\
[[suppressions]]
rule = "B602"
path = "src/a.py"
reason = "The argv is a constant list"
expiry = "2099-12-31"

[[suppressions]]
rule = "B603"
path = "src/b.py"
reason = "Expired reason"
expiry = "2020-01-01"
"""


def test_a_pr_touching_a_suppressed_file_names_the_suppression(
    github: _GitHub, tmp_path: Path
) -> None:
    """Of the two suppressions on the changed files, the advisory names the unexpired one's rule,
    path and reason (#1150), and blocks nothing."""
    (tmp_path / ".devops").mkdir()
    (tmp_path / ".devops" / "review.toml").write_text(_REVIEW_TOML, encoding="utf-8")
    github.files(
        _ARCHIVE_704,
        {"filename": "src/a.py", "status": "modified"},
        {"filename": "src/b.py", "status": "modified"},
    )
    verdict = _assess(tmp_path)
    text = " ".join(" ".join(advisory.text for advisory in verdict.advisories).split())
    assert (
        verdict.blockers,
        [advisory.level for advisory in verdict.advisories],
        "1 review.toml suppression" in text,
        "B602" in text and "src/a.py" in text and "The argv is a constant list" in text,
        "B603" in text or "Expired reason" in text,
    ) == ((), [AdvisoryLevel.WARNING], True, True, False)


def test_a_pr_touching_no_suppressed_file_has_no_advisory(github: _GitHub, tmp_path: Path) -> None:
    (tmp_path / ".devops").mkdir()
    (tmp_path / ".devops" / "review.toml").write_text(_REVIEW_TOML, encoding="utf-8")
    github.files(_ARCHIVE_704, {"filename": "docs/notes.md", "status": "modified"})
    assert _assess(tmp_path).advisories == ()


def test_readiness_runs_every_gh_command_through_the_given_runner(
    github: _GitHub, tmp_path: Path
) -> None:
    """A caller that gives its own runner sees every gh command readiness sends."""
    sent: list[list[str]] = []

    def runner(args: list[str], **kwargs: Any) -> Any:
        from devops_cli.github.rate_limiter import run_gh

        sent.append(list(args))
        return run_gh(args, **kwargs)

    assess_merge_readiness(_pr(), _OWNER, _NAME, _PR, runner=runner, review_root=tmp_path)
    assert (len(sent), len(github.gh.calls)) == (4, 4)


_PLAN_TITLE = "docs(spec): plan #3183 add plan-title"
_PLAN_FOLDER = {"filename": "openspec/changes/3183-add-plan-title/proposal.md", "status": "added"}


def test_a_valid_plan_pull_request_is_ready_and_reads_no_closing_issue(
    github: _GitHub, tmp_path: Path
) -> None:
    """A plan closes nothing and archives nothing, so readiness asks it for neither (#3280)."""
    github.files(_PLAN_FOLDER)
    pr = _pr(title=_PLAN_TITLE, body="Plans #3183\n\nWhy and what.")
    verdict = _assess(tmp_path, pr)
    assert (
        verdict.is_ready,
        verdict.blockers,
        [command for command in github.gh_sent() if _CLOSING in command],
    ) == (True, (), [])


def test_a_plan_pull_request_that_closes_its_issue_is_blocked(
    github: _GitHub, tmp_path: Path
) -> None:
    github.files(_PLAN_FOLDER)
    pr = _pr(title=_PLAN_TITLE, body="Plans #3183\n\nCloses #3183")
    verdict = _assess(tmp_path, pr)
    assert len(verdict.blockers) == 1
    assert "closing keyword closes" in verdict.blockers[0]


def test_a_plan_body_with_a_refs_footer_is_blocked(github: _GitHub, tmp_path: Path) -> None:
    """A plan gets the rule of the `Refs #` footer as a delivery does (#9517)."""
    github.files(_PLAN_FOLDER)
    pr = _pr(title=_PLAN_TITLE, body="Plans #3183\n\nWhy and what.\nRefs #123")
    verdict = _assess(tmp_path, pr)
    assert (len(verdict.blockers), "Refs #123" in verdict.blockers[0]) == (1, True)


# ── The steps before the merge of the change (#8585) ────────────────────────────────────────────

_ARCHIVE_TASKS = "openspec/changes/archive/2026-10-23-704-x/tasks.md"
_OTHER_TASKS = "openspec/changes/705-other/tasks.md"
_PRE_MERGE_HEADING = "## Agent step before the merge"


def _tasks(*items: str, heading: str = _PRE_MERGE_HEADING) -> str:
    """A `tasks.md` whose one section is `heading` and holds `items`."""
    return f"# Tasks\n\n{heading}\n\n" + "\n".join(items) + "\n"


def _step(
    github: _GitHub, *items: str, path: str = _ARCHIVE_TASKS, heading: str = _PRE_MERGE_HEADING
) -> None:
    """Answer the read of the `tasks.md` of a change folder of the pull request."""
    route_file(github.api, _REPO, path, _HEAD, _tasks(*items, heading=heading))


def _kinds(verdict: MergeReadiness, kind: BlockerKind) -> list[str]:
    """The text of each blocker of `kind`."""
    return [blocker.text for blocker in verdict.blocking if blocker.kind is kind]


def test_an_unticked_task_before_the_merge_blocks_and_names_the_step(
    github: _GitHub, tmp_path: Path
) -> None:
    """A plan whose live step before the merge has not run holds the merge, and the blocker
    names the step (#8585)."""
    _step(github, "- [x] 1.1 Read the cluster", "- [ ] Run the live move")

    verdict = _assess(tmp_path)

    assert (verdict.is_ready, len(_kinds(verdict, BlockerKind.PRE_MERGE))) == (False, 1)
    assert "Run the live move" in _kinds(verdict, BlockerKind.PRE_MERGE)[0]


def test_a_pending_item_before_the_merge_blocks_and_names_it(
    github: _GitHub, tmp_path: Path
) -> None:
    """A plain bullet that starts `Pending a person:` is a step that has not run, so no checkbox
    of the section hides it (#8585)."""
    _step(github, "- [x] 1.1 Read the cluster", "- Pending a person: move the volume")

    texts = _kinds(_assess(tmp_path), BlockerKind.PRE_MERGE)

    assert (len(texts), "Pending a person: move the volume" in texts[0]) == (1, True)


def test_a_complete_section_before_the_merge_blocks_nothing(
    github: _GitHub, tmp_path: Path
) -> None:
    """Every task of the section is ticked and the section holds no pending item."""
    _step(github, "- [x] 1.1 Run the live move")

    assert _kinds(_assess(tmp_path), BlockerKind.PRE_MERGE) == []


def test_a_change_with_no_such_heading_blocks_nothing(github: _GitHub, tmp_path: Path) -> None:
    """An unticked task of another section is no step before the merge."""
    _step(github, "- [ ] 1.1 Write the code", heading="## 1. The code")

    assert _kinds(_assess(tmp_path), BlockerKind.PRE_MERGE) == []


def test_a_plan_pull_request_gets_no_step_before_the_merge_blocker(
    github: _GitHub, tmp_path: Path
) -> None:
    """A plan delivers nothing, so its own unticked tasks hold no merge (#3280)."""
    plan_tasks = "openspec/changes/3183-add-plan-title/tasks.md"
    github.files(_PLAN_FOLDER, {"filename": plan_tasks, "status": "added"})
    route_file(github.api, _REPO, plan_tasks, _HEAD, _tasks("- [ ] 1.1 Run the live move"))

    verdict = _assess(tmp_path, _pr(title=_PLAN_TITLE, body="Plans #3183\n\nWhy and what."))

    assert _kinds(verdict, BlockerKind.PRE_MERGE) == []


def test_the_archived_change_folder_of_the_pull_request_is_read(
    github: _GitHub, tmp_path: Path
) -> None:
    """The pull request that archives its change folder moves the `tasks.md` there, so the
    verdict reads the archived path and names the step it holds (#8585)."""
    github.files(
        {"filename": "openspec/changes/704-x/tasks.md", "status": "removed"},
        {"filename": _ARCHIVE_TASKS, "status": "added"},
    )
    _step(github, "- [ ] Run the live move")

    texts = _kinds(_assess(tmp_path), BlockerKind.PRE_MERGE)

    assert (len(texts), "Run the live move" in texts[0]) == (1, True)


def test_two_change_folders_give_one_blocker_for_each_folder_with_a_step(
    github: _GitHub, tmp_path: Path
) -> None:
    """The blocker names the folder that holds the step, so the other folder's step is no part
    of it."""
    github.files(_ARCHIVE_704, {"filename": _OTHER_TASKS, "status": "added"})
    _step(github, "- [ ] Run the live move")
    route_file(github.api, _REPO, _OTHER_TASKS, _HEAD, _tasks("- [x] Run the other move"))

    texts = _kinds(_assess(tmp_path), BlockerKind.PRE_MERGE)

    assert (len(texts), "Run the live move" in texts[0], "other move" in texts[0]) == (
        1,
        True,
        False,
    )


def test_a_tasks_md_that_cannot_be_read_blocks_naming_the_path_and_the_error(
    github: _GitHub, tmp_path: Path
) -> None:
    """A read that fails cannot prove the steps before the merge done (#8585)."""
    github.api.route(
        "GET",
        f"/repos/{_REPO}/contents/{_ARCHIVE_TASKS}?ref={_HEAD}",
        github_json({"message": "Server Error"}, status=500),
    )

    texts = _kinds(_assess(tmp_path), BlockerKind.PRE_MERGE)

    assert (len(texts), _ARCHIVE_TASKS in texts[0], "500" in texts[0]) == (1, True, True)


def test_a_merged_pull_request_gets_no_step_before_the_merge_blocker(
    github: _GitHub, tmp_path: Path
) -> None:
    """A merged pull request is ready and nothing is read of it."""
    _step(github, "- [ ] Run the live move")

    verdict = _assess(tmp_path, _pr(merged=True, state="closed"))

    assert (verdict.is_ready, verdict.blockers) == (True, ())


def _review_record(
    *,
    head: str = _HEAD,
    verdict: object,
    updated_at: object,
    created_at: object = None,
    author: str = "reviewer-a",
) -> Any:
    from devops_cli.ai.personas import Persona
    from devops_cli.github.review_records import ReviewRecord

    return ReviewRecord(
        head=head,
        verdict=verdict,
        lens=Persona.QA,
        author=author,
        created_at=created_at or updated_at,
        updated_at=updated_at,
    )


def _records_summary(*records: Any, stale: tuple[Any, ...] = ()) -> Any:
    from devops_cli.github.review_records import ReviewRecordsSummary

    return ReviewRecordsSummary(
        pull_request=_PR,
        repo=_REPO,
        head=_HEAD,
        records=tuple(records),
        stale_records=stale,
    )


def test_open_defect_verdict_on_head_blocks_merge(github: _GitHub, tmp_path: Path) -> None:
    """A defect record with the latest last-write time on head blocks merge with kind `defect` (#9907)."""
    from datetime import UTC, datetime

    from devops_cli.github.review_records import ReviewVerdict

    t1 = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    summary = _records_summary(_review_record(verdict=ReviewVerdict.DEFECTS, updated_at=t1))

    verdict = assess_merge_readiness(
        _pr(),
        _OWNER,
        _NAME,
        _PR,
        review_root=tmp_path,
        review_records_reader=lambda _r, _n: summary,
    )

    assert verdict.is_ready is False
    assert verdict.defect_state == "open"
    defect_texts = _kinds(verdict, BlockerKind.DEFECT)
    assert len(defect_texts) == 1
    assert _HEAD in defect_texts[0]


def test_later_clean_record_on_same_head_clears_defect(github: _GitHub, tmp_path: Path) -> None:
    """A later clean record on the same head clears the defect verdict (#9907)."""
    from datetime import UTC, datetime

    from devops_cli.github.review_records import ReviewVerdict

    t1 = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    t2 = datetime(2026, 12, 14, 11, 0, tzinfo=UTC)
    summary = _records_summary(
        _review_record(verdict=ReviewVerdict.DEFECTS, updated_at=t1, author="reviewer-a"),
        _review_record(verdict=ReviewVerdict.CLEAN, updated_at=t2, author="reviewer-b"),
    )

    verdict = assess_merge_readiness(
        _pr(),
        _OWNER,
        _NAME,
        _PR,
        review_root=tmp_path,
        review_records_reader=lambda _r, _n: summary,
    )

    assert verdict.is_ready is True
    assert verdict.defect_state == "clear"
    assert _kinds(verdict, BlockerKind.DEFECT) == []


@pytest.mark.parametrize(
    ("newest", "older", "state"),
    [("defects", "clean", "open"), ("clean", "defects", "clear")],
)
def test_the_newest_record_of_a_shared_comment_decides(
    github: _GitHub, tmp_path: Path, newest: str, older: str, state: str
) -> None:
    """Two lenses share one comment, and only the newest record takes the time of the comment. That
    record gives the defect state (#11191)."""
    from datetime import UTC, datetime

    from devops_cli.ai.personas import Persona
    from devops_cli.github.review_records import (
        ReviewRecord,
        ReviewVerdict,
        format_review_record_body,
    )

    records = [
        ReviewRecord(head=_HEAD, verdict=ReviewVerdict(newest), lens=Persona.AUDITOR),
        ReviewRecord(
            head=_HEAD,
            verdict=ReviewVerdict(older),
            lens=Persona.QA,
            updated_at=datetime(2026, 12, 23, 12, 0, tzinfo=UTC),
        ),
    ]
    github.comments(
        {
            "id": 1,
            "user": {"login": "reviewer-a"},
            "author_association": "MEMBER",
            "body": f"{CONST_PR_REVIEW_RECORD_MARKER}\n{format_review_record_body(_HEAD, records)}",
            "created_at": "2026-12-23T12:00:00Z",
            "updated_at": "2026-12-23T12:01:00Z",
        }
    )

    assert _assess(tmp_path).defect_state == state


def test_clean_record_on_older_head_does_not_clear_defect(github: _GitHub, tmp_path: Path) -> None:
    """A clean record on an older head never clears a defect on the current head (#9907)."""
    from datetime import UTC, datetime

    from devops_cli.github.review_records import ReviewVerdict

    older_head = "9" * 40
    t1 = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    t2 = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    summary = _records_summary(
        _review_record(head=_HEAD, verdict=ReviewVerdict.DEFECTS, updated_at=t1),
        _review_record(head=older_head, verdict=ReviewVerdict.CLEAN, updated_at=t2),
        stale=(_review_record(head=older_head, verdict=ReviewVerdict.CLEAN, updated_at=t2),),
    )

    verdict = assess_merge_readiness(
        _pr(),
        _OWNER,
        _NAME,
        _PR,
        review_root=tmp_path,
        review_records_reader=lambda _r, _n: summary,
    )

    assert verdict.is_ready is False
    assert verdict.defect_state == "open"
    assert len(_kinds(verdict, BlockerKind.DEFECT)) == 1


def test_equal_last_write_time_between_defect_and_clean_fails_closed(
    github: _GitHub, tmp_path: Path
) -> None:
    """Equal last-write times between a defect and a clean record fail closed (#9907)."""
    from datetime import UTC, datetime

    from devops_cli.github.review_records import ReviewVerdict

    t1 = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    summary = _records_summary(
        _review_record(verdict=ReviewVerdict.CLEAN, updated_at=t1, author="reviewer-b"),
        _review_record(verdict=ReviewVerdict.DEFECTS, updated_at=t1, author="reviewer-a"),
    )

    verdict = assess_merge_readiness(
        _pr(),
        _OWNER,
        _NAME,
        _PR,
        review_root=tmp_path,
        review_records_reader=lambda _r, _n: summary,
    )

    assert verdict.is_ready is False
    assert verdict.defect_state == "open"
    assert len(_kinds(verdict, BlockerKind.DEFECT)) == 1


def test_edited_defect_record_wins_over_newer_created_clean_record(
    github: _GitHub, tmp_path: Path
) -> None:
    """Editing an older defect record updates its `updated_at` so it supersedes an intervening clean record (#9907)."""
    from datetime import UTC, datetime

    from devops_cli.github.review_records import ReviewVerdict

    t1 = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    t2 = datetime(2026, 12, 14, 11, 0, tzinfo=UTC)
    t3 = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    summary = _records_summary(
        _review_record(
            verdict=ReviewVerdict.DEFECTS, created_at=t1, updated_at=t3, author="reviewer-a"
        ),
        _review_record(
            verdict=ReviewVerdict.CLEAN, created_at=t2, updated_at=t2, author="reviewer-b"
        ),
    )

    verdict = assess_merge_readiness(
        _pr(),
        _OWNER,
        _NAME,
        _PR,
        review_root=tmp_path,
        review_records_reader=lambda _r, _n: summary,
    )

    assert verdict.is_ready is False
    assert verdict.defect_state == "open"
    assert len(_kinds(verdict, BlockerKind.DEFECT)) == 1


def test_unread_review_records_fails_closed_with_defect_unread(
    github: _GitHub, tmp_path: Path
) -> None:
    """A read error from the review records reader adds `defect_unread` and leaves `defect_state` None (#9907)."""
    from devops_cli.exceptions.git import GitHubOperationError

    def _boom(_repo: str, _num: int) -> Any:
        raise GitHubOperationError("comments API 503")

    verdict = assess_merge_readiness(
        _pr(),
        _OWNER,
        _NAME,
        _PR,
        review_root=tmp_path,
        review_records_reader=_boom,
    )

    assert verdict.is_ready is False
    assert verdict.defect_state is None
    unread = _kinds(verdict, BlockerKind.DEFECT_UNREAD)
    assert len(unread) == 1
    assert "comments API 503" in unread[0]


def test_verdict_keeps_the_review_records_summary_of_its_one_read(
    github: _GitHub, tmp_path: Path
) -> None:
    """The verdict holds the summary that the reader returned and reads the records once (#9906)."""
    from datetime import UTC, datetime

    from devops_cli.github.review_records import ReviewVerdict

    summary = _records_summary(
        _review_record(
            verdict=ReviewVerdict.CLEAN, updated_at=datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
        )
    )
    reads: list[tuple[str, int]] = []

    def _reader(repo: str, number: int) -> Any:
        reads.append((repo, number))
        return summary

    verdict = assess_merge_readiness(
        _pr(),
        _OWNER,
        _NAME,
        _PR,
        review_root=tmp_path,
        review_records_reader=_reader,
    )

    assert verdict.review_records is summary
    assert reads == [(_REPO, _PR)]


def test_verdict_holds_no_review_records_after_a_read_error(
    github: _GitHub, tmp_path: Path
) -> None:
    """A failed read of the review records leaves the field of the verdict empty (#9906)."""
    from devops_cli.exceptions.git import GitHubOperationError

    def _boom(_repo: str, _num: int) -> Any:
        raise GitHubOperationError("comments API 503")

    verdict = assess_merge_readiness(
        _pr(),
        _OWNER,
        _NAME,
        _PR,
        review_root=tmp_path,
        review_records_reader=_boom,
    )

    assert verdict.review_records is None
    assert len(_kinds(verdict, BlockerKind.DEFECT_UNREAD)) == 1


def test_verdict_holds_no_review_records_when_the_payload_names_no_head(
    github: _GitHub, tmp_path: Path
) -> None:
    """With no head commit the review records are not read, and the field stays empty (#9906)."""
    reads: list[tuple[str, int]] = []

    def _reader(repo: str, number: int) -> Any:
        reads.append((repo, number))
        return _records_summary()

    verdict = assess_merge_readiness(
        _pr(head={"ref": "feat/x"}),
        _OWNER,
        _NAME,
        _PR,
        review_root=tmp_path,
        review_records_reader=_reader,
    )

    assert verdict.review_records is None
    assert reads == []
