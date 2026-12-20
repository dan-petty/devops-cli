## MODIFIED Requirements

### Requirement: The default user of valkey-roadmap is off and each user holds the keys of its role
The aclfile of the store SHALL hold `user default off` and one line for each of `brain`, `brainmcp`, `agent`, `metrics`, `router` and `sweep`, in this order. Each user SHALL hold the key patterns and the commands of its role, and each other user SHALL be one that this capability names. Only `brain` and `brainmcp` SHALL read `roadmap:v1:brain-entries:<scope>`.

#### Scenario: The aclfile of a plan
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** the lines of `users.acl` are `user default off` and one `user <name> on` line for each of `brain`, `brainmcp`, `agent`, `metrics`, `router` and `sweep` with the patterns and the commands of this capability, in this order, 7 lines in all

#### Scenario: The role lines
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** `brain` holds `~roadmap:v1:brain-*`, `%R~roadmap:pause` and `+@all -@dangerous +info +bgsave +bgrewriteaof`; `brainmcp` holds the read selectors `brain-entries*`, `brain-deny*`, `brain-rev`, `brain-run*`, `brain-pending-*`, `brain-item:*`, `brain-tool:*` and `brain-ref:*`, the write selectors `brain-pending-ws*` and `brain-limits:ws:*`, and `+@read +@write +@transaction +@scripting +@connection -@dangerous +info`; `agent` holds a read selector on each of the 9 old kinds (`brain-item`, `brain-tool`, `brain-ref`, `brain-sync`, `brain-events`, `brain-proposal`, `brain-insight`, `brain-judged`, `brain-run`), `%R~roadmap:pause` and `+@read +@connection -@dangerous`; and `metrics` holds no key pattern and only the commands `info`, `config|get`, `latency|latest`, `latency|histogram`, `slowlog|len`, `slowlog|get`, `commandlog|len`, `command|info` and `client|setname`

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

### Requirement: The passwords and the aclfile of valkey-roadmap come from one push
The Secret table SHALL hold the row `devops/valkey-roadmap-auth` of the stack `devops` with one generated entry of 32 random bytes in hex for each of `brain`, `agent` and `metrics`, one generated entry of `token_urlsafe(32)` for each of `brainmcp`, `router` and `sweep`, and the derived entry `users.acl` that is built from these six values in the same push. A change of the Secret SHALL restart `deployment/valkey-roadmap`. No value SHALL be in git or in the output.

#### Scenario: The generated passwords
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** the plan holds the keys `brain`, `brainmcp`, `agent`, `metrics`, `router`, `sweep` and `users.acl`, the passwords of `brain`, `agent` and `metrics` have 64 hex characters, the passwords of `brainmcp`, `router` and `sweep` have 43 URL-safe characters, the 6 passwords differ, and each `user <name> on` line of the aclfile holds the password of its user

#### Scenario: A second plan changes nothing
- **WHEN** the keyring and the fake cluster hold the values of the first plan, and a test plans the push again
- **THEN** each of the 7 keys has the state `unchanged`, and `users.acl` has the same value

#### Scenario: The push before the merge
- **WHEN** an agent runs `uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --plan`, then the same command with no `--plan`, and then the command with `--plan` again, before the merge of a manifest that reads `brainmcp`
- **THEN** the first plan names `brainmcp` as new and `users.acl` as changed and shows 7 `users.acl` lines, the last plan reads `unchanged` for each of the 7 keys, and no line holds a value

### Requirement: The users router and sweep reach the coordination keys
`router` SHALL hold the coordination keys of the Service and a `~` selector on each old kind of the brain index. `sweep` SHALL hold the coordination keys of a Job, read-only `sentinel`, the old kinds, `brain-jobdigest*` and `brain-deny*`, and the write selectors `brain-pending-job*` and `brain-limits:job:*`. Neither user SHALL hold `~roadmap:v1:*` or a `brain-*` pattern (#4565).

#### Scenario: The lines of the two users
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** the sixth and the seventh line of `users.acl` are the `user router on` line and the `user sweep on` line; `router` holds `limits:*`, `hold:*`, `halt:*`, `delivery:*`, `sentinel`, `roadmap:pause`, `sched:*`, `intake:*`, `release:*` and `failures:*` under `roadmap:v1:`, the 9 old kinds with `~`, and `+@all -@dangerous`; `sweep` holds `limits:*`, `hold:*`, `halt:*`, `intake:*` and `failures:*`, `%R~roadmap:v1:sentinel`, the old kinds with `%R`, `%R~roadmap:v1:brain-jobdigest*`, `%R~roadmap:v1:brain-deny*`, `~roadmap:v1:brain-pending-job*`, `~roadmap:v1:brain-limits:job:*` and `+@all -@dangerous +info`; and neither holds `~roadmap:v1:*` or `brain-*`

#### Scenario: The sweep user writes no sentinel
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and sends `SET roadmap:v1:sentinel x`, `PERSIST roadmap:v1:sentinel` and `SET roadmap:v1:delivery:acl-probe 1 EX 5` as `sweep`
- **THEN** the server refuses each command with `NOPERM`, and `EXISTS roadmap:v1:sentinel` as `sweep` gives 1

#### Scenario: The live ACL rows
- **WHEN** after the merge an agent runs `uv run devops k8s valkey-roadmap-check --only acl --only sentinel`
- **THEN** the Job of CronJob `valkey-roadmap-check` reads each password from a `secretKeyRef`, both rows pass, and no password is in a command line or in the output

### Requirement: The users agent and brain read the maintenance pause
`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` SHALL give `agent` the read selector `%R~roadmap:pause` in its line and `brain` the read selector `%R~roadmap:pause` in its line, so each reads the pause and neither writes it. `agent` SHALL keep its read-only patterns on the old kinds and no `brain-*` pattern, and `brain` SHALL keep its write on `roadmap:v1:brain-*`.

#### Scenario: The lines of the two users
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** the second line of `users.acl` holds `%R~roadmap:pause` and `~roadmap:v1:brain-*`, the fourth line holds `%R~roadmap:pause` and the old kinds with `%R`, and neither holds `~roadmap:pause` without `%R`

#### Scenario: agent reads the pause and writes no part of it
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and sends `GET roadmap:pause` and `PTTL roadmap:pause` as `agent`, then `SET roadmap:pause x` as `agent`
- **THEN** the server answers the value and the TTL, and refuses the `SET` with `NOPERM`
