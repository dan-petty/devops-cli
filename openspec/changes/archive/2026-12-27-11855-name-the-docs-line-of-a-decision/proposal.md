# Proposal

## Why

No command can set the field `recorded_in` of a brain entry (#11855). So a decision that a docs line records stays "possibly replaced" in each search result, and the number `unrecorded_decisions` of `devops brain status` never goes down. Step 10 of "Unrecorded Decision Claims" in `docs/ROUTINE_TASKS.md` asks for an update that sets the field.

## What Changes

- `devops brain update <id> --recorded-in path:<docs line>` names the docs line that records a decision entry. The tool `brain_update` gets the argument `recorded_in`.
- `devops brain update` gets `--owner-scope`, as `devops brain feedback` has it. A decision of a memory note is an entry of the owner scope.
- The request is the op `record` of a workstation. The accept step sets `recorded_in` and changes no other field. A link of a private place makes the entry private.
- `propose` and the accept step refuse the record of another client with the rule `rights`, and the record of another kind with the rule `kind`. A value that is no `path:` link stops the command with exit code 2, and the accept step refuses it with the rule `link`.
- Each read shows `recorded_in` only when it is a `path:` link, also for a proposal that waits.
- The plain output of `devops brain search` and `devops brain show` prints the claim mark of a decision entry. Until now only the JSON held it.
- Step 10 of Cadence F and the skill `project-brain` name the command.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `project-brain/proposals`: one ADDED requirement, and the op `record` in "Each origin class writes only its kinds, scopes and ops, into its own pending hash and limits prefix".
- `project-brain/service`: the form of the link, one scenario for a forged one and one for the plain output in "A decision entry is marked as a claim in every result".

## Impact

- Code: `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_durable.py`, `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/roadmap/brain_writes.py`, `src/devops_cli/lang/en/help.py`.
- Docs: `docs/ROUTINE_TASKS.md`, the skill `project-brain`, and the generated command and tool pages.
- The `--body` option of `devops brain update` is no longer required, because a record has no text. An update with no `--body` and no `--recorded-in` exits with code 2, as before.
- An endpoint of an older release refuses the argument before a command starts, and the client says to upgrade it.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

`git grep recorded_in -- src` finds the readers `_decision` and `_id_row` of `brain_durable.py` and the count of `brain_status.py`, and no writer. The changes #11732, #9696 and #11839 do not add one. The issue says that `brain search` prints the mark. `_entry_line` of `commands/brain.py` prints the title and the snippet only, so this change also prints it.

## Existing Tool Considered

The op `tombstone` has the same form: a client changes the state of its own entry and sends no text. The record uses its path through `propose`, the pending hash and the writer function.
