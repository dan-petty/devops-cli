"""Tests for the GitHub client: the typed pull request, comparison, file, repository and issue
comment calls it makes through the GitHub session, and the gh label client (#891)."""

from __future__ import annotations

import base64
import json
import subprocess
import time
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

import httpx2
import pytest

from devops_cli.config.constants import CONST_GH_CLI, CONST_GITHUB_DIFF_MEDIA_TYPE
from devops_cli.exceptions.git import (
    GitHubNotFoundError,
    GitHubOperationError,
    GitHubUnauthenticatedError,
    GitHubUnreadError,
)
from devops_cli.github.client import (
    CommitRef,
    CompareFiles,
    GhCliClient,
    IssueComment,
    PullRequest,
    PullRequestFile,
    RepoInfo,
)
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.github.session import get_github_session
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import (
    API,
    github_json,
    github_redirect,
    github_text,
    pull_request_file_payload,
    quota_headers,
)
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.github_identity import faked_children, token_seen
from tests.support.paths import FIXTURES

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.support.fakes.dns import DnsFake
    from tests.support.fakes.github import GitHubApiFake

_RECORDED = json.loads(
    (FIXTURES / "github" / "hello_world_pull_request.json").read_text(encoding="utf-8")
)
_REPOSITORIES = json.loads(
    (FIXTURES / "github" / "hello_world_repositories.json").read_text(encoding="utf-8")
)
_PULL = "/repos/octocat/Hello-World/pulls/158"
_BASE_SHA = "7fd1a60b01f91b314f59955a4e4d4e80d8edf11d"
_HEAD_SHA = "ec18ca7bca5202d8e139a58b25757dc161255245"
_README = _RECORDED["readme_contents"]
_README_AT_BASE = f"/repos/octocat/Hello-World/contents/README?ref={_BASE_SHA}"
_COMPARE = f"/repos/octocat/Hello-World/compare/{_BASE_SHA}...{_HEAD_SHA}?per_page=1"
_BRANCH_COMPARE = f"/repos/octocat/Hello-World/compare/master...{_HEAD_SHA}?per_page=1"
_ORG_REPOS = "/orgs/octocat/repos?type=all&per_page=100"
_USER_OWNED_REPOS = "/user/repos?affiliation=owner&visibility=all&per_page=100"


def _client() -> Any:
    """The client of the process's GitHub session, as every caller reaches it."""
    return get_github_session().client


def _carried(api: GitHubApiFake) -> set[str]:
    """The authorization every request the fake received carried."""
    return {request.headers["authorization"] for request in api.sent}


def test_repo_info_model() -> None:
    """Verify RepoInfo Pydantic model initialization."""
    info = RepoInfo(
        name="test",
        full_name="org/test",
        ssh_url="git@github.com:org/test.git",
        clone_url="https://github.com/org/test.git",
        private=True,
        fork=False,
        archived=False,
    )
    assert info.name == "test"
    assert info.private is True


def test_the_client_is_the_sessions_own_and_is_built_once() -> None:
    """The session builds one client from itself, so every caller shares its identity."""
    session = get_github_session()
    assert session.client is session.client


