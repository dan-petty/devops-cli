# Proposal: #5275

## Why

Intake evaluates TypeSafe Jev proposals on a separate path (`roadmap.intake.jev`, module cut constants, and `devops_cli_roadmap_intake_jev_fields_total`). It cannot emit ADR 0044 decision records or feed `decision_point.join`, and it keeps module-level cut constants in violation of ADR 0044 rule 4.

## What Changes

- Define `INTAKE_PROPOSAL` (`intake.proposal`) in `src/devops_cli/roadmap/intake/intake_proposal.py` and `intake_proposal_cuts.json` with prior cuts (`0.60`, `0.90`).
- Register `intake.proposal` in `REGISTRY`, `POINT_CUTS`, and `FIT_BAR_POINTS`.
- Emit ADR 0044 `DecisionRecord` log lines and `devops_cli_decision_point_total{point="intake.proposal"}` samples when `intake.proposal` runs in `shadow`, while keeping `off` as triage-only.
- Remove `roadmap.intake.jev` from `RoadmapIntakeConfig` (keeping `extra="ignore"`), remove `DEFAULT_ROADMAP_INTAKE_JEV`, remove `CONST_ROADMAP_JEV_MIN_CONFIDENCE` and `CONST_ROADMAP_JEV_DUPLICATE_THRESHOLD`, and remove `ROADMAP_INTAKE_JEV_FIELDS_TOTAL`.
- Remove `intake.jev` from `k8s/devops/configmap.yaml`, update `docs/roadmap/decision-points.md`, `docs/roadmap/intake.md`, `help.py`, `messages.py`, and regenerate docs.

## Capabilities

None.

## Impact

- `src/devops_cli/roadmap/intake/intake_proposal.py`, `intake_proposal_cuts.json`, `intake_jev.py`, `intake_jev_shadow.py`, `intake_model.py`
- `src/devops_cli/roadmap/decision_registry.py`, `decision_table.py`, `decision_point.py`
- `src/devops_cli/config/constants.py`, `defaults.py`, `settings.py`, `telemetry/instruments.py`
- `k8s/devops/configmap.yaml`, `docs/roadmap/decision-points.md`, `docs/roadmap/intake.md`, generated docs

## Feasibility

Verified all referenced modules, tests, constants, and ConfigMap lines exist on `origin/main`.

## Existing Tool Considered

Uses the project's existing `DecisionPoint`, `ResolverChain`, and `Registry` framework (ADR 0044).
