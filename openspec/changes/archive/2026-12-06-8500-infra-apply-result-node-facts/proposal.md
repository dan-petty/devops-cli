# Proposal: #8500

## Why
`devops infra apply` recorded audit events and Prometheus counters without emitting a structured `roadmap job result:` line, leaving infra applies out of job grade accounting. `devops infra status` omitted CPU capacity, allocatable CPU, containerd version, GPU product/VRAM/architecture labels, and runtime handlers.

## What Changes
- Add `RoadmapJob.INFRA_APPLY` and `InfraApplyResult` (`applied`, `failed`) to `src/devops_cli/roadmap/job_result.py` and register `JOB_RESULTS`, `SUCCESS_RESULTS`, and `FIRST_PASS` entries.
- Emit one `log_job_result` line from `record_apply` inside `apply_saved_plan` with `repo`, `item` (from `ApplyRequest.item`, populated by `run_infra_apply` `--pull`), `playbook`, `hosts`, `changed`, `retries`, and `#5168` attempt counts, never host names or addresses.
- Add the 7 node columns (`CPU capacity`, `CPU allocatable`, `Containerd`, `GPU product`, `VRAM GiB`, `GPU architecture`, `Runtime handlers`) to `NodeState`, `node_state`, `status_table`, `InfraMessages.status_columns`, and `InfraCommandHelp.status`.

## Capabilities
- `infra-apply`: Emit structured `infra_apply` job result lines (`applied` / `failed`) on every apply.
- `infra-status`: Display CPU, containerd, GPU label facts, and runtime handlers in `devops infra status`.

## Impact
`src/devops_cli/roadmap/job_result.py`, `src/devops_cli/infra/apply.py`, `src/devops_cli/roadmap/steps/infra_apply.py`, `src/devops_cli/infra/status.py`, `src/devops_cli/models/infra.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/{messages,help}.py`, generated docs, and tests.

## Feasibility
Confirmed against `src/devops_cli/infra/{apply,status}.py` and `src/devops_cli/roadmap/job_result.py`.

## Existing Tool Considered
Alternatives check recorded verdict `none`; `log_job_result` already writes the result line format and `devops infra status` already reads the Kubernetes node object.
