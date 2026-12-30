# Spec Delta

## REMOVED Requirements

### Requirement: README.md holds no generated block
**Reason**: One half states that a deleted command and a deleted option of `devops docs` stay absent, so only a correct new name with `readme` in it made the test fail. The other half states the text of `README.md`, and no program reads that text.
**Migration**: None. `devops docs generate` writes the command matrix to `docs/CLI_REFERENCE.md`, and `uv run devops docs check` compares that page with the commands.
