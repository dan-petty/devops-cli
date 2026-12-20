## ADDED Requirements

### Requirement: The brain role serves only the brain tools
The command `devops mcp serve --role brain` SHALL serve only the path `/brain/mcp`, stateless, with the 7 tools `brain_search`, `brain_show`, `brain_list`, `brain_digest`, `brain_add`, `brain_update` and `brain_feedback`. A write tool SHALL carry the flag `proposal_write`, and `tools_for_role` SHALL admit a write tool only with that flag. The role `ops` SHALL never be served over the network. With no `--role`, the server SHALL serve the job roles as before.

#### Scenario: Tools of the brain role
- **WHEN** A test builds the server with `--role brain` and lists its tools and paths.
- **THEN** The list holds the 7 tool names and the path `/brain/mcp`, and no job role path.

#### Scenario: Job roles do not change
- **WHEN** A test builds the server with no `--role`.
- **THEN** The paths and tools of `planning`, `implementation` and `review` are the same as before this change, and none holds a brain write tool.

### Requirement: The brain role has its own token and one named client
With `--role brain`, the server SHALL read only the credential `roadmap.brain.token`, compare it in constant time, and name the caller `ws-1` with the origin class `workstation`. A request with another token, including `mcp.token`, or with no token SHALL get 401 before a tool runs. The server SHALL refuse to start when the token is missing or shorter than 32 characters. A tool argument SHALL NOT change the client or the origin class.

#### Scenario: Wrong token
- **WHEN** A test sends a request to `/brain/mcp` with the value of `mcp.token`.
- **THEN** The answer is 401 and no tool runs.

#### Scenario: Short token
- **WHEN** A test starts the brain role with a token of 31 characters.
- **THEN** The start fails with a security error and no port opens.

#### Scenario: Write origin
- **WHEN** A test calls `brain_add` with an argument that names the client `ws-2`.
- **THEN** The proposal in the store has the client `ws-1` and the origin class `workstation`.

### Requirement: Each brain answer carries the contract
Each JSON answer of the brain role SHALL hold `contract` (an integer) and `max_schema`. The server SHALL accept the current and the previous contract and SHALL refuse an older one with an upgrade message.

#### Scenario: Previous contract
- **WHEN** A test calls a tool with the previous contract and then with a contract two below the current one.
- **THEN** The first call answers with `contract` and `max_schema`, and the second gives the upgrade message.

### Requirement: The brain log holds no value
The brain role SHALL log the tool, the client, the outcome and the duration of each call, and SHALL log no argument value and no entry text.

#### Scenario: Log of a write
- **WHEN** A test calls `brain_add` with a body that holds the text `canary-body` and reads the log.
- **THEN** The log holds the tool name and the outcome and does not hold `canary-body`.

### Requirement: The brain pod holds only brain credentials
The Secret row `devops/brain-mcp` SHALL hold exactly 4 values: the token, the `brainmcp` password of `valkey-roadmap`, a Qdrant JWT with the read-only claim for `devops_rag`, and an embedding-only gateway key. The Deployment SHALL use no `envFrom`, SHALL set `automountServiceAccountToken: false`, and its ServiceAccount SHALL have no binding.

#### Scenario: Secret row
- **WHEN** A test reads the row `devops/brain-mcp` from `cluster_secrets.py`.
- **THEN** It holds 4 keys, and the Qdrant claim is read-only.

#### Scenario: Manifest rights
- **WHEN** A test reads the rendered Deployment and ServiceAccount of `brain-mcp`.
- **THEN** The Deployment has no `envFrom` and no token mount, and no RoleBinding names the ServiceAccount.

### Requirement: The brain endpoint has a check
`devops k8s mcp-server-check --target brain` SHALL forward to Service `brain-mcp`, send `roadmap.brain.token` and pass only when the 7 brain tools are listed. The default target SHALL stay `/planning/mcp`.

#### Scenario: Missing tool
- **WHEN** A test runs the check against a fake endpoint that lists 6 of the 7 tools.
- **THEN** The check fails and names the missing tool.
