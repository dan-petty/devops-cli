## ADDED Requirements

### Requirement: Converge allows create of release environment resources
`CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` SHALL hold `github_repository_environment_deployment_policy` and `github_actions_environment_variable`, so `devops tf converge` permits a `create` or an `update` of either resource type and refuses each `delete` and replace.

#### Scenario: Plan creates the deployment policy
- **WHEN** the saved plan holds one `create` change on a `github_repository_environment_deployment_policy` resource and no other disallowed change
- **THEN** the counts check passes and the command runs `tofu apply` with the saved plan

#### Scenario: Plan creates the environment variable
- **WHEN** the saved plan holds one `create` change on a `github_actions_environment_variable` resource and no other disallowed change
- **THEN** the counts check passes and the command runs `tofu apply` with the saved plan

#### Scenario: Plan creates both release resources
- **WHEN** the saved plan holds one `create` change on a `github_repository_environment_deployment_policy` resource and one `create` change on a `github_actions_environment_variable` resource
- **THEN** the counts check passes with 2 adds and the command runs `tofu apply` with the saved plan

#### Scenario: Plan deletes a release resource
- **WHEN** the saved plan holds one `delete` change on a `github_repository_environment_deployment_policy` resource or on a `github_actions_environment_variable` resource
- **THEN** the counts check stops the run with exit 1 naming the refused resource, and `tofu apply` does not run

#### Scenario: Plan replaces a release resource
- **WHEN** the saved plan holds a replace (`["delete", "create"]`) on a `github_repository_environment_deployment_policy` resource or on a `github_actions_environment_variable` resource
- **THEN** the counts check stops the run with exit 1 naming the refused resource, and `tofu apply` does not run

### Requirement: Release environment resource types are documented
`SECURITY.md` and the `tf-github-agent-guard` spec SHALL name `github_repository_environment_deployment_policy` and `github_actions_environment_variable` in the allowed resource types of `devops tf converge`.

#### Scenario: Reader finds both types
- **WHEN** a reader checks `SECURITY.md` and `openspec/specs/tf-github-agent-guard/spec.md`
- **THEN** both files name `github_repository_environment_deployment_policy` and `github_actions_environment_variable`
