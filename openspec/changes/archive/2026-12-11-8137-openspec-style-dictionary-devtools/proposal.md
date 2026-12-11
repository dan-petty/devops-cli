# Proposal: Take OpenSpec and Style Dictionary from the devtools image (#8137)

## Why

The `Static Analysis` job in `.github/workflows/ci.yml` and the `Design Tokens` job in `.github/workflows/design-tokens.yml` install Node tools with `actions/setup-node` and `npm ci --ignore-scripts`. A network stall during `npm ci` exhausted the 6-minute job limit without diagnostic output. The owner decided on 2026-12-02 that workflows take their tools from the devtools image and run no `npm ci` or `setup-*` step unless publishing an image.

## What Changes

- Add the `OpenSpec` job (`container:` using the pinned devtools image from `.devcontainer/Dockerfile:10`, `timeout-minutes: 6`) to `.github/workflows/ci.yml` running `openspec validate --all --strict`, `openspec validate --archived`, and `make test-openspec` with no `if` condition.
- Remove `actions/setup-node`, `npm ci --ignore-scripts`, and `make test-openspec` from `Static Analysis`, and run `SKIP=openspec-validate,openspec-archived make lint`.
- Run `Design Tokens` in `.github/workflows/design-tokens.yml` inside the pinned devtools image and remove `actions/setup-node` and `npm ci --ignore-scripts`.
- Change `.pre-commit-config.yaml` OpenSpec hooks to call `openspec` directly from `PATH`, change `STYLE_DICTIONARY` in `Makefile` to `style-dictionary`, and remove the OpenSpec hook purposes from `npm` in `src/devops_cli/roadmap/runner_tools.py`.
- Add `OpenSpec` to `_required_check_skip_problems`, `openspec/specs/release-scheduled-merge/spec.md`, `docs/adr/0043-required-checks-and-main-ruleset-gate-merges.md` Status History, `docs/SDLC.md`, `CONTRIBUTING.md`, `docs/DESIGN.md`, and `ci_quality_gate.md`.

## Existing Tool Considered

The devtools image already holds `@fission-ai/openspec` and `style-dictionary` on `/usr/local/bin`. GitHub Actions `container:` runs the two jobs inside that image, and pre-commit `SKIP` skips the two OpenSpec hooks on the `Static Analysis` host job. No new code is added.

## Impact

- Affected specs: `release-scheduled-merge`
- Affected workflows and config: `.github/workflows/ci.yml`, `.github/workflows/design-tokens.yml`, `.pre-commit-config.yaml`, `Makefile`
- Affected tests and docs: `tests/invariants/test_workflow_contracts.py`, `src/devops_cli/roadmap/runner_tools.py`, `docs/adr/0043-...md`, `CONTRIBUTING.md`, `docs/DESIGN.md`, `docs/SDLC.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md`
