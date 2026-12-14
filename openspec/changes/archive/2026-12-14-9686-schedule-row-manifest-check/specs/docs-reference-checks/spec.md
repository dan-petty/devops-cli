## ADDED Requirements

### Requirement: Built schedule rows name an existing manifest
`check_schedule_rows` in `src/devops_cli/docs/schedule_rows.py` (invoked by `DocGenerator.check_docs`) SHALL inspect the `## Pipeline table` of `docs/ROADMAP_WORKFLOW.md` and report a finding for each row whose Issue cell is `Built` and whose due predicate carries an `HH:MM UTC` clock time or 5-field cron expression unless it names an existing `CronWorkflow` or `CronJob` manifest in `k8s/devops/`. It SHALL ignore non-`Built` rows and Service interval rows, and SHALL report a missing Pipeline table.

#### Scenario: Missing manifest name or absent manifest fails docs check
- **WHEN** `uv run pytest -n 4 tests/docs/test_docs_schedule_rows.py` and `uv run pre-commit run docs-check --hook-stage manual --all-files` run
- **THEN** Built clock and cron rows lacking a manifest name or naming a missing manifest produce findings starting with `docs/ROADMAP_WORKFLOW.md:<line>:`, existing manifests and non-Built or Service-interval rows pass, and `docs-check` passes on the repository tree
