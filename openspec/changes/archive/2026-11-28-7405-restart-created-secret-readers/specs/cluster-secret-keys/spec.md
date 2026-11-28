# cluster-secret-keys Spec Delta

## ADDED Requirements

### Requirement: Created Secret restarts its readers
`devops k8s push-secrets` SHALL restart each existing workload in a Secret's `restarts` list when the push creates or changes that Secret (and MUST NOT restart workloads when data is unchanged), naming those workloads in `--plan` (`would restart`) and `--dry-run` (`the push creates or changes live <ref>'s data`).

#### Scenario: First push creates a Secret with reading workloads
- **WHEN** no live Secret exists, at least one key is written, and workloads in `restarts` exist
- **THEN** the push runs `kubectl rollout restart` once per existing workload and `--plan` prints `would create` and `would restart: <workload>`

#### Scenario: Unchanged live Secret restarts nothing
- **WHEN** a live Secret already holds identical data and workloads in `restarts` exist
- **THEN** the push runs no `kubectl rollout restart`
