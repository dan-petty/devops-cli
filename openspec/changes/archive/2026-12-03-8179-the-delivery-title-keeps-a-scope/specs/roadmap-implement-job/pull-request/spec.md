## MODIFIED Requirements

### Requirement: The delivery title takes the type of the changes and fits the first line
The job SHALL set the delivery title with the type of the changed paths, the scope of the issue and the summary of the plan or of the issue. It SHALL take the summary of the issue when the other title does not fit 72 characters or holds a closing keyword. It SHALL drop the scope when the target repository declares no `scope/<scope>` label and the scope is not `ci`, `deps`, `docs`, `main` or `spec`. A title that has no type, does not fit with no scope or closes an issue SHALL stop the item.

#### Scenario: A test-only change
- **WHEN** the staged plan changes only paths under `tests/` and the issue title starts with `perf(roadmap):`
- **THEN** the title starts with `test(roadmap):`

#### Scenario: A proposal with a summary
- **WHEN** the archived proposal has a `## Summary` section whose first line is `pin a single registry read` and the changed paths are test-only
- **THEN** the title is `test(roadmap): pin a single registry read`

#### Scenario: A proposal without a summary
- **WHEN** the proposal has no `## Summary` section and its first `## What Changes` bullet is `- Add two regression tests`
- **THEN** the summary of the title is `Add two regression tests`

#### Scenario: A Staged item with a plan title
- **WHEN** the title of the issue is `fix(roadmap): the job drops a comment` and the commit of the staged branch that adds the change folder has the subject `docs(spec): plan #1 Keep the last comment of a thread`
- **THEN** the title of the pull request becomes `fix(roadmap): Keep the last comment of a thread`

#### Scenario: A plan summary that does not fit
- **WHEN** the title with the summary of the plan has more than 72 characters
- **THEN** the title takes the summary of the issue

#### Scenario: A title that commitizen refuses
- **WHEN** the title of the issue has no Conventional Commit type, or its summary does not fit with no scope
- **THEN** the job stops the item, and the title of the pull request is not written

#### Scenario: An undeclared scope
- **WHEN** `_title` reads the item title `fix(test): mock HTTP in IPv6 zone probe test`, the changed paths under `tests/` and the label names of a `.github/labels.yml` that declares no `scope/test`
- **THEN** the title is `test: mock HTTP in the IPv6 zone probe test`

#### Scenario: A declared scope
- **WHEN** `_title` reads the item title `fix(roadmap): keep the delivery scope` and the label names of a `.github/labels.yml` that declares `scope/roadmap`
- **THEN** the title is `fix(roadmap): keep the delivery scope`

#### Scenario: A special scope
- **WHEN** `_title` reads an item title with the scope `spec` and the label names of a `.github/labels.yml` that declares no `scope/spec`
- **THEN** the title keeps the scope `spec`
