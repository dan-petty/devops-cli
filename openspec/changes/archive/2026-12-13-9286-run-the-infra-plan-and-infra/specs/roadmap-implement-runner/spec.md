# Spec Delta

## MODIFIED Requirements

### Requirement: The policy pins the secrets, the volumes and the host of a Job of the Service
The policy SHALL refuse a Job unless each `env` entry with `valueFrom` reads an allowed `devops-cli` key (`DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `DEVOPS_CLI_AI_API_KEY`, `DEVOPS_CLI_VALKEY_PASSWORD`, or the three `VALKEY_*_PASSWORD` keys mapped into `DEVOPS_CLI_VALKEY_PASSWORD`), with the model key only in `agent` and App/cache keys only elsewhere, the template volumes, and no host namespaces.

#### Scenario: A Job with another source or volume
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` changes the Job from the template in one way: an `env` with `valueFrom` from another Secret, an unlisted key of Secret `devops-cli` such as `DEVOPS_CLI_QDRANT_API_KEY` or `DEVOPS_CLI_MCP_IMPLEMENT_TOKEN`, maps a key to another variable name outside the allowed Valkey role keys, gives the App key or cache password to `agent`, gives the model key to `prepare` or `publish`, adds a `hostPath` volume, a Secret volume other than `infra-ssh-key` on `agent` of an infra row, the Secret volume `infra-ssh-key` on a Job of another row, a ConfigMap volume of another name, `hostNetwork`, `hostPID` or `hostIPC`
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The keys of the template
- **WHEN** a person creates the Job from the template as the Service with `kubectl --as=system:serviceaccount:devops:roadmap-service create --dry-run=server`
- **THEN** the policy admits the Job with `VALKEY_SWEEP_PASSWORD` mapped to `DEVOPS_CLI_VALKEY_PASSWORD` and `DEVOPS_CLI_VALKEY_USER=sweep` in each container `secretKeyRef` / `env`

### Requirement: The policy keeps the three containers of a runner Job apart
The policy SHALL refuse a mount other than `run` at `/run/roadmap`, `state` at `/run/roadmap/state`, the own tmp and home of the container, `config` read-only, and, only on `agent` of an infra row, Secret `infra-ssh-key` at `/home/devops/.ssh`, a `subPath`, `state` in `agent`, and a writable `run` or `state` in `publish`. It SHALL refuse `shareProcessNamespace`, and `restartPolicy` or `restartPolicyRules` on any container. Argo CD SHALL apply the policy and its binding before the CronJob.

#### Scenario: A Job that breaks the split
- **WHEN** the Job from the template changes in one way: `state` or the home of `publish` in `agent`, the Secret `infra-ssh-key` in `prepare` or `publish`, or in any container of a Job of another row, a writable `run` or `state` in `publish`, `shareProcessNamespace: true`, a `restartPolicy` on an init container or on `publish`, `restartPolicyRules`, or a `command` on an init container
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The order of the sync
- **WHEN** Argo CD syncs Application `devops` after the merge
- **THEN** it applies the policy and its binding before CronJob `devops-cli-runner`

## ADDED Requirements

### Requirement: Only the agent of an infra row mounts the infra SSH key
For the rows `infra-plan` and `infra-apply` only, `runner_job` SHALL add Secret `infra-ssh-key` (`defaultMode` `0400`, `optional: true`), mount it read-only at `/home/devops/.ssh` in `agent`, and set `ANSIBLE_SSH_PRIVATE_KEY_FILE` to `/home/devops/.ssh/id_ed25519` on `agent`. CronJob `devops-cli-runner` and the Job of every other row SHALL hold none of these.

#### Scenario: The infra SSH key on the infra rows
- **WHEN** a test builds the Job of `infra_plan_unit` and of `infra_apply_unit` with `runner_job`
- **THEN** only the container `agent` mounts volume `infra-ssh-key` at `/home/devops/.ssh`, the volume is the Secret `infra-ssh-key` with `defaultMode` `0400` and `optional: true`, and only `agent` sets `ANSIBLE_SSH_PRIVATE_KEY_FILE`

#### Scenario: No key on another row
- **WHEN** a test builds the Job of a docs-audit, an implement, a fix-checks and a fix-conflict unit with `runner_job`, and `kubectl kustomize k8s/devops` renders CronJob `devops-cli-runner`
- **THEN** no volume, no mount and no variable of the infra SSH key is in the Job or in the CronJob

### Requirement: The policy admits the infra SSH key volume on agent of an infra row
The policy SHALL admit the Secret volume `infra-ssh-key` and its mount at `/home/devops/.ssh` on `agent` only, and only on a Job whose pod component is `roadmap-infra-plan` or `roadmap-infra-apply`. It SHALL refuse the volume or the mount on `prepare` or `publish`, on a Job of any other row, and any other Secret volume.

#### Scenario: The infra SSH key volume
- **WHEN** a Job of an infra row mounts Secret `infra-ssh-key` on `agent` at `/home/devops/.ssh` read-only
- **THEN** no rule refuses it, and a Job that mounts the Secret on `prepare` or `publish`, a Job of another row such as docs-audit that holds the volume or the mount, or another Secret volume, is refused

### Requirement: The policy admits the SSH key path only on agent of an infra row
The policy SHALL admit `ANSIBLE_SSH_PRIVATE_KEY_FILE` with the value `/home/devops/.ssh/id_ed25519` only on `agent` and only on a Job of the row `infra-plan` or `infra-apply`, and SHALL refuse the name with another value, on `prepare` or `publish`, or on a Job of another row.

#### Scenario: The SSH key path
- **WHEN** a Job of an infra row sets `ANSIBLE_SSH_PRIVATE_KEY_FILE` to `/home/devops/.ssh/id_ed25519` on `agent`
- **THEN** the policy admits it, and a Job that sets it on `prepare` or `publish`, with another value, or on a Job of another row, is refused

### Requirement: The pod of an infra row has the SSH egress
The runner Job of the row `infra-plan` or `infra-apply` SHALL carry the pod label `roadmap.devops-cli/egress: infra-ssh`, and the runner Job of every other row SHALL NOT. NetworkPolicy `runner-infra-ssh-egress` SHALL select the runner pods with that label and SHALL admit the destination and TCP port 22 of policy `infra-ssh-egress`. The admission policy SHALL admit the label only with the value `infra-ssh` and only on a Job whose row is `infra-plan` or `infra-apply`.

#### Scenario: The label of the infra rows
- **WHEN** a test builds the Job of `infra_plan_unit`, of `infra_apply_unit` and of a docs-audit unit with `runner_job`
- **THEN** the pods of the two infra rows carry `roadmap.devops-cli/egress: infra-ssh` and the pod of the docs-audit row carries no such label

#### Scenario: The policy of the egress
- **WHEN** `uv run devops k8s lint k8s/devops` renders `k8s/devops/networkpolicy-infra.yaml`
- **THEN** policy `runner-infra-ssh-egress` selects the runner pods with the label and allows TCP port 22 to the destination of `infra-ssh-egress`, and no policy gives that egress to another runner pod

#### Scenario: The label on another row
- **WHEN** a Job of the row `docs-audit`, or a Job with the label value `other`, carries the label `roadmap.devops-cli/egress`
- **THEN** the admission policy refuses the Job and names the rule
