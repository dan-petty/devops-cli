# Proposal: #8536

## Why
ADR 0018, ADR 0030 and ADR 0036 state how a roadmap step runs an agent with a shell. Their bodies contradict the code. #4098 closed the run tool of ADR 0018 as not planned. #3700 and #6814 gave each phase its own container. #8280 removed `--phase all` from stage. #8249 and #8356 changed the checks of the stage agent and of stage `publish`. ADR 0030 and ADR 0036 stay `proposed`, so no record in force states the phase design that the code keeps.

## What Changes
- Add ADR 0058, `agent-containers-hold-no-github-credential`. It supersedes ADR 0018, ADR 0030 and ADR 0036 and states again each rule and each rejected option that the code keeps.
- Set `status: superseded`, `superseded-by`, `body-hash` and a Status History line on the three records. Their bodies do not change.
- Add one row to the control table of `SECURITY.md` for the accepted risk of the `agent` container, with `Reviewed` set to 2026-12-18.
- Move each citation of the three records in `src/`, `tests/`, `docs/`, `k8s/` and `openspec/specs/` to ADR 0058.
- Delete `src/devops_cli/roadmap/run_output.py`, its test, its entry in `tests/module_durations.json` and the spec `roadmap-run-output`. Delete the test that reads the text of ADR 0030.
- Write the count and the tokens of the records in force in the comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`.

## Capabilities
- Removed capability: `roadmap-run-output`
- Modified capabilities: `roadmap-alternatives/verdicts`, `roadmap-alternatives/inventory`, `github-app-identity`, `k8s-planner-run-job`

## Impact
No phase, Job or manifest changes its runtime behavior. The edits of `k8s/` change only comments. The alternatives check reads ADR 0058 in place of ADR 0018, so the hash of the decisions changes and each checked item becomes due again. The tools that ADR 0018 rejects stay rejected.

## Feasibility
Confirmed against `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/roadmap/phases/`, `src/devops_cli/roadmap/stage/`, `k8s/devops/roadmap-service/admissionpolicy.yaml` and `git grep` for `run_output`, which finds no importer.

## Existing Tool Considered
The alternatives check of #8536 gives `not-applicable`: class refactor, no model call. The change writes one record in MADR 4 with the rules of `docs/adr/README.md`, and uses the `retire_capabilities` key of OpenSpec for the deleted spec. No new tool.
