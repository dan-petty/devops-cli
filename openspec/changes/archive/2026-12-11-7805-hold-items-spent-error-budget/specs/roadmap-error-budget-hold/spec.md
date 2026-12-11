# roadmap-error-budget-hold Specification

## Purpose

How `devops_cli.roadmap.error_budget` reads 28-day SLO error budgets once from `evaluate_sre` and `load_slo_specs`, resolves the service catalog safely without `resolve_environment`, matches items to services, and applies the SRE8 hold with exemptions in the implement row.

## ADDED Requirements

### Requirement: One 28-day budget read
`read_slo_budgets` SHALL return each SLO's 28-day `budget_left`, `budget_used_percent`, `events`, and checkout-relative Sloth spec path using one `evaluate_sre` call and one `load_slo_specs` call.

#### Scenario: The budget read reuses the SLO read
- **WHEN** `read_slo_budgets` runs with a checkout, a 28-day `ReviewWindow`, and a Prometheus URL while `evaluate_sre` and `load_slo_specs` are patched to return fixture data
- **THEN** each patched function is called once and the returned state holds `budget_left`, `budget_used_percent` (`budget_used * 100`), `events`, and `spec_path`

### Requirement: Spent budget holds a plain item
`evaluate_error_budget_hold` SHALL return `hold` with the matched service and reason `budget-spent` when an SLO of that service has `budget_left <= 0.0` and no exemption applies.

#### Scenario: A spent budget holds a plain item
- **WHEN** `evaluate_error_budget_hold` runs on a plain item of service `web` whose 28-day budget state has `budget_left` `0.0`
- **THEN** the decision is `hold` with service `web` and reason `budget-spent`

### Requirement: Exempt classes pass the hold
`evaluate_error_budget_hold` SHALL return `pass` naming the exemption class when a held service's item fixes the spent SLO spec, carries `priority/p0-critical`, or carries `type/security`.

#### Scenario: Each exempt class passes
- **WHEN** `evaluate_error_budget_hold` runs on an item changing the spent SLO's spec path, an item labeled `priority/p0-critical`, and an item labeled `type/security`
- **THEN** each decision is `pass` and records its exemption class

### Requirement: Service match by label or path
`match_item_service` SHALL match an item to a catalog service by `scope/<service>` label first, else by a changed path segment matching a catalog service name or application name.

#### Scenario: Label, service path, and application path match
- **WHEN** `match_item_service` evaluates an item with `scope/devops`, an item changing `k8s/devops/configmap.yaml`, and an item changing `apps/devops-cli/values.yaml`
- **THEN** each returns service `devops`

### Requirement: Catalog from the profile fact with empty fallback
`load_service_catalog` MUST read `catalog.toml` from an explicit catalog path or `find_environment` and return an empty catalog when no tree exists, `find_environment` raises `ConfigurationError`, or `catalog.toml` is missing.

#### Scenario: Unset or missing catalog returns empty
- **WHEN** `load_service_catalog` runs with no environment tree, with `find_environment` raising `ConfigurationError`, or with a tree missing `catalog.toml`
- **THEN** it returns an empty tuple without raising an exception

### Requirement: Missing budget data applies no hold
`evaluate_error_budget_hold` SHALL return `pass` when no budget state exists for the matched service, and the implement row SHALL treat budget read errors as no budget data.

#### Scenario: Missing state or read error passes
- **WHEN** the hold evaluates an item with no budget state for its service or when `read_slo_budgets` raises an error during a round
- **THEN** the item is not held and the decision notes missing budget data

### Requirement: Implement row respects error-budget mode
The setting `roadmap.error_budget.mode` SHALL have type `RowMode` and default `plan`: `off` skips reading budgets, `plan` logs held decisions and starts items, and `on` logs held decisions and starts no held item.

#### Scenario: Mode controls budget reads and Job submission
- **WHEN** the implement round runs on a held item in modes `off`, `plan`, and `on`
- **THEN** `off` makes zero budget reads and starts the item, `plan` logs the hold and starts the item, and `on` logs the hold and creates no Job
