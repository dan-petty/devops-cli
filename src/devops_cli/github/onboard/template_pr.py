"""Rows 9 and 11: the template pull request, its checks, its ready mark and its merge (D3).

Row 9 writes each template file that the repository lacks to `TEMPLATE_BRANCH` with the Git data
API, in one tree and one commit, opens the draft pull request (AGENTS.md rule 6), and polls the
checks of its head with `gh pr checks` for at most 15 minutes. A file that the repository holds
keeps its text, also when it differs from the render: the repository owns it, and the render at
the version of `.copier-answers.yml` cannot tell a local change from a stale file. Renovate brings
each new tag of the template with `copier update`, a 3-way merge that keeps local text and leaves
conflict markers where the template changes the lines of a local change (#8334). The branch is
always the default head plus one commit: the commit takes the default head as its parent, and a
run sends no write while the files of the pull request are the files that the repository lacks. A
repository that needs no write gives row 10 the checks of the head of its open
template pull request. A merged or closed template pull request gives row 10 no check: its head
ran the workflows of that time, and the first confirmed run already wrote its checks into the
live ruleset (#7476). Row 11 marks the pull request ready and runs
`gh pr merge --auto --squash --match-head-commit` for the head that the checks ran on. It does
not merge a pull request that adds no file to the default branch.
"""

from __future__ import annotations

import hashlib
import logging
import sys
from collections.abc import Iterable, Mapping
from dataclasses import replace
from io import StringIO
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import urlencode

import yaml

from devops_cli.config.constants import CONST_GITHUB_WORKFLOWS_DIR
from devops_cli.core.polling import poll
from devops_cli.github.check_verdict import CheckBucket, CheckVerdictSummary, read_pr_checks
from devops_cli.github.client import missing_pull_reviewers
from devops_cli.github.onboard.baseline import SETTINGS_FILE
from devops_cli.github.onboard.model import DOC_MERGE, PersonStep, Row, RowContext, RowState
from devops_cli.github.onboard.routes import TEMPLATE_BRANCH
from devops_cli.github.rate_limiter import run_gh

if TYPE_CHECKING:
    from devops_cli.github.onboard.baseline import Baseline
    from devops_cli.github.onboard.routes import RouteWriter
    from devops_cli.github.session import GitHubSession

logger = logging.getLogger(__name__)

TEMPLATE_PULL_TITLE: Final[str] = "ci: add the files of the repository template"
_TEMPLATE_PULL_BODY: Final[str] = (
    "Add the files of the repository template of {template} at {ref} that the repository lacks. "
    "A file that the repository holds keeps its text. "
    "`devops repos onboard` renders the template with Copier and Renovate brings each new tag of "
    "the template with `copier update`."
)
_FILE_MODE: Final[str] = "100644"
# Why rows 9 to 11 take nothing from the template for a repository of `github.leaf_repositories`.
LEAF_REASON: Final[str] = "the repository is in github.leaf_repositories"
# Why row 11 does not merge a template pull request that the default branch needs no file of.
_ADDS_NOTHING_REASON: Final[str] = (
    "the template pull request adds no file to the default branch, so the run does not merge it; "
    "row 9 closes it"
)
# The check runs of a new pull request start within a minute and end within a few on GitHub's
# runners; a wait past this bound leaves the row waiting, and the next run goes on.
_CHECKS_WAIT_SECONDS: Final[float] = 900.0
_CHECKS_WATCH_INTERVAL_SECONDS: Final[int] = 15
# The exit code of a check verdict while a check is pending, so the wait reads the checks again.
_PENDING_EXIT_CODE: Final[int] = 8
_READY_MUTATION: Final[str] = (
    "mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id}) "
    "{ pullRequest { isDraft } } }"
)


def _object_format(sha: str) -> str:
    """The object format of a repository, from the object ID of one of its tree entries: SHA-256
    gives 64 hexadecimal characters, and SHA-1 gives 40."""
    return "sha256" if len(sha) == 64 else "sha1"


def _blob_sha(text: str, object_format: str = "sha1") -> str:
    """The object ID that git gives a file that holds `text`, in the object format of the
    repository: SHA-1 gives 40 hexadecimal characters, and SHA-256 gives 64 (#10921)."""
    data = text.encode()
    content = b"blob %d\0" % len(data) + data
    if object_format == "sha256":
        return hashlib.sha256(content).hexdigest()
    return hashlib.sha1(content, usedforsecurity=False).hexdigest()


