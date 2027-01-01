# Design

## Context

See proposal.md - Why. The inbox drops a `Pending an agent:` bullet only when a comment on the
issue holds `CONST_ROADMAP_AGENT_RESULT_MARKER` (`src/devops_cli/config/constants.py:4150`, read at
`src/devops_cli/roadmap/inbox.py:692`). The two planner texts that ask for the bullet do not name
it: the task rule at `openspec/config.yaml:50` and the two lines at
`src/devops_cli/ai/tasks/roadmap_stage_coder.md:33` and `:35`.

## Goals / Non-Goals

Goals: the planner text states the exact marker string that the inbox reads, so an agent that does
the check posts the marker in the result comment.

Non-Goals: the inbox matching (`src/devops_cli/roadmap/inbox.py`, worked by #12369), archived plans
under `openspec/changes/archive/`, and any test of a prompt sentence (#12149).

## Decisions

- Write the literal marker, and not the name `CONST_ROADMAP_AGENT_RESULT_MARKER`, in the two rule
  texts. The reader of the text is a model that writes a comment, not a program that imports the
  constant, so the literal string is the value it can copy. The inbox compares the literal value,
  shown at `src/devops_cli/config/constants.py:4150`.
- Leave the four words of each rule that asks for "one comment" as they are. The marker must sit in
  the comment that the bullet asks for, so one edit per rule line is enough.

## Rejected alternatives

- Make the inbox accept a comment without the marker, for example a comment that names the
  command. Rejected: it cannot tell a result comment from any other comment on the issue, and
  #12369 changes the same reading of comments in `src/devops_cli/roadmap/inbox.py:692`.
- Rename the bullet to a new wording in the planner text and read that wording in the inbox.
  Rejected: the bullet text is parsed from plans already in the tree, so the inbox would accept one
  wording only and lose the bullets that the current rule produced.
- Add a test that asserts the marker text in the two files. Rejected: a sentence of a prompt and of
  a config rule is no subject of a test (`docs/TESTING.md`, "Which change gets a test"), and
  #12149 asks for no such test.

## Risks / Trade-offs

- [Agents keep a copy of an older plan text] -> the bullets of older plans leave the inbox 30 days
  after the plan, so no old plan needs an edit.
- [The marker grows the prompt the stage job sends] -> two short edits; no measurable cost.
