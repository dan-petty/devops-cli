## ADDED Requirements

### Requirement: Push plan and output name removed live keys
`devops k8s push-secrets` SHALL list each live key that `devops-cli` owns alone and no longer writes in both `--plan` (`<key> (no row) would remove`) and push output (`<key> (no row) removed`), without printing its value. Live keys owned by another manager SHALL NOT be listed as removed.

#### Scenario: Plan and push name an owned retired key and ignore a foreign key
- **WHEN** `devops k8s push-secrets` runs `--plan` and push on a Secret that holds an owned retired key and a foreign-owned key with no table row
- **THEN** the output names the owned retired key as `would remove` in `--plan` and `removed` in push output, omits the foreign-owned key, and prints neither value
