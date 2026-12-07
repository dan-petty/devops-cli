# Tasks

## 1. The texts (documents)

- [x] 1.1 Write the test that `devops gh -h` with an agent marker adds no point to `devops_cli_help_requests_total` in `tests/core/test_plain_help.py`.
  - Verification: `$ uv run pytest tests/core/test_plain_help.py -q`
- [x] 1.2 Correct the help counter text in the registry and the generator, the step seconds text and the docstring of `step_metrics.py`, and the stage steps in `docs/CLUSTER.md`.
  - Verification: `$ ! grep -n "missing command" docs/TELEMETRY.md src/devops_cli/docs/generator.py && ! grep -cF 'the steps `select`, `plan` and `apply`' docs/CLUSTER.md | grep -v '^0$'`
- [x] 1.3 Regenerate `docs/TELEMETRY.md`, change the requirement of `command-telemetry`, and validate.
  - Verification: `$ uv run devops docs generate && uv run devops docs check && uv run devops openspec validate 8944-correct-help-counter-and-step-seconds-text --strict`
