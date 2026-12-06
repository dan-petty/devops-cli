# pr-grounding Specification

## Purpose
Readiness holds a pull request to the one item it delivers and to the record of that item: the OpenSpec change of the issue, which the pull request archives in its last commit.

## Requirements

### Requirement: A pull request archives the change of the issue it closes
Where the base holds `openspec/changes/`, `devops pr check-readiness` SHALL block a pull request into the default branch that adds no file in `openspec/changes/archive/<date>-<issue>-<slug>/` for each open issue it closes. A file is added when GitHub reports it as added, renamed or copied. The blocker SHALL name the issue whose archive is missing, its expected folder, and the archive command.

#### Scenario: The pull request adds the archived folder of its issue
- **WHEN** a pull request closes #704 and adds `openspec/changes/archive/2026-10-23-704-x/proposal.md`
- **THEN** readiness reports no blocker

#### Scenario: The pull request moves its active folder into the archive
- **WHEN** a pull request closes #704 and GitHub reports `openspec/changes/archive/2026-10-23-704-x/tasks.md` as renamed
- **THEN** readiness reports no blocker

#### Scenario: The pull request closes two items and archives only one
- **WHEN** a pull request closes #704 and #705 and adds only `openspec/changes/archive/2026-10-23-704-x/proposal.md`
- **THEN** `archives_its_change` reports one blocker naming #705 and its expected archive folder

#### Scenario: The pull request has no change folder
- **WHEN** a pull request closes #704 and changes only `src/x.py`
- **THEN** readiness reports one blocker that names `openspec/changes/archive/<date>-704-<slug>/`

#### Scenario: The pull request leaves its change active
- **WHEN** a pull request closes #704 and adds only `openspec/changes/704-x/proposal.md`
- **THEN** readiness reports one blocker that names `openspec/changes/archive/<date>-704-x/` and `uv run devops openspec archive 704-x`

#### Scenario: The pull request removes the archived folder of its issue
- **WHEN** a pull request closes #704 and removes `openspec/changes/archive/2026-10-23-704-x/proposal.md`
- **THEN** readiness reports one blocker that names `openspec/changes/archive/<date>-704-<slug>/`

### Requirement: Only the archive of its own change writes the specs and the archive
`devops pr check-readiness` SHALL block a pull request that changes a file in `openspec/specs/` and adds no archived folder of any closed issue. It SHALL also block a pull request that changes a file in `openspec/changes/archive/` outside the archived folders of the issues it closes. The blocker SHALL name each such file.

#### Scenario: The archive writes the living spec
- **WHEN** a pull request closes #704, adds `openspec/changes/archive/2026-10-23-704-x/proposal.md` and adds `openspec/specs/widget/spec.md`
- **THEN** readiness reports no blocker

#### Scenario: A spec changes without the archive
- **WHEN** a pull request closes #704, modifies `openspec/specs/widget/spec.md` and adds no archived folder
- **THEN** readiness reports a blocker that names `openspec/specs/widget/spec.md`

#### Scenario: The pull request changes the archived folder of another issue
- **WHEN** a pull request closes #704, adds its own archived folder and modifies `openspec/changes/archive/2026-10-01-705-y/tasks.md`
- **THEN** readiness reports one blocker that names `openspec/changes/archive/2026-10-01-705-y/tasks.md`

#### Scenario: The pull request closes two items, archives both, and changes a third archive
- **WHEN** a pull request closes #704 and #705, adds archived folders for #704 and #705, and adds `openspec/changes/archive/2026-10-01-706-z/proposal.md`
- **THEN** `writes_only_its_own_record` reports one blocker that names `openspec/changes/archive/2026-10-01-706-z/proposal.md`

### Requirement: Grounding applies where the base holds change folders
`devops pr check-readiness` SHALL apply its grounding rules only when the base commit of the pull request holds `openspec/changes/`. When GitHub answers that the directory is not found, readiness SHALL require nothing of grounding. When the lookup fails for another reason, readiness SHALL report one blocker that names `openspec/changes/`.

#### Scenario: A base without change folders
- **WHEN** GitHub answers HTTP 404 for `openspec/changes` at the base commit
- **THEN** readiness reports no grounding blocker, and a file list that it cannot read is a warning

