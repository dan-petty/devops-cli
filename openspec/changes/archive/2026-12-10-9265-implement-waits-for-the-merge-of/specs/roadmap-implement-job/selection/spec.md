## ADDED Requirements

### Requirement: The job leaves out an item whose open plan names a workflow file
When no active change of the item is on the default branch and the `tasks.md` of its change on the plan branch names a path under `.github/workflows/`, the implement job SHALL leave the item out with a reason that names the workflow file and says that the plan must merge first. The text of the plan branch SHALL give no `workflows` permission.

#### Scenario: An open plan that names a workflow file
- **WHEN** an item in Ready has an open draft plan pull request, no plan on the default branch, and a `tasks.md` on the plan branch that names `.github/workflows/example.yml`
- **THEN** the job leaves it out, and the reason names `.github/workflows/example.yml` and says that the plan must merge first

#### Scenario: An open plan that names no workflow file
- **WHEN** the `tasks.md` on the plan branch names no workflow file
- **THEN** the job takes the item on the plan branch

### Requirement: Publish reads the workflow files of the merged plan
`publish` SHALL read the workflow files from the merged `tasks.md` of the item on the default branch with `plan_workflows`, ask for the `workflows` permission when the list is not empty, and accept a patch that changes a file of the list.

#### Scenario: A merged plan that names a workflow file
- **WHEN** the plan on the default branch names `.github/workflows/example.yml` and the agent changes that file
- **THEN** `PublishTarget.workflow_paths` holds the file, `publish` asks for `workflows: write`, and the run ends drafted

#### Scenario: A plan that is only on its branch
- **WHEN** the default branch holds no change of the item
- **THEN** `plan_workflows` on the default branch gives `()`
