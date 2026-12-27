# roadmap-state/store Specification

## Purpose

The Valkey store `valkey-roadmap` of namespace `devops`, which holds the shared state of the roadmap jobs (ADR 0047): the instance that the product base builds from the shared Valkey base, its settings, its network policies, its ACL users and the Secret row that gives their passwords and the aclfile.

## Requirements

### Requirement: The product base builds valkey-roadmap from the shared Valkey base
The folder `k8s/devops/valkey-roadmap` SHALL build the Valkey base of dan-petty/infra with the components `valkey-persistence`, `valkey-exporter` and `valkey-acl`, each pinned at the same release tag with `?ref=`. The repository SHALL hold no copy of the base and no Deployment of the store. `k8s/devops/kustomization.yaml` SHALL list the folder, and the build SHALL hold a Deployment and a Service with the name `valkey-roadmap` in namespace `devops`.

#### Scenario: The build of the product base
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- **THEN** the check builds `k8s/devops` with the folder `valkey-roadmap`, and passes

#### Scenario: The images of the store resolve
- **WHEN** a person runs `uv run devops k8s image-pins k8s/devops/valkey-roadmap`
- **THEN** the command resolves the image of Valkey and the image of the exporter in their registries, and exits 0

### Requirement: valkey-roadmap keeps its data on disk and evicts no key
The settings of the store SHALL set `save 3600 1`, `stop-writes-on-bgsave-error no`, `appendonly yes`, `appendfsync everysec` and `maxmemory-policy noeviction`. The claim of the store SHALL request 2Gi of the storage class `local-path`, and the pod SHALL have the required node affinity that keeps it off a control-plane node.

#### Scenario: The live settings
- **WHEN** after the merge an agent runs `uv run devops k8s valkey-roadmap-check --only appendonly`, and reads `kubectl -n devops get pvc valkey-data-roadmap`
- **THEN** the row `appendonly` passes as the user `metrics` in the Job of CronJob `valkey-roadmap-check`, the claim is bound with 2Gi, and no password is in a command line or in the output

#### Scenario: A failed snapshot refuses no write
- **WHEN** a Valkey server loads `k8s/devops/valkey-roadmap/valkey.conf`, a background snapshot fails with `rdb_last_bgsave_status:err`, and a client sends `SET proof 2`
- **THEN** the write succeeds with `OK`

#### Scenario: Live store holds a fresh dump after the release
- **WHEN** after the release is live in homelab an agent runs `uv run devops k8s valkey-roadmap-check --only appendonly --only shared-window`, reads the `redis_rdb_*` label sets, queries `redis_rdb_last_bgsave_status` and `time() - redis_rdb_last_save_timestamp_seconds`, and reads the mtime of `/data/dump.rdb` in `deploy/valkey-roadmap`
- **THEN** the check exits 0, `redis_rdb_last_bgsave_status` returns `1`, and both the Prometheus age query and the `/data/dump.rdb` age are below `7200` seconds

### Requirement: Only labelled pods of namespace devops reach valkey-roadmap
The network policies of the store SHALL admit to TCP 6379 only the pods of namespace `devops` with the label `valkey-client: "true"`, and to TCP 9121 only the pods of namespace `monitoring`. The pod of the store SHALL get no egress: `devops-default-perimeter-ingress` and `devops-default-perimeter-egress` SHALL NOT select a pod with the label `app.kubernetes.io/name: valkey`.

#### Scenario: The policies of the build
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- **THEN** both rows pass: each policy of the build has one type, and a policy selects the pod of the store

#### Scenario: A pod of another namespace
- **WHEN** after the merge a person starts a pod in a namespace other than `devops` and connects to `valkey-roadmap.devops.svc.cluster.local` on TCP 6379
- **THEN** the connection gets no answer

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

### Requirement: brainmcp measures each brain hash
The user `brainmcp` SHALL read each brain hash that `measure_hashes` measures, so the `MEMORY USAGE` pipeline of the brain state cycle and of the caps of a workstation proposal gets no `NOPERM`.

#### Scenario: brainmcp measures each brain hash of a scope
- **WHEN** a test replays the recorded replies, writes one field into the entry hash, the three pending hashes, the deny hash and the job digest hash of `example/app` as `brain`, and runs `measure_hashes` for that scope as `brainmcp`
- **THEN** the one `MEMORY USAGE` pipeline gives a size above 0 for each of the 6 keys and no `NOPERM`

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

### Requirement: The check runs each row of the store with its own error
With `--in-cluster`, `devops k8s valkey-roadmap-check` SHALL run the rows of the store in its process, in the order `sentinel`, `acl`, `appendonly`, `clock-skew` and `shared-window`, and `--only <row>` SHALL select rows. An error of a row SHALL make that row FAIL and SHALL NOT stop a later row.

#### Scenario: The first write survives a later failure
- **WHEN** a test runs the command with `--in-cluster --init-sentinel` on an empty store and no password of `metrics`
- **THEN** the store holds the sentinel, the appendonly row names `DEVOPS_CLI_ROADMAP_STATE_METRICS_PASSWORD`, and the command exits 1

### Requirement: The check exits 0, 75 or 1
The command SHALL exit 0 when each row passes, 75 when each failed row failed because the store did not answer, and 1 in each other case, also for a refused password.

#### Scenario: A store with no sentinel
- **WHEN** a test runs the command with `--in-cluster --only sentinel` over an in-memory store that holds no sentinel
- **THEN** the command names `roadmap:v1:sentinel` and exits 1

