# Tasks

## 1. Renovate config

Kind: other (config). Changes: `.github/renovate.json`, `docs/ROUTINE_TASKS.md`.

- [x] 1.1 Delete the copy of the rule and of `statusCheckWhen`, and name the preset in section 7 of `docs/ROUTINE_TASKS.md`.
  - Verification: `$ npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
  - Verification: `$ uv run devops docs check`

## 2. Spec

Kind: other (spec). Changes: `openspec/changes/9591-renovate-use-preset-hold/specs/renovate-service/spec.md`.

- [x] 2.1 Change the requirement of `renovate-service` so that it names the preset.
  - Verification: `$ npx --yes openspec validate 9591-renovate-use-preset-hold --strict`
