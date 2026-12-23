"""Tests for `devops roadmap renovate-artifacts` (#8847)."""

from __future__ import annotations

from collections.abc import Sequence

import pytest
from typer.testing import CliRunner

from devops_cli.github.session import get_github_session
from devops_cli.main import app
from devops_cli.roadmap.intake.intake import NewCandidate
from devops_cli.roadmap.renovate_artifacts import (
    RENOVATE_ARTIFACTS_CHECK_NAME,
    RENOVATE_ARTIFACTS_MARKER,
    RENOVATE_BOT_LOGIN,
    CheckRunSummary,
    GitHubRenovateArtifactsClient,
    OpenIssueSummary,
    PullRequestSummary,
    build_candidate_title,
    extract_uv_lock_conflict,
    render_renovate_artifacts_report,
    run_renovate_artifacts,
)
from tests.support.fakes.github import GitHubApiFake, github_json

REPO = "example/devops-cli"
CONFLICT_OUTPUT = (
    "Updating uv.lock failed.\n"
    "× No solution found when resolving dependencies:\n"
    "╰─▶ Because package-a 2.0.0 depends on package-b 3.0.0 and your project depends on "
    "package-b 2.5.0, we can conclude that package-a 2.0.0 cannot be used."
)


class _FakeRenovateClient:
    def __init__(
        self,
        *,
        pulls: Sequence[PullRequestSummary],
        checks: dict[str, Sequence[CheckRunSummary]],
        comments: dict[int, list[str]] | None = None,
        issues: Sequence[OpenIssueSummary] = (),
    ) -> None:
        self._pulls = list(pulls)
        self._checks = checks
        self._comments: dict[int, list[str]] = {k: list(v) for k, v in (comments or {}).items()}
        self._issues = list(issues)
        self.posted_comments: list[tuple[int, str]] = []

    def list_open_pulls(self, repo: str) -> Sequence[PullRequestSummary]:
        assert repo == REPO
        return self._pulls

    def list_check_runs(self, repo: str, head_sha: str) -> Sequence[CheckRunSummary]:
        assert repo == REPO
        return self._checks.get(head_sha, ())

    def list_issue_comments(self, repo: str, pr_number: int) -> Sequence[str]:
        assert repo == REPO
        return self._comments.get(pr_number, [])

    def list_open_issues(self, repo: str) -> Sequence[OpenIssueSummary]:
        assert repo == REPO
        return self._issues

    def comment_on_pr(self, repo: str, pr_number: int, body: str) -> None:
        assert repo == REPO
        self.posted_comments.append((pr_number, body))
        self._comments.setdefault(pr_number, []).append(body)


def _pr(number: int, sha: str, author: str = RENOVATE_BOT_LOGIN) -> PullRequestSummary:
    return PullRequestSummary(
        number=number,
        title=f"chore(deps): update dependency #{number}",
        url=f"https://github.com/{REPO}/pull/{number}",
        author_login=author,
        head_sha=sha,
    )


def test_selects_only_bot_prs_with_failed_uv_lock_check_and_files_once() -> None:
    """Selects failing Renovate uv.lock PRs, extracts conflict, files one fix(deps) item, and is idempotent."""
    client = _FakeRenovateClient(
        pulls=[
            _pr(10, "sha-fail"),
            _pr(11, "sha-pass"),
            _pr(12, "sha-human", author="alice"),
            _pr(13, "sha-other-artifact"),
        ],
        checks={
            "sha-fail": [
                CheckRunSummary(
                    name=RENOVATE_ARTIFACTS_CHECK_NAME,
                    conclusion="failure",
                    output_text=CONFLICT_OUTPUT,
                )
            ],
            "sha-pass": [
                CheckRunSummary(
                    name=RENOVATE_ARTIFACTS_CHECK_NAME,
                    conclusion="success",
                    output_text="uv.lock updated",
                )
            ],
            "sha-human": [
                CheckRunSummary(
                    name=RENOVATE_ARTIFACTS_CHECK_NAME,
                    conclusion="failure",
                    output_text=CONFLICT_OUTPUT,
                )
            ],
            "sha-other-artifact": [
                CheckRunSummary(
                    name=RENOVATE_ARTIFACTS_CHECK_NAME,
                    conclusion="failure",
                    output_text="package-lock.json conflict",
                )
            ],
        },
    )
    filed: list[NewCandidate] = []

    def _filer(candidate: NewCandidate) -> str:
        filed.append(candidate)
        return f"https://github.com/{REPO}/issues/501"

    first = run_renovate_artifacts(REPO, client=client, intake_filer=_filer)
    assert (first.selected, first.filed, first.reused, first.skipped) == (1, 1, 0, 0)
    assert len(filed) == 1
    assert filed[0].title.startswith("fix(deps):")
    for token in (
        "package-a",
        "package-b",
        "2.0.0",
        "3.0.0",
        "Because package-a 2.0.0 depends on package-b 3.0.0",
    ):
        assert token in filed[0].body
    assert len(client.posted_comments) == 1
    assert client.posted_comments[0][0] == 10
    assert RENOVATE_ARTIFACTS_MARKER in client.posted_comments[0][1]
    assert "https://github.com/example/devops-cli/issues/501" in client.posted_comments[0][1]

    # Second run sees the hidden marker and changes nothing
    second = run_renovate_artifacts(REPO, client=client, intake_filer=_filer)
    assert (second.selected, second.filed, second.reused, second.skipped) == (1, 0, 0, 1)
    assert len(filed) == 1
    assert len(client.posted_comments) == 1


