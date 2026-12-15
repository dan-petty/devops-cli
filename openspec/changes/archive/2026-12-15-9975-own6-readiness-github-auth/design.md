# Design

## Decisions
- Pass `isolate_env=False` in `_evaluate_command_row` because OWN-6 is the only runnable command row and runs a trusted `devops-cli` template (`devops repos onboard <owner>/<name> --plan`), matching `#9956`'s decision in `due.py`.

## Rejected alternatives
- Forwarding only a single env var allowlist: rejected because `devops repos onboard` needs the full GitHub App credential set (`DEVOPS_CLI_SERVICE_GITHUB_APP_*` and `DEVOPS_CLI_CONFIG`), matching `due.py` and `service_rows.py`.
