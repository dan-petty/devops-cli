# Proposal: #11734 and #11735

## Why

#9696 sends the memory notes of a workstation to the project brain. Two parts of the client do not carry them.

- A write takes a text, a kind and sources only. The identifier comes from the title, the harness is always `devops-cli`, and a workstation cannot write to the owner scope (#11734).
- The push must know which notes the brain holds. In a session of a public repository, `brain list --client self` leaves out each private entry, and it never names a pending proposal. So the push sees an empty brain (#11735).

## What Changes

- `devops brain add` and the tool `brain_add` take `--origin-key`, `--harness`, `--adapter`, `--owner-scope`, `--valid-from`, `--review-by` and `--security`. A write that uses one of them is a note, and its record has schema 2. Each other record stays schema 1.
- The identifier of a note names the client, the harness, the repository and the origin key. The rev of a note covers its title, its kind and its class too.
- A write to the owner scope and a note of an adapter always arrive as private. A caller sets the security class and cannot clear it.
- An endpoint of an older release gets no part of a note. The note waits in the quarantine until the endpoint reads schema 2.
- `devops brain list --own-ids` gives the ids of each entry and each pending proposal of the client, with no title, body or link, in one answer.
- `brain show` gives the new fields of a note.

`echo_candidate` of #11734 is not part of this change. Nothing reads it, and #9697 will be its first writer.

## Capabilities

### Modified Capabilities

- `project-brain/endpoint`: the arguments of `brain_add`, and the highest schema of the release.
- `project-brain/service`: the note of a write, the id list, and what an older endpoint gets.
- `project-brain/proposals`: the identifier and the rev of a note, and what arrives as private.
- `project-brain/durable-entries`: the optional fields of record schema 2.
- `project-brain/verdicts`: a verdict on a note, and the repository of a note before a `publish`.

## Impact

- Source: `src/devops_cli/roadmap/brain_store.py`, `brain_writes.py`, `brain_contract.py`, `brain_durable.py`, `brain_service.py`, `brain_remote.py`, `src/devops_cli/commands/brain.py`.
- The highest record schema goes from 1 to 2. A client of an older release prints its upgrade message when it calls a newer endpoint, as decision 6 of #9643 says, and still works.
- No key, no TTL and no cap changes. The accept step changes in one point: a `publish` counts the repository of a note.
- `brain-mcp` must run this release before the push of #9696 can write a note or read the ids.

## Feasibility

**Premise verdict:** holds

The functions of the server ran on the in-memory Valkey of the tests on 2026-12-26, at `348633a5a`. `ProposalRequest` has none of the fields. `list_entries` with `client_name="self"` gave 0 rows to a reader of a public repository while the store held 2 own entries, and it named no pending proposal. The brain role of that release refuses an argument that it does not know before the command runs, with a text that names the argument.

## Existing Tool Considered

None. The change adds optional fields and one read to own functions. Build cost: about 600k tokens and 1 agent-day. Internal code deleted: none.
