# llm-valkey Specification

## Purpose
What devops-cli does with its cache Valkey `valkey-devops` of the llm namespace: the setting and the Secret that name it, the embedding cache of intake, and the ACL users that push-secrets builds. The Valkey manifests are in the environment tree of the cluster.

## Requirements

### Requirement: The cluster jobs name devops-cli's cache Valkey and send its password
The devops ConfigMap template SHALL set `valkey.url` to `valkey://valkey-devops.llm.svc.cluster.local:6379/0`, set `valkey.username` to `sweep`, and hold no password. Secret `devops/devops-cli` SHALL carry `DEVOPS_CLI_VALKEY_PASSWORD` plus `VALKEY_SWEEP_PASSWORD`, `VALKEY_BRAIN_PASSWORD`, and `VALKEY_AGENT_PASSWORD` adopted from `llm/valkey-devops-auth` (`password`, `sweep`, `brain`, `agent`), and each workload reads its role password into `DEVOPS_CLI_VALKEY_PASSWORD`.

#### Scenario: The ConfigMap and the Secret name the devops cache Valkey
- **WHEN** a person runs `kubectl -n devops get configmap devops-cli-config -o yaml` after `uv run devops k8s deploy-stack --stack devops`, and a runner Job reads the cache
- **THEN** the config's `valkey` section names `valkey-devops` with `username: sweep` and no password, and the Job reaches the cache with `DEVOPS_CLI_VALKEY_PASSWORD` reading `VALKEY_SWEEP_PASSWORD`

### Requirement: A Valkey cache keeps intake's embeddings across runs
When the embedder of intake has a Valkey tier, a run that starts with an empty memory cache SHALL send no embedding request for a text whose embedding an earlier run stored there.

#### Scenario: A second run over settled items
- **WHEN** two intake plan runs over the same two items and the same candidate each use a new `EmbeddingsEngine` on one shared Valkey
- **THEN** the first run sends one `/v1/embeddings` request and the second sends none

#### Scenario: No Valkey tier
- **WHEN** the same two runs use embedders with no Valkey tier
- **THEN** each run sends one `/v1/embeddings` request

### Requirement: The valkey-devops pod loads its ACL users from a Secret
The push of Secret `llm/valkey-devops-auth` SHALL build the aclfile of key `users.acl`. The aclfile SHALL disable `default` (`user default off >{password}` with no key pattern and no command), grant no ACL commands to role users, and define `sweep`, `brain`, `agent` and `metrics`, each with its own password.

#### Scenario: Rendered aclfile
- **WHEN** a test plans `llm/valkey-devops-auth` with an empty keyring
- **THEN** the planned `users.acl` holds `user default off >` and one `user <name> on` line for each of `sweep`, `brain`, `agent` and `metrics`, and no other user line

### Requirement: Each valkey-devops role user holds the key patterns of its role
The `sweep`, `brain`, and `agent` users SHALL each hold only the Valkey key prefixes and read/write access required for their role. The `metrics` user SHALL hold only the nine read-only exporter scrape commands, with no key pattern and no write command.

#### Scenario: Agent key patterns
- **WHEN** A person runs `kubectl -n llm exec deploy/valkey-devops -c valkey -- sh -c "grep '^user agent ' /run/valkey/users.acl | sed -E 's/>[^ ]+/>***/'"`
- **THEN** The line holds `~valkey:rag:*` and `%R~valkey:brain:v1:fact:*`, and no pattern that matches `valkey:roadmap:*` (while `sweep` holds `roadmap`, `gh`, `rag`, `brain`, `threat_intel` and `brain` holds `~valkey:brain:*` and `%R~valkey:roadmap:*`)

#### Scenario: Agent refuses a roadmap key
- **WHEN** A person starts a pod of namespace `devops` that the network policies of `valkey-devops` admit, with the env `VALKEYCLI_AUTH` from `secretKeyRef` of Secret `devops-cli` key `VALKEY_AGENT_PASSWORD`, which `devops k8s push-secrets` copies from the key `agent` of `llm/valkey-devops-auth`, and runs `valkey-cli -h valkey-devops.llm.svc.cluster.local --user agent GET valkey:roadmap:probe` in it with no `--pass`
- **THEN** The command prints an error that starts with `NOPERM` and reads no value, and no password is in a command line or in the output

#### Scenario: Metrics user line
- **WHEN** A person runs `kubectl -n llm exec deploy/valkey-devops -c valkey -- sh -c "grep '^user metrics ' /run/valkey/users.acl"`
- **THEN** The line holds the nine exporter scrape commands (`+info`, `+config|get`, `+latency|latest`, `+latency|histogram`, `+slowlog|len`, `+slowlog|get`, `+commandlog|len`, `+command|info`, `+client|setname`) and no `+dbsize`, `+client|list`, `+memory|usage`, `+ping`, `+@write`, `+@all`, or `~` key pattern

### Requirement: The pods that read the brain send the cache password
The WorkflowTemplates `roadmap-sweep` and `roadmap-metrics` SHALL set `DEVOPS_CLI_VALKEY_PASSWORD` from key `VALKEY_SWEEP_PASSWORD` of Secret `devops-cli` with `optional: true`, so the pods whose `job` matches the selector of the alert `BrainValkeyFallback` send the password of `valkey.username` to valkey-devops.

#### Scenario: The sweep template holds the cache password
- **WHEN** a person runs `uv run devops k8s lint k8s/devops`, and after the release `kubectl -n devops get workflowtemplate roadmap-sweep -o jsonpath='{.spec.templates[*].container.env[?(@.name=="DEVOPS_CLI_VALKEY_PASSWORD")].name}'`
- **THEN** the lint passes and the command prints the name one time

#### Scenario: The metrics template holds the cache password
- **WHEN** a person runs `uv run devops k8s lint k8s/devops`, and after the release `kubectl -n devops get workflowtemplate roadmap-metrics -o jsonpath='{.spec.templates[*].container.env[?(@.name=="DEVOPS_CLI_VALKEY_PASSWORD")].name}'`
- **THEN** the lint passes and the command prints the name one time

#### Scenario: A sweep pod sends no unauthenticated cache command
- **WHEN** a person runs `uv run devops prometheus query 'devops_cli_valkey_cache_errors_total{job=~"roadmap-sweep.*",error="auth"}'` and `uv run devops prometheus query 'sum by (result) (increase(devops_cli_brain_reads_total{job=~"roadmap-sweep.*",store="issue"}[1h]))'` after one sweep of a repository
- **THEN** the first query returns no series, and the second returns no series with `result="fallback"`
