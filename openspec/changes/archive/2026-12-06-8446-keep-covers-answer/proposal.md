# Proposal: #8446

## Why

`covers_question` currently drops any person reply written before the latest alternatives comment. When the alternatives check changes from `covers` to another verdict and back to `covers` for the same tool, refine loses the person's prior answer and decides the question without it.

## What Changes

- Keep person replies across later alternatives comments in `covers_question` while every alternatives comment after the reply and the current check name the same tool.
- Ignore comments from registered roadmap jobs, bots, or `actor` on the item itself as well as on a linked frame item.
- Document the same-tool rule in `CoversQuestion` and `docs/roadmap/alternatives.md`.

## Capabilities

### Modified Capabilities

- `roadmap-refine/alternatives`: Preserve person replies to a `covers` question across later alternatives comments that name the same tool, discard replies when a later comment or current check names another tool, and ignore job, bot, or `actor` replies.

## Impact

- Code: `src/devops_cli/roadmap/refine/refine.py` (`CoversQuestion`, `covers_question`, helper to extract the tool named in an alternatives comment).
- Docs: `docs/roadmap/alternatives.md`.
- Tests: `tests/roadmap/refine/test_roadmap_refine_covers_check.py`.

## Feasibility

Confirmed in `src/devops_cli/roadmap/refine/refine.py` (`CoversQuestion`, `covers_question`), `src/devops_cli/roadmap/alternatives.py` (`_result_before`), `src/devops_cli/lang/en/messages.py` (`alternatives_comment_changed`), and `docs/roadmap/alternatives.md`.

## Existing Tool Considered

The alternatives check in `#8446` recorded `none` (Tool: none found). This is project-specific logic in `covers_question` that parses `Before this check: <verdict>, tool <url>` and compares it to `check.tool`; no external tool applies. Build cost: ~20k tokens and ~2 hours.
