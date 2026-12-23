# roadmap-task Specification

## Purpose

The task job works one `type/task` item with a read-only agent. This capability lists what the agent may read.

## Requirements

### Requirement: The task agent reads GitHub items
The task agent SHALL have the tools `read_issue`, `read_pull_request` and `search_issues`. Each tool SHALL read through the GitHub client of the session, call no method that writes, mask secrets, and cut its answer to `roadmap.task.read_max_chars` with a notice.

#### Scenario: A repository outside the list
- **WHEN** a tool is called for a repository that is not the item repository and not in `service.repos`
- **THEN** the tool refuses with a reason and sends no request

#### Scenario: A long body
- **WHEN** the body of an issue is longer than `roadmap.task.read_max_chars`
- **THEN** the answer is cut and says that text is left out

### Requirement: Task update_issue reads live issue state
Before building a new issue body for `write_issue_body`, `_run_action` in `src/devops_cli/roadmap/task_publish.py` SHALL read the target issue with `store.issue(action.number, fresh=True)` so a cached brain copy cannot overwrite a recent GitHub edit.

#### Scenario: Stale brain copy does not overwrite a GitHub edit
- **WHEN** the brain cache holds an old body for the target issue and GitHub holds a newer edit
- **THEN** `publish_task` reads with `fresh=True` and preserves the newer GitHub text in the updated body
