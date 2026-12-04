# Proposal: #5046

## Why
Issue `#1151` and follow-up `#4827` removed multi-persona review stages and the `--all` review flag, so reviews run pre-analysis, payloads, group analysis, and consolidated reporting instead of persona loops and verification passes. Leftover code, docstrings, comments, `SkipJsonSchema` field annotations, `Persona:` UI labels, a stale `--all` suggestion in `corpus generate`, and present-tense persona review prose in `docs/SELF_IMPROVEMENT.md` still describe or expose the removed multi-persona pipeline.

## What Changes
- Remove unused `personas: list[str] | None = None` from `ReviewPipelineOrchestrator.generate_consolidated_report` in `src/devops_cli/ai/review/pipeline.py` and rewrite stale `persona review` / `persona pages` comments and docstrings.
- Update module docstrings and comments in `src/devops_cli/ai/review/profile.py`, `src/devops_cli/ai/review/adjudication.py`, `src/devops_cli/ai/review/exporter.py`, and `src/devops_cli/ai/review/history.py` to match the current pipeline stages while keeping `#4830` single-persona lens telemetry and `persona` read aliases for saved findings.
- Remove unused `SkipJsonSchema` annotations and persona-agent schema comments from `Finding` and `ReviewResult` in `src/devops_cli/ai/review_schema.py`.
- Remove unused `render_review_result` and `render_review_raw` helpers from `src/devops_cli/output/formatters/panels.py` and their re-exports in `src/devops_cli/output/`, and update `tests/ai/review/test_review_runner.py`.
- Replace `"Persona:"` / `persona_title` badge rendering and `"Persona"` table header in `src/devops_cli/commands/review.py` with `"Producer:"` / `"Producer"` backed by `producer`, and remove `--all` from the `corpus generate` follow-up hint.
- Rewrite present-tense multi-persona review prose in `docs/SELF_IMPROVEMENT.md` while keeping calibration records, A/B benchmark protocols, interactive chat personas (`devops ai chat`), and `#4831`.

## Capabilities
- `review-persona-cleanup`: Ensure review modules, schemas, CLI output, formatters, and self-improvement documentation contain no stale multi-persona review stage artifacts.

## Impact
- Code and tests: `src/devops_cli/ai/review/*`, `src/devops_cli/ai/review_schema.py`, `src/devops_cli/commands/review.py`, `src/devops_cli/output/*`, `tests/review/test_no_persona_leftovers.py`, `tests/ai/review/test_review_runner.py`.
- Documentation: `docs/SELF_IMPROVEMENT.md`.
- Backward compatibility: saved findings using `persona` continue to deserialize via `AliasChoices("producer", "persona")` and expose `.persona`.

## Feasibility
- Confirmed against live code in `src/devops_cli/ai/review/pipeline.py` (`generate_consolidated_report` still accepts unused `personas`), `profile.py` (line 3 docstring), `adjudication.py` (line 13 docstring), `exporter.py`, `history.py`, `review_schema.py` (`SkipJsonSchema` on 23 fields), `output/formatters/panels.py` (`render_review_result` / `render_review_raw`), `commands/review.py` (`Persona:` / `"Persona"` / `--all`), and `docs/SELF_IMPROVEMENT.md`.
- Confirmed `#4827` is closed and `#4830` (`04778673d`) added single-persona lens fields in `profile.py` (`lens`, `lens_rule`) that remain active.

## Existing Tool Considered
- Standard `rg`, Python `ast`/reflection inspection, and `pytest` cover this cleanup and verification without external tools. Building targeted tests directly avoids maintaining custom AST lint plugins for one-off legacy text removal.
