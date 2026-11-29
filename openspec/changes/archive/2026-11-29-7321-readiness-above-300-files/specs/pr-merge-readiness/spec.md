## ADDED Requirements

### Requirement: Readiness completes a truncated compare from local three-dot diff
When the GitHub compare response holds `CONST_GITHUB_COMPARE_FILES_LIMIT` files, readiness SHALL complete the changed file list using `git diff --name-status -z --find-renames <merge-base>...<head> --` at the compare response's merge base, and MUST NOT request `/pulls/<number>/files`.

#### Scenario: 503 changed files at the compare merge base
- **WHEN** GitHub's compare returns 300 files with merge base `abc123` and local three-dot diff outputs 503 files whose last entry adds the issue's archived change folder
- **THEN** readiness runs `git diff --name-status -z --find-renames abc123...<head> --`, judges all 503 files without requesting `/pulls/<number>/files`, and reports no truncation or missing archive blocker

### Requirement: Unreadable local diff preserves truncation blocker
When GitHub's compare holds 300 files and the local three-dot diff fails or yields no file, readiness SHALL keep the 300-file truncation blocker and MUST NOT report the change folder as absent.

#### Scenario: Local diff fails when head is not checked out
- **WHEN** GitHub's compare holds 300 files and the local three-dot `git diff` exits non-zero with no output
- **THEN** the verdict contains the 300-file truncation blocker and contains no missing change-folder blocker

### Requirement: Git diff statuses match GitHub file statuses
Local diff completion SHALL convert git status `deleted` to `removed` and preserve each rename's old path in `previous_filename`.

#### Scenario: Deleted active change folder and added archive folder
- **WHEN** the three-dot diff reports `D openspec/changes/1234-a-change/proposal.md` and `A openspec/changes/archive/2026-11-28-1234-a-change/proposal.md`
- **THEN** the first file gets status `removed`, the second gets status `added`, and readiness accepts the archived change folder
