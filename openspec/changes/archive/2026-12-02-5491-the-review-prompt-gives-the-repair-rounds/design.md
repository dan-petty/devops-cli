# Design

## Decisions

- **Use `{{verify_repair_rounds}}` and `{{verify_repair_rounds_ceiling}}` in `_CALL_BUDGET_PLACEHOLDERS`**: Reuses the existing `with_call_budget` render path (`src/devops_cli/roadmap/stage/stage_tools.py:103-117`) that `agent_instructions` already calls (`src/devops_cli/roadmap/stage/stage_verify.py:598`).
- **State the extra-round ceiling directly after the base count**: Keeps the base repair rounds and the conditional ceiling (`One more round can follow while a review fixes more findings than it adds, up to {{verify_repair_rounds_ceiling}} repair rounds in total.`) together in one sentence.

## Rejected alternatives

- **Remove the round count from the prompt**: Loses guidance for the review model on how many repair iterations exist.
- **Render only `verify_repair_rounds` without the ceiling**: Understates the maximum when extra rounds follow after progress.
- **Hardcode another number**: Breaks whenever `roadmap.stage.verify_repair_rounds` changes in configuration.
