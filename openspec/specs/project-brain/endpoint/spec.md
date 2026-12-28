# project-brain/endpoint Specification

## Purpose

The Deployment `brain-mcp` that serves the project brain to the agents of the workstations over streamable HTTP, with its own token, its own credentials, a contract check on each call, state metrics and a check command.

## Requirements

### Requirement: Deployment brain-mcp serves the role brain at /brain/mcp
`devops mcp serve --transport streamable-http --role brain` SHALL serve only the stateless endpoint `/brain/mcp`. The paths `/planning/mcp` and `/ops/mcp` SHALL give 404. With no `--role`, the three job role paths SHALL answer as before and `/brain/mcp` SHALL give 404.

#### Scenario: Only the brain path answers
- **WHEN** A test starts the server with `--role brain` and posts to `/brain/mcp`, `/planning/mcp` and `/ops/mcp`.
- **THEN** `/brain/mcp` answers, and the other two paths give 404.

#### Scenario: No role option keeps the job paths
- **WHEN** A test starts the server with no `--role` and calls the three job paths with `mcp.token`.
- **THEN** each path answers and `/brain/mcp` gives 404.

### Requirement: The brain role holds 7 tools and the write tools carry the proposal-write flag
The brain role SHALL hold `brain_search`, `brain_show`, `brain_list`, `brain_digest`, `brain_add`, `brain_update` and `brain_feedback`. The 3 write tools SHALL carry `proposal_write`, and `tools_for_role` SHALL admit a write tool only with that flag. No job role SHALL hold a brain write tool.

#### Scenario: Tools of the brain role
- **WHEN** A test asks `tools_for_role("brain", tools)` and then asks the job roles.
- **THEN** The brain role gives the 7 names, a write tool with no flag stays out, and no job role holds a write tool.

### Requirement: The server checks the token of roadmap.brain.token in constant time and names the client
With `--role brain`, the server SHALL compare the bearer token only with `roadmap.brain.token`, in constant time, and SHALL name the client `ws-1`. It SHALL set the origin class `workstation` and the client from the token. A tool argument SHALL NOT change either.

#### Scenario: The token names the client
- **WHEN** A test calls `brain_add` with the brain token and with an argument that names the client `ws-2`.
- **THEN** The proposal in the store has the client `ws-1` and the origin class `workstation`.

### Requirement: A request with no known token gets 401 before a tool runs
A request with no token, or with a token other than `roadmap.brain.token` (including the value of `mcp.token`), SHALL get 401 before a tool runs. A client of the brain role SHALL NOT retry a 401.

#### Scenario: Unknown tokens
- **WHEN** A test sends one request with the value of `mcp.token` and one with no token.
- **THEN** Both get 401 and no tool runs.

#### Scenario: No retry
- **WHEN** A test points the brain client at a fake that answers 401.
- **THEN** The fake sees one request.

### Requirement: The server refuses to start with no token
With `--role brain`, the server SHALL refuse to start when `roadmap.brain.token` is missing or has fewer than 32 characters.

#### Scenario: Token length
- **WHEN** A test starts the brain role with a token of 31 characters, and then with a token of 32 characters.
- **THEN** The first start exits with code 1 and opens no port, and the second start serves.

### Requirement: The health route needs no store
The route `/healthz` SHALL answer 200 when the brain store does not answer.

#### Scenario: Health with the store down
- **WHEN** A test makes the store fake fail and calls `/healthz`.
- **THEN** The answer is 200.

### Requirement: A store outage gives a partial search, not an error
A call of `brain_search` SHALL answer with the tiers that work and SHALL NOT give an error when the brain store does not answer.

#### Scenario: Valkey does not answer
- **WHEN** A test makes the store fake fail and calls `brain_search`.
- **THEN** The answer holds the results of the other tiers, names the failed tier in `unavailable`, and holds no error.

### Requirement: A search with a failed tier counts as degraded
The endpoint SHALL count a search as `degraded` when the brain index answered and `unavailable` names a tier. It SHALL count a search as `ok` when no tier failed, also when the docs tier is off.

#### Scenario: The docs tier fails
- **WHEN** a client calls `brain_search` while the embedding endpoint answers 401, Qdrant answers 403, or Qdrant is down
- **THEN** the outcome is `degraded`, and the answer has `docs` in `unavailable`

