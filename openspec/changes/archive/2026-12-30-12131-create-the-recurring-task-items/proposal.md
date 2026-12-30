# Proposal: create the recurring task items on a schedule

## Why

The task job works each `type/task` item, but a person or an agent must file each one. Three questions come back, and nobody asks them on a fixed day (#12131). The owner decided on 2026-12-30 to ask them on a schedule.

## What Changes

- Add `.github/workflows/recurring-tasks.yml`. It creates two items each Monday and one item on day 1 of each month, with the reusable workflow `issue-from-file.yml` of `dan-petty/github-workflows`. A manual run creates one chosen item.
- Add the three texts in `.github/recurring-tasks/`.
- Add three rows to `docs/ROUTINE_TASKS.md`.
- The change edits a CI workflow, texts and a document only, so it has no spec delta. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- About nine task runs each month, in the limits of `roadmap.task`.
- No change of the Service: `src/devops_cli/roadmap/trust.py` trusts items of `github-actions[bot]`.

## Feasibility

- `docs/roadmap/task.md` says that an item with `status/new`, a trusted author and a text that no run ended on is due.
- The input of the task agent holds the number, the title and the text of the item, and no date. So the title gives the last day of the period.
- #12130 gives the agent the submitted reviews and the search for merged pull requests of a period.

## Existing Tool Considered

`peter-evans/create-issue-from-file` (MIT), which the reusable workflow runs, and the schedule of GitHub Actions. The change builds no code and deletes none.
