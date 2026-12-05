# Design

See `proposal.md` - Why for the motivation. The requirements are in `specs/`.

## Context

`devops ci` ran 20 rows: the Python version, the tests, the coverage, ruff, mypy, the audits, bandit, actionlint, zizmor, the docs, the devcontainer, OpenSpec, the lockfile and others. Each row but a few already has a hook in `.pre-commit-config.yaml` or a target in the `Makefile` (#8041, #8127). Three subcommands do work that no hook or target does: `durations`, `fail-to-pass` and `freshness`. One, `mutate`, wraps a tool that has its own command line. One, `job-time`, runs only in the daily job of `ci.yml`.

The stage job of the Service reads the run times of a CI job through `check_job_time`, and the incident code reads `raise_incident_alarm`. Both lived in `src/devops_cli/ci/job_time.py`, so the deletion of the package needs a new home for them first.

## Goals / Non-Goals

**Goals:**

- No `devops ci` command, no `devops_cli.ci` package and no text that names them.
- `devops test durations`, `devops test fail-to-pass` and `devops telemetry freshness` keep the options, the output and the exit codes of the commands that they replace.
- `make mutate MUTANTS='<glob>'` starts mutmut over the matching functions.
- A repository with no Makefile or no standard target gets a warning, never a failure.

**Non-Goals:**

- No new check. A rule that no standard tool expresses is dropped, and the proposal lists it.
- No replacement of the alarm of `job-time`: #7513 owns it.
- No change of the Renovate CronJob in the homelab repository: a person changes its command after the merge.

## Decisions

- **Move, then delete**: the three commands that do their own work move to the groups that name their subject: `test` for the test record and the replay, `telemetry` for the freshness gauges. The modules move with `git mv`, so the history follows (`src/devops_cli/core/fail_to_pass.py`, `src/devops_cli/core/test_durations.py`, `src/devops_cli/core/changed_tests.py`, `src/devops_cli/telemetry/renovate_freshness.py`).
- **Messages move with the commands**: the fields `fail_to_pass_*` and `durations_*` join `TestMessages`, and `not_in_work_tree` joins `RepoMessages`. `HELP.ci`, `MESSAGES.ci` and `ERRORS.ci` go, and nine fields that no code read go with them.
- **`mutate` is a make target**: `git init -q mutants` gives mutmut the repository that its trampolines need, and `uv run mutmut run $(MUTANTS)` runs the tool through its own command line. The report of surviving mutants that the old subcommand printed goes: `mutmut results` prints it.
- **`job-time` goes with its job**: the daily job and its `schedule` trigger go. Each other job of `ci.yml` kept `github.event_name != 'schedule'` only to skip that run, so the condition goes too.
- **The template names no devops-cli command**: the `AGENTS.md` that `devops ai agents` writes is for another project, which does not hold the tool. Rule 5 names `pre-commit run --all-files` and the make targets, and says that a missing Makefile or target is a warning.
- **The roadmap runner names hooks and targets**: `runner_tools.py` maps each program to `hook:<id>`, `make:<target>`, `gate:<job>`, `test:<marker>` or `job` in place of `ci:<row>`.
- **Specs**: a requirement that describes a deleted row, option or rule is REMOVED, and a requirement that names a moved command or a replaced check in a scenario is MODIFIED with the new command. A capability whose every requirement goes is retired with `retire_capabilities`.

## Rejected alternatives

- **Keep `devops ci` as a thin wrapper that calls pre-commit and make**: rejected. The owner decided on 2026-12-01 that pre-commit and make are the runners, and `git grep -n 'devops ci' -- .pre-commit-config.yaml Makefile` prints nothing, so a wrapper has no caller in the repository. The command is 3,096 lines at the base (`git show HEAD:src/devops_cli/commands/ci.py | wc -l`), and a wrapper would keep its help, its messages and its tests for a second way to run one hook.
- **Keep the gate-slot admission as a pytest plugin**: rejected. It exists to queue `devops ci` runs of several agents on one host (`src/devops_cli/ci/gate_slots.py`, `DEVOPS_CLI_CI_GATE_SLOTS`), and it needed a `pytest_xdist_auto_num_workers` hook in `tests/conftest.py` and the dependency `filelock` for that one use. No standard tool does it, and the owner asks for the standard runners only.
- **Move `job-time` to `devops test job-time`**: rejected. Its only caller was the daily job, and #7513 replaces the alarm. The stage premise needs only the read of the run times, which `check_job_time` keeps.
- **Rename the `ci-*` capabilities**: rejected. A rename needs a RENAMED entry for each requirement, and the capability name is a stable key that the archive and the ADRs cite.