#### Scenario: The docs tier is off
- **WHEN** a client calls `brain_search` while `ai.rag.enabled` is false
- **THEN** the outcome is `ok`

### Requirement: The server budget is shorter than the client timeout
The request timeout of the brain target of the endpoint check SHALL be longer than `roadmap.brain.server_budget_seconds`.

#### Scenario: Timeouts
- **WHEN** A test reads the two values.
- **THEN** The client timeout is greater than the server budget.

### Requirement: No tool parameter takes a secret or a URL
No parameter of the 7 brain tools SHALL take a secret or a URL.

#### Scenario: Tool schemas
- **WHEN** A test reads the schemas of the 7 tools.
- **THEN** No parameter name holds `secret` or `url`, and no description asks for a credential. The `source` link of a proposal is stored and the server never fetches it.

### Requirement: The server logs tool, client and outcome, and no argument or entry text
A log record and a span of a brain tool call SHALL name the tool, the client and the outcome, and SHALL hold no argument value and no entry text.

#### Scenario: A write call holds no text
- **WHEN** A test calls `brain_add` with a body that holds the text `canary-body` and reads the log records and the spans.
- **THEN** They name the tool, the client and the outcome, and none holds `canary-body`.

### Requirement: Each answer carries the contract and the highest record schema
Each JSON answer of the brain role SHALL hold an integer `contract` and an integer `max_schema`. The server SHALL accept the current and the previous contract and SHALL refuse an older contract with an upgrade message. A brain tool SHALL declare no output schema, because its answer is the JSON of its command.

#### Scenario: Previous contract
- **WHEN** A test calls a tool with the current contract, with the previous contract, and with a contract two below the current one.
- **THEN** The first two calls answer with `contract` and `max_schema`, and the third gives the upgrade message.

#### Scenario: An MCP client that checks the answer
- **WHEN** a FastMCP client calls `brain_search` of the brain role server
- **THEN** the client gives the structured answer with `records` and `contract` and raises no error

### Requirement: The brain-mcp pod has no cluster rights
The manifests of `brain-mcp` SHALL set `automountServiceAccountToken` to false, SHALL use no `envFrom`, SHALL bind no Role or ClusterRole to the ServiceAccount, and SHALL pass `kubeconform` and `kube-linter`.

#### Scenario: Manifests validate
- **WHEN** An agent runs `kubeconform` and `kube-linter` on the tree.
- **THEN** Both pass with the new Deployment, Service, ServiceAccount and NetworkPolicy.

### Requirement: The brain-mcp NetworkPolicy allows no in-cluster ingress and 5 egress targets
The product base NetworkPolicy of `brain-mcp` SHALL allow no ingress from a pod of the cluster, because jobs use the library. It SHALL allow egress only to `valkey-roadmap` on 6379, Qdrant on 6333, the gateway on 4000, OTLP on 4318 and DNS. No test asserts these values (`docs/TESTING.md`), so an agent reads the rendered policy in the review, and the live check proves the ingress rule.

#### Scenario: The rendered policy
- **WHEN** A reviewing agent reads the kustomize build of `k8s/devops` for the policy of `brain-mcp`.
- **THEN** The policy has no ingress rule and lists exactly the 5 egress targets.

#### Scenario: The live ingress rule
- **WHEN** After the release, an agent connects to port 8001 of Service `brain-mcp` from a pod of another workload of namespace `devops`.
- **THEN** The connection times out.

### Requirement: The exact-value gate covers the 4 values
The exact-value gate SHALL refuse a text that holds the value of one of the 4 credential variables of the pod, with the label `secret_value`.

#### Scenario: A credential value in a text
- **WHEN** A test sends a text that holds the value of each of the 4 variables to the gate.
- **THEN** The gate refuses each text with the label `secret_value`.

### Requirement: The server exports the brain state gauges each minute
The brain role SHALL export `entries`, `hash_bytes`, `hash_total_bytes`, `pending`, `proposal_oldest_age_seconds`, `conflicts_open`, `review_queue_depth`, `task_mode` and `task_last_success_timestamp_seconds` every 60 s, and SHALL count `mcp_requests_total{tool,outcome}` and `mcp_request_duration_seconds{tool}`. A failed read SHALL keep the last value.

