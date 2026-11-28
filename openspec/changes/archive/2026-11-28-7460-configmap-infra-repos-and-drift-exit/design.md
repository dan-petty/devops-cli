# Design

## Decisions
- Serialize each `InfraRepoConfig` via `entry.model_dump(mode="json", exclude_none=True, include={"repo", "path", "agent_access"})`. This preserves access control (`agent_access`) and target checkout paths (`path` when configured), keeps unset cluster-local fields at model defaults, and keeps `ssh_key_prefix` out of `drop_credential_keys` inspection.
- When `infra_repos` is empty and the template defines no `infra` section, omit `infra` from rendered YAML; when the template already defines an `infra` block, replace its `repos` list so placeholder names never leak into deployments.
- Return exit code `1` from `run_drift_all` when no eligible repo exists so `devops infra drift --all` fails misconfigured cluster jobs instead of succeeding as a no-op (exit `2` remains reserved for actual host drift).

## Rejected alternatives
- Adding `infra.repos` directly into committed `k8s/devops/configmap.example.yaml` would expose private repository names in git.
- Returning exit code `2` when no repo is configured would conflate missing configuration with detected infrastructure drift.
