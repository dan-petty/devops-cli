# Proposal: #11481

## Why

`devops roadmap refine` files a deferred part as a new issue whose body starts with `Split from #N.` and holds no `## Dependencies` section (`src/devops_cli/roadmap/refine/refine.py:6507`). `body_dependencies` reads that line as no dependency (`refine.py:1717`), so a deferred `task` part does not wait for the issue it came from. When its evidence needs the source issue, the task job can take it too early and record the text as a run that cannot answer. The fix makes refine declare the source dependency that the task row already reads (#11481).

## What Changes

- `_deferral_body` writes a `## Dependencies` section after the `Split from` line and before `## Problem` when the deferred part title has the type `task`. The section holds `- #<n>` in the item repository and `- <owner>/<name>#<n>` when the part targets another repository.
- A deferred part of another title keeps its body unchanged, with no `## Dependencies` section.
- The task row keeps its existing dependency rule: `runnable_tasks` reads the new section through `open_dependency` and waits while the source issue is open. The change changes no task row code.
- Tests of the deferred part body cover a `task` part in the item repository and in another repository, the wait before and after the source issue closes, and the unchanged body of a part of another type. `docs/roadmap/refine.md` and the refine reply prompt state the new rule.
- The body written by `devops roadmap refine` is an observable output and the task job's selection changes with it, so the change carries a spec delta on `roadmap-refine/deferred-parts`.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/deferred-parts`: a deferred part with a `task` title writes its source issue under `## Dependencies`, qualified with the source repository for a cross-repository target, so the task row waits for the source issue until it closes.

## Impact

- Source: `src/devops_cli/roadmap/refine/refine.py` only. `src/devops_cli/roadmap/task_due.py` and `src/devops_cli/roadmap/dependencies.py` keep their present dependency rule.
- Tests: `tests/roadmap/refine/test_roadmap_refine_deferred.py`.
- Documentation and prompts: `docs/roadmap/refine.md`, `src/devops_cli/ai/tasks/roadmap_refine_reply.md`.
- No new dependency, no message key, no manifest and no data migration.

## Feasibility

**Premise verdict:** holds

Confirmed on `origin/main` at commit `46bd789c8` (`devops-cli 0.424.12`) in the plan run:

- `_deferral_body` builds the body from the split line and the three headings `## Problem`, `## Why deferred` and `## Acceptance criteria`, with no dependency section (`src/devops_cli/roadmap/refine/refine.py:6507-6525`). A probe that called `_deferral_body` with a `DeferredPart` whose title is `task(eval): check the score` and item #7 printed `'Split from #7.\n\n## Problem\np\n\n## Why deferred\nw\n\n## Acceptance criteria\n- c'` and `body_dependencies(body)` returned `[]`. The same probe with `source_repo="example/roadmap"` printed `Split from example/roadmap#7.` and `body_dependencies(body, service_repos=("example/roadmap",))` returned `[]`.
- `body_dependencies` parses a `## Dependencies` section and returns a bare `#N` or a qualified `owner/name#N` that `service_repos` names (`src/devops_cli/roadmap/refine/refine.py:1717-1743`; `_managed` at `refine.py:1699-1714`).
- `_plan_deferrals` already gives `_deferral_body` the source repository in `source_repo` for a cross-repository target (`source_repo=repo if is_foreign else ""`, `refine.py:6611`).
- The task row calls `open_dependency` for each due task (`src/devops_cli/roadmap/task_due.py:140-148`), and `open_dependency` reads `body_dependencies` (`src/devops_cli/roadmap/dependencies.py:202-235`). The existing test `test_a_task_waits_for_the_open_issue_that_it_depends_on` shows that a `## Dependencies` line holds a task until the issue closes (`tests/roadmap/test_roadmap_task_row.py:158-175`).
- `commit_type` returns `task` for a `task(...)` or `task:` title (`src/devops_cli/roadmap/commit_title.py:35-42`), and `CONST_ROADMAP_TASK_TYPE` is `"task"` (`src/devops_cli/config/constants.py:4915`).

## Existing Tool Considered

The alternatives check of 2026-12-25 in the body of #11481 records verdict `none` and `Tool: none found`: no open, maintained tool writes the project's own `## Dependencies` body form that `body_dependencies` reads. The change uses existing code: `commit_type` (`src/devops_cli/roadmap/commit_title.py:35`) detects the task title, and `ref_text` (`src/devops_cli/roadmap/refine/refine.py:1669`) formats the reference. Cost to build: about 15 lines of source, about 60 lines of tests, about 4k tokens and under 1 hour. Cost to keep and fix: about 1k tokens. The change deletes no internal code.
