# Proposal: #5155

## Why
Only `devops-cli` runs `devops docs check` on pull requests, and it skips prose style, link checking on other repositories, and stale generated pages on `main`. The other six service repositories have no documentation audit step. A broken link, lint defect, style defect, stale generated page, or undocumented command can reach `main` unseen.

## What Changes
Add `devops roadmap step docs-audit --repo <owner/repo>` on the step frame of `#5014`. Add `roadmap.docs_audit.mode` (`RowMode`, default `"plan"`) under `RoadmapConfig`. On a clone of `<owner/repo>`, run:
- `rumdl check --output-format json` across `docs/**/*.md` and root `*.md` (using the repository's own markdownlint or rumdl config when present, or the `#4899` `.rumdl.toml` config rules otherwise) and group link findings (`MD051`, `MD057`) separately from lint findings per page.
- `vale --output=JSON` across hand-written pages only (`hand_written_documents`), when `.vale.ini` exists in the clone.
- For clones that hold `src/devops_cli/`: `uv run devops docs check` (stale generated docs), `uv run devops docs generate --format json --output-dir <outside-tmp>` (generator entries with empty summary or description), and `uv run devops docs drift --format json` when `devops docs drift` exists.
- Reconcile one finding issue per `(check class, page or symbol)` through `finding_issues.py` when `mode == "on"` and `--confirm` is given.

## Capabilities

### New Capabilities
- `roadmap-docs-audit`: Daily documentation audit roadmap step that detects broken links, Markdown lint defects, prose style suggestions, stale generated pages, undocumented code entries, and optional doc drift, reconciling findings via the finding-issue module.

## Impact
- `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`: `DEFAULT_ROADMAP_DOCS_AUDIT_MODE`, `RoadmapDocsAuditConfig`, `RoadmapConfig.docs_audit`.
- `src/devops_cli/roadmap/steps/docs_audit.py`: Step orchestration, tool runners, parsers, and finding grouping.
- `src/devops_cli/commands/roadmap_step_docs_audit.py`, `src/devops_cli/commands/roadmap_step.py`, `src/devops_cli/lang/en/help.py`: CLI subcommand registration and help text.
- `tests/security/test_config_declarations.py`: Register `DEVOPS_CLI_ROADMAP_DOCS_AUDIT_MODE`.

## Feasibility
Confirmed against `origin/main` in `w-5155`: `#4899` (`.rumdl.toml` and pinned `rumdl 0.3.10`), `#5014` (`pages_health.py` step frame), `#5153` (`src/devops_cli/roadmap/finding_issues.py`), and `#5157` (`.vale.ini` and `vale 3.29.0`) are present on `origin/main`. `devops docs drift` does not yet exist in `src/devops_cli/commands/docs.py`, so probing `--help` before running it handles its absence cleanly.

## Existing Tool Considered
Reuses `rumdl` (`in-use`, `#4899`), `vale` (`in-use`, `#5157`), `devops docs check`, `devops docs generate --format json`, `devops docs drift` (when present), `hand_written_documents`, and `reconcile_finding_issues` (`#5153`). Custom code is limited to orchestration, JSON/line parsing, and grouping (~250 lines plus tests; estimated cost under 250k tokens).
