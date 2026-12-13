## MODIFIED Requirements

### Requirement: Drift detection reads live changes through tofu plan -refresh-only -json
The drift detection command SHALL run `tofu plan -refresh-only` (or `terraform plan -refresh-only`) into a saved plan and read its `resource_drift` entries with `tofu show -json <plan file>`. For each entry, it SHALL name the top-level attributes whose values differ between `change.before` and `change.after`, and it SHALL show no attribute value.

#### Scenario: Attribute drift on a declared resource
- **WHEN** the saved refresh-only plan holds a `resource_drift` entry of `registry.opentofu.org/integrations/github` whose `etag` and `rules` changed
- **THEN** drift detection marks that resource as drifted and reports drift detected. The table row and `changed_attributes` of the JSON report name `etag, rules`, and the output holds no attribute value

## ADDED Requirements

### Requirement: Drift detection ignores an etag-only entry of integrations/github
A `resource_drift` entry SHALL NOT count as drift when all of these conditions are true:

- Its provider is a key of `CONST_TF_DRIFT_IGNORED_ATTRIBUTES`.
- The entry has at least one changed attribute.
- The set of its provider holds each changed attribute.

The report SHALL list the entry as ignored, with its address, its changed attributes and the reason. Each other entry SHALL count as drift, also an entry with no changed attribute.

#### Scenario: An etag-only entry of integrations/github
- **WHEN** the saved refresh-only plan holds a `resource_drift` entry of `registry.opentofu.org/integrations/github` or `registry.terraform.io/integrations/github` whose only changed attribute is `etag`
- **THEN** `parse_plan_drift` does not return its address. The JSON report lists it in `ignored` with the attributes `["etag"]` and a reason. The table summary reads `0 drifted, 1 ignored, <n> in sync`

#### Scenario: An etag-only entry of another provider
- **WHEN** the saved refresh-only plan holds a `resource_drift` entry of `registry.opentofu.org/hashicorp/aws` whose only changed attribute is `etag`
- **THEN** drift detection marks that resource as drifted with the changed attribute `etag`
