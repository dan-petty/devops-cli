# Tasks

## 1. The brain role gives the whole answer

Kind: behavior. Changes: `src/devops_cli/ai/mcp/server.py`, `src/devops_cli/ai/mcp/brain_endpoint.py`, `src/devops_cli/config/constants.py`, `tests/ai/mcp/test_mcp_http.py`, `tests/commands/test_brain_endpoint_commands.py`, `docs/CLUSTER.md`.

- [x] 1.1 Write `test_the_longest_answer_of_the_endpoint_arrives_whole` and `test_only_the_brain_role_answers_with_more_than_4000_characters`.
  - Verification: `$ uv run pytest -n 0 tests/ai/mcp/test_mcp_http.py tests/commands/test_brain_endpoint_commands.py` (they fail before task 1.2 with missing records)
- [x] 1.2 Read the bound from a context variable, set it in the middleware of the brain role, and name it in the cluster document.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp tests/commands/test_brain_endpoint_commands.py`

## 2. The client refuses a cut answer

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_client.py`, `tests/roadmap/test_brain_client.py`, `tests/commands/test_brain_endpoint_commands.py`.

- [x] 2.1 Write `test_a_cut_answer_is_an_error_and_no_outage` and `test_a_cut_answer_is_an_error_and_not_a_shorter_answer`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_client.py` (it fails before task 2.2 with `DID NOT RAISE`)
- [x] 2.2 Check each answer for dropped records and for a text that is no JSON.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_client.py tests/commands/test_brain_endpoint_commands.py`

## Workflow follow-up

- Pending an agent: after the release of this change runs in Deployment `brain-mcp`, read an answer above 4,000 characters through a port-forward and post the result on #9694. Make no write to the live brain for this check.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
