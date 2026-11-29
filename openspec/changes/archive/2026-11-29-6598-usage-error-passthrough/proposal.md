# Proposal: #6598

## Why

The usage-error ranking in `src/devops_cli/telemetry/usage_error_report.py` classifies groups into six classes and does not propose pass-through entries when an unknown command falls under a group in the pass-through registry (`src/devops_cli/core/passthrough.py`). Deferred tool groups without registry entries move to #7622, and API route field naming moves to #7812.

## What Changes

- Add `ProposalClass.PASSTHROUGH_CANDIDATE` (`"passthrough_candidate"`) after `hinted` and before `alias_candidate`.
- Read `REGISTRY` and `NEVER_WRAPPED` from `devops_cli.core.passthrough` at call time in `build_usage_error_report` (with an optional `passthrough_paths` override for tests).
- Match an `unknown_command` group via longest word-prefix match against devops paths (without the leading `devops` prefix), excluding any verb covered by `NEVER_WRAPPED`.
- Keep `unknown_option` groups on `flag_candidate` and reuse the `is_proposal` threshold (`min_count` and `min_days`).

## Capabilities

- `usage-error-ranking`: Adds `passthrough_candidate` classification between `hinted` and `alias_candidate`.

## Impact

- `src/devops_cli/telemetry/usage_error_report.py`
- `openspec/specs/usage-error-ranking/spec.md`
- `tests/telemetry/test_usage_error_report.py`

## Feasibility

Verified against `src/devops_cli/core/passthrough.py` (`REGISTRY` and `NEVER_WRAPPED`), `src/devops_cli/telemetry/usage_error_report.py` (`ProposalClass`, `_classify_group`, `build_usage_error_report`), and `openspec/specs/usage-error-ranking/spec.md`.

## Existing Tool Considered

No open tool reads the devops-cli usage-error ledger, enforces the 5-errors-on-3-days threshold, and filters against `NEVER_WRAPPED` in the pass-through registry. Extending `src/devops_cli/telemetry/usage_error_report.py` reuses existing aggregation, hints, and registry data. Cost: ~40k tokens and ~3 hours of work.
