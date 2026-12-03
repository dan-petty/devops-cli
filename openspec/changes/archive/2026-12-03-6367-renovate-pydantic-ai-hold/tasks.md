# Tasks

## 1. Renovate config

- [x] 1.1 Group pydantic-ai, pydantic-ai-slim, pydantic-ai-harness and fastmcp, skip pydantic-ai 2.78.0 and harness 0.78.0, and delete the `kjanat/actionlint` rule in `.github/renovate.json`.
  - Verification: `$ npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- [x] 1.2 Prove that the pins of main resolve.
  - Verification: `$ uv lock --check`
- [x] 1.3 Prove that no file names the deleted rule's image.
  - Verification: `$ ! git grep -n kjanat -- .github Dockerfile .devcontainer ':!.github/renovate.json'`
