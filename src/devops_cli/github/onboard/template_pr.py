"""Rows 9 and 11: the template pull request, its checks, its ready mark and its merge (D3).

Row 9 writes each template file that the repository lacks or holds with other text to
`TEMPLATE_BRANCH` with the Git data API, in one tree and one commit, opens the draft pull request
(AGENTS.md rule 6), and waits for and reads the checks of its head with `gh pr checks`. Writing
the rendered baseline text over differing files keeps `.copier-answers.yml` aligned with the
template so later `copier update` runs from Renovate apply cleanly without conflict markers
(#7411). `copier update` does not write over a file of `_skip_if_exists`, which belongs to the
repository, so row 9 writes such a file only when the repository lacks it (#7873). A repository
that needs no write gives row 10 the checks of the head of its open
template pull request. A merged or closed template pull request gives row 10 no check: its head
ran the workflows of that time, and the first confirmed run already wrote its checks into the
live ruleset (#7476). Row 11 marks the pull request ready and runs
`gh pr merge --auto --squash --match-head-commit` for the head that the checks ran on. It does
not merge a pull request that adds no file to the default branch.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import urlencode

from devops_cli.github.check_verdict import CheckBucket, CheckVerdictSummary, read_pr_checks
from devops_cli.github.client import missing_pull_reviewers
from devops_cli.github.onboard.model import DOC_MERGE, PersonStep, Row, RowContext, RowState
from devops_cli.github.onboard.routes import TEMPLATE_BRANCH
from devops_cli.github.rate_limiter import run_gh

if TYPE_CHECKING:
    from devops_cli.github.onboard.baseline import Baseline
    from devops_cli.github.onboard.routes import RouteWriter
    from devops_cli.github.session import GitHubSession

TEMPLATE_PULL_TITLE: Final[str] = "ci: add the files of the repository template"
_TEMPLATE_PULL_BODY: Final[str] = (
    "Add or update the files of the repository template of {template} at {ref} so they match the "
    "rendered baseline. A file of `_skip_if_exists` that the repository holds keeps its text. "
    "`devops repos onboard` renders the template with Copier and Renovate brings each new tag of "
    "the template with `copier update`."
)
_FILE_MODE: Final[str] = "100644"
# Why row 11 does not merge a template pull request that the default branch needs no file of.
_ADDS_NOTHING_REASON: Final[str] = (
    "the template pull request adds no file to the default branch, so the run does not merge it; "
    "close it"
)
# The check runs of a new pull request start within a minute and end within a few on GitHub's
# runners; a watch timeout past this bound leaves the row waiting, and the next run goes on.
_CHECKS_WAIT_SECONDS: Final[float] = 900.0
_CHECKS_WATCH_INTERVAL_SECONDS: Final[int] = 15
_EXIT_TIMEOUT: Final[int] = 124
_READY_MUTATION: Final[str] = (
    "mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id}) "
    "{ pullRequest { isDraft } } }"
)


def _file_states(
    session: GitHubSession,
    repo: str,
    files: dict[str, str],
    ref: str,
    owned: Collection[str] = (),
) -> tuple[list[str], list[str]]:
    """The files that `ref` lacks, and the files that it holds with other text.

    A path of `owned` is lacked only when `ref` holds nothing there: a link, a folder or a file
    that reads as no text is the repository's own and counts as other text.
    """
    missing: list[str] = []
    kept: list[str] = []
    for path, text in files.items():
        live = session.client.get_file_at(repo, path, ref)
        if live is None and not (path in owned and session.client.path_exists_at(repo, path, ref)):
            missing.append(path)
        elif live != text:
            kept.append(path)
    return missing, kept


def _without_held(
    baseline: Baseline, missing: list[str], differing: list[str]
) -> tuple[Baseline, list[str], tuple[str, ...]]:
    """`baseline` without each file of `repository_owned` that the repository holds, `differing`
    without them, and the ones of them that hold other text than the render.

    A file that leaves the baseline keeps the text of the default branch, also on a template pull
    request that holds another text (`_branch_drift`).
    """
    held = baseline.repository_owned.difference(missing)
    files = {path: text for path, text in baseline.files.items() if path not in held}
    return (
        replace(baseline, files=files),
        [path for path in differing if path not in held],
        tuple(path for path in differing if path in held),
    )


def open_pull(session: GitHubSession, repo: str, owner: str) -> dict[str, Any] | None:
    """The open template pull request, or None."""
    query = urlencode({"state": "open", "head": f"{owner}:{TEMPLATE_BRANCH}"})
    pulls = session.rest("GET", f"/repos/{repo}/pulls?{query}")
    return pulls[0] if isinstance(pulls, list) and pulls else None


def _branch_sha(session: GitHubSession, repo: str, branch: str) -> str | None:
    """The head of `branch`, or None when it does not exist."""
    from devops_cli.exceptions.git import GitHubNotFoundError

    try:
        answer = session.rest("GET", f"/repos/{repo}/git/ref/heads/{branch}")
    except GitHubNotFoundError:
        return None
    return str(answer["object"]["sha"])


def _successful_and_skipped(
    summary: CheckVerdictSummary,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return `(successful_checks, skipped_checks)` from `gh pr checks --json` items."""
    successful = tuple(
        sorted({item.name for item in summary.items if item.state.upper() == "SUCCESS"})
    )
    skipped = tuple(
        sorted({item.name for item in summary.items if item.state.upper() == "SKIPPED"})
    )
    return successful, skipped


