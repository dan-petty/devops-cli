## REMOVED Requirements

### Requirement: Converge command applies only a checked plan of its own run
**Reason**: The allowlist widens from a single ruleset update on `danielpetty.com` to `create` or `update` changes on resource types in `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` (`github_repository` and `github_repository_ruleset`), retiring the single-ruleset count scenario and empty-rule removal guard (#8227).
**Migration**: None. Replaced by `Converge command applies only a checked plan with allowed resource types`.

## ADDED Requirements

### Requirement: Converge command applies only a checked plan with allowed resource types
The command SHALL run in order: the move of `code_quality` and `code_coverage` to the ruleset `quality` of each repository, `tofu init`, `tofu plan -out` of a file that this run makes, a check of the plan, `tofu apply` of that file, and a drift check. The apply SHALL start only after the check passed: 0 deletes, 0 replaces, and only `create` or `update` changes on resource types in `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` (`github_repository` and `github_repository_ruleset`).

#### Scenario: An agent converges the root from a clean main
- **WHEN** an agent runs `devops tf converge tf/github/dan-petty` on a clean checkout of `main` at `origin/main`, and the plan holds only imports
- **THEN** the run creates `quality` before it writes `main` for each repository whose `main` holds a moved rule, runs `init`, `plan`, `show`, `apply` of the plan file of the plan step and the drift check in that order, and exits 0

#### Scenario: Required checks of a second repository
- **WHEN** the saved plan of `tf/github/dan-petty` updates one `github_repository_ruleset` resource of a repository other than `danielpetty.com`, and changes nothing else
- **THEN** the command runs `tofu apply` with the saved plan file and prints no refusal

#### Scenario: Plan with one repository create
- **WHEN** the saved plan holds one `create` change on a `github_repository` resource and no other change
- **THEN** the command runs `tofu apply` with the saved plan file and prints no refusal

#### Scenario: The plan holds a delete, a replace, or another resource type
- **WHEN** the plan holds a `delete` action, a replace (`["delete", "create"]`), or a `create` or `update` change on a resource type outside `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`
- **THEN** the command exits 1 naming the refused resource addresses, and `tofu apply` does not run

#### Scenario: The text is no plan
- **WHEN** `tofu show -json` gives text with no `format_version` and no `resource_changes` or `planned_values`
- **THEN** the command exits 1 and does not count the text as zero changes

#### Scenario: A second run
- **WHEN** every repository already holds `quality` and a `main` with no moved rule
- **THEN** the move writes nothing to GitHub
