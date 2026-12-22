"""Argument builders and planned request generators for pr commands (#2234)."""

from __future__ import annotations

from collections.abc import Sequence

from devops_cli.config.constants import (
    CONST_GH_CLI,
    CONST_PR_EVIDENCE_MARKER,
    CONST_ROADMAP_LABELS_PATH,
)
from devops_cli.config.defaults import DEFAULT_GH_REST_PER_PAGE, DEFAULT_PR_MONITOR_TIMEOUT_SECONDS
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.github.check_verdict import pr_checks_args
from devops_cli.github.pr_threads import (
    reply_thread_args,
    resolve_thread_args,
    review_threads_args,
    unresolve_thread_args,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stores.github_store import label_args, repository_file_args
from devops_cli.roadmap.title_labels import requested_labels


def _extend_repeated_flag(cmd: list[str], flag: str, values: Sequence[str] | str | None) -> None:
    """Append repeated `flag` pairs when given a string or sequence."""
    if not values:
        return
    if isinstance(values, str):
        cmd.extend([flag, values])
        return
    for item in values:
        if item:
            cmd.extend([flag, item])


def pr_list_args(
    state: str,
    limit: int,
    repo: str | None = None,
    *,
    author: str | None = None,
    assignee: str | None = None,
    label: Sequence[str] | str | None = None,
    draft: bool = False,
    app: str | None = None,
    search: str | None = None,
    head: str | None = None,
    base: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[str]:
    """CLI arguments for gh pr list."""
    fields = json_fields or "number,title,state,headRefName,baseRefName,author,updatedAt,url"
    cmd = [
        CONST_GH_CLI,
        "pr",
        "list",
        "--state",
        state,
        "--limit",
        str(limit),
        "--json",
        fields,
    ]
    _extend_repeated_flag(cmd, "--label", label)
    if draft:
        cmd.append("--draft")
    for flag, value in (
        ("--author", author),
        ("--assignee", assignee),
        ("--app", app),
        ("--jq", jq_expr),
        ("--template", template),
        ("--search", search),
        ("--head", head),
        ("--base", base),
        ("--repo", repo),
    ):
        if value:
            cmd.extend([flag, value])
    return cmd


def plan_pr_list(
    state: str,
    limit: int,
    repo: str | None = None,
    *,
    author: str | None = None,
    assignee: str | None = None,
    label: Sequence[str] | str | None = None,
    draft: bool = False,
    app: str | None = None,
    search: str | None = None,
    head: str | None = None,
    base: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr list."""
    target_repo = repo or ":owner/:repo"
    return [
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/pulls",
            argv=tuple(
                pr_list_args(
                    state,
                    limit,
                    repo,
                    author=author,
                    assignee=assignee,
                    label=label,
                    draft=draft,
                    app=app,
                    search=search,
                    head=head,
                    base=base,
                    json_fields=json_fields,
                    jq_expr=jq_expr,
                    template=template,
                )
            ),
        )
    ]


def pr_view_args(
    number: int | str,
    repo: str | None = None,
    *,
    comments: bool = False,
    json_fields: str | None = None,
    jq_expr: str | None = None,
) -> list[str]:
    """CLI arguments for gh pr view."""
    cmd = [CONST_GH_CLI, "pr", "view", str(number)]
    if comments:
        cmd.append("--comments")
    if json_fields:
        cmd.extend(["--json", json_fields])
    if jq_expr:
        cmd.extend(["--jq", jq_expr])
    if repo:
        cmd.extend(["--repo", repo])
    return cmd


def plan_pr_view(
    number: int | str,
    repo: str | None = None,
    *,
    comments: bool = False,
    json_fields: str | None = None,
    jq_expr: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr view."""
    target_repo = repo or ":owner/:repo"
    return [
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/pulls/{number}",
            argv=tuple(
                pr_view_args(
                    number,
                    repo,
                    comments=comments,
                    json_fields=json_fields,
                    jq_expr=jq_expr,
                )
            ),
        )
    ]


def pr_status_args(
    repo: str | None = None,
    *,
    json_fields: str | None = None,
    jq_expr: str | None = None,
) -> list[str]:
    """CLI arguments for gh pr status."""
    cmd = [CONST_GH_CLI, "pr", "status"]
    if json_fields:
        cmd.extend(["--json", json_fields])
    if jq_expr:
        cmd.extend(["--jq", jq_expr])
    if repo:
        cmd.extend(["--repo", repo])
    return cmd


def plan_pr_status(
    repo: str | None = None,
    *,
    json_fields: str | None = None,
    jq_expr: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr status."""
    target_repo = repo or ":owner/:repo"
    return [
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/pulls",
            argv=tuple(pr_status_args(repo, json_fields=json_fields, jq_expr=jq_expr)),
        )
    ]


def plan_pr_checks(
    number: int | str,
    repo: str | None = None,
    *,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
    required: bool = False,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr checks."""
    target_repo = repo or ":owner/:repo"
    return [
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/pulls/{number}/checks",
            argv=tuple(
                pr_checks_args(
                    number,
                    repo,
                    json_fields=json_fields,
                    jq_expr=jq_expr,
                    template=template,
                    required=required,
                )
            ),
        )
    ]


def pr_edit_args(
    number: int | str,
    base: str | None = None,
    title: str | None = None,
    body: str | None = None,
    repo: str | None = None,
    milestone: str | None = None,
) -> list[str]:
    """CLI arguments for gh pr edit."""
    cmd = [CONST_GH_CLI, "pr", "edit", str(number)]
    if base:
        cmd.extend(["--base", base])
    if title:
        cmd.extend(["--title", title])
    if body:
        cmd.extend(["--body", body])
    if repo:
        cmd.extend(["--repo", repo])
    if milestone:
        cmd.extend(["--milestone", milestone])
    return cmd


def plan_pr_edit(
    number: int | str,
    base: str | None = None,
    title: str | None = None,
    body: str | None = None,
    repo: str | None = None,
    milestone: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr edit."""
    target_repo = repo or ":owner/:repo"
    return [
        PlannedRequest(
            method="POST",
            target=f"repos/{target_repo}/pulls/{number}",
            argv=tuple(pr_edit_args(number, base, title, body, repo, milestone)),
        )
    ]


def pr_create_args(
    title: str,
    body: str = "",
    base: str | None = None,
    repo: str | None = None,
    head: str | None = None,
) -> list[str]:
    """CLI arguments for gh pr create. Without `head`, gh opens the pull request from the branch
    of the checkout."""
    cmd = [CONST_GH_CLI, "pr", "create", "--draft", "--title", title, "--body", body]
    if base:
        cmd.extend(["--base", base])
    if head:
        cmd.extend(["--head", head])
    if repo:
        cmd.extend(["--repo", repo])
    return cmd


def plan_pr_title_labels(
    target_repo: str,
    title: str,
    *,
    base: str | None = None,
    head: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned `.github/labels.yml` reads and label writes for a pull request title (#6469)."""
    asked = [label for label in requested_labels(title) if label]
    if not asked:
        return []
    refs = (base, head) if head and head != base else (base,)
    requests = [
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/contents/{CONST_ROADMAP_LABELS_PATH}",
            argv=(
                CONST_GH_CLI,
                *repository_file_args(target_repo, CONST_ROADMAP_LABELS_PATH, ref=ref),
            ),
            condition="the pull request opens",
        )
        for ref in refs
    ]
    requests.extend(
        PlannedRequest(
            method="POST",
            target=f"repos/{target_repo}/issues/<number>/labels",
            argv=(CONST_GH_CLI, *label_args(target_repo, "<number>", label)),
            condition=MESSAGES.pr.labels_dry_run_condition,
        )
        for label in asked
    )
    return requests


def plan_pr_create(
    title: str,
    body: str = "",
    base: str | None = None,
    repo: str | None = None,
    head: str | None = None,
    *,
    read_head_labels: bool = True,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr create."""
    target_repo = repo or ":owner/:repo"
    requests: list[PlannedRequest] = [
        PlannedRequest(
            method="POST",
            target=f"repos/{target_repo}/pulls",
            argv=tuple(pr_create_args(title, body, base, repo, head)),
        )
    ]
    label_head = head if read_head_labels else None
    requests.extend(plan_pr_title_labels(target_repo, title, base=base, head=label_head))
    return requests


def pr_ready_args(
    number: int | str,
    repo: str | None = None,
    extra_args: Sequence[str] = (),
) -> list[str]:
    """CLI arguments for gh pr ready."""
    cmd = [CONST_GH_CLI, "pr", "ready", str(number), *extra_args]
    if repo:
        cmd.extend(["--repo", repo])
    return cmd


def plan_pr_ready(
    number: int | str,
    repo: str | None = None,
    extra_args: Sequence[str] = (),
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr ready."""
    target_repo = repo or ":owner/:repo"
    ready_req = PlannedRequest(
        method="POST",
        target=f"repos/{target_repo}/pulls/{number}/ready",
        argv=tuple(pr_ready_args(number, repo, extra_args=extra_args)),
    )
    if "--undo" in extra_args:
        return [ready_req]
    return [
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/pulls/{number}",
            argv=(CONST_GH_CLI, "api", f"repos/{target_repo}/pulls/{number}"),
        ),
        ready_req,
    ]


def pr_diff_args(
    number: int | str,
    color: str = "auto",
    repo: str | None = None,
    *,
    name_only: bool = False,
    patch: bool = False,
    exclude: Sequence[str] | str | None = None,
) -> list[str]:
    """CLI arguments for gh pr diff."""
    cmd = [CONST_GH_CLI, "pr", "diff", str(number)]
    if name_only:
        cmd.append("--name-only")
    if patch:
        cmd.append("--patch")
    _extend_repeated_flag(cmd, "--exclude", exclude)
    if color != "auto":
        cmd.extend(["--color", color])
    elif not name_only and not patch and not exclude:
        cmd.extend(["--color", color])
    if repo:
        cmd.extend(["--repo", repo])
    return cmd


def plan_pr_diff(
    number: int | str,
    color: str = "auto",
    repo: str | None = None,
    *,
    name_only: bool = False,
    patch: bool = False,
    exclude: Sequence[str] | str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr diff."""
    target_repo = repo or ":owner/:repo"
    return [
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/pulls/{number}",
            argv=tuple(
                pr_diff_args(
                    number,
                    color,
                    repo,
                    name_only=name_only,
                    patch=patch,
                    exclude=exclude,
                )
            ),
        )
    ]


def pr_close_args(
    number: int | str,
    comment: str | None = None,
    delete_branch: bool = False,
    repo: str | None = None,
    extra_args: Sequence[str] = (),
) -> list[str]:
    """CLI arguments for gh pr close."""
    cmd = [CONST_GH_CLI, "pr", "close", str(number)]
    if comment:
        cmd.extend(["--comment", comment])
    if delete_branch:
        cmd.append("--delete-branch")
    if repo:
        cmd.extend(["--repo", repo])
    if extra_args:
        cmd.extend(extra_args)
    return cmd


def plan_pr_close(
    number: int | str,
    comment: str | None = None,
    delete_branch: bool = False,
    repo: str | None = None,
    extra_args: Sequence[str] = (),
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr close."""
    target_repo = repo or ":owner/:repo"
    return [
        PlannedRequest(
            method="POST",
            target=f"repos/{target_repo}/pulls/{number}",
            argv=tuple(pr_close_args(number, comment, delete_branch, repo, extra_args=extra_args)),
        )
    ]


def _branch_rules_request(target_repo: str, *, repeat: str = "") -> PlannedRequest:
    """The read of the rules of the base branch, which every merge-readiness verdict sends once:
    the rules name the required checks, the approval count and the code scanning tools (#7508,
    #10974)."""
    target = f"repos/{target_repo}/rules/branches/<base-ref>"
    return PlannedRequest(
        method="GET",
        target=target,
        argv=(CONST_GH_CLI, "api", f"{target}?per_page={DEFAULT_GH_REST_PER_PAGE}"),
        repeat=repeat,
    )


def plan_pr_monitor(
    number: int | None,
    interval: int = 60,
    timeout: int = DEFAULT_PR_MONITOR_TIMEOUT_SECONDS,
    require_reviews: bool = True,
    repo: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr monitor and wait."""
    num_str = str(number) if number is not None else "<number>"
    target_repo = repo or ":owner/:repo"
    owner, repo_name = target_repo.split("/", 1) if "/" in target_repo else (":owner", ":repo")
    repeat_desc = f"every {interval}s up to {timeout}s"
    round_requests: list[PlannedRequest] = [
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/pulls/{num_str}",
            argv=(CONST_GH_CLI, "api", f"repos/{target_repo}/pulls/{num_str}"),
            repeat=repeat_desc,
        ),
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/pulls/{num_str}/checks",
            argv=tuple(pr_checks_args(num_str, repo)),
            repeat=repeat_desc,
        ),
        _branch_rules_request(target_repo, repeat=repeat_desc),
        PlannedRequest(
            method="GRAPHQL",
            target="reviewThreads",
            argv=tuple(review_threads_args(owner, repo_name, num_str)),
            repeat=repeat_desc,
        ),
    ]
    if require_reviews:
        round_requests.append(
            PlannedRequest(
                method="GET",
                target=f"repos/{target_repo}/pulls/{num_str}/reviews",
                argv=(CONST_GH_CLI, "api", f"repos/{target_repo}/pulls/{num_str}/reviews"),
                repeat=repeat_desc,
            )
        )
    return round_requests


def plan_pr_check_readiness(
    number: int | None,
    auto_resolve: bool = False,
    repo: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr check-readiness."""
    num_str = str(number) if number is not None else "<number>"
    target_repo = repo or ":owner/:repo"
    owner, repo_name = target_repo.split("/", 1) if "/" in target_repo else (":owner", ":repo")
    requests: list[PlannedRequest] = [
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/pulls/{num_str}",
            argv=(CONST_GH_CLI, "api", f"repos/{target_repo}/pulls/{num_str}"),
        ),
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/pulls/{num_str}/checks",
            argv=tuple(pr_checks_args(num_str, repo)),
        ),
        _branch_rules_request(target_repo),
        PlannedRequest(
            method="GRAPHQL",
            target="reviewThreads",
            argv=tuple(review_threads_args(owner, repo_name, num_str)),
        ),
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/compare/<base-ref>...<head-sha>",
            argv=(
                CONST_GH_CLI,
                "api",
                f"repos/{target_repo}/compare/<base-ref>...<head-sha>?per_page=1",
            ),
        ),
    ]
    if auto_resolve:
        requests.append(
            PlannedRequest(
                method="GRAPHQL",
                target="resolveReviewThread",
                condition="auto-resolve enabled and threads have replies",
            )
        )
    return requests


def pr_view_payload_args(number: int | str, repo: str | None = None) -> list[str]:
    """CLI arguments for gh pr view with json fields."""
    cmd = [CONST_GH_CLI, "pr", "view", str(number)]
    if repo:
        cmd.extend(["--repo", repo])
    cmd.extend(["--json", "number,title,labels,files,state,mergedAt"])
    return cmd


def merged_prs_payload_args(limit: int = 100, repo: str | None = None) -> list[str]:
    """CLI arguments for gh pr list of merged PRs."""
    cmd = [
        CONST_GH_CLI,
        "pr",
        "list",
        "--state",
        "merged",
        "--limit",
        str(limit),
        "--json",
        "number,title,labels,files,state,mergedAt",
    ]
    if repo:
        cmd.extend(["--repo", repo])
    return cmd


def plan_pr_hardening_report(
    pr: int | None = None,
    limit: int = 100,
    repo: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr hardening-report."""
    target_repo = repo or ":owner/:repo"
    if pr is not None:
        return [
            PlannedRequest(
                method="GET",
                target=f"repos/{target_repo}/pulls/{pr}",
                argv=tuple(pr_view_payload_args(pr, repo)),
            )
        ]
    return [
        PlannedRequest(
            method="GET",
            target=f"repos/{target_repo}/pulls?state=merged",
            argv=tuple(merged_prs_payload_args(limit, repo)),
        )
    ]


def plan_pr_threads_list(
    number: int | str,
    unresolved_only: bool = False,
    repo: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr threads list."""
    target_repo = repo or ":owner/:repo"
    owner, repo_name = target_repo.split("/", 1) if "/" in target_repo else (":owner", ":repo")
    return [
        PlannedRequest(
            method="GRAPHQL",
            target="reviewThreads",
            argv=tuple(review_threads_args(owner, repo_name, number)),
            condition="unresolved threads only" if unresolved_only else "",
        )
    ]


def plan_pr_threads_reply(
    thread_id: str,
    body: str,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr threads reply."""
    return [
        PlannedRequest(
            method="GRAPHQL",
            target="addPullRequestReviewThreadReply",
            argv=tuple(reply_thread_args(thread_id, body)),
        )
    ]


def plan_pr_threads_resolve(
    thread_ids: list[str],
    without_reply: bool = False,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr threads resolve."""
    requests: list[PlannedRequest] = []
    for tid in thread_ids:
        if not without_reply:
            requests.append(
                PlannedRequest(
                    method="GRAPHQL",
                    target="node",
                    argv=(
                        CONST_GH_CLI,
                        "api",
                        "graphql",
                        "-f",
                        f'query=query {{ node(id: "{tid}") ... }}',
                    ),
                    condition="validation of non-opener reply",
                )
            )
        requests.append(
            PlannedRequest(
                method="GRAPHQL",
                target="resolveReviewThread",
                argv=tuple(resolve_thread_args(tid)),
            )
        )
    return requests


def plan_pr_threads_unresolve(
    thread_id: str,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr threads unresolve."""
    return [
        PlannedRequest(
            method="GRAPHQL",
            target="unresolveReviewThread",
            argv=tuple(unresolve_thread_args(thread_id)),
        )
    ]


def plan_pr_threads_resolve_all(
    number: int | str,
    only_replied: bool = True,
    repo: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for devops pr threads resolve-all."""
    target_repo = repo or ":owner/:repo"
    owner, repo_name = target_repo.split("/", 1) if "/" in target_repo else (":owner", ":repo")
    return [
        PlannedRequest(
            method="GRAPHQL",
            target="reviewThreads",
            argv=tuple(review_threads_args(owner, repo_name, number)),
        ),
        PlannedRequest(
            method="GRAPHQL",
            target="resolveReviewThread",
            condition="threads have replies" if only_replied else "all open threads",
            repeat="for each unresolved thread",
        ),
    ]


def plan_pr_evidence(number: int | str, repo: str | None = None) -> list[PlannedRequest]:
    """Generate planned requests for devops pr evidence (#3199): the session reads the pull
    request, the check runs of its head commit and its comments, then updates the comment that
    opens with the marker line or posts one. The requests go through the GitHub session, not gh,
    so they hold no argv."""
    target = repo or ":owner/:repo"
    return [
        PlannedRequest(method="GET", target=f"repos/{target}/pulls/{number}"),
        PlannedRequest(
            method="GET",
            target=f"repos/{target}/commits/<head-sha>/check-runs",
            repeat="for each page",
        ),
        PlannedRequest(
            method="GET", target=f"repos/{target}/issues/{number}/comments", repeat="for each page"
        ),
        PlannedRequest(
            method="GET",
            target="user",
            condition="a comment opens with the marker line and the identity has no known login",
        ),
        PlannedRequest(
            method="PATCH",
            target=f"repos/{target}/issues/comments/<comment-id>",
            stdin='{"body": "<check results comment>"}',
            condition=f"a comment of this identity opens with {CONST_PR_EVIDENCE_MARKER}",
        ),
        PlannedRequest(
            method="POST",
            target=f"repos/{target}/issues/{number}/comments",
            stdin='{"body": "<check results comment>"}',
            condition="no comment of this identity opens with the marker line",
        ),
    ]


def _comment_args(
    group: str,
    number: int | str,
    *,
    body: str | None = None,
    body_file: str | None = None,
    repo: str | None = None,
) -> list[str]:
    """CLI arguments for `gh pr comment` or `gh issue comment`."""
    cmd = [CONST_GH_CLI, group, "comment", str(number)]
    if body is not None:
        cmd.extend(["--body", body])
    elif body_file is not None:
        cmd.extend(["--body-file", body_file])
    if repo:
        cmd.extend(["--repo", repo])
    return cmd


def _plan_comment(
    group: str,
    number: int | str,
    *,
    body: str | None = None,
    body_file: str | None = None,
    repo: str | None = None,
) -> list[PlannedRequest]:
    target = repo or ":owner/:repo"
    return [
        PlannedRequest(
            method="POST",
            target=f"repos/{target}/issues/{number}/comments",
            argv=tuple(_comment_args(group, number, body=body, body_file=body_file, repo=repo)),
        )
    ]


def pr_comment_args(
    number: int | str,
    *,
    body: str | None = None,
    body_file: str | None = None,
    repo: str | None = None,
) -> list[str]:
    """CLI arguments for `gh pr comment`."""
    return _comment_args("pr", number, body=body, body_file=body_file, repo=repo)


def plan_pr_comment(
    number: int | str,
    *,
    body: str | None = None,
    body_file: str | None = None,
    repo: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for `devops pr comment`."""
    return _plan_comment("pr", number, body=body, body_file=body_file, repo=repo)


def issue_comment_args(
    number: int | str,
    *,
    body: str | None = None,
    body_file: str | None = None,
    repo: str | None = None,
) -> list[str]:
    """CLI arguments for `gh issue comment`."""
    return _comment_args("issue", number, body=body, body_file=body_file, repo=repo)


def plan_issue_comment(
    number: int | str,
    *,
    body: str | None = None,
    body_file: str | None = None,
    repo: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for `devops gh issue comment`."""
    return _plan_comment("issue", number, body=body, body_file=body_file, repo=repo)