def _watch_and_read_checks(repo: str, number: int, *, wait: bool) -> CheckVerdictSummary | None:
    """Optionally watch checks with `gh pr checks --watch` then read all checks with `read_pr_checks`.

    Returns ``None`` if `gh pr checks --watch` reaches the `_CHECKS_WAIT_SECONDS` timeout (124).
    """
    if wait:
        watch = run_gh(
            [
                "pr",
                "checks",
                str(number),
                "--repo",
                repo,
                "--watch",
                "--interval",
                str(_CHECKS_WATCH_INTERVAL_SECONDS),
            ],
            timeout=_CHECKS_WAIT_SECONDS,
            check=False,
            quiet=True,
        )
        if watch.returncode == _EXIT_TIMEOUT:
            return None
    return read_pr_checks(number, repo)


def _tree_blobs(session: GitHubSession, repo: str, commit_sha: str) -> dict[str, str]:
    """Map each blob path of `commit_sha`'s tree to its blob sha."""
    commit = session.rest("GET", f"/repos/{repo}/git/commits/{commit_sha}")
    tree_sha = str((commit.get("tree") or {}).get("sha") or "")
    tree = session.rest("GET", f"/repos/{repo}/git/trees/{tree_sha}?recursive=1")
    return {
        str(entry["path"]): str(entry.get("sha") or "")
        for entry in (tree.get("tree") or ())
        if isinstance(entry, dict) and entry.get("type") == "blob" and "path" in entry
    }


def _branch_drift(
    session: GitHubSession,
    repo: str,
    default_head: str,
    branch_head: str,
    baseline: Baseline,
) -> tuple[list[str], list[str]]:
    """Return `(removed, restored)` paths between `branch_head` and `default_head` outside baseline.

    A file of `repository_owned` that the default branch holds is restored also when the branch
    lacks it, so the merge does not delete it.
    """
    default_blobs = _tree_blobs(session, repo, default_head)
    branch_blobs = _tree_blobs(session, repo, branch_head)
    removed = sorted(
        path for path in branch_blobs if path not in default_blobs and path not in baseline.files
    )
    changed = {
        path
        for path in branch_blobs
        if path in default_blobs
        and path not in baseline.files
        and branch_blobs[path] != default_blobs[path]
    }
    deleted = (baseline.repository_owned & default_blobs.keys()) - branch_blobs.keys()
    return removed, sorted(changed | deleted)


