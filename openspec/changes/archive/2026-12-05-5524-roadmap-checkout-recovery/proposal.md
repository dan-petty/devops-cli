# Proposal: #5524

## Why
A Service job claims an item with record marks (`owner/service` and `<job>.job`). When its unit ends without a check-in, the claim stays and other jobs skip the item until a manual cleanup runs.

## What Changes
- Add shared check-out and check-in record keys (`<job>.job`, `<job>.job_at`, `<job>.job_deadline`, `<job>.job_result`) across `refine`, `intake`, `alternatives`, `stage`, and `implement`.
- Add `src/devops_cli/roadmap/checkout.py` with `check_out`, `check_in`, and `recover_checkouts` to classify stale or ended units (`gone`, `failed`, `deadline`, `evicted`, `oom`, `succeeded`) and clear their check-outs while keeping running jobs, retried evicted pods, `owner/human`, and `owner/agent` claims intact.
- Connect `refine`, `intake`, and `alternatives` so each writes its check-out before the first work write and checks in at its end write; `refine_judge` runs under the `refine` check-out.
- Move stale `stage.job` recovery out of `run_stage_round` into the Service poll `recover` row and `devops roadmap step recover`.

## Capabilities
- `roadmap-checkout-recovery`: Unified item check-out, check-in, and poll recovery across roadmap jobs.

## Impact
- Roadmap jobs write and clear `<job>.job*` marks safely using optimistic unit ownership checks.
- The `stage` row no longer frees stale check-outs inline; the `recover` poll row frees stale `stage.job`, reported `failed`/`gone` `implement.job`, and model-job check-outs across every repository item and candidate.

## Feasibility
Confirmed against `src/devops_cli/roadmap/stage/stage_submit.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/k8s/cluster_job_api.py`, and `docs/CLUSTER.md`.

## Existing Tool Considered
Kubernetes Lease (`github.com/kubernetes/kubernetes`), rejected by ADR 0047 because each renewal is an API write and a Lease carries no job record mark, unit failure class, or next-job handoff.
