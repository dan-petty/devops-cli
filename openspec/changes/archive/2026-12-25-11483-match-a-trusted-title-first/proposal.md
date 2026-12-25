# Proposal: #11483

## Why

A Dependencies section can name an issue by its quoted title. `title_dependencies` in `src/devops_cli/roadmap/refine/refine.py` compares that title with each Item, whoever opened it (#11483). Any account can open an issue with the title of another one, and intake can place that copy. The copy then changes what the item waits for:

- The blocker is open: two open Items have the title, so the title names none, and the jobs take the item too early.
- The blocker is closed: the open copy is the only open Item with the title, so it holds back an item that is free.
- A person renamed the blocker: the copy is the only Item with the old title, so it holds back the item.
- The copy names the item in its own Dependencies section: the jobs report a dependency cycle that does not exist.

## What Changes

- A quoted title names an issue of a trusted account only, by the author rule that each job has (`is_trusted` in `src/devops_cli/roadmap/trust.py`). A title that only another account has names no issue, and the refine round asks for `#<number>`.
- `#N` still names each issue, whoever opened it.
- `_open_blockers_read` in `src/devops_cli/roadmap/task_due.py` no longer removes the title of an outside issue that intake did not place, because the shared rule reads no such title.

## Capabilities

- `roadmap-author-trust`: a new requirement for quoted titles.
- `roadmap-refine/waits`, `roadmap-stage/selection` and `roadmap-task-row`: the requirement of each job for a dependency that a title names.

## Impact

Refine, stage, implement, the task job, the tracker reads and the count of stalled items read `title_dependencies`, so one change corrects each of them. No job reads more issues than before. An item that names an issue of an outside account by its title must name it as `#N`. The change fits one pull request.

## Feasibility

- The new tests fail on the base for each of the 4 cases, in refine, stage, implement, the task job, the tracker reads and the count of stalled items.
- On 2026-12-25 the repository had 115 open issues. No Dependencies section of them held a quoted title, and a search for an issue of an account other than the owner, the Service App and `github-actions[bot]` found one, the dashboard of Renovate, whose title is no Conventional Commit title. So no item loses a dependency.

## Existing Tool Considered

No tool applies: the rule compares a title in the text of an item with the issues that a job already read. The change adds one condition that calls `is_trusted`, and deletes the copy of that rule in `task_due.py`. The cost is about 100k tokens and 2 hours with the checks.
