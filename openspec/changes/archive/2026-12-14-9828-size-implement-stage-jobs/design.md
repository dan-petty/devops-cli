## Context

The 7-day working-set peaks to 2026-12-14 are 15,438 MiB across 97 implement pods and 13.52 GiB across 128 stage pods. The owner sizing rule sets memory request to measured peak plus 50 %, rounded up to a whole GiB, with limit equal to request.

## Goals / Non-Goals

- **Goals:** Size the first `RUNNER_SIZES` row and `roadmap-implement` WorkflowTemplate `agent` container to 23Gi (request and limit), size `roadmap-stage` WorkflowTemplate `agent` container to 21Gi (request and limit), update `roadmap-service-jobs` admission policy to 23Gi, and verify cluster node capacity.
- **Non-Goals:** Adding a stage Job branch to `roadmap-service-jobs` (stage runs as an Argo Workflow).

## Decisions

- Use 23Gi for implement (`15,438 MiB * 1.5 = 23,157 MiB` -> `23Gi`, 65.5 % peak ratio) and 21Gi for stage (`13.52 GiB * 1.5 = 20.28 GiB` -> `21Gi`, 64.4 % peak ratio).
- Keep `roadmap-service-jobs` free of stage Job rules; update only the first runner ladder rung from `["4", "16Gi"]` to `["4", "23Gi"]`.
- Verified live cluster headroom on 2026-12-14: all three large nodes hold 28.94–45.23 GiB free request memory with existing pods counted.

## Risks / Trade-offs

- Higher memory requests restrict implement and stage pods to the three large nodes, which each have >= 28.9 GiB free headroom.
