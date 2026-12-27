# cluster-secret-keys Specification

## Purpose
The cluster Secret keys check: a manifest or a Helm values file that references a Secret of the generator table must name only a key that the table has a row for, and `k8s/README.md` names the live check before a merge.

## Requirements

### Requirement: Unknown credential key fails the check
The check SHALL report a failure when a `secretKeyRef` in a manifest or values file of the folder that it reads names a key that the generator table of `devops k8s push-secrets` has no row for.

#### Scenario: Qdrant read-only key has no row
- **WHEN** The check gets a table with no `read-only-api-key` row for `llm/qdrant-api-key`, and a values file of a fixture environment tree reads that key.
- **THEN** The check reports a failure that names the file, `llm/qdrant-api-key` and `read-only-api-key`.

### Requirement: Known credential key passes the check
The check SHALL pass when each `secretKeyRef` to a Secret of the generator table names a key of that Secret's row.

#### Scenario: Qdrant values as merged
- **WHEN** The table holds `api-key` and `read-only-api-key` for `llm/qdrant-api-key`, and a values file of a fixture environment tree reads both keys.
- **THEN** The check reports no finding.

### Requirement: Secret outside the table is skipped
The check MUST skip a `secretKeyRef` whose Secret name is not a row of the generator table.

#### Scenario: Chart-made Secret
- **WHEN** A manifest under `k8s/` reads a key of a Secret that the generator table does not name.
- **THEN** The check reports no finding for that reference.

### Requirement: Created Secret restarts its readers
`devops k8s push-secrets` SHALL restart each existing workload in a Secret's `restarts` list when the push creates or changes that Secret (and MUST NOT restart workloads when data is unchanged), naming those workloads in `--plan` (`would restart`) and `--dry-run` (`the push creates or changes live <ref>'s data`).

#### Scenario: First push creates a Secret with reading workloads
- **WHEN** no live Secret exists, at least one key is written, and workloads in `restarts` exist
- **THEN** the push runs `kubectl rollout restart` once per existing workload and `--plan` prints `would create` and `would restart: <workload>`

#### Scenario: Unchanged live Secret restarts nothing
- **WHEN** a live Secret already holds identical data and workloads in `restarts` exist
- **THEN** the push runs no `kubectl rollout restart`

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

### Requirement: The push reads the owners of the keys of a live Secret
The push SHALL read each live Secret with `--show-managed-fields`. So a key that the field manager `devops-cli` owns alone and that the push no longer writes counts as removed, and the push then restarts the workloads of the Secret. A key that another manager also owns stays, and no workload restarts for it.

#### Scenario: A removed key restarts the workloads
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k no_row_writes` pushes `devops/mcp-server`. The live Secret holds a key with no row that `devops-cli` owns alone. The fake cluster returns `managedFields` only for `--show-managed-fields`
- **THEN** the push restarts `deployment/mcp-server`.

#### Scenario: A key that another manager also owns stays
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k another_manager_also_owns` plans and pushes `devops/mcp-server`. The live Secret holds a key with no row that `devops-cli` and another manager both own
- **THEN** neither the plan nor the push lists the key as removed, and no workload restarts.

#### Scenario: The dry run lists the read with the flag
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k dry_run_makes_no_request_and_prints_the_requests_in_order` lists the requests of a push
- **THEN** the read of each Secret has `--show-managed-fields`.

### Requirement: Push plan and output name removed live keys
`devops k8s push-secrets` SHALL list each live key that `devops-cli` owns alone and no longer writes in both `--plan` (`<key> (no row) would remove`) and push output (`<key> (no row) removed`), without printing its value. Live keys owned by another manager SHALL NOT be listed as removed.

#### Scenario: Plan and push name an owned retired key and ignore a foreign key
- **WHEN** `devops k8s push-secrets` runs `--plan` and push on a Secret that holds an owned retired key and a foreign-owned key with no table row
- **THEN** the output names the owned retired key as `would remove` in `--plan` and `removed` in push output, omits the foreign-owned key, and prints neither value

### Requirement: Product table omits the ESO-owned roadmap Service key
`CLUSTER_SECRETS` in `src/devops_cli/k8s/cluster_secrets.py` SHALL hold no row for Secret `devops/roadmap-service-llm-key`, and `devops k8s push-secrets --plan` for the `devops` stack MUST NOT stop on that Secret when External Secrets owns key `api-key`.

#### Scenario: Plan skips the ESO-owned key
- **WHEN** `devops k8s push-secrets --stack devops --plan` runs with a live `devops/roadmap-service-llm-key` Secret whose `f:api-key` field manager is `externalsecrets.external-secrets.io/roadmap-service-llm-key`
- **THEN** the command exits 0 with no entry for `devops/roadmap-service-llm-key` and no `Live values differ from the keyring` stop

### Requirement: A key in a blocking state is not listed as removed
A live key that the table has an entry for in a blocking state (`differs`, `missing` or `invalid`) SHALL NOT appear in the removed-key list of its Secret's plan. `devops k8s push-secrets --plan` SHALL show only the row state of such a key and MUST NOT print `<key> (no row) would remove` for it. A push SHALL NOT list such a key as removed.

#### Scenario: Differing key is excluded from removed keys
- **WHEN** a live Secret owns key `users.acl` and the plan holds an entry for `users.acl` in state `differs`, `missing` or `invalid`
- **THEN** the removed-key list of the Secret's plan does not contain `users.acl`, and `--plan` output does not contain `users.acl (no row) would remove`

### Requirement: A key with no row stays in the removed keys
A live key with no entry in the table SHALL remain in the removed-key list of its Secret's plan when `devops-cli` owns it alone. `devops k8s push-secrets --plan` SHALL print `<key> (no row) would remove` for it, and a push SHALL print `<key> (no row) removed` for it.

#### Scenario: No-row key is still listed as removed
- **WHEN** a live Secret owns key `legacy` alone and the table has no entry for `legacy`
- **THEN** the removed-key list of the Secret's plan contains `legacy`, and `--plan` output contains `legacy (no row) would remove`

### Requirement: Product table omits the minted key of the brain endpoint
`CLUSTER_SECRETS` in `src/devops_cli/k8s/cluster_secrets.py` SHALL hold no row for Secret `devops/brain-mcp-llm-key` and no keyring source for the embedding key of `brain-mcp`.

#### Scenario: No row writes the minted Secret
- **WHEN** a test reads `CLUSTER_SECRETS`
- **THEN** no row has the reference `devops/brain-mcp-llm-key`, and the row `devops/brain-mcp` has no key `DEVOPS_CLI_AI_API_KEY`