#### Scenario: Gauges
- **WHEN** A test runs one cycle of the loop against a fake store, and then a cycle with a failing store.
- **THEN** The first cycle sets the 9 gauges, and the second keeps their values.

### Requirement: The endpoint check covers the brain target
`devops k8s mcp-server-check --target brain` SHALL forward to Service `brain-mcp` port 8001 path `/brain/mcp`, send `roadmap.brain.token`, and pass only when the 7 brain tools are listed. The default target SHALL keep the check of `/planning/mcp` of Service `mcp-server`.

#### Scenario: Missing tool
- **WHEN** A test runs the check against a fake endpoint that lists 6 of the 7 tools.
- **THEN** The check fails and names the missing tool.

### Requirement: The push of the Secret is a step before the merge
The `tasks.md` of the change SHALL hold the push of Secret `devops/brain-mcp` as a `Pending an agent:` bullet under a heading that says `before the merge`. A second agent SHALL read only the plan of the push, and the push SHALL print no value. The pre-merge check the pre-merge check SHALL report the pull request as not ready while the bullet is unticked.

#### Scenario: The gate holds the step
- **WHEN** A test runs `read_pre_merge` on the change folder.
- **THEN** It reports one unfinished step for the push.

### Requirement: A write tool takes the schema and the private mark of a record
`brain_add`, `brain_update` and `brain_feedback` SHALL take `schema` and `private_source`. A schema above the highest that the server reads SHALL get `refused:schema` with `max_schema` in the text, because an error of a tool carries no field. With `private_source`, the gate SHALL get the text as one of a private source, and the pending record SHALL hold `gate_private` true.

#### Scenario: Highest schema of the server
- **WHEN** a test runs each write command with the highest schema of the release and with the one above it
- **THEN** the first proposal is written, and the second exits 1 with `refused:schema` and that highest schema as `max_schema`, and writes nothing

#### Scenario: Private source
- **WHEN** a test runs each write command with and without `--private-source`
- **THEN** only the first pending record has `gate_private` true

### Requirement: The brain role gives the whole answer of a command
The output bound of the brain role SHALL be 1,310,720 characters, which is above a search with 10 records of the largest entry. The endpoint SHALL set it for its own tool calls only. No argument, header or setting SHALL change it.

#### Scenario: The longest answer of each read
- **WHEN** a test gives the endpoint a search with 10 records of the largest entry, one such entry, a page of 200 rows and a digest of 8,000 characters
- **THEN** the client command gives each answer as the command of the server printed it

### Requirement: The brain endpoint reads each repository of service.repos and no other
The brain endpoint SHALL give the durable entries, the pending proposals, the digest and the brain index of each repository of `service.repos`, also of a private one, by the rule of `allowed_visibility`. A call for another repository SHALL give an empty answer, and a private scope outside the list and the owner scope SHALL open nothing. The docs tier SHALL give documents of a public repository only.

#### Scenario: Private repository of the service
- **WHEN** `service.repos` names a private repository and a workstation session of it calls `search`, `show`, `list` and `digest`
- **THEN** the answers hold the entries of the repository and of the owner scope, and no document of the repository

#### Scenario: Repository outside the service
- **WHEN** a call names a repository that `service.repos` does not hold, with any visibility
- **THEN** the answer holds no entry and no index hit

### Requirement: The store login makes a process the brain endpoint
A process SHALL count as the brain endpoint only when it logs in to `valkey-roadmap` as the ACL user `brainmcp`. Each entry that the role opens SHALL come from the store over that login. No argument, header or path of a call SHALL set the role. A refused login and a store that does not answer SHALL give no entry and no index hit.

#### Scenario: The name without the login
- **WHEN** a process names the user `brainmcp` and the store refuses the login or does not answer
- **THEN** a search gives no entry and no index hit of a private repository

#### Scenario: A caller of a job role names the user
- **WHEN** a call to the endpoint of a job role sends the user, the role or a private scope as an argument or a header
- **THEN** the server refuses the argument or ignores the header, and the answer holds no private entry

