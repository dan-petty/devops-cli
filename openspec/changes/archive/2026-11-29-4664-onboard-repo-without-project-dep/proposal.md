# Proposal: #4664

## Why
Every Service job runs against all managed repositories in `service.repos`, yet repositories lacking `openspec/config.yaml`, workflow labels, or baseline files stall in `stage` (#4629) or fail jobs until a person manually runs `devops repos onboard`. Adding the `onboard` status-lane row detects missing dependencies across `service.repos`, creates missing workflow labels and a draft template pull request, maintains a single onboarding issue with person steps, and surfaces that onboarding issue in `devops roadmap explain` (#4664).

## What Changes
- Add `wait_for_checks: bool = True` to `OnboardOptions` so automated Service runs do not poll template pull request check runs or commit statuses.
- Add `src/devops_cli/github/onboard/service_onboard.py` to run the read-only onboarding check pass, execute the write pass for Labels (row 8) and Template pull request (row 9) only, and open or update one marker-identified onboarding issue with secret redaction and person steps.
- Add the `onboard` `JobRow` to `STATUS_LANE_ROWS` in `src/devops_cli/roadmap/run.py` with cadence `DEFAULT_ROADMAP_ONBOARD_INTERVAL_MINUTES` (`241`).
- Extend `explain_item` and `render_explanation` in `src/devops_cli/roadmap/explain.py` to name the open onboarding issue when `stage` holds an item for a missing OpenSpec dependency.
- Update `docs/CLUSTER.md`, `docs/TELEMETRY.md`, and regenerated CLI docs as needed.

## Capabilities

### Modified Capabilities
- `repos-onboard`: automated `onboard` Service row checking missing dependencies across `service.repos`, writing only Labels and draft Template PR without waiting on checks or altering settings/rulesets/merges, and maintaining a single marker-identified onboarding issue.
- `roadmap-explain`: naming the open onboarding issue when `stage` holds an item for missing `openspec/config.yaml`.

## Impact
- `src/devops_cli/config/constants.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/messages.py`
- `src/devops_cli/github/onboard/model.py`, `src/devops_cli/github/onboard/template_pr.py`, `src/devops_cli/github/onboard/service_onboard.py`
- `src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/explain.py`
- Existing `STATUS_LANE_ROWS` / `DEFAULT_DUE_TABLE` / interval / limit-class / row-seconds tests and new tests in `tests/github/onboard/test_service_onboard.py` and `tests/roadmap/test_roadmap_explain.py`

## Feasibility
Confirmed against `src/devops_cli/github/onboard/run.py` (`onboard_repository`), `src/devops_cli/github/onboard/template_pr.py` (`template_row` lines 312-371), `src/devops_cli/roadmap/run.py` (`STATUS_LANE_ROWS` line 1214), and `src/devops_cli/roadmap/explain.py` (`explain_item`). Fits in one pull request.

## Existing Tool Considered
Copier (`copier-org/copier`, MIT, maintained) is already invoked by `onboard_repository` via the `copier` CLI (`src/devops_cli/github/onboard/baseline.py`) and is reused directly; no new template renderer is built. GitHub REST calls reuse `GitHubSession` and `RouteWriter`. Nothing is deleted because no prior Service onboarding row exists. Building the Service glue (~150 lines, 7 tests) stays small (~200k tokens, ~2 hours) and reuses the single onboarding code path.
