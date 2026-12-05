# Proposal: #8261

## Why

The stage plan rules in `openspec/config.yaml` and the stage coder prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` leave post-merge command checks unlabeled or labeled `Pending a person:`. After the owner decision of 2026-12-03 in `SECURITY.md` (`Agent Steps`), an agent runs every step that a command can do, with a review by a second agent, while a person keeps only the steps `SECURITY.md` leaves to a person (#8261).

## What Changes

1. Update the pending bullet guidance in `openspec/config.yaml` so checks that a named command can run after the merge use a plain bullet starting `Pending an agent:` (naming the command and the result the review agent posts in one comment), while `Pending a person:` remains for checks only a person can run.
2. Add the same `Pending an agent:` and `Pending a person:` rule to `src/devops_cli/ai/tasks/roadmap_stage_coder.md`.
3. Update `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` and its snapshot to verify both bullet prefixes and rules in `roadmap_stage_coder.md`.

## Capabilities

- `roadmap-stage/phases`

## Impact

- Config: `openspec/config.yaml`
- Prompt: `src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- Tests & snapshots: `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`, `tests/roadmap/stage/__snapshots__/test_roadmap_stage_agent_workspace.ambr`
- Related deferred work in #8609 is not touched here.

## Feasibility

Confirmed in the checkout: `openspec/config.yaml` holds `Pending a person:` for post-merge checks, and `src/devops_cli/ai/tasks/roadmap_stage_coder.md` holds the stage coder rules (tested via snapshot and prompt rules in `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`). Earlier issue references to `roadmap_stage_change.md` and `read_criteria` were removed in #8249, and `devops ci` was removed in #8578; `uv run openspec validate --strict` and `pytest` verify this change.

## Existing Tool Considered

No open tool parses or writes repository-specific `Pending an agent:` / `Pending a person:` plan bullets (`alternatives.verdict: none` in #8261; estimated cost to adjust the repository config, prompt, and tests is ~1,000 tokens to build, ~200 tokens to maintain, and ~30 minutes elapsed).
