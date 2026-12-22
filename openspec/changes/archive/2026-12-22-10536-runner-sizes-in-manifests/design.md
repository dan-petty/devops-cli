# Design: Runner Job sizes in manifests

## Kustomize layout

Kustomize `LoadRestrictionsRootOnly` forbids a child overlay from referencing a file in a parent directory (`../../cronjob-runner.yaml`).
To share one base CronJob manifest without duplication, the base lives in `k8s/devops/runner-sizes/base/` with its own `kustomization.yaml`, and the three overlays (`docs-audit`, `fix-conflict`, `infra-plan`) reference `../base` with `nameSuffix` and a strategic merge patch for the `agent` init container.

This builds cleanly both as part of `kubectl kustomize k8s/devops` and when building an overlay directory directly.

## Code changes

- `src/devops_cli/k8s/cluster_job.py` adds `RUNNER_DOCS_AUDIT_TEMPLATE`, `RUNNER_FIX_CONFLICT_TEMPLATE`, `RUNNER_INFRA_PLAN_TEMPLATE`, and `RUNNER_TEMPLATES`. Runner-specific helpers check `template in RUNNER_TEMPLATES`.
- `src/devops_cli/roadmap/implement/implement_size.py` removes `RunnerSize`, `RUNNER_SIZES`, and `runner_size`, and exposes `WORKERS_VARIABLE`, `runner_template(row)`, and `template_cpu(cronjob, template)`.
- `src/devops_cli/roadmap/job_launcher.py` drops `RunnerUnit.size`, adds `RunnerUnit.template`, omits the `resources` override in `build_job`, and sets `PYTEST_XDIST_AUTO_NUM_WORKERS` from `template_cpu(cronjob, unit.template)`.
- `src/devops_cli/roadmap/job_probe.py` and `src/devops_cli/roadmap/fix_checks_row.py` cache CronJobs by template name.
