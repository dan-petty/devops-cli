# roadmap-task Specification

## Purpose

The task job works one `type/task` item with a read-only agent. This capability lists what the agent may read.

## Requirements

### Requirement: The task agent reads GitHub items
The task agent SHALL have the tools `read_issue`, `read_pull_request` and `search_issues`. Each tool SHALL read through the GitHub client of the session, call no method that writes, mask secrets before the cut, and give at most `roadmap.task.read_max_chars` characters and 240 lines, plus notices. A cut answer of `read_issue` or `read_pull_request` SHALL end with the call that reads the next lines, and with the heading, the count and the call of each part that it did not reach.

#### Scenario: A repository outside the list
- **WHEN** a tool is called for a repository that is not the item repository and not in `service.repos`
- **THEN** the tool refuses with a reason and sends no request

#### Scenario: A long body
- **WHEN** the body of an issue has 20000 characters and the issue has two trusted comments
- **THEN** the first answer names `Comments (2)` with a call of `read_issue` that has a `start_line`, and that call gives the whole text of both comments

#### Scenario: A long body of a pull request
- **WHEN** the body of a pull request is longer than `roadmap.task.read_max_chars`
- **THEN** the first answer gives the count and the call of the changed files, the checks, the comments and the review comments

#### Scenario: A comment that is longer than one answer
- **WHEN** a trusted comment has 20000 characters
- **THEN** the calls that the answers name give its whole text, and no answer is over the limits

#### Scenario: An item that fits
- **WHEN** the text of an item fits in one answer
- **THEN** the answer is the whole text and has no notice

### Requirement: Task update_issue reads live issue state
Before building a new issue body for `write_issue_body`, `_run_action` in `src/devops_cli/roadmap/task_publish.py` SHALL read the target issue with `store.issue(action.number, fresh=True)` so a cached brain copy cannot overwrite a recent GitHub edit.

#### Scenario: Stale brain copy does not overwrite a GitHub edit
- **WHEN** the brain cache holds an old body for the target issue and GitHub holds a newer edit
- **THEN** `publish_task` reads with `fresh=True` and preserves the newer GitHub text in the updated body