def _template_changes(
    session: GitHubSession,
    repo: str,
    default_branch: str,
    baseline: Baseline,
    missing: list[str],
    differing: list[str],
    pull: dict[str, Any] | None,
) -> tuple[str | None, list[str], tuple[str, ...]]:
    """Compute `(default_head, target_paths, change_lines)` comparing `TEMPLATE_BRANCH` to default + baseline."""
    missing_set = set(missing)
    target_paths = [*missing, *differing]
    default_head = _branch_sha(session, repo, default_branch)
    if pull is None:
        return (
            default_head,
            target_paths,
            tuple(
                f"add {path}" if path in missing_set else f"update {path}" for path in target_paths
            ),
        )
    stale: list[str] = []
    if target_paths:
        absent, branch_differing = _file_states(
            session, repo, {path: baseline.files[path] for path in target_paths}, TEMPLATE_BRANCH
        )
        stale = sorted({*absent, *branch_differing})
    head = str(pull["head"]["sha"])
    removed, restored = (
        _branch_drift(session, repo, default_head, head, baseline)
        if default_head is not None
        else ([], [])
    )
    changes = (
        *(f"add {path}" if path in missing_set else f"update {path}" for path in stale),
        *(f"remove {path}" for path in removed),
        *(f"restore {path}" for path in restored),
    )
    return default_head, target_paths, changes


def _push_files(
    session: GitHubSession,
    writer: RouteWriter,
    ctx: RowContext,
    baseline: Baseline,
    paths: list[str],
    base_head: str,
    parent: str,
    branch_exists: bool,
) -> str | None:
    """Write `paths` over `base_head`'s tree in one commit on `TEMPLATE_BRANCH` after `parent`.
    With no path, the commit takes the tree of `base_head` and the run writes no tree, because
    GitHub refuses a tree write with no entry. In a plan it gives None."""
    repo = ctx.repo
    base_commit = session.rest("GET", f"/repos/{repo}/git/commits/{base_head}")
    tree_sha = str(base_commit["tree"]["sha"])
    if paths:
        tree = writer.rest(
            "template-tree",
            f"/repos/{repo}/git/trees",
            {
                "base_tree": tree_sha,
                "tree": [
                    {
                        "path": path,
                        "mode": _FILE_MODE,
                        "type": "blob",
                        "content": baseline.files[path],
                    }
                    for path in paths
                ],
            },
        )
        tree_sha = str(tree["sha"]) if tree else "<tree>"
    created = writer.rest(
        "template-commit",
        f"/repos/{repo}/git/commits",
        {"message": TEMPLATE_PULL_TITLE, "tree": tree_sha, "parents": [parent]},
    )
    head = str(created["sha"]) if created else None
    if branch_exists:
        writer.rest(
            "template-branch-update",
            f"/repos/{repo}/git/refs/heads/{TEMPLATE_BRANCH}",
            {"sha": head, "force": True},
        )
    else:
        writer.rest(
            "template-branch-create",
            f"/repos/{repo}/git/refs",
            {"ref": f"refs/heads/{TEMPLATE_BRANCH}", "sha": head},
        )
    return head


def _checks_row(
    ctx: RowContext, number: int, summary: CheckVerdictSummary | None, changes: tuple[str, ...]
) -> Row:
    """Row 9 from `gh pr checks` output on the template pull request."""
    name = "Template pull request"
    if summary is None:
        return Row(
            9,
            name,
            RowState.WAITING,
            changes=changes,
            reason=f"#{number}: timed out waiting for checks",
        )
    if summary.unread_reason:
        return Row(
            9,
            name,
            RowState.FAILED,
            changes=changes,
            reason=f"#{number}: {summary.unread_reason}",
        )
    failed = sorted(
        {
            item.name
            for item in summary.items
            if item.bucket in {CheckBucket.FAIL, CheckBucket.CANCEL}
        }
    )
    if failed:
        return Row(
            9,
            name,
            RowState.FAILED,
            changes=changes,
            reason=f"#{number}: failed checks {', '.join(failed)}",
        )
    if summary.reports_nothing or summary.pending_count > 0 or summary.unread_count > 0:
        return Row(
            9,
            name,
            RowState.WAITING,
            changes=changes,
            reason=f"#{number}: its checks have not ended",
        )
    ctx.checks_passed = True
    ctx.successful_checks, ctx.skipped_checks = _successful_and_skipped(summary)
    passed = sorted({item.name for item in summary.items})
    state = RowState.APPLIED if changes else RowState.WAITING
    return Row(
        9,
        name,
        state,
        changes=changes,
        reason=f"#{number}: checks passed: {', '.join(passed)}",
    )


