# Tasks

## 1. The endpoint reads the repositories of the service

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/config/constants.py`, `tests/commands/test_brain_endpoint_visibility.py`, `tests/k8s/test_cluster_secrets.py`, `tests/support/fakes/valkey.py`.

- [x] 1.1 Write one test through the endpoint for each workstation row of the caller table, for a job role, for a forged role, for a refused login, for a store that is down, and for a repository outside `service.repos`.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_endpoint_visibility.py` (the tests fail before task 1.2)
- [x] 1.2 Read each repository of `service.repos` when the process logs in as `brainmcp`, and mark each index entry.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_endpoint_visibility.py tests/k8s/test_cluster_secrets.py`

## 2. A call names a private scope

Kind: behavior. Changes: `src/devops_cli/commands/brain.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/roadmap/brain_remote.py`, `src/devops_cli/roadmap/brain_durable.py`, `src/devops_cli/ai/mcp/remote.py`, `tests/commands/test_brain_endpoint_visibility.py`, `tests/roadmap/test_brain_durable.py`.

- [x] 2.1 Write the tests for `search` and `show` with and without the scope, for the scope field of a hit, and for the option on each role.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_endpoint_visibility.py tests/roadmap/test_brain_durable.py` (the tests fail before task 2.2)
- [x] 2.2 Add the option, the scope of a hit, and the hidden option of the job roles.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_brain_endpoint_visibility.py tests/roadmap/test_brain_durable.py tests/ai/mcp`

## 3. The client applies the rule again

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_remote.py`, `src/devops_cli/roadmap/brain_visibility.py`, `tests/commands/test_brain_endpoint_visibility.py`, `tests/commands/test_brain_endpoint_commands.py`.

- [x] 3.1 Write the test of a private session that reads another private repository, and the tests of a digest whose repository turned public.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_endpoint_visibility.py` (the tests fail before task 3.2)
- [x] 3.2 Filter with `allowed_visibility`, and drop the digest that the session may not read.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_endpoint_visibility.py tests/commands/test_brain_endpoint_commands.py`

## 4. The documents

Kind: documents. Changes: `SECURITY.md`, `CONTEXT.md`, `docs/CLUSTER.md`, `.agents/skills/project-brain/SKILL.md` and its copies, the generated reference pages.

- [x] 4.1 Tell what the endpoint reads, what the token opens, and how a call names a private scope. Generate the reference pages.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release of this change runs in Deployment `brain-mcp`, run `uv run devops brain search <text> --json` in a checkout of the private repository of `service.repos` and in a checkout of a public one, and post only the number of private hits of each on the item.
