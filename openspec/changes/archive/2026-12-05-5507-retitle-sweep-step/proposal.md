# Proposal: #5507

## Why
The `retitle` row ran in the model lane of the Service with a 61-minute interval (`src/devops_cli/config/defaults.py`). Its rule checks — title summary over 60 characters, unlisted commit type, and missing required sections in `.github/ISSUE_TEMPLATE/` — need no model call and no pod.

## What Changes
- Move the deterministic rule checks into `src/devops_cli/roadmap/steps/retitle.py` (`devops roadmap step retitle`) and move the `retitle` row into `NO_MODEL_ROWS` in `src/devops_cli/roadmap/run.py`, writing `retitle.fault` and `retitle.checked` (and preserving `retitle.skipped` on person edits per `#4620`).
- Remove the old model-lane `retitle` row, `DEFAULT_ROADMAP_RETITLE_INTERVAL_MINUTES`, `devops roadmap retitle` CLI command (no shim), `AITasksConfig.retitle`, `ai.tasks.retitle` entries in `k8s/devops/configmap*.yaml`, and `RoadmapJob.RETITLE` from `FIRST_PASS` (updating `SUCCESS_RESULTS` to `fault`, `clear`, `skipped`).
- Add `title_summary` and `retitle_fault` to the intake triage call (`src/devops_cli/roadmap/intake/`) so intake rewrites faulty titles for both candidates and open placed items, clears `retitle.fault`, and emits fix count and lag telemetry (`ROADMAP_RETITLE_FAULTS_TOTAL`, `ROADMAP_RETITLE_FIXES_TOTAL`, `ROADMAP_RETITLE_FIX_LAG_SECONDS`, `ROADMAP_RETITLE_ERRORS_TOTAL`).
- Update `docs/roadmap/jobs.md`, `docs/roadmap/intake.md`, `docs/roadmap/job-success.md`, `docs/roadmap/refine.md`, `docs/roadmap/implement.md`, `docs/CLUSTER.md`, `CONTRIBUTING.md`, and regenerate generated docs (`docs/ENV_VARS.md`, `docs/TELEMETRY.md`, `docs/CLI_REFERENCE.md`).

## Capabilities
- `roadmap-retitle`: Deterministic sweep step for title and issue-form rules (`retitle.fault`), plus intake title rewriting from triage calls.

## Impact
- Removes a 61-minute model-lane bottleneck and standalone `ai.tasks.retitle` settings.
- Operators must remove `ai.tasks.retitle` from live ConfigMaps before rolling the updated Service image because `AITasksConfig` forbids unknown keys.

## Feasibility
Confirmed against `src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/intake/intake.py`, `src/devops_cli/roadmap/intake/intake_model.py`, `src/devops_cli/roadmap/stores/store.py`, and `.github/ISSUE_TEMPLATE/`.

## Existing Tool Considered
Considered `issue-ops/validator` (GitHub Action): covers only required issue-form body fields via GitHub comments, lacking the 60-character title summary limit, allowed-type list check, `retitle.fault` marks, and sweep step execution. Building the deterministic sweep step and intake field extension reuses existing intake triage calls at minimal cost.
