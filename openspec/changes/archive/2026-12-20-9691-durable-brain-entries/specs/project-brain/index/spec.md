## RENAMED Requirements

- FROM: `### Requirement: The roadmap Service pod sends the user brain`
- TO: `### Requirement: The roadmap Service pod sends the user router`

## MODIFIED Requirements
### Requirement: TTL or one owner
Each key of the brain index SHALL start with `roadmap:v1:brain-` and SHALL have a TTL of 45 days, except the watermark key, which MUST have no TTL and one owner, the step `brain-sync`, and the durable kinds, which `project-brain/durable-entries` owns: `brain-entries` has no TTL, a field of `brain-pending-*` has a field TTL, and `brain-deny` and `brain-rev` follow their own lifetimes.

#### Scenario: Scan of the store
- **WHEN** the index wrote the item, tool, reference and watermark keys of one repository, and a second client scans each key of the store
- **THEN** each `brain-item`, `brain-tool` and `brain-ref` key has a TTL of 3888000, the `brain-sync` key has no TTL, and no transaction of an item names the `brain-sync` key

### Requirement: A new password of the store restarts the Service pod
The row `devops/valkey-roadmap-auth` of the Secret table SHALL name `deployment/valkey-roadmap` and then `deployment/roadmap-service` as its restarts, because the Service pod reads the password of `router` only at its start.

#### Scenario: The restarts of the row
- **WHEN** a test reads the row `devops/valkey-roadmap-auth` of the Secret table
- **THEN** each of its 7 entries names the restarts `deployment/valkey-roadmap` and `deployment/roadmap-service`, in this order

### Requirement: The roadmap Service pod sends the user router
The container of Deployment `roadmap-service` SHALL read `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from key `router` of Secret `valkey-roadmap-auth` through an optional `secretKeyRef`, and `k8s/devops/configmap.yaml` SHALL name the user `router` in `roadmap.state.username`. No Job template and no container `agent` SHALL get a key of the store. The aclfile of `valkey-roadmap` gives `router` read and write on the old kinds of the brain index and `agent` read only (`roadmap-state/store`).

#### Scenario: The k8s check validates the Deployment
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- **THEN** the check builds `k8s/devops` with the variable of the Deployment, reports no finding for the aclfile of `valkey-roadmap`, and exits 0, and the Deployment and the ConfigMap name `router`
