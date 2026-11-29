## MODIFIED Requirements

### Requirement: review-request-plans
Eleven external-request commands in `review` SHALL carry the `request-plan` dry-run class: `review benchmark`, `review branch`, `review corpus score`, `review intake`, `review path`, `review pr`, `review samples fetch`, `review samples validate`, `review score`, `review templates check`, and `review templates sweep`. Under dry run, each command SHALL make zero external requests and output its planned requests.

#### Scenario: Dry run on review path
- **WHEN** user executes `devops review path src/ --dry-run`
- **THEN** the command prints planned LLM review requests and makes zero external calls

#### Scenario: Dry run on review samples fetch
- **WHEN** user executes `devops review samples fetch --dry-run`
- **THEN** the command prints planned git clone and fetch requests and makes zero network calls

### Requirement: review-no-external-request
Nine local review commands SHALL carry the `no-external-request` dry-run class: `review`, `review corpus generate`, `review export-feedback`, `review findings`, `review rules test`, `review samples list`, `review stats`, `review templates list`, and `review verify`. Under `devops --dry-run`, each command SHALL run locally with no external requests, and mutating commands SHALL preview writes on disk without writing.

#### Scenario: Dry run on review export-feedback
- **WHEN** user executes `devops review export-feedback --dry-run`
- **THEN** the command prints planned feedback export details and writes no file

#### Scenario: Dry run on review stats
- **WHEN** user executes `devops --dry-run review stats`
- **THEN** the command renders local review session statistics without external requests

#### Scenario: Dry run on review corpus generate and alias
- **WHEN** user executes `devops review corpus generate src --dry-run` or `devops ai review corpus generate src --dry-run`
- **THEN** the command exits 0, lists the target corpus folder and candidate files, lists no external request, and writes no file or directory
