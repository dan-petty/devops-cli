# Design

## Decisions
- Use the hidden marker `<!-- devops-job-grade: v1 job=<job> repo=<repo> key=<sha256> grade=<g> classes=<sha256> -->` on issues created via `intake_candidate(..., filed_by=Filer.AGENT, confirm=True)` so each workflow and repository has at most one open tracking issue regardless of title changes across grade drops.
- Read the 14 daily 7-day windows plus 28-day baseline efficiency metrics from Loki using `RESULT_LINES` and `query_loki_metrics(..., at=...)` (matching `job_grade_report.py`), avoiding new storage dependencies while supporting full offline testing via `WebFake` and pure table inputs for `evaluate_held_grade`.
- Add `RoadmapJob.GRADE_CHECK = "grade_check"` with `GradeCheckResult` (`checked`, `failed`) in `src/devops_cli/roadmap/job_result.py` so every step execution records a structured result line.
- Schedule `devops roadmap step grade-check --all` daily via Argo `CronWorkflow` `grade-check` + `WorkflowTemplate` `grade-check` (and egress `NetworkPolicy` to `logging:3100`) registered in `k8s/devops/kustomization.yaml` and `PRODUCT_POST_HELM_BY_STACK["devops"]`.

## Rejected alternatives
- Reusing `finding_issues.plan_finding_issues` directly without workflow-specific marker/close logic was rejected because `finding_issues` uses `misses=2` closure instead of `grade-check`'s 7-day held-grade / post-merge `100` closure rules and `#5173`'s `devops-job-grade` marker fields (`grade`, `classes`).
- Triggering on single-day ratio drops without hysteresis was rejected to prevent issue churn around threshold boundaries such as 0.80.
