# Proposal: #5508

## Why
Stage checks the premise of an item late in the pipeline, after research and refine have spent tokens on it. Evaluating obvious premise defects right after intake in the triage unit avoids wasting refine tokens while keeping items out of unrepairable closes.

## What Changes
- Add `src/devops_cli/roadmap/steps/premise.py` (`is_premise_due`, `resolve_premise_rule`, `PREMISE_VERDICT`, `evaluate_premise_decision`, `run_premise`) judging open `status/new` items with a `priority/*` label and no `premise.verdict` for the current outside hash (`body_hashes`), capped at 5 items per pass via `RoadmapStore` without git clones.
- Add `PremiseRecordKey` (`premise.verdict`, `premise.rule`, `premise.at`, `premise.body_hash`, `premise.repaired`, `premise.cause`) in `src/devops_cli/roadmap/stores/store.py`, integrate `has_person_cause` in `src/devops_cli/roadmap/phase.py`, and integrate `Job.PREMISE` in `src/devops_cli/roadmap/due.py`.
- Register decision point `premise.verdict` with start cuts in `src/devops_cli/roadmap/steps/premise_cuts.json`, `decision_table.py`, and `decision_registry.py` (fit-bar gated until 30 shadow cases), returning proven rules first while recording Jev answers in shadow.
- Add `guard_recorded_premise` at stage start (`src/devops_cli/roadmap/stage/stage_job_phases.py`) so items holding `premise.verdict` do not trigger a new premise model judgement.
- Run `run_premise` after placement in `_run_intake_adapter` (`src/devops_cli/roadmap/run.py`) and add CLI subcommand `devops roadmap step premise` (`src/devops_cli/commands/roadmap_step_premise.py`, defaulting `roadmap.premise.mode` to `plan`).
- Add `tests/roadmap/steps/test_roadmap_step_premise.py` and regenerate documentation via `uv run devops docs generate`.

## Capabilities
- Added: `roadmap-triage-premise` (`Due rule`, `Cap of five items`, `Rule before Jev`, `Marks in the record block`, `One repair before the cause`, `Stage probe is a guard`, `Plan mode`).

## Impact
- `src/devops_cli/roadmap/steps/premise.py`, `src/devops_cli/roadmap/steps/premise_cuts.json`, `src/devops_cli/commands/roadmap_step_premise.py`, `src/devops_cli/commands/roadmap_step.py`, `src/devops_cli/roadmap/due.py`, `src/devops_cli/roadmap/phase.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, `src/devops_cli/roadmap/decision_table.py`, `src/devops_cli/roadmap/decision_registry.py`, `src/devops_cli/config/`.

## Feasibility
Confirmed in `w-5508`: `#5504` is closed and merged (`due.py` provides `DueSubject` and `due_jobs`), `RoadmapStore` exposes `repository_file`, `repository_files`, `issue`, `blocked_by`, and `set_marks` without cloning, and `DEFAULT_DUE_TABLE` stays at 18 rows by running `run_premise` inside `_run_intake_adapter` alongside `devops roadmap step premise`.

## Existing Tool Considered
Alternatives check of 2026-12-05 recorded `none` (`Tool: none found`). Built cleanly on `DecisionPoint` / `ResolverChain`, `body_hashes`, `RoadmapStore`, and Jev (`devops ai ask-jev`). Estimated maintenance cost is ~250 lines of domain rules and tests plus ~1 Jev shadow call per new item.
