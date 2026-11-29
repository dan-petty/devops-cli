# Design

## Decisions
- **Attach style request in shared `build_agent` builders**: Enforce `with_style_request` inside `devops_cli.ai.client.factory.build_agent` (for `chat`, `investigate`, stage, alternatives, and any future callers) and in `devops_cli.roadmap.implement.implement_step.build_agent` (for implement-step runs). Calling `with_style_request` in both builders stops callers from omitting the rule.
- **Attach via `instructions` cleanly without duplicating**: Support `None`, `str`, and `Sequence` values passed as `instructions`, appending `with_style_request("")` once if not already present. Callers that only pass `system_prompt` (such as `devops ai chat`) still receive the style request in `instructions` while preserving `system_prompt` untouched.

## Rejected alternatives
- **Patch individual call sites (`chat`, `investigate`, `alternatives`)**: Rejected because new callers of `build_agent` could omit the style request again.
- **Pass via user prompts**: Rejected because agent instructions apply across all turns automatically.
