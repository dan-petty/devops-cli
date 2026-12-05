## ADDED Requirements

### Requirement: The verdict names each unfinished step before the merge

`devops pr check-readiness` SHALL add one `BlockerKind.PRE_MERGE` blocker for each change folder of the pull request whose `tasks.md` holds an unfinished step in a section whose heading names a step before the merge, and the blocker SHALL name each such step. A plan pull request SHALL get none. `devops pr ready` SHALL print each such blocker as a warning and mark the pull request ready, and `devops pr monitor` SHALL exit 2 with it.

#### Scenario: An unticked task before the merge

- **WHEN** `devops pr check-readiness` judges a pull request whose change holds the section `## Agent step before the merge` with the unticked task `- [ ] Run the live move`, and nothing else blocks
- **THEN** the verdict holds one `BlockerKind.PRE_MERGE` blocker whose text holds `Run the live move`, and `is_ready` is false

#### Scenario: Two change folders

- **WHEN** the pull request changes one change folder whose `tasks.md` holds the unfinished step `Run the live move` before the merge and another change folder whose `tasks.md` holds no unfinished step
- **THEN** the verdict holds one `BlockerKind.PRE_MERGE` blocker, whose text holds `Run the live move` and no step of the second change folder

#### Scenario: A change with no such heading

- **WHEN** the `tasks.md` of the change holds no heading that names a step before the merge, and one task of another section is unticked
- **THEN** the verdict holds no `BlockerKind.PRE_MERGE` blocker

#### Scenario: A plan pull request

- **WHEN** `devops pr check-readiness` judges a pull request whose title is `docs(spec): plan #8585 hold a merge until its pre-merge step runs` and whose change holds an unfinished step before the merge
- **THEN** the verdict holds no `BlockerKind.PRE_MERGE` blocker

#### Scenario: pr ready warns of the step and marks ready

- **WHEN** `devops pr ready` runs on a draft whose change holds an unfinished step before the merge, with passing checks and no `--force`
- **THEN** the command prints the step as a warning, marks the pull request ready, and exits 0

#### Scenario: The monitor exits 2

- **WHEN** `devops pr monitor` reads a pull request whose change holds an unfinished step before the merge, with no check running and no other blocker
- **THEN** the monitor exits 2 and names the step

### Requirement: What counts as an unfinished step before the merge

An unfinished step SHALL be a list item whose checkbox is unticked, or a plain list item whose text starts with `Pending` and holds a colon. A heading SHALL name a step before the merge when it holds `before the merge` or `pre-merge`, in any case, at any level. The gate SHALL read the archived path of a change folder that the pull request archives.

#### Scenario: A pending item before the merge

- **WHEN** the section `## Agent step before the merge` holds the plain bullet `- Pending a person: move the volume of the database` and every checkbox of the section is ticked
- **THEN** the verdict holds one `BlockerKind.PRE_MERGE` blocker whose text holds `Pending a person: move the volume of the database`

#### Scenario: A complete section

- **WHEN** every checkbox of the section is ticked and the section holds no pending item
- **THEN** the verdict holds no `BlockerKind.PRE_MERGE` blocker

#### Scenario: The archived change folder

- **WHEN** the pull request removes `openspec/changes/8585-hold-a-merge-until-its-pre/tasks.md` and adds `openspec/changes/archive/2026-12-05-8585-hold-a-merge-until-its-pre/tasks.md`, whose section names a step before the merge and holds an unticked task
- **THEN** the verdict reads the archived path and holds one `BlockerKind.PRE_MERGE` blocker whose text holds that task

### Requirement: A tasks.md that cannot be read blocks the verdict

`devops pr check-readiness` SHALL add one `BlockerKind.PRE_MERGE` blocker that names the path and the error when GitHub answers the read of the `tasks.md` of a change folder with an error.

#### Scenario: The read of the tasks.md fails

- **WHEN** GitHub answers the read of the `tasks.md` of the change with an error
- **THEN** the verdict holds one `BlockerKind.PRE_MERGE` blocker that names the path and the error
