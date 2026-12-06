# Proposal: #8459

## Why
`RefinementProposal` accepts `fits_one_pr: false` with 0 or 1 `split_offs`, leaving items waiting on empty or one-part splits while `Needs splitting into {len(proposal.split_offs) or 2} items:` masks the empty list. Additionally, split waits are never refreshed before an agent files their parts, letting stale designs linger.

## What Changes
- Add `@model_validator(mode="after")` on `RefinementProposal` refusing `fits_one_pr: false` with fewer than 2 `split_offs`.
- Remove the `or 2` fallback when rendering `Fit`.
- Update `roadmap_refine_reply.md` to ask for at least 2 lines in `split_offs` when `fits_one_pr` is `false`.
- Update `docs/roadmap/refine.md` and the two split messages in `messages.py` to instruct the agent to run `devops roadmap refine --item <n> --confirm` before filing parts (and file nothing when `fits_one_pr` is `true`).
- Document the minimum split rule in `roadmap-refine/proposal`.

## Capabilities

### Modified Capabilities
- `roadmap-refine/proposal`: require at least 2 `split_offs` when `fits_one_pr` is `false` and show actual counts.

## Impact
- `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/ai/tasks/roadmap_refine_reply.md`, `src/devops_cli/lang/en/messages.py`, `docs/roadmap/refine.md`, `tests/roadmap/refine/test_roadmap_refine_proposal.py`.

## Feasibility
Confirmed in `refine.py`, `roadmap_refine_reply.md`, `messages.py`, and `docs/roadmap/refine.md`.

## Existing Tool Considered
`Pydantic` (`in-use` per alternatives check in #8459) covers the schema validator and retry loop; no external tool manages split refresh instructions (`none`).
