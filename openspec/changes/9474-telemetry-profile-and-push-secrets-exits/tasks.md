# Tasks

## 1. Telemetry profile raises a typed error for each refusal

Kind: behavior. Reads: `src/devops_cli/commands/telemetry.py`, `src/devops_cli/core/cli.py`, `src/devops_cli/exceptions/config.py`, `src/devops_cli/exceptions/validation.py`, `src/devops_cli/exceptions/telemetry.py`, `tests/commands/test_telemetry_profile.py`. Changes: `tests/commands/test_telemetry_profile.py`, `src/devops_cli/commands/telemetry.py`.

- [ ] 1.1 Write the failing test `test_the_span_of_each_profile_refusal_names_the_error` in `tests/commands/test_telemetry_profile.py`, with a table of 5 cases. Invoke the root app with the `cli` fixture and read the spans from the `otlp` fixture, so the spans `cli.telemetry-profile-cmd` and `cli.telemetry` exist. The cases: `profile ls` gives exit 1, the `ConfigurationError` and the message of `MESSAGES.telemetry.profile_devops_only`; `profile` gives exit 2 and the `ValidationError`; `profile devops version` with `config(telemetry={"enabled": False})` gives exit 1, the `ConfigurationError` and no call of `process_fake`; `profile --trace-id <trace>` with `config(tempo={"url": None})` gives exit 1 and the `ConfigurationError`; `profile --trace-id <trace>` with the `web` fake answering `_tempo_payload([])` and the `no_poll_wait` fixture gives exit 1 and the `TelemetryError`. Assert for each case the exit status, the printed line, the `error.type` of the span `cli.telemetry-profile-cmd` and of the span `cli.telemetry`, and the `error.message`, which equals the message of the line
  - Verification: `$ uv run pytest -n 4 tests/commands/test_telemetry_profile.py`
- [ ] 1.2 Raise the errors of Decision 1 in `src/devops_cli/commands/telemetry.py` in place of the 5 `print_error` and `typer.Exit` pairs of `_devops_entry_argv` (`:324-325`) and `telemetry_profile_cmd` (`:385-387`, `:390-397`, `:400-406`, `:408-414`), keep the message text of each site, and import `ConfigurationError`, `TelemetryError` and `ValidationError` at the top of the module. The seam prints the message and exits with the status of the error, so the command prints nothing itself
  - Verification: `$ uv run pytest -n 4 tests/commands/test_telemetry_profile.py tests/commands/test_telemetry_monitoring_dry_run.py`
- [ ] 1.3 Regenerate the command reference after the change of the messages under `src/devops_cli/commands/`. The help text of the command does not change, so the run writes the same pages; commit each page that the command writes
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. Push-secrets raises a typed error for each refusal

Kind: behavior. Reads: `src/devops_cli/commands/k8s/cluster_secret_push.py`, `src/devops_cli/k8s/secret_push.py`, `src/devops_cli/exceptions/k8s.py`, `src/devops_cli/exceptions/validation.py`, `tests/k8s/test_cluster_secret_push.py`. Changes: `tests/k8s/test_cluster_secret_push.py`, `src/devops_cli/commands/k8s/cluster_secret_push.py`.

- [ ] 2.1 Write the failing test `test_the_span_of_each_push_refusal_names_the_error` in `tests/k8s/test_cluster_secret_push.py`, with a table of 3 cases. Invoke the root app with the `cli` fixture, as `cli("k8s", "push-secrets", "--context", "test-ctx", ...)`, and read the spans from the `otlp` fixture, so the spans `cli.push-secrets` and `cli.k8s` exist. The cases: an empty keyring, set up with `_install(monkeypatch, cluster, keyring_store, values={})` as the existing plan-problem test does, and `--stack devops` gives exit 1, the printed line `Cluster Secrets not pushed; nothing was written.`, the `ClusterSecretPushError` and its `error.message` that starts with `Missing or invalid sources:`; `--only llm/nope` gives exit 2 and the `ValidationError`; `--stack nope` gives exit 2 and the `ValidationError`. Assert for each case the exit status, the printed line, the `error.type` of both spans, and the `error.message` of the plan-problem case
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_push.py`
- [ ] 2.2 In `src/devops_cli/commands/k8s/cluster_secret_push.py`, hoist the problem text of `run_push` into a local and raise the plan-problem exit as `raise _fail(problems) from ClusterSecretPushError(problems)` (`:176-177`), and raise `ValidationError(message, field="--only", exit_code=2)` and `ValidationError(message, field="--stack", exit_code=2)` in `_select` (`:64-71`, `:74-81`) with the message that each site printed. Import `ValidationError`. The module then holds no `raise typer.Exit`
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_push.py tests/commands/k8s/test_k8s.py`
  - Verification: `! grep -n "raise typer.Exit" src/devops_cli/commands/k8s/cluster_secret_push.py`
- [ ] 2.3 Regenerate the command reference after the change of the messages under `src/devops_cli/commands/`. The help text of the command does not change, so the run writes the same pages; commit each page that the command writes
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## Workflow follow-up

- The exits of `devops telemetry connect` (`src/devops_cli/commands/telemetry.py:193`) and `devops telemetry freshness` (`:658`) wrap no cause too. They are outside the two commands of #9474, and the work needs its own issue, which this change does not file.
- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9474-telemetry-profile-and-push-secrets-exits`.
- Pending an agent: after the release with the fix, run the TraceQL search `{ resource.service.name = "devops-cli" && name =~ "cli.(push-secrets|telemetry-profile-cmd)" && span.error.type = "_OTHER" }` in Tempo at the `tempo.url` of the configuration, over a 24 h window that starts at the earliest 24 h after the release and ends within the Tempo retention, and post the count and the window in one comment on #9474. The count is 0 spans. When the window holds no run of either command, post that, and search the next 24 h.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