def test_reuses_existing_open_issue_for_same_package_pair() -> None:
    """When an open issue already names both conflicting packages, reuse and comment its URL."""
    existing_url = f"https://github.com/{REPO}/issues/321"
    client = _FakeRenovateClient(
        pulls=[_pr(20, "sha-20")],
        checks={
            "sha-20": [
                CheckRunSummary(
                    name=RENOVATE_ARTIFACTS_CHECK_NAME,
                    conclusion="failure",
                    output_text=CONFLICT_OUTPUT,
                )
            ]
        },
        issues=[
            OpenIssueSummary(
                number=321,
                title="fix(deps): resolve package_a and package.b conflict",
                body="Tracking uv.lock mismatch.",
                url=existing_url,
            )
        ],
    )
    filed: list[NewCandidate] = []
    report = run_renovate_artifacts(
        REPO, client=client, intake_filer=lambda c: filed.append(c) or ""
    )

    assert (report.selected, report.filed, report.reused, report.skipped) == (1, 0, 1, 0)
    assert filed == []
    assert len(client.posted_comments) == 1
    assert existing_url in client.posted_comments[0][1]
    assert RENOVATE_ARTIFACTS_MARKER in client.posted_comments[0][1]


def test_cli_dry_run_and_help(monkeypatch: pytest.MonkeyPatch) -> None:
    """`--dry-run` sends no writes and prints selected PR + packages; `--help` prints usage."""
    runner = CliRunner()
    help_res = runner.invoke(app, ["roadmap", "renovate-artifacts", "--help"])
    assert help_res.exit_code == 0, help_res.output
    assert "renovate-artifacts" in help_res.output

    client = _FakeRenovateClient(
        pulls=[_pr(30, "sha-30")],
        checks={
            "sha-30": [
                CheckRunSummary(
                    name=RENOVATE_ARTIFACTS_CHECK_NAME,
                    conclusion="failure",
                    output_text=CONFLICT_OUTPUT,
                )
            ]
        },
    )
    filed: list[NewCandidate] = []
    monkeypatch.setattr(
        "devops_cli.roadmap.renovate_artifacts.GitHubRenovateArtifactsClient",
        lambda *_a, **_kw: client,
    )
    res = runner.invoke(app, ["roadmap", "renovate-artifacts", "--repo", REPO, "--dry-run"])
    assert res.exit_code == 0, res.output
    assert "PR #30" in res.output
    assert "package-a" in res.output
    assert "package-b" in res.output
    assert "selected=1 filed=0" in res.output
    assert filed == []
    assert client.posted_comments == []


def test_extract_fallbacks_and_title_truncation() -> None:
    """Fallback package extraction and 60-char summary clamping behave deterministically."""
    c1 = extract_uv_lock_conflict("uv.lock error: foo==1.2.3 conflicts with bar==4.5.6")
    assert (c1.package_a, c1.version_a, c1.package_b, c1.version_b) == (
        "foo",
        "1.2.3",
        "bar",
        "4.5.6",
    )

    c2 = extract_uv_lock_conflict("uv.lock error: solo-pkg 9.0.1 failed")
    assert (c2.package_a, c2.package_b) == ("solo-pkg", "uv.lock")

    c3 = extract_uv_lock_conflict("uv.lock failed with opaque resolver message")
    assert (c3.package_a, c3.package_b) == ("uv.lock", "dependencies")

    long_conflict = extract_uv_lock_conflict(
        "Because very-long-package-name-alpha-component 1.0.0 depends on "
        "very-long-package-name-beta-component 2.0.0"
    )
    title = build_candidate_title(long_conflict)
    assert title.startswith("fix(deps): ")
    assert len(title.removeprefix("fix(deps): ")) <= 60

    rendered = render_renovate_artifacts_report(
        run_renovate_artifacts(
            REPO,
            client=_FakeRenovateClient(
                pulls=[_pr(40, "sha-40")],
                checks={
                    "sha-40": [
                        CheckRunSummary(
                            name=RENOVATE_ARTIFACTS_CHECK_NAME,
                            conclusion="failure",
                            output_text=CONFLICT_OUTPUT,
                        )
                    ]
                },
                issues=[
                    OpenIssueSummary(
                        number=99,
                        title="package-a vs package-b",
                        body="",
                        url=f"https://github.com/{REPO}/issues/99",
                    )
                ],
            ),
            dry_run=True,
        )
    )
    assert "dry_run_reuse" in rendered


