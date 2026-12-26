# Proposal: #11659

## Why

Decision 5 of #9643 gives a session of a private repository the private entries of its repository and of the owner scope. The brain endpoint gives it none. The server reads the brain of a repository only when `can_read_repository` allows it: a public repository, or the task repository of the run (#9678). The pod `brain-mcp` runs no task, so it refuses each private repository. No read command takes a private scope, so a public session cannot name one as decision 5 says. No hit names its scope, so the client cannot check the server.

## What Changes

- The brain endpoint reads the durable entries, the pending proposals and the brain index of each repository of `service.repos`, private ones too, and of no other repository.
- A process is the endpoint when it logs in to `valkey-roadmap` as the ACL user `brainmcp`. Each entry that this role opens comes from the store over that login. No argument, no header and no other login sets it.
- `devops brain search` and `show` take `--private-scope`, and the tools `brain_search` and `brain_show` take `private_scope`: a repository or `owner`. Only the endpoint takes it from a call. A job role does not publish it.
- Each hit names its `scope`, and an index entry of the endpoint names its scope and its visibility.
- The digest names the visibility that the server used. The client drops the digest of a repository that the server took as private when the session may not read it.
- The client applies `allowed_visibility` to each private hit. This narrows #9694: a private session that reads another private repository now names it as the private scope too.

The docs tier does not change: it gives documents of a public repository only.

## Capabilities

### Modified Capabilities

- `project-brain/endpoint`: which repositories the endpoint reads, what makes a process the endpoint, and which role publishes the private scope.
- `project-brain/service`: the named scope, the fields of a hit and of the digest, and the rule of the client.
- `rag-access-scope`: the access rule of the shared brain names the endpoint as its one exception.

## Impact

- Source: `src/devops_cli/roadmap/brain_service.py`, `brain_remote.py`, `brain_durable.py` and `brain_visibility.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/ai/mcp/remote.py`.
- Interface: the option `--private-scope`, the tool option `private_scope`, and the JSON fields `scope` of a hit and `visibility` of a digest. Each one is an addition, so the contract stays at its number.
- The brain token now opens the private durable entries of `service.repos`. The threat model in the design gives the effect for each caller.
- No reader of the endpoint loses entries. The RAG index holds the same 9 repositories as the live `service.repos` on 2026-12-26 (8 public, 1 private).
- An older client keeps its guard, because each private hit is marked. It can show a digest that the server took as private after the repository turned public, until its upgrade.
- No manifest and no credential changes.

## Feasibility

**Premise verdict:** holds

- `_can_read_shared_index` calls `ai.rag.scope.can_read_repository` on `93b6dadde`, and Deployment `brain-mcp` sets no task repository. A test that runs the real command behind the real app of the endpoint got no private entry.
- The recorded ACL contract test `only_brain_and_brainmcp_read_the_entries` shows that the users `agent`, `router`, `sweep` and `metrics` of `valkey-roadmap` cannot read a durable entry.
- `k8s/devops/brain-mcp/deployment.yaml` is the one manifest that logs in as `brainmcp`. A test now holds this.

## Existing Tool Considered

None. The change picks which repositories an own function opens. It uses `allowed_visibility`, the ACL users of Valkey and the tool transforms of FastMCP, which are in the repository. Build cost: about 700k tokens and 1 agent-day. Internal code deleted: none.
