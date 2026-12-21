# Tasks

## 1. Admit the brain private rules source in the admission policy

Kind: behavior.

Reads: `k8s/devops/roadmap-service/admissionpolicy.yaml`, `tests/k8s/test_infra_apply_access.py`, `tests/k8s/test_roadmap_service_jobs_policy_component.py`.

Changes: `k8s/devops/roadmap-service/admissionpolicy.yaml`, `tests/k8s/test_roadmap_service_jobs_policy_brain_private_rules.py`.

- [x] 1.1 Add `tests/k8s/test_roadmap_service_jobs_policy_brain_private_rules.py`. Load `roadmap-service-jobs` from `k8s/devops/roadmap-service/admissionpolicy.yaml`, evaluate all its CEL validations with `celpy` on a real runner Job from `k8s/devops/cronjob-runner.yaml` (the helper form of `tests/k8s/test_infra_apply_access.py:43-89`), and assert that a Job with the third source `brain-private-rules` in volume `config` gets no refusal; that a Job with the third source `other-rules` gets one refusal from the volume rule, whose message names `brain-private-rules`; and that a Job with a fourth projected source in volume `config` gets one refusal from the volume rule. Run the test on the base and confirm that the `brain-private-rules` case fails.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_roadmap_service_jobs_policy_brain_private_rules.py`
- [x] 1.2 In `k8s/devops/roadmap-service/admissionpolicy.yaml:385-391`, split the `config` branch into two size-gated branches: one for `size(v.projected.sources) == 2` with the existing ConfigMap checks, and one for `size(v.projected.sources) == 3` with the same first two checks plus `has(v.projected.sources[2].configMap) && v.projected.sources[2].configMap.name == "brain-private-rules"`. Update the comment above the volume rule to name the third source and its reason. Update the message at `:395` to name `brain-private-rules` as the only admitted third source and to state that no other third source and no fourth source is admitted.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_roadmap_service_jobs_policy_brain_private_rules.py`
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_infra_apply_access.py tests/k8s/test_roadmap_service_jobs_policy_size.py tests/k8s/test_k8s_priority_classes.py tests/roadmap/test_roadmap_run_job.py`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 2. Project the brain private rules in the runner Job builder

Kind: behavior.

Reads: `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/roadmap/job_launcher.py`, `k8s/devops/cronjob-runner.yaml`, `k8s/devops/roadmap-service/cronjob-scan-run.yaml`, `tests/k8s/test_k8s_cluster_job.py`, `tests/conftest.py`.

Changes: `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/roadmap/job_launcher.py`, `tests/k8s/test_k8s_cluster_job.py`, `tests/conftest.py`.

- [x] 2.1 Add tests named with `brain_private_rules` to `tests/k8s/test_k8s_cluster_job.py`. Use the real `k8s/devops/cronjob-runner.yaml` and `k8s/devops/roadmap-service/cronjob-scan-run.yaml` with `runner_job` and `build_scan_job`. With `monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", "/config/brain-private-rules.toml")`, assert that a runner Job has the third source `brain-private-rules` in volume `config`, that volume `config` still mounts read-only at `/config` in each container, and that the policy admits the Job; assert that a scan Job keeps the two existing sources. With `monkeypatch.delenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", raising=False)`, assert that a runner Job has exactly `devops-cli-config` and `devops-cli-config-overrides` in volume `config`. Add `monkeypatch.delenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", raising=False)` to the autouse `isolate_devops_cli_config` fixture in `tests/conftest.py:1388`. Run the test on the base and confirm that the set-path runner Job case fails.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job.py -k brain_private_rules`
- [x] 2.2 Implement the builder change. In `src/devops_cli/k8s/cluster_job.py`, add `BRAIN_PRIVATE_RULES_CONFIGMAP = "brain-private-rules"` and a helper that returns when `template` is not `RUNNER_TEMPLATE` or `private_rules_path` is `None`, finds volume `config`, raises `ClusterJobError` when that volume is absent or not projected, and appends `{"configMap": {"name": "brain-private-rules"}}` to `projected.sources` when it is absent. Add `private_rules_path: Path | None = None` to `build_job` and call the helper after `_with_infra_access` at `src/devops_cli/k8s/cluster_job.py:863`. Add `private_rules_path: Path | None = None` to `ClusterJobs.create` in `src/devops_cli/k8s/cluster_job_api.py:488-535` and pass it to `build_job`. In `_options` of `src/devops_cli/roadmap/job_launcher.py:109-121`, pass `"private_rules_path": load_settings().roadmap.brain.private_rules_path`. Import `Path` in the two modules that annotate it.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job.py -k brain_private_rules`
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job.py tests/k8s/test_roadmap_service_jobs_policy_brain_private_rules.py tests/roadmap/test_roadmap_job_probe.py`
  - Verification: `$ uv run ruff check src/devops_cli/k8s/cluster_job.py src/devops_cli/k8s/cluster_job_api.py src/devops_cli/roadmap/job_launcher.py tests/k8s/test_k8s_cluster_job.py tests/k8s/test_roadmap_service_jobs_policy_brain_private_rules.py`
  - Verification: `$ uv run mypy src/devops_cli/k8s/cluster_job.py src/devops_cli/k8s/cluster_job_api.py src/devops_cli/roadmap/job_launcher.py`

## 3. Document the third projected source

Kind: documents.

Reads: `docs/CLUSTER.md`, `k8s/devops/roadmap-service/admissionpolicy.yaml`.

Changes: `docs/CLUSTER.md`.

- [x] 3.1 In the Runner Jobs Template bullet of `docs/CLUSTER.md:81`, state that a runner Job adds ConfigMap `brain-private-rules` as a third projected source of volume `config` when `roadmap.brain.private_rules_path` is set, and that the scan Job keeps the two existing sources. In the Admission policy bullet of `docs/CLUSTER.md:91`, state that the `config` projected volume may hold ConfigMap `brain-private-rules` as its only admitted third source and refuses another third source and a fourth source.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run rumdl-check --files docs/CLUSTER.md`

## Workflow follow-up

- Pending an agent: after the release that holds this change and the homelab ConfigMap `brain-private-rules` reach the cluster, build a runner Job manifest with `roadmap.brain.private_rules_path` set, run `kubectl apply --dry-run=server --as=system:serviceaccount:devops:roadmap-service -n devops -f <job>`, and post in one comment on #10892 that the API server admits the Job with the third projected source `brain-private-rules` and refuses a Job with a third source named `other-rules` with the `roadmap-service-jobs` volume message.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
