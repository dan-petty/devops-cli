## ADDED Requirements

### Requirement: Docs-audit honors rumdl exclusions for frozen ADRs and archived docs
`docs-audit` SHALL exclude frozen numbered ADRs (`docs/adr/NNNN-*.md`), `openspec/changes/`, `docs/agent/archive/`, `tests/fixtures/`, `node_modules/`, and repository `exclude` entries from `.rumdl.toml`, `pyproject.toml`, and general `.pre-commit-config.yaml` `rumdl-check` hooks before invoking `rumdl` and when grouping `rumdl` findings.

#### Scenario: Excluded frozen ADR and archived docs emit zero links or markdown-lint findings
- **WHEN** `run_docs_audit` audits a repository holding `docs/adr/0010-openspec.md`, `docs/agent/archive/old.md`, a `.rumdl.toml`-excluded file, and `docs/guide.md`
- **THEN** `rumdl` receives only `docs/guide.md` and only findings for `docs/guide.md` are grouped
