# Tasks: #5155

- [x] 1.1 Write failing unit tests in `tests/roadmap/steps/test_roadmap_step_docs_audit.py` and CLI tests in `tests/commands/test_roadmap_step_docs_audit.py` covering settings, all check classes, grouping, plan/on/dry-run modes, Vale hand-written filtering, repo rumdl config discovery, devops-cli gating, and drift probe.
- [x] 1.2 Add `DEFAULT_ROADMAP_DOCS_AUDIT_MODE` and `RoadmapDocsAuditConfig` in `defaults.py`/`settings.py`, and register `DEVOPS_CLI_ROADMAP_DOCS_AUDIT_MODE` in `tests/security/test_config_declarations.py`.
- [x] 1.3 Implement `src/devops_cli/roadmap/steps/docs_audit.py` with `dry_run_docs_audit`, `run_docs_audit`, and small single-purpose helpers for rumdl, vale, docs check, docs generate JSON inspection, conditional drift probe, and finding-issue reconciliation.
- [x] 1.4 Register `docs-audit` in `src/devops_cli/commands/roadmap_step_docs_audit.py`, `src/devops_cli/commands/roadmap_step.py`, and `src/devops_cli/lang/en/help.py`; regenerate CLI docs (`uv run devops docs generate`) and verify `make lint` and targeted pytest suites pass.
