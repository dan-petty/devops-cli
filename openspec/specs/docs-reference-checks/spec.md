# docs-reference-checks Specification

## Purpose

Validate `DEVOPS_CLI_*` environment variables, dotted `Settings` keys, and `devops` CLI flags in hand-written documentation against live code oracles during `devops docs check` (#4910).

## Requirements

### Requirement: Unknown environment variable
The docs check SHALL report a finding for each `DEVOPS_CLI_*` variable referenced in a hand-written document outside placeholders and shell-variable forms when neither `get_all_env_var_specs()`, `keyring_names()`, nor `CONST_DOCS_RUNTIME_ENV_VARS` holds it.

#### Scenario: Unknown variable fails the check
- **WHEN** a hand-written document names `DEVOPS_CLI_NOT_A_SETTING` in a code span or fence
- **THEN** `check_documented_env_vars` returns a finding naming `<path>:<line>` and `DocGenerator.check_docs` fails

### Requirement: Unknown setting key
The docs check MUST resolve dotted keys whose root matches a top-level field of `Settings` in inline code spans and `config.yaml` fences against `Settings` and `secret_keys()`, reporting a finding when no field, property, mapping entry, or credential exists on that path.

#### Scenario: Unknown setting key fails the check
- **WHEN** a `config.yaml` fence or code span names `ai.not_a_setting`
- **THEN** `check_documented_settings` returns a finding naming `<path>:<line>` and `DocGenerator.check_docs` fails

#### Scenario: Domain or non-setting token is ignored
- **WHEN** a hand-written document names `example.com` in a code span
- **THEN** `check_documented_settings` returns no finding for `example.com`

### Requirement: Flag of another command
The docs check MUST report a finding for each standalone `--flag` code span in a table row or single-tool `devops` clause that names a `devops` command when the resolved Typer command tree has no such option, while skipping flags on lines with no `devops` command.

#### Scenario: Unknown flag on table row fails the check
- **WHEN** a table row names `devops docs check` and `--not-a-flag`
- **THEN** `check_documented_flags` returns a finding at that row and `DocGenerator.check_docs` fails

#### Scenario: Flag without a command is skipped
- **WHEN** a prose line names `--help` and no `devops` command
- **THEN** `check_documented_flags` returns no finding for that line

### Requirement: Delivered issue named as open
The docs check SHALL report `<path>:<line>: #<issue> with "<cue>"` for each sentence of a hand-written or generated document, or of an ADR in force, that names the number of an issue whose archived change folder the branch adds, when that sentence also holds a pending cue. An added active change folder under `openspec/changes/` MUST NOT count as delivery of its issue.

#### Scenario: Change folder and pending cue
- **WHEN** the branch adds the archived change folder of issue 4563 (`openspec/changes/archive/2026-12-03-4563-shared-github-budget/proposal.md`) and `docs/CLUSTER.md` holds the line `until #4563 lands`
- **THEN** `check_stale_issue_cues` returns the finding `docs/CLUSTER.md:1: #4563 with "until"`

#### Scenario: Part folder keeps a correct line
- **WHEN** the branch adds the active change folder `openspec/changes/4563-shared-github-budget/proposal.md` and `docs/CLUSTER.md` holds the line `once #4563 lands`
- **THEN** `check_stale_issue_cues` returns no finding

#### Scenario: Cue in another sentence
- **WHEN** the branch adds the archived change folder of issue 2162 and `docs/TESTING.md` holds the line `The plan landed (#2162). The row waits until a person stops it.`
- **THEN** `check_stale_issue_cues` returns no finding

#### Scenario: Cue in the issue sentence
- **WHEN** the branch adds the archived change folder of issue 2162 and `docs/TESTING.md` holds the line `The row waits until a person stops it (#2162).`
- **THEN** `check_stale_issue_cues` returns one finding for line 1

#### Scenario: The finding names the issue and the cue
- **WHEN** the branch adds the archived change folder of issue 8177 and `docs/TESTING.md` holds the line `The row waits until a person stops it (#8177).`
- **THEN** the finding is `docs/TESTING.md:1: #8177 with "until"`

#### Scenario: Another number on the same line
- **WHEN** the branch adds the archived change folder of issue 2162 and `docs/TESTING.md` holds the line `Not yet (#9999)`
- **THEN** `check_stale_issue_cues` returns no finding

#### Scenario: No pending cue
- **WHEN** the branch adds the archived change folder of issue 2162 and `docs/TESTING.md` holds the line `Delivered in #2162`
- **THEN** `check_stale_issue_cues` returns no finding

### Requirement: An archived change folder counts
The docs check SHALL take the issue number from a change folder that the branch adds under the OpenSpec archive directory.

#### Scenario: Archived change folder
- **WHEN** the branch adds the archived change folder of issue 1847 and `docs/TESTING.md` holds the line `tracked in #1847`
- **THEN** `check_stale_issue_cues` returns the finding `docs/TESTING.md:1: #1847 with "tracked in #1847"`

### Requirement: No added change folder reports nothing
The docs check SHALL report no finding when the branch adds no change folder.

#### Scenario: No added change folder
- **WHEN** the branch adds no change folder and `docs/TESTING.md` holds the line `Not yet (#2174)`
- **THEN** `check_stale_issue_cues` returns no finding

### Requirement: One local git diff and no GitHub request
The docs check SHALL take the added paths from one `git diff --name-only --diff-filter=AR` of the branch against `origin/main`, run in the checkout, and MUST send no request to GitHub.

#### Scenario: No request to GitHub
- **WHEN** `added_change_folder_paths` runs on a small tree with the process fake installed
- **THEN** the fake records one git diff call and no request goes to GitHub

### Requirement: Scans living documents and the ADRs in force
The docs check SHALL scan the hand-written and generated documents of the documentation inventory and the ADRs in force, and SHALL scan no record, no prompt and no tool-generated document.

#### Scenario: Record and superseded ADR are skipped
- **WHEN** the branch adds the change folder of issue 1847, the record `openspec/changes/archive/2026-10-23-1847-openspec-change-folders/tasks.md` holds `Not yet (#1847)` and `docs/adr/0002-roadmap-jobs-act-as-a-machine-account.md` holds the same line with the status `superseded`
- **THEN** `check_stale_issue_cues` returns no finding for either file

### Requirement: The docs row runs the check
The hook `docs-check` SHALL run the check, so a delivered issue that a document names as open fails the row.

#### Scenario: Docs row run
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs on a branch that adds the change folder of issue 2162 and `docs/TESTING.md` holds the line `Not yet (#2162)`
- **THEN** the command exits non-zero and prints `docs/TESTING.md` with the line number 1

### Requirement: Built schedule rows name an existing manifest
`check_schedule_rows` in `src/devops_cli/docs/schedule_rows.py` (called by `DocGenerator.check_docs`) SHALL check the `## Pipeline table` of `docs/ROADMAP_WORKFLOW.md` and report any `Built` row with an `HH:MM UTC` time or 5-field cron schedule that names no existing `CronWorkflow` or `CronJob` in `k8s/devops/`. Non-`Built` rows and Service interval rows SHALL be ignored, and a missing Pipeline table SHALL be reported.

#### Scenario: Missing manifest name or absent manifest fails docs check
- **WHEN** `uv run pytest -n 4 tests/docs/test_docs_schedule_rows.py` and `uv run pre-commit run docs-check --hook-stage manual --all-files` run
- **THEN** Built clock and cron rows lacking a manifest name or naming a missing manifest produce findings starting with `docs/ROADMAP_WORKFLOW.md:<line>:`, existing manifests and non-Built or Service-interval rows pass, and `docs-check` passes on the repository tree
