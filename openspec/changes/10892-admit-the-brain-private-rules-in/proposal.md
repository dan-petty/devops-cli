# Proposal: admit the brain private rules in Service Job pods

## Why

The brain gate reads the private rule file at `roadmap.brain.private_rules_path` (#10892). The roadmap Service starts runner Job pods whose projected volume `config` holds two ConfigMap sources, and ValidatingAdmissionPolicy `roadmap-service-jobs` refuses a third source. Those Jobs cannot mount ConfigMap `brain-private-rules`, so they run no brain gate with the private rules. The policy and the Job builder already exist; this change admits that one ConfigMap and projects it when the setting is set.

## What Changes

- Extend the `config` projected-volume rule of `roadmap-service-jobs` in `k8s/devops/roadmap-service/admissionpolicy.yaml` to admit a third ConfigMap source named `brain-private-rules`, while it still refuses a third source with another name and a fourth source. Update the rule comment and message.
- Add a third projected ConfigMap source `brain-private-rules` to volume `config` in the Service runner Job that `build_job` builds when `roadmap.brain.private_rules_path` is set. Keep the two existing sources when the setting is unset, and keep the scan Job at two sources.
- Pass the setting from the Service launcher (`src/devops_cli/roadmap/job_launcher.py`) through `ClusterJobs.create` (`src/devops_cli/k8s/cluster_job_api.py`) to `build_job` (`src/devops_cli/k8s/cluster_job.py`).
- Add offline CEL policy tests in `tests/k8s/test_roadmap_service_jobs_policy_brain_private_rules.py` and builder tests in `tests/k8s/test_k8s_cluster_job.py`.
- Update the Runner Jobs Template and Admission policy bullets of `docs/CLUSTER.md` to state the third source and its condition.

The change changes the admission policy, a manifest and the Service Job builder, so it carries a spec delta for `roadmap-implement-runner`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-runner`: add requirements for the admitted third `config` source, the refused other third and fourth sources, the runner Job builder that projects `brain-private-rules` when the setting is set, and the builder that keeps two sources when the setting is unset or for a scan Job.

## Impact

- Manifest: `k8s/devops/roadmap-service/admissionpolicy.yaml`.
- Code: `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/roadmap/job_launcher.py`.
- Tests: `tests/k8s/test_roadmap_service_jobs_policy_brain_private_rules.py` (new), `tests/k8s/test_k8s_cluster_job.py`, `tests/conftest.py`.
- Document: `docs/CLUSTER.md`.
- No new dependency, no setting, no command or option change, and no generated document.
- Live cluster: Argo CD syncs the changed policy with Application `devops`; the Service image must carry the builder change before a runner Job has the third source.

Fits one pull request.

## Feasibility

**Premise verdict:** holds

Confirmed against this checkout at cel-python 0.5.0, kubectl client v1.37.4 and Kustomize v5.8.1.

- `k8s/devops/roadmap-service/admissionpolicy.yaml:385-391` admits volume `config` only when `size(v.projected.sources) == 2` with ConfigMaps `devops-cli-config` (or `devops-cli-config-sandbox` for a scan Job) and `devops-cli-config-overrides`. The message at `:395` names no third source.
- A probe of the plan run loads `roadmap-service-jobs` and evaluates every validation with `celpy` on the runner Job that `runner_job` builds from `k8s/devops/cronjob-runner.yaml`. It prints `3 sources failures: 1` and `other failures: 1`, with the volume rule message. The base admits no third source. The set of allowed third sources has one member, `brain-private-rules`; the policy refuses every other third source and a fourth source.
- `src/devops_cli/k8s/cluster_job.py:803-874` copies the CronJob pod spec and adds no projected source. `k8s/devops/cronjob-runner.yaml:361-368` holds the two ConfigMap sources, and `k8s/devops/roadmap-service/cronjob-scan-run.yaml:121-127` holds the two sandbox sources.
- `src/devops_cli/roadmap/job_launcher.py:109-128` passes the builder options for a runner Job, and `src/devops_cli/k8s/cluster_job_api.py:488-535` passes them to `build_job`. `load_settings().roadmap.brain.private_rules_path` is `None` by default (`src/devops_cli/config/settings.py:2114-2118`); a probe with `DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH=/config/brain-private-rules.toml` prints `/config/brain-private-rules.toml`.
- The homelab side (ConfigMap `brain-private-rules`, its data key, and the mounts in `brain-mcp` and `roadmap-brain` in dan-petty/homelab#1945 for dan-petty/homelab#1403) is outside this repository and was not checked.

## Existing Tool Considered

The alternatives check in the issue body records verdict `none` and no tool. The repository already uses Kubernetes ValidatingAdmissionPolicy with standard CEL and evaluates its expressions with the existing `celpy` test dependency (`tests/k8s/test_infra_apply_access.py:62-89`). The change builds no component and adds no dependency: it extends one existing CEL rule and one existing Job builder, and adds offline tests. The cost to build, keep and fix is 0 tokens and 0 minutes of product code. It deletes no internal code.