### Requirement: Only the brain role publishes the private scope
The tools `brain_search` and `brain_show` of the brain role SHALL publish the option `private_scope`. A job role SHALL NOT publish it and SHALL refuse a call that gives it. A process that is not the endpoint SHALL refuse the option.

#### Scenario: Job role
- **WHEN** a test lists the tools of the planning role and calls `brain_search` with `private_scope`
- **THEN** the schema holds no such option, and the call is refused before the command runs

### Requirement: An index entry of the endpoint names its scope and its visibility
The brain endpoint SHALL put the scope and the visibility of the repository on each record of the brain index. An unknown visibility SHALL count as private.

#### Scenario: Unknown visibility
- **WHEN** the RAG index does not know the visibility of a repository of `service.repos`
- **THEN** each index record of it says private, and its durable entries are the public ones only

### Requirement: The tool brain_add takes the fields of a note
`brain_add` SHALL take `origin_key`, `owner_scope`, `harness`, `adapter`, `valid_from`, `review_by` and `security`. `harness` SHALL be `claude-code` or `kilo`, and `adapter` SHALL be `memory`. A date that is no ISO 8601 value SHALL exit with code 2 before a request. No argument SHALL name a client.

#### Scenario: A text in the place of a date
- **WHEN** a test runs `brain add` with `--valid-from Alpha`
- **THEN** it exits 2, and the endpoint gets no request

### Requirement: A line on stderr is no part of a brain answer
The answer of a tool of the brain role SHALL be the stdout alone when its command exits 0. When that command also wrote to stderr, the server SHALL log one warning with the command path and the count of the lines, and SHALL log no text of them. The answer of a command that fails SHALL hold both streams.

#### Scenario: A library warns
- **WHEN** the process fake answers `devops brain list` with a JSON page on stdout, 2 lines on stderr and exit code 0
- **THEN** the answer holds the fields of the page and no key `output`, one record names `devops brain list` and the count 2, and no record holds a text of stderr

#### Scenario: The command fails
- **WHEN** the process fake answers `devops brain show` with exit code 1 and an error on stderr
- **THEN** the answer is an error that holds that text

### Requirement: The outcome of a call tells a mistake of the client from a failure
The endpoint SHALL count a call as `missing` when its command exits 66, and as `refused` when the contract or an argument is wrong or the command exits 2. It SHALL count each other failure, also a store that does not answer and a timeout, as `error`. It SHALL read the exit code and not the text.

#### Scenario: An entry that the brain does not hold
- **WHEN** a client calls `brain_show` with an unknown id of each form while the store answers
- **THEN** the outcome is `missing`, and the client gets the text `holds no entry` as an error

#### Scenario: The store does not answer
- **WHEN** the store is down and a client calls `brain_show`, `brain_list`, `brain_list` with `own_ids`, and `brain_digest`
- **THEN** the outcome of each call is `error`, and the text names the brain store and no missing entry

#### Scenario: A wrong argument
- **WHEN** a client sends no id, an unknown argument, an option as the id, an unknown field, no repository, or a repository with no owner, or asks for its own ids of a repository that the brain does not serve
- **THEN** the outcome is `refused`

### Requirement: An answer that is no JSON object counts as an error
The endpoint SHALL count the answer of a brain tool that is no JSON object as `error`. The client SHALL still get the text under the key `output`.

#### Scenario: A text and no JSON
- **WHEN** the command of `brain_list` exits 0 and prints a text, a JSON list, `null` or nothing
- **THEN** the outcome is `error`, and the answer holds the key `output`

### Requirement: The tool brain_feedback takes the owner scope
`brain_feedback` SHALL take the optional argument `owner_scope`, with the default false. `repo` SHALL stay required. With `owner_scope` the proposal SHALL go to the scope `owner`, whatever `repo` names.

#### Scenario: Mark of the owner scope
- **WHEN** a workstation sends each op with `owner_scope` and the name of a repository to the endpoint
- **THEN** the store gets one proposal in the scope `owner` and none in the scope of the repository

