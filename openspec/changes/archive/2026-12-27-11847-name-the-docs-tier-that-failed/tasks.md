# Tasks

## 1. The state of the docs tier

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/exceptions/ai.py`, `tests/`.

- [x] 1.1 Write the tests of the three states, and see them fail
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_brain_service.py -k "docs_tier or docs_collection or docs_index or refused_embedding"`
- [x] 1.2 Name a docs tier that failed, and log one warning with its cause
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_brain_service.py`
- [x] 1.3 Test the outcome that the endpoint counts
  - Verification: `$ uv run pytest -q -n 0 tests/ai/mcp/test_brain_endpoint_outcomes.py`

## 2. The plain output

Kind: behavior. Changes: `src/devops_cli/commands/brain.py`, `tests/commands/`.

- [x] 2.1 Print one line with the tiers that failed
  - Verification: `$ uv run pytest -q -n 0 tests/commands/test_brain_commands.py tests/commands/test_brain_endpoint_commands.py`

## 3. The documents

Kind: docs. Changes: `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`, `k8s/README.md`, the skill `project-brain`.

- [x] 3.1 Say what `unavailable` and `degraded` mean, and where the cause is
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent, after the release: one search through a port-forward to `brain-mcp`. While the endpoint has no embedding key, the answer has `docs` in `unavailable`, the pod logs `outcome=degraded`, and Loki has one line `The docs tier of the project brain failed: EmbeddingsError (HTTP 401)`. With the key, the answer has no key `unavailable` and the outcome is `ok`. The result is on #11847.