def test_a_pull_request_is_read_with_its_title_and_both_commits(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """The recorded pull request has a title, a base in octocat/Hello-World and a head whose
    repository GitHub reports as null, since the fork it came from was deleted: that head has no
    repository rather than a wrong one."""
    github_api.route("GET", _PULL, github_json(_RECORDED["pull_request"]))
    pull = _client().get_pull("octocat/Hello-World", 158)
    assert (pull, github_api.requested, _carried(github_api)) == (
        PullRequest(
            title="Update and rename README to README.md. Also Added Bolding",
            head=CommitRef(sha=_HEAD_SHA, ref="master", repository=None),
            base=CommitRef(sha=_BASE_SHA, ref="master", repository="octocat/Hello-World"),
            merged=False,
            merge_commit_sha="2dbdae14e38b9d2c362bd6e61dc3ce15f5661783",
        ),
        [f"GET https://api.github.com{_PULL}"],
        {f"token {pin_github_session}"},
    )


def test_get_pull_returns_labels_of_the_pull_request(github_api: GitHubApiFake) -> None:
    payload = dict(_RECORDED["pull_request"]) | {
        "labels": [{"name": "type/docs"}, {"name": "scope/spec"}]
    }
    github_api.route("GET", _PULL, github_json(payload))
    pull = _client().get_pull("octocat/Hello-World", 158)
    assert pull.labels == ("type/docs", "scope/spec")


def test_a_pull_request_that_lacks_a_title_is_unread(github_api: GitHubApiFake) -> None:
    """An answer that is no pull request raises the unread error, naming the path."""
    github_api.route("GET", _PULL, github_json({"number": 158}))
    with pytest.raises(GitHubUnreadError) as raised:
        _client().get_pull("octocat/Hello-World", 158)
    assert raised.value.details["path"] == _PULL


def test_a_missing_pull_request_raises_the_not_found_error(github_api: GitHubApiFake) -> None:
    """GitHub's 404 for a pull request is the not-found error, not an empty pull request."""
    with pytest.raises(GitHubNotFoundError) as raised:
        _client().get_pull("octocat/Hello-World", 9999)
    assert raised.value.error_code == "GITHUB_NOT_FOUND"
    assert github_api.requested == [
        "GET https://api.github.com/repos/octocat/Hello-World/pulls/9999"
    ]


def test_a_repository_name_is_encoded_in_the_request(github_api: GitHubApiFake) -> None:
    """A character that is no part of a path stays inside the repository segment, so the name
    cannot end the path or start a query."""
    github_api.route(
        "GET", "/repos/octocat/Hello%23World/pulls/158", github_json(_RECORDED["pull_request"])
    )
    _client().get_pull("octocat/Hello#World", 158)
    assert github_api.requested == [
        "GET https://api.github.com/repos/octocat/Hello%23World/pulls/158"
    ]


def test_the_files_of_a_comparison_come_with_its_merge_base(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """The recorded compare of the base branch and the head commit lists both files and names
    the commit GitHub compared from, in one request with the token of the session."""
    github_api.route("GET", _BRANCH_COMPARE, github_json(_RECORDED["branch_comparison"]))
    compared = _client().get_compare_files("octocat/Hello-World", "master", _HEAD_SHA)
    assert (compared, github_api.requested, _carried(github_api)) == (
        CompareFiles(
            files=[
                PullRequestFile(filename="README", status="removed", additions=0, changes=1),
                PullRequestFile(filename="README.md", status="added", additions=1, changes=1),
            ],
            truncated=False,
            merge_base=_BASE_SHA,
        ),
        [f"GET https://api.github.com{_BRANCH_COMPARE}"],
        {f"token {pin_github_session}"},
    )


def test_a_renamed_file_names_its_previous_path(github_api: GitHubApiFake) -> None:
    """GitHub sends `previous_filename` for a renamed file only."""
    recorded = _RECORDED["branch_comparison"]
    renamed = {**recorded["files"][1], "status": "renamed", "previous_filename": "README"}
    github_api.route("GET", _BRANCH_COMPARE, github_json({**recorded, "files": [renamed]}))
    assert _client().get_compare_files("octocat/Hello-World", "master", _HEAD_SHA).files == [
        PullRequestFile(
            filename="README.md",
            status="renamed",
            previous_filename="README",
            additions=1,
            changes=1,
        )
    ]


def test_a_comparison_with_a_malformed_file_is_unread(github_api: GitHubApiFake) -> None:
    """A file without a status raises the unread error, so no list that misses it is returned."""
    recorded = _RECORDED["branch_comparison"]
    github_api.route(
        "GET", _BRANCH_COMPARE, github_json({**recorded, "files": [{"filename": "README"}]})
    )
    with pytest.raises(GitHubUnreadError) as raised:
        _client().get_compare_files("octocat/Hello-World", "master", _HEAD_SHA)
    assert raised.value.details["path"] == _BRANCH_COMPARE


def test_a_file_is_read_as_the_text_of_its_contents(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """The contents endpoint is asked for the file at the commit, and its base64 is decoded."""
    github_api.route("GET", _README_AT_BASE, github_json(_README))
    text = _client().get_file_at("octocat/Hello-World", "README", _BASE_SHA)
    assert (text, github_api.requested, _carried(github_api)) == (
        "Hello World!\n",
        [f"GET https://api.github.com{_README_AT_BASE}"],
        {f"token {pin_github_session}"},
    )


def test_a_path_and_a_ref_are_encoded_in_the_request(github_api: GitHubApiFake) -> None:
    """A space in a path and a slash in a ref reach GitHub as one path and one ref."""
    github_api.route(
        "GET",
        "/repos/octocat/Hello-World/contents/docs/a%20b%23c.md?ref=feature%2Fx",
        github_json({**_README, "path": "docs/a b#c.md"}),
    )
    _client().get_file_at("octocat/Hello-World", "docs/a b#c.md", "feature/x")
    assert github_api.requested == [
        "GET https://api.github.com/repos/octocat/Hello-World/contents/docs/a%20b%23c.md"
        "?ref=feature%2Fx"
    ]


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(github_json(_RECORDED["missing_contents"], status=404), id="no-such-file"),
        pytest.param(github_json([{**_README, "type": "dir"}]), id="a-directory"),
        pytest.param(github_json({**_README, "type": "symlink"}), id="a-symlink"),
        pytest.param(github_json({**_README, "content": "", "encoding": "none"}), id="over-1-mb"),
        pytest.param(
            github_json({**_README, "content": base64.b64encode(b"\xff\xfe\x00").decode()}),
            id="not-utf-8",
        ),
    ],
)
def test_a_file_that_is_absent_binary_or_too_large_is_none(
    github_api: GitHubApiFake, answer: httpx2.Response
) -> None:
    """GitHub's 404, a directory listing, a link, a file over 1 MB (which comes without its
    content) and bytes that are not UTF-8 read as no text, as before."""
    github_api.route("GET", _README_AT_BASE, answer)
    assert _client().get_file_at("octocat/Hello-World", "README", _BASE_SHA) is None


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        pytest.param(
            github_json({"message": "Server Error"}, status=500), GitHubUnreadError, id="500"
        ),
        pytest.param(
            github_json({"message": "Bad credentials"}, status=401),
            GitHubUnauthenticatedError,
            id="401",
        ),
        pytest.param(
            github_json({**_README, "content": "SGVsbG8"}), GitHubUnreadError, id="base64"
        ),
        pytest.param(github_json("README"), GitHubUnreadError, id="not-a-file"),
    ],
)
def test_a_file_that_could_not_be_read_raises_instead_of_reading_as_absent(
    github_api: GitHubApiFake, answer: httpx2.Response, error: type[Exception]
) -> None:
    """A 500 that outlasts the retries, a refused token and a body that is no file raise the
    session's error: a failed read never looks like a file that is not there."""
    github_api.route("GET", _README_AT_BASE, answer)
    with pytest.raises(error) as raised:
        _client().get_file_at("octocat/Hello-World", "README", _BASE_SHA)
    assert str(raised.value) != "" or getattr(raised.value, "error_code", None) is not None


def test_the_compare_files_are_read_with_the_limit_flag(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """The compare answer's files are the files of the two commits, and an answer that holds
    GitHub's limit of 300 files is a possibly truncated list."""
    two = [pull_request_file_payload("README"), pull_request_file_payload("README.md", "added")]
    at_the_limit = [pull_request_file_payload(f"docs/{number}.md") for number in range(300)]
    merge_base = {"merge_base_commit": {"sha": _BASE_SHA}}
    github_api.route(
        "GET",
        _COMPARE,
        github_json({**merge_base, "files": two}),
        github_json({**merge_base, "files": at_the_limit}),
    )
    whole = _client().get_compare_files("octocat/Hello-World", _BASE_SHA, _HEAD_SHA)
    capped = _client().get_compare_files("octocat/Hello-World", _BASE_SHA, _HEAD_SHA)
    assert (whole.files, whole.truncated, capped.truncated, len(capped.files)) == (
        [
            PullRequestFile(filename="README", status="modified", additions=1, changes=1),
            PullRequestFile(filename="README.md", status="added", additions=1, changes=1),
        ],
        False,
        True,
        300,
    )
    assert (github_api.requested, _carried(github_api)) == (
        [f"GET https://api.github.com{_COMPARE}"] * 2,
        {f"token {pin_github_session}"},
    )


def test_a_compare_answer_with_no_files_is_unread(github_api: GitHubApiFake) -> None:
    """The recorded comparison was cut to its merge base and holds no `files`. Such an answer is
    no answer, and not an empty diff that reads as clean (#2530)."""
    github_api.route("GET", _COMPARE, github_json(_RECORDED["comparison"]))
    with pytest.raises(GitHubUnreadError, match=r"compare/.* 1 invalid field"):
        _client().get_compare_files("octocat/Hello-World", _BASE_SHA, _HEAD_SHA)


def test_a_comparison_github_does_not_find_raises_the_not_found_error(
    github_api: GitHubApiFake,
) -> None:
    """GitHub's 404 for two commits it cannot compare is the not-found error, not an empty
    list of files."""
    with pytest.raises(GitHubNotFoundError) as raised:
        _client().get_compare_files("octocat/Hello-World", _BASE_SHA, "unknown")
    assert raised.value.error_code == "GITHUB_NOT_FOUND"


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        pytest.param(
            github_json({"message": "Server Error"}, status=502), GitHubUnreadError, id="502"
        ),
        pytest.param(
            github_json({"status": "ahead", "files": []}), GitHubUnreadError, id="no-merge-base"
        ),
    ],
)
def test_a_comparison_that_could_not_be_read_raises(
    github_api: GitHubApiFake, answer: httpx2.Response, error: type[Exception]
) -> None:
    """A 5xx that outlasts the retries, or a comparison without its merge base, is unread."""
    github_api.route("GET", _COMPARE, answer)
    with pytest.raises(error) as raised:
        _client().get_compare_files("octocat/Hello-World", _BASE_SHA, _HEAD_SHA)
    assert str(raised.value) != "" or getattr(raised.value, "error_code", None) is not None


