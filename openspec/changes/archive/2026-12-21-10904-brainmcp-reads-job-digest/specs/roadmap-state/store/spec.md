## MODIFIED Requirements

### Requirement: The default user of valkey-roadmap is off and each user holds the keys of its role
The aclfile of the store SHALL hold `user default off` and one line for each of `brain`, `brainmcp`, `agent`, `metrics`, `router` and `sweep`, in this order. Each user SHALL hold the key patterns and the commands of its role, and each other user SHALL be one that this capability names. Only `brain` and `brainmcp` SHALL read `roadmap:v1:brain-entries:<scope>`.

#### Scenario: The aclfile of a plan
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** the lines of `users.acl` are `user default off` and one `user <name> on` line for each of `brain`, `brainmcp`, `agent`, `metrics`, `router` and `sweep` with the patterns and the commands of this capability, in this order, 7 lines in all

#### Scenario: The role lines
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** `brain` holds `~roadmap:v1:brain-*`, `%R~roadmap:pause` and `+@all -@dangerous +info +bgsave +bgrewriteaof`; `brainmcp` holds the read selectors `brain-entries*`, `brain-deny*`, `brain-rev`, `brain-run*`, `brain-pending-*`, `brain-item:*`, `brain-tool:*`, `brain-ref:*` and `brain-jobdigest*`, the write selectors `brain-pending-ws*` and `brain-limits:ws:*`, and `+@read +@write +@transaction +@scripting +@connection -@dangerous +info`; `agent` holds a read selector on each of the 9 old kinds (`brain-item`, `brain-tool`, `brain-ref`, `brain-sync`, `brain-events`, `brain-proposal`, `brain-insight`, `brain-judged`, `brain-run`), `%R~roadmap:pause` and `+@read +@connection -@dangerous`; and `metrics` holds no key pattern and only the commands `info`, `config|get`, `latency|latest`, `latency|histogram`, `slowlog|len`, `slowlog|get`, `commandlog|len`, `command|info` and `client|setname`

#### Scenario: A connection with no user
- **WHEN** after the merge an agent runs `kubectl -n devops exec deploy/valkey-roadmap -c valkey -- valkey-cli ping`
- **THEN** the command prints `NOAUTH Authentication required.`

#### Scenario: The agent user writes no key
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and sends `HSET roadmap:v1:brain-item:probe f v` as `agent`
- **THEN** the server refuses the command with `NOPERM`, and the record holds the SHA-256 of the template

#### Scenario: Only brain and brainmcp read the entries
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads the template, writes `roadmap:v1:brain-entries:x` as `brain`, and sends `HGET roadmap:v1:brain-entries:x f` as each of `brain`, `brainmcp`, `agent`, `router`, `sweep` and `metrics`
- **THEN** `brain` and `brainmcp` read the value, and the other four users get `NOPERM`

#### Scenario: The roles of the brain keep to their pending hash
- **WHEN** a test replays the recorded replies and sends `HSET roadmap:v1:brain-pending-ws:x f v` and `HSET roadmap:v1:brain-limits:ws:x f v` as `sweep`, `HSET roadmap:v1:brain-pending-job:x f v` as `brainmcp`, `MEMORY USAGE roadmap:v1:brain-entries:x SAMPLES 0` as `brainmcp`, and `INFO` as `brain`
- **THEN** `sweep` and `brainmcp` get `NOPERM` for the three writes, and `brainmcp` reads the size and `brain` reads `INFO`

## ADDED Requirements

### Requirement: brainmcp measures each brain hash
The user `brainmcp` SHALL read each brain hash that `measure_hashes` measures, so the `MEMORY USAGE` pipeline of the brain state cycle and of the caps of a workstation proposal gets no `NOPERM`.

#### Scenario: brainmcp measures each brain hash of a scope
- **WHEN** a test replays the recorded replies, writes one field into the entry hash, the three pending hashes, the deny hash and the job digest hash of `example/app` as `brain`, and runs `measure_hashes` for that scope as `brainmcp`
- **THEN** the one `MEMORY USAGE` pipeline gives a size above 0 for each of the 6 keys and no `NOPERM`