def _file_states(
    session: GitHubSession, repo: str, files: dict[str, str], ref: str | None
) -> tuple[list[str], list[str]]:
    """The files that `ref` lacks, and the files that it holds with other text. A branch with no
    commit (`ref` is None) lacks each file.

    One tree read answers for each file: a read of each file waits for its turn on the request
    ledger (#10497). The comparison hashes each rendered file with the object format of the
    repository, which the object ID of its tree entry gives (#10921). A link, a folder or a
    submodule at a path has another object ID than the file, so it counts as other text.
    """
    if ref is None:
        return list(files), []
    tree = session.client.tree_at(repo, ref)
    held = {entry.path: entry.sha for entry in tree.tree}
    missing: list[str] = []
    kept: list[str] = []
    for path, text in files.items():
        if path in held:
            if held[path] != _blob_sha(text, _object_format(held[path])):
                kept.append(path)
        # A cut tree does not say that `ref` lacks a path, so ask for that path.
        elif not tree.truncated or (
            (live := session.client.get_file_at(repo, path, ref)) is None
            and not session.client.path_exists_at(repo, path, ref)
        ):
            missing.append(path)
        elif live != text:
            kept.append(path)
    return missing, kept


def removed_paths(
    session: GitHubSession, repo: str, paths: list[str], ref: str | None
) -> dict[str, str]:
    """Map each path of `paths` that a commit in the history of `ref` deleted to that commit.

    `paths` lack at `ref`, so the newest commit that changes one is the commit that removed it,
    and the repository did that on purpose (#9161). A path that no commit ever held is not in the
    answer. A branch with no commit (`ref` is None) has no history that removed a file.
    """
    removed: dict[str, str] = {}
    if ref is None:
        return removed
    for path in paths:
        sha = session.client.last_commit_of_path(repo, path, ref)
        if sha is not None:
            removed[path] = sha
            logger.info(
                "%s: skip %s, commit %s removed it from the default branch", repo, path, sha
            )
    return removed


def _reports(workflow: str, check: str) -> bool:
    """Whether a job of the workflow text `workflow` reports the check `check`: the name of the
    job, else its ID, and for a job that calls a reusable workflow, `<name> / <called job>`."""
    jobs = (yaml.safe_load(workflow) or {}).get("jobs") or {}
    for job_id, job in jobs.items():
        name = str(job.get("name") or job_id)
        if check.startswith(f"{name} / ") if "uses" in job else check == name:
            return True
    return False


def unreported_checks(
    session: GitHubSession,
    repo: str,
    ref: str | None,
    files: Mapping[str, str],
    checks: Iterable[str],
    *,
    leaf: bool = False,
) -> dict[str, str]:
    """Each check of `checks` that the repository cannot report, with the reason: each workflow of
    the rendered `files` that reports it is one that row 9 does not write. That is a workflow that
    a commit removed from `ref`, the default branch (#9161, #10416), and each workflow of a `leaf`
    repository, which takes no template file (#10498)."""
    reasons: dict[str, str] = {}
    if ref is None:
        return reasons
    for check in checks:
        workflows = [
            path
            for path, text in files.items()
            if path.startswith(CONST_GITHUB_WORKFLOWS_DIR) and _reports(text, check)
        ]
        if leaf and workflows:
            reasons[check] = LEAF_REASON
            continue
        missing = [path for path in workflows if not session.client.path_exists_at(repo, path, ref)]
        if not missing or len(missing) < len(workflows):
            continue
        removed = removed_paths(session, repo, missing, ref)
        if len(removed) == len(missing):
            reasons[check] = ", ".join(
                f"commit {sha[:7]} removed {path}" for path, sha in removed.items()
            )
    return reasons


def drop_empty_check_rules(ruleset: dict[str, Any]) -> None:
    """Remove from `ruleset` each required checks rule that requires no check: the removal of an
    unreported check can leave such a rule, and it has no effect (#10427)."""
    rules = ruleset.get("rules") or []
    for index in reversed(range(len(rules))):
        rule = rules[index]
        if rule["type"] == "required_status_checks" and not (rule.get("parameters") or {}).get(
            "required_status_checks"
        ):
            del rules[index]


