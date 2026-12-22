# Proposal: Move runner Job sizes into CronJob manifests

## Problem

Issue #10536 reports that runner Job sizes exist in two places:

- `RUNNER_SIZES` in `src/devops_cli/roadmap/implement/implement_size.py`
- The CEL list in `k8s/devops/roadmap-service/admissionpolicy.yaml`

The CronJob template held `2` CPU and `12Gi`/`16Gi`, which did not match any row of the ladder.
Operators who inspect or patch the manifests could not see or control the actual sizes.

## Change

- Move `k8s/devops/cronjob-runner.yaml` to `k8s/devops/runner-sizes/base/cronjob-runner.yaml` with `argocd.argoproj.io/sync-wave: "-1"`, default `agent` resources `4` CPU and `23Gi`, and `PYTEST_XDIST_AUTO_NUM_WORKERS: "4"`.
- Add kustomize overlays under `k8s/devops/runner-sizes/` for `docs-audit` (`3` CPU, `6Gi`), `fix-conflict` (`1` CPU, `512Mi`, shared by `review`), and `infra-plan` (`1` CPU, `1Gi`).
- Register all four directories in `k8s/devops/kustomization.yaml`.
- Remove `RUNNER_SIZES`, `RunnerSize`, and `runner_size` from `src/devops_cli/roadmap/implement/implement_size.py`.
- Select the CronJob template by `ServiceRow` with `runner_template(row)` and read `PYTEST_XDIST_AUTO_NUM_WORKERS` from the chosen template with `template_cpu(cronjob, template)`.
- Update `job_launcher.py`, `job_probe.py`, `fix_checks_row.py`, `review_row.py`, `docs_audit.py`, `infra_apply.py`, `infra_plan.py`, `cluster_job.py`, and affected tests.
- Keep `roadmap-service-jobs` admission policy CEL list aligned with the four rendered templates via `tests/k8s/test_roadmap_service_jobs_policy_size.py`.

## Post-release check

After Argo CD syncs the release, verify sync-wave `-1` and `agent` CPU/memory on the four deployed CronJobs and on `validatingadmissionpolicy/roadmap-service-jobs`.
