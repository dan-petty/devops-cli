# Tasks

## 1. Dependencies and Renovate config

Kind: other (dependencies). Reads: `pyproject.toml`, `uv.lock`, `.github/renovate.json`. Changes: `pyproject.toml`, `uv.lock`, `.github/renovate.json`.

- [x] 1.1 Update `pydantic-ai[spec]` to `2.79.0`, `pydantic-ai-harness[coder]` to `0.79.0`, and `fastmcp` to `4.2.5` in `pyproject.toml` and regenerate `uv.lock`.
  - Verification: `$ uv lock --check`
- [x] 1.2 Audit the updated Python lockfile and verify strict typing and AI/telemetry/roadmap tests.
  - Verification: `$ uv run pre-commit run uv-audit --hook-stage manual --all-files && uv run mypy --strict src`
- [x] 1.3 Update `.github/renovate.json` to remove the `pydantic-ai` / `pydantic-ai-harness` `2.78.0` / `2.79.0` skips and skip `fastmcp` / `fastmcp-slim` `4.2.6` and `4.2.7`.
  - Verification: `$ npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
