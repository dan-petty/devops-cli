## ADDED Requirements

### Requirement: The job that runs the check holds promtool on PATH

The job `fail-to-pass` of `.github/workflows/fail-to-pass.yml` SHALL copy `promtool` from the devtools image with `.github/actions/devtools-commands`, and SHALL add the directory that the action outputs to `PATH` in the step after it, before the step `Replay changed tests against base`. It SHALL name no version of its own and SHALL run no download.

#### Scenario: The workflow checks pass

- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files` and `uv run pre-commit run zizmor --hook-stage manual --all-files` on the branch
- **THEN** the command exits 0 and reports no finding for `.github/workflows/fail-to-pass.yml`

#### Scenario: A fix whose only proof is a promtool rule case

- **WHEN** a fix pull request changes a case of `tests/fixtures/prometheus_rules/` and a line under `src/` that the `paths` filter matches, after the merge of this change
- **THEN** the log of the job `Fail-to-Pass Check` holds no `promtool is not installed` line, and the job passes
