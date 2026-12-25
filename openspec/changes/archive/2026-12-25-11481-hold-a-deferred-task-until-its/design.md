# Design

## Context

See [proposal.md](proposal.md) for the motivation. The current state that shapes the change:

- `_deferral_body` formats the body of a new issue from a `DeferredPart`: the `Split from` line, then `## Problem`, `## Why deferred` and `## Acceptance criteria` (`src/devops_cli/roadmap/refine/refine.py:6507-6525`). It already receives `source_repo` for a cross-repository target (`_plan_deferrals` passes `source_repo=repo if is_foreign else ""`, `refine.py:6611`).
- `body_dependencies` reads references under a `## Dependencies` heading, and `_managed` keeps a bare number or a qualified `owner/name#n` whose repository `service_repos` names (`refine.py:1699-1743`).
- `runnable_tasks` calls `open_dependency` for each due task (`src/devops_cli/roadmap/task_due.py:140-148`), and `open_dependency` reads `body_dependencies` (`src/devops_cli/roadmap/dependencies.py:202-235`). The task row therefore already waits for a closed source issue when the body names one under `## Dependencies`.
- `commit_type` gives the type of a Conventional Commit title and includes `task` (`src/devops_cli/roadmap/commit_title.py:35-42`); `CONST_ROADMAP_TASK_TYPE` is `"task"` (`src/devops_cli/config/constants.py:4915`).
- A probe on `origin/main` `46bd789c8` showed that `_deferral_body` for a `task(eval): ...` part writes no `## Dependencies` section and `body_dependencies` returns `[]`.

## Goals / Non-Goals

**Goals:**

- A deferred part with a `task` title writes its source issue in a `## Dependencies` section that `body_dependencies` reads, as `#<n>` in the item repository and `<owner>/<name>#<n>` in another repository.
- A deferred part with any other title keeps its body unchanged.
- The task row takes the new issue only after the source issue closes, with no change to the task issue text.

**Non-Goals:**

- No change to `task_due.py`, `dependencies.py`, the dependency parser or the task row.
- No rewrite of a deferred task issue that refine filed before this change.
- No change to the source reference in the `Split from` line or to the `Moved to new items` links.

## Decisions

- **Build the dependency section in one helper beside `_deferral_body`.** The helper detects a task title with `commit_type(_joined(part.title)) == CONST_ROADMAP_TASK_TYPE` and formats the one bullet with `ref_text`: `item.number` for the item repository, or `f"{source_repo}#{item.number}"` when `source_repo` is non-empty. `_deferral_body` inserts `## Dependencies\n\n- <ref>` between the split line and `## Problem` only when the helper gives a value. This keeps the existing body string unchanged for every non-task part and keeps `_deferral_body` under the complexity and nesting caps of `CONTRIBUTING.md`.
- **Use the existing dependency rule of the task row.** `runnable_tasks` already reads `body_dependencies` through `open_dependency` (`src/devops_cli/roadmap/task_due.py:140-148`), and the existing test `test_a_task_waits_for_the_open_issue_that_it_depends_on` shows the wait ends when the blocker closes (`tests/roadmap/test_roadmap_task_row.py:158-175`). Writing the section is the whole fix; the task row needs no code change.
- **Qualify the source with the source repository for a cross-repository part.** The new issue is in the target repository, so a bare `#7` would name target issue 7. `_deferral_body` already has `source_repo` for this case, and `body_dependencies` keeps `owner/name#n` when `service_repos` names the source repository (`refine.py:1729-1743`).
- **Keep the source reference as a number.** The source issue number is stable, while a quoted title changes with the issue text; the task row's title check also refuses an outside account's copied title (`task_due.py:123-137`).
- **Document the rule in `docs/roadmap/refine.md` and the refine reply prompt.** Both describe the deferred body and the reply prompt states which headings refine adds.

## Rejected alternatives

- **Parse the `Split from #N.` line in `body_dependencies` or in `runnable_tasks`.** `body_dependencies` reads only a `## Dependencies` section (`src/devops_cli/roadmap/refine/refine.py:1717-1743`), so this would either change the shared dependency reader or add a second rule in the task row. It would also make every deferred part wait for its source issue, including the `fix` part whose body the acceptance criteria require to stay unchanged.
- **Add `## Dependencies` to every deferred part.** The requirement `A deferred part that is no task keeps its body` forbids it, and the existing test `test_deferred_candidate_body_has_headings_on_own_lines_with_blank_lines` pins the body of `feat` parts with no dependency section (`tests/roadmap/refine/test_roadmap_refine_deferred.py:367-390`). A part split for scope or for a person decision must not wait for the source issue.
- **Name the source issue by its quoted title.** A body dependency by title is resolved against the current title (`src/devops_cli/roadmap/dependencies.py:202-235` reads `title_dependencies`), and an outside account can copy a title (`task_due.py:123-137`). A qualified number is stable and works across repositories.

## Risks / Trade-offs

- **An existing deferred task issue filed before the change keeps its old body.** Refine writes the section only when it files a new issue; this change rewrites no open issue. Such an item keeps its present wait behavior. This is acceptable because the issue asks for the refine filing rule and no migration was requested.
- **A cross-repository source holds the target task only when `service.repos` names the source repository.** `body_dependencies` drops a qualified reference outside `service_repos` (`src/devops_cli/roadmap/refine/refine.py:1729-1743`). This is the existing rule for every cross-repository dependency; the change writes the qualified reference as required and changes no settings rule.
- **A task title outside the lowercase `task` type gives no dependency section.** `commit_type` reads the Conventional Commit type, and intake accepts `task` and `task(<scope>)` titles (`src/devops_cli/roadmap/refine/refine.py:462`; `src/devops_cli/roadmap/intake/intake.py:309-315`). A title with another type is not a task item.

## Open Questions

None.
