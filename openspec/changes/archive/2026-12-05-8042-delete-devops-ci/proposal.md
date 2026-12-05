# Proposal: #8042

## Why

`devops ci` is a second runner for checks that pre-commit and make already run. The owner decided on 2026-12-01 that pre-commit holds each static check, that make targets run the tests and the builds, and that a repository with no Makefile or no standard target gets a warning and never a failure (#8042). The command is 3,096 lines in `src/devops_cli/commands/ci.py`, with a package `src/devops_cli/ci/` of eleven modules, a model module, a settings class, a message catalog, a help catalog, two metrics and a gate-slot hook in `tests/conftest.py`. Each of its rows now duplicates a hook or a target, or is a custom rule that no standard tool expresses. Two copies of one check drift apart, and a person who reads the docs cannot tell which copy decides.

## What Changes

- The command `devops ci` SHALL NOT exist. The root group reports it as an unknown command. The root commands `devops format` and `devops lint` SHALL NOT exist either.
- `devops ci durations` and `devops ci fail-to-pass` move to `devops test durations` and `devops test fail-to-pass`, with the same options, output and exit codes. The modules move to `src/devops_cli/core/`.
- `devops ci freshness` moves to `devops telemetry freshness`, with the same `--report` option and the same metrics. The module moves to `src/devops_cli/telemetry/renovate_freshness.py`. A person changes the container command of the homelab Renovate CronJob after the merge.
- `devops ci mutate` becomes the Makefile target `mutate`: `make mutate MUTANTS='<glob>'` runs `git init -q mutants` and then `uv run mutmut run <glob>`.
- `devops ci job-time` and the daily job `Test Job Duration` of `ci.yml` are deleted, with the `schedule` trigger that only that job used. `raise_incident_alarm` moves to `src/devops_cli/roadmap/incident.py`, and `check_job_time` and `JobTimeReport` move to `src/devops_cli/roadmap/stage/stage_time.py`, which the stage premise reads.
- `devops openspec check` and its five custom rules are deleted: the probe of the instructions, the length of a requirement, the overlap of two changes, the scaffold marker and the release images. The hooks `openspec-validate` and `openspec-archived` stay.
- The gate-slot admission, the gate cache, the coverage index, the `--repeat`, `--shard` and `--check` runner options, the rows `outdated`, `maintain` and the Python version check, the settings `ci.gate_slots`, the variable `DEVOPS_CLI_CI_GATE_SLOTS`, the metrics `devops_cli_ci_checks_total` and `devops_cli_ci_gate_slot_wait_seconds`, the dependency `filelock` and nine unused catalog fields are deleted.
- The `AGENTS.md` template of `devops ai agents` names no devops-cli command, because another project does not hold the tool.
- Each document, spec, skill, prompt and comment that names `devops ci` names the hook, the make target or the test that replaces it. The Fact out of date lines of ADR 0010, 0029, 0034, 0038 and 0040 record the change, and the bodies of the records stay as they are.
- The change alters what a consumer observes (a command, an option, a setting, a metric and a workflow), so the delta specs MODIFY the requirements whose text names a moved command or a replaced check, and REMOVE the requirements of the deleted behavior. The capabilities whose every requirement goes are retired.
- The change fits one pull request: the deleted command, the moved commands and the text that names them cannot merge apart, because a part of them would leave a document or a test that names a command that does not exist.

## Capabilities

### Modified Capabilities

The delta specs under `specs/` list each capability. The requirements that name a moved command (`devops test fail-to-pass`, `devops test durations`, `devops telemetry freshness`) or a hook (`uv run pre-commit run <hook> --all-files`) in a scenario are MODIFIED. The requirements that describe a row, an option or a rule of `devops ci` are REMOVED.

## Impact

- Code: `src/devops_cli/commands/ci.py`, `src/devops_cli/ci/`, `src/devops_cli/models/ci.py`, `src/devops_cli/openspec/gate.py`, `src/devops_cli/openspec/overlap.py` and `src/devops_cli/core/dependency_audit.py` go. `test_cmd.py`, `telemetry.py`, `main.py`, the help, message and error catalogs, the constants, the settings and the instruments change.
- Tests: the tests of the deleted modules go, and the tests of the moved modules move to `tests/core/`, `tests/telemetry/` and `tests/docker/`.
- Workflows: `ci.yml` loses the job `Test Job Duration` and its schedule. `test-durations.yml` and `fail-to-pass.yml` call the moved commands.
- Dependencies: `filelock` leaves `pyproject.toml` and `uv.lock` as a direct dependency. `pytest-testmon` stays.
- Documents: the generated command reference loses `docs/commands/ci.md` and `devops ci`.
- A repository that calls `devops ci` in its own workflow or hook stops working. The homelab repository runs `devops ci freshness` in its Renovate CronJob and needs the new command after the merge.

## Feasibility

- The premise holds at the base commit. `git grep -n -E 'devops ci' -- .pre-commit-config.yaml Makefile` prints nothing, so no hook and no target calls the command, and `.pre-commit-config.yaml` holds the hooks `ruff-check`, `ruff-format`, `mypy`, `deptry`, `uv-lock-check`, `bandit-src`, `bandit-tests`, `uv-audit`, `osv-scanner`, `uv-check`, `docs-check`, `devcontainer-validate`, `kube-linter`, `kubeconform`, `actionlint`, `zizmor`, `hadolint`, `ast-grep-scan`, `openspec-validate` and `openspec-archived`.
- The Makefile holds `install`, `lint`, `test`, `test-bwrap`, `build` and `design-tokens`. The target `mutate` is new, and `make -n mutate MUTANTS='devops_cli.ai.personas.*'` prints `git init -q mutants` and `uv run mutmut run devops_cli.ai.personas.*`.
- `ci.yml` calls `make test SHARD=... SHARDS=6` and `make test-bwrap`, so no required check calls `devops ci`. Only the daily job `Test Job Duration` called `devops ci job-time`.
- The moved commands keep their tests. `tests/core/test_fail_to_pass.py`, `tests/core/test_test_durations.py` and `tests/telemetry/test_renovate_freshness.py` hold the cases of the old files, run through the new command paths.
- `uvx vulture src tests --min-confidence 60` on the base and on the branch shows that the change leaves one unused function, `requirement_length_problem` of `src/devops_cli/roadmap/stage/stage_change.py`, which the issue keeps. The other new findings are a command function, an `HTMLParser` hook and a test fixture, which vulture cannot see used.
- An open plan has a spec that this change cannot MODIFY: the change 7497 MODIFIES the requirement "A nightly Job runs the drift check as the App" of `repos-drift-alerts`, and the rule of `openspec/config.yaml` allows one change to MODIFY a requirement. That requirement keeps its text until the change 7497 archives.

## Existing Tool Considered

pre-commit (https://pre-commit.com, MIT, maintained) runs each static check as a hook, and GNU make runs the tests and the builds. Both are in use in the repository. `mutmut` (https://github.com/boxed/mutmut, BSD-3-Clause, maintained) is the mutation tool, and it runs through its own command line in the new target. The change builds no own code, and it removes the code that wrapped these tools. Cost of the removal in tokens and time: one change of about 200 files, and no new runtime.

## Dependencies

None.
