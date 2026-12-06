# Tasks

## 1. Renovate config

Kind: other (config). Reads: `pyproject.toml`, `uv.lock`. Changes: `.github/renovate.json`.

- [x] 1.1 Group `logfire`, `logfire-sdk`, and `/^opentelemetry-/`, enable `ignoreUnstable: false` on `opentelemetry-semantic-conventions` and `opentelemetry-instrumentation-httpx`, and skip `1.46.0`, `1.46.1`, `0.67b0`, and `0.67b1` in `.github/renovate.json`.
  - Verification: `$ npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- [x] 1.2 Prove that the pins of main resolve.
  - Verification: `$ uv lock --check`
