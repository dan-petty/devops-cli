# Proposal

## Why

Issue #12370: `devops roadmap inbox --kind agent` lists a `Pending an agent:` bullet for 30 days,
also after an agent did the check as the bullet says.
The inbox drops the bullet only when a comment on the issue holds
`<!-- devops-roadmap-agent-result -->` (`src/devops_cli/roadmap/inbox.py`, which reads
`CONST_ROADMAP_AGENT_RESULT_MARKER` of `src/devops_cli/config/constants.py`).

No planner text names that marker, so the bullet that the planner writes does not ask the
follow-up agent to post it. The task rule for `Pending an agent:` in `openspec/config.yaml` and the
two rule lines of `src/devops_cli/ai/tasks/roadmap_stage_coder.md` name the command and the result
comment, not the marker. Only the inbox output names the marker, and the agent that reads the plan
does not see that output.

Related: #12369, open, changes how the inbox reads comments for the same marker. That item does
not change the planner text, and this item does not change the inbox.

## What Changes

- State the literal marker `<!-- devops-roadmap-agent-result -->` in the task rule for the
  `Pending an agent:` bullet of `openspec/config.yaml`.
- State the same literal marker in the two `Pending an agent:` rule lines of
  `src/devops_cli/ai/tasks/roadmap_stage_coder.md`.
- Change three requirements of `openspec/specs/roadmap-stage/phases/spec.md` with MODIFIED blocks
  and no new scenario, because `openspec/specs/roadmap-stage/phases/spec.md:282`, `:290` and `:562`
  already describe the two planner texts: the OpenSpec config rule for the agent bullet, the stage
  coder prompt rule for both pending bullets, and the stage prompt rule for the post-merge read.
  The requirement `Agent inbox class lists open agent items and due plan bullets`
  (`openspec/specs/roadmap-inbox/spec.md:346`) stays as it is.
- Edit no archived plan under `openspec/changes/archive/`. Their bullets leave the inbox 30 days
  after the plan.
- Add no test. No program fails on a sentence of a prompt or of a config rule, so a test of this
  text would find no fault of the product (`docs/TESTING.md`, "Which change gets a test", and
  #12149).
- This change fits in one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/phases`: the requirements `OpenSpec config gives a command check to an agent`,
  `Stage coder prompt names both pending bullets` and `The stage prompt marks a post-merge read as
  pending an agent` name the literal marker.

## Impact

- `openspec/config.yaml`: the task rule line for the `Pending an agent:` bullet names the marker.
- `src/devops_cli/ai/tasks/roadmap_stage_coder.md`: lines 33 and 35 name the marker.
- `openspec/specs/roadmap-stage/phases/spec.md`: three requirements name the marker at archive.
- No path under `src/` outside the prompt file, and no path under `tests/`.

## Feasibility

- Confirmed with `git grep -n 'devops-roadmap-agent-result' openspec/config.yaml src/devops_cli/ai/tasks/roadmap_stage_coder.md`:
  no match, so the two planner texts do not name the marker.
- Confirmed with `rg -n 'Pending an agent' openspec/config.yaml src/devops_cli/ai/tasks/roadmap_stage_coder.md`:
  the task rule at `openspec/config.yaml:50` and two lines, `roadmap_stage_coder.md:33` and
  `roadmap_stage_coder.md:35`, and no more.
- Confirmed that the marker exists and the inbox reads it: `CONST_ROADMAP_AGENT_RESULT_MARKER` at
  `src/devops_cli/config/constants.py:4150`, read in `src/devops_cli/roadmap/inbox.py:692`.

**Premise verdict:** holds

## Existing Tool Considered

The issue states that no tool applies: the work edits two rule texts of this repository to name a
marker that its own inbox reads. A search of planner applications found no tool for the need. The
change builds no code, so no written cost applies.

## Open questions

None.
