# review-persona-cleanup Specification

## Purpose
Ensure review modules, Pydantic schemas, formatter exports, CLI panels/hints, and self-improvement documentation reflect the unified single-pass review pipeline with no leftover multi-persona stage code or text.

## ADDED Requirements

### Requirement: Review modules remove leftover multi-persona stage code and docstrings
`ReviewPipelineOrchestrator.generate_consolidated_report` SHALL NOT accept a `personas` parameter, `src/devops_cli/output/formatters/panels.py` SHALL NOT expose `render_review_result` or `render_review_raw`, `src/devops_cli/ai/review_schema.py` SHALL NOT wrap `Finding` or `ReviewResult` fields in `SkipJsonSchema`, and docstrings/comments in `pipeline.py`, `profile.py`, `adjudication.py`, `exporter.py`, `history.py`, and `review_schema.py` SHALL describe the current pre-analysis, payloads, group analysis, and report stages without claiming active multi-persona review or verification loops.

#### Scenario: Inspecting review APIs and schemas after cleanup
- **WHEN** tests inspect `ReviewPipelineOrchestrator.generate_consolidated_report`, `panels`, `profile.__doc__`, `adjudication`, `Finding`, and `ReviewResult`
- **THEN** none of the removed multi-persona parameters, helpers, `SkipJsonSchema` annotations, or stale stage descriptions are present, while `#4830` lens fields and `persona` deserialization aliases continue to work

### Requirement: Review CLI output and corpus hints use producer labels without removed flags
`_build_finding_panel_lines` and finding tables in `src/devops_cli/commands/review.py` SHALL display `Producer:` / `Producer` instead of `Persona:` / `Persona`, and `corpus generate` SHALL suggest `devops review path <dir>` without `--all`.

#### Scenario: Rendering a finding panel and generating a corpus command
- **WHEN** `_build_finding_panel_lines` formats a finding with `producer="security"` and `corpus generate` prints its review hint
- **THEN** the panel displays `Producer:` without `Persona:` and the suggested command omits `--all`
