# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `config get --json`, `docs-audit`/`pages-health` manifests and ConfigMap modes, `devops_cli_docs_findings_total` emissions, and `push` webhook `DOCS_AUDIT` Jobs
  - Verification: `$ uv run pytest tests/commands/test_config_commands.py tests/commands/k8s/test_k8s_devops_stack.py tests/roadmap/test_finding_issues.py tests/server/test_server_docs_audit_push.py -q`
- [x] 1.2 Implement `--json`, `ServiceRow.DOCS_AUDIT`, push routing, finding counter, WorkflowTemplate, and CronWorkflows
  - Verification: `$ uv run pytest tests/commands/test_config_commands.py tests/commands/k8s/test_k8s_devops_stack.py tests/roadmap/test_finding_issues.py tests/server/test_server_docs_audit_push.py tests/github/test_job_token_permissions.py tests/telemetry/test_telemetry_instruments.py -q`

## 2. Documents

- [x] 2.1 Update `k8s/README.md`, `docs/ROUTINE_TASKS.md`, regenerate CLI/telemetry docs, archive OpenSpec change, and verify `make lint` and server dry-run
  - Verification: `$ make lint`
