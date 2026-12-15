## ADDED Requirements

### Requirement: Devcontainer setup writes the gitleaks-domain config or warns when off

When `devops devcontainer post-start` runs and user configuration sets a domain (`k8s.domain`, `cloudflare.domain`, or `domain`), setup SHALL write `.data/gitleaks/domain.toml` with mode `0600` containing one standalone `configured-domain` rule and no `[extend]` or `[allowlist]`, without printing the domain value. When no domain is configured, setup SHALL print one notice stating that the `gitleaks-domain` hook check is off and SHALL not write `.data/gitleaks/domain.toml`.

#### Scenario: Devcontainer setup with a configured domain catches a staged leak
- **WHEN** `k8s.domain` is set to `example.com` and `devops devcontainer post-start` runs on a workspace
- **THEN** `.data/gitleaks/domain.toml` is created with mode `0600` and no `[extend]` section
- **AND** output does not contain `example.com`
- **AND** `gitleaks git --pre-commit --redact --staged --config .data/gitleaks/domain.toml` fails on a staged file under `tests/` containing `example.com` and passes on a staged file containing `example.org`

#### Scenario: Devcontainer setup without a configured domain prints one notice
- **WHEN** no domain is configured and `devops devcontainer post-start` runs on a workspace
- **THEN** output includes a single warning stating that the `gitleaks-domain` hook check is off
- **AND** `.data/gitleaks/domain.toml` is not created
