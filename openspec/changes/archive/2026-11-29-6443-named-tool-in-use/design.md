# Design

## Decisions
- Put `item_names_tool(title, body, tool_url, *tool_names)` in `src/devops_cli/roadmap/alternatives.py` and import it in `src/devops_cli/roadmap/refine/refine.py` so check validation and refine share one matching rule.
- Write `reply.tool_name` in both the rendered `Tool:` line (`tool_name or tool.name`) and `AlternativesRecordKey.TOOL_NAME` when present (or clear it if previously recorded).
- Parse the `Tool:` line prefix from `RecordedCheck.block` as a fallback in `refine.py` alongside `AlternativesRecordKey.TOOL_NAME` so existing recorded `covers` blocks benefit without re-running checks when the block holds `tool_name`.

## Rejected alternatives
- Changing `_verdict_of` only: existing recorded `covers` checks would keep blocking refine on a person question.
- Matching on full `body` instead of `_person_text(body)`: comments/job blocks already name the tool.
