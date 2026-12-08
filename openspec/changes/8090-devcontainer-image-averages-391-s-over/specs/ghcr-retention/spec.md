# Spec Delta

## MODIFIED Requirements

### Requirement: The run deletes untagged images and old attestation tags only
The cleanup step MUST set `delete-untagged`, `delete-orphaned-images` and `delete-ghost-images` to true, `delete-tags` to `sha256-*`, `older-than` to `30 days` and `exclude-tags` to `latest,buildcache,buildcache-cli,v*`, so that no run deletes a release tag or a build cache tag.

#### Scenario: A dry run lists no release tag
- **WHEN** a person runs `uv run devops gh workflow run ghcr-retention.yml -f dry_run=true` and reads the log
- **THEN** the log lists only untagged images and `sha256-*` tags older than 30 days, and no `v*`, `latest`, `buildcache` or `buildcache-cli` tag
