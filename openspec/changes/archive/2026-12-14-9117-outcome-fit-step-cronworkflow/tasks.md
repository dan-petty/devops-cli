## 1. Replace one-window gate and add outcome-fit step

- [x] 1.1 Extract `fetch_daily_snapshots` in `grade_check.py` and replace `is_job_held` with `held_grade_for_job` (`evaluate_held_grade`) in `outcome_fit.py`.
- [x] 1.2 Add `src/devops_cli/roadmap/steps/outcome_fit.py` and `src/devops_cli/commands/roadmap_step_outcome_fit.py`, and register `devops roadmap step outcome-fit`.
- [x] 1.3 Add `cronworkflow-outcome-fit.yaml`, `workflowtemplate-outcome-fit.yaml`, and `networkpolicy-outcome-fit.yaml` in `k8s/devops/` and list them in `kustomization.yaml`.
- [x] 1.4 Update `docs/CLUSTER.md`, `docs/ROADMAP_WORKFLOW.md`, generated CLI docs, and unit/manifest tests.
