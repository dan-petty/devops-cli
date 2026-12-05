# Design

## Decisions

- Register `intake.proposal` in `decision_registry.REGISTRY`, `decision_table.POINT_CUTS`, and `FIT_BAR_POINTS` with prior cuts `0.60` and `0.90` in `intake_proposal_cuts.json` and `cases: 0`.
- Keep `extra="ignore"` on `RoadmapIntakeConfig` without adding `roadmap.intake.jev` to `CONST_REMOVED_CONFIG_KEYS`, so Argo CD ConfigMap and image rollouts work in any order.
- Keep `JevField.PRIORITY` defined for `jev_shadow_report.py` while updating intake priority text to say the triage model proposes priority and Jev does not.
- Emit ADR 0044 `DecisionRecord` and `devops_cli_decision_point_total` through `ResolverChain.record_model_observation` / `record_fallback` so `ShadowIntakeModel` makes at most one Jev request per candidate.

## Rejected alternatives

- Set `extra="forbid"` on `RoadmapIntakeConfig`: risks crash-loops when Pod image and ConfigMap roll out in opposite order.
- Add `intake.proposal: shadow` to `k8s/devops/configmap.yaml` now: older pods refuse unknown keys in `roadmap.decisions`; enabled via follow-up item after release.
- Replace `build_intake_model` with two separate Jev calls: doubles Jev spend per candidate.
