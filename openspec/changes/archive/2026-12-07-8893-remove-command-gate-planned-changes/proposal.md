# Proposal: #8893

## Why
`docs/guidelines/agentic-jobs.md` and `docs/ROADMAP_WORKFLOW.md` still name the command gate (issues `#5199` and `#5241`, both closed as not planned) and keep the stale `Planned changes` table (issue `#2867`, closed as not planned). Agent jobs run inside a container sandbox instead of an allowlist command gate.

## What Changes
- Update rule `AW-G1` in `docs/guidelines/agentic-jobs.md` from `Command gate` to `Sandbox`, and remove `the command gate` from rule `AW-T6`.
- Point the `AW-G1` row of `docs/ROADMAP_WORKFLOW.md` to `CONTEXT.md` (Runner) and `docs/CLUSTER.md#runner-jobs`, removing `#5199`, `#5241`, and the `Planned changes` section.

## Capabilities
- `docs`: Remove command gate references and stale planned-changes table from workflow documents.

## Impact
- `docs/guidelines/agentic-jobs.md`
- `docs/ROADMAP_WORKFLOW.md`

## Feasibility
Confirmed via `rg -n -i 'command gate' docs/`, `docs/guidelines/agentic-jobs.md:237,251`, and `docs/ROADMAP_WORKFLOW.md:409,419-425`, with issues `#5199`, `#5241`, and `#2867` verified closed on GitHub.

## Existing Tool Considered
Document edit only; no tool or code addition applies.
