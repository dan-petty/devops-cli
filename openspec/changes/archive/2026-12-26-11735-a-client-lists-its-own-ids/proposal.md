# Proposal: A client lists the ids of its own brain entries

## Why

The push of local notes (#9696) compares them with `brain list --client self`. In a session of a public repository that list leaves out each private entry, it names no pending proposal, and it mixes the notes of all checkouts. So the push would send each note again and never find a deleted one.

## What Changes

- `devops brain list --own-ids` gives the ids of the entries and of the pending proposals of the client of the token, with no title, body or link.
- The change `2026-12-26-11734-fields-and-ids-of-a-brain-note` holds the design, the requirements and the tasks of both issues, because they edit the same files.

## Capabilities

The requirement changes are in the change of #11734.

## Impact

A session of a public repository can read the ids of its own private entries. Each other read keeps its rule.

## Existing Tool Considered

`devops brain list` and the brain endpoint, which this change extends. No outside tool reads the entries of this store.
