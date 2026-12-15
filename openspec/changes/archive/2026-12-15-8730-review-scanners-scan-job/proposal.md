# Proposal: #8730

## Why

The owner decided on 2026-12-04 to move cluster review scanners out of runner Job pods into a dedicated, credential-free Kubernetes scan Job with a read-only checkout and deny-all egress, superseding ADR 0031. Until this change, ADR 0031 remained in force, `review_tool_executor` returned `DirectToolExecutor` in runner pods, and no scan Job or daily scanner-data workflow existed.

## What Changes

- Add [ADR 0076](docs/adr/0076-review-scanners-run-in-a-scan-job.md) superseding ADR 0031, set ADR 0031 `status: superseded` (`superseded-by: ["0076"]`), and add one dated Status History line to ADR 0053.
- Replace `cronjob-planner-run.yaml` and `networkpolicy-planner-run.yaml` with `cronjob-scan-run.yaml` and `networkpolicy-scan-run.yaml` (`devops-cli-scan-run`), update `role.yaml`, `admissionpolicy.yaml`, `k8s/devops/networkpolicy.yaml`, and `configmap-sandbox.yaml`.
- Add daily Argo `WorkflowTemplate` and `CronWorkflow` `review-data` using the runner image, namespace egress, and no Secret to populate `osv-scanner`, Trivy, and Semgrep caches under `roadmap-service-home` (measured ~2.1 GiB data vs 4.3 GiB free on `roadmap-service-home`).
- Update `review_tool_executor` to return `DirectToolExecutor` only when `roadmap.review.in_scan_job` (`DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB`) is true; runner pods start no scanners and report them as not run; `admissionpolicy.yaml` refuses that variable on every non-scan pod.
- Add `build_scan_job`, `ensure_scan_worktree` (using `--relative-paths`), `ScanUnit`/`launch_scan`, and scan Job orchestration/log parsing in `src/devops_cli/roadmap/steps/review.py`.
- Update `SECURITY.md`, `docs/CLUSTER.md`, and `openspec/specs/k8s-planner-run-job/spec.md` to cite ADR 0076 and remove stale `#5243` and `devops-cli-planner-run` references.

## Capabilities

- **Modified**: `k8s-planner-run-job` — converts the suspended planner run Job template and admission controls into the review scan Job (`devops-cli-scan-run`, ADR 0076) with `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB` exclusivity and offline scanner data mounts.
- **Modified**: `k8s-network-policies` — updates the deny-all NetworkPolicy and perimeter exclusions from `devops-cli-planner-run` to `devops-cli-scan-run`.

## Impact

- Static review scanners run with zero credentials, zero network egress, and read-only checkout/data mounts outside runner pods.
- Runner pods never execute review scanners directly.

## Feasibility

Verified against `k8s/devops/`, `src/devops_cli/security/tool_executor.py`, `src/devops_cli/roadmap/steps/review.py`, `src/devops_cli/k8s/cluster_job.py`, and live `roadmap-service-home` PVC usage (`4.3 GiB` free of `9.8 GiB` vs ~`2.1 GiB` for Trivy DB/policy + osv-scanner + Semgrep ruleset).

## Existing Tool Considered

Uses the Kubernetes Job API and Argo Workflows `CronWorkflow` already in use in `k8s/devops` (in-use verdict from alternatives check of 2026-12-13). Adds no new scheduler or scanner.