def test_github_client_rest_adapter(github_api: GitHubApiFake) -> None:
    """`GitHubRenovateArtifactsClient` parses pulls, check runs, comments, issues, and posts comments."""
    github_api.route(
        "GET",
        "/repos/example/devops-cli/pulls?state=open&per_page=100",
        github_json(
            [
                {
                    "number": 7,
                    "title": "chore(deps): bump",
                    "html_url": "https://github.com/example/devops-cli/pull/7",
                    "user": {"login": RENOVATE_BOT_LOGIN},
                    "head": {"sha": "abc123"},
                }
            ]
        ),
    )
    github_api.route(
        "GET",
        "/repos/example/devops-cli/commits/abc123/check-runs?per_page=100",
        github_json(
            {
                "check_runs": [
                    {
                        "name": RENOVATE_ARTIFACTS_CHECK_NAME,
                        "conclusion": "failure",
                        "output": {"title": "uv.lock", "summary": CONFLICT_OUTPUT, "text": ""},
                    }
                ]
            }
        ),
    )
    github_api.route(
        "GET",
        "/repos/example/devops-cli/issues/7/comments?per_page=100",
        github_json([{"body": "hello"}]),
    )
    github_api.route(
        "GET",
        "/repos/example/devops-cli/issues?state=open&per_page=100",
        github_json(
            [
                {"number": 7, "title": "PR item", "pull_request": {}},
                {
                    "number": 8,
                    "title": "Real issue",
                    "body": "body",
                    "html_url": "https://github.com/example/devops-cli/issues/8",
                },
            ]
        ),
    )
    github_api.route(
        "POST",
        "/repos/example/devops-cli/issues/7/comments",
        github_json({"id": 1}, status=201),
    )

    client = GitHubRenovateArtifactsClient(session=get_github_session())
    pulls = client.list_open_pulls(REPO)
    assert len(pulls) == 1
    assert pulls[0].number == 7
    checks = client.list_check_runs(REPO, "abc123")
    assert len(checks) == 1
    assert "uv.lock" in checks[0].output_text
    assert client.list_issue_comments(REPO, 7) == ["hello"]
    issues = client.list_open_issues(REPO)
    assert len(issues) == 1
    assert issues[0].number == 8
    client.comment_on_pr(REPO, 7, "linked")


def test_github_client_defaults_to_gh_api(github_api: GitHubApiFake, process_fake: object) -> None:
    """The default client reads and posts via `gh api`, so no `httpx2` request is sent (#11148)."""
    import json

    from devops_cli.exceptions.git import GitHubOperationError
    from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

    assert isinstance(process_fake, ProcessFake)

    def _http_ok(body: object) -> str:
        return "HTTP/2.0 200 OK\r\nContent-Type: application/json\r\n\r\n" + json.dumps(body)

    def answer(call: ProcessCall) -> ProcessAnswer:
        endpoint = call.argv[-1]
        if endpoint == "repos/example/devops-cli/pulls?state=open&per_page=100":
            return ProcessAnswer(
                stdout=_http_ok(
                    [
                        {
                            "number": 7,
                            "title": "chore(deps): bump",
                            "html_url": "https://github.com/example/devops-cli/pull/7",
                            "user": {"login": RENOVATE_BOT_LOGIN},
                            "head": {"sha": "abc123"},
                        }
                    ]
                )
            )
        if endpoint == "repos/example/devops-cli/issues/7/comments":
            return ProcessAnswer(stdout='{"id": 1}')
        return ProcessAnswer(returncode=1, stderr="gh: Bad Gateway (HTTP 502)")

    process_fake.answer(("gh", "api"), answer)
    client = GitHubRenovateArtifactsClient()
    pulls = client.list_open_pulls(REPO)
    assert len(pulls) == 1
    assert pulls[0].number == 7
    client.comment_on_pr(REPO, 7, "linked")
    assert github_api.requested == []
    with pytest.raises(GitHubOperationError, match="HTTP 502"):
        client.list_issue_comments(REPO, 7)
