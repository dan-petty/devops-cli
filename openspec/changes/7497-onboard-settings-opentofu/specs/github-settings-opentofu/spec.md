## Purpose

The contract of the OpenTofu code that holds the repository settings of each owner account (ADR 0041, ADR 0063): the module `tf/modules/github-repository` of dan-petty/infra, the roots `tf/github/<owner>` and `tf/github/<owner>-private` of dan-petty/homelab, their validators, the command that applies them after the merge, and the live checks that prove an import. `devops repos onboard` relies on this contract for each setting that it no longer writes.

## ADDED Requirements

### Requirement: OpenTofu holds the provider settings of each repository
The root `tf/github/<owner>` of dan-petty/homelab SHALL declare each public repository of the account, and `tf/github/<owner>-private` of dan-petty/homelab each private one, through the module `tf/modules/github-repository` of dan-petty/infra at a release tag. The module SHALL declare the repository, its vulnerability alerts, its workflow permissions, its `main` ruleset and its environment `release`, and SHALL keep the repository with `prevent_destroy`.

#### Scenario: The roots validate
- **WHEN** the operator runs `tofu fmt -check -recursive`, `tofu init -backend=false`, `tofu validate` and `tflint` in each root
- **THEN** each command exits 0

#### Scenario: The module tests pass offline
- **WHEN** the operator runs `tofu test` in `tf/modules/github-repository` of dan-petty/infra, with `mock_provider "github"`
- **THEN** it passes, and a run with the visibility `internal` fails on the validation of `var.settings`

#### Scenario: Trivy finds no misconfiguration without a judgment
- **WHEN** the operator runs `trivy config` on the module and on each root
- **THEN** each finding has a judgment in `.trivyignore.yaml`, and GIT-0001 of a public repository has the judgment of the owner

### Requirement: The root pins its versions and keeps its state in tofu-state
Each root SHALL pin exact versions of OpenTofu and `integrations/github`, SHALL keep `.terraform.lock.hcl` in git, and SHALL keep its state in the `kubernetes` backend in namespace `tofu-state`, with one `secret_suffix` for each root.

#### Scenario: The state Secrets
- **WHEN** the operator runs `kubectl get secret -n tofu-state tfstate-default-github-dan-petty tfstate-default-github-dan-petty-private` after the first apply of each root
- **THEN** both Secrets exist, and `git ls-files tf/github` of each repository lists no state file

### Requirement: A pull request of homelab gets the plan of its change
A pull request of dan-petty/homelab that changes a root SHALL get `tofu plan -refresh=false -lock=false` of that root as a comment. No workflow of dan-petty/infra SHALL plan a root.

#### Scenario: A change of one entry
- **WHEN** a pull request of dan-petty/homelab changes one value of an entry of `repositories.yaml`
- **THEN** the pull request gets a comment from `tofu plan -refresh=false -lock=false` that shows the update of that one attribute, and no change of the merge settings of another repository

### Requirement: A command applies after the merge
A root SHALL apply with `devops tf converge <root>` after the merge of its pull request (ADR 0046, ADR 0063), with the saved-plan review of a second agent. A person SHALL apply each change that the command refuses. No workflow of dan-petty/infra SHALL plan, comment or apply.

#### Scenario: Converge applies an environment
- **WHEN** the saved plan of a root holds one `create` of `github_repository_environment` and one `update` of `github_workflow_repository_permissions`, and no other change
- **THEN** `devops tf converge` runs `tofu apply` with the saved plan file and prints no refusal, and a `delete` of either type or a `create` of `github_repository_webhook` stops the run before the apply

#### Scenario: A change that the command refuses
- **WHEN** the saved plan holds a delete, a replace or a resource type outside `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`
- **THEN** `devops tf converge` exits 1 and names the refused address, and a person applies the change

#### Scenario: No infra workflow
- **WHEN** the operator lists `.github/workflows` of dan-petty/infra
- **THEN** it holds no workflow that runs `tofu plan` or `tofu apply`

### Requirement: The state is reached from the machine of the operator
Each `devops tf` command on a root SHALL reach the state in namespace `tofu-state` from the machine of the operator, with the kubeconfig of the operator. dan-petty/infra SHALL register no runner scale set.

#### Scenario: The state is reached
- **WHEN** the operator runs `devops tf init` on `tf/github/dan-petty` from a machine that reaches the cluster
- **THEN** the command finds the state Secret `tfstate-default-github-dan-petty` and exits 0

### Requirement: The import changes nothing
Each root SHALL hold one `import` block with `for_each` for each resource of the module, and the blocks SHALL stay in the code. The first entry of a live repository in `repositories.yaml` SHALL copy its live values, so the first apply changes no setting on GitHub.

#### Scenario: The first plan
- **WHEN** the first run of `devops tf converge` shows its saved plan of an import, before the second run
- **THEN** the summary is `<n> to import, 0 to add, 0 to change, 0 to destroy`

#### Scenario: After the import
- **WHEN** the drift job runs `tofu plan -detailed-exitcode` after the import apply
- **THEN** the command exits 0

#### Scenario: A lost state
- **WHEN** the state Secret of a root is gone, and the operator runs `tofu plan`
- **THEN** the plan imports each resource, and adds, changes and destroys none

### Requirement: A plan shows the removal of a required check
A change of the required checks of a repository in `repositories.yaml` SHALL show in the plan as an update of its `github_repository_ruleset`, also when the change removes a check.

#### Scenario: One required check less
- **WHEN** one entry of `required_checks` of a repository is removed from `repositories.yaml`, and `tofu plan -refresh=false -lock=false` runs on the pull request
- **THEN** the plan updates `github_repository_ruleset.main` of that repository in place, and the change removes the `required_check` of that name

### Requirement: An unknown key of the facts fails the plan
Each root SHALL fail the plan when an entry of `repositories.yaml` holds a key that the module does not declare, because the object conversion of OpenTofu drops an unknown key with no error.

#### Scenario: A misspelled key
- **WHEN** an entry of `repositories.yaml` holds `vissibility`, and `tofu plan -refresh=false -lock=false` runs on the pull request
- **THEN** the plan fails with an error that names the repository and the key

### Requirement: The state holds no secret value
No root and no module SHALL declare a resource that keeps a secret value in the state: an Actions, Dependabot or Codespaces secret, or a webhook. `devops repos onboard` keeps the release key. The Service uses one GitHub App webhook (#4417), so no repository needs a webhook as code. The first repository Actions variable SHALL be declared in the module as `github_actions_variable`, because it holds no secret.

#### Scenario: No secret resource
- **WHEN** the operator runs `! git grep -nE 'resource "github_(actions_(environment_)?secret|actions_organization_secret|dependabot_secret|codespaces_secret|repository_webhook)"' -- tf/` in dan-petty/infra and in dan-petty/homelab
- **THEN** each command exits 0

### Requirement: The main ruleset holds only rules of the provider
The `main` ruleset of each repository SHALL hold no rule that `integrations/terraform-provider-github` cannot hold. The rules `code_quality` and `code_coverage` SHALL live in the ruleset `quality` of the repository until the provider holds them (`integrations/terraform-provider-github#3664`). `devops tf converge` makes the move, and no one-time script of the owner exists (ADR 0046).

#### Scenario: The rules of the two rulesets
- **WHEN** the operator runs `devops gh api repos/<owner>/<repo>/rulesets/<id> --jq '[.rules[].type]'` for the rulesets `main` and `quality` after the first apply that changes `main`
- **THEN** the types of `main` hold neither `code_quality` nor `code_coverage`, and the types of `quality` hold `code_quality`
