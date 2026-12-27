## REMOVED Requirements

### Requirement: The Secret of brain-mcp holds exactly 4 keys

**Reason**: External Secrets mints the embedding key in its own Secret, `brain-mcp-llm-key` (#11850).

**Migration**: The requirements "The Secret of brain-mcp holds exactly 3 keys" and "The brain-mcp pod reads its embedding key from a minted Secret" replace it.

## ADDED Requirements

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
