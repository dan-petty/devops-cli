# Design

## Context

See `proposal.md` - Why. ValidatingAdmissionPolicy `roadmap-service-jobs` limits the volumes of a Service Job pod in `k8s/devops/roadmap-service/admissionpolicy.yaml:359-395`. The `config` branch at `:385-391` requires `size(v.projected.sources) == 2`, with ConfigMap `devops-cli-config` (or `devops-cli-config-sandbox` for a scan Job) and ConfigMap `devops-cli-config-overrides`. A probe with `celpy` 0.5.0 on the runner Job from `k8s/devops/cronjob-runner.yaml` gives one refusal for a Job with a third source `brain-private-rules`, and one refusal for a third source `other-rules`.

`build_job` in `src/devops_cli/k8s/cluster_job.py:803-874` copies the pod spec of the CronJob and adds no projected source. `k8s/devops/cronjob-runner.yaml:361-368` holds the two ConfigMap sources, and `k8s/devops/roadmap-service/cronjob-scan-run.yaml:121-127` holds the two sandbox sources. The Service launcher `_options` in `src/devops_cli/roadmap/job_launcher.py:109-128` gives the builder options, and `ClusterJobs.create` in `src/devops_cli/k8s/cluster_job_api.py:488-535` calls `build_job`.

## Goals / Non-Goals

**Goals:**
- Admit exactly one third ConfigMap source, `brain-private-rules`, in the projected volume `config` of a Service Job pod.
- Keep the policy refusal for a third source with another name and for a fourth source.
- Project ConfigMap `brain-private-rules` in the `config` volume of a runner Job only when `roadmap.brain.private_rules_path` is set.
- Keep the two existing sources when the setting is unset and for a scan Job.
- Prove the policy behavior and builder behavior with offline tests.

**Non-Goals:**
- Create ConfigMap `brain-private-rules`, or change the mounts of `brain-mcp` and `roadmap-brain`; those are in dan-petty/homelab#1945.
- Change the `config` volume of the static CronJobs `devops-cli-runner` and `devops-cli-scan-run`.
- Add a new volume, a new volumeMount, a new setting, or a new command option.
- Change the brain gate or the private rule file format.

## Decisions

- **Admit two exact source counts in the `config` branch.** Split the `config` branch at `k8s/devops/roadmap-service/admissionpolicy.yaml:385-391` into two size-gated branches: size 2 with the existing two ConfigMap names, and size 3 with the same first two names plus `has(v.projected.sources[2].configMap) && v.projected.sources[2].configMap.name == "brain-private-rules"`. The size guard stays before each index, as in the current expression. The message at `:395` names `brain-private-rules` as the only admitted third source and names no fourth source. The rule stays in the shared `config` branch for every Service Job; the first two names still depend on `variables.scan`, and the builder adds the third source only to runner Jobs. A scan Job with a third source is admitted by the rule, but the scan builder adds none (`src/devops_cli/k8s/cluster_job.py:883-916`).
- **Add an explicit builder option, not a settings read in `build_job`.** Add `BRAIN_PRIVATE_RULES_CONFIGMAP = "brain-private-rules"` and a helper `_with_brain_private_rules(pod_spec, template, private_rules_path)` in `src/devops_cli/k8s/cluster_job.py`. The helper returns when `template` is not `RUNNER_TEMPLATE` or `private_rules_path` is `None`. It finds volume `config`, requires `projected.sources`, and appends `{"configMap": {"name": "brain-private-rules"}}` when the source is absent. It raises `ClusterJobError` when volume `config` is missing or not projected, so a template change cannot silently drop the mount. `build_job` gets a keyword `private_rules_path: Path | None = None` and calls the helper after `_with_infra_access` (`src/devops_cli/k8s/cluster_job.py:862-863`). `ClusterJobs.create` gets the same keyword and passes it to `build_job` (`src/devops_cli/k8s/cluster_job_api.py:523-535`). `_options` in `src/devops_cli/roadmap/job_launcher.py:109-121` sets `private_rules_path` from `load_settings().roadmap.brain.private_rules_path`. Thus the Service launch, dry run and probe use one value; `devops k8s run-job` calls `ClusterJobs.create` without the keyword and keeps the template's two sources. `build_job` stays a pure function of its inputs.
- **Project the ConfigMap with no `items`.** The source is `{"configMap": {"name": "brain-private-rules"}}`. Volume `config` already mounts read-only at `/config` in each of the three containers (`k8s/devops/cronjob-runner.yaml:131`, `:215`, `:309`), so each key of the ConfigMap appears at `/config/<key>`. The homelab ConfigMap sets the key that `roadmap.brain.private_rules_path` names under `/config`. No new volumeMount is needed, and the mount rule at `k8s/devops/roadmap-service/admissionpolicy.yaml:402-428` stays as it is.
- **Test the policy separately from the builder.** Add `tests/k8s/test_roadmap_service_jobs_policy_brain_private_rules.py`, with the `_evaluate_policy` helper form of `tests/k8s/test_infra_apply_access.py:62-89` and the runner Job builder form of `:43-54`. The policy tests append the third source directly to the built Job, so they fail on the base when the policy refuses `brain-private-rules`, and they assert that a third source `other-rules` and a fourth source are refused by the volume rule. Add builder tests to `tests/k8s/test_k8s_cluster_job.py` with names that contain `brain_private_rules`; they use the real CronJob manifests and `monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", ...)` or `monkeypatch.delenv(...)`. Add `DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH` to the variables that the autouse `isolate_devops_cli_config` fixture in `tests/conftest.py` removes, as it removes `DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER` (`tests/conftest.py:1388`), so a shell value cannot change a Job test.
- **Use the issue test commands.** The policy test command is `uv run pytest tests/k8s -k brain_private_rules`; the builder test command is `uv run pytest tests/k8s/test_k8s_cluster_job.py -k brain_private_rules`. The manifest is validated with `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run kube-linter --hook-stage manual --all-files`.

