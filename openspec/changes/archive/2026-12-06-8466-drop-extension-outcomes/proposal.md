# Proposal: #8466

## Why

`openspec/specs/roadmap-outcome-monitoring/spec.md` still references extension outcomes in its `Purpose` and "outcomes of extended runs" in `Requirement: Roadmap outcome panels`. PR `#8071` (`#8040`) removed implement extensions, the `implement.extension` decision point, and both extension dashboard panels, leaving only six outcome/decision panels in `k8s/devops/dashboards/roadmap-service-telemetry.json`.

## What Changes

- Update `Purpose` in `openspec/specs/roadmap-outcome-monitoring/spec.md` to drop "extension outcomes".
- Modify `Requirement: Roadmap outcome panels` in `roadmap-outcome-monitoring` to name only the six existing panels (`Outcomes: plan PRs per day by repository`, `Outcomes: tokens per plan PR`, `Outcomes: tokens per ready implement PR`, `Decisions: decisions per hour by point, resolver and band`, `Decisions: fallback share by point`, and `Decisions: rule and model agreement (7 d)`).
- Keep `CountLimit("extensions", 0)` (`#7077`) and the `devops ci` scenario line (`#8042`, already updated on `origin/main`) out of scope.

## Capabilities

- `roadmap-outcome-monitoring`

## Impact

- Re-aligns `roadmap-outcome-monitoring` specification with `k8s/devops/dashboards/roadmap-service-telemetry.json`. No code or dashboard changes.

## Feasibility

- Verified directly in `k8s/devops/dashboards/roadmap-service-telemetry.json` (lines 2926-3546 showing exact 6 panels) and zero `implement.extension` / `implement_extension` occurrences in `src/`.

## Existing Tool Considered

Uses the repository's `openspec` and `devops grafana dashboards lint` CLI tools directly; no external tool needed.
