# Spec Delta

## MODIFIED Requirements

### Requirement: The job leaves out an item whose open plan names a workflow file
When no active change of the item is on the default branch and the `tasks.md` of its change on the plan branch names a path under `.github/workflows/`, the implement job SHALL leave the item out with a reason that names the workflow file and says that the plan must merge first. The text of the plan branch SHALL give no `workflows` permission. The job SHALL read the workflow files with `workflow_paths` (requirement "Workflow files of a plan follow the Changes line").

#### Scenario: An open plan that names a workflow file
- **WHEN** an item in Ready has an open draft plan pull request, no plan on the default branch, and a `tasks.md` on the plan branch that names `.github/workflows/example.yml`
- **THEN** the job leaves it out, and the reason names `.github/workflows/example.yml` and says that the plan must merge first

#### Scenario: An open plan that names no workflow file
- **WHEN** the `tasks.md` on the plan branch names no workflow file
- **THEN** the job takes the item on the plan branch

#### Scenario: An open plan that names a workflow file only in Reads and in task text
- **WHEN** every numbered group of the `tasks.md` on the plan branch has a `Reads: ... Changes: ...` line with no workflow path in `Changes:`, and `.github/workflows/example.yml` appears in a `Reads:` part and in a task sentence
- **THEN** the job takes the item on the plan branch, and the reason names no workflow file

### Requirement: Publish reads the workflow files of the merged plan
`publish` SHALL read the workflow files from the merged `tasks.md` of the item on the default branch with `plan_workflows`, ask for the `workflows` permission when the list is not empty, and accept a patch that changes a file of the list. The list SHALL be the result of `workflow_paths`, so `publish` SHALL refuse a patch that changes a workflow file that the plan names only in a `Reads:` part.

#### Scenario: A merged plan that names a workflow file
- **WHEN** the plan on the default branch names `.github/workflows/example.yml` and the agent changes that file
- **THEN** `PublishTarget.workflow_paths` holds the file, `publish` asks for `workflows: write`, and the run ends drafted

#### Scenario: A plan that is only on its branch
- **WHEN** the default branch holds no change of the item
- **THEN** `plan_workflows` on the default branch gives `()`

#### Scenario: A patch that changes a workflow file which the plan names only in Reads
- **WHEN** every numbered group of the merged `tasks.md` names `.github/workflows/example.yml` in its `Reads:` part and no workflow file in its `Changes:` part, and the agent patch changes `.github/workflows/example.yml`
- **THEN** `publish` refuses the patch, and the reason says that `.github/workflows/example.yml` is a workflow file that the plan does not name

## ADDED Requirements

### Requirement: Workflow files of a plan follow the Changes line
`workflow_paths` (`src/devops_cli/roadmap/phases/publish.py`) SHALL give the workflow files of a plan as the paths under `.github/workflows/` that the `Changes:` part of the `Reads: ... Changes: ...` line of each numbered group of its `tasks.md` names, with and without the `(new)` mark, sorted and each once. A `Reads:` part, a task sentence and a verification line SHALL name no workflow file.

#### Scenario: A plan that names a workflow file only in Reads and in task text
- **WHEN** `workflow_paths` reads a `tasks.md` whose every numbered group has a `Reads: ... Changes: ...` line with no workflow path in `Changes:`, and `.github/workflows/ci.yml` appears in a `Reads:` part, in a task sentence and in a verification line
- **THEN** `workflow_paths` gives `()`

#### Scenario: A group whose Changes part names workflow files
- **WHEN** `workflow_paths` reads a `tasks.md` with a group whose `Changes:` part names `.github/workflows/b.yml` plain and `.github/workflows/a.yml` with the `(new)` mark, and whose `Reads:` part names `.github/workflows/r.yml`
- **THEN** `workflow_paths` gives `('.github/workflows/a.yml', '.github/workflows/b.yml')`

### Requirement: A group with no Changes line keeps its code spans
`workflow_paths` SHALL give the workflow paths of each code span of a numbered group that has no `Reads: ... Changes: ...` line, and of the whole `tasks.md` of a plan that has no numbered group, as it does today. A code block SHALL name no file. The hold of the implement job, the watch row and the right of `publish` SHALL read this one function.

#### Scenario: A group with no Reads and Changes line
- **WHEN** `workflow_paths` reads a `tasks.md` with a numbered group that has no `Reads: ... Changes: ...` line and a code span that is `.github/workflows/legacy.yml`
- **THEN** `workflow_paths` gives `('.github/workflows/legacy.yml',)`

#### Scenario: A plan with no numbered group and a code block
- **WHEN** `workflow_paths` reads a `tasks.md` with no numbered group, one code span that is `.github/workflows/ci.yml`, and a code block that holds `.github/workflows/other.yml`
- **THEN** `workflow_paths` gives `('.github/workflows/ci.yml',)`
