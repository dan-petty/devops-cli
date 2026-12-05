"""The gate over the steps before the merge of a change (#8585).

`unfinished_pre_merge_steps` reads the text of a `tasks.md`, and `change_tasks_paths` reads the file
list of a pull request, so both cases are pure. `read_pre_merge` reads each `tasks.md` through the
GitHub session, which `GitHubApiFake` answers.
"""

from __future__ import annotations

from typing import Final

from devops_cli.github.client import PullRequestFile
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.pre_merge import (
    change_tasks_paths,
    read_pre_merge,
    unfinished_pre_merge_steps,
)
from tests.support.fakes.github import GitHubApiFake, github_json, route_file

_REPO: Final = "dan-petty/devops-cli"
_HEAD: Final = "a" * 40
_ACTIVE: Final = "openspec/changes/8585-hold-a-merge-until-its-pre/tasks.md"
_ARCHIVED: Final = "openspec/changes/archive/2026-12-05-8585-hold-a-merge-until-its-pre/tasks.md"
_SECTION: Final = (
    "# Tasks\n\n"
    "## 1. The gate reads the unfinished steps of a change\n\n"
    "- [x] 1.1 Write the test\n\n"
    "## 2. Agent step before the merge\n\n"
    "{items}\n\n"
    "## Workflow follow-up\n\n"
    "- [ ] Review the diff in tuicr\n"
)


def _tasks(*items: str) -> str:
    """A `tasks.md` whose section `Agent step before the merge` holds `items`."""
    return _SECTION.format(items="\n".join(items))


def _file(path: str, status: str = "added") -> PullRequestFile:
    return PullRequestFile(filename=path, status=status)


def test_an_unticked_task_before_the_merge_is_a_step() -> None:
    """A plan that writes a step before the merge as a checkbox holds it until a person ticks it."""
    tasks = _tasks("- [x] 2.1 Read the cluster", "- [ ] Run the live move")

    steps = unfinished_pre_merge_steps(tasks)

    assert [step.text for step in steps] == ["[ ] Run the live move"]


def test_a_pending_item_before_the_merge_is_a_step() -> None:
    """`openspec/config.yaml` writes a check that only a person can run as a plain bullet, so the
    gate reads the plain items of the section and not the checkboxes alone."""
    tasks = _tasks(
        "- [x] 2.1 Read the cluster", "- Pending a person: move the volume of the database"
    )

    assert [step.text for step in unfinished_pre_merge_steps(tasks)] == [
        "Pending a person: move the volume of the database"
    ]


def test_a_numbered_step_with_no_checkbox_is_a_step() -> None:
    """The plan of `dan-petty/homelab#498` wrote its step before the merge as a numbered list with
    no checkbox, and the merge ran before the step: no tick records that a step ran, so it stands."""
    tasks = _tasks(
        "An agent with cluster access runs the live move before the merge.\n",
        "1. Confirm a completed backup.",
        "2. Run the runbook.",
        "   - Note: the runbook names the pause of Argo CD.",
    )

    assert [step.text for step in unfinished_pre_merge_steps(tasks)] == [
        "Confirm a completed backup.",
        "Run the runbook.",
    ]


def test_a_ticked_step_with_a_note_holds_no_step() -> None:
    """A note that nests under a ticked step is no step of its own."""
    tasks = _tasks("1. [x] Run the live move", "   - Verification: the pod runs on a worker")

    assert unfinished_pre_merge_steps(tasks) == ()


def test_a_complete_section_holds_no_step() -> None:
    """Every task of the section is ticked, and the section holds no pending item."""
    assert unfinished_pre_merge_steps(_tasks("- [x] 2.1 Run the live move", "- [X] 2.2 Read")) == ()


def test_an_unticked_task_outside_the_section_is_no_step() -> None:
    """A `tasks.md` with no heading that names a step before the merge holds no step at all."""
    tasks = "# Tasks\n\n## 2. The code\n\n- [ ] 2.1 Write the code\n"

    assert unfinished_pre_merge_steps(tasks) == ()


