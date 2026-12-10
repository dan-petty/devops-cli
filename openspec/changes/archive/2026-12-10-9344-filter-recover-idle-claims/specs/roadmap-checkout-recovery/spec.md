## ADDED Requirements

### Requirement: Checkout recovery passes only roadmap items to idle-claim recovery
`recover_checkouts` SHALL filter open repository issues through `select_items(issues)` before calling `recover_idle_claims`, so non-roadmap issues such as `<!-- devops roadmap onboard -->` with an aged `owner/agent` label do not raise `RoadmapClaimError`.

#### Scenario: Onboard issue with aged agent claim does not fail recover_checkouts
- **WHEN** `recover_checkouts` runs against a repository containing an open `<!-- devops roadmap onboard -->` issue with an aged `owner/agent` label and `claim.at` timestamp
- **THEN** `recover_checkouts` skips the non-roadmap issue and returns without raising `RoadmapClaimError`
