# Spec Delta

## ADDED Requirements

### Requirement: A push waits for each restarted workload

After each `kubectl rollout restart`, `devops k8s push-secrets` SHALL run `kubectl rollout status` for the same workload and namespace, with `--timeout` from `DEFAULT_K8S_ROLLOUT_TIMEOUT_SECONDS`.

#### Scenario: The push waits for the restarted workload

- **WHEN** a push restarts `deployment/valkey-devops` in namespace `llm`
- **THEN** the fake `kubectl` gets `rollout status deployment/valkey-devops -n llm --timeout=180s` after the `rollout restart` call

### Requirement: A failed rollout fails the push

A non-zero exit of `kubectl rollout status` SHALL raise `ClusterSecretWriteError`, and its message SHALL name the workload and the steps already done.

#### Scenario: A non-zero rollout status fails the push

- **WHEN** the fake `kubectl` exits non-zero for `rollout status`
- **THEN** the push raises `ClusterSecretWriteError`, and its message names the workload and the steps already done

### Requirement: Plan and no-restart run no wait

`devops k8s push-secrets --plan` and `devops k8s push-secrets --no-restart` MUST NOT run `kubectl rollout status`.

#### Scenario: A plan runs no wait

- **WHEN** the push runs with `--plan` and then with `--no-restart`
- **THEN** the fake `kubectl` gets no `rollout status` call in either run

### Requirement: The Cluster Secrets docs state the wait

The Cluster Secrets section of `k8s/README.md` SHALL state that `devops k8s push-secrets` waits for each restarted workload.

#### Scenario: The Cluster Secrets section states the wait

- **WHEN** `uv run devops docs check` runs on the pull request
- **THEN** it passes, and the Cluster Secrets section of `k8s/README.md` states that the push waits for each restarted workload