def _files_to_write(
    session: GitHubSession, repo: str, ref: str | None, baseline: Baseline, paths: list[str]
) -> dict[str, str]:
    """The text of each file of `paths` that row 9 adds."""
    files = {path: baseline.files[path] for path in paths}
    if SETTINGS_FILE in files:
        files[SETTINGS_FILE] = _settings_to_write(session, repo, ref, baseline)
    return files


def _settings_to_write(
    session: GitHubSession, repo: str, ref: str | None, baseline: Baseline
) -> str:
    """The text of the settings file that row 9 adds: the render, without each required check that
    the repository cannot report. A ruleset that requires such a check blocks each pull request
    after `--confirm` applies the file (#10427). The comments of the render stay."""
    from ruamel.yaml import YAML

    text = baseline.files[SETTINGS_FILE]
    editor = YAML()
    editor.preserve_quotes = True
    editor.width = sys.maxsize
    editor.indent(mapping=2, sequence=4, offset=2)
    settings = editor.load(text)
    rulesets = settings.get("rulesets") or []
    required = [
        (rule.get("parameters") or {}).get("required_status_checks") or []
        for ruleset in rulesets
        for rule in ruleset.get("rules") or ()
        if rule["type"] == "required_status_checks"
    ]
    checks = [str(entry["context"]) for entries in required for entry in entries]
    unreported = unreported_checks(session, repo, ref, baseline.files, checks)
    if not unreported:
        return text
    for entries in required:
        for index in reversed(range(len(entries))):
            if entries[index]["context"] in unreported:
                del entries[index]
    for ruleset in rulesets:
        drop_empty_check_rules(ruleset)
    out = StringIO()
    editor.dump(settings, out)
    return out.getvalue()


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


def _watch_and_read_checks(repo: str, number: int, *, wait: bool) -> CheckVerdictSummary:
    """Read the checks of pull request `number` with `gh pr checks`. With `wait`, read them again
    each `_CHECKS_WATCH_INTERVAL_SECONDS` while a check is pending, for at most
    `_CHECKS_WAIT_SECONDS` (15 minutes), and give back the last read (#10921).
    """
    if not wait:
        return read_pr_checks(number, repo)
    return poll(
        lambda: read_pr_checks(number, repo),
        lambda summary: summary.exit_code != _PENDING_EXIT_CODE,
        interval=_CHECKS_WATCH_INTERVAL_SECONDS,
        timeout=_CHECKS_WAIT_SECONDS,
        on_timeout=lambda last: last,
    )


def _pull_files(
    session: GitHubSession, repo: str, default_head: str, branch_head: str
) -> dict[str, str]:
    """Map each file that the pull request changes to its status: the files of `branch_head`
    since its merge base with `default_head`, as the diff of the pull request shows them."""
    pages = session.paginate(
        f"/repos/{repo}/compare/{default_head}...{branch_head}?per_page=100", iterable_key="files"
    )
    return {str(entry["filename"]): str(entry.get("status") or "") for entry in pages}


def _template_changes(
    session: GitHubSession,
    repo: str,
    default_head: str | None,
    baseline: Baseline,
    missing: list[str],
    pull: dict[str, Any] | None,
) -> tuple[str, ...]:
    """The change lines of row 9. `baseline` holds the files that the repository lacks. With an
    open pull request, a line names each of them that the branch lacks or holds with other text,
    and each other file that the pull request changes: the branch holds it from an older run."""
    if pull is None:
        return tuple(f"add {path}" for path in missing)
    stale: list[str] = []
    if missing:
        absent, branch_differing = _file_states(
            session, repo, baseline.files, str(pull["head"]["sha"])
        )
        stale = sorted({*absent, *branch_differing})
    extra = (
        _pull_files(session, repo, default_head, str(pull["head"]["sha"]))
        if default_head is not None
        else {}
    )
    return (
        *(f"add {path}" for path in stale),
        *(
            f"{'remove' if status == 'added' else 'restore'} {path}"
            for path, status in sorted(extra.items())
            if path not in baseline.files
        ),
    )


