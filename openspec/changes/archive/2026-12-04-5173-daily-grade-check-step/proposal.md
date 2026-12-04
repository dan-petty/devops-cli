# Proposal: #5173

## Why
Job grades defined in `src/devops_cli/roadmap/job_grade.py` currently only appear when a person runs `devops roadmap eval grades` or reads the Grafana dashboard. Nothing opens, updates, or closes roadmap issues automatically when a workflow loses its held grade, reaches `100`% first pass, or degrades in tokens/seconds per success by 25% or more, and `docs/roadmap/job-success.md` still documents the old 80% hold rule instead of the held-grade rule.

## What Changes
- Add `src/devops_cli/roadmap/steps/grade_check.py` implementing:
  - `compute_held_grades` / `held_grade` hysteresis over 14 daily 7-day snapshots (`>= 30` attempts for 3 consecutive daily checks to enter floor `F`, exit when Wilson 95% upper bound drops below `F`, highest floor wins);
  - `dry_run_grade_check` and `run_grade_check` reading Loki (`RESULT_LINES`) and GitHub issues keyed by hidden `<!-- devops-job-grade: ... -->` markers, filing via `intake_candidate(..., filed_by=Filer.AGENT)` without priority/milestone, editing bodies when grade or top failure classes change, and closing after 7 consecutive `>= 80` daily checks (or 7 days after a merged measure-check PR for `100`);
  - logging a `job=grade_check` result line (`RoadmapJob.GRADE_CHECK` in `src/devops_cli/roadmap/job_result.py`).
- Add `RoadmapGradeCheckConfig` (`roadmap.grade_check.mode`, type `RowMode`, default `"plan"`) in `src/devops_cli/config/{defaults,settings}.py`.
- Add CLI command `devops roadmap step grade-check` (`src/devops_cli/commands/roadmap_step_grade_check.py`, wired in `src/devops_cli/commands/roadmap_step.py`).
- Add daily Argo CronWorkflow `k8s/devops/cronworkflow-grade-check.yaml`, `workflowtemplate-grade-check.yaml`, and `networkpolicy-grade-check.yaml`, registered in `k8s/devops/kustomization.yaml` and `PRODUCT_POST_HELM_BY_STACK`.
- Update `docs/roadmap/job-success.md` to state the held-grade rule instead of the 80% rule, plus `docs/CLUSTER.md`, `k8s/README.md`, and generated docs (`devops docs generate`), and add tests under `tests/roadmap/steps/test_roadmap_step_grade_check.py`, `tests/commands/test_roadmap_step_grade_check.py`, `tests/docs/test_docs.py`, and `tests/roadmap/test_job_result.py`.

## Capabilities
- `roadmap-grade-check`: Automated daily held-grade evaluation and per-workflow issue lifecycle step (`devops roadmap step grade-check`).

## Impact
- New modules: `src/devops_cli/roadmap/steps/grade_check.py`, `src/devops_cli/commands/roadmap_step_grade_check.py`.
- Updated modules: `roadmap_step.py`, `job_result.py`, `settings.py`, `defaults.py`, `help.py`, `stack_lifecycle.py`.
- Manifests and docs: `k8s/devops/{cronworkflow,workflowtemplate,networkpolicy}-grade-check.yaml`, `k8s/devops/kustomization.yaml`, `k8s/README.md`, `docs/CLUSTER.md`, `docs/roadmap/job-success.md`, generated reference docs.

## Feasibility
- Verified `#5165`, `#5168`, and `#5153` are closed (`job_grade.py`, `job_grade_report.py`, `job_result.py`, `finding_issues.py`, and `roadmap_step.py` are all present).
- Checked `tests/roadmap/test_job_result.py` which asserts every `RoadmapJob` member maps in `SUCCESS_RESULTS`.

## Existing Tool Considered
- Alternatives check in `#5173` confirmed `none`: Alertmanager routes alerts without filing/editing/closing deduplicated `intake_candidate` roadmap issues or evaluating 3-day entry / Wilson upper-bound hysteresis over 14 daily Loki snapshots. Reuses `job_grade`, `job_grade_report`, `logql`, `finding_issues` patterns, and `intake_candidate`.