### Requirement: The Secret of brain-mcp holds exactly 3 keys
The row of Secret `devops/brain-mcp` in the cluster Secret table SHALL hold exactly 3 keys: `roadmap.brain.token`, `roadmap.state.password` and `qdrant.api_key` (a JWT with the read-only claim for `devops_rag`). The rows of Secret `devops/mcp-server` SHALL NOT change. No ESO copy of the Secret SHALL go to another namespace.

#### Scenario: The plan holds 3 keys
- **WHEN** A test builds the push plan of `devops/brain-mcp`.
- **THEN** The plan names the 3 keys and no other, prints no value, and the rows of `devops/mcp-server` are the same as before.

#### Scenario: An old embedding key leaves the Secret with a word
- **WHEN** A test plans and pushes `devops/brain-mcp`, and the live Secret holds a key `DEVOPS_CLI_AI_API_KEY` that an earlier push wrote.
- **THEN** The plan says `DEVOPS_CLI_AI_API_KEY (no row) would remove`, the push says `DEVOPS_CLI_AI_API_KEY (no row) removed`, and neither prints the value.

### Requirement: The brain-mcp pod reads its embedding key from a minted Secret
Deployment `brain-mcp` SHALL read `DEVOPS_CLI_AI_API_KEY` from key `api-key` of Secret `brain-mcp-llm-key`, with `optional: true`. The operator of the cluster SHALL mint this Secret, and the key SHALL serve the embedding model only. Without the Secret the pod SHALL start, and a search SHALL answer with outcome `degraded`.

#### Scenario: The manifest names the minted Secret
- **WHEN** An agent runs `devops k8s validate k8s/devops/brain-mcp` and `devops k8s lint k8s/devops`, and reads the variable `DEVOPS_CLI_AI_API_KEY` of the Deployment.
- **THEN** Both commands pass, and the variable has one optional `secretKeyRef` to `brain-mcp-llm-key` with key `api-key`.

#### Scenario: A search reads the document index
- **WHEN** After the release, an agent sends one search to the endpoint of a cluster that has the Secret.
- **THEN** The answer has records of the source `docs`, and the outcome is `ok`.

### Requirement: A damaged pending record is no backlog
`devops_cli_brain_pending` and `devops_cli_brain_proposal_oldest_age_seconds` SHALL leave out each pending record that the accept step leaves out as damaged. They SHALL count a record of a newer schema.

#### Scenario: Damaged records beside a good one
- **WHEN** the pending hash holds a good record of 1 day, one of a newer schema of 2 days, and records of 9 days with `sources` of `7` or with the id of another one, and values that are no record
- **THEN** the count is 2 and the oldest age is 2 days

### Requirement: The conflict gauge counts only active pairs
`devops_cli_brain_conflicts_open` SHALL count an active entry of a kind only when `conflict_with` names at least one active entry of the same scope. The gauge SHALL emit value 0 for each entry kind seen in the cycle when no active conflict pair remains for that kind.

#### Scenario: Active conflict pair
- **WHEN** An offline test in `tests/roadmap/test_brain_state_metrics.py` puts two active entries with reciprocal `conflict_with` labels in the fake store and reads the gauge from one cycle.
- **THEN** The `devops_cli_brain_conflicts_open` sample for their kind has value 2.

#### Scenario: Each end operation clears the gauge
- **WHEN** An offline test starts with the active conflict pair and applies each of `stale`, `retire`, `supersede` and tombstone to one entry in the fake store, then reads one cycle.
- **THEN** For each operation, the `devops_cli_brain_conflicts_open` sample for the kind has value 0.

#### Scenario: Restore reopens the count
- **WHEN** An offline test ends one entry of the pair, restores it in the fake store, and reads one cycle.
- **THEN** The `devops_cli_brain_conflicts_open` sample for the kind has value 2 and both records keep their `conflict_with` labels.

#### Scenario: Mixed active and ended peers
- **WHEN** An offline test gives one active entry a `conflict_with` list with one active peer and one ended peer and reads one cycle.
- **THEN** The `devops_cli_brain_conflicts_open` sample for the kind has value 1.

#### Scenario: A kind with no conflict emits zero
- **WHEN** An offline test puts one active entry of a kind with no `conflict_with` in the fake store and reads one cycle.
- **THEN** The `devops_cli_brain_conflicts_open` sample for that kind has value 0.
