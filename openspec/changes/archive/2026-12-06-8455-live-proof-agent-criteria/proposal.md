# Proposal: #8455

## Why
Refine turns post-release live proofs into `Pending a person after the merge` or defers them as new items that fail with `cannot_build`. As a result, Prometheus (30d), Loki (30d), and Tempo (7d) retention windows expire before an agent runs the proof, and no inbox class tracks `agent` items or due `Pending an agent:` plan bullets.

## What Changes
- Split post-merge criteria via a shared helper (`src/devops_cli/roadmap/post_merge_step.py`) used by both `refine.py` and `resolve_answer.py`: keep `Pending a person after the merge` for owner-only steps and generate `Pending an agent after the release` for live proofs/reads with command, earliest start, and retention-based latest start.
- Extend `CannotBuild` with optional `agent_command` and add `NextStep.AGENT` (`refine.agent_command`, `refine.agent_latest_start`) without setting `refine.cannot_build`.
- Add `InboxKind.AGENT` (`agent`) to `inbox_kind.py` and `inbox.py`, listing open `refine.next_step=agent` items and archived plans within 30 days holding `Pending an agent:` without `<!-- devops-roadmap-agent-result -->` (reading comments only for those matched plans).
- Update prompts (`roadmap_refine_reply.md`, `roadmap_refine_proposal.md`), docs (`docs/roadmap/refine.md`, `docs/roadmap/inbox.md`, `docs/roadmap/job-success.md`, regenerated `docs/commands/roadmap.md`), and `CONST_ROADMAP_REFINE_RULES_SINCE`.

## Capabilities

### Modified Capabilities
- `roadmap-refine/waits`: live-proof criterion routing and `agent` one-command next step.
- `roadmap-inbox`: `agent` inbox class for open `agent` items and due `Pending an agent:` plan bullets.

## Impact
- Affected code: `src/devops_cli/roadmap/post_merge_step.py`, `refine.py`, `resolve_answer.py`, `inbox_kind.py`, `inbox.py`, `commands/roadmap_items.py`, `stores/store.py`, `job_result.py`, `constants.py`, `messages.py`.
- Affected prompts/docs: `roadmap_refine_reply.md`, `roadmap_refine_proposal.md`, `docs/roadmap/refine.md`, `docs/roadmap/inbox.md`, `docs/roadmap/job-success.md`, `docs/commands/roadmap.md`.

## Feasibility
Confirmed in `refine.py`, `resolve_answer.py`, `inbox.py`, `plan_read.py`, `openspec/config.yaml`, and `store.py`.

## Existing Tool Considered
None found; `alternatives.verdict` in #8455 is `none`, as the criterion, `agent` next step, and `agent` inbox class belong to this project's roadmap format. Building the change costs about 25,000 tokens and 6 hours to build, keep, and fix it. The change deletes the duplicated post-merge constants and heuristics in `src/devops_cli/roadmap/refine/refine.py` (`_POST_MERGE_CRITERION_NAME`, `_POST_MERGE_*`, `_POST_RELEASE_*`) and `src/devops_cli/roadmap/resolve_answer.py` (`_PERSON_STEP_PREFIX`, `_POST_MERGE_CRITERION`).