def _record_open_pull_checks(ctx: RowContext, pull: dict[str, Any] | None, repo: str) -> None:
    """Record `successful_checks` and `skipped_checks` when an open template PR still waits."""
    if pull is None or not ctx.options.wait_for_checks:
        return
    summary = read_pr_checks(int(pull["number"]), repo)
    if not summary.unread_reason:
        ctx.successful_checks, ctx.skipped_checks = _successful_and_skipped(summary)


def template_row(
    session: GitHubSession,
    writer: RouteWriter,
    ctx: RowContext,
    baseline: Baseline,
    template: str,
) -> tuple[Row, tuple[str, ...]]:
    """Row 9, writing missing and differing baseline files (#7411), and returning the paths of
    the files that the repository owns and holds with other text, which stay (#7873).

    When no file needs a write, the row reads the checks of the open template pull request
    so row 10 finds the evidence of a pull request that still waits (#7318). A merged or closed
    template pull request gives row 10 no check, because a name that its head reported can be a name
    that no workflow reports now (#7476).
    """
    name = "Template pull request"
    repo = ctx.repo
    missing, differing = _file_states(
        session, repo, baseline.files, ctx.default_branch, baseline.repository_owned
    )
    baseline, differing, kept = _without_held(baseline, missing, differing)
    pull = open_pull(session, repo, ctx.options.repo.owner)
    default_head, target_paths, changes = _template_changes(
        session, repo, ctx.default_branch, baseline, missing, differing, pull
    )
    ctx.template_adds_nothing = not target_paths
    if not target_paths and not changes:
        _record_open_pull_checks(ctx, pull, repo)
        return Row(9, name, RowState.PRESENT), kept
    head = str(pull["head"]["sha"]) if pull else None
    if changes:
        if default_head is None:
            reason = f"{repo} has no commit on {ctx.default_branch}"
            return Row(9, name, RowState.NOT_READABLE, reason=reason), kept
        parent = head or default_head
        branch_exists = pull is not None or _branch_sha(session, repo, TEMPLATE_BRANCH) is not None
        head = _push_files(
            session, writer, ctx, baseline, target_paths, default_head, parent, branch_exists
        )
        if pull is None:
            body = _TEMPLATE_PULL_BODY.format(template=template, ref=baseline.ref)
            pull = writer.rest(
                "template-pull",
                f"/repos/{repo}/pulls",
                {
                    "title": TEMPLATE_PULL_TITLE,
                    "head": TEMPLATE_BRANCH,
                    "base": ctx.default_branch,
                    "body": body,
                    "draft": True,
                },
            )
    if pull is None or head is None:
        return Row(9, name, RowState.PENDING, changes=changes), kept
    existing_reviewers = tuple(
        str(entry.get("login") or "")
        for entry in (pull.get("requested_reviewers") or ())
        if isinstance(entry, dict)
    )
    author = str((pull.get("user") or {}).get("login") or "")
    needed = missing_pull_reviewers(
        (ctx.options.repo.owner,), author=author, existing=existing_reviewers
    )
    if needed:
        writer.rest(
            "template-pull-reviewers",
            f"/repos/{repo}/pulls/{pull['number']}/requested_reviewers",
            {"reviewers": list(needed)},
        )
    ctx.template_pull = int(pull["number"])
    ctx.template_head = head
    if changes and not writer.confirm:
        return Row(9, name, RowState.PENDING, changes=changes), kept
    if not ctx.options.wait_for_checks:
        state = RowState.APPLIED if changes else RowState.WAITING
        return Row(9, name, state, changes=changes), kept
    summary = _watch_and_read_checks(repo, ctx.template_pull, wait=writer.confirm)
    return _checks_row(ctx, ctx.template_pull, summary, changes), kept


