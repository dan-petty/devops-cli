"""The check of a plan in the agent phase, before `publish` opens its pull request (#12055).

A plan can miss a text of the repository that says the opposite after the change, such as a second
requirement or a caller. The implement Job then builds the missing part or not, and a review finds
it some rounds later. A plan can also correct a failure that no real run reaches: the code of #11864
was complete before a person found that (#12087). So the phase runs the premise run, the search and
the confirm run of `review_confirm` on the plan as soon as the stage agent ends. They read a commit
of the clone that holds the base and the change folder. The stage agent gets the confirmed defects
one time, together with the findings of the text of the plan (`text_findings`). When it writes the
premise verdict `false`, `publish` returns the item.

In the trial of the search on 37 plans of the Service, the check held 19 plans, and each of them had
a real defect.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.pr_verdict import PullKind
from devops_cli.roadmap.stage.stage_plan_checks import false_premise
from devops_cli.roadmap.steps.review_confirm import premise_claims, settled_replies
from devops_cli.roadmap.steps.review_facts import ReplyVerdict, ReviewCase, Reviewer, ReviewReply

_OPERATION = "roadmap.stage.plan_review"


@dataclass(frozen=True)
class WrittenPlan:
    """The commit that holds the plan of the agent, and the text of each Markdown file by path."""

    commit: str
    files: dict[str, str]


def _commit_plan(clone: Path, base: str, folder: str) -> str:
    """A commit on `base` with the files of `folder` as they are in `clone`. No branch names it. The
    index starts from `base`, so the commit holds no edit of the agent outside `folder`. The clone
    gets its own index back, so `publish` also gets a plan file that an ignore rule matches."""
    own = git(clone, "write-tree", operation=_OPERATION)
    git(clone, "read-tree", base, operation=_OPERATION)
    git(clone, "add", "-A", "--", folder, operation=_OPERATION)
    tree = git(clone, "write-tree", operation=_OPERATION)
    git(clone, "read-tree", own, operation=_OPERATION)
    return git(
        clone,
        *("commit-tree", "--no-gpg-sign", tree, "-p", base, "-m", "The plan"),
        operation=_OPERATION,
    )


def read_plan(clone: Path, base: str, folder: str) -> WrittenPlan | None:
    """The plan in `folder` of `clone`. None when there is nothing to check: no change in the
    folder, or a plan that finds the premise of the item false."""
    commit = _commit_plan(clone, base, folder)
    changed = git(
        clone,
        *("diff", "--name-only", "--diff-filter=d", base, commit, "--", folder),
        operation=_OPERATION,
    )
    files = {
        path: git(clone, "show", f"{commit}:{path}", operation=_OPERATION)
        for path in changed.splitlines()
        if path.endswith(".md")
    }
    return None if not files or false_premise(files) else WrittenPlan(commit, files)


def review_plan(
    clone: Path, base: str, folder: str, plan: WrittenPlan, *, item: int, title: str, body: str
) -> tuple[str, ...]:
    """The defects that the premise run, the search and the confirm run find in `plan` for the item
    `item`."""
    case = ReviewCase(
        kind=PullKind.PLAN,
        # The plan has no pull request yet, so an error text of a run names the item.
        pull=item,
        title=title,
        issue=f"#{item} {title}\n\n{body}",
        plan="\n\n".join(f"=== {path} ===\n{text}" for path, text in plan.files.items()),
        diff=git(clone, "diff", base, plan.commit, "--", folder, operation=_OPERATION),
        files=tuple(plan.files),
    )
    unread = ReviewReply(verdict=ReplyVerdict.MERGEABLE, reason="No reviewer read the plan yet.")
    settled = settled_replies(
        case,
        {Reviewer.DEFECTS: unread},
        source=clone,
        head=plan.commit,
        premise=premise_claims(case, source=clone, head=plan.commit),
    )
    reply = settled[Reviewer.DEFECTS]
    if reply.verdict is ReplyVerdict.MERGEABLE:
        return ()
    return tuple(each.note for each in reply.evidence)


def plan_changed(clone: Path, commit: str, folder: str) -> bool:
    """Whether the files of `folder` in `clone` differ from those of `commit`."""
    git(clone, "add", "-A", "--", folder, operation=_OPERATION)
    names = git(
        clone, "diff", "--cached", "--name-only", commit, "--", folder, operation=_OPERATION
    )
    return bool(names)


__all__ = ["WrittenPlan", "plan_changed", "read_plan", "review_plan"]
