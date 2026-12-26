# Proposal: #10265

## Why
The pod of `roadmap-refine` runs one container that holds the model key and the GitHub App key. The text of an issue goes to the model of that container, so the container that reads untrusted text can also write to GitHub. ADR 0061 keeps the two keys apart, and alternatives, resolve, stage and implement do so.

#11042 gave the pod five containers, but the command of each phase held a placeholder, so no item became Ready, and #11220 reverted it. The reason was the engine: `refine_one_item` was one function that mixed model calls with reads and writes of GitHub, so no phase could call a part of it.

## What Changes
- `refine_one_item` becomes five stage functions, and each stage takes the result of the stage before it as a value that goes through JSON. A round of `devops roadmap refine` calls the five in one process, as before.
- `devops roadmap refine --job-item <n> --confirm --phase <phase> --work <folder>` runs one phase of the unit: `prepare`, `agent`, `read`, `judge` or `publish`. Each phase calls its stage of the engine.
- WorkflowTemplate `roadmap-refine` runs the five phases in five containers. `agent` and `judge` hold only the model key. `prepare`, `read` and `publish` hold the App key and call no model.
- The phases with the App key write through `UnitWrites`: only declared kinds, each with a cap, and only on the item of the unit and on the issues that the unit filed for its deferred parts.
- The admission policy `roadmap-service-jobs` applies its rules for the container `agent` of a `roadmap-*` WorkflowTemplate to the container `judge` too.
- The selector of the job result lines reads the container `judge`, which writes the `refine_judge` line.

## Capabilities

### New Capabilities
- `roadmap-refine-phases`: the phases of the refine unit, what each may hold and read, and the writes of the unit.

### Modified Capabilities
- `roadmap-refine-pods`: the containers, the keys, the requests and the retry of the pod.
- `roadmap-alternatives/agent`: the admission rule covers the container `judge`.

## Impact
- `src/devops_cli/roadmap/refine/` (`refine.py`, `refine_judge.py`, and the new `refine_phases.py` and `unit_writes.py`), `src/devops_cli/roadmap/intake/intake_replay.py` (new), `src/devops_cli/roadmap/phases/`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/commands/roadmap_jobs.py`.
- `k8s/devops/workflowtemplate-roadmap-refine.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, and the selector in the dashboard and in the Loki rules.
- The `agent` container has no Qdrant token, so an investigation in the pod gets no stored page of the research index.

## Feasibility
**Premise verdict:** holds.

On `main`, `k8s/devops/workflowtemplate-roadmap-refine.yaml` has one container with `DEVOPS_CLI_AI_API_KEY` and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`. The phase framework of ADR 0061 exists (`src/devops_cli/roadmap/phases/`), and this change uses its run folder, its limits for the read of an output and its credential guard.

## Existing Tool Considered
Argo Workflows gives the order, the retry and the volumes of the containers, and pydantic gives the files their types. No open tool splits the decisions of the refine engine.
