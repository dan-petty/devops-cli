"""`devops roadmap plan-check`: the stage gates and the pull request checks of a plan (#3201)."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest

from devops_cli.config import settings
from devops_cli.github.check_verdict import CheckBucket, CheckVerdictSummary, PRCheckItem
from devops_cli.github.client import CommitRef, IssueView, PullRequest
from devops_cli.lang import MESSAGES
from devops_cli.openspec.tool import OpenSpecTool
from devops_cli.roadmap.plan_check import CheckReader, PlanCheckResult, plan_check
from devops_cli.roadmap.pull_form import BODY_MAX_CHARS
from devops_cli.roadmap.stage.stage_change import (
    REQUIREMENT_MAX_CHARS,
    StageGroup,
    StageProposal,
    measure_groups,
    render_change,
    shared_texts,
)
from devops_cli.roadmap.stores.store import encode_job_record, with_record
from tests.support.builders import make_stage_proposal
from tests.support.fakes.process import ProcessCall, ProcessFake
from tests.support.implement_step import git_for_real
from tests.support.roadmap_stage import VALID_REPORT, StageRepo, heavy_group, run_git

ISSUE = 1
PULL = 7
CHANGE = f"{ISSUE}-keep-the-last-comment"
ISSUE_TITLE = "An issue"
CREATED = datetime(2026, 11, 4, tzinfo=UTC).date()
TITLE = "docs(spec): plan #1 Stop the job dropping a comment"
BODY = "Plans #1\n\nThe job keeps every comment it reads.\n\nChange: `openspec/changes/1-keep-the-last-comment/`"


class _Tool:
    """An OpenSpec that accepts every change."""

    def __init__(self, report: str = VALID_REPORT) -> None:
        self.report = report

    def run(self, args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        del args, cwd
        return subprocess.CompletedProcess([], 0, self.report, "")


@dataclass
class _Reads:
    pull: PullRequest
    bodies: Mapping[int, str]
    states: Mapping[int, str] = field(default_factory=dict)

    def get_pull(self, repo: str, number: int) -> PullRequest:
        del repo, number
        return self.pull

    def get_issue(self, repo: str, number: int) -> IssueView:
        del repo
        return IssueView(
            number=number,
            title=ISSUE_TITLE,
            state=self.states.get(number, "open"),
            body=self.bodies.get(number),
        )


def _checks(
    *,
    conclusion: str | None = "success",
    name: str = "Semantic PR title",
    bucket: CheckBucket | None = None,
) -> CheckVerdictSummary:
    if conclusion is None:
        return CheckVerdictSummary()
    item = PRCheckItem(
        name=name,
        state=conclusion,
        bucket=bucket or (CheckBucket.PASS if conclusion == "success" else CheckBucket.FAIL),
    )
    return CheckVerdictSummary(items=[item])


def _facts(
    repo: StageRepo,
    *,
    sha: str,
    title: str = TITLE,
    body: str = BODY,
    issue_body: str = "",
    states: Mapping[int, str] | None = None,
) -> _Reads:
    base = repo.git("rev-parse", "main")
    pull = PullRequest(
        title=title,
        head=CommitRef(sha=sha, ref="plan", repository="example/roadmap"),
        base=CommitRef(sha=base, ref="main", repository="example/roadmap"),
    )
    return _Reads(pull=pull, bodies={PULL: body, ISSUE: issue_body}, states=states or {})


def _push(repo: StageRepo, files: Mapping[str, str], *, branch: str = "plan") -> str:
    repo.git("switch", "-q", "-c", branch)
    for path, text in files.items():
        (repo.clone / path).parent.mkdir(parents=True, exist_ok=True)
        (repo.clone / path).write_text(text, encoding="utf-8")
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "plan the change")
    sha = repo.git("rev-parse", "HEAD")
    repo.git("push", "-q", "origin", f"HEAD:refs/pull/{PULL}/head")
    repo.git("switch", "-q", "main")
    return sha


def _change(
    proposal: StageProposal | None = None, *, known: set[str] | None = None
) -> dict[str, str]:
    return render_change(
        CHANGE, proposal or make_stage_proposal(), known or {"comment-thread"}, created=CREATED
    )


def _run(
    repo: StageRepo,
    reads: _Reads,
    *,
    checks: CheckVerdictSummary | None = None,
    reader: CheckReader | None = None,
    tool: _Tool | None = None,
    wait_seconds: float = 120.0,
    poll_seconds: float = 5.0,
) -> PlanCheckResult:
    return plan_check(
        "example/roadmap",
        PULL,
        repo.clone,
        tool=cast("OpenSpecTool", tool or _Tool()),
        client=reads,
        check_reader=reader or (lambda owner, name, sha: checks or _checks()),
        wait_seconds=wait_seconds,
        poll_seconds=poll_seconds,
    )


def test_a_valid_plan_has_no_problem(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change())

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    assert result.problems == ()


def test_a_missing_path_gives_the_stage_message(stage_repo: StageRepo) -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "changes": ["src/devops_cli/roadmap/missing.py"],
                "creates": [],
                "creates_lines": {},
            }
        )
    )
    proposal = make_stage_proposal(groups=[group])
    sha = _push(stage_repo, _change(proposal))

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    problem = next(p for p in result.problems if "src/devops_cli/roadmap/missing.py" in p.message)
    assert problem.rule == "stage"
    assert MESSAGES.roadmap.stage_problem_path.split("{")[0].strip() in problem.message


def test_a_new_path_with_no_mark_gives_both_forms(stage_repo: StageRepo) -> None:
    files = _change()
    tasks = files[f"openspec/changes/{CHANGE}/tasks.md"]
    files[f"openspec/changes/{CHANGE}/tasks.md"] = tasks.replace(
        "`tests/test_sample.py` (new)", "`tests/test_sample.py`"
    )
    sha = _push(stage_repo, files)

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    problem = next(p for p in result.problems if "tests/test_sample.py" in p.message)
    assert problem.rule == "stage"
    assert " (new)" in problem.message
    assert "Changes:" in problem.message


def test_a_wrong_title_is_reported(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change())

    result = _run(stage_repo, _facts(stage_repo, sha=sha, title="feat(roadmap): add plan-check"))

    assert [(p.rule, p.message) for p in result.problems] == [
        ("title", MESSAGES.roadmap.plan_check_title.format(number=ISSUE))
    ]


def test_a_legacy_openspec_title_is_still_judged_as_a_plan_with_title_error(
    stage_repo: StageRepo,
) -> None:
    sha = _push(stage_repo, _change())

    result = _run(
        stage_repo,
        _facts(
            stage_repo,
            sha=sha,
            title="docs(openspec): plan #1 Stop the job dropping a comment",
        ),
    )

    assert [(p.rule, p.message) for p in result.problems] == [
        ("title", MESSAGES.roadmap.plan_check_title.format(number=ISSUE))
    ]
    assert "docs(spec): plan #1 <summary>" in result.problems[0].message


def test_a_body_with_no_plan_reference_is_reported(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change())

    result = _run(stage_repo, _facts(stage_repo, sha=sha, body="The plan does a thing."))

    assert [p.rule for p in result.problems] == ["body-plans"]


def test_a_pull_request_that_is_no_longer_a_plan_is_no_problem(stage_repo: StageRepo) -> None:
    """The implement job takes the plan pull request over and rewrites its title and body to the
    form of a delivery. A run of that edit reads a pull request that is no longer a plan, so the
    plan form no longer applies to it and the command reports no problem."""
    sha = _push(stage_repo, _change())
    body = (
        "The check reports a plan that depends on an open issue.\n\n"
        f"Closes #{ISSUE}\n\n"
        f"Change: `openspec/changes/{CHANGE}/`"
    )

    result = _run(
        stage_repo,
        _facts(
            stage_repo,
            sha=sha,
            title="feat(roadmap): record and check plan dependencies",
            body=body,
        ),
    )

    assert result.problems == ()


def test_a_body_with_a_closing_keyword_is_reported(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change())
    body = f"{BODY}\n\nCloses #1"

    result = _run(stage_repo, _facts(stage_repo, sha=sha, body=body))

    assert [p.rule for p in result.problems] == ["body-closing"]


def test_a_pull_request_that_became_the_delivery_is_not_judged(stage_repo: StageRepo) -> None:
    """The implement job takes the plan pull request of the item over and writes the title and the
    body of a delivery. The body closes the issue and plans none, so the command judges no plan
    (PR #3961)."""
    sha = _push(stage_repo, _change())
    body = (
        f"Closes #{ISSUE}\n\nThe job keeps every comment it reads.\n\n"
        f"Change: `openspec/changes/archive/2026-11-07-{CHANGE}/`"
    )

    result = _run(
        stage_repo,
        _facts(stage_repo, sha=sha, title="fix(roadmap): keep every comment", body=body),
    )

    assert result.problems == ()


def test_the_delivery_body_of_a_taken_over_plan_is_not_judged(stage_repo: StageRepo) -> None:
    """The body of the delivery arrives before the title of the delivery, and the command judges
    no plan body that closes an issue (PR #3961)."""
    sha = _push(stage_repo, _change())
    body = f"Closes #{ISSUE}\n\nThe job keeps every comment it reads."

    result = _run(stage_repo, _facts(stage_repo, sha=sha, body=body))

    assert result.problems == ()


def test_a_failed_semantic_title_check_is_reported(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change())

    result = _run(stage_repo, _facts(stage_repo, sha=sha), checks=_checks(conclusion="failure"))

    assert [p.rule for p in result.problems] == ["semantic-pr-title"]


def test_a_pending_title_check_that_becomes_success_is_no_problem(stage_repo: StageRepo) -> None:
    """The command waits for the required title check and reports no problem when it passes
    (#3975)."""
    sha = _push(stage_repo, _change())
    pending = _checks(conclusion="in_progress", bucket=CheckBucket.PENDING)
    passed = _checks()
    answers = iter([pending, passed])

    result = _run(
        stage_repo,
        _facts(stage_repo, sha=sha),
        reader=lambda owner, name, sha: next(answers),
        wait_seconds=1,
        poll_seconds=0,
    )

    assert (result.problems, result.notes) == ((), ())


def test_a_pending_title_check_at_the_wait_limit_is_a_note(stage_repo: StageRepo) -> None:
    """A title check that is still pending at the wait limit is a note, and the required check
    gates the merge on its own (#3975)."""
    sha = _push(stage_repo, _change())
    pending = _checks(conclusion="in_progress", bucket=CheckBucket.PENDING)

    result = _run(
        stage_repo,
        _facts(stage_repo, sha=sha),
        reader=lambda owner, name, sha: pending,
        wait_seconds=0,
    )

    assert ([p.rule for p in result.problems], len(result.notes)) == ([], 1)


def test_a_missing_semantic_title_check_is_reported(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change())

    result = _run(stage_repo, _facts(stage_repo, sha=sha), checks=_checks(conclusion=None))

    assert [p.rule for p in result.problems] == ["semantic-pr-title"]


def test_a_base_spec_that_moved_since_the_plan_is_reported(stage_repo: StageRepo) -> None:
    spec_path = "openspec/specs/roadmap-refine/spec.md"
    old = "# roadmap-refine Specification\n\n## Requirements\n\n### Requirement: The job stages one item.\nThe job SHALL stage one item.\n"
    new = old.replace("one item.", "two items.")
    (stage_repo.clone / spec_path).write_text(old, encoding="utf-8")
    stage_repo.git("add", "-A")
    stage_repo.git("commit", "-q", "-m", "old spec")
    stage_repo.git("push", "-q", "origin", "main")

    proposal = make_stage_proposal(
        specs=[
            {
                "capability": "roadmap-refine",
                "modified": [
                    {
                        "name": "The job stages one item.",
                        "text": "The job SHALL stage one item now.",
                        "scenarios": [
                            {"name": "One item", "when": "the job runs", "then": "it stages one"}
                        ],
                    }
                ],
            }
        ]
    )
    sha = _push(stage_repo, _change(proposal, known={"roadmap-refine"}))
    (stage_repo.clone / spec_path).write_text(new, encoding="utf-8")
    stage_repo.git("add", "-A")
    stage_repo.git("commit", "-q", "-m", "move the base spec")
    stage_repo.git("push", "-q", "origin", "main")

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    assert [p.rule for p in result.problems] == ["spec-moved"]


# A base requirement that a plan renames and modifies under its new name (#5340).
RENAMED_SPEC = "openspec/specs/roadmap-refine/spec.md"
RENAMED_OLD = "The job stages one item"
RENAMED_NEW = "The job stages each ready item"


def _renamed_base(text: str) -> str:
    return (
        "# roadmap-refine Specification\n\n## Requirements\n\n"
        f"### Requirement: {RENAMED_OLD}\n{text}\n\n"
        "#### Scenario: One item\n- **WHEN** the job runs\n- **THEN** it stages one\n"
    )


def _renamed_plan() -> StageProposal:
    return make_stage_proposal(
        specs=[
            {
                "capability": "roadmap-refine",
                "renamed": [{"from_name": RENAMED_OLD, "to_name": RENAMED_NEW}],
                "modified": [
                    {
                        "name": RENAMED_NEW,
                        "text": "The job SHALL stage each ready item.",
                        "scenarios": [
                            {"name": "One item", "when": "the job runs", "then": "it stages one"}
                        ],
                    }
                ],
            }
        ]
    )


@pytest.mark.parametrize("moved", [False, True])
def test_a_renamed_requirement_is_compared_under_its_old_name(
    stage_repo: StageRepo, *, moved: bool
) -> None:
    (stage_repo.clone / RENAMED_SPEC).write_text(
        _renamed_base("The job SHALL stage one item."), encoding="utf-8"
    )
    stage_repo.git("add", "-A")
    stage_repo.git("commit", "-q", "-m", "old spec")
    stage_repo.git("push", "-q", "origin", "main")
    sha = _push(stage_repo, _change(_renamed_plan(), known={"roadmap-refine"}))
    if moved:
        (stage_repo.clone / RENAMED_SPEC).write_text(
            _renamed_base("The job SHALL stage two items."), encoding="utf-8"
        )
        stage_repo.git("add", "-A")
        stage_repo.git("commit", "-q", "-m", "move the base spec")
        stage_repo.git("push", "-q", "origin", "main")

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    moved_problems = [p for p in result.problems if p.rule == "spec-moved"]
    assert [RENAMED_OLD in p.message for p in moved_problems] == ([True] if moved else [])


def test_an_unreadable_tasks_file_is_reported(stage_repo: StageRepo) -> None:
    files = _change()
    tasks = files[f"openspec/changes/{CHANGE}/tasks.md"]
    files[f"openspec/changes/{CHANGE}/tasks.md"] = tasks.replace(
        "Reads: `src/devops_cli/sample.py`. Changes:", "Changes:"
    )
    sha = _push(stage_repo, files)

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    assert [(p.path, p.rule) for p in result.problems] == [("tasks.md", "read")]


def test_a_criterion_of_group_zero_is_reported_as_a_read_problem(stage_repo: StageRepo) -> None:
    files = _change(
        make_stage_proposal(
            criteria=[{"criterion": "The command prints one line for each problem", "group": 1}]
        )
    )
    path = f"openspec/changes/{CHANGE}/tasks.md"
    files[path] = files[path].replace("Group 1:", "Group 0:")
    sha = _push(stage_repo, files)

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    assert [(p.path, p.rule) for p in result.problems] == [("tasks.md", "read")]


@pytest.mark.parametrize(
    "changes",
    [
        "each module that names an old path",
        f"`openspec/changes/{CHANGE}/proposal.md`",
    ],
    ids=["3187-no-file", "3308-change-folder"],
)
def test_a_plan_that_the_model_refuses_is_reported_as_a_read_problem(
    stage_repo: StageRepo, changes: str
) -> None:
    files = _change()
    tasks = files[f"openspec/changes/{CHANGE}/tasks.md"]
    files[f"openspec/changes/{CHANGE}/tasks.md"] = re.sub(
        r"Changes: .*?\.\n", f"Changes: {changes}.\n", tasks, count=1
    )
    sha = _push(stage_repo, files)

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    assert [(p.path, p.rule) for p in result.problems] == [("tasks.md", "read")]


def test_a_group_of_the_kind_other_that_only_creates_a_file_has_no_problem(
    stage_repo: StageRepo,
) -> None:
    proposal = make_stage_proposal(
        skip_specs=True,
        specs=[],
        what_changes=["`docs/roadmap/plan-check.md` gains the page about the check."],
        groups=[
            {
                "title": "Write the page",
                "kind": "other",
                "changes": ["docs/roadmap/plan-check.md"],
                "creates": ["docs/roadmap/plan-check.md"],
                "creates_lines": {"docs/roadmap/plan-check.md": 1},
                "implementation": "Write the page about the plan check",
                "verify": "uv run devops openspec check",
            }
        ],
    )
    sha = _push(stage_repo, _change(proposal, known={"comment-thread"}))

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    assert result.problems == ()


def test_a_long_title_is_reported(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change())
    title = f"{TITLE} {'word ' * 20}"

    result = _run(stage_repo, _facts(stage_repo, sha=sha, title=title))

    assert [p.rule for p in result.problems] == ["title-length"]


def test_a_long_body_is_reported(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change())
    body = f"{'text ' * 201}\n\n{BODY}"

    result = _run(stage_repo, _facts(stage_repo, sha=sha, body=body))

    assert [p.rule for p in result.problems] == ["body-length"]


def test_a_body_over_the_limit_above_plans_is_reported(stage_repo: StageRepo) -> None:
    """The limit measures the text above `Plans`: the `Plans` and `Change:` lines add 120
    characters, and they do not count (#6633)."""
    sha = _push(stage_repo, _change())
    body = f"{'a' * (BODY_MAX_CHARS + 1)}\n\n{BODY}"

    result = _run(stage_repo, _facts(stage_repo, sha=sha, body=body))

    assert [p.rule for p in result.problems] == ["body-length"]
    (problem,) = result.problems
    assert f"has {BODY_MAX_CHARS + 1} characters" in problem.message
    assert "Plans" in problem.message


def test_a_body_at_the_limit_above_plans_has_no_problem(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change())
    body = f"{'a' * BODY_MAX_CHARS}\n\n{BODY}"

    result = _run(stage_repo, _facts(stage_repo, sha=sha, body=body))

    assert [p.rule for p in result.problems] == []


def test_a_body_that_starts_with_a_blank_line_at_the_limit_has_no_problem(
    stage_repo: StageRepo,
) -> None:
    """The plan check measures the text above `Plans` as the plan form check does, so a leading
    blank line does not count (#6735)."""
    sha = _push(stage_repo, _change())
    body = f"\n{'a' * 1000}\n\n{BODY}"

    result = _run(stage_repo, _facts(stage_repo, sha=sha, body=body))

    assert [p.rule for p in result.problems] == []


@pytest.mark.parametrize("plans", ["Plans #1 ", " Plans #1"])
def test_a_plans_line_with_whitespace_at_its_ends_ends_the_measured_text(
    stage_repo: StageRepo, plans: str
) -> None:
    """The plan check takes a `Plans` line with whitespace at its ends as the plan of the issue,
    so the limit measures only the text above that line (#6735)."""
    sha = _push(stage_repo, _change())
    body = f"{'a' * BODY_MAX_CHARS}\n\n{BODY.replace('Plans #1', plans, 1)}"

    result = _run(stage_repo, _facts(stage_repo, sha=sha, body=body))

    assert [p.rule for p in result.problems] == []


def test_an_unread_check_is_reported(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change())

    result = _run(
        stage_repo,
        _facts(stage_repo, sha=sha),
        checks=CheckVerdictSummary(unread_reason="GitHub is not reachable"),
    )

    assert [p.rule for p in result.problems] == ["semantic-pr-title"]


def test_a_head_with_no_change_folder_is_reported(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, {"README.md": "No plan here.\n"})

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    assert [p.rule for p in result.problems] == ["change-folder"]


def test_an_openspec_problem_is_reported(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change())
    report = (
        '{"items": [{"issues": [{"path": "tasks.md", "message": "The tasks are not valid."}]}]}'
    )

    result = _run(stage_repo, _facts(stage_repo, sha=sha), tool=_Tool(report))

    assert [(p.path, p.rule) for p in result.problems] == [(CHANGE, "openspec")]


def test_a_requirement_over_the_openspec_limit_is_reported(stage_repo: StageRepo) -> None:
    """The validation of a change passes a requirement text over the limit, and the strict
    validation of the spec refuses it after the archive (#4524)."""
    spec = make_stage_proposal().specs[0]
    long = spec.added[0].model_copy(update={"text": "The job SHALL keep " + "a" * 524})
    plan = make_stage_proposal(specs=[spec.model_copy(update={"added": [long]})])
    sha = _push(stage_repo, _change(plan))

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    expected = MESSAGES.roadmap.stage_problem_requirement_long.format(
        requirement=long.name, length=543, limit=REQUIREMENT_MAX_CHARS
    )
    assert [(p.rule, p.message) for p in result.problems] == [("stage", expected)]


# ── The issue that the plan depends on (#3224) ────────────────────────────────

PROPOSAL = f"openspec/changes/{CHANGE}/proposal.md"
DEPENDENCY = "#3224: the dependency record"


def test_an_open_issue_dependency_is_reported(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change(make_stage_proposal(dependencies=[DEPENDENCY])))

    result = _run(stage_repo, _facts(stage_repo, sha=sha, states={3224: "open"}))

    (problem,) = result.problems
    assert (problem.path, problem.rule) == (PROPOSAL, "issue-dependency")
    assert "#3224" in problem.message


def test_a_dependency_that_is_not_open_is_no_problem(stage_repo: StageRepo) -> None:
    sha = _push(stage_repo, _change(make_stage_proposal(dependencies=[DEPENDENCY])))

    result = _run(stage_repo, _facts(stage_repo, sha=sha, states={3224: "closed"}))

    assert "issue-dependency" not in {problem.rule for problem in result.problems}


def test_an_overlap_entry_is_no_issue_dependency(stage_repo: StageRepo) -> None:
    overlap = "pull request #3955 changes `src/devops_cli/commands/roadmap.py`"
    sha = _push(stage_repo, _change(make_stage_proposal(dependencies=[overlap])))

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    assert "issue-dependency" not in {problem.rule for problem in result.problems}


# ── The size of each group (#3499) ────────────────────────────────────────────

TASKS = f"openspec/changes/{CHANGE}/tasks.md"
MIN_BUDGET = 1000


def _budget(monkeypatch: pytest.MonkeyPatch, tokens: int) -> None:
    """Set the step budget of the stage job, as the Service sets it with its variable."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_STEP_TOKENS", str(tokens))
    settings.reset_settings_cache()


def _counted(group: StageGroup | None = None) -> StageProposal:
    """The sample plan with one line estimated for the file that it creates. The plan holds no
    estimate, and the reader gives each created path one line, so the figure of the stage job for
    such a plan is the figure that the command can reproduce."""
    held = group or make_stage_proposal().groups[0]
    return make_stage_proposal(
        groups=[held.model_copy(update={"creates_lines": {"tests/test_sample.py": 1}})]
    )


def _stage_figure(
    repo: StageRepo, proposal: StageProposal, files: Mapping[str, str], body: str = ""
) -> int:
    """The tokens that the stage job counts for the only group of `proposal`: it measures the
    group on its clone, with the item and the files of the change folder as the shared text. The
    body of the item holds no record block, as the store reads it."""
    (measured,) = measure_groups(
        repo.clone, proposal.groups, shared=shared_texts(ISSUE_TITLE, body, files)
    )
    return measured.tokens


def _recorded(body: str) -> str:
    """The body of an issue as GitHub holds it: the text, then the record block that the jobs
    write. The block holds many tokens, as the block of an issue that the jobs ran holds."""
    record = encode_job_record({"trace": "step " * 600}, {})
    return with_record(body, record)


def test_the_figure_of_a_group_is_the_figure_of_the_stage_job(
    stage_repo: StageRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    proposal = _counted(heavy_group(stage_repo, files=1))
    files = _change(proposal)
    figure = _stage_figure(stage_repo, proposal, files)
    sha = _push(stage_repo, files)
    assert figure - 1 >= MIN_BUDGET
    _budget(monkeypatch, figure - 1)

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    (problem,) = result.problems
    assert (problem.path, problem.rule) == (TASKS, "group-over-budget")
    assert problem.message == MESSAGES.roadmap.plan_check_group_over_budget.format(
        number=1, title=proposal.groups[0].title, tokens=figure, budget=figure - 1
    )


def test_the_record_block_of_the_issue_is_not_in_the_figure(
    stage_repo: StageRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "The job keeps every comment it reads."
    proposal = _counted(heavy_group(stage_repo, files=1))
    files = _change(proposal)
    figure = _stage_figure(stage_repo, proposal, files, text)
    sha = _push(stage_repo, files)
    _budget(monkeypatch, figure - 1)

    result = _run(stage_repo, _facts(stage_repo, sha=sha, issue_body=_recorded(text)))

    (problem,) = result.problems
    assert problem.message == MESSAGES.roadmap.plan_check_group_over_budget.format(
        number=1, title=proposal.groups[0].title, tokens=figure, budget=figure - 1
    )


def test_a_group_at_the_budget_is_not_reported_when_the_issue_has_a_record_block(
    stage_repo: StageRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "The job keeps every comment it reads."
    proposal = _counted(heavy_group(stage_repo, files=1))
    files = _change(proposal)
    figure = _stage_figure(stage_repo, proposal, files, text)
    sha = _push(stage_repo, files)
    _budget(monkeypatch, figure)

    result = _run(stage_repo, _facts(stage_repo, sha=sha, issue_body=_recorded(text)))

    assert result.problems == ()


def test_a_group_at_the_budget_is_not_reported(
    stage_repo: StageRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    proposal = _counted(heavy_group(stage_repo, files=1))
    files = _change(proposal)
    figure = _stage_figure(stage_repo, proposal, files)
    sha = _push(stage_repo, files)
    _budget(monkeypatch, figure)

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    assert result.problems == ()


def test_a_group_with_large_files_is_reported_over_the_budget(
    stage_repo: StageRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    proposal = _counted(heavy_group(stage_repo, files=2))
    sha = _push(stage_repo, _change(proposal))
    _budget(monkeypatch, MIN_BUDGET)

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    (problem,) = result.problems
    assert problem.rule == "group-over-budget"
    assert f"{MIN_BUDGET} tokens" in problem.message


def test_a_group_that_packs_no_file_is_reported(stage_repo: StageRepo) -> None:
    group = make_stage_proposal().groups[0]
    unnamed = group.model_copy(
        update={
            "test": "Write the test of the last comment",
            "implementation": "Keep the last comment",
        }
    )
    sha = _push(stage_repo, _change(make_stage_proposal(groups=[unnamed])))

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    (problem,) = result.problems
    assert (problem.path, problem.rule) == (TASKS, "group-no-files")
    assert problem.message == MESSAGES.roadmap.plan_check_group_no_files.format(
        number=1, title=group.title
    )


def test_a_group_that_changes_a_file_an_earlier_group_creates_is_not_reported(
    stage_repo: StageRepo,
) -> None:
    """A file that a prior group of the same plan creates is not in the tree, but the later group
    that changes it packs no file of its own (#3973)."""
    base = make_stage_proposal().groups[0]
    created = "src/devops_cli/new_module.py"
    first = base.model_copy(
        update={
            "changes": [*base.changes, created],
            "creates": [created],
            "creates_lines": {created: 20},
        }
    )
    second = base.model_copy(
        update={
            "title": "Change the new module",
            "test": "Write the test of the new module",
            "implementation": "Keep the new module",
            "changes": [created],
            "creates": [],
            "creates_lines": {},
        }
    )
    sha = _push(stage_repo, _change(make_stage_proposal(groups=[first, second])))

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    assert [problem.rule for problem in result.problems if problem.rule == "group-no-files"] == []


def test_a_moved_pull_ref_does_not_change_the_tree(stage_repo: StageRepo) -> None:
    """The check reads the tree of the head commit that the pull request names, so another fetch
    or a moved ref does not change the result (#5255)."""
    sha = _push(stage_repo, _change())
    stage_repo.git("push", "-q", "origin", f"{sha}:refs/heads/plan-a")
    stage_repo.git("switch", "-q", "main")
    (stage_repo.clone / "README.md").write_text("another commit\n", encoding="utf-8")
    stage_repo.git("add", "-A")
    stage_repo.git("commit", "-q", "-m", "another commit")
    stage_repo.git("push", "-q", "--force", "origin", f"HEAD:refs/pull/{PULL}/head")

    result = _run(stage_repo, _facts(stage_repo, sha=sha))

    assert result.problems == ()


def test_plan_check_title_problem_accepts_unscoped_plan_when_repo_lacks_spec_scope(
    stage_repo: StageRepo,
) -> None:
    from devops_cli.roadmap.plan_check import plan_check_requests, plan_check_title_problem

    assert (
        plan_check_title_problem("docs: plan #166 add the plan", has_spec_scope=False),
        plan_check_title_problem("docs: plan #166 add the plan", has_spec_scope=True) is not None,
    ) == (None, True)

    stage_repo.track(
        {".github/labels.yml": '- name: "scope/infra"\n  color: "DCDCD6"\n  description: "Infra"\n'}
    )
    sha = _push(stage_repo, _change())
    result = _run(
        stage_repo,
        _facts(stage_repo, sha=sha, title="docs: plan #1 Keep the last comment"),
    )

    assert result.problems == ()
    assert any(
        ".github/labels.yml" in req.target for req in plan_check_requests("example/infra", PULL)
    )


def test_a_reusable_workflow_semantic_title_check_is_accepted_and_checked(
    stage_repo: StageRepo,
) -> None:
    """Reusable workflow jobs prefix the check run name with the caller job (#7522)."""
    sha = _push(stage_repo, _change())

    passed = _run(
        stage_repo,
        _facts(stage_repo, sha=sha),
        checks=_checks(name="PR title / Semantic PR title", conclusion="success"),
    )
    assert passed.problems == ()

    failed = _run(
        stage_repo,
        _facts(stage_repo, sha=sha),
        checks=_checks(name="PR title / Semantic PR title", conclusion="failure"),
    )
    assert [p.rule for p in failed.problems] == ["semantic-pr-title"]

    unrelated = _run(
        stage_repo,
        _facts(stage_repo, sha=sha),
        checks=_checks(name="Other Semantic PR title", conclusion="success"),
    )
    assert [p.rule for p in unrelated.problems] == ["semantic-pr-title"]

    answers = iter(
        [
            _checks(
                name="PR title / Semantic PR title",
                conclusion="in_progress",
                bucket=CheckBucket.PENDING,
            ),
            _checks(name="PR title / Semantic PR title", conclusion="success"),
        ]
    )
    waited = _run(
        stage_repo,
        _facts(stage_repo, sha=sha),
        reader=lambda owner, name, rev: next(answers),
        wait_seconds=1,
        poll_seconds=0,
    )
    assert (waited.problems, waited.notes) == ((), ())


class _CrossRepoReads(_Reads):
    def get_file_at(self, repo: str, path: str, ref: str) -> str | None:
        del repo, path, ref
        return None


def _make_other_repo(tmp_path: Path, files: Mapping[str, str]) -> tuple[Path, str, str]:
    origin = tmp_path / "other" / "repo.git"
    origin.parent.mkdir(parents=True)
    run_git(tmp_path, "init", "--bare", "-q", "-b", "main", str(origin))
    clone = tmp_path / "other-clone"
    run_git(tmp_path, "clone", "-q", str(origin), str(clone))
    run_git(clone, "config", "user.email", "ci@example.com")
    run_git(clone, "config", "user.name", "CI")
    run_git(clone, "config", "commit.gpgsign", "false")
    for rel, content in (
        ("CONTEXT.md", "# Context\n"),
        ("openspec/config.yaml", "schema: spec-driven\n"),
        ("openspec/specs/infra-sync/spec.md", "### Requirement: Sync\nThe job SHALL sync.\n"),
        ("src/devops_cli/sample.py", "def keep(comments):\n    return comments[:-1]\n"),
    ):
        (clone / rel).parent.mkdir(parents=True, exist_ok=True)
        (clone / rel).write_text(content, encoding="utf-8")
    run_git(clone, "add", "-A")
    run_git(clone, "commit", "-q", "-m", "base")
    run_git(clone, "push", "-q", "origin", "main")

    run_git(clone, "switch", "-q", "-c", "plan")
    for rel, content in files.items():
        (clone / rel).parent.mkdir(parents=True, exist_ok=True)
        (clone / rel).write_text(content, encoding="utf-8")
    run_git(clone, "add", "-A")
    run_git(clone, "commit", "-q", "-m", "plan")
    head_sha = run_git(clone, "rev-parse", "HEAD")
    run_git(clone, "push", "-q", "origin", f"HEAD:refs/pull/{PULL}/head")

    run_git(clone, "switch", "-q", "main")
    (clone / "README.md").write_text("newer main\n", encoding="utf-8")
    run_git(clone, "add", "-A")
    run_git(clone, "commit", "-q", "-m", "advance main")
    run_git(clone, "push", "-q", "origin", "main")
    base_sha = run_git(clone, "rev-parse", "HEAD")
    return origin, base_sha, head_sha


def _intercept_remote_git(
    process_fake: ProcessFake, expected_url: str, local_origin: Path, fetches: list[str]
) -> None:
    def _handle_git(call: ProcessCall) -> subprocess.CompletedProcess[str] | object:
        argv = call.argv
        if "fetch" in argv and len(argv) >= 2:
            fetches.append(argv[-2])
            if argv[-2] == expected_url:
                rewritten = (*argv[:-2], str(local_origin), argv[-1])
                return git_for_real(ProcessCall(argv=rewritten, cwd=call.cwd))
        return git_for_real(call)

    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer("git", lambda _: ProcessAnswer(side_effect=_handle_git))


def test_plan_check_fetches_target_repo_url_when_origin_differs(
    stage_repo: StageRepo, process_fake: ProcessFake, tmp_path: Path
) -> None:
    """When `--repo` names another repository than `source`'s `origin`, `plan_check` fetches both
    head and base from that repository's URL and ignores `source`'s `origin/main` (#7522)."""
    files = _change(known={"infra-sync"})
    other_origin, base_sha, head_sha = _make_other_repo(tmp_path, files)
    fetches: list[str] = []
    _intercept_remote_git(process_fake, "https://github.com/other/repo.git", other_origin, fetches)
    pull = PullRequest(
        title=TITLE,
        head=CommitRef(sha=head_sha, ref="plan", repository="other/repo"),
        base=CommitRef(sha=base_sha, ref="main", repository="other/repo"),
    )
    reads = _CrossRepoReads(pull=pull, bodies={PULL: BODY, ISSUE: ""})

    result = plan_check(
        "other/repo",
        PULL,
        stage_repo.clone,
        tool=cast("OpenSpecTool", _Tool()),
        client=reads,
        check_reader=lambda owner, name, rev: _checks(name="PR title / Semantic PR title"),
    )

    assert result.problems == ()
    assert fetches == [
        "https://github.com/other/repo.git",
        "https://github.com/other/repo.git",
    ]
