# Proposal: move the backlog run of the decision routine to #10270

## Why

PR #10263 delivered Part B of #9688: the weekly decision routine in `docs/ROUTINE_TASKS.md` and the Agent Steps bullet in `SECURITY.md`. It kept Part A, the one-time backlog run of the local memory notes, as `Pending an agent:` bullets of its archived `tasks.md`. The run needs a gate that prints `"public_allowed": true`, and `devops brain gate` prints `false` while `roadmap.brain.private_rules_path` names no file. Setting that path in the user `config.yaml` is a person step (AGENTS.md). So no agent can run the bullets, and `devops roadmap inbox` lists them as due agent work (`_due_plan_agent_entries` in `src/devops_cli/roadmap/inbox.py`) until a result comment exists on #9688.

Part A moved to its own item, #10270, with its blocker named. #9688 keeps Part B, which is delivered.

## What Changes

- The archived `proposal.md`, `design.md` and `tasks.md` of `2026-12-16-9688-brain-memory-notes-decisions` say that the backlog run moved to #10270, and keep no `Pending an agent:` bullet for it.
- The empty heading "Post-merge checks" of that `tasks.md` goes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The change edits the text of an archived change and no behavior.

## Impact

- Three files under `openspec/changes/archive/2026-12-16-9688-brain-memory-notes-decisions/`.
- The roadmap inbox no longer lists the two Part A bullets as agent work.
- No code, command, setting or manifest changes.

## Feasibility

The premise is confirmed by command output. `echo '<harmless text>' | uv run devops brain gate --stdin --origin workstation --json` prints `"public_allowed": false`. `_due_plan_agent_entries` reads each `Pending an agent:` bullet of an archived `tasks.md` within the retention window, and `_agent_lines` lists it unless the issue holds an agent result comment. Issue #10270 holds Part A with its blocker.

## Existing Tool Considered

No tool applies. The change edits three lines of text. It costs about 10k tokens and 20 minutes.