## Risks / Trade-offs

- [The homelab ConfigMap data key does not match the path in `roadmap.brain.private_rules_path`.] -> The builder projects all keys of `brain-private-rules`; the homelab ConfigMap must use the basename under `/config` that the setting names. This is an open question below.
- [The new Service image runs before the policy sync.] -> Argo CD applies the policy in sync wave `-1` (`k8s/devops/roadmap-service/admissionpolicy.yaml:37-40`), before the Service Deployment. If the new builder creates a three-source Job while the old policy runs, the API refuses it and `RoadmapServiceJobCreateRefused` fires; the next create after the sync passes.
- [The builder reads settings on every option build.] -> `_options` reads the cached `load_settings()` result, and `job_launcher` already reads settings in `stale`, `model_slots` and `_service_repos` (`src/devops_cli/roadmap/job_launcher.py:286`, `:303`, `:316`). The builder itself stays pure.
- [A runner template loses volume `config`.] -> The helper raises `ClusterJobError` when the setting is set and volume `config` is absent or not projected, so a template change fails the Job build instead of running with no private rules.

## Migration Plan

Argo CD syncs the changed `roadmap-service-jobs` policy and its binding with Application `devops`; the policy admits both the two-source Job of the old builder and the three-source Job of the new builder. No data migration is needed. A revert of the manifest and the code restores the old policy and the two-source Job.

## Open Questions

- The ConfigMap `brain-private-rules` and its data key are created in dan-petty/homelab and were not checked here. The builder projects the ConfigMap with no `items`; the key must match the basename under `/config` that `roadmap.brain.private_rules_path` names.

## Rejected alternatives

- **Admit any third ConfigMap source.** Rejected: the current rule pins the first two ConfigMap names (`k8s/devops/roadmap-service/admissionpolicy.yaml:385-391`). Admitting any third source lets a Service Job mount any ConfigMap of namespace `devops`, such as `devops-cli-config-changes` (`k8s/README.md:698`) or `roadmap-limits` (`k8s/devops/configmap-roadmap-limits.yaml:1-10`), which widens the policy.
- **Add the source to the static CronJob `devops-cli-runner`.** Rejected: `k8s/devops/cronjob-runner.yaml:361-368` is static and cannot follow `roadmap.brain.private_rules_path` (`src/devops_cli/config/settings.py:2114-2118`, default `None`). A static third source would also be present when the setting is unset, which contradicts the two-source acceptance criterion; an `optional: true` source is still a third source in the volume.
- **Add a separate volume and volumeMount at `roadmap.brain.private_rules_path`.** Rejected: the mount rule of the policy (`k8s/devops/roadmap-service/admissionpolicy.yaml:402-428`) admits only the listed mounts and `config` at `/config`; a new mount needs a wider rule. The file fits under `/config` because volume `config` is already mounted there (`k8s/devops/cronjob-runner.yaml:131`, `:215`, `:309`).
- **Read `load_settings()` inside `build_job`.** Rejected: `build_job` (`src/devops_cli/k8s/cluster_job.py:803-874`) is a pure builder used by `devops k8s run-job` through `ClusterJobs.create` (`src/devops_cli/k8s/cluster_job_api.py:523-535`). A settings read would add the ConfigMap to workstation Jobs and couple the builder tests to the host configuration. The Service seam `job_launcher` already reads settings (`src/devops_cli/roadmap/job_launcher.py:41`, `:286`, `:303`, `:316`).
- **Set `items` on the projected source.** Rejected: the ConfigMap key is named neither in the issue nor in this repository; no path or symbol gives it. Projecting the whole ConfigMap uses the same source form as the existing two sources (`k8s/devops/roadmap-service/admissionpolicy.yaml:385-391`) and does not invent a key.