def _listed_repositories() -> list[RepoInfo]:
    """The repositories of the recorded listing as the client reports them."""
    return [
        RepoInfo(
            name=repo["name"],
            full_name=repo["full_name"],
            ssh_url=repo["ssh_url"],
            clone_url=repo["clone_url"],
            private=repo["private"],
            fork=repo["fork"],
            archived=repo["archived"],
        )
        for repo in _REPOSITORIES["repositories"]
    ]


def test_the_repositories_of_an_organization_leave_out_forks_by_default(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """`GET /orgs/{org}/repos` lists every repository; the fork is left out unless asked for."""
    github_api.route("GET", _ORG_REPOS, github_json(_REPOSITORIES["repositories"]))
    client = _client()
    without_forks = client.get_org_repos("octocat")
    with_forks = client.get_org_repos("octocat", include_forks=True)
    everything = _listed_repositories()
    assert (without_forks, with_forks, github_api.requested, _carried(github_api)) == (
        [repo for repo in everything if not repo.fork],
        everything,
        [f"GET https://api.github.com{_ORG_REPOS}"] * 2,
        {f"token {pin_github_session}"},
    )


def test_an_organization_name_is_encoded_in_the_request(github_api: GitHubApiFake) -> None:
    """A slash or a query mark in the name stays inside the organization segment, so the name
    cannot reach another endpoint."""
    listing = "/orgs/a%2Fb%3Fc/repos?type=all&per_page=100"
    github_api.route("GET", listing, github_json([]))
    _client().get_org_repos("a/b?c")
    assert github_api.requested == [f"GET https://api.github.com{listing}"]


def test_a_public_listing_asks_for_public_repositories_only(github_api: GitHubApiFake) -> None:
    """Without private repositories the request names the public type, and a private one that
    still comes back is dropped."""
    private = {**_REPOSITORIES["repositories"][0], "name": "secret", "private": True}
    github_api.route(
        "GET",
        "/orgs/octocat/repos?type=public&per_page=100",
        github_json([private, *_REPOSITORIES["repositories"]]),
    )
    names = [repo.name for repo in _client().get_org_repos("octocat", include_private=False)]
    assert names == ["Hello-World", "Spoon-Knife"]


def test_archived_repositories_can_be_left_out(github_api: GitHubApiFake) -> None:
    """GitHub's `archived` flag decides which repositories `include_archived=False` drops."""
    archived = {**_REPOSITORIES["repositories"][2], "archived": True}
    github_api.route("GET", _ORG_REPOS, github_json([*_REPOSITORIES["repositories"][:2], archived]))
    names = [repo.name for repo in _client().get_org_repos("octocat", include_archived=False)]
    assert names == ["Hello-World"]


def test_the_account_of_the_session_lists_the_repositories_it_owns_when_it_is_no_organization(
    github_api: GitHubApiFake,
) -> None:
    """GitHub answers 404 for `/orgs/octocat/repos` since octocat is a user. When that user is the
    session's login, its owned repositories are listed instead, as `/user/repos`."""
    github_api.route("GET", "/user", github_json({"login": "octocat"}))
    github_api.route("GET", _USER_OWNED_REPOS, github_json(_REPOSITORIES["repositories"]))
    repos = _client().get_org_repos("octocat")
    assert ([repo.name for repo in repos], github_api.requested) == (
        ["Hello-World", "Spoon-Knife"],
        [
            f"GET https://api.github.com{_ORG_REPOS}",
            "GET https://api.github.com/user",
            f"GET https://api.github.com{_USER_OWNED_REPOS}",
        ],
    )


def test_another_account_that_is_no_organization_raises_the_not_found_error(
    github_api: GitHubApiFake,
) -> None:
    """A name that is not an organization and not the session's login is not listed from
    `/user/repos`: that listing would be the session's own repositories."""
    github_api.route("GET", "/user", github_json({"login": "somebody-else"}))
    with pytest.raises(GitHubNotFoundError) as raised:
        _client().get_org_repos("octocat")
    assert raised.value.error_code == "GITHUB_NOT_FOUND"
    assert "GET https://api.github.com" + _USER_OWNED_REPOS not in github_api.requested


def test_a_public_listing_of_the_sessions_own_account_asks_for_public_repositories(
    github_api: GitHubApiFake,
) -> None:
    """The fallback keeps the visibility the caller asked for."""
    github_api.route("GET", "/user", github_json({"login": "octocat"}))
    github_api.route(
        "GET",
        "/user/repos?affiliation=owner&visibility=public&per_page=100",
        github_json(_REPOSITORIES["repositories"]),
    )
    repos = _client().get_org_repos("octocat", include_private=False)
    assert [repo.name for repo in repos] == ["Hello-World", "Spoon-Knife"]


def test_an_issue_comment_is_posted_once_with_the_text_as_its_body(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """One `POST /repos/{repo}/issues/{n}/comments` carries the text as JSON, with the token."""
    github_api.route(
        "POST", "/repos/octocat/Hello-World/issues/158/comments", github_json({"id": 1}, status=201)
    )
    _client().create_issue_comment("octocat/Hello-World", 158, "Looks fine.")
    assert [
        (f"{request.method} {request.url.path}", json.loads(request.content))
        for request in github_api.sent
    ] == [("POST /repos/octocat/Hello-World/issues/158/comments", {"body": "Looks fine."})]
    assert _carried(github_api) == {f"token {pin_github_session}"}


def test_each_comment_of_an_issue_gives_its_page_as_its_url(github_api: GitHubApiFake) -> None:
    """GitHub gives each issue comment its API address as `url` and its page as `html_url`. The
    client comment keeps the page and gives it as `url`, as the store comment does. Thus the
    job-comment writer reads a page from both records (#9663)."""
    pages = [f"https://github.com/octocat/Hello-World/issues/2#issuecomment-{n}" for n in (1, 2)]
    github_api.route(
        "GET",
        "/repos/octocat/Hello-World/issues/2/comments?per_page=100",
        github_json(
            [
                {
                    "id": n,
                    "body": f"comment {n}",
                    "user": {"login": "octocat"},
                    "url": f"{API}/repos/octocat/Hello-World/issues/comments/{n}",
                    "html_url": page,
                }
                for n, page in enumerate(pages, start=1)
            ]
        ),
    )

    comments = _client().list_issue_comments("octocat/Hello-World", 2)

    assert [(comment.html_url, comment.url) for comment in comments] == [
        (page, page) for page in pages
    ]


def test_an_issue_comment_with_no_page_gives_no_url() -> None:
    """A comment that the step target builds after its own post holds no page. A payload with the
    API address `url` and no `html_url` holds no page either. Thus `url` is always the page and
    never the API address (#9663)."""
    built = IssueComment(id=7, body="Step 1 passed.", author="octocat")
    read = IssueComment.model_validate(
        {
            "id": 8,
            "body": "x",
            "user": {"login": "octocat"},
            "url": f"{API}/repos/octocat/Hello-World/issues/comments/8",
        }
    )

    assert (built.html_url, built.url, read.html_url, read.url) == (None, None, None, None)


@pytest.mark.parametrize(
    ("answer", "assignable"),
    [
        pytest.param(httpx2.Response(204), True, id="204"),
        pytest.param(github_json({"message": "Not Found"}, status=404), False, id="404"),
    ],
)
def test_a_login_can_be_assigned_only_when_github_answers_204(
    github_api: GitHubApiFake, pin_github_session: str, answer: Any, assignable: bool
) -> None:
    """`can_be_assigned` sends one `GET /repos/{repo}/assignees/{login}` ("Check if a user can be
    assigned"): GitHub answers 204 for a login that it can assign, and 404 for one that it cannot
    (#9469)."""
    github_api.route("GET", "/repos/octocat/Hello-World/assignees/octocat", answer)

    assert _client().can_be_assigned("octocat/Hello-World", "octocat") is assignable
    assert [f"{request.method} {request.url.path}" for request in github_api.sent] == [
        "GET /repos/octocat/Hello-World/assignees/octocat"
    ]
    assert _carried(github_api) == {f"token {pin_github_session}"}


def test_assignees_are_added_to_an_issue_in_one_post(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """`add_assignees` sends one `POST /repos/{repo}/issues/{n}/assignees` ("Add assignees to an
    issue") with the logins, and GitHub keeps the assignees that the issue has (#9613)."""
    github_api.route(
        "POST",
        "/repos/octocat/Hello-World/issues/158/assignees",
        github_json({"number": 158}, status=201),
    )

    _client().add_assignees("octocat/Hello-World", 158, ["octocat"])

    assert [
        (f"{request.method} {request.url.path}", json.loads(request.content))
        for request in github_api.sent
    ] == [("POST /repos/octocat/Hello-World/issues/158/assignees", {"assignees": ["octocat"]})]
    assert _carried(github_api) == {f"token {pin_github_session}"}


def test_get_pr_diff_normal_and_redirect(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """The diff is one session request, and a moved repository's redirect is followed with the
    session's token and the diff media type."""
    github_api.route(
        "GET",
        "/repos/octo/repo/pulls/42",
        github_text("diff --git a/foo b/foo\n+line", media_type=CONST_GITHUB_DIFF_MEDIA_TYPE),
    )
    github_api.route("GET", "/repos/octo/moved/pulls/7", github_redirect("/repositories/1/pulls/7"))
    github_api.route(
        "GET",
        "/repositories/1/pulls/7",
        github_text(
            "diff --git a/redirected b/redirected", media_type=CONST_GITHUB_DIFF_MEDIA_TYPE
        ),
    )
    client = _client()
    diffs = (client.get_pr_diff("octo/repo", 42), client.get_pr_diff("octo/moved", 7))
    carried = {(r.headers["accept"], r.headers["authorization"]) for r in github_api.sent}
    assert (diffs, github_api.requested, carried) == (
        ("diff --git a/foo b/foo\n+line", "diff --git a/redirected b/redirected"),
        [
            "GET https://api.github.com/repos/octo/repo/pulls/42",
            "GET https://api.github.com/repos/octo/moved/pulls/7",
            "GET https://api.github.com/repositories/1/pulls/7",
        ],
        {(CONST_GITHUB_DIFF_MEDIA_TYPE, f"token {pin_github_session}")},
    )


def test_the_compare_diff_is_read_as_text(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """The diff of two commits is one session request to the compare endpoint, with the diff
    media type: the diff of `head` since its merge base with `base`."""
    github_api.route(
        "GET",
        "/repos/octo/repo/compare/merge789...abc123",
        github_text("diff --git a/foo b/foo\n+line", media_type=CONST_GITHUB_DIFF_MEDIA_TYPE),
    )
    diff = _client().get_compare_diff("octo/repo", "merge789", "abc123")
    carried = {(r.headers["accept"], r.headers["authorization"]) for r in github_api.sent}
    assert (diff, github_api.requested, carried) == (
        "diff --git a/foo b/foo\n+line",
        ["GET https://api.github.com/repos/octo/repo/compare/merge789...abc123"],
        {(CONST_GITHUB_DIFF_MEDIA_TYPE, f"token {pin_github_session}")},
    )


def test_get_pr_diff_empty_diff_returns_empty_string(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """A pull request with no changes returns an empty string, not an unread error (#1907)."""
    github_api.route(
        "GET",
        "/repos/octo/repo/pulls/42",
        github_text("", media_type=CONST_GITHUB_DIFF_MEDIA_TYPE),
    )
    assert _client().get_pr_diff("octo/repo", 42) == ""


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(httpx2.Response(200, content=b"diff --git a/f b/f"), id="no-content-type"),
        pytest.param(github_json({"number": 42}), id="json"),
    ],
)
@pytest.mark.parametrize(
    ("path", "read"),
    [
        pytest.param(
            "/repos/octo/repo/pulls/42", lambda client: client.get_pr_diff("octo/repo", 42), id="pr"
        ),
        pytest.param(
            "/repos/octo/repo/compare/merge789...abc123",
            lambda client: client.get_compare_diff("octo/repo", "merge789", "abc123"),
            id="compare",
        ),
    ],
)
def test_an_answer_that_is_no_diff_raises_the_unread_error(
    github_api: GitHubApiFake,
    pin_github_session: str,
    answer: httpx2.Response,
    path: str,
    read: Callable[[Any], str],
) -> None:
    """A diff GitHub did not send as text is unread, not an empty or stringified diff."""
    github_api.route("GET", path, answer)
    with pytest.raises(GitHubUnreadError) as raised:
        read(_client())
    assert raised.value.details["path"] == path


def test_get_compare_diff_reads_the_three_dot_compare_of_the_base_branch_in_the_diff_media_type(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """The diff of a head since its merge base with the base branch is one request to the compare
    endpoint in the diff media type, and not a read of the pulls endpoint (#5388)."""
    head = "a" * 40
    github_api.route(
        "GET",
        f"/repos/octo/repo/compare/main...{head}",
        github_text("diff --git a/foo b/foo\n+line", media_type=CONST_GITHUB_DIFF_MEDIA_TYPE),
    )

    diff = _client().get_compare_diff("octo/repo", "main", head)

    accepts = {request.headers["accept"] for request in github_api.sent}
    assert (diff, github_api.requested, accepts) == (
        "diff --git a/foo b/foo\n+line",
        [f"GET https://api.github.com/repos/octo/repo/compare/main...{head}"],
        {CONST_GITHUB_DIFF_MEDIA_TYPE},
    )


@pytest.fixture
def gh_process(process_fake: ProcessFake, clock: ClockFake) -> ProcessFake:
    """A process fake answering rate limit checks with fresh quota."""
    fresh_quota = {"limit": 5000, "remaining": 5000, "reset": time.time() + 60}
    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(
            returncode=0,
            stdout=json.dumps({"resources": {"core": fresh_quota, "graphql": fresh_quota}}),
        ),
    )
    return process_fake


def _scripted_gh(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    """Answer `gh auth token` with token A, `gh api rate_limit` with a fresh quota, the rest empty."""
    fresh_quota = {"limit": 5000, "remaining": 5000, "reset": time.time() + 60}
    answers = {
        ("auth", "token"): "A\n",
        ("api", "rate_limit"): json.dumps(
            {"resources": {"core": fresh_quota, "graphql": fresh_quota}}
        ),
    }
    return subprocess.CompletedProcess(cmd, 0, stdout=answers.get(tuple(cmd[1:3]), "[]"), stderr="")


def test_one_identity_reaches_the_pr_diff_gh_and_the_quota_refresh(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    dns: DnsFake,
    pin_github_session: str,
) -> None:
    """The PR diff, two run_gh calls and the quota refresh all act as token A from `gh auth token`."""
    from devops_cli.core.process import reset_github_token
    from devops_cli.github.rate_limiter import run_gh
    from devops_cli.github.session import get_github_session
    from devops_cli.http.entry import install_transport, remove_transport
    from tests.support.fakes.github import GitHubApiFake

    dns.answer_every_name()
    api = GitHubApiFake()
    install_transport(api.transport)
    request.addfinalizer(remove_transport)
    reset_github_token()
    monkeypatch.setenv("GITHUB_TOKEN", "C")
    api.route(
        "GET",
        "https://api.github.com/repos/octo/repo/pulls/42",
        github_text("diff --git a/f b/f", media_type=CONST_GITHUB_DIFF_MEDIA_TYPE),
    )
    children: list[tuple[list[str], str | None, str | None]] = []

    def gh(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        env = kwargs["env"]
        if cmd[0] == CONST_GH_CLI:
            children.append((cmd[1:3], token_seen(env), env.get("GITHUB_TOKEN")))
        return _scripted_gh(cmd, **kwargs)

    with faked_children(side_effect=gh):
        diff = get_github_session().client.get_pr_diff("octo/repo", 42)
        run_gh(["issue", "list"])
        run_gh(["label", "list"])
    github_requests = [sent for sent in api.sent if sent.url.host == "api.github.com"]
    assert (diff, [sent.headers["authorization"] for sent in github_requests], children) == (
        "diff --git a/f b/f",
        ["token A"],
        [
            (["auth", "token"], None, "C"),
            (["api", "rate_limit"], "A", None),
            (["issue", "list"], "A", None),
            (["label", "list"], "A", None),
        ],
    )


def test_gh_cli_client_labels(gh_process: ProcessFake) -> None:
    """Verify GhCliClient label listing, creation, and editing commands."""
    client = GhCliClient(default_repo="owner/my-repo")
    gh_process.answer(
        ["gh", "label", "list"],
        ProcessAnswer(stdout='[{"name": "bug", "color": "d73a4a", "description": "Bug fix"}]'),
    )
    gh_process.answer(["gh", "label", "create"], ProcessAnswer(stdout=""))
    gh_process.answer(["gh", "label", "edit"], ProcessAnswer(stdout=""))

    labels = client.get_labels("owner/my-repo")
    assert len(labels) == 1
    assert labels[0]["name"] == "bug"
    assert gh_process.calls[-1].argv[:4] == ("gh", "label", "list", "--json")

    client.create_label("owner/my-repo", "feature", "#0e8a16", "New feature")
    create_cmd = gh_process.calls[-1].argv
    assert create_cmd[:4] == ("gh", "label", "create", "feature")
    assert "--color" in create_cmd
    assert "0e8a16" in create_cmd

    client.edit_label("owner/my-repo", "feature", "0075ca", "Updated desc")
    edit_cmd = gh_process.calls[-1].argv
    assert edit_cmd[:4] == ("gh", "label", "edit", "feature")
    assert "0075ca" in edit_cmd


def test_gh_cli_client_label_failures_raise(gh_process: ProcessFake) -> None:
    """A failed `gh label` call raises instead of reading as no labels or as done (#961).

    `get_labels` returned [] on any failure, so `labels sync` set out to create every label,
    and `create_label` and `edit_label` dropped the result, so their failures went unseen.
    """
    from devops_cli.exceptions.git import GitHubOperationError

    client = GhCliClient(default_repo="o/r")
    gh_process.answer(
        ["gh", "label"], ProcessAnswer(returncode=1, stdout="", stderr="not logged in")
    )
    calls = [
        lambda: client.get_labels("o/r"),
        lambda: client.create_label("o/r", "x", "000000"),
        lambda: client.edit_label("o/r", "x", "000000"),
    ]
    raised: list[str] = []
    for call in calls:
        with pytest.raises(GitHubOperationError) as error:
            call()
        raised.append(str(error.value))
    assert all("not logged in" in message for message in raised)


def test_gh_cli_client_lists_every_label(gh_process: ProcessFake) -> None:
    """`gh label list` stops at 30 labels unless told otherwise; .github/labels.yml has 31."""
    gh_process.answer(["gh", "label", "list"], ProcessAnswer(returncode=0, stdout="[]"))
    GhCliClient(default_repo="o/r").get_labels("o/r")
    argv = gh_process.calls[-1].argv
    # Without --limit, gh lists 30.
    assert (int(argv[argv.index("--limit") + 1]) if "--limit" in argv else 30) > 30


def test_parse_paginated_json() -> None:
    """Verify parse_paginated_json handles empty strings, lists, dicts, and concatenated arrays."""
    from devops_cli.github.client import parse_paginated_json

    assert parse_paginated_json("") == []
    assert parse_paginated_json("   ") == []
    assert parse_paginated_json("not json") == []
    assert parse_paginated_json('[{"id": 1}]') == [{"id": 1}]
    assert parse_paginated_json('{"id": 2}') == [{"id": 2}]
    concatenated = '[{"id": 1}, {"id": 2}]\n[{"id": 3}]'
    assert parse_paginated_json(concatenated) == [{"id": 1}, {"id": 2}, {"id": 3}]


def test_gh_cli_client_api_paginate(gh_process: ProcessFake) -> None:
    """GhCliClient.api adds --paginate and sets paginate timeout when requested."""
    from devops_cli.config.defaults import DEFAULT_GH_API_PAGINATE_TIMEOUT_SECONDS

    gh_process.answer(
        ["gh", "api", "--paginate", "repos/owner/repo/issues"],
        ProcessAnswer(returncode=0, stdout='[{"id": 1}]'),
    )
    res = GhCliClient().api("repos/owner/repo/issues", paginate=True)
    assert res == '[{"id": 1}]'
    call = gh_process.calls[-1]
    assert call.argv == ("gh", "api", "--paginate", "repos/owner/repo/issues")
    assert call.timeout == DEFAULT_GH_API_PAGINATE_TIMEOUT_SECONDS


_SEARCHED_REPO = "octo/repo"
_SEARCHED_PHRASE = "devops-review-finding"


def _search_page_path(page: int) -> str:
    """The search request of page `page` for the phrase in the bodies of the repository's issues."""
    query = f'"{_SEARCHED_PHRASE}" in:body is:issue repo:{_SEARCHED_REPO}'
    return f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': page})}"


def _search_answer(numbers: range, *, total: int, incomplete: bool = False) -> httpx2.Response:
    """A page of issue search results, one open issue for each number, with the search quota."""
    items = [{"number": n, "state": "open", "state_reason": None, "body": f"#{n}"} for n in numbers]
    payload = {"total_count": total, "incomplete_results": incomplete, "items": items}
    return github_json(payload, headers=quota_headers(29, resource="search", limit=30))


@pytest.fixture
def search_quota(github_api: GitHubApiFake) -> GitHubApiFake:
    """The fake GitHub API with a fresh search quota, so pacing never refreshes it through gh."""
    get_github_rate_limiter().update_quota(
        "search", remaining=30, limit=30, reset_epoch=time.time() + 60.0
    )
    return github_api


def test_an_issue_search_is_read_from_every_page(search_quota: GitHubApiFake) -> None:
    """101 results come as a page of 100 and a page of 1, and both pages are read (#2419)."""
    search_quota.route("GET", _search_page_path(1), _search_answer(range(1, 101), total=101))
    search_quota.route("GET", _search_page_path(2), _search_answer(range(101, 102), total=101))

    hits = _client().search_issue_bodies(_SEARCHED_REPO, _SEARCHED_PHRASE)

    assert (
        [hit.number for hit in hits],
        {(hit.state, hit.state_reason) for hit in hits},
        search_quota.requested,
    ) == (
        list(range(1, 102)),
        {("open", None)},
        [f"GET {API}{_search_page_path(1)}", f"GET {API}{_search_page_path(2)}"],
    )


def test_the_field_of_an_issue_search_sets_its_qualifier(search_quota: GitHubApiFake) -> None:
    """A search of the comments of the issues sends `in:comments`, and the default stays
    `in:body` (#12369). One helper reads both searches."""
    query = f'"{_SEARCHED_PHRASE}" in:comments is:issue repo:{_SEARCHED_REPO}'
    comments_path = f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}"
    search_quota.route("GET", _search_page_path(1), _search_answer(range(1, 2), total=1))
    search_quota.route("GET", comments_path, _search_answer(range(1, 2), total=1))

    body = _client().search_issue_bodies(_SEARCHED_REPO, _SEARCHED_PHRASE)
    comments = _client().search_issue_bodies(_SEARCHED_REPO, _SEARCHED_PHRASE, field="comments")

    assert (
        [hit.number for hit in body],
        [hit.number for hit in comments],
        search_quota.requested,
    ) == (
        [1],
        [1],
        [f"GET {API}{_search_page_path(1)}", f"GET {API}{comments_path}"],
    )


def test_an_issue_search_hit_holds_the_logins_of_its_assignees(
    search_quota: GitHubApiFake,
) -> None:
    """GitHub's issue search gives the assignees of each issue as user objects. A hit holds their
    logins, and an issue with no assignee holds none, so a caller needs no read of the issue
    (#9613)."""
    items = [
        {"number": 1, "state": "open", "body": "#1", "assignees": [{"login": "octocat"}]},
        {"number": 2, "state": "open", "body": "#2", "assignees": []},
    ]
    search_quota.route(
        "GET",
        _search_page_path(1),
        github_json({"total_count": 2, "incomplete_results": False, "items": items}),
    )

    hits = _client().search_issue_bodies(_SEARCHED_REPO, _SEARCHED_PHRASE)

    assert [(hit.number, hit.assignees) for hit in hits] == [(1, ("octocat",)), (2, ())]


@pytest.mark.parametrize(
    ("total", "incomplete"),
    [(1, True), (1001, False)],
    ids=["incomplete", "past_the_result_cap"],
)
def test_an_issue_search_that_is_not_complete_is_unread(
    search_quota: GitHubApiFake, total: int, incomplete: bool
) -> None:
    """A page GitHub marks incomplete, or more results than search returns, is never read as all
    of them (#2419)."""
    answer = _search_answer(range(1, 2), total=total, incomplete=incomplete)
    search_quota.route("GET", _search_page_path(1), answer)

    with pytest.raises(GitHubUnreadError) as raised:
        _client().search_issue_bodies(_SEARCHED_REPO, _SEARCHED_PHRASE)

    assert (raised.value.details["path"], len(search_quota.requested)) == (_search_page_path(1), 1)


def test_a_draft_pull_request_is_opened_with_the_draft_flag(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """The request carries the title, the body, both branches and `draft`, and the answer gives
    the number and the page of the new pull request (#2654)."""
    github_api.route(
        "POST",
        "/repos/octocat/Hello-World/pulls",
        github_json({"number": 9, "html_url": "https://example.com/pull/9"}, status=201),
    )

    created = _client().create_draft_pull(
        "octocat/Hello-World", title="fix: a title", body="Plans #1", head="fix/1-a", base="main"
    )

    assert (created.number, created.html_url) == (9, "https://example.com/pull/9")
    assert github_api.requested == [f"POST {API}/repos/octocat/Hello-World/pulls"]
    assert json.loads(github_api.sent[0].content) == {
        "title": "fix: a title",
        "body": "Plans #1",
        "head": "fix/1-a",
        "base": "main",
        "draft": True,
    }


def test_created_pull_reads_author_and_requested_reviewers_and_requests_missing_only(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """CreatedPull reads author and requested_reviewers, missing_pull_reviewers drops the author
    and existing reviewers case-insensitively, and request_pull_reviewers posts once."""
    from devops_cli.github.client import missing_pull_reviewers

    github_api.route(
        "POST",
        "/repos/octocat/Hello-World/pulls",
        github_json(
            {
                "number": 12,
                "html_url": "https://example.com/pull/12",
                "user": {"login": "devops-cli-service[bot]"},
                "requested_reviewers": [{"login": "Existing-Reviewer"}],
            },
            status=201,
        ),
    )
    github_api.route(
        "POST",
        "/repos/octocat/Hello-World/pulls/12/requested_reviewers",
        github_json({"requested_reviewers": [{"login": "dan-petty"}]}),
    )

    created = _client().create_draft_pull(
        "octocat/Hello-World", title="fix: a title", body="Plans #1", head="fix/1-a", base="main"
    )
    needed = missing_pull_reviewers(
        ("DevOps-CLI-Service[bot]", "existing-reviewer", "dan-petty", "dan-petty"),
        author=created.author,
        existing=created.requested_reviewers,
    )
    _client().request_pull_reviewers("octocat/Hello-World", created.number, needed)
    _client().request_pull_reviewers("octocat/Hello-World", created.number, ())

    assert (created.author, created.requested_reviewers, needed) == (
        "devops-cli-service[bot]",
        ("Existing-Reviewer",),
        ("dan-petty",),
    )
    assert github_api.requested == [
        f"POST {API}/repos/octocat/Hello-World/pulls",
        f"POST {API}/repos/octocat/Hello-World/pulls/12/requested_reviewers",
    ]
    assert json.loads(github_api.sent[1].content) == {"reviewers": ["dan-petty"]}


def test_a_pull_request_is_closed_with_a_state_change(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    github_api.route("PATCH", "/repos/octocat/Hello-World/pulls/9", github_json({"number": 9}))

    _client().close_pull("octocat/Hello-World", 9)

    assert github_api.requested == [f"PATCH {API}/repos/octocat/Hello-World/pulls/9"]
    assert json.loads(github_api.sent[0].content) == {"state": "closed"}


@pytest.mark.parametrize(
    ("payload", "open_draft"),
    [
        ({"state": "open", "draft": True, "merged": False}, True),
        ({"state": "open", "draft": False, "merged": False}, False),
        ({"state": "closed", "draft": True, "merged": False}, False),
        ({"state": "closed", "draft": False, "merged": True}, False),
    ],
)
def test_a_pull_request_status_says_whether_it_is_an_open_draft(
    github_api: GitHubApiFake, pin_github_session: str, payload: dict[str, Any], open_draft: bool
) -> None:
    github_api.route("GET", "/repos/octocat/Hello-World/pulls/9", github_json(payload))

    status = _client().get_pull_status("octocat/Hello-World", 9)

    assert (status.state, status.merged, status.is_open_draft) == (
        payload["state"],
        payload["merged"],
        open_draft,
    )


def test_a_pull_request_status_gives_the_commit_of_its_head(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    payload = {"state": "open", "draft": True, "merged": False, "head": {"sha": "abc123"}}
    github_api.route("GET", "/repos/octocat/Hello-World/pulls/9", github_json(payload))

    status = _client().get_pull_status("octocat/Hello-World", 9)

    assert status.head_sha == "abc123"


def test_the_title_and_the_body_of_a_pull_request_are_set_with_one_patch(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    github_api.route("PATCH", "/repos/octocat/Hello-World/pulls/9", github_json({"number": 9}))

    _client().update_pull(
        "octocat/Hello-World", 9, title="fix(config): report an error", body="Closes #1"
    )

    assert github_api.requested == [f"PATCH {API}/repos/octocat/Hello-World/pulls/9"]
    assert json.loads(github_api.sent[0].content) == {
        "title": "fix(config): report an error",
        "body": "Closes #1",
    }


def test_the_body_of_an_issue_is_set_with_one_patch_of_the_issue(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """The change goes to the issues endpoint, so it works for an issue, and sends only the body:
    the title, the labels and the state stay as they are (#6199)."""
    github_api.route("PATCH", "/repos/octocat/Hello-World/issues/12", github_json({"number": 12}))

    _client().update_issue_body("octocat/Hello-World", 12, "The report of today.")

    assert (github_api.requested, json.loads(github_api.sent[0].content)) == (
        [f"PATCH {API}/repos/octocat/Hello-World/issues/12"],
        {"body": "The report of today."},
    )


def test_a_comment_on_a_pull_request_goes_to_its_issue(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    github_api.route(
        "POST", "/repos/octocat/Hello-World/issues/9/comments", github_json({"id": 1}, status=201)
    )

    _client().comment_on_pull("octocat/Hello-World", 9, "Step 1 passed.")

    assert github_api.requested == [f"POST {API}/repos/octocat/Hello-World/issues/9/comments"]
    assert json.loads(github_api.sent[0].content) == {"body": "Step 1 passed."}


def test_a_comment_on_an_issue_returns_the_comment_id(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    github_api.route(
        "POST",
        "/repos/octocat/Hello-World/issues/10/comments",
        github_json({"id": 42}, status=201),
    )

    comment_id = _client().comment_on_issue("octocat/Hello-World", 10, "Issue comment.")

    assert comment_id == 42
    assert github_api.requested == [f"POST {API}/repos/octocat/Hello-World/issues/10/comments"]
    assert json.loads(github_api.sent[0].content) == {"body": "Issue comment."}


def test_a_review_of_a_pull_request_has_the_comment_event_and_the_head(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    """The client has no argument for the event: a review it writes is a COMMENT review, never an
    approval (#5521)."""
    github_api.route(
        "POST", "/repos/octocat/Hello-World/pulls/9/reviews", github_json({"id": 5}, status=201)
    )

    review_id = _client().review_pull("octocat/Hello-World", 9, "Verdict.", "abc123")

    assert review_id == 5
    assert github_api.requested == [f"POST {API}/repos/octocat/Hello-World/pulls/9/reviews"]
    assert json.loads(github_api.sent[0].content) == {
        "body": "Verdict.",
        "event": "COMMENT",
        "commit_id": "abc123",
    }


def test_the_reviews_of_a_pull_request_give_their_body_and_author(
    github_api: GitHubApiFake, pin_github_session: str
) -> None:
    github_api.route(
        "GET",
        "/repos/octocat/Hello-World/pulls/9/reviews?per_page=100",
        github_json([{"id": 5, "body": "Verdict.", "user": {"login": "bot"}}, {"id": 6}]),
    )

    reviews = _client().list_pull_reviews("octocat/Hello-World", 9)

    assert [(each.id, each.body, each.author) for each in reviews] == [
        (5, "Verdict.", "bot"),
        (6, "", ""),
    ]


def test_get_pull_files_returns_paths_and_patches(github_api: GitHubApiFake) -> None:
    from devops_cli.github.client import PullRequestFilePatch

    github_api.route(
        "GET",
        "/repos/octocat/Hello-World/pulls/56/files?per_page=100",
        github_json(
            [
                {
                    "filename": "src/app.py",
                    "status": "modified",
                    "additions": 2,
                    "changes": 3,
                    "patch": "@@ -1 +1 @@\n-old\n+new",
                }
            ]
        ),
    )

    files = _client().get_pull_files("octocat/Hello-World", 56)

    assert files == [
        PullRequestFilePatch(
            filename="src/app.py",
            status="modified",
            additions=2,
            changes=3,
            patch="@@ -1 +1 @@\n-old\n+new",
        )
    ]


def test_list_open_issues_skips_pulls_and_stops_at_limit(github_api: GitHubApiFake) -> None:
    from tests.support.fakes.github import next_page

    page1 = [
        {"number": 10, "title": "PR item", "state": "open", "pull_request": {"url": "u"}},
        {"number": 11, "title": "First issue", "state": "open", "body": "one"},
        {"number": 12, "title": "Second issue", "state": "open", "body": "two"},
    ]
    page2 = [
        {"number": 13, "title": "Third issue", "state": "open", "body": "three"},
    ]
    github_api.route(
        "GET",
        "/repos/octocat/Hello-World/issues?state=open&per_page=100",
        github_json(
            page1, headers=next_page("/repos/octocat/Hello-World/issues?state=open&page=2")
        ),
    )
    github_api.route(
        "GET",
        "/repos/octocat/Hello-World/issues?state=open&page=2",
        github_json(page2),
    )

    issues = _client().list_open_issues("octocat/Hello-World", limit=2)

    assert [issue.number for issue in issues] == [11, 12]
    assert len(github_api.requested) == 1


def test_a_pull_request_is_read_with_its_node_and_its_armed_auto_merge(
    github_api: GitHubApiFake,
) -> None:
    """The payload names the GraphQL node of the pull request and the auto-merge that an actor
    armed, which the hold of the steps before the merge reads (#8585)."""
    github_api.route(
        "GET",
        _PULL,
        github_json(
            dict(_RECORDED["pull_request"])
            | {"node_id": "PR_kwDOA", "auto_merge": {"merge_method": "squash"}}
        ),
    )

    pull = _client().get_pull_status("octocat/Hello-World", 158)

    assert (pull.node_id, pull.auto_merge) == ("PR_kwDOA", True)


def test_a_pull_request_with_no_armed_auto_merge_is_not_armed(github_api: GitHubApiFake) -> None:
    """GitHub gives the auto-merge as null when no actor armed one."""
    github_api.route(
        "GET",
        _PULL,
        github_json(dict(_RECORDED["pull_request"]) | {"node_id": "PR_kwDOA", "auto_merge": None}),
    )

    assert _client().get_pull_status("octocat/Hello-World", 158).auto_merge is False


def test_disable_auto_merge_sends_the_node_of_the_pull_request(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
) -> None:
    """The mutation names the node of the pull request and turns its auto-merge off (#8585)."""
    github_api, _ = github_api_and_gh
    github_api.route(
        "POST",
        "/graphql",
        github_json({"data": {"disablePullRequestAutoMerge": {"pullRequest": {"number": 158}}}}),
    )

    _client().disable_auto_merge("PR_kwDOA")

    (sent,) = [request for request in github_api.sent if request.url.path == "/graphql"]
    body = json.loads(sent.content)
    assert ("disablePullRequestAutoMerge" in body["query"], body["variables"]) == (
        True,
        {"id": "PR_kwDOA"},
    )


def test_a_refused_auto_merge_disable_raises_with_the_error(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
) -> None:
    """An answer that holds `errors` is no answer, so the caller hears of it (#8585)."""
    github_api, _ = github_api_and_gh
    github_api.route(
        "POST",
        "/graphql",
        github_json({"data": None, "errors": [{"message": "Could not resolve to a node"}]}),
    )

    with pytest.raises(GitHubOperationError) as raised:
        _client().disable_auto_merge("PR_kwDOA")

    assert "Could not resolve to a node" in str(raised.value)


def test_one_read_of_a_repository_gives_its_visibility_and_its_creation_time(
    github_api: GitHubApiFake,
) -> None:
    """The project review needs both to pick its weeks, so it reads the repository once (#10558)."""
    github_api.route(
        "GET",
        "/repos/octocat/Hello-World",
        github_json({"private": True, "created_at": "2026-11-27T22:46:51Z"}),
    )
    client = get_github_session().client

    facts = client.get_repo_facts("octocat/Hello-World")

    assert (facts.private, facts.created_at) == (
        True,
        datetime(2026, 11, 27, 22, 46, 51, tzinfo=UTC),
    )


def test_the_head_commit_is_the_newest_one_of_the_default_branch(
    github_api: GitHubApiFake,
) -> None:
    """The brain review reads files at one commit (#11742). A repository with no commit has none."""
    url = "/repos/octocat/Hello-World/commits?per_page=1"
    github_api.route("GET", url, github_json([{"sha": _HEAD_SHA}]), github_json([]))

    assert _client().head_commit("octocat/Hello-World") == _HEAD_SHA
    with pytest.raises(GitHubUnreadError, match="no commit of octocat/Hello-World"):
        _client().head_commit("octocat/Hello-World")


def test_a_tree_read_keeps_the_git_mode_of_each_entry(github_api: GitHubApiFake) -> None:
    """The mode tells a file from a link (#11742). An entry with no mode has no known type."""
    entries = [{"path": "a", "sha": "1", "mode": "120000"}, {"path": "b", "sha": "2"}]
    url = f"/repos/octocat/Hello-World/git/trees/{_HEAD_SHA}?recursive=1"
    github_api.route("GET", url, github_json({"tree": entries}))

    tree = _client().tree_at("octocat/Hello-World", _HEAD_SHA)

    assert [(entry.path, entry.mode) for entry in tree.tree] == [("a", "120000"), ("b", "")]
