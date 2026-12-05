# ai-gateway-routing Delta Specification

## MODIFIED Requirements

### Requirement: A render writes only the rendered regions
`devops ai gateway render` SHALL write only the regions between the `rendered` lines of the profiles, the services and the gateway config of the tree. Without `--apply`, it SHALL show the diff and write no file. With `--check`, it SHALL print the unified diff and exit 1 when any region differs, SHALL exit 0 with no diff when current, SHALL write no file, and SHALL refuse `--check` together with `--apply` as a usage error.

#### Scenario: A second render
- **WHEN** the output of a render is rendered again with the same inputs
- **THEN** the output does not change

#### Scenario: A lower threshold
- **WHEN** an output of a higher threshold is rendered with a lower one
- **THEN** the output equals a render of the lower threshold from empty regions

#### Scenario: Check mode fails on a stale region and passes when current
- **WHEN** `devops ai gateway render --check --k8s-dir <dir>` runs on stale rendered regions vs current rendered regions
- **THEN** stale regions print a unified diff and exit 1 without writing files, current regions exit 0 with no diff without writing files, and `--check --apply` exits 2 as mutually exclusive
