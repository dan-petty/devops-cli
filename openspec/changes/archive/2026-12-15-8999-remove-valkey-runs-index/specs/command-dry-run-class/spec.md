## REMOVED Requirements

### Requirement: ai-runs-cost-update-request-plans
**Reason**: The shared Valkey run index was removed (#8999), so `devops ai runs` subcommands make no external requests and `reindex` was deleted.
**Migration**: Networked AI pricing commands stay under `ai-cost-update-request-plans`; `ai runs` commands move to `no-external-request`.

## ADDED Requirements

### Requirement: ai-cost-update-request-plans
The networked AI pricing commands (`ai cost update-pricing` and `ai cost reconcile-openrouter`) SHALL carry the `request-plan` dry-run class.
Each command SHALL expose `--dry-run`, make zero external requests during a dry run, and output its planned requests.

#### Scenario: Dry run on ai cost update-pricing
- **WHEN** user executes `devops ai cost update-pricing --dry-run`
- **THEN** no outbound HTTP pricing request is dispatched and planned pricing synchronization requests are printed

#### Scenario: Dry run on ai cost reconcile-openrouter
- **WHEN** user executes `devops ai cost reconcile-openrouter --dry-run`
- **THEN** no outbound HTTP request is dispatched and planned reconciliation requests are printed

## MODIFIED Requirements

### Requirement: ai-cost-local-preview
The mutating local AI commands (`ai cost reset`, `ai cost set-price`, and `ai runs baseline set`) SHALL expose `--dry-run` and carry the `no-external-request` dry-run class.
Under `--dry-run`, each command SHALL print the planned state modification and write nothing.

#### Scenario: Dry run on ai cost reset
- **WHEN** user executes `devops ai cost reset --dry-run`
- **THEN** the reset preview is printed and no spend ledger records are cleared

#### Scenario: Dry run on ai cost set-price
- **WHEN** user executes `devops ai cost set-price gpt-4o 2.50 10.00 --dry-run`
- **THEN** the configured price preview is printed and custom pricing is not persisted

#### Scenario: Dry run on ai runs baseline set
- **WHEN** user executes `devops ai runs baseline set test-run --dry-run`
- **THEN** the baseline preview is printed and no baseline file is modified

### Requirement: ai-runs-cost-cache-no-external-request
The local AI cache, cost, and run commands (`ai cache clear`, `ai cache status`, `ai cost`, `ai cost list-pricing`, `ai cost payback`, `ai cost payoff`, `ai cost prometheus`, `ai cost report`, `ai cost roi`, `ai runs baseline list`, `ai runs baseline show`, `ai runs check`, `ai runs compare`, `ai runs connect`, `ai runs list`, and `ai runs show`) SHALL carry the `no-external-request` dry-run class.
Each command SHALL execute locally without external network or cluster requests under `devops --dry-run`.

#### Scenario: Dry run on ai cache clear
- **WHEN** user executes `devops --dry-run ai cache clear`
- **THEN** the command clears cache entries locally without echo-only preview shim

#### Scenario: Dry run on ai cost report
- **WHEN** user executes `devops --dry-run ai cost report`
- **THEN** the command generates the spend report from local data without external requests
