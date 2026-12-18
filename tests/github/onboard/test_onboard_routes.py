"""The routes of `devops repos onboard`: each write has one route, and no route writes a setting
of another owner (#6773, ADR 0035)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import unquote

import pytest

from devops_cli.config.settings import load_settings
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.github.onboard.model import OnboardOptions
from devops_cli.github.onboard.routes import ROUTES, RouteOwner, RouteWriter, mutation_fields
from devops_cli.github.onboard.run import onboard_repository, planned_requests
from devops_cli.github.repo_ref import RepoRef
from devops_cli.github.session import get_github_session
from tests.support.github_repository import REPO, OnboardHarness

# The writes of the other owners: the organization and transfer checks of OpenTofu, the App
# installations, the labels and comments that the Service writes on items, a direct write of a file
# or of the default branch, which only the template pull request makes, and a repository secret,
# which any branch can read (D2).
_OTHER_OWNERS = {
    "OpenTofu": (r"^/orgs/(?!\{org\}/repos$)", r"/transfer$"),
    "App installations": (r"/installations?(/|$)",),
    "the Service": (r"/issues", r"/labels/", r"/comments"),
    "the template": (r"/contents/", r"/git/refs/heads/main$"),
    "a repository secret": (r"/actions/secrets",),
}


@pytest.mark.parametrize("route", ROUTES, ids=lambda route: route.key)
def test_no_route_writes_a_setting_of_another_owner(route: object) -> None:
    path = getattr(route, "path")
    taken = [
        owner
        for owner, patterns in _OTHER_OWNERS.items()
        if any(re.search(pattern, path) for pattern in patterns)
    ]

    assert taken == []
    assert getattr(route, "owner") in set(RouteOwner)


def test_each_write_of_a_confirmed_run_is_a_route(onboard_github: OnboardHarness) -> None:
    onboard_github.state.pull_author = "devops-cli-service[bot]"
    options = OnboardOptions(repo=RepoRef(REPO), confirm=True, workdir=onboard_github.workdir)

    onboard_repository(options, session=get_github_session(), settings=load_settings())

    writes = [
        (request.method, unquote(request.url.path))
        for request in onboard_github.api.sent
        if request.method != "GET" and request.url.path != "/graphql"
    ]
    mutations = [
        name
        for request in onboard_github.api.sent
        if request.url.path == "/graphql"
        for name in mutation_fields(json.loads(request.content)["query"])
    ]
    writes += [
        ("PUT", f"/{call.argv[4]}")
        for call in onboard_github.processes.calls
        if call.argv[:4] == ("gh", "api", "-X", "PUT")
    ]
    writes += [
        ("RUN", f"gh pr merge {call.argv[3]}")
        for call in onboard_github.processes.calls
        if call.argv[:3] == ("gh", "pr", "merge")
    ]
    assert writes
    assert [write for write in writes if not any(route.matches(*write) for route in ROUTES)] == []
    assert mutations
    assert [
        name for name in mutations if not any(name in route.mutations for route in ROUTES)
    ] == []


def test_routes_hold_pull_merge_and_no_graphql_merge_mutations() -> None:
    """`ROUTES` replaces `pull-auto-merge` with `pull-merge` while keeping `pull-ready` (#7512)."""
    by_key = {route.key: route for route in ROUTES}
    assert "pull-auto-merge" not in by_key
    assert "pull-merge" in by_key
    assert by_key["pull-merge"].matches("RUN", "gh pr merge 42")
    assert "markPullRequestReadyForReview" in by_key["pull-ready"].mutations
    all_mutations = {m for route in ROUTES for m in route.mutations}
    assert "enablePullRequestAutoMerge" not in all_mutations
    assert "mergePullRequest" not in all_mutations


def test_the_writer_refuses_a_write_outside_its_route(onboard_github: OnboardHarness) -> None:
    writer = RouteWriter(get_github_session(), confirm=True)

    with pytest.raises(DevOpsCLIError) as outside:
        writer.rest("label", f"/repos/{REPO}/labels/scope%2Fci", {"color": "000000"})
    with pytest.raises(DevOpsCLIError) as unknown:
        writer.rest("contents", f"/repos/{REPO}/contents/README.md", {})
    with pytest.raises(DevOpsCLIError) as comment:
        writer.graphql(
            "pull-ready",
            'mutation($id: ID!) { addComment(input: {subjectId: $id, body: "x"}) '
            "{ clientMutationId } }",
            {"id": "PR_1"},
        )

    assert {
        outside.value.error_code,
        unknown.value.error_code,
        comment.value.error_code,
    } == {"ONBOARD_ROUTE_REFUSED"}
    assert onboard_github.api.sent == []


def test_the_dry_run_lists_the_reads_of_the_environment_protection(tmp_path: Path) -> None:
    """Row 6 reads the environment `release` and its policies before it seals the key (#10340)."""
    options = OnboardOptions(
        repo=RepoRef(REPO), confirm=False, workdir=tmp_path, only=frozenset({6})
    )

    reads, _ = planned_requests(options, "example-org/templates")

    environment = f"GET /repos/{REPO}/environments/{{environment}}"
    targets = [request.target for request in reads]
    assert environment in targets
    assert f"{environment}/deployment-branch-policies" in targets


def test_the_dry_run_lists_the_reads_of_the_workflows_of_the_baseline_checks(
    tmp_path: Path,
) -> None:
    """Row 10 reads each rendered workflow that reports a baseline check on the default branch,
    and the history of each one that the branch lacks (#10416)."""
    options = OnboardOptions(
        repo=RepoRef(REPO), confirm=False, workdir=tmp_path, only=frozenset({10})
    )

    reads, _ = planned_requests(options, "example-org/templates")

    targets = [request.target for request in reads]
    assert (
        f"GET /repos/{REPO}/contents/<each workflow that reports a baseline check>"
        "?ref=<default branch>" in targets
    )
    assert (
        f"GET /repos/{REPO}/commits?sha=<default branch>&path=<each missing one of them>&per_page=1"
        in targets
    )


@pytest.mark.parametrize("row", [9, 10, 11])
def test_the_dry_run_lists_the_read_of_each_leaf_repository(tmp_path: Path, row: int) -> None:
    """Rows 9 to 11 read the present name of each repository of `github.leaf_repositories` to
    match a renamed one (#10498)."""
    options = OnboardOptions(
        repo=RepoRef(REPO), confirm=False, workdir=tmp_path, only=frozenset({row})
    )

    reads, _ = planned_requests(options, "example-org/templates")

    assert "GET /repos/<each of github.leaf_repositories>" in [request.target for request in reads]
