# Tasks: #8042

## 1. Move the commands that do their own work

Kind: behavior. Reads: `src/devops_cli/commands/ci.py`, `src/devops_cli/commands/test_cmd.py`, `src/devops_cli/commands/telemetry.py`. Changes: `src/devops_cli/commands/test_cmd.py`, `src/devops_cli/commands/telemetry.py`, `src/devops_cli/core/fail_to_pass.py`, `src/devops_cli/core/test_durations.py`, `src/devops_cli/core/changed_tests.py`, `src/devops_cli/telemetry/renovate_freshness.py`, `src/devops_cli/roadmap/incident.py`, `src/devops_cli/roadmap/stage/stage_time.py`, `tests/core/`, `tests/telemetry/`, `tests/github/`, `tests/roadmap/`.

- [x] 1.1 Move the tests of `fail-to-pass`, `durations` and `freshness` to the new command paths, and add the tests of `raise_incident_alarm` and `check_job_time`. They fail on the base because the commands `devops test fail-to-pass`, `devops test durations` and `devops telemetry freshness` do not exist.
  - Verification: `$ uv run pytest -n 4 tests/core/test_fail_to_pass.py tests/core/test_test_durations.py tests/telemetry/test_renovate_freshness.py tests/roadmap/test_roadmap_incident.py tests/github/test_github_job_run_times.py`
- [x] 1.2 Move the modules with `git mv`, register the three commands with their help and messages, move `raise_incident_alarm` to `incident.py` and `check_job_time` and `JobTimeReport` to `stage_time.py`.
  - Verification: `$ uv run pytest -n 4 tests/core/test_fail_to_pass.py tests/core/test_test_durations.py tests/telemetry/test_renovate_freshness.py tests/roadmap/stage/test_roadmap_stage_time.py`

## 2. Delete the command and what only it used

Kind: other. Reads: `src/devops_cli/main.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/config/defaults.py`. Changes: `src/devops_cli/commands/ci.py`, `src/devops_cli/ci/`, `src/devops_cli/models/ci.py`, `src/devops_cli/openspec/gate.py`, `src/devops_cli/openspec/overlap.py`, `src/devops_cli/core/dependency_audit.py`, `src/devops_cli/commands/openspec.py`, `src/devops_cli/lang/en/`, `src/devops_cli/config/`, `src/devops_cli/telemetry/instruments.py`, `tests/`, `pyproject.toml`, `uv.lock`.

- [x] 2.1 Delete the command, its package, its model, the OpenSpec gate, its tests and the unused constants, defaults, settings, metrics, catalog fields and the `filelock` dependency.
  - Verification: `$ ! uv run python -c 'import devops_cli.ci'`
- [x] 2.2 Remove `devops openspec check`, the root `devops format` and `devops lint`, and the `ci` entries of the exposure table and the lazy domains.
  - Verification: `$ uv run devops ci --help; test $? -eq 2`
- [x] 2.3 Name hooks and targets in the roadmap runner tools, the readiness check and the failure regex.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_runner_tools.py tests/roadmap/test_roadmap_failure.py`

## 3. Replace the rows that have no hook

Kind: other. Reads: `Makefile`, `.github/workflows/ci.yml`. Changes: `Makefile`, `.github/workflows/ci.yml`, `.github/workflows/test-durations.yml`, `.github/workflows/fail-to-pass.yml`, `.gitignore`.

- [x] 3.1 Add the target `mutate`, delete the job `Test Job Duration` with its schedule, and point the two workflows at the moved commands.
  - Verification: `$ make -n mutate MUTANTS='devops_cli.ai.personas.*'`
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`

## 4. Change the text that names the command

Kind: other. Reads: `AGENTS.md`, `docs/`, `src/devops_cli/ai/`. Changes: the documents, the skills, the prompts, the knowledge base, the template of `AGENTS.md`, the ADR status lines and the dashboard descriptions.

- [x] 4.1 Regenerate the generated documents with `devops docs generate` and delete `docs/commands/ci.md`.
  - Verification: `$ uv run devops docs check`
- [x] 4.2 Name the hook, the make target or the test that replaces each mention, add the Fact out of date lines of ADR 0010, 0029, 0034, 0038 and 0040, and change `docs/adr/README.md`.
  - Verification: `$ ! git grep -n -E 'devops ci( |$|`)' -- . ':!CHANGELOG.md' ':!openspec' ':!docs/adr/0*.md' ':!docs/agent/archive' ':!tests/fixtures' ':!src/devops_cli/roadmap/intake_*'`
- [x] 4.3 Change the commands that `openspec/config.yaml` gives as examples.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## 5. Specs

Kind: other. Reads: `openspec/specs/`. Changes: `openspec/changes/8042-delete-devops-ci/specs/`.

- [x] 5.1 Write the delta specs: MODIFIED for the requirements that name a moved command or a hook, REMOVED for the requirements of the deleted behavior.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## Criteria

- Group 1: `devops test --help` lists `durations` and `fail-to-pass`, `devops telemetry --help` lists `freshness`, and each runs from the new group with the options of the old command.
- Group 2: `import devops_cli.ci` fails, `devops ci` is an unknown command with exit 2, and `git grep -n -E 'devops_cli[./ ]ci\b' -- src/devops_cli/roadmap` finds nothing.
- Group 3: `make -n mutate MUTANTS='devops_cli.ai.personas.*'` prints `git init -q mutants` and `uv run mutmut run devops_cli.ai.personas.*`, and `ci.yml` holds no job that calls `devops ci`.
- Group 4: `devops docs check` passes, and no document names `devops ci` outside the records of `docs/adr/`, the changelog, the archived changes and the recorded fixtures.
- Group 5: `openspec validate --all --strict` passes and no spec outside `openspec/changes/` names `devops ci`, but the requirement that the change 7497 modifies.

## Workflow follow-up

- Pending a person: after the merge, change the container command of the homelab Renovate CronJob to `devops telemetry freshness`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
