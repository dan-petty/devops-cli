## ADDED Requirements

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

## MODIFIED Requirements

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
