# Proposal: #11134

## Why
No code calls `cleanup_absent_repositories`, so Valkey keys and clones of repositories removed from `service.repos` stay forever. The `sweep` Valkey user also lacked permission on the waiting key pattern `roadmap:v1:absent:*` and has read-only access to `roadmap:v1:brain-*`.

## What Changes
- Grant `sweep` read/write access on `~roadmap:v1:absent:*` in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` (`src/devops_cli/k8s/cluster_secrets.py`), keeping `roadmap:v1:brain-*` read-only.
- Add an optional `brain_client` parameter to `cleanup_absent_repositories` and `_unlink_absent_repo` (`src/devops_cli/roadmap/sweep.py`) so `roadmap:v1:brain-*` keys are unlinked as user `brain`.
- Call `cleanup_absent_repositories` once in `sweep_cmd` (`src/devops_cli/commands/roadmap_jobs.py`) after all repositories complete when `--repo` is not set, constructing `brain_client` via `roadmap_state_client_as("brain", brain_password)` when `DEVOPS_CLI_ROADMAP_STATE_BRAIN_PASSWORD` is present. Log errors without failing the sweep rows.
- Update `docs/CLUSTER.md`, `tests/k8s/test_cluster_secret_plan.py`, `tests/roadmap/test_absent_repo_cleanup.py`, `tests/support/valkey_acl_scenarios.py`, `tests/valkey/test_roadmap_state_acl_contract.py`, and re-record `tests/fixtures/valkey/recorded_acl_exchanges.json` against `valkey/valkey:9.2.2-alpine`.

## Capabilities
- `valkey-roadmap-acl`: grant `sweep` access to `roadmap:v1:absent:*` while keeping brain keys read-only.
- `roadmap-sweep`: invoke absent-repository cleanup after each full sweep.

## Impact
Removed repositories enter the 7-day wait on the next full sweep and are cleaned up without giving `sweep` write rights on brain keys.

## Feasibility
Verified against merged dependencies #11133 (`sweep` state-key ACLs) and #11129 (shared `repo_clone_path`), `workflowtemplate-roadmap-sweep.yaml` (already mounts `DEVOPS_CLI_ROADMAP_STATE_BRAIN_PASSWORD`), and real `valkey/valkey:9.2.2-alpine` ACL recording.

## Existing Tool Considered
No external tool applies: this change wires the project's own cleanup function, ACL template, and sweep command.
