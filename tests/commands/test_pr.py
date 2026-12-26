"""`devops pr check-readiness`, `pr ready` and `pr monitor` read one merge-readiness verdict
(#2442, #2443).

`check-readiness` reads the pull request, resolves replied threads when asked, and prints the
verdict's advisories, the review threads that block it, and its blockers or the success line.
`pr ready` blocks on the verdict's checks and warns of the rest. `pr monitor` waits until the
checks settle, adds its review gate, and names every blocker.
GitHub is faked at both edges it is read through (`github_api_and_gh`); the verdict's rules are
tested in `tests/test_merge_readiness.py` and `tests/test_item_grounding.py`.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stores.store import ImplementRecordKey, ItemField
from tests.support.copilot_review_payloads import (
    CHANGES_RECOMMENDED,
    FIRST_REVIEW_ID,
    MAINTAINER,
    NO_CHANGES,
    SECOND_REVIEW_ID,
    copilot_pass,
    copilot_review,
    work_started,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake, github_json, route_compare_files, route_file
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.fakes.roadmap_store import (
    InMemoryRoadmapStore,
    encode_job_record,
    with_record,
)

pytestmark = pytest.mark.usefixtures("roadmap_store")

_REPO = "dan-petty/devops-cli"
# `_BASE` is the payload's `base.sha`, which GitHub does not move with the merge base (#2530).
_HEAD, _BASE, _MERGE_BASE = "a" * 40, "b" * 40, "c" * 40
_ARCHIVE_704 = {
    "filename": "openspec/changes/archive/2026-10-23-704-x/proposal.md",
    "status": "added",
}
_PULL = f"api repos/{_REPO}/pulls/335"
_ISSUE_704 = {
    "number": 704,
    "state": "OPEN",
    "repository": {"nameWithOwner": _REPO},
    "labels": {"nodes": [{"name": "priority/p2-medium"}]},
}
_THREADS = "GetReviewThreads"
_PR_CHECKS = f"gh pr checks 335 --json name,state,bucket,workflow,link --repo {_REPO}"
_RULES = f"/repos/{_REPO}/rules/branches/main?per_page=100"
_CHECK_RUNS = f"/repos/{_REPO}/commits/{_HEAD}/check-runs?per_page=100"


def _check(name: str, state: str = "SUCCESS", bucket: str = "pass") -> dict[str, str]:
    """One entry of the list that `gh pr checks --json name,state,bucket,workflow,link` prints."""
    return {"name": name, "state": state, "bucket": bucket, "workflow": "CI", "link": ""}


def _listed(*listed: dict[str, str]) -> ProcessAnswer:
    """The answer of `gh pr checks`: the list, or the error of a head with no check."""
    if listed:
        return ProcessAnswer(stdout=json.dumps(list(listed)))
    return ProcessAnswer(returncode=1, stderr="no checks reported on the 'feat/x' branch\n")


_BODY = (
    "Check the readiness of the pull request against the form of its body.\n\n"
    "Closes #704\nChange: `openspec/changes/archive/2026-10-23-704-x/`"
)


def _pr(**overrides: object) -> dict[str, Any]:
    repo = {"full_name": _REPO, "default_branch": "main"}
    payload: dict[str, Any] = {
        "number": 335,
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


def _threads_page(*threads: dict[str, Any]) -> str:
    page = {
        "nodes": list(threads),
        "pageInfo": {"hasNextPage": False, "endCursor": None},
    }
    return json.dumps({"data": {"repository": {"pullRequest": {"reviewThreads": page}}}})


def _thread(thread_id: str, *authors: str) -> dict[str, Any]:
    comments = [
        {"id": f"{thread_id}-{n}", "body": "Fix this bug", "author": {"login": author}}
        for n, author in enumerate(authors)
    ]
    return {
        "id": thread_id,
        "isResolved": False,
        "path": "src/main.py",
        "line": 10,
        "comments": {"nodes": comments, "pageInfo": {"hasNextPage": False}},
    }


class _GitHub:
    """PR #335 as GitHub answers it: open, clean, every check passed, no open thread, and
    grounded in open Item #704, unless a test says otherwise."""

    def __init__(self, api: GitHubApiFake, gh: ProcessFake) -> None:
        self.api, self.gh = api, gh
        self.pull(_pr())
        self.checks(_check("CI"))
        self.rules("CI")
        self.files(_ARCHIVE_704)
        self.comments()
        self.answer(_THREADS, ProcessAnswer(stdout=_threads_page()))
        self.answer("contents/openspec/changes", ProcessAnswer())
        references = {"totalCount": 1, "nodes": [_ISSUE_704]}
        closing = {"data": {"repository": {"pullRequest": {"closingIssuesReferences": references}}}}
        self.answer("closingIssuesReferences", ProcessAnswer(stdout=json.dumps(closing)))

    def answer(self, route: str, answer: ProcessAnswer) -> None:
        self.gh.answer(lambda call, key=route: key in " ".join(call.argv), answer)

    def pull(self, payload: dict[str, Any]) -> None:
        self.gh.answer(
            lambda call: " ".join(call.argv).endswith(_PULL),
            ProcessAnswer(stdout=json.dumps(payload)),
        )

    def checks(self, *listed: dict[str, str]) -> None:
        """Answer `gh pr checks` with `listed`, or as gh answers a head with no check."""
        self.answer(_PR_CHECKS, _listed(*listed))

    def rules(self, *required: str, approvals: int = 0) -> None:
        """Answer the rules of `main`: a pull request rule that requires `approvals` approvals,
        and a rule that requires the checks `required` when it names any."""
        self._rules: list[dict[str, Any]] = [
            {"type": "pull_request", "parameters": {"required_approving_review_count": approvals}}
        ]
        if required:
            checks = [{"context": name} for name in required]
            self._rules.append(
                {"type": "required_status_checks", "parameters": {"required_status_checks": checks}}
            )
        self.api.route("GET", _RULES, github_json(self._rules))

    def code_scanning(self, *tools: str, results: tuple[str, ...] = ()) -> None:
        """Answer the rules of `main` with a code scanning rule that requires `tools`, and the
        check runs of the head with one result check run for each name of `results`."""
        entries = [{"tool": tool} for tool in tools]
        rule = {"type": "code_scanning", "parameters": {"code_scanning_tools": entries}}
        self.api.route("GET", _RULES, github_json([*self._rules, rule]))
        runs = [
            {
                "name": name,
                "status": "completed",
                "conclusion": "success",
                "app": {"slug": "github-advanced-security"},
            }
            for name in results
        ]
        self.api.route(
            "GET", _CHECK_RUNS, github_json({"total_count": len(runs), "check_runs": runs})
        )

    def files(self, *files: dict[str, str]) -> None:
        route_compare_files(self.api, _REPO, "main", _HEAD, *files, merge_base=_MERGE_BASE)

    def comments(self, *items: dict[str, Any]) -> None:
        self.api.route(
            "GET", f"/repos/{_REPO}/issues/335/comments?per_page=100", github_json(list(items))
        )

    def threads(self, *threads: dict[str, Any]) -> None:
        self.answer(_THREADS, ProcessAnswer(stdout=_threads_page(*threads)))


@pytest.fixture
def github(github_api_and_gh: tuple[GitHubApiFake, ProcessFake]) -> _GitHub:
    return _GitHub(*github_api_and_gh)


def _readiness(cli: Callable[..., Any], *flags: str) -> tuple[int, str]:
    """Run `devops pr check-readiness 335` and return its exit code and its output on one line."""
    result = cli("pr", "check-readiness", "335", "--repo", _REPO, *flags)
    return result.exit_code, " ".join(result.output.split())


def _running(github: _GitHub) -> None:
    github.checks(_check("Tests & Coverage", "IN_PROGRESS", "pending"))


_ARCHIVE_TASKS = "openspec/changes/archive/2026-10-23-704-x/tasks.md"
_PRE_MERGE_TASKS = (
    "# Tasks\n\n"
    "## 1. The code\n\n- [x] 1.1 Write the code\n\n"
    "## 2. Agent step before the merge\n\n- [ ] Run the live move\n"
)


def _pre_merge(github: _GitHub) -> None:
    """Answer the `tasks.md` of the change of PR #335 with an unfinished step before the merge."""
    route_file(github.api, _REPO, _ARCHIVE_TASKS, _HEAD, _PRE_MERGE_TASKS)