#### Scenario: The lookup fails
- **WHEN** GitHub answers HTTP 500 for `openspec/changes` at the base commit
- **THEN** readiness reports one blocker that says `openspec/changes/` could not be read at its base

### Requirement: A plan pull request is judged by the rules of a plan
A pull request whose title is `docs(spec): plan #<issue> <summary>` or legacy `docs(openspec): plan #<issue> <summary>` SHALL be judged by the rules of a plan and not by the rules of a delivery, and the verdict SHALL hold no blocker that asks for a closing issue or an archived folder.

#### Scenario: A valid plan is ready
- **WHEN** the title is `docs(spec): plan #3183 add plan-title`, the body has the line `Plans #3183`, and the pull request adds `openspec/changes/3183-add-plan-title/proposal.md`
- **THEN** the verdict has no grounding blocker and sends no closing-issues request.

### Requirement: A plan body names its issue with one Plans line
The body of a plan pull request MUST hold exactly one line `Plans #<issue>` that names the issue of its title.

#### Scenario: The Plans line is missing
- **WHEN** a plan pull request for issue 3183 has no `Plans #3183` line
- **THEN** the verdict has one grounding blocker that names the `Plans #` form and none that asks for an archived folder.

### Requirement: A plan body uses no closing keyword
The body of a plan pull request MUST NOT hold a closing keyword before an issue reference.

#### Scenario: The plan body closes its issue
- **WHEN** a plan pull request for issue 3183 has the lines `Plans #3183` and `Closes #3183`
- **THEN** the verdict has one grounding blocker that names the closing keyword.

### Requirement: A plan adds the active change folder of its issue
A plan pull request MUST add at least one file under `openspec/changes/<issue>-<slug>/` for the issue of its title.

#### Scenario: The plan adds no change folder
- **WHEN** a plan pull request for issue 3183 changes only `docs/notes.md`
- **THEN** the verdict has one grounding blocker that names the missing active change folder.

### Requirement: A plan changes no living spec
A plan pull request MUST NOT change a path under `openspec/specs/`.

#### Scenario: The plan changes a living spec
- **WHEN** a plan pull request for issue 3183 adds `openspec/changes/3183-add-plan-title/proposal.md` and changes `openspec/specs/pr-grounding/spec.md`
- **THEN** the verdict has one grounding blocker that names the path.

### Requirement: A plan correction passes the file rule
The plan file rule SHALL accept a pull request whose title names the issue and that adds, modifies, renames or copies a file in `openspec/changes/<issue>-<slug>/`. A pull request that only removes a file of that folder SHALL still take the blocker.

#### Scenario: A correction of a merged plan
- **WHEN** a plan pull request changes `openspec/changes/<issue>-<slug>/proposal.md` with status `modified`
- **THEN** the file rule reports no blocker

#### Scenario: A removal alone
- **WHEN** the pull request only removes a file of the folder
- **THEN** the file rule reports one blocker

#### Scenario: No file of the folder
- **WHEN** the pull request changes no file of the folder
- **THEN** the file rule reports one blocker that names the folder

### Requirement: A pull request closes one or more open items of its repository
Where the base holds `openspec/changes/`, `devops pr check-readiness` SHALL accept a pull request into the default branch that closes one or more open items of its repository. It SHALL block a pull request that closes no issue (`grounding_closes_no_issue`), fails to read every closing issue (`closing.total != len(closing.issues)`), or closes a foreign, closed, or non-item issue. `MESSAGES.pr` SHALL NOT define `grounding_closes_several_issues`.

#### Scenario: The pull request closes two open items and archives both changes
- **WHEN** a pull request into `main` closes open Items #704 and #705 of its repository and adds archived change folders for #704 and #705
- **THEN** readiness reports no grounding blocker

#### Scenario: The pull request closing issues are only partially read
- **WHEN** `closing.total` is 12 and only 2 issues were returned
- **THEN** readiness reports one blocker noting that not all closing issues were read

#### Scenario: One of two closed issues is closed, foreign, or not an item
- **WHEN** a pull request closes #704 (valid) and #705 where #705 is closed, in another repository, or lacks a `priority/*` label
- **THEN** the failing rule reports a blocker naming #705 (or `owner/repo#705` for another repository)
