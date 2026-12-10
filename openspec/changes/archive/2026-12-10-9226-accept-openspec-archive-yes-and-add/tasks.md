# Tasks

## 1. Archive accepts `--yes` and its help names the upstream call

Kind: behavior. Reads: `src/devops_cli/commands/openspec.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/openspec/archive.py`, `tests/openspec/test_openspec_archive.py`. Changes: `src/devops_cli/commands/openspec.py`, `src/devops_cli/lang/en/help.py`, `tests/openspec/test_openspec_archive.py`, `docs/commands/openspec.md`, `docs/CLI_REFERENCE.md`.

- [x] 1.1 The tests `test_archive_accepts_yes` and `test_archive_help_names_the_upstream_call_without_the_yes_form` in `tests/openspec/test_openspec_archive.py` fail first: the first runs `devops openspec archive <change> --yes` over the `archive-adds-a-spec` tree and holds that the recorded `openspec` call is `("archive", <change>, "--yes")` and that the output holds `Archived`, and it holds that `devops openspec archive <change> -y --dry-run` exits 0 and prints the planned `openspec archive <change> --yes`; the second holds that `devops openspec archive --help` prints `-y, --yes`, a line that says the command always passes `--yes` upstream and that the option changes nothing, the text `with no prompt`, and no `openspec archive <change> --yes`.
  - Verification: `$ uv run pytest -n 4 tests/openspec/test_openspec_archive.py -k 'archive_accepts_yes or archive_help'`
- [x] 1.2 `archive` in `src/devops_cli/commands/openspec.py` declares `-y/--yes` with a `# NOTE (Design Justification - ADR 0037)` comment above it, `HELP.openspec.archive_yes` says that the command always passes `--yes` to upstream `openspec archive` and that the option changes nothing, and `HELP.openspec.archive` names the upstream call as `openspec archive`, with no prompt, and no longer holds `openspec archive <change> --yes`.
  - Verification: `$ uv run pytest -n 4 tests/openspec/test_openspec_archive.py`
- [x] 1.3 The command pages and the command matrix are regenerated from the new help.
  - Verification: `$ uv run devops docs check`

## 2. Usage hints for the deleted plan commands and the Prometheus output flags

Kind: behavior. Reads: `src/devops_cli/core/usage_hints.yaml`, `src/devops_cli/core/usage_hints.py`, `tests/core/test_usage_hints.py`. Changes: `src/devops_cli/core/usage_hints.yaml`, `tests/core/test_usage_hints.py`.

- [x] 2.1 The tests `test_roadmap_plan_check_hints` and `test_prometheus_output_flag_hints` in `tests/core/test_usage_hints.py` fail first: each runs its commands through the `cli` fixture, holds the exit code 2, and holds the hint text after Click's error box.
  - Verification: `$ uv run pytest -n 4 tests/core/test_usage_hints.py -k 'plan_check or prometheus_output'`
- [x] 2.2 `src/devops_cli/core/usage_hints.yaml` holds the three `by_design` rows on `roadmap` for `plan-check`, `plan-recheck` and `check-plan`, whose hint says that the command was removed (#8364) and that a plan passes when `devops openspec validate <change> --strict` passes, and the four `other_name` rows on `prometheus query` and `prometheus query-range` for `-o` and `--output`, whose hint names `-f json` or `--json`. The hint text of a removed name holds no backticked `devops` command for it.
  - Verification: `$ uv run pytest -n 4 tests/core/test_usage_hints.py`

## Workflow follow-up

- The implement prompt `src/devops_cli/ai/tasks/roadmap_implement.md:15` keeps `openspec archive <change> --yes`, because `openspec/specs/roadmap-implement-job/agent/spec.md:20-25` requires a project-neutral prompt, and the accepted `--yes` removes the failure that the mixed form caused. No follow-up issue: a later item that reverses the neutral prompt of #8040 is an owner decision.
- Pending an agent: run the Prometheus query `sum(max_over_time(devops_cli_usage_error_total{command_path="openspec archive",kind="unknown_option"}[7d]))` no earlier than 7 days after the release and no later than 14 days after it, and post its value in one comment on #9226; the review passes when the value is 0.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
