## ADDED Requirements

### Requirement: Shard helpers live in test_shards
`shard_test_files`, `directory_modules`, `is_test_module`, and `recorded_durations` SHALL live in `devops_cli.core.test_shards`, and `.github/workflows/service-image-test.yml` and `devops test durations` SHALL import them from `devops_cli.core.test_shards`.

#### Scenario: Shard module exports all four helpers
- **WHEN** `devops_cli.core.test_shards` is imported and `shard_test_files` runs for shards 1..N
- **THEN** all four helpers are available and partition the test modules deterministically
