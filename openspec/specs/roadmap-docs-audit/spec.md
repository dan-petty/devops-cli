# roadmap-docs-audit Specification

## Purpose

Define the `devops roadmap step docs-audit` command, settings, check execution rules, and finding-issue grouping for repository documentation audits (#5155).

## Requirements

### Requirement: Docs-audit step command and setting
The CLI SHALL provide `devops roadmap step docs-audit --repo <owner/repo>` writing one JSON line, and `roadmap.docs_audit.mode` SHALL have type `RowMode` with default `plan`.

#### Scenario: Step runs and respects mode setting
- **WHEN** `devops roadmap step docs-audit --repo example/project` runs on a clone with doubled subprocess outputs.
- **THEN** The command exits 0 and prints a single JSON object containing `groups` and `mode`.

### Requirement: Per-class per-page finding groups
The step SHALL group broken links (`MD051`/`MD057`), Markdown lint defects, prose style defects, stale generated pages, code entries with no doc, and optional drift findings into one `FindingIssueGroup` per check class and page or symbol, reconciling through `finding_issues.py`.

#### Scenario: Mode plan writes nothing while mode on reconciles issues
- **WHEN** `run_docs_audit` runs with `mode="plan"` vs `mode="on"` and `confirm=True` on defects.
- **THEN** `mode="plan"` triggers zero issue writes and zero file writes in the clone, while `mode="on"` creates or updates issues through `finding_issues.py`.

### Requirement: Conditional checks and repository configuration precedence
The step SHALL check `docs/**/*.md` and root `*.md` unless `layout` globs exist on the profile, omit `--config` when the clone holds a rumdl/markdownlint config, restrict Vale to `hand-written` documents when `.vale.ini` exists, run `docs check` / `docs generate` / `docs drift` only when `src/devops_cli/` exists, and skip `docs drift` when the command is absent.

#### Scenario: Repository with no docs or without devops-cli exits cleanly
- **WHEN** A clone has no Markdown files or lacks `src/devops_cli/` or `devops docs drift` *(example)*.
- **THEN** No error is raised for missing optional checks and unsupported checks produce zero finding groups.
