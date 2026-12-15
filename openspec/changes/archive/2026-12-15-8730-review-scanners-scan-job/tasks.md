# Tasks

## 1. Behavior and manifests

- [x] 1.1 Write failing-first tests for scan Job executor selection, runner pod refusal, CEL admission policy controls, relative-path scan worktrees, and review step start/wait/needs-fix behavior
  - Verification: `$ uv run pytest -q tests/ai/review/test_review_runner_executor.py tests/roadmap/test_roadmap_run_job.py tests/roadmap/test_roadmap_run_checkout.py tests/roadmap/steps/test_roadmap_step_review.py`
- [x] 1.2 Replace `cronjob-planner-run.yaml` and `networkpolicy-planner-run.yaml` with `cronjob-scan-run.yaml` and `networkpolicy-scan-run.yaml`, update `role.yaml`, `admissionpolicy.yaml`, `networkpolicy.yaml`, and add `workflowtemplate-review-data.yaml` and `cronworkflow-review-data.yaml`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [x] 1.3 Implement `roadmap.review.in_scan_job`, `RunnerPodRefusedToolExecutor`, `build_scan_job`, `ensure_scan_worktree`, `ScanUnit`/`launch_scan`, and `review` step scan Job orchestration
  - Verification: `$ uv run pytest -q tests/ai/review/test_review_runner_executor.py tests/roadmap/test_roadmap_run_job.py tests/roadmap/test_roadmap_run_checkout.py tests/roadmap/steps/test_roadmap_step_review.py tests/security/test_scanner_contract.py`

## 2. Records and documents

- [x] 2.1 Add ADR 0076 superseding ADR 0031, update ADR 0053 Status History, update `SECURITY.md`, `docs/CLUSTER.md`, and `openspec/specs/k8s-planner-run-job/spec.md`, and regenerate docs
  - Verification: `$ uv run pytest -q tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py tests/docs && uv run devops docs check`
