## ADDED Requirements

### Requirement: Ignored etag drift test verifies per-token wording
The `tf drift` JSON report test SHALL assert that the ignored `etag` entry reason includes both the per-token explanation (`keeps a different value for each token`) and `integrations/terraform-provider-github#3694`.

#### Scenario: Changing the per-token wording fails the etag drift test
- **WHEN** `devops tf drift --json` reports an ignored `etag`-only GitHub drift entry
- **THEN** the test asserts `keeps a different value for each token` and `integrations/terraform-provider-github#3694` in the ignored entry reason
