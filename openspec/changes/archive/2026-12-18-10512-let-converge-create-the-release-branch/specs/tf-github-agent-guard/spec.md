## MODIFIED Requirements

### Requirement: Converge command applies only a checked plan with allowed resource types
The command SHALL run in order: rule move to `quality`, `tofu init`, `tofu plan -out`, counts check, ruleset snapshot, `tofu apply`, ruleset snapshot check, and drift check. Apply SHALL start only with 0 deletes, 0 replaces, and `create`/`update` only on `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`.

#### Scenario: The allowed set
- **WHEN** a reader checks `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`
- **THEN** it holds `github_actions_environment_variable`, `github_actions_variable`, `github_repository`, `github_repository_environment`, `github_repository_environment_deployment_policy`, `github_repository_ruleset`, `github_repository_vulnerability_alerts`, and `github_workflow_repository_permissions`

#### Scenario: An agent converges the root from a clean main
- **WHEN** an agent runs `devops tf converge tf/github/dan-petty` on a clean checkout of `main` at `origin/main`, and the plan holds only imports
- **THEN** the run creates `quality` before it writes `main` for each repository whose `main` holds a moved rule, runs `init`, `plan`, `show`, `apply` of the plan file of the plan step and the drift check in that order, and exits 0

#### Scenario: Required checks of a second repository
- **WHEN** the saved plan of `tf/github/dan-petty` updates one `github_repository_ruleset` resource of a repository other than `danielpetty.com`, and changes nothing else
- **THEN** the command runs `tofu apply` with the saved plan file and prints no refusal

#### Scenario: Plan with one repository create
- **WHEN** the saved plan holds one `create` change on a `github_repository` resource and no other change
- **THEN** the command runs `tofu apply` with the saved plan file and prints no refusal

#### Scenario: Plan with a vulnerability alerts update
- **WHEN** the saved plan holds one `update` or `create` change on a `github_repository_vulnerability_alerts` resource and no disallowed change
- **THEN** `refused_resources` returns no refusal, and a `delete` on `github_repository_vulnerability_alerts` remains refused

#### Scenario: Plan with an Actions variable update
- **WHEN** the saved plan holds one `update` change on a `github_actions_variable` resource and no other change
- **THEN** `refused_resources` returns no refusal, `counts.change` is 1, and the command runs `tofu apply` with the saved plan file

#### Scenario: Plan with an Actions variable delete
- **WHEN** the saved plan holds one `delete` change on a `github_actions_variable` resource
- **THEN** `refused_resources` returns `destroy <address>`, the command exits 1 naming the refused resource, and `tofu apply` does not run

#### Scenario: Plan creates the release environment resources
- **WHEN** the saved plan holds one `create` change on a `github_repository_environment_deployment_policy` resource and one `create` change on a `github_actions_environment_variable` resource, and no disallowed change
- **THEN** `refused_resources` returns no refusal, `counts.add` is 2, and the command runs `tofu apply` with the saved plan file

#### Scenario: Plan deletes or replaces a release environment resource
- **WHEN** the saved plan holds a `delete` or a replace (`["delete", "create"]`) on a `github_repository_environment_deployment_policy` resource or on a `github_actions_environment_variable` resource
- **THEN** `refused_resources` returns `destroy <address>`, the command exits 1 naming the refused resource, and `tofu apply` does not run

#### Scenario: The plan holds a delete, a replace, or another resource type
- **WHEN** the plan holds a `delete` action, a replace (`["delete", "create"]`), or a `create` or `update` change on a resource type outside `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`
- **THEN** the command exits 1 naming the refused resource addresses, and `tofu apply` does not run

#### Scenario: The text is no plan
- **WHEN** `tofu show -json` gives text with no `format_version` and no `resource_changes` or `planned_values`
- **THEN** the command exits 1 and does not count the text as zero changes

#### Scenario: A second run
- **WHEN** every repository already holds `quality` and a `main` with no moved rule
- **THEN** the move writes nothing to GitHub