def _push_files(
    session: GitHubSession,
    writer: RouteWriter,
    ctx: RowContext,
    baseline: Baseline,
    paths: list[str],
    base_head: str,
    branch_exists: bool,
) -> str | None:
    """Write `paths` over `base_head`'s tree in one commit on `TEMPLATE_BRANCH`, with `base_head`
    as its parent, so the branch is the default head plus this commit. An older branch moves to it
    with a forced update. With no path, the commit takes the tree of `base_head` and the run writes
    no tree, because GitHub refuses a tree write with no entry. In a plan it gives None."""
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
        {"message": TEMPLATE_PULL_TITLE, "tree": tree_sha, "parents": [base_head]},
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
    ctx: RowContext, number: int, summary: CheckVerdictSummary, changes: tuple[str, ...]
) -> Row:
    """Row 9 from the checks of the head of the template pull request: `waiting` while a check
    does not end, `failed` on a failed check, and otherwise the passed check runs to row 10."""
    name = "Template pull request"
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


def _request_pull_reviewers(writer: RouteWriter, ctx: RowContext, pull: dict[str, Any]) -> None:
    """Request review from the repository owner unless the owner authored the pull request."""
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
            f"/repos/{ctx.repo}/pulls/{pull['number']}/requested_reviewers",
            {"reviewers": list(needed)},
        )


def _close_empty_pull(
    writer: RouteWriter,
    ctx: RowContext,
    pull: dict[str, Any],
    changes: tuple[str, ...],
    kept: tuple[str, ...],
) -> tuple[Row, tuple[str, ...]]:
    """Close an open template pull request whose head tree changes no file (#7888)."""
    number = int(pull["number"])
    all_changes = (*changes, f"close #{number}")
    writer.rest("template-pull-close", f"/repos/{ctx.repo}/pulls/{number}", {"state": "closed"})
    if not writer.confirm:
        return Row(9, "Template pull request", RowState.PENDING, changes=all_changes), kept
    return (
        Row(
            9,
            "Template pull request",
            RowState.APPLIED,
            changes=all_changes,
            reason=f"closed #{number}: changes no file",
        ),
        kept,
    )


def template_row(
    session: GitHubSession,
    writer: RouteWriter,
    ctx: RowContext,
    baseline: Baseline,
    template: str,
) -> tuple[Row, tuple[str, ...]]:
    """Row 9, writing the baseline files that the repository lacks (#8334), closing an open
    template pull request when it changes no file (#7888), and returning the paths of the files
    that the repository holds with other text, which stay.

    When no file needs a write and no close runs, the row reads the checks of the open template
    pull request so row 10 finds the evidence of a pull request that still waits (#7318). A
    merged or closed template pull request gives row 10 no check, because a name that its head
    reported can be a name that no workflow reports now (#7476).
    """
    name = "Template pull request"
    repo = ctx.repo
    # One commit for the reads and for the base of the tree: a file that the default branch gains
    # in between must not be written over.
    default_head = _branch_sha(session, repo, ctx.default_branch)
    missing, differing = _file_states(session, repo, baseline.files, default_head)
    removed = removed_paths(session, repo, missing, default_head)
    missing = [path for path in missing if path not in removed]
    baseline = replace(
        baseline, files=_files_to_write(session, repo, default_head, baseline, missing)
    )
    pull = open_pull(session, repo, ctx.options.repo.owner)
    changes = _template_changes(session, repo, default_head, baseline, missing, pull)
    ctx.template_adds_nothing = not missing
    kept = (*differing, *(f"{path} (removed by commit {sha[:7]})" for path, sha in removed.items()))
    if not missing and not changes:
        _record_open_pull_checks(ctx, pull, repo)
        if pull is not None and default_head is not None:
            return _close_empty_pull(writer, ctx, pull, changes, kept)
        return Row(9, name, RowState.PRESENT), kept
    head = str(pull["head"]["sha"]) if pull else None
    if changes:
        if default_head is None:
            reason = f"{repo} has no commit on {ctx.default_branch}"
            return Row(9, name, RowState.NOT_READABLE, reason=reason), kept
        branch_exists = pull is not None or _branch_sha(session, repo, TEMPLATE_BRANCH) is not None
        head = _push_files(session, writer, ctx, baseline, missing, default_head, branch_exists)
        if not missing and pull is not None:
            return _close_empty_pull(writer, ctx, pull, changes, kept)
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
    _request_pull_reviewers(writer, ctx, pull)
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


__all__ = [
    "LEAF_REASON",
    "TEMPLATE_PULL_TITLE",
    "open_pull",
    "ready_row",
    "removed_paths",
    "template_row",
]
