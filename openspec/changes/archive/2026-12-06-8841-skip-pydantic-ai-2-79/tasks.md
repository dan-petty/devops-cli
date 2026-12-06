# Tasks

## 1. Renovate config

Kind: other (config). Reads: `pyproject.toml`, `uv.lock`. Changes: `.github/renovate.json`.

- [x] 1.1 Update `.github/renovate.json` to skip `2.79.0` alongside `2.78.0` for `pydantic-ai` and `pydantic-ai-slim`, and `0.79.0` alongside `0.78.0` for `pydantic-ai-harness`.
  - Verification: `$ npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- [x] 1.2 Prove that the pins of main resolve.
  - Verification: `$ uv lock --check`