@pytest.mark.parametrize(
    ("setup", "flags", "code", "line"),
    [
        (
            lambda g: None,
            (),
            0,
            "PR #335 satisfies merge readiness: 0 conflicts, 0 unresolved threads.",
        ),
        (
            lambda g: g.pull(_pr(merged=True, state="closed")),
            (),
            0,
            "already merged into base branch",
        ),
        (lambda g: g.pull(_pr(state="closed")), (), 1, "closed without being merged"),
        (
            lambda g: g.pull(_pr(mergeable=False, mergeable_state="dirty")),
            (),
            1,
            "PR #335 has merge conflicts with base branch 'main'.",
        ),
        (
            lambda g: g.pull(_pr(mergeable=None, mergeable_state="unknown")),
            (),
            1,
            "PR #335 mergeability is unresolved or still calculating on GitHub",
        ),
        (
            lambda g: g.pull(_pr(mergeable_state="blocked")),
            (),
            1,
            "PR #335 merge state is blocked by GitHub branch protection or checks",
        ),
        (
            lambda g: g.pull(_pr(mergeable_state="blocked")),
            ("--allow-blocked-state",),
            0,
            "PR #335 merge state is currently 'blocked' by branch protection or pending checks.",
        ),
        (
            lambda g: g.pull(_pr(draft=True)),
            (),
            1,
            "PR #335 is in draft status; GitHub refuses to merge a draft.",
        ),
        (
            lambda g: g.pull(_pr(draft=True)),
            ("--allow-draft",),
            0,
            "PR #335 is in draft status and cannot be merged as-is.",
        ),
        (
            lambda g: g.checks(_check("CodeQL", "FAILURE", "fail")),
            (),
            1,
            "PR #335 has 1 failing check(s): CodeQL.",
        ),
        (_running, (), 1, "PR #335 has 1 check(s) still running: Tests & Coverage."),
        (
            _running,
            ("--allow-pending-checks",),
            0,
            "PR #335 has 1 check(s) still running: Tests & Coverage.",
        ),
        (
            lambda g: g.answer(
                _PR_CHECKS, ProcessAnswer(returncode=1, stderr="HTTP 500: Server Error")
            ),
            (),
            1,
            "PR #335 check verification failed closed",
        ),
        (
            lambda g: g.threads(_thread("T1", "copilot")),
            (),
            1,
            "PR Review Discussion Threads",
        ),
        (
            lambda g: g.threads(_thread("T1", "copilot", "developer")),
            ("--allow-replied-threads",),
            0,
            "PR #335 has 1 review discussion thread(s) with replies awaiting reviewer resolution.",
        ),
        (
            lambda g: g.threads(_thread("T1", "copilot", "developer"), _thread("T2", "copilot")),
            ("--allow-replied-threads",),
            1,
            "PR #335 has 1 unreplied review discussion thread(s).",
        ),
        (
            lambda g: g.answer(
                _THREADS, ProcessAnswer(returncode=1, stderr="GraphQL 502 Bad Gateway")
            ),
            (),
            1,
            "Could not retrieve review threads for PR #335",
        ),
        (
            lambda g: g.files({"filename": "src/x.py", "status": "modified"}),
            (),
            1,
            "PR #335 is not grounded: it adds no openspec/changes/archive/<date>-704-<slug>/ for #704.",
        ),
        (
            lambda g: g.files(
                *[{"filename": f"src/m{n}.py", "status": "modified"} for n in range(300)]
            ),
            (),
            1,
            "GitHub lists at most 300 files of one comparison",
        ),
        (_pre_merge, (), 1, "Run the live move"),
        (
            lambda g: g.pull(_pr(body=f"{_BODY}\n\nRefs #8889")),
            (),
            1,
            "Refs #8889",
        ),
        (
            lambda g: g.pull(_pr(body=f"Refs #8889\n\n{_BODY}")),
            (),
            0,
            "PR #335 satisfies merge readiness: 0 conflicts, 0 unresolved threads.",
        ),
    ],
    ids=[
        "ready",
        "merged",
        "closed",
        "conflicts",
        "mergeability-unknown",
        "blocked",
        "blocked-excused",
        "draft",
        "draft-excused",
        "failing-check",
        "running-check",
        "running-check-excused",
        "checks-unread",
        "unresolved-thread",
        "replied-thread-excused",
        "unreplied-thread",
        "threads-unread",
        "not-grounded",
        "compare-at-the-file-limit",
        "step-before-the-merge",
        "refs-footer",
        "refs-line-above-the-final-paragraph",
    ],
)
def test_check_readiness_prints_the_verdict_and_exits_on_it(
    cli: Callable[..., Any],
    github: _GitHub,
    setup: Callable[[_GitHub], None],
    flags: tuple[str, ...],
    code: int,
    line: str,
) -> None:
    """Exit 0 when nothing blocks, 1 on any blocker; each case prints the line that says why."""
    setup(github)
    exit_code, output = _readiness(cli, *flags)
    assert (exit_code, line in output) == (code, True), output


