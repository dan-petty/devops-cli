# Tasks

## 1. The weekly run takes its repository from service.repos

- [x] 1.1 Write the failing tests in `tests/commands/test_roadmap_brain.py`, beside `test_brain_without_repo_outside_a_checkout_exits_1`: a run of `devops roadmap brain weekly --confirm` after `monkeypatch.chdir(tmp_path)` with `DEVOPS_CLI_SERVICE_REPOS` at `["acme/one", "acme/two"]` and `brain_weekly.run_weekly` replaced by a recorder, which asserts that the recorder receives `acme/one` (this test exits 1 on the code before the change); the same run with `DEVOPS_CLI_SERVICE_REPOS` at `[]`, which asserts exit 1 and that the error output holds `--repo` and `service.repos` (this test fails before the change because the output names no `service.repos`); and a run with `--repo acme/explicit` and `DEVOPS_CLI_SERVICE_REPOS` at `["acme/setting"]`, which asserts that the recorder receives `acme/explicit`. The recorder returns a report whose `mode` is `plan` and whose `aggregate.signals`, `improve.planned` and `improve.filed` are empty.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py -k weekly`

- [x] 1.2 Add the keyword `setting: bool = False` to `_target` in `src/devops_cli/commands/roadmap_shared.py` as decision 1 of design.md writes it: when `--repo` and the checkout origin name no repository and `setting` is true, the target is `incident_repository(None)` of `src/devops_cli/roadmap/steps/incident.py`; the message in that case is `Cannot resolve the repository; pass --repo owner/name or set service.repos.` as `src/devops_cli/commands/roadmap_step_incident.py:55` writes it, and the message of the other callers stays as it is. Call `_target(repo, setting=True)` in `brain_weekly_cmd` at `src/devops_cli/commands/roadmap_brain.py:324`. Update the `_target` stub of `test_weekly_cli_commands_and_branch_coverage` in `tests/roadmap/test_brain_weekly.py:336` to accept the keyword.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py tests/roadmap/test_brain_weekly.py`

- [x] 1.3 Regenerate the generated documentation for the changed message under `src/devops_cli/commands/`, and commit any changed document.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. Workflow follow-up

- Pending an agent: after the release, read the newest Workflow of the CronWorkflow with `kubectl -n devops get workflows.argoproj.io -l workflows.argoproj.io/cron-workflow=brain-weekly -o json` no earlier than 5 minutes after the first Sunday at 22:30 UTC after the release, then read its pod log with `kubectl -n devops logs <pod>`; post in one comment on #11967 that `status.phase` is `Succeeded` and the log holds the `brain weekly:` line with `mode=plan`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
