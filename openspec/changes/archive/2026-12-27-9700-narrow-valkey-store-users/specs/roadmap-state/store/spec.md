## MODIFIED Requirements

### Requirement: The default user of valkey-roadmap is off and each user holds the keys of its role
The aclfile of the store SHALL hold `user default off` and one line for each of `brain`, `brainmcp`, `agent`, `metrics`, `router` and `sweep`, in this order. Each user SHALL hold the key patterns and the commands of its role, and each other user SHALL be one that this capability names. Only `brain` and `brainmcp` SHALL read `roadmap:v1:brain-entries:<scope>`. `agent`, `router` and `sweep` SHALL hold only the kinds of brain key that a process of the user reads or writes (#9700).

#### Scenario: The aclfile of a plan
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** the lines of `users.acl` are `user default off` and one `user <name> on` line for each of `brain`, `brainmcp`, `agent`, `metrics`, `router` and `sweep` with the patterns and the commands of this capability, in this order, 7 lines in all

#### Scenario: The role lines
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** `brain` holds `~roadmap:v1:brain-*`, `%R~roadmap:pause` and `+@all -@dangerous +info +bgsave +bgrewriteaof`; `brainmcp` holds the read selectors `brain-entries*`, `brain-deny*`, `brain-rev`, `brain-run*`, `brain-pending-*`, `brain-item:*`, `brain-tool:*`, `brain-ref:*` and `brain-jobdigest*`, the write selectors `brain-pending-ws*` and `brain-limits:ws:*`, and `+@read +@write +@transaction +@scripting +@connection -@dangerous +info`; `agent` holds `%R~roadmap:pause` as its only key pattern and `+@read +@connection -@dangerous`; and `metrics` holds no key pattern and only the commands `info`, `config|get`, `latency|latest`, `latency|histogram`, `slowlog|len`, `slowlog|get`, `commandlog|len`, `command|info` and `client|setname`

#### Scenario: A connection with no user
- **WHEN** after the merge an agent runs `kubectl -n devops exec deploy/valkey-roadmap -c valkey -- valkey-cli ping`
- **THEN** the command prints `NOAUTH Authentication required.`

#### Scenario: The agent user writes no key
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and sends `HSET roadmap:v1:brain-item:x f v` as `agent`
- **THEN** the server refuses the command with `NOPERM`, and the record holds the SHA-256 of the template

#### Scenario: The agent user reads no key but the pause
- **WHEN** a test replays the recorded replies, and sends as `agent` an `HGET` of `roadmap:v1:brain-<kind>:x` for each of the kinds `item`, `tool`, `ref`, `sync`, `events`, `proposal`, `insight`, `judged` and `run`, and `GET roadmap:pause`
- **THEN** the server refuses each `HGET` with `NOPERM` and answers the `GET`

#### Scenario: Only brain and brainmcp read the entries
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads the template, writes `roadmap:v1:brain-entries:x` as `brain`, and sends `HGET roadmap:v1:brain-entries:x f` as each of `brain`, `brainmcp`, `agent`, `router`, `sweep` and `metrics`
- **THEN** `brain` and `brainmcp` read the value, and the other four users get `NOPERM`

#### Scenario: The roles of the brain keep to their pending hash
- **WHEN** a test replays the recorded replies and sends `HSET roadmap:v1:brain-pending-ws:x f v` and `HSET roadmap:v1:brain-limits:ws:x f v` as `sweep`, `HSET roadmap:v1:brain-pending-job:x f v` as `brainmcp`, `MEMORY USAGE roadmap:v1:brain-entries:x SAMPLES 0` as `brainmcp`, and `INFO` as `brain`
- **THEN** `sweep` and `brainmcp` get `NOPERM` for the three writes, and `brainmcp` reads the size and `brain` reads `INFO`

### Requirement: The users router and sweep reach the coordination keys
`router` SHALL hold the coordination keys of the Service and no kind of brain key (#9700). `sweep` SHALL hold the coordination keys of a Job, read-only `sentinel`, `brain-item*`, `brain-tool*`, `brain-jobdigest*` and `brain-deny*`, and the write selectors `brain-pending-job*` and `brain-limits:job:*`. Neither user SHALL hold `~roadmap:v1:*` or a `brain-*` pattern (#4565).

#### Scenario: The lines of the two users
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** the sixth and the seventh line of `users.acl` are the `user router on` line and the `user sweep on` line; `router` holds `limits:*`, `hold:*`, `halt:*`, `delivery:*`, `sentinel`, `roadmap:pause`, `sched:*`, `intake:*`, `release:*` and `failures:*` under `roadmap:v1:`, no kind of brain key, and `+@all -@dangerous`; `sweep` holds `limits:*`, `hold:*`, `halt:*`, `intake:*` and `failures:*`, `%R~roadmap:v1:sentinel`, `%R~roadmap:v1:brain-item*`, `%R~roadmap:v1:brain-tool*`, `%R~roadmap:v1:brain-jobdigest*`, `%R~roadmap:v1:brain-deny*`, `~roadmap:v1:brain-pending-job*`, `~roadmap:v1:brain-limits:job:*` and `+@all -@dangerous +info`; and neither holds `~roadmap:v1:*` or `brain-*`

#### Scenario: The router user reaches no brain key
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and sends an `HSET` and an `HGET` of `roadmap:v1:brain-<kind>:x` as `router` for each of the kinds `item`, `tool`, `ref`, `sync`, `events`, `proposal`, `insight`, `judged` and `run`
- **THEN** the server refuses each of the 18 commands with `NOPERM`

#### Scenario: The sweep user reads only the brain kinds of a job
- **WHEN** a test replays the recorded replies, writes one hash of each of the 9 kinds, a job digest and a deny as `brain`, and reads each of them as `sweep`
- **THEN** `sweep` reads `brain-item`, `brain-tool`, `brain-jobdigest` and `brain-deny`, gets `NOPERM` for each of the other seven kinds, and gets `NOPERM` for a write of `brain-item` and of `brain-tool`

#### Scenario: The sweep user reads the brain digest of an item
- **WHEN** a test replays the recorded replies, writes the index entries of an item and of its near item with their tool as `brain`, and runs `read_digest` for the item as `sweep`
- **THEN** the digest holds the near item with its verdict and the name of its tool, and no command gets `NOPERM`

#### Scenario: The sweep user writes no sentinel
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and sends `SET roadmap:v1:sentinel x`, `PERSIST roadmap:v1:sentinel` and `SET roadmap:v1:delivery:acl-probe 1 EX 5` as `sweep`
- **THEN** the server refuses each command with `NOPERM`, and `EXISTS roadmap:v1:sentinel` as `sweep` gives 1

#### Scenario: The live ACL rows
- **WHEN** after the merge an agent runs `uv run devops k8s valkey-roadmap-check --only acl --only sentinel`
- **THEN** the Job of CronJob `valkey-roadmap-check` reads each password from a `secretKeyRef`, both rows pass, and no password is in a command line or in the output

### Requirement: The users agent and brain read the maintenance pause
`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` SHALL give `agent` the read selector `%R~roadmap:pause` in its line and `brain` the read selector `%R~roadmap:pause` in its line, so each reads the pause and neither writes it. `agent` SHALL hold no other key pattern (#9700), and `brain` SHALL keep its write on `roadmap:v1:brain-*`.

#### Scenario: The lines of the two users
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** the second line of `users.acl` holds `%R~roadmap:pause` and `~roadmap:v1:brain-*`, the fourth line holds `%R~roadmap:pause` and no other key pattern, and neither holds `~roadmap:pause` without `%R`

#### Scenario: agent reads the pause and writes no part of it
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and sends `GET roadmap:pause` and `PTTL roadmap:pause` as `agent`, then `SET roadmap:pause x` as `agent`
- **THEN** the server answers the value and the TTL, and refuses the `SET` with `NOPERM`
