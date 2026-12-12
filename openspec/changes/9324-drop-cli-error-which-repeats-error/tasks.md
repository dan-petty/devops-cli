# Tasks

## 1. The failed command span holds one error message

Kind: behavior. Changes: `tests/commands/test_failed_command_record.py`, `tests/ai/agents/test_security_sandbox_and_protection.py`, `src/devops_cli/core/cli.py`.

- [ ] 1.1 Tests fail first: the span of a command that exits from an error holds the masked message in `error.message`, holds no `cli.error`, and holds the message one time; the sandbox test reads `error.message`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_failed_command_record.py tests/ai/agents/test_security_sandbox_and_protection.py`
- [ ] 1.2 `_record_cli_failure` writes the masked message in `error.message` and writes no `cli.error`, and it keeps the masked message in the `subcommand_failed` event.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_failed_command_record.py tests/ai/agents/test_security_sandbox_and_protection.py`

## 2. The command-telemetry spec delta

Kind: documents. Changes: `openspec/changes/9324-drop-cli-error-which-repeats-error/specs/command-telemetry/spec.md`.

- [ ] 2.1 The delta removes the `cli.error` exception from "Code gives the semantic convention name to a span that started" and removes `cli.error` from "The span of a failed command names the error that its exit wraps".
  - Verification: `$ uv run devops openspec validate 9324-drop-cli-error-which-repeats-error --strict`

## 3. The generated telemetry page

Kind: documents. Changes: `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`.

- [ ] 3.1 The two rows of `src/devops_cli/docs/generator.py` name `error.message` only, and `devops docs generate` writes `docs/TELEMETRY.md`.
  - Verification: `$ uv run devops docs generate`
- [ ] 3.2 `docs/TELEMETRY.md` names `error.message` and no `cli.error`, and the documentation check passes.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: 24 h after the release, and before the retention of Tempo drops the spans of that day, run `curl -sG "$GRAFANA_URL/api/datasources/proxy/uid/$TEMPO_UID/api/search" --data-urlencode "q={ resource.service.name = \"devops-cli\" && span.cli.error != nil }"` and the same command with `q={ resource.service.name = "devops-cli" && status = error && span.error.message != nil }`. The first search returns 0 spans and the second returns at least 1 span. The review agent posts both counts in one comment on #9324.
- The dashboards, alert rules and saved TraceQL queries of dan-petty/homelab that name `cli.error` move to `error.message` in dan-petty/homelab#1376.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
