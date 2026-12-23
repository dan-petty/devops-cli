## ADDED Requirements

### Requirement: Task update_issue reads live issue state
Before building a new issue body for `write_issue_body`, `_run_action` in `src/devops_cli/roadmap/task_publish.py` SHALL read the target issue with `store.issue(action.number, fresh=True)` so a cached brain copy cannot overwrite a recent GitHub edit.

#### Scenario: Stale brain copy does not overwrite a GitHub edit
- **WHEN** the brain cache holds an old body for the target issue and GitHub holds a newer edit
- **THEN** `publish_task` reads with `fresh=True` and preserves the newer GitHub text in the updated body
