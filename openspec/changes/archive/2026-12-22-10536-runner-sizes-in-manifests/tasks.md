# Tasks

- [x] Move `cronjob-runner.yaml` into `k8s/devops/runner-sizes/base/` with default `4` CPU / `23Gi`, `PYTEST_XDIST_AUTO_NUM_WORKERS: "4"`, and `argocd.argoproj.io/sync-wave: "-1"`.
- [x] Add kustomize overlays under `k8s/devops/runner-sizes/` for `docs-audit`, `fix-conflict`, and `infra-plan`, and register them in `k8s/devops/kustomization.yaml`.
- [x] Update admission policy comments and k8s docs to reference `k8s/devops/runner-sizes/`.
- [x] Remove `RUNNER_SIZES`, `RunnerSize`, and `runner_size` from `implement_size.py`; add `runner_template` and `template_cpu`.
- [x] Update `cluster_job.py`, `job_launcher.py`, `job_probe.py`, `fix_checks_row.py`, `review_row.py`, `docs_audit.py`, `infra_apply.py`, and `infra_plan.py`.
- [x] Update tests to remove imports of `RUNNER_SIZES`, `RunnerSize`, and `runner_size`, and verify policy alignment against all four overlays.
- [x] Verify `pytest`, `ruff`, `mypy`, `kubeconform`, and `kube-linter`.
