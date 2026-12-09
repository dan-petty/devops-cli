# Tasks

## 1. Renovate config

Kind: other (config). Reads: `pyproject.toml`, `uv.lock`. Changes: `.github/renovate.json`.

- [x] 1.1 Skip `fastmcp` and `fastmcp-slim` `4.2.8` in the rule of `.github/renovate.json`, and name `pydantic-ai-slim` `2.80.0` as the cap in its description.
  - Verification: `$ npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- [x] 1.2 Prove that the pins of this branch resolve.
  - Verification: `$ uv lock --check`
