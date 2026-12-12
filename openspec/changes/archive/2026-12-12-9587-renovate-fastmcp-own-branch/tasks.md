# Tasks

## 1. Renovate config

Kind: other (config). Reads: `pyproject.toml`, `uv.lock`. Changes: `.github/renovate.json`.

- [x] 1.1 Take `fastmcp` out of the group `pydantic-ai`.
  - Verification: `$ npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- [x] 1.2 Prove that the pins of this branch resolve.
  - Verification: `$ uv lock --check`

## 2. Spec

Kind: other (spec). Changes: `openspec/changes/9587-renovate-fastmcp-own-branch/specs/renovate-service/spec.md`.

- [x] 2.1 Rename and change the requirement of `renovate-service` that names `fastmcp` in the group.
  - Verification: `$ npx --yes openspec validate 9587-renovate-fastmcp-own-branch --strict`
