# Design

## Decisions

### The reference is optional

The release and the Secret come from two repositories, and either can be first. With `optional: true`, the pod starts without the Secret, and a search answers from the other tiers. Kubernetes reads the variable at the start of the pod. So a pod that is older than the Secret needs one `rollout restart`, and `k8s/README.md` gives the command.

### The table has no row for the minted Secret

A row would make `push-secrets` write a key that External Secrets owns, and the push would stop on the difference (#9841).

### A push removes an old value and says so

Server-side apply removes a key that the manager `devops-cli` owns alone and no longer writes. `push-secrets` already names such a key: `(no row) would remove` in the plan and `(no row) removed` in the push. A new test holds this for the old embedding key. A key that another manager wrote stays, and no pod reads it.

The live Secret `devops/brain-mcp` of the owner's cluster has 3 keys, and `devops-cli` owns each of them (key names and managers read on 2026-12-27, no value). So the first push there removes nothing.

## Rejected alternatives

- **Keep the row as a fallback.** Two sources for one variable make it unclear which key a pod holds, and the old step needs an agent for each rotation.
- **Read the key of the Jobs or of the roadmap Service.** Both can call chat models of a provider. The endpoint calls one local embedding model.

## Risks

- The model list of the minted key has the two names of the embedding model. When `ai.tasks.embedding.model` names another model, the gateway answers HTTP 403 and the search is `degraded`. The generator in the environment tree then needs the new name.
