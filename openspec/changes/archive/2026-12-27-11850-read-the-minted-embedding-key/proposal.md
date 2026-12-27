# Proposal

## Why

Deployment `brain-mcp` reads its embedding key from the key `DEVOPS_CLI_AI_API_KEY` of Secret `devops/brain-mcp`. An agent had to make this key in the LLM gateway, store it in the keyring and push it. Nobody did, so the gateway answers HTTP 401 to each embedding call, and no search of the endpoint has a hit of the document index (#11850).

The roadmap Service had the same step before #9841. External Secrets now mints its key, and no person and no agent handles the value. dan-petty/homelab#2430 mints the Secret `devops/brain-mcp-llm-key` in the same way.

## What Changes

- `k8s/devops/brain-mcp/deployment.yaml` reads `DEVOPS_CLI_AI_API_KEY` from key `api-key` of Secret `brain-mcp-llm-key`, with `optional: true`.
- `CLUSTER_SECRETS` loses the entry `DEVOPS_CLI_AI_API_KEY` of `devops/brain-mcp` and the keyring entry `roadmap_brain_embedding_key`. The row holds 3 keys.
- `k8s/README.md`, `SECURITY.md` and `docs/CLUSTER.md` name the new Secret, its one reader, its limit, and what a push does with an old value.

## Capabilities

### Modified Capabilities

- `project-brain/endpoint`: the Secret of `brain-mcp` holds 3 keys, and the pod reads the embedding key from the minted Secret.
- `cluster-secret-keys`: the table has no row for the minted Secret.

## Impact

- A cluster that has no Secret `brain-mcp-llm-key` starts the pod, as it does today with no key.
- A push removes an embedding key that an earlier push stored in `devops/brain-mcp`. The plan and the push name it.

## Feasibility

`devops k8s validate k8s/devops/brain-mcp` and `devops k8s lint k8s/devops` pass. `devops k8s push-secrets --only devops/brain-mcp --plan` on the live cluster names 3 keys, all `unchanged`, and no restart.

## Existing Tool Considered

External Secrets Operator (`https://github.com/external-secrets/external-secrets`, Apache-2.0, in use) covers the need, as for `roadmap-service-llm-key` (#9841). The change removes code and adds none.
