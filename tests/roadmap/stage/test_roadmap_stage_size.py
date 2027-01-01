"""The persistent `stage.size` record and the `size_bucket` and `item_class` counter labels
(#4815)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.implement.implement_submit import _emit_implement_metrics
from devops_cli.roadmap.stage.stage import (
    LeftOut,
    Removal,
    StageApplied,
    StagedChange,
    StagePlan,
    StageTarget,
    StageWriter,
    _remove_staged,
    emit_stage_results,
)
from devops_cli.roadmap.stage.stage_left_out import LeftOutKind
from devops_cli.roadmap.stage.stage_size import (
    StageSize,
    item_class_of,
    plan_size,
    size_bucket_of,
)
from devops_cli.roadmap.stores.store import (
    STAGE_PLAN_KEYS,
    STAGE_REMOVAL_KEYS,
    CloseReason,
    ItemField,
    StageRecordKey,
)
from devops_cli.telemetry.instruments import (
    ROADMAP_STAGE_TOTAL,
    SERVICE_IMPLEMENT_FAILURES_TOTAL,
    SERVICE_IMPLEMENT_JOBS_TOTAL,
)
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.github import github_json
from tests.support.fakes.otlp import counter_value
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import STAGE_REPO, StageRepo

if TYPE_CHECKING:
    from tests.support.fakes.collector import FakeCollector
    from tests.support.fakes.github import GitHubApiFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

NOW = datetime(2026, 11, 15, 12, 0, tzinfo=UTC)
CHANGE_ROOT = "openspec/changes/1-sample-change"


def _tasks_document(groups: int, tasks_per_group: int, paths_per_group: int) -> str:
    sections: list[str] = ["# Tasks", ""]
    path_index = 0
    for group_num in range(1, groups + 1):
        reads = ", ".join(f"`src/mod_{path_index + i}.py`" for i in range(paths_per_group // 2))
        changes = ", ".join(
            f"`tests/test_{path_index + i}.py`"
            for i in range(paths_per_group // 2, paths_per_group)
        )
        path_index += paths_per_group
        sections.append(f"## {group_num}. Group {group_num}")
        sections.append("")
        sections.append(f"Reads: {reads}. Changes: {changes}.")
        sections.append("")
        for task_num in range(1, tasks_per_group + 1):
            sections.append(f"- [ ] {group_num}.{task_num} Task {task_num}")
        sections.append("")
    sections.append("## Criteria")
    sections.append("")
    sections.append("- Acceptance check")
    return "\n".join(sections)


def _spec_document(count: int) -> str:
    parts = ["# Capability", "", "## Purpose", "", "Spec purpose.", "", "## Requirements", ""]
    for index in range(1, count + 1):
        parts.extend(
            [
                f"### Requirement: req-{index}",
                f"Requirement {index}.",
                "",
                f"#### Scenario: scen-{index}",
                "- **WHEN** run",
                "- **THEN** ok",
                "",
            ]
        )
    return "\n".join(parts)


def test_stage_size_key_is_declared_and_kept_across_removals() -> None:
    assert "stage.size" in list(StageRecordKey)
    assert StageRecordKey.SIZE not in STAGE_PLAN_KEYS
    assert StageRecordKey.SIZE not in STAGE_REMOVAL_KEYS


def test_plan_size_counts_groups_tasks_requirements_and_distinct_paths() -> None:
    files = {
        f"{CHANGE_ROOT}/tasks.md": _tasks_document(groups=3, tasks_per_group=3, paths_per_group=4),
        f"{CHANGE_ROOT}/specs/alpha/spec.md": _spec_document(2),
        f"{CHANGE_ROOT}/specs/beta/spec.md": _spec_document(2),
    }

    measured = plan_size(files)

    assert measured == StageSize(groups=3, tasks=9, requirements=4, paths=12)


def test_plan_size_ignores_criteria_and_fenced_headings() -> None:
    tasks_md = """# Tasks

## 1. First

Reads: `src/a.py`. Changes: `tests/test_a.py`.

- [ ] 1.1 First task

## 2. Second

Reads: `src/a.py`. Changes: `tests/test_b.py`.

```markdown
## 3. Example
```

- [ ] 2.1 Second task

## Criteria

