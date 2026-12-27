# Spec Delta

## MODIFIED Requirements

### Requirement: Cited code names the repository that holds the cited file
`CitedCode.project` SHALL be the name of the main checkout of the repository that holds each cited file, and `CitedCode.file` SHALL be the path of the cited file relative to the root of that repository. A saved review SHALL resolve the repository root of each cited file separately, so findings in one workspace review can name different clones.

#### Scenario: Finding in a workspace clone
- **WHEN** a test saves a review of the clone at `repos/owner/name` of a workspace folder with `AGENTS.md` and `.git`
- **THEN** `CitedCode.project` of its finding is `name` and not the name of the workspace folder, and `CitedCode.file` is the path in the clone

#### Scenario: Finding in a workspace review
- **WHEN** a test saves a review whose target is a workspace folder with `AGENTS.md` and `.git` and a finding cites `repos/owner/name/runner.py:6` in the clone at `repos/owner/name`
- **THEN** `CitedCode.project` of its finding is `name` and `CitedCode.file` is `runner.py`

#### Scenario: Findings in two workspace clones
- **WHEN** a test saves a review whose target is a workspace folder with two clones under `repos/` and one finding cites a file in each clone
- **THEN** each finding records the repository name and the file path relative to the clone that holds its cited file

#### Scenario: Review of one repository
- **WHEN** a test saves a review whose target is one repository and a finding cites a file in that repository
- **THEN** `CitedCode.project` of its finding is the repository name and `CitedCode.file` is the path relative to the repository root

#### Scenario: Finding in a linked worktree
- **WHEN** a test saves a review of a linked worktree of the clone at `repos/owner/name` of that workspace folder
- **THEN** `CitedCode.project` of its finding is `name`, and `CitedCode.file` is the path in the worktree
