# Tasks

## 1. The rule of the bundle packages (config)

Kind: other. Reads: `package.json`, `web/`, `.github/renovate.json`.
Changes: `.github/renovate.json`, `tests/invariants/test_workflow_contracts.py`.

- [x] 1.1 Add the contract test and see it fail for the eight packages.
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py -k "bundle or renovate"`
- [x] 1.2 Add the rule with the prefix `fix(deps):`.
  - Verification: `$ npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`

## 2. The documents (documents)

Kind: documents. Changes: `docs/SDLC.md`, `CONTRIBUTING.md`.

- [x] 2.1 State the build step as the one necessary step, and the exception for the bundle folder on a Renovate branch.
  - Verification: `$ uv run devops docs check`
