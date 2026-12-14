# Proposal: Check that each Built schedule row names an existing manifest (#9686)

## Why

The Pipeline table of `docs/ROADMAP_WORKFLOW.md` can mark a scheduled row as `Built` even when no `CronWorkflow` or `CronJob` manifest in `k8s/devops/` runs it, and `devops docs check` did not catch that drift.

## What Changes

- Add `check_schedule_rows` in `src/devops_cli/docs/schedule_rows.py` using `markdown-it-py` and PyYAML `safe_load_all`, and call it from `DocGenerator.check_docs`.
- Update the Built schedule rows (`brain-daily`, `resolve`) in `docs/ROADMAP_WORKFLOW.md` to name their `CronWorkflow` manifests (`CronWorkflow brain-daily`, `CronWorkflow roadmap-resolve`) and add a sentence describing the rule.
- Document the schedule-row check in the `docs-check` row of `docs/SDLC.md`.
- Add unit tests in `tests/docs/test_docs_schedule_rows.py`.
