## MODIFIED Requirements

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
