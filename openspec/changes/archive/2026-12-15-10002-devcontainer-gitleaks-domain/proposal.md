## Why

The `gitleaks-domain` pre-commit hook in `.pre-commit-config.yaml` reads `.data/gitleaks/domain.toml` (or `GITLEAKS_DOMAIN_CONFIG`) to block commits containing the configured private domain (AGENTS.md rule 10, #8538). When `.data/gitleaks/domain.toml` is missing, the hook warns and exits 0. Devcontainer setup never created this file, so the domain check stayed inactive on fresh devcontainers (#10002).

## What Changes

- Add `render_gitleaks_domain_config` and `sync_gitleaks_domain_config` in `src/devops_cli/security/gitleaks.py` to generate a standalone `.data/gitleaks/domain.toml` (with a single `configured-domain` rule, no `[extend]`, and no `[allowlist]`) from configured user domains (`k8s.domain`, `cloudflare.domain`, or `domain`) with mode `0600`.
- When no domain is configured, emit a single warning action stating that the `gitleaks-domain` hook check is off.
- Invoke `sync_gitleaks_domain_config` in `_run_post_start_lifecycle` (`src/devops_cli/commands/devcontainer.py`) alongside pre-commit hook setup.
- Add tests in `tests/commands/test_devcontainer_gitleaks_domain.py` covering config generation when a domain is configured, warning output when unconfigured, and live detection against the `gitleaks` binary.

## Capabilities

### Modified Capabilities
- `ci-gitleaks`: Provision `.data/gitleaks/domain.toml` during devcontainer setup or print one setup-time notice when no domain is configured.

## Impact

- `src/devops_cli/security/gitleaks.py`
- `src/devops_cli/commands/devcontainer.py`
- `tests/commands/test_devcontainer_gitleaks_domain.py`
