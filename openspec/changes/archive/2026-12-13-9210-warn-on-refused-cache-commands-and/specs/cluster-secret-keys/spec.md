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

### Requirement: A deploy-stack push runs no wait

The push of `devops k8s deploy-stack` (`push_for_stacks`) MUST NOT run `kubectl rollout status`, so a rollout that fails does not stop the run before its Helm and manifest steps.

#### Scenario: The deploy-stack push runs no wait

- **WHEN** `push_for_stacks` pushes a Secret whose workload exists in the fake cluster, and the fake `kubectl` exits non-zero for `rollout status`
- **THEN** the fake `kubectl` gets the `rollout restart` call and no `rollout status` call, and the push returns with no error

### Requirement: The dry run lists the wait

`devops k8s push-secrets --dry-run` SHALL list `kubectl rollout status <workload> -n <namespace> --timeout=180s` after each `kubectl rollout restart` that it lists, under the same conditions, so that it lists each request that a push makes, in order.

#### Scenario: The dry run lists the wait

- **WHEN** the fake cluster holds the workload of a `restarts` row and the push runs with `--dry-run`, and then runs for real
- **THEN** the `kubectl` requests of the dry run equal the `kubectl` calls of the real push, and each `rollout restart` is followed by its `rollout status`

#### Scenario: The dry run with no restart lists no wait

- **WHEN** the push runs with `--dry-run --no-restart`
- **THEN** the dry run lists no `rollout restart` and no `rollout status`

### Requirement: The Cluster Secrets docs state the wait

The Cluster Secrets section of `k8s/README.md` SHALL state that `devops k8s push-secrets` waits for each restarted workload.

#### Scenario: The Cluster Secrets section states the wait

- **WHEN** `uv run devops docs check` runs on the pull request
- **THEN** it passes, and the Cluster Secrets section of `k8s/README.md` states that the push waits for each restarted workload
