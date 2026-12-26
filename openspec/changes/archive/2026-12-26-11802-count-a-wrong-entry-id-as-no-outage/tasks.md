# Tasks

## 1. The outcome of a call

Kind: behavior. Changes: `src/devops_cli/ai/mcp/brain_endpoint.py`, `src/devops_cli/ai/mcp/server.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/commands/roadmap_shared.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/brain_index.py`, `src/devops_cli/roadmap/brain_service.py`, `tests/`.

- [x] 1.1 Write the tests, and see them fail
  - Verification: `$ uv run pytest -q -n 2 tests/ai/mcp/test_brain_endpoint_outcomes.py tests/commands/test_brain_commands.py tests/roadmap/test_brain_index.py tests/roadmap/test_brain_service.py`
- [x] 1.2 Tell an outage of the store from a missing entry
  - Verification: `$ uv run pytest -q -n 0 tests/commands/test_brain_commands.py -k does_not_answer`
- [x] 1.3 Set the outcome from the exit code and from the form of the answer
  - Verification: `$ uv run pytest -q -n 2 tests/ai/mcp`

## 2. The SLO

Kind: config. Changes: `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/docs/generator.py`, `k8s/devops/monitoring/slos/brain-mcp-availability.yaml`, `k8s/README.md`, `docs/`, `tests/fixtures/prometheus_rules/`.

- [x] 2.1 Name the outcomes that are error events, and test the alert with each of them
  - Verification: `$ uv run pytest -q -n 2 tests/prometheus/test_k8s_monitoring_alerting.py -k brain`

## Workflow follow-up

- Pending an agent, after the release: `BrainMcpAvailability` does not fire. Then one `brain_show` with a wrong id through a port-forward to `brain-mcp` gives the log line `outcome=missing` and does not start the alert again, and the result is on #11802.
