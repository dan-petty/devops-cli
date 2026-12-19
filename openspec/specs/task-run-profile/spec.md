# task-run-profile Specification

## Purpose

A task run reads the project and writes only non-code project resources.

## Requirements

### Requirement: The task token set is small
The token set of a task run SHALL hold `contents: read`, `issues: write` and `pull_requests: write` and no other permission.

#### Scenario: The set is read
- **WHEN** the set `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS` is read
- **THEN** it holds exactly those three permissions

### Requirement: A task run pushes only reports
A push of a task run SHALL be refused for each path that is not a Markdown file under a prefix of `CONST_TASK_WRITE_PATHS`.

#### Scenario: A push to source
- **WHEN** a push names `src/devops_cli/cli.py`
- **THEN** `task_push_refused_paths` returns that path

#### Scenario: A report
- **WHEN** a push names `docs/research/finding.md`
- **THEN** `task_push_refused_paths` returns no path