#### Scenario: A store that does not answer
- **WHEN** a test runs the command with `--in-cluster --only sentinel` against a port that refuses each connection
- **THEN** the command says that the store did not answer and exits 75

### Requirement: The check reads the store as router, sweep and metrics
The sentinel row SHALL read `EXISTS roadmap:v1:sentinel` as the user of `roadmap.state.username`, and also as `sweep` when `roadmap.state.sweep_password` is set. The acl row SHALL pass only when `sweep` gets `NOPERM` for a write of a delivery mark and for `PERSIST roadmap:v1:sentinel`. The appendonly row SHALL read as `metrics`.

#### Scenario: A sweep user that may write the sentinel
- **WHEN** a test runs the row `acl` with a `sweep` client that admits `PERSIST roadmap:v1:sentinel`
- **THEN** the row fails and the command exits 1

#### Scenario: The first write as router under the ACL
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and runs the sentinel row with `init_sentinel=True` as `router` on a store that holds no sentinel
- **THEN** the row passes and says that it wrote the sentinel, and `EXISTS roadmap:v1:sentinel` gives 1

### Requirement: The shared-window row deletes its probe keys
The shared-window row SHALL delete the exact keys of its probe installation, and SHALL send no `KEYS`.

#### Scenario: The probe keys of the shared window
- **WHEN** a test runs the row `shared-window` as `router` and `sweep` on a store that holds a window of another installation
- **THEN** no key of the probe stays, the window of the other installation stays, and no client sends `KEYS`

### Requirement: The check runs the rows of the store in a Job from a workstation
With no `--in-cluster`, the command SHALL probe the perimeter from a pod of namespace `default` and run the rows of the store in a Job of CronJob `valkey-roadmap-check`, with no `roadmap.state.url` on the workstation. No password SHALL be in its output or in its dry run.

#### Scenario: The run on a workstation
- **WHEN** a test runs the command with no `--in-cluster`, and the check Job exits 75
- **THEN** the command starts the Job from template `valkey-roadmap-check` with `--in-cluster`, waits for it, and exits 75

### Requirement: The users agent and brain read the maintenance pause
`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` SHALL give `agent` the read selector `%R~roadmap:pause` in its line and `brain` the read selector `%R~roadmap:pause` in its line, so each reads the pause and neither writes it. `agent` SHALL hold no other key pattern (#9700), and `brain` SHALL keep its write on `roadmap:v1:brain-*`.

#### Scenario: The lines of the two users
- **WHEN** a test plans the push of `devops/valkey-roadmap-auth` on the fake cluster with an empty keyring
- **THEN** the second line of `users.acl` holds `%R~roadmap:pause` and `~roadmap:v1:brain-*`, the fourth line holds `%R~roadmap:pause` and no other key pattern, and neither holds `~roadmap:pause` without `%R`

#### Scenario: agent reads the pause and writes no part of it
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and sends `GET roadmap:pause` and `PTTL roadmap:pause` as `agent`, then `SET roadmap:pause x` as `agent`
- **THEN** the server answers the value and the TTL, and refuses the `SET` with `NOPERM`

### Requirement: The user sweep reads the maintenance pause without write permission
`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` SHALL include `%R~roadmap:pause` on the `user sweep` line so scheduled sweep jobs passing `--skip-if-paused` (such as `roadmap-resolve`) read `roadmap:pause` while writes to `roadmap:pause` are refused with `NOPERM`.

#### Scenario: sweep reads the pause and writes no part of it
- **WHEN** a test replays the recorded replies of a real `valkey-server` that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords and runs `read_pause_for_scheduled_run` and `SET roadmap:pause x` as `sweep`
- **THEN** `read_pause_for_scheduled_run` returns the pause end time (and `None` when absent) and `SET` fails with `NoPermissionError`

### Requirement: The valkey-roadmap section says what a missing sentinel after a rollout means

The `A missing sentinel` bullet of the `valkey-roadmap` section of `docs/CLUSTER.md` SHALL state that a missing sentinel right after a rollout means that nobody set up the store, and that the key never existed.

#### Scenario: The sentence of the runbook

- **WHEN** an agent runs `git grep -n "missing sentinel right after a rollout" -- docs/CLUSTER.md`
- **THEN** the command prints one line, and that line is the `A missing sentinel` bullet of the `valkey-roadmap` section

### Requirement: The user sweep sends a job proposal and a wrong flag
`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` SHALL keep `sweep` without a selector on `roadmap:v1:brain-entries*`, `roadmap:v1:brain-pending-ws*` or `roadmap:v1:brain-pending-curator*`, and `sweep` SHALL send a job lesson proposal, 5 `wrong` flags of one run and the caps check of a repository with no `NOPERM`.

#### Scenario: Sweep job proposal on real Valkey
- **WHEN** a test replays the recorded replies of a real `valkey-server` 9.2.2 that loads `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords, and runs, as `sweep`, `propose` with origin `job` for one lesson of `example/app`, then 5 `wrong` flags of one run and a 6th one, with a fixed clock, and the size read of the job digest hash of `example/app`
- **THEN** no command gives `NOPERM`, the lesson and the first 5 flags give `pending`, the 6th flag gives `refused_cap` with the rule `rate`, the size read is above 0, the record holds the exchanges of the scenario and the SHA-256 of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE`
