# Proposal: #11777

## Why

A workstation writes a note to the owner scope with `brain add --owner-scope` (#11734), and it ends the entry of a deleted note with `brain feedback <id> --op tombstone` (#11736). The feedback command and the tool `brain_feedback` name a repository only. The store looks for the entry in the hash of that repository, so it refuses the tombstone and the `confirm` of an entry of the owner scope. A `stale` or `wrong` waits in the scope of the repository and marks nothing. The text of a deleted note stays active.

## What Changes

- `devops brain feedback` and the tool `brain_feedback` take the option of `brain add`: `--owner-scope` and `owner_scope`. The proposal then goes to the scope `owner`, as private.
- `send_proposal` takes the repository of the command, because each tool of the endpoint wants one and a mark of the owner scope holds none.
- The error for an endpoint that does not know an argument names the argument and says to upgrade the endpoint. Before, the client printed the text of the server, which says to remove the argument.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/service`: the scope of a mark, and the error for an older endpoint.
- `project-brain/endpoint`: the argument `owner_scope` of `brain_feedback`.

## Impact

The endpoint and the workstation run two releases of this package. A workstation with this change gets the error until the endpoint has it too. A call with no `--owner-scope` stays as it is, so an older workstation can use a newer endpoint. No setting, key or right of the store changes.

## Feasibility

The store takes the scope: `_check_rights` allows `owner` for a workstation. At the base commit, a test writes a note to the owner scope and sends its tombstone. The store answers `refused:rights`, and the entry stays `active`.

## Existing Tool Considered

The change uses the option of `brain add`, the argument contract of the MCP server and the writer that the repository has. It adds no tool and no store function.
