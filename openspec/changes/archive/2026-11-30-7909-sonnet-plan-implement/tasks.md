# Tasks

## 1. Configuration

- [x] 1.1 Name `claude-sonnet-5-5` for the plan and implement tasks and each ladder tier, and copy the config to the sandbox ConfigMap
  - Verification: `$ uv run devops ci --only k8s`
- [x] 1.2 Confirm that the job code paths work with the group
  - Verification: live gateway calls of the proposal, section Feasibility

## 2. Documents

- [x] 2.1 Update `SECURITY.md`, `docs/CLUSTER.md`, `docs/ROADMAP_WORKFLOW.md` and the stage and implement documents
  - Verification: `$ uv run devops ci --only docs`
