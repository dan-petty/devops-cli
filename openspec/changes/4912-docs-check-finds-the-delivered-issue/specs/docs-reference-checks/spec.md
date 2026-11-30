## ADDED Requirements

### Requirement: Delivered issue named as open
The docs check SHALL report `<path>:<line>` for each line of a hand-written or generated document, or of an ADR in force, that names the number of an issue whose change folder the branch adds, when that line also holds a pending cue.

#### Scenario: Change folder and pending cue
- **WHEN** the branch adds the change folder of issue 2162 and `docs/TESTING.md` holds the line `Not yet (#2162)`
- **THEN** `check_stale_issue_cues` returns the finding `docs/TESTING.md:1`

#### Scenario: Another number on the same line
- **WHEN** the branch adds the change folder of issue 2162 and `docs/TESTING.md` holds the line `Not yet (#9999)`
- **THEN** `check_stale_issue_cues` returns no finding

#### Scenario: No pending cue
- **WHEN** the branch adds the change folder of issue 2162 and `docs/TESTING.md` holds the line `Delivered in #2162`
- **THEN** `check_stale_issue_cues` returns no finding

### Requirement: An archived change folder counts
The docs check SHALL take the issue number from a change folder that the branch adds under the OpenSpec archive directory.

#### Scenario: Archived change folder
- **WHEN** the branch adds the archived change folder of issue 1847 and `docs/TESTING.md` holds the line `tracked in #1847`
- **THEN** `check_stale_issue_cues` returns the finding `docs/TESTING.md:1`

### Requirement: No added change folder reports nothing
The docs check SHALL report no finding when the branch adds no change folder.

#### Scenario: No added change folder
- **WHEN** the branch adds no change folder and `docs/TESTING.md` holds the line `Not yet (#2174)`
- **THEN** `check_stale_issue_cues` returns no finding

### Requirement: One local git diff and no GitHub request
The docs check SHALL take the added paths from one `git diff --name-only --diff-filter=AR` of the branch against the main branch, run in the checkout, and MUST send no request to GitHub.

#### Scenario: No request to GitHub
- **WHEN** `added_change_folder_paths` runs on a small tree with the process fake installed
- **THEN** the fake records one git diff call and no request goes to GitHub

### Requirement: Scans living documents and the ADRs in force
The docs check SHALL scan the hand-written and generated documents of the documentation inventory and the ADRs in force, and SHALL scan no record, no prompt and no tool-generated document.

#### Scenario: Record and superseded ADR are skipped
- **WHEN** the branch adds the change folder of issue 1847, the record `openspec/changes/archive/2026-10-23-1847-openspec-change-folders/tasks.md` holds `Not yet (#1847)` and `docs/adr/0002-roadmap-jobs-act-as-a-machine-account.md` holds the same line with the status `superseded`
- **THEN** `check_stale_issue_cues` returns no finding for either file

### Requirement: The docs row runs the check
The `docs` row of `devops ci` SHALL run the check, so a delivered issue that a document names as open fails the row.

#### Scenario: Docs row run
- **WHEN** `uv run devops ci --check --only docs` runs on a branch that adds the change folder of issue 2162 and `docs/TESTING.md` holds the line `Not yet (#2162)`
- **THEN** the command exits non-zero and prints `docs/TESTING.md` with the line number 1
