# Proposal: #5158

## Why

The `docs-audit` step (`src/devops_cli/roadmap/steps/docs_audit.py`) audits links, Markdown lint, prose style, stale generated docs, and undocumented schema items, but does not verify claims in OpenSpec specs, accepted ADRs, READMEs, or guides against the repository tree, CLI command tree, and source files.

## What Changes

- Add deterministic claims auditing in `src/devops_cli/roadmap/steps/docs_audit_claims.py` and call `collect_claim_groups` from `_collect_groups` in `src/devops_cli/roadmap/steps/docs_audit.py`.
- Export `inline_code_spans` from `src/devops_cli/docs/path_collector.py` and reuse `collect_markdown_argv_references`, `describe_unresolved_references`, `list_repo_files`, and `explicit_classes`.
- Classify missing spec (`openspec/specs/**/spec.md`) and accepted ADR (`docs/adr/[0-9]*.md`) claims as `feat` (`FindingKind.FEAT`, `FindingCategory.MISSING_FUNCTIONALITY`) offering both implementation and spec/ADR delta fixes, and guide/README claims as `docs` (`FindingKind.DOCS`, `FindingCategory.STALE_DOCS`).
- Add unit tests for every requirement and scenario in `tests/roadmap/steps/test_roadmap_step_docs_audit.py`.

## Capabilities

- `docs-audit-claims`: Deterministic audit of documented command, path, and identifier claims across OpenSpec specs, accepted ADRs, READMEs, and guides.

## Impact

- `docs-audit` emits `claims` `FindingIssueGroup` items for missing claims while prose-only lines produce zero findings and `--dry-run` performs zero network or subprocess calls.

## Feasibility

Verified against `src/devops_cli/roadmap/steps/docs_audit.py`, `src/devops_cli/docs/path_collector.py`, `src/devops_cli/docs/markdown_argv_collector.py`, `src/devops_cli/core/repo.py`, and existing `test_roadmap_step_docs_audit.py` fixtures.

## Existing Tool Considered

Reuses `markdown_argv_collector` (`resolve_devops_argv`), `path_collector.inline_code_spans`, and `list_repo_files`. `lycheeverse/lychee` resolves Markdown links only and does not validate code-span commands, paths, or source identifiers.