def test_a_blocked_pull_request_never_prints_the_success_line(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    github.threads(_thread("T1", "copilot"))
    exit_code, output = _readiness(cli)
    assert (exit_code, "satisfies merge readiness" in output) == (1, False)


def test_auto_resolve_resolves_replied_threads_before_the_verdict(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """`--auto-resolve` resolves each thread someone other than its opener answered, and the
    verdict then reads the threads as they are after it."""
    pages = [_threads_page(_thread("PRRT_1", "copilot", "developer")), _threads_page()]

    def threads(_call: ProcessCall) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            [], 0, stdout=pages.pop(0) if len(pages) > 1 else pages[0]
        )

    github.answer(_THREADS, ProcessAnswer(side_effect=threads))
    resolved = {"data": {"resolveReviewThread": {"thread": {"id": "PRRT_1", "isResolved": True}}}}
    github.answer("resolveReviewThread", ProcessAnswer(stdout=json.dumps(resolved)))
    exit_code, output = _readiness(cli, "--auto-resolve")
    assert (
        exit_code,
        "Auto-resolved 1 replied review discussion thread(s)." in output,
        "satisfies merge readiness" in output,
    ) == (0, True, True)


_REVIEW_TOML = """\
[[suppressions]]
rule = "B602"
path = "src/a.py"
reason = "The argv is a constant list"
expiry = "2099-12-31"
"""


def test_a_pr_touching_a_suppressed_file_warns_and_still_passes(
    cli: Callable[..., Any],
    github: _GitHub,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The warning names the review.toml suppression of the working directory's repository that
    the PR touches (#1150), for a person to re-check its reason, and blocks nothing."""
    (tmp_path / ".git").mkdir()
    (tmp_path / ".devops").mkdir()
    (tmp_path / ".devops" / "review.toml").write_text(_REVIEW_TOML, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    github.files(_ARCHIVE_704, {"filename": "src/a.py", "status": "modified"})
    exit_code, output = _readiness(cli)
    assert (
        exit_code,
        "B602" in output and "src/a.py" in output and "The argv is a constant list" in output,
    ) == (0, True)


# ── devops pr ready and devops pr monitor read the same verdict (#2443) ───────────────────────────

_REVIEWS = f"/repos/{_REPO}/pulls/335/reviews?per_page=100"
_TIMELINE = f"/repos/{_REPO}/issues/335/timeline?per_page=100"
_APPROVAL = {
    "id": 1,
    "user": {"login": "maintainer"},
    "state": "APPROVED",
    "commit_id": _HEAD,
}
_SECOND_APPROVAL = {
    "id": 2,
    "user": {"login": "reviewer-two"},
    "state": "APPROVED",
    "commit_id": _HEAD,
}


@pytest.fixture
def monitored(github: _GitHub, clock: ClockFake) -> _GitHub:
    """PR #335 as the monitor reads it: approved by two reviewers at its head (#9793), with no
    Copilot event, on a clock that a poll interval moves on at once."""
    github.api.route("GET", _REVIEWS, github_json([_APPROVAL, _SECOND_APPROVAL]))
    github.api.route("GET", _TIMELINE, github_json([]))
    return github


def _monitor(cli: Callable[..., Any], *flags: str) -> tuple[int, str]:
    """Run `devops pr monitor 335` and return its exit code and its output on one line."""
    result = cli(
        "pr",
        "monitor",
        "335",
        "--repo",
        _REPO,
        "--interval",
        "60",
        "--settle-timeout",
        "0",
        *flags,
    )
    return result.exit_code, " ".join(result.output.split())


def _failing(github: _GitHub) -> None:
    github.checks(_check("CodeQL", "FAILURE", "fail"))


def _unread(github: _GitHub) -> None:
    github.answer(_PR_CHECKS, ProcessAnswer(returncode=1, stderr="HTTP 500: Server Error"))


def _open_thread(github: _GitHub) -> None:
    github.threads(_thread("T1", "copilot"))


def _draft(github: _GitHub) -> None:
    github.pull(_pr(draft=True))


def _readied(github: _GitHub) -> bool:
    """Whether `gh pr ready` has run."""
    return any(call.argv[1:3] == ("pr", "ready") for call in github.gh.calls)


@pytest.fixture
def draft(github: _GitHub) -> _GitHub:
    """PR #335 as `pr ready` finds it: a draft until `gh pr ready` runs, then ready."""

    def pull(_call: ProcessCall) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            [], 0, stdout=json.dumps(_pr(draft=not _readied(github)))
        )

    github.gh.answer(
        lambda call: " ".join(call.argv).endswith(_PULL),
        ProcessAnswer(side_effect=pull),
    )
    github.answer("pr ready", ProcessAnswer())
    return github


def _ready(cli: Callable[..., Any], *flags: str) -> tuple[int, str]:
    """Run `devops pr ready 335` and return its exit code and its output on one line."""
    result = cli("pr", "ready", "335", "--repo", _REPO, *flags)
    return result.exit_code, " ".join(result.output.split())


def _no_checks(github: _GitHub, required: bool | None) -> None:
    """The head reports no check. `required` says what the rules of `main` do: True require a
    check, False require none, and None cannot be read."""
    github.checks()
    if required is None:
        github.api.route("GET", _RULES, github_json({"message": "Forbidden"}, status=403))
        return
    github.rules(*(["CI"] if required else []))


_SCENARIOS = {
    "ready": None,
    "running-check": _running,
    "failing-check": _failing,
    "checks-unread": _unread,
    "unresolved-thread": _open_thread,
    "no-ci": lambda g: _no_checks(g, False),
    "checks-not-started": lambda g: _no_checks(g, True),
    "rules-unread": lambda g: _no_checks(g, None),
    "pre-merge-step": _pre_merge,
    "conflict": lambda g: _set_draft_pull(g, mergeable=False, mergeable_state="dirty"),
    "mergeability-unknown": lambda g: _set_draft_pull(g, mergeable=None, mergeable_state="unknown"),
    "blocked": lambda g: _set_draft_pull(g, mergeable_state="blocked"),
}


@pytest.mark.parametrize(
    ("scenario", "code", "marked"),
    [
        ("ready", 0, True),
        ("running-check", 8, False),
        ("failing-check", 1, False),
        ("checks-unread", 1, False),
        ("unresolved-thread", 1, False),
        ("pre-merge-step", 1, False),
        ("conflict", 1, False),
        ("mergeability-unknown", 8, False),
        ("blocked", 0, True),
        ("no-ci", 0, True),
        ("checks-not-started", 8, False),
        ("rules-unread", 8, False),
    ],
)
def test_pr_ready_exits_on_the_checks_of_the_verdict(
    cli: Callable[..., Any], draft: _GitHub, scenario: str, code: int, marked: bool
) -> None:
    """`pr ready` marks a draft only with no merge blocker (#10395): 1 for a blocker, 8 while a
    check runs or GitHub still computes the mergeability. GitHub's `blocked` state is a warning,
    since the review that a ruleset requires comes after ready. A head commit with no check waits
    for one while the rules of the base branch require a check or cannot be read, and is ready
    when they require none (#3767, #7508)."""
    setup = _SCENARIOS[scenario]
    if setup is not None:
        setup(draft)
    exit_code, output = _ready(cli)
    assert (exit_code, _readied(draft)) == (code, marked), output


def test_pr_ready_names_every_merge_blocker_and_keeps_the_draft(
    cli: Callable[..., Any], draft: _GitHub
) -> None:
    """A pull request that closes 2 issues and archives the change of one stays a draft, and
    each blocker prints, so one run shows all the work (#10395)."""
    references = {"totalCount": 2, "nodes": [_ISSUE_704, {**_ISSUE_704, "number": 705}]}
    closing = {"data": {"repository": {"pullRequest": {"closingIssuesReferences": references}}}}
    draft.answer("closingIssuesReferences", ProcessAnswer(stdout=json.dumps(closing)))
    _set_draft_pull(draft, body=f"{_BODY}\nCloses #705")
    _pre_merge(draft)

    exit_code, output = _ready(cli)

    assert (exit_code, _readied(draft)) == (1, False), output
    assert "for #705" in output
    assert "Run the live move" in output
    assert output.count("Cannot mark PR #335 as ready for review:") == 2, output


def test_pr_ready_keeps_a_draft_that_one_lens_holds(
    cli: Callable[..., Any], draft: _GitHub
) -> None:
    """A later `clean` record of another lens clears the merge gate but not the hold of the lens
    that recorded `defects`, so the draft stays a draft and the output names that lens (#11455)."""
    times = {"created_at": "2026-12-14T10:00:00Z", "updated_at": "2026-12-14T10:00:00Z"}
    later = {"created_at": "2026-12-14T12:00:00Z", "updated_at": "2026-12-14T12:00:00Z"}
    held = _review_comment(1, head=_HEAD, verdict="defects", lens="challenger", **times)
    other = _review_comment(2, head=_HEAD, verdict="clean", lens="qa", **later)
    draft.comments(held, other)

    exit_code, output = _ready(cli)

    reads = [url for url in draft.api.requested if "/issues/335/comments" in url]
    assert (exit_code, _readied(draft), len(reads)) == (1, False, 1), output
    assert "`defects` review record for lens challenger" in output

    draft.comments(
        held, other, _review_comment(3, head=_HEAD, verdict="clean", lens="challenger", **later)
    )
    exit_code, output = _ready(cli)

    assert (exit_code, _readied(draft)) == (0, True), output


def test_pr_ready_says_that_a_repository_with_no_ci_has_nothing_to_wait_for(
    cli: Callable[..., Any], draft: _GitHub
) -> None:
    """A head with no check, whose base branch rules require none, needs no `--force`, and the
    stand-in for the missing checks is no warning (#3767, #7508)."""
    _no_checks(draft, False)
    exit_code, output = _ready(cli)
    assert (
        exit_code,
        f"The rules of main of {_REPO} require no check" in output,
        "no checks reported" in output,
    ) == (0, True, False), output


def test_check_readiness_reports_a_repository_with_no_ci(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """The pending stand-in for a head commit with no check does not block where the rules of the
    base branch require no check, and the verdict says why (#5144, #7508)."""
    _no_checks(github, False)
    exit_code, output = _readiness(cli)
    assert (
        exit_code,
        "require no check, and PR #335 reports none" in output,
        "no checks reported" in output,
    ) == (0, True, False), output


_TASKS_UNTICKED = """# Tasks

## 1. Group one
- [x] 1.1 Done

## 2. Group two
- [ ] 2.1 Not done
"""

_TASKS_TICKED = """# Tasks

## 1. Group one
- [x] 1.1 Done

## 2. Group two
- [x] 2.1 Done
"""


def _set_draft_pull(draft: _GitHub, **overrides: Any) -> None:
    def pull(_call: ProcessCall) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            [], 0, stdout=json.dumps(_pr(draft=not _readied(draft), **overrides))
        )

    draft.gh.answer(
        lambda call: " ".join(call.argv).endswith(_PULL),
        ProcessAnswer(side_effect=pull),
    )


def _ground_in_item_7(draft: _GitHub) -> None:
    """The draft on branch `fix/7-x` closes Item #7 and names its change, so the item rules
    pass."""
    body = (
        "Check the readiness of the pull request against the form of its body.\n\n"
        "Closes #7\nChange: `openspec/changes/archive/2026-10-23-7-x/`"
    )
    references = {"totalCount": 1, "nodes": [{**_ISSUE_704, "number": 7}]}
    closing = {"data": {"repository": {"pullRequest": {"closingIssuesReferences": references}}}}
    draft.answer("closingIssuesReferences", ProcessAnswer(stdout=json.dumps(closing)))
    _set_draft_pull(
        draft,
        body=body,
        head={
            "ref": "fix/7-x",
            "sha": _HEAD,
            "repo": {"full_name": _REPO, "default_branch": "main"},
        },
    )


def test_pr_ready_refuses_implement_pull_request_with_unticked_task_group(
    cli: Callable[..., Any], draft: _GitHub, roadmap_store: InMemoryRoadmapStore
) -> None:
    """A draft on branch fix/7-x whose item holds implement.pr 335 and whose tasks.md at the
    head has an unticked task: pr ready exits 1, prints the count, and runs no gh pr ready."""
    for i in range(1, 7):
        roadmap_store.seed_issue(f"issue {i}")
    roadmap_store.seed_issue(
        "Issue 7",
        body=with_record("", encode_job_record({}, {ImplementRecordKey.PR: "335"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    _set_draft_pull(
        draft,
        head={
            "ref": "fix/7-x",
            "sha": _HEAD,
            "repo": {"full_name": _REPO, "default_branch": "main"},
        },
    )
    archived_tasks_path = "openspec/changes/archive/2026-10-23-7-x/tasks.md"
    draft.files({"filename": archived_tasks_path, "status": "added"})
    route_file(draft.api, _REPO, archived_tasks_path, _HEAD, _TASKS_UNTICKED)

    exit_code, output = _ready(cli)
    assert exit_code == 1, output
    assert "1 task(s) of tasks.md are not ticked." in output
    assert not _readied(draft)


def test_pr_ready_marks_complete_implement_pull_request(
    cli: Callable[..., Any], draft: _GitHub, roadmap_store: InMemoryRoadmapStore
) -> None:
    """The same draft with every group ticked in the archived tasks.md: exit 0 and gh pr ready ran."""
    for i in range(1, 7):
        roadmap_store.seed_issue(f"issue {i}")
    roadmap_store.seed_issue(
        "Issue 7",
        body=with_record("", encode_job_record({}, {ImplementRecordKey.PR: "335"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    _ground_in_item_7(draft)
    archived_tasks_path = "openspec/changes/archive/2026-10-23-7-x/tasks.md"
    draft.files({"filename": archived_tasks_path, "status": "added"})
    route_file(draft.api, _REPO, archived_tasks_path, _HEAD, _TASKS_TICKED)

    exit_code, output = _ready(cli)
    assert exit_code == 0, output
    assert _readied(draft)


def test_pr_ready_and_check_readiness_complete_compare_above_300_files(
    cli: Callable[..., Any], draft: _GitHub, roadmap_store: InMemoryRoadmapStore
) -> None:
    """When GitHub's compare hits 300 files, both `check-readiness` and `pr ready` complete the
    file list from the local three-dot diff so a 503-file PR is judged (#7321)."""
    for i in range(1, 7):
        roadmap_store.seed_issue(f"issue {i}")
    roadmap_store.seed_issue(
        "Issue 7",
        body=with_record("", encode_job_record({}, {ImplementRecordKey.PR: "335"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    _ground_in_item_7(draft)
    archived_tasks_path = "openspec/changes/archive/2026-10-23-7-x/tasks.md"
    draft.files(*[{"filename": f"src/m{n}.py", "status": "modified"} for n in range(300)])
    route_file(draft.api, _REPO, archived_tasks_path, _HEAD, _TASKS_TICKED)
    diff_stdout = (
        "\0".join([*[f"M\0src/m{n}.py" for n in range(502)], f"A\0{archived_tasks_path}"]) + "\0"
    )
    draft.gh.answer(
        lambda call: call.argv[:3] == ("git", "diff", "--name-status"),
        ProcessAnswer(stdout=diff_stdout),
    )

    check_code, check_output = _readiness(cli, "--allow-draft")
    ready_code, ready_output = _ready(cli)
    assert (check_code, ready_code, _readied(draft)) == (0, 0, True), (
        f"check:\n{check_output}\nready:\n{ready_output}"
    )


def test_pr_ready_refused_item_read_stops(
    cli: Callable[..., Any], draft: _GitHub, unreadable_github_roadmap: Any
) -> None:
    """A refused read of the item stops `devops pr ready` with exit 1 and the error."""
    _set_draft_pull(
        draft,
        head={
            "ref": "fix/7-x",
            "sha": _HEAD,
            "repo": {"full_name": _REPO, "default_branch": "main"},
        },
    )

    exit_code, output = _ready(cli)
    assert exit_code == 1, output
    assert "HTTP 503: Service Unavailable" in output
    assert not _readied(draft)


def test_pr_ready_marks_branch_with_no_issue_without_reading_item(
    cli: Callable[..., Any], draft: _GitHub
) -> None:
    """A branch that names no issue: exit 0 with no read of the item."""
    _set_draft_pull(
        draft,
        head={
            "ref": "feat/no-issue-branch",
            "sha": _HEAD,
            "repo": {"full_name": _REPO, "default_branch": "main"},
        },
    )

    exit_code, output = _ready(cli)
    assert exit_code == 0, output
    assert _readied(draft)


def test_check_readiness_adds_readiness_blocker_when_draft_readiness_refuses(
    cli: Callable[..., Any], github: _GitHub, roadmap_store: InMemoryRoadmapStore
) -> None:
    """When draft readiness refuses (e.g. unticked task group), check-readiness adds a blocker naming it."""
    for i in range(1, 7):
        roadmap_store.seed_issue(f"issue {i}")
    roadmap_store.seed_issue(
        "Issue 7",
        body=with_record("", encode_job_record({}, {ImplementRecordKey.PR: "335"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    github.pull(
        _pr(
            draft=True,
            head={
                "ref": "fix/7-x",
                "sha": _HEAD,
                "repo": {"full_name": _REPO, "default_branch": "main"},
            },
        )
    )
    archived_tasks_path = "openspec/changes/archive/2026-10-23-7-x/tasks.md"
    github.files({"filename": archived_tasks_path, "status": "added"})
    route_file(github.api, _REPO, archived_tasks_path, _HEAD, _TASKS_UNTICKED)

    exit_code, output = _readiness(cli, "--allow-draft")
    assert exit_code == 1, output
    assert "PR #335 is not ready: 1 task(s) of tasks.md are not ticked." in output


def test_check_readiness_adds_readiness_blocker_when_reading_draft_fails(
    cli: Callable[..., Any], github: _GitHub, unreadable_github_roadmap: Any
) -> None:
    """When reading draft fails with an error, check-readiness adds an unread blocker."""
    github.pull(
        _pr(
            head={
                "ref": "fix/7-x",
                "sha": _HEAD,
                "repo": {"full_name": _REPO, "default_branch": "main"},
            },
        )
    )
    exit_code, output = _readiness(cli)
    assert exit_code == 1, output
    assert "PR #335 is not ready: the roadmap item could not be read" in output


@pytest.mark.parametrize(
    ("scenario", "code"),
    [
        ("ready", 0),
        ("running-check", 3),
        ("failing-check", 1),
        ("checks-unread", 1),
        ("unresolved-thread", 2),
        ("draft", 2),
        ("pre-merge-step", 2),
    ],
)
def test_pr_monitor_exits_on_the_verdict_once_the_checks_settle(
    cli: Callable[..., Any], monitored: _GitHub, scenario: str, code: int
) -> None:
    """0 with no blocker, 1 when a check failed or could not be read, 2 for any other blocker,
    and 3 when the timeout passes while a check still runs."""
    setup = {**_SCENARIOS, "draft": _draft}[scenario]
    if setup is not None:
        setup(monitored)
    exit_code, output = _monitor(cli, "--timeout", "120")
    assert exit_code == code, output


@pytest.mark.parametrize(
    ("merged", "code", "line"),
    [(True, 0, "PR #335 is merged."), (False, 2, "PR #335 is closed.")],
    ids=["merged", "closed"],
)
def test_a_merged_or_closed_pull_request_stops_the_monitor_at_the_first_poll(
    cli: Callable[..., Any], monitored: _GitHub, merged: bool, code: int, line: str
) -> None:
    """A merged or closed pull request can no longer become ready, so the monitor makes one poll,
    reads no check and no review, and does not wait out the settle time. It names the state with
    no check count and no ready line, and exits 0 when merged and 2 when closed (#2530)."""
    monitored.pull(_pr(state="closed", merged=merged))
    exit_code, output = _monitor(cli, "--timeout", "600", "--settle-timeout", "300")
    pull_reads = sum(" ".join(call.argv).endswith(_PULL) for call in monitored.gh.calls)
    verdict_reads = [
        request
        for request in monitored.api.requested
        if "check-runs" in request or "/reviews" in request
    ]
    check_reads = [call.argv for call in monitored.gh.calls if call.argv[1:3] == ("pr", "checks")]
    assert (exit_code, pull_reads, verdict_reads, check_reads) == (code, 1, [], []), output
    assert (line in output, "Checks:" in output, "READY FOR MERGING" in output) == (
        True,
        False,
        False,
    ), output


def test_the_monitor_waits_for_the_checks_and_names_every_blocker(
    cli: Callable[..., Any], monitored: _GitHub
) -> None:
    """Two checks run and a thread is open on the first poll; on the next, one check passed and
    the other failed. The monitor returns once, after the checks settle, and names both: it no
    longer stops on the first blocker while a check still runs (#998)."""
    polls = [
        _listed(
            _check("Tests & Coverage", "IN_PROGRESS", "pending"),
            _check("CodeQL", "IN_PROGRESS", "pending"),
        ),
        _listed(_check("Tests & Coverage"), _check("CodeQL", "FAILURE", "fail")),
    ]
    monitored.gh.answer(
        lambda call: _PR_CHECKS in " ".join(call.argv),
        lambda _call: polls.pop(0) if len(polls) > 1 else polls[0],
    )
    _open_thread(monitored)
    exit_code, output = _monitor(cli, "--timeout", "600")
    pull_reads = sum(" ".join(call.argv).endswith(_PULL) for call in monitored.gh.calls)
    assert (
        exit_code,
        pull_reads,
        "PR #335 has 1 failing check(s): CodeQL." in output,
        "PR #335 has 1 unresolved review discussion thread(s)." in output,
    ) == (1, 2, True, True), output


def test_the_monitor_reports_a_conflict_before_it_waits_for_a_check(
    cli: Callable[..., Any], monitored: _GitHub, clock: ClockFake
) -> None:
    """A dirty pull request in a repository with no CI names the conflict and settles at once
    instead of waiting for the pending stand-in (#5144)."""
    monitored.pull(_pr(mergeable=False, mergeable_state="dirty"))
    _no_checks(monitored, False)
    exit_code, output = _monitor(cli, "--timeout", "600")
    assert (
        exit_code,
        clock.waits,
        "PR #335 has merge conflicts with base branch 'main'." in output,
    ) == (2, [], True), output


def test_the_monitor_does_not_wait_for_a_repository_with_no_ci(
    cli: Callable[..., Any], monitored: _GitHub, clock: ClockFake
) -> None:
    """GitHub merges a pull request with no check when the rules of its base branch require none,
    so the monitor settles on the first poll and sleeps for nothing instead of waiting out the
    timeout (#5144, #7508)."""
    _no_checks(monitored, False)
    exit_code, output = _monitor(cli, "--timeout", "600")
    assert (exit_code, clock.waits, "READY FOR MERGING" in output) == (0, [], True), output


def _unreadable_pull(github: _GitHub, *, failures: int) -> list[int]:
    """Fail the next `failures` reads of the pull request with a server error that is no rate
    limit, then answer them. The list counts the reads."""
    reads: list[int] = []

    def answer(_call: ProcessCall) -> ProcessAnswer:
        reads.append(1)
        if len(reads) <= failures:
            return ProcessAnswer(returncode=1, stderr="HTTP 502: Bad Gateway")
        return ProcessAnswer(stdout=json.dumps(_pr()))

    github.gh.answer(lambda call: " ".join(call.argv).endswith(_PULL), answer)
    return reads


def test_a_failed_read_says_so_and_the_monitor_polls_again(
    cli: Callable[..., Any], monitored: _GitHub, clock: ClockFake
) -> None:
    """One slow read is no verdict: the monitor counts it, says so, waits one interval and reads
    again, and a good read ends the watch (#4838). Each failed poll sends the GET three times
    because `run_gh` retries HTTP 5xx twice (#9193)."""
    reads = _unreadable_pull(monitored, failures=6)
    exit_code, output = _monitor(cli, "--timeout", "1800")
    assert (exit_code, len(reads), clock.waits) == (0, 7, [60.0, 60.0]), output
    assert ("1 of 3" in output, "2 of 3" in output) == (True, True), output


def test_three_failed_reads_in_a_row_end_the_monitor_with_the_last_error(
    cli: Callable[..., Any], monitored: _GitHub, clock: ClockFake
) -> None:
    """The third failed read in a row ends the watch with the error, after two waits (#4838). Each
    failed poll sends the GET three times because `run_gh` retries HTTP 5xx twice (#9193)."""
    reads = _unreadable_pull(monitored, failures=99)
    exit_code, output = _monitor(cli, "--timeout", "1800")
    assert (exit_code != 0, len(reads), clock.waits) == (True, 9, [60.0, 60.0]), output
    assert "502" in output, output


def test_a_missing_priority_label_stops_pr_ready(cli: Callable[..., Any], draft: _GitHub) -> None:
    """The item rules block the merge, so they hold the draft too (#10395)."""
    references = {"totalCount": 1, "nodes": [{**_ISSUE_704, "labels": {"nodes": []}}]}
    closing = {"data": {"repository": {"pullRequest": {"closingIssuesReferences": references}}}}
    draft.answer("closingIssuesReferences", ProcessAnswer(stdout=json.dumps(closing)))
    exit_code, output = _ready(cli)
    assert (
        exit_code,
        _readied(draft),
        "Cannot mark PR #335 as ready for review: PR #335 is not grounded" in output,
        "holds no priority label" in output,
    ) == (1, False, True, True), output


def test_pr_ready_stops_when_the_pull_request_cannot_be_read(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """A failed read is no proof that the checks pass, so nothing is marked ready (#769)."""
    github.gh.answer(
        lambda call: " ".join(call.argv).endswith(_PULL),
        ProcessAnswer(returncode=1, stderr="gh: Not Found (HTTP 404)"),
    )
    exit_code, output = _ready(cli)
    assert (exit_code, _readied(github), "HTTP 404" in output) == (1, False, True), output


def test_pr_ready_keeps_a_draft_that_holds_no_code_scanning_result(
    cli: Callable[..., Any], draft: _GitHub
) -> None:
    """A required code scanning tool with no result on the head keeps the draft, and the blocker
    gives the fix (#10974)."""
    draft.code_scanning("CodeQL")

    exit_code, output = _ready(cli)

    assert (
        exit_code,
        _readied(draft),
        "no code scanning result from the required tool CodeQL" in output,
        "Push a new head, with an empty commit or an amended commit, to start the run of CodeQL."
        in output,
    ) == (1, False, True, True), output


def test_pr_ready_waits_when_checks_are_pending_with_a_code_scanning_rule(
    cli: Callable[..., Any], draft: _GitHub
) -> None:
    """While checks are still running on a draft, `pr ready` exits 8 to wait instead of refusing
    with a false missing-tool message (#10974)."""
    draft.checks(_check("Analyze (python)", state="IN_PROGRESS", bucket="pending"))
    draft.code_scanning("CodeQL")

    exit_code, output = _ready(cli)

    assert (
        exit_code,
        _readied(draft),
        "no code scanning result from the required tool CodeQL" in output,
    ) == (8, False, False), output


def test_pr_ready_names_an_absent_code_scanning_result_of_a_pull_request_already_ready(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """A pull request that is already ready blocks too, so `pr ready` names the absent result and
    exits 1 (#10974)."""
    github.code_scanning("CodeQL")

    exit_code, output = _ready(cli)

    assert (
        exit_code,
        _readied(github),
        "already marked ready for review" in output,
        "no code scanning result from the required tool CodeQL" in output,
        "to start the run of CodeQL." in output,
    ) == (1, False, True, True, True), output


def test_pr_ready_exits_while_a_check_of_a_pull_request_already_ready_runs(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """A pull request that is already ready and whose head runs a check exits 8 and names the
    check, and it never tells the reader to push a new head (#11211)."""
    github.checks(_check("Analyze (python)", state="IN_PROGRESS", bucket="pending"))
    github.code_scanning("CodeQL")

    exit_code, output = _ready(cli)

    assert (
        exit_code,
        _readied(github),
        "already marked ready for review" in output,
        "A check runs: Analyze (python)." in output,
        "no code scanning result" in output,
        "Push a new head" in output,
    ) == (8, False, True, True, False, False), output


def test_pr_ready_exits_while_a_check_of_a_pull_request_already_ready_runs_beside_a_failed_check(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """One failed check does not hide a check that still runs, so the command exits 8 (#11211)."""
    github.checks(
        _check("Lint", state="FAILURE", bucket="fail"),
        _check("Analyze (python)", state="IN_PROGRESS", bucket="pending"),
    )
    github.code_scanning("CodeQL")

    exit_code, output = _ready(cli)

    assert (
        exit_code,
        "A check runs: Analyze (python)." in output,
        "no code scanning result" in output,
        "Push a new head" in output,
    ) == (8, True, False, False), output


def test_pr_ready_names_the_failed_check_read_of_a_pull_request_already_ready(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """A failed read of the checks exits 1 with its reason, and it names no code scanning
    blocker, since a check can still run (#11211)."""
    github.answer(_PR_CHECKS, ProcessAnswer(returncode=1, stderr="HTTP 502: Bad Gateway"))
    github.code_scanning("CodeQL")

    exit_code, output = _ready(cli)

    assert (
        exit_code,
        "HTTP 502: Bad Gateway" in output,
        "no code scanning result" in output,
        "Push a new head" in output,
    ) == (1, True, False, False), output


def test_pr_ready_keeps_the_code_scanning_blocker_of_a_pull_request_already_ready_with_no_check(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """A head that reports no check is not a running check, so the code scanning blocker stays
    (#11211)."""
    github.checks()
    github.code_scanning("CodeQL")

    exit_code, output = _ready(cli)

    assert (
        exit_code,
        _readied(github),
        "no code scanning result from the required tool CodeQL" in output,
    ) == (1, False, True), output


def test_pr_ready_waits_for_no_check_of_a_merged_pull_request(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """Nothing waits for a merged pull request, so the command reads no check (#11211)."""
    github.pull(_pr(merged=True))
    github.checks(_check("Analyze (python)", state="IN_PROGRESS", bucket="pending"))

    exit_code, output = _ready(cli)

    assert (
        exit_code,
        "A check runs" in output,
        any(call.argv[:3] == ("gh", "pr", "checks") for call in github.gh.calls),
    ) == (0, False, False), output


def test_pr_ready_reports_a_draft_that_is_already_ready(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    exit_code, output = _ready(cli)
    assert (
        exit_code,
        _readied(github),
        "already marked ready for review" in output,
    ) == (
        0,
        False,
        True,
    ), output


@pytest.mark.parametrize(
    ("said", "details"),
    [
        pytest.param(
            "GraphQL error: API rate limit exceeded",
            "GraphQL error: API rate limit exceeded",
            id="rate-limit",
        ),
        pytest.param(
            "gh: Too Many Requests (HTTP 429)",
            "gh: Too Many Requests (HTTP 429)",
            id="429",
        ),
        pytest.param(
            "gh: Please retry your request again later. (HTTP 403)",
            "gh: Please retry your request again later. (HTTP 403)",
            id="secondary",
        ),
        pytest.param(
            "GraphQL: API rate limit already exceeded for user ID 1.",
            "GraphQL: API rate limit already exceeded for user ID 1",
            id="ends-with-a-period",
        ),
    ],
)
def test_pr_ready_names_a_rate_limit_only_the_gh_table_names(
    cli: Callable[..., Any], draft: _GitHub, said: str, details: str
) -> None:
    """A rate limit gh writes without the words "rate limit" is still named one (#983). The
    message is one paragraph, and gh's own closing period is not doubled."""
    draft.answer("pr ready", ProcessAnswer(returncode=1, stderr=said))
    result = cli("pr", "ready", "335", "--repo", _REPO)
    assert (
        result.exit_code,
        f"GitHub GraphQL rate limit exceeded. Details: {details}. Note:" in result.output,
        result.output.count("\n"),
    ) == (1, True, 1), result.output


_TOKEN = "ghp_" + "1234567890abcdefghij"


@pytest.mark.parametrize("output_format", ["json", "yaml", "markdown"])
def test_the_monitor_prints_its_result_in_each_format_with_thread_bodies_masked(
    cli: Callable[..., Any], monitored: _GitHub, output_format: str
) -> None:
    """A JSON result is pure JSON; each format masks a secret a review comment quotes."""
    thread = _thread("PRRT_kw1", "copilot")
    thread["comments"]["nodes"][0]["body"] = f"Token leaked: {_TOKEN} in config"
    monitored.threads(thread)
    result = cli(
        "pr",
        "monitor",
        "335",
        "--repo",
        _REPO,
        "--settle-timeout",
        "0",
        "--format",
        output_format,
    )
    exit_code = json.loads(result.output)["exit_code"] if output_format == "json" else None
    assert (
        result.exit_code,
        exit_code in (None, 2),
        _TOKEN in result.output,
        "<masked-github-token>" in result.output,
    ) == (2, True, False, True), result.output


@pytest.mark.parametrize(
    ("merged", "state", "code"),
    [(True, "merged", 0), (False, "closed", 2)],
    ids=["merged", "closed"],
)
def test_the_markdown_of_a_merged_or_closed_pull_request_names_its_state(
    cli: Callable[..., Any], monitored: _GitHub, merged: bool, state: str, code: int
) -> None:
    """A pull request that merged or closed while the monitor waited can no longer be ready for
    merging, so the state line of its markdown names that state (#2530)."""
    monitored.pull(_pr(state="closed", merged=merged))
    result = cli(
        "pr",
        "monitor",
        "335",
        "--repo",
        _REPO,
        "--settle-timeout",
        "0",
        "--format",
        "markdown",
    )
    state_line = next(line for line in result.output.splitlines() if line.startswith("**State**"))
    assert (result.exit_code, state_line) == (code, f"**State**: {state}"), result.output


def test_the_monitor_finds_the_pull_request_of_the_current_branch(
    cli: Callable[..., Any], monitored: _GitHub
) -> None:
    monitored.gh.answer(["git", "branch", "--show-current"], ProcessAnswer(stdout="feat/x\n"))
    monitored.answer("pulls?head=dan-petty:feat/x", ProcessAnswer(stdout="335\n"))
    result = cli("pr", "monitor", "--repo", _REPO, "--settle-timeout", "0")
    assert (result.exit_code, "PR #335" in result.output) == (0, True), result.output


def test_an_unreadable_copilot_state_is_a_blocker_once_the_checks_settle(
    cli: Callable[..., Any], monitored: _GitHub
) -> None:
    """A Copilot state the monitor cannot read is no proof that Copilot asked for nothing."""
    monitored.api.route("GET", _TIMELINE, github_json({"message": "rate limit"}, status=403))
    result = cli(
        "pr",
        "monitor",
        "335",
        "--repo",
        _REPO,
        "--settle-timeout",
        "0",
        "--format",
        "json",
    )
    copilot = json.loads(result.output)["status"]["copilot_status"]
    assert (result.exit_code, copilot["state"], bool(copilot["unread_reason"])) == (
        2,
        "unread",
        True,
    ), result.output


def _copilot_passes(github: _GitHub, *, second_body: str, then: list[object]) -> None:
    """#1283's first two Copilot passes, the second with `second_body`, a person's approval of
    the head, and the timeline events in `then` after them (#1345)."""
    reviews = [
        copilot_review(FIRST_REVIEW_ID),
        copilot_review(SECOND_REVIEW_ID, body=second_body, submitted_at="2026-10-07T15:35:57Z"),
        {**_APPROVAL, "id": 5444999999, "user": MAINTAINER},
        _SECOND_APPROVAL,
    ]
    timeline = [*copilot_pass(FIRST_REVIEW_ID), *copilot_pass(SECOND_REVIEW_ID), *then]
    github.api.route("GET", _REVIEWS, github_json(reviews))
    github.api.route("GET", _TIMELINE, github_json(timeline))


@pytest.mark.parametrize(
    ("second_body", "then", "thread", "code", "says"),
    [
        pytest.param(NO_CHANGES, [], False, 0, "READY FOR MERGING", id="ready"),
        pytest.param(
            NO_CHANGES,
            [work_started()],
            False,
            3,
            "Copilot review still active",
            id="third-pass",
        ),
        pytest.param(
            CHANGES_RECOMMENDED,
            [],
            True,
            2,
            "Copilot review requested changes",
            id="unresolved-thread",
        ),
        pytest.param(
            CHANGES_RECOMMENDED,
            [],
            False,
            0,
            "READY FOR MERGING",
            id="changes-resolved",
        ),
    ],
)
def test_the_monitor_reads_1283s_recorded_copilot_passes(
    cli: Callable[..., Any],
    monitored: _GitHub,
    second_body: str,
    then: list[object],
    thread: bool,
    code: int,
    says: str,
) -> None:
    """The monitor passes once Copilot's two passes have ended, waits while a third runs, stops
    on a change Copilot asked for while its thread is open, and passes once the thread is
    resolved."""
    _copilot_passes(monitored, second_body=second_body, then=then)
    if thread:
        monitored.threads(_thread("PRRT_1283", "Copilot"))
    exit_code, output = _monitor(cli, "--timeout", "120")
    assert (exit_code, says in output) == (code, True), output


@pytest.mark.parametrize(
    ("reviews", "flags", "code", "says"),
    [
        pytest.param(
            [],
            (),
            2,
            "requires review approval before merging: current review decision is 'NONE'",
            id="no-review",
        ),
        pytest.param([], ("--no-require-reviews",), 0, "READY FOR MERGING", id="not-required"),
        pytest.param(
            [{**_APPROVAL, "state": "CHANGES_REQUESTED"}],
            (),
            2,
            "PR #335 has review changes requested.",
            id="changes-requested",
        ),
        pytest.param(
            [{**_APPROVAL, "commit_id": "c" * 40}],
            (),
            2,
            "current review decision is 'REVIEW_REQUIRED'",
            id="stale-approval",
        ),
    ],
)
def test_the_monitor_holds_the_pull_request_to_its_review_gate(
    cli: Callable[..., Any],
    monitored: _GitHub,
    reviews: list[dict[str, Any]],
    flags: tuple[str, ...],
    code: int,
    says: str,
) -> None:
    """`check-readiness` reads no review, so the monitor's review gate adds its blockers: an
    approval of the head commit, unless `--no-require-reviews`, and no requested change. The
    rules of `main` ask for one approval (#10974)."""
    monitored.rules("CI", approvals=1)
    monitored.api.route("GET", _REVIEWS, github_json(reviews))
    exit_code, output = _monitor(cli, "--timeout", "120", *flags)
    assert (exit_code, says in output) == (code, True), output


@pytest.mark.parametrize(
    ("flags", "code", "says"),
    [
        pytest.param((), 2, "is in draft status", id="draft"),
        pytest.param(("--allow-draft",), 0, "READY FOR MERGING", id="allow_draft"),
    ],
)
def test_the_monitor_exits_zero_for_a_green_draft_only_with_allow_draft(
    cli: Callable[..., Any],
    monitored: _GitHub,
    flags: tuple[str, ...],
    code: int,
    says: str,
) -> None:
    """`CONTRIBUTING.md` asks for `devops pr monitor` after a draft opens, so a green draft exits 2
    unless the run passes `--allow-draft`, which turns the draft into an advisory (#9220)."""
    _draft(monitored)
    exit_code, output = _monitor(cli, "--timeout", "120", *flags)
    assert (exit_code, says in output) == (code, True), output


@pytest.mark.parametrize(
    ("flags", "code", "says"),
    [
        pytest.param(
            ("--allow-draft",),
            2,
            "requires review approval before merging",
            id="allow_draft-no-review",
        ),
        pytest.param(
            ("--allow-draft", "--no-require-reviews"),
            0,
            "READY FOR MERGING",
            id="allow_draft-not-required",
        ),
    ],
)
def test_the_monitor_holds_a_draft_to_the_review_gate_with_allow_draft(
    cli: Callable[..., Any],
    monitored: _GitHub,
    flags: tuple[str, ...],
    code: int,
    says: str,
) -> None:
    """`--allow-draft` excuses the draft alone: the review gate still blocks an unreviewed draft,
    unless the run also passes `--no-require-reviews` (#9220). The rules of `main` ask for one
    approval (#10974)."""
    monitored.rules("CI", approvals=1)
    monitored.api.route("GET", _REVIEWS, github_json([]))
    _draft(monitored)
    exit_code, output = _monitor(cli, "--timeout", "120", *flags)
    assert (exit_code, says in output) == (code, True), output


def test_the_monitor_names_a_required_code_scanning_tool_with_no_result(
    cli: Callable[..., Any], monitored: _GitHub
) -> None:
    """A head whose required code scanning tool holds no result blocks the merge, though every
    visible check passed, and the blocker gives the fix (#10974)."""
    monitored.code_scanning("CodeQL", results=("Analyze (python)",))

    exit_code, output = _monitor(cli, "--timeout", "120")

    assert (
        exit_code,
        "no code scanning result from the required tool CodeQL" in output,
        "Push a new head, with an empty commit or an amended commit, to start the run of CodeQL."
        in output,
    ) == (2, True, True), output


def test_the_monitor_names_no_review_approval_when_the_rules_require_none(
    cli: Callable[..., Any], monitored: _GitHub
) -> None:
    """The rules of `main` require no approval, so an unreviewed head passes the review gate
    (#10974)."""
    monitored.rules("CI", approvals=0)
    monitored.api.route("GET", _REVIEWS, github_json([]))

    exit_code, output = _monitor(cli, "--timeout", "120")

    assert (
        exit_code,
        "READY FOR MERGING" in output,
        "requires review approval" in output,
    ) == (0, True, False), output


def test_the_monitor_names_the_review_approval_when_the_rules_require_one(
    cli: Callable[..., Any], monitored: _GitHub
) -> None:
    """A `pull_request` rule that asks for one approval keeps the review gate (#10974)."""
    monitored.rules("CI", approvals=1)
    monitored.api.route("GET", _REVIEWS, github_json([]))

    exit_code, output = _monitor(cli, "--timeout", "120")

    assert (
        exit_code,
        "requires review approval before merging" in output,
    ) == (2, True), output


def test_the_monitor_names_the_review_approval_when_the_rules_cannot_be_read(
    cli: Callable[..., Any], monitored: _GitHub
) -> None:
    """Unread rules are no proof that the base branch requires no approval (#10974)."""
    monitored.api.route("GET", _RULES, github_json({"message": "Forbidden"}, status=403))
    monitored.api.route("GET", _REVIEWS, github_json([]))

    exit_code, output = _monitor(cli, "--timeout", "120")

    assert (
        exit_code,
        "requires review approval before merging" in output,
    ) == (2, True), output


def test_the_monitor_exits_one_when_the_code_scanning_check_runs_cannot_be_read(
    cli: Callable[..., Any], monitored: _GitHub
) -> None:
    """A read of the head check runs that fails is no proof that the tool holds a result, and it
    names no tool (#10974)."""
    monitored.code_scanning("CodeQL")
    monitored.api.route("GET", _CHECK_RUNS, github_json({"message": "Server Error"}, status=500))

    exit_code, output = _monitor(cli, "--timeout", "120")

    assert (
        exit_code,
        "code scanning verification failed closed" in output,
        "CodeQL" in output,
    ) == (1, True, False), output


def test_the_monitor_names_requested_changes_when_approvals_is_zero(
    cli: Callable[..., Any], monitored: _GitHub
) -> None:
    """An approval count of 0 excuses no requested change (#10974)."""
    monitored.rules("CI", approvals=0)
    monitored.api.route("GET", _REVIEWS, github_json([{**_APPROVAL, "state": "CHANGES_REQUESTED"}]))

    exit_code, output = _monitor(cli, "--timeout", "120")

    assert (
        exit_code,
        "PR #335 has review changes requested." in output,
    ) == (2, True), output


def test_check_readiness_names_the_absent_code_scanning_result(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """The blocker lives in the verdict, so `check-readiness` names the absent result too
    (#10974)."""
    github.code_scanning("CodeQL")

    exit_code, output = _readiness(cli)

    assert (
        exit_code,
        "no code scanning result from the required tool CodeQL" in output,
        "to start the run of CodeQL." in output,
    ) == (1, True, True), output


def test_the_monitor_records_the_status_verdict_for_a_blocker(
    cli: Callable[..., Any], monitored: _GitHub, otlp: FakeCollector
) -> None:
    """A blocker gives `pr monitor --format json` the exit code 2 and the command metrics the
    status `verdict`, not a command error (#9220)."""
    _draft(monitored)
    result = cli(
        "pr",
        "monitor",
        "335",
        "--repo",
        _REPO,
        "--settle-timeout",
        "0",
        "--format",
        "json",
    )
    (point,) = otlp.points("devops_cli_command_total")

    assert (result.exit_code, json.loads(result.output)["exit_code"], point[0]["status"]) == (
        2,
        2,
        "verdict",
    ), result.output


def _verdict_points(otlp: FakeCollector) -> list[str]:
    """The `status` of every `devops_cli_command_total` point the run recorded."""
    return [point[0]["status"] for point in otlp.points("devops_cli_command_total")]


@pytest.mark.parametrize(
    ("setup", "code"),
    [
        pytest.param(_failing, 1, id="failed-check"),
        pytest.param(_running, 8, id="pending-check"),
    ],
)
def test_pr_checks_records_the_status_verdict_for_a_failed_or_pending_check(
    cli: Callable[..., Any],
    github: _GitHub,
    otlp: FakeCollector,
    setup: Callable[[_GitHub], None],
    code: int,
) -> None:
    """`devops pr checks` exits 1 for a failed check and 8 for a pending check. Both are
    verdicts, so the command metrics record the status `verdict`, not a command error (#9220)."""
    setup(github)
    result = cli("pr", "checks", "335", "--repo", _REPO)

    assert (result.exit_code, _verdict_points(otlp)) == (code, ["verdict"]), result.output


@pytest.mark.parametrize(
    ("setup", "code"),
    [
        pytest.param(_draft, 2, id="blocker"),
        pytest.param(_failing, 1, id="failed-check"),
        pytest.param(_running, 3, id="timeout"),
    ],
)
def test_the_table_monitor_records_the_status_verdict_for_each_non_zero_exit(
    cli: Callable[..., Any],
    monitored: _GitHub,
    otlp: FakeCollector,
    setup: Callable[[_GitHub], None],
    code: int,
) -> None:
    """The table format of `pr monitor` exits 1 for a failed check, 2 for another blocker and 3
    on the timeout. Each is a verdict and records the status `verdict` (#9220)."""
    setup(monitored)
    exit_code, output = _monitor(cli, "--timeout", "120")

    assert (exit_code, _verdict_points(otlp)) == (code, ["verdict"]), output


def test_the_monitor_records_the_status_verdict_for_a_closed_pull_request(
    cli: Callable[..., Any], monitored: _GitHub, otlp: FakeCollector
) -> None:
    """A pull request that closed without a merge gives `pr monitor` the exit code 2 and the
    status `verdict` (#9220)."""
    monitored.pull(_pr(state="closed", merged=False))
    exit_code, output = _monitor(cli, "--timeout", "600")

    assert (exit_code, _verdict_points(otlp)) == (2, ["verdict"]), output


def test_monitor_failed_check_hint_names_devops_gh(
    cli: Callable[..., Any], monitored: _GitHub
) -> None:
    """`devops pr monitor` prints `MESSAGES.pr.failed_check_log_hint` naming `devops gh`."""
    _failing(monitored)
    exit_code, output = _monitor(cli, "--timeout", "120")
    hint = MESSAGES.pr.failed_check_log_hint.format(run_id="<run_id>")
    assert exit_code == 1, output
    assert "Inspect failed job logs via: devops gh run view --log-failed <run_id>" in output
    assert "Inspect failed job logs via: gh run view" not in output
    assert hint in output


def test_check_readiness_failed_check_hint_names_devops_gh(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """`devops pr check-readiness` prints `MESSAGES.pr.failed_check_log_hint` naming `devops gh`."""
    _failing(github)
    result = cli("pr", "check-readiness", "335", "--repo", _REPO)
    hint = MESSAGES.pr.failed_check_log_hint.format(run_id="<run_id>")
    output = " ".join(result.output.split())
    assert result.exit_code == 1, result.output
    assert "devops gh run view --log-failed" in output
    assert hint in output
    assert not any(
        line.strip().startswith("Inspect failed job logs via: gh run view")
        for line in result.output.splitlines()
    )


def test_format_bucket_badge_uses_theme_roles() -> None:
    """`_format_bucket_badge` maps every check bucket to semantic theme role markup."""
    from devops_cli.commands.pr import _format_bucket_badge

    assert {
        bucket: _format_bucket_badge(bucket)
        for bucket in ("pass", "skipping", "pending", "cancel", "fail", "unread")
    } == {
        "pass": "[status.ok]✓ pass[/status.ok]",
        "skipping": "[muted]– skipping[/muted]",
        "pending": "[status.warn]● pending[/status.warn]",
        "cancel": "[bold][accent]⊘ cancel[/accent][/bold]",
        "fail": "[status.error]✗ fail[/status.error]",
        "unread": "[status.error]? unread[/status.error]",
    }


def _review_comment(
    comment_id: int,
    *,
    head: str,
    verdict: str,
    lens: str,
    created_at: str,
    updated_at: str,
    author: str = "reviewer-a",
) -> dict[str, Any]:
    from devops_cli.ai.personas import Persona
    from devops_cli.github.review_records import (
        ReviewRecord,
        ReviewVerdict,
        format_review_record_body,
    )
    from devops_cli.roadmap.stores.comment_registry import CommentJob, CommentKind, JobComment
    from devops_cli.roadmap.stores.job_comments import format_job_comment

    body = format_job_comment(
        JobComment(
            job=CommentJob.PR_REVIEW_RECORD,
            kind=CommentKind.STATE,
            key=head,
            body=format_review_record_body(
                head,
                [ReviewRecord(head=head, verdict=ReviewVerdict(verdict), lens=Persona(lens))],
            ),
        )
    )
    return {
        "id": comment_id,
        "body": body,
        "user": {"login": author},
        "author_association": "COLLABORATOR",
        "created_at": created_at,
        "updated_at": updated_at,
    }


def test_check_readiness_prints_defect_state_line_clear_and_open(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """`devops pr check-readiness` prints exactly one `Defect: ` line giving `clear` or `open` (#9907)."""
    clear_res = cli("pr", "check-readiness", "335", "--repo", _REPO)
    assert clear_res.exit_code == 0, clear_res.output
    clear_lines = [line for line in clear_res.output.splitlines() if line.startswith("Defect: ")]
    assert clear_lines == ["Defect: clear"]

    github.comments(
        _review_comment(
            1,
            head=_HEAD,
            verdict="defects",
            lens="qa",
            created_at="2026-12-14T10:00:00Z",
            updated_at="2026-12-14T10:00:00Z",
        )
    )
    open_res = cli("pr", "check-readiness", "335", "--repo", _REPO)
    assert open_res.exit_code == 1, open_res.output
    open_lines = [line for line in open_res.output.splitlines() if line.startswith("Defect: ")]
    assert open_lines == ["Defect: open"]
    assert _HEAD in open_res.output


def test_check_readiness_omits_defect_line_and_exits_one_when_records_unread(
    cli: Callable[..., Any], github: _GitHub
) -> None:
    """When review records cannot be read, `check-readiness` exits 1 with no `Defect: ` line (#9907)."""
    github.api.route(
        "GET",
        f"/repos/{_REPO}/issues/335/comments?per_page=100",
        github_json({"message": "Service Unavailable"}, status=503),
    )

    res = cli("pr", "check-readiness", "335", "--repo", _REPO)
    assert res.exit_code == 1, res.output
    defect_lines = [line for line in res.output.splitlines() if line.startswith("Defect: ")]
    assert defect_lines == []
    assert "503" in res.output
