# Proposal: sync SDLC and Renovate spec with infra preset

## Why
`docs/SDLC.md` and `openspec/specs/release-concurrency-and-renovate/spec.md` still describe removed Renovate schedule and cap rules (`Monday` minor schedule, 2 PRs/hour, at most 8 open PRs, `rebaseWhen: conflicted`, `updateNotScheduled: false`) and omit the duplicate-PR prevention rules added in `dan-petty/infra` (#343): cross-manager groups (`uv`, `ruff`, `rumdl`, `actionlint`), `separateMinorPatch: false` on `dan-petty/github-workflows` workflow callers, and the weekly Monday `copier` schedule (#8119).

## What Changes
- Update `docs/SDLC.md` to match the active `github>dan-petty/infra//renovate/base` rules and `.github/renovate.json`.
- Update `openspec/specs/release-concurrency-and-renovate/spec.md` to replace the stale fixed-schedule/8-PR-cap requirement with a requirement matching the active preset and duplicate-PR prevention rules.

## Capabilities
- `release-concurrency-and-renovate` (modified): removes obsolete schedule/cap constraints and records the UTC default schedule, Monday `copier` and noisy-image schedule, security 4-PR cap, and cross-manager/workflow-caller grouping.

## Impact
- Documentation and specification alignment only; no runtime source or workflow files change.
- Fits one pull request.

## Feasibility
Confirmed against `.github/renovate.json`, `dan-petty/infra` `renovate/base.json`, `docs/SDLC.md:347-353`, and `openspec/specs/release-concurrency-and-renovate/spec.md:32-42` on 2026-12-02.

## Existing Tool Considered
Uses `renovate-config-validator`, `uv run devops openspec check`, and `uv run devops ci --check --only docs,lint,format` to validate the config, specs, and docs. Deletes no internal code.
