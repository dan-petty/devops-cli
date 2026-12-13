# Tasks

## 1. Documents

- [x] 1.1 Add the rule for the proof of each behavior claim to the `design` list of `openspec/config.yaml`
  - Verification: `$ git grep -c "Name the proof of each claim" -- openspec/config.yaml`
- [x] 1.2 Validate the change and the config
  - Verification: `$ uv run devops openspec validate --all --strict`
