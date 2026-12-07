# Proposal: #8959

## Why

When an item's body is edited after `stage` merged or staged its plan, `implement` selects and implements the stale OpenSpec plan without telling the agent that the issue text changed (`src/devops_cli/roadmap/implement/implement.py`, `src/devops_cli/roadmap/implement/implement_phases.py`). In addition, `implement.plan_summary` from the old staging commit overrides `## What Changes` when the revised proposal omits `## Summary`.

## What Changes

- Extract `plan_older_than_text(item)` in `src/devops_cli/roadmap/body_hash.py` (True when `stage.text_hash` differs from `body_hashes(item.body)[0]` and `review.text` does not match the current hash) and reuse it in `src/devops_cli/roadmap/steps/review_facts.py`.
- Call `plan_older_than_text` in `_Judge.judge` (`src/devops_cli/roadmap/implement/implement.py`), carry `plan_older: bool` on `ImplementTarget`, include the revise note in `render_implement_plan`, and surface the text-change reason in `devops roadmap explain` (`src/devops_cli/roadmap/explain.py`).
- Compute `plan_older` and `text_hash` in `prepare_implement`, store them on `ImplementState` and `AgentInput` (`src/devops_cli/roadmap/implement/implement_phases.py`), prepend the revise instruction in `_task` (`MESSAGES.roadmap.agent_task_revise_plan`), prefer the revised proposal (`## Summary`, then `## What Changes`) over `implement.plan_summary` in `_describe` when `plan_older` is true, and record the new `stage.text_hash` in `_publish_done`.
- Update `docs/roadmap/implement.md` and `openspec/specs/roadmap-implement-job/` specs.

## Capabilities

- `roadmap-implement-job/selection`: Detect stale plans via `stage.text_hash`, mark `ImplementTarget.plan_older`, and report it in plan output and `explain`.
- `roadmap-implement-job/agent`: Instruct the agent to revise the OpenSpec change folder to match the current item text before implementing when `plan_older` is set.
- `roadmap-implement-job/pull-request`: Derive delivery PR titles from the revised proposal's `## Summary` or `## What Changes` ahead of `implement.plan_summary` on marked runs.
- `roadmap-implement-job/record`: Record the run's `stage.text_hash` on publish for marked runs so review does not re-flag the revised text.

## Impact

- Ensures stale plans are revised before code changes and prevents PR titles from preserving rejected designs.

## Feasibility

- Checked `body_hash.py:444-458`, `review_facts.py:472-486`, `implement.py:331-422`, `implement_phases.py:429-495`, `729-745`, `905-918`, and `explain.py:170-198`: all hooks exist as described.

## Existing Tool Considered

Reuses `body_hashes` (`src/devops_cli/roadmap/body_hash.py`) and the recorded `stage.text_hash` and `review.text` keys; no external tool or extra workflow is needed.
