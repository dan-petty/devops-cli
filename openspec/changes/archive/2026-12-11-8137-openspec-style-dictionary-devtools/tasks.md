# Tasks: Take OpenSpec and Style Dictionary from the devtools image (#8137)

- [x] Add `OpenSpec` container job to `.github/workflows/ci.yml` and remove `actions/setup-node`, `npm ci`, and `make test-openspec` from `Static Analysis` while running `SKIP=openspec-validate,openspec-archived make lint`.
- [x] Run `Design Tokens` in `.github/workflows/design-tokens.yml` inside the pinned devtools image and remove `actions/setup-node` and `npm ci`.
- [x] Update `.pre-commit-config.yaml` OpenSpec hook entries to call `openspec` directly and update `Makefile` `STYLE_DICTIONARY ?= style-dictionary`.
- [x] Update `src/devops_cli/roadmap/runner_tools.py`, `tests/invariants/test_workflow_contracts.py`, ADR 0043 Status History, `openspec/specs/release-scheduled-merge/spec.md`, `CONTRIBUTING.md`, `docs/DESIGN.md`, `docs/SDLC.md`, and `ci_quality_gate.md`.
- [x] Validate workflow contracts, ADR records, runner tools, `actionlint`, `zizmor`, and `make design-tokens` locally.
