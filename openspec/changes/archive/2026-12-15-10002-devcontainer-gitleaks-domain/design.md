## Context

`gitleaks-domain` (#8538) expects a standalone private TOML config at `.data/gitleaks/domain.toml` with one `[[rules]]` entry (`id = "configured-domain"`), no `[extend]`, and no `[allowlist]` so `tests/` and archived OpenSpec paths are scanned too.

## Goals / Non-Goals

- **Goals:**
  - Automatically write `.data/gitleaks/domain.toml` (mode `0600`) during `devops devcontainer post-start` whenever a domain is set in user config (`k8s.domain`, `cloudflare.domain`, or `domain`).
  - Print one setup notice when no domain is configured so the inactive check is visible at setup time.
  - Never print the configured domain value in command output.
- **Non-Goals:**
  - Changing the CI `GITLEAKS_DOMAIN_CONFIG_TOML` secret or modifying `.gitleaks.toml`.

## Decisions

- **Run inside `_run_post_start_lifecycle`:** `post-start` runs both right after `post-create` in a fresh devcontainer and on subsequent starts, alongside `pre-commit install`, keeping `.data/gitleaks/domain.toml` in sync if the user updates their domain.
- **Reuse `configured_domains(settings)`:** Reads normalized `k8s.domain` and `cloudflare.domain` via `devops_cli.core.dns_names.configured_domains`, plus `settings.domain` if set, deduplicated in order.
- **Case-insensitive DNS boundary regex:** `(?i)(?:^|[^a-z0-9-])<escaped>(?:[^a-z0-9-]|$)` matches exact domain and subdomains (`app.example.com`, `https://example.com/`) without false positives on unrelated suffixes/prefixes (`notexample.com`, `example-com`).

## Risks / Trade-offs

- **Empty `config.yaml` in fresh environments:** Emits a single warning line without failing `post-start`, matching the fail-open local design of `#8538`.
