# Tasks

## 1. Add the schedule and the texts

Kind: workflows.

- [x] 1.1 Add `.github/workflows/recurring-tasks.yml` and the three texts of `.github/recurring-tasks/`
  - Verification: `$ actionlint .github/workflows/recurring-tasks.yml && zizmor --offline .github/`

## 2. Add the tasks to the routine

Kind: documents.

- [x] 2.1 `docs/ROUTINE_TASKS.md` lists the three tasks with their frequency
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: run the workflow one time with `models-and-tools`. The item has the label `type/task`, and the task job posts an evidence comment on it.