def test_a_pre_merge_heading_at_any_level_names_the_step() -> None:
    """The phrase `pre-merge` in a level-3 heading names a step before the merge too."""
    tasks = (
        "# Tasks\n\n### The pins resolve pre-merge\n\n- [ ] Pin the image\n\n"
        "## 2. The code\n\n- [ ] Write the code\n"
    )

    assert [step.text for step in unfinished_pre_merge_steps(tasks)] == ["[ ] Pin the image"]


def test_the_next_heading_ends_the_section() -> None:
    """`## Workflow follow-up` ends the section, so its unticked task is no step before the merge."""
    assert unfinished_pre_merge_steps(_tasks("- [x] 2.1 Run the live move")) == ()


def test_the_archived_path_of_a_folder_is_read() -> None:
    """The pull request that archives the change moves its `tasks.md`, so the archived path is the
    file at the head of the pull request."""
    files = [
        _file(_ACTIVE, status="removed"),
        _file(_ARCHIVED),
        _file("src/devops_cli/roadmap/pre_merge.py"),
    ]

    assert change_tasks_paths(files) == (_ARCHIVED,)


def test_the_active_path_of_a_folder_is_read() -> None:
    """A pull request that adds the active change folder alone is read there."""
    assert change_tasks_paths([_file(_ACTIVE)]) == (_ACTIVE,)


def test_a_file_list_with_no_change_folder_gives_no_path() -> None:
    """A pull request of the code alone names no plan, so the gate reads no file."""
    assert change_tasks_paths([_file("src/devops_cli/x.py", status="modified")]) == ()


def test_read_pre_merge_names_the_step_of_the_folder(github_api: GitHubApiFake) -> None:
    """The read gives the folder and its unfinished steps."""
    route_file(github_api, _REPO, _ACTIVE, _HEAD, _tasks("- [ ] Run the live move"))

    folders = read_pre_merge(get_github_session().client, _REPO, [_file(_ACTIVE)], _HEAD)

    assert [(folder.path, folder.holds) for folder in folders] == [(_ACTIVE, True)]
    assert "Run the live move" in folders[0].steps[0].text


def test_read_pre_merge_holds_a_folder_that_github_refuses(github_api: GitHubApiFake) -> None:
    """A read that fails cannot prove the plan clean, so the folder holds with its error."""
    github_api.route(
        "GET",
        f"/repos/{_REPO}/contents/{_ACTIVE}?ref={_HEAD}",
        github_json({"message": "Server Error"}, status=500),
    )

    folders = read_pre_merge(get_github_session().client, _REPO, [_file(_ACTIVE)], _HEAD)

    assert [(folder.path, folder.holds) for folder in folders] == [(_ACTIVE, True)]
    assert "500" in folders[0].error


def test_read_pre_merge_gives_no_folder_for_a_folder_with_no_tasks_md(
    github_api: GitHubApiFake,
) -> None:
    """GitHub answers no file for an absent, a binary or an oversized path, and the folder then
    holds no plan to judge."""
    assert read_pre_merge(get_github_session().client, _REPO, [_file(_ACTIVE)], _HEAD) == ()


def test_read_pre_merge_gives_no_folder_for_a_complete_section(
    github_api: GitHubApiFake,
) -> None:
    """A complete section names no step, so the folder does not come back and holds nothing."""
    route_file(github_api, _REPO, _ACTIVE, _HEAD, _tasks("- [x] Run the live move"))

    assert read_pre_merge(get_github_session().client, _REPO, [_file(_ACTIVE)], _HEAD) == ()


def test_a_job_block_marker_ends_the_section() -> None:
    """The text of a job block is no text of the section, so the unticked task below the marker
    of the block is no step before the merge, as `section_text` reads a body."""
    tasks = _tasks(
        "- [ ] Run the live move", "<!-- devops-roadmap-refine:start -->", "- [ ] A task"
    )

    assert [step.text for step in unfinished_pre_merge_steps(tasks)] == ["[ ] Run the live move"]