- Non-task criterion
"""

    measured = plan_size({f"{CHANGE_ROOT}/tasks.md": tasks_md})

    assert (measured.groups, measured.tasks, measured.paths) == (2, 2, 3)


def test_plan_size_ignores_a_reads_line_in_a_code_block() -> None:
    """A `Reads: ... Changes: ...` line inside a code block is no line of the group, so it adds no
    path to the size (#12402)."""
    tasks_md = """# Tasks

## 1. First

Reads: `src/a.py`. Changes: `tests/test_a.py`.

```text
Reads: `src/x.py`. Changes: `src/y.py`.
```

- [ ] 1.1 First task
"""

    measured = plan_size({f"{CHANGE_ROOT}/tasks.md": tasks_md})

    assert (measured.groups, measured.tasks, measured.paths) == (1, 1, 2)


def test_size_bucket_and_item_class_values_are_bounded() -> None:
    assert [size_bucket_of(count) for count in (0, 1, 2, 3, 4, 5, 7)] == [
        "none",
        "s",
        "m",
        "l",
        "l",
        "xl",
        "xl",
    ]
    assert item_class_of("feat(roadmap): add check") == "feat"
    assert item_class_of("security(ssh): verify host keys") == "chore"


def test_stage_one_writes_stage_size_and_remove_staged_keeps_it(
    github_api: GitHubApiFake,
    stage_repo: StageRepo,
) -> None:
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = store.seed_issue(
        "feat(roadmap): persist plan size",
        labels=("type/feature",),
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P2-Medium"},
    )
    branch = f"feat/{number}-persist-plan-size"
    item = store.item(number)
    assert item is not None
    github_api.route(
        "POST",
        f"/repos/{STAGE_REPO}/pulls",
        github_json({"number": 5, "html_url": "https://example.com/pull/5"}, status=201),
    )
    github_api.route(
        "POST",
        f"/repos/{STAGE_REPO}/issues/5/labels",
        github_json([{"name": "docs/spec"}]),
    )
    github_api.route("POST", f"/repos/{STAGE_REPO}/issues/5/comments", github_json({"id": 99}))
    files = {
        f"{CHANGE_ROOT}/tasks.md": _tasks_document(groups=3, tasks_per_group=3, paths_per_group=4),
        f"{CHANGE_ROOT}/specs/alpha/spec.md": _spec_document(2),
        f"{CHANGE_ROOT}/specs/beta/spec.md": _spec_document(2),
    }
    change = StagedChange(
        StageTarget(item, "feat", "persist-plan-size"),
        f"docs(spec): plan #{number} Persist plan size",
        f"Plans #{number}",
        files,
        True,
    )
    plan = StagePlan(
        STAGE_REPO, sha=stage_repo.origin_git("rev-parse", "HEAD").strip(), ready=(change,)
    )
    writer = StageWriter(store, stage_repo.clone, now=NOW)
    writer.begin(plan, {number})
    writer.settle(change.target, change)

    staged = store.item(number)
    assert staged is not None
    recorded = json.loads(staged.job_record[StageRecordKey.SIZE])
    assert recorded == {"groups": 3, "tasks": 9, "requirements": 4, "paths": 12}

    store.close(number, CloseReason.COMPLETED)
    closed_item = store.item(number)
    assert closed_item is not None
    _remove_staged(
        store, STAGE_REPO, stage_repo.clone, Removal(closed_item, branch, None, gone=True)
    )

    after_close = store.item(number)
    assert after_close is not None
    assert after_close.job_record.get(StageRecordKey.PR) is None
    assert json.loads(after_close.job_record[StageRecordKey.SIZE]) == recorded


def test_stage_and_implement_counters_emit_size_bucket_and_item_class(
    otlp: FakeCollector,
) -> None:
    GLOBAL_METRICS.reset()
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    staged_num = store.seed_issue(
        "feat(roadmap): two groups",
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P2-Medium"},
    )
    skipped_num = store.seed_issue(
        "security(ssh): verify host keys",
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P2-Medium"},
    )
    staged_item = store.item(staged_num)
    assert staged_item is not None
    change = StagedChange(
        StageTarget(staged_item, "feat", "two-groups"),
        f"docs(spec): plan #{staged_num} Two groups",
        f"Plans #{staged_num}",
        {
            f"{CHANGE_ROOT}/tasks.md": _tasks_document(
                groups=2, tasks_per_group=1, paths_per_group=2
            )
        },
        True,
    )
    plan = StagePlan(
        STAGE_REPO,
        ready=(change,),
        left_out=(
            LeftOut(
                skipped_num,
                "unlisted type",
                "security(ssh): verify host keys",
                kind=LeftOutKind.TITLE_TYPE,
            ),
        ),
    )

    emit_stage_results(plan, StageApplied(staged=(staged_num,)), STAGE_REPO)

    points = {
        (attrs["result"], attrs["reason"], attrs["size_bucket"], attrs["item_class"]): value
        for attrs, value in otlp.points(ROADMAP_STAGE_TOTAL.name)
    }
    assert points[("staged", "none", "m", "feat")] == 1.0
    assert points[("skipped", "title_type", "none", "chore")] == 1.0

    sized_num = store.seed_issue(
        "fix(roadmap): xl plan fails",
        fields={ItemField.STATUS: "In Progress", ItemField.PRIORITY: "P2-Medium"},
    )
    plain_num = store.seed_issue(
        "fix(roadmap): no recorded size",
        fields={ItemField.STATUS: "In Progress", ItemField.PRIORITY: "P2-Medium"},
    )
    sized_item = store.item(sized_num)
    plain_item = store.item(plain_num)
    assert sized_item is not None
    assert plain_item is not None
    store.set_marks(
        sized_item,
        {StageRecordKey.SIZE: StageSize(groups=5, tasks=5, requirements=1, paths=5).record},
    )
    sized_item = store.item(sized_num)
    assert sized_item is not None

    _emit_implement_metrics(STAGE_REPO, sized_item, "failed", FailureClass.TEST, 0, None)
    _emit_implement_metrics(STAGE_REPO, plain_item, "succeeded", None, 0, None)

    assert (
        counter_value(
            otlp,
            SERVICE_IMPLEMENT_FAILURES_TOTAL.name,
            {
                "class": FailureClass.TEST.value,
                "repo": STAGE_REPO,
            },
        )
        == 1.0
    )
    failure_label_keys = {
        frozenset(attributes)
        for attributes, _value in otlp.points(SERVICE_IMPLEMENT_FAILURES_TOTAL.name)
    }
    assert failure_label_keys == {frozenset({"class", "repo"})}
    assert (
        counter_value(
            otlp,
            SERVICE_IMPLEMENT_JOBS_TOTAL.name,
            {
                "repo": STAGE_REPO,
                "item_class": "fix",
                "size_bucket": "xl",
                "result": "failed",
            },
        )
        == 1.0
    )
    assert (
        counter_value(
            otlp,
            SERVICE_IMPLEMENT_JOBS_TOTAL.name,
            {
                "repo": STAGE_REPO,
                "item_class": "fix",
                "size_bucket": "none",
                "result": "succeeded",
            },
        )
        == 1.0
    )