def _graphql_errors(answer: dict[str, Any] | None) -> str | None:
    """The first error message of a GraphQL answer, or None."""
    errors = (answer or {}).get("errors") or []
    return str(errors[0].get("message", "")) if errors else None


def _row_with_no_merge(ctx: RowContext, template_state: RowState) -> Row | None:
    """Row 11 when row 9 leaves nothing to merge in this run, else None. A pull request that adds
    no file to the default branch is not merged, because its merge would only add an empty
    commit."""
    name = "Ready"
    if template_state is RowState.PRESENT:
        return Row(11, name, RowState.PRESENT)
    if ctx.template_adds_nothing:
        return Row(11, name, RowState.SKIPPED, reason=_ADDS_NOTHING_REASON)
    if template_state is RowState.PENDING:
        return Row(
            11,
            name,
            RowState.PENDING,
            changes=("mark the template pull request ready", "turn on auto-merge"),
        )
    if ctx.template_pull is None or not ctx.checks_passed:
        return Row(
            11,
            name,
            RowState.SKIPPED,
            reason="the checks of the template pull request have not passed",
        )
    return None


def ready_row(
    session: GitHubSession, writer: RouteWriter, ctx: RowContext, template_state: RowState
) -> Row:
    """Row 11: after the checks of the template pull request pass, mark it ready and run
    `gh pr merge --auto --squash --match-head-commit` for the head that the checks ran on (D3).
    A head that moved after the checks waits for the next run."""
    no_merge = _row_with_no_merge(ctx, template_state)
    if no_merge is not None:
        return no_merge
    name = "Ready"
    pull = session.rest("GET", f"/repos/{ctx.repo}/pulls/{ctx.template_pull}")
    if pull.get("auto_merge") or pull.get("merged"):
        return Row(
            11,
            name,
            RowState.PRESENT,
            reason=f"#{ctx.template_pull} merges when its required checks pass",
        )
    node, head = str(pull["node_id"]), ctx.template_head or str(pull["head"]["sha"])
    if str(pull["head"]["sha"]) != head:
        return Row(
            11,
            name,
            RowState.WAITING,
            reason=f"#{ctx.template_pull} got a commit after its checks; the next run checks it",
        )
    changes: list[str] = []
    if pull.get("draft"):
        error = _graphql_errors(writer.graphql("pull-ready", _READY_MUTATION, {"id": node}))
        if error:
            return Row(11, name, RowState.FAILED, reason=error)
        changes.append(f"#{ctx.template_pull}: ready")
    merge_res = writer.run(
        "pull-merge",
        lambda: run_gh(
            [
                "pr",
                "merge",
                str(ctx.template_pull),
                "--repo",
                ctx.repo,
                "--auto",
                "--squash",
                "--match-head-commit",
                head,
            ],
            check=False,
            quiet=True,
        ),
        target=f"gh pr merge {ctx.template_pull}",
    )
    if not writer.confirm:
        return Row(11, name, RowState.PENDING, changes=(*changes, "turn on auto-merge"))
    if merge_res is not None and merge_res.returncode != 0:
        reason = (merge_res.stderr or merge_res.stdout or "").strip() or (
            f"gh pr merge exited with code {merge_res.returncode}"
        )
        step = PersonStep(
            f"Merge the template pull request #{ctx.template_pull}: {reason}", DOC_MERGE
        )
        return Row(11, name, RowState.PERSON, changes=tuple(changes), reason=reason, steps=(step,))
    return Row(
        11,
        name,
        RowState.APPLIED,
        changes=(*changes, f"#{ctx.template_pull}: auto-merge / merge requested"),
    )


__all__ = ["TEMPLATE_PULL_TITLE", "open_pull", "ready_row", "template_row"]
