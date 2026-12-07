# Design

## Decisions
- Replace `AW-G1 Command gate` in `docs/guidelines/agentic-jobs.md` with `AW-G1 Sandbox` describing the container isolation boundary rather than an allowlist.
- Remove the `Planned changes` section from `docs/ROADMAP_WORKFLOW.md` because GitHub issues track planned work and static tables go stale on issue close.

## Rejected alternatives
- Implementing a command gate allowlist: conflicts with owner decision removing the command gate allowlist (`#7031`, `#5199`, `#5241`).
- Keeping an empty `Planned changes` table: requires tracking-only commits when issues close (`AGENTS.md` rule 8).
