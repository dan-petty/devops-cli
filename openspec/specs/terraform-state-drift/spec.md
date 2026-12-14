# terraform-state-drift Specification

## Purpose
How OpenTofu and Terraform state inspection and drift detection execute through CLI JSON interfaces to support encrypted state and modules.

## Requirements

### Requirement: State inspection reads state through tofu show -json
The state reading implementation SHALL run `tofu show -json` (or `terraform show -json` when OpenTofu is absent) to extract recorded state resources and modules from initialized working directories.

#### Scenario: Initialized directory with child modules
- **WHEN** an initialized directory contains declared modules and `tofu show -json` outputs resources under `child_modules`
- **THEN** state inspection includes all child module resources, and drift detection marks them as in sync rather than orphaned

#### Scenario: Encrypted state backend
- **WHEN** OpenTofu uses client-side state encryption and `tofu show -json` outputs decrypted state
- **THEN** state inspection populates the resources list instead of returning an empty state

### Requirement: Drift detection reads live changes through tofu plan -refresh-only -json
The drift detection command SHALL run `tofu plan -refresh-only` (or `terraform plan -refresh-only`) into a saved plan and read its `resource_drift` entries with `tofu show -json <plan file>`. For each entry, it SHALL name the top-level attributes whose values differ between `change.before` and `change.after`, and it SHALL show no attribute value.

#### Scenario: Attribute drift on a declared resource
- **WHEN** the saved refresh-only plan holds a `resource_drift` entry of `registry.opentofu.org/integrations/github` whose `etag` and `rules` changed
- **THEN** drift detection marks that resource as drifted and reports drift detected. The table row and `changed_attributes` of the JSON report name `etag, rules`, and the output holds no attribute value

### Requirement: Uninitialized directory reports state unavailable
When a directory is not initialized with `.terraform`, or when `tofu show -json` reads no state, drift detection SHALL report that state is unavailable. It SHALL name `tofu init` and exit `1`, because it did no drift check.

#### Scenario: Running drift on uninitialized directory
- **WHEN** `devops tf drift` runs on a directory lacking a `.terraform` directory
- **THEN** the command warns that state is unavailable, advises running `tofu init`, and exits `1`

#### Scenario: JSON output on an uninitialized directory
- **WHEN** `devops tf drift --json` runs on a directory lacking a `.terraform` directory
- **THEN** the command writes a drift report with `state_present` false and exits `1`

#### Scenario: tofu show writes no state
- **WHEN** `devops tf drift` runs in a directory with `.terraform`, and a fake `tofu show -json` exits `0` and writes no output
- **THEN** the command warns that state is unavailable, runs no `tofu plan`, and exits `1`

### Requirement: Drift detection ignores an entry whose changed attributes can change alone
A `resource_drift` entry SHALL NOT count as drift when it has at least one changed top-level attribute and the union of the attributes that the ignore rule maps to the provider of the entry and the attributes that it maps to the pair of the provider and the `type` of the entry holds each changed attribute. The report SHALL list the entry as ignored, with its address, its changed attributes and its reason. Each other entry SHALL count as drift.

#### Scenario: An etag-only entry of integrations/github
- **WHEN** the saved refresh-only plan holds a `resource_drift` entry of `registry.opentofu.org/integrations/github` or `registry.terraform.io/integrations/github` whose only changed attribute is `etag`
- **THEN** `parse_plan_drift` does not return its address. The JSON report lists it in `ignored` with the attributes `["etag"]` and a reason. The table summary reads `0 drifted, 1 ignored, <n> in sync`

#### Scenario: An etag-only entry of another provider
- **WHEN** the saved refresh-only plan holds a `resource_drift` entry of `registry.opentofu.org/hashicorp/aws` whose only changed attribute is `etag`
- **THEN** drift detection marks that resource as drifted with the changed attribute `etag`

#### Scenario: Vulnerability alerts only on github_repository
- **WHEN** `detect_drift` reads a `resource_drift` entry of type `github_repository` and provider `registry.opentofu.org/integrations/github` or `registry.terraform.io/integrations/github` whose only changed attribute is `vulnerability_alerts`
- **THEN** `drifted` holds no address of the entry, and the JSON report lists it in `ignored` with the attribute `vulnerability_alerts` and a non-empty reason

#### Scenario: Vulnerability alerts and description changed
- **WHEN** `detect_drift` reads a `github_repository` entry of integrations/github with `vulnerability_alerts` and `description` changed
- **THEN** `drifted` holds the address, `changed_attributes` holds `description` and `vulnerability_alerts`, and `ignored` is empty

#### Scenario: Another resource type with vulnerability_alerts
- **WHEN** `detect_drift` reads an entry of type `github_actions_secret` of integrations/github with only `vulnerability_alerts` changed
- **THEN** `drifted` holds the address with the changed attribute `vulnerability_alerts`, and `ignored` is empty

#### Scenario: The alerts resource changes enabled
- **WHEN** `detect_drift` reads an entry of type `github_repository_vulnerability_alerts` of integrations/github that changes `enabled` from `false` to `true`
- **THEN** `drifted` holds the address with the changed attribute `enabled`, and `ignored` is empty

### Requirement: The reason of an ignored entry names its attribute
An ignored `resource_drift` entry SHALL carry a reason for each of its changed attributes. The reason of an `etag` entry SHALL name the per-token value and integrations/terraform-provider-github#3694. The reason of a `vulnerability_alerts` entry SHALL name the deprecated copy of the setting that `github_repository_vulnerability_alerts` manages, and SHALL NOT name `etag` or integrations/terraform-provider-github#3694.

#### Scenario: Reason of the etag entry
- **WHEN** `detect_drift` reads a `github_repository_ruleset` entry of integrations/github whose only changed attribute is `etag`
- **THEN** the `ignored` row holds a reason that names `etag` and `3694`

#### Scenario: Reason of the vulnerability_alerts entry
- **WHEN** `detect_drift` reads a `github_repository` entry of integrations/github whose only changed attribute is `vulnerability_alerts`
- **THEN** the `ignored` row holds a reason that names `vulnerability_alerts` and holds neither `etag` nor `3694`

### Requirement: The converge drift gate uses the same ignore rule
`require_no_drift` of `devops tf converge` SHALL treat a `resource_drift` entry as no drift when the drift rule ignores it. It SHALL print the ignored entry with its reason.

#### Scenario: Converge gate with the ignored entry
- **WHEN** `require_no_drift` reads a plan whose only `resource_drift` entry is the `github_repository` entry with `vulnerability_alerts` changed
- **THEN** `require_no_drift` returns with no `TFConvergeError`

### Requirement: The drift command help names the ignored attributes
The docstring of `devops tf drift` SHALL name the ignored attributes of integrations/github. `docs/CLI_REFERENCE.md` and `docs/commands/tf.md` SHALL hold the text of that docstring.

#### Scenario: The generated documentation is current
- **WHEN** an agent runs `uv run devops docs generate` and then `uv run pre-commit run docs-check --hook-stage manual --all-files`
- **THEN** the hook exits 0, and `git grep -q vulnerability_alerts docs/commands/tf.md` exits 0
