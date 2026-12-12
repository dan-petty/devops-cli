# Tasks

## 1. Renovate config

Kind: other (config). Reads: `pyproject.toml`, `uv.lock`. Changes: `.github/renovate.json`.

- [x] 1.1 Hold each `pep621` update until `renovate/artifacts` is green, and delete the rules that skip releases.
  - Verification: `$ npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- [x] 1.2 Prove that the pins of this branch resolve.
  - Verification: `$ uv lock --check`
- [x] 1.3 Keep the invariant that no rule disables automerge.
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py -k renovate`

## 2. Spec

Kind: other (spec). Changes: `openspec/changes/9574-renovate-hold-unlockable-python/specs/renovate-service/spec.md`.

- [x] 2.1 Change the two requirements of `renovate-service` that name skip rules.
  - Verification: `$ npx --yes openspec validate 9574-renovate-hold-unlockable-python --strict`

## 3. Documents

Kind: other (docs). Changes: `docs/ROUTINE_TASKS.md`, `docs/SDLC.md`.

- [x] 3.1 Replace the skip-list workflow of section 7 of `docs/ROUTINE_TASKS.md` and its two references.
  - Verification: `$ uv run devops docs check`
