# Spec Delta

## ADDED Requirements

### Requirement: The admission policy admits the brain private rules source

ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL admit a Service Job pod whose projected volume `config` holds the two existing ConfigMap sources and a third ConfigMap source named `brain-private-rules`.

#### Scenario: Third source named brain-private-rules

- **WHEN** `uv run pytest tests/k8s -k brain_private_rules` evaluates the policy expressions against a Service Job pod with the third source `brain-private-rules` in volume `config`
- **THEN** the policy admits the Job with no refusal

#### Scenario: The changed policy manifest validates

- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/admissionpolicy.yaml`
- **THEN** both commands exit 0

### Requirement: The admission policy refuses another third source or a fourth source

The policy SHALL refuse a Service Job pod whose projected volume `config` holds a third ConfigMap source with any name other than `brain-private-rules`, and SHALL refuse a fourth projected source in that volume.

#### Scenario: Third source with another name

- **WHEN** `uv run pytest tests/k8s -k brain_private_rules` evaluates the policy expressions against a Service Job pod with a third ConfigMap source named `other-rules` in volume `config`
- **THEN** the policy refuses the Job with reason Forbidden and the volume rule message

#### Scenario: A fourth source

- **WHEN** `uv run pytest tests/k8s -k brain_private_rules` evaluates the policy expressions against a Service Job pod with a fourth projected source in volume `config`
- **THEN** the policy refuses the Job with reason Forbidden and the volume rule message

### Requirement: The runner Job builder projects the brain private rules when configured

The Service Job builder SHALL add a third projected ConfigMap source named `brain-private-rules` to volume `config` of a runner Job only when `roadmap.brain.private_rules_path` is set, and SHALL NOT add it to a scan Job.

#### Scenario: Private rules path is set

- **WHEN** `uv run pytest tests/k8s/test_k8s_cluster_job.py -k brain_private_rules` builds a runner Job with `roadmap.brain.private_rules_path` set
- **THEN** the generated Job has the third source `brain-private-rules` in volume `config`, volume `config` mounts read-only at `/config` in each container so the file appears at the configured path under `/config`, and the admission policy admits the Job

#### Scenario: A scan Job with the path set

- **WHEN** `uv run pytest tests/k8s/test_k8s_cluster_job.py -k brain_private_rules` builds a scan Job with `roadmap.brain.private_rules_path` set
- **THEN** volume `config` has only the two existing ConfigMap sources

### Requirement: The runner Job builder keeps two sources when the path is unset

The Service Job builder SHALL keep the projected volume `config` with its existing two ConfigMap sources when `roadmap.brain.private_rules_path` is unset.

#### Scenario: Private rules path is unset

- **WHEN** `uv run pytest tests/k8s/test_k8s_cluster_job.py -k brain_private_rules` builds a runner Job with `roadmap.brain.private_rules_path` unset
- **THEN** volume `config` has exactly `devops-cli-config` and `devops-cli-config-overrides` and no `brain-private-rules` source
