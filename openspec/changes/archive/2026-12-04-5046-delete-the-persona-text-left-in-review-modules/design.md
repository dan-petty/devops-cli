# Design

## Decisions
- Keep `#4830` single-persona lens telemetry in `src/devops_cli/ai/review/profile.py` (`persona_lens` / `lens`, `lens_rule`, `ReviewProfile` fields, and lens rule table), because commit `04778673d` intentionally introduced lens selection after the multi-persona removal.
- Keep backward-compatible deserialization aliases (`AliasChoices("producer", "persona")` and the `@property def persona` helper in `exporter.py` and `history.py`) so historical `findings.json` and review exports remain readable without migration.
- Replace user-facing `"Persona:"` badge and `"Persona"` column labels in `src/devops_cli/commands/review.py` with `"Producer:"` and `"Producer"` reading `getattr(f, "producer", "")` (falling back to `persona_title` or `persona` if present on legacy objects) so table and panel output consistently surface who produced a finding.
- Unwrap all `SkipJsonSchema[...]` annotations in `src/devops_cli/ai/review_schema.py` because neither callers nor tests generate persona-agent reply JSON schemas from `Finding` or `ReviewResult` (`grep` confirms zero `model_json_schema` calls).

## Rejected alternatives
- Removing `lens` / `lens_rule` or `AliasChoices("producer", "persona")` was rejected because `#4830` actively depends on lens telemetry and exported historical findings use the `persona` key.
- Leaving `render_review_result` and `render_review_raw` deprecated in `panels.py` was rejected because `#5046` explicitly targets deleting dead persona rendering helpers and no production code uses them.
