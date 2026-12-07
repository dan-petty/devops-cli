# Correct the stale Purpose of the mattermost-bootstrap spec

## Why

Closes #8025. `openspec archive` keeps the Purpose of a spec that exists, and OpenSpec 2.3.0 ignores a delta Purpose for it, so a Purpose can go stale when a change modifies the requirements. The Purpose of `mattermost-bootstrap` says that the bootstrap configures "slash commands", but a requirement of the same spec says that the command creates no slash command (#5257, #7725). No written rule lets an author correct a Purpose.

## What Changes

- Remove "slash commands" from the Purpose of `openspec/specs/mattermost-bootstrap/spec.md` by hand. No requirement changes.
- Add one sentence to the **Spec** entry of `CONTEXT.md` that the pull request that archives a change can also edit an existing Purpose by hand.
- Add one dated line to the Status History of ADR 0010.

## Capabilities

None. The change edits a Purpose and two documents, so it carries no spec delta (`skip_specs`).

## Impact

No behavior changes.

## Feasibility

`git grep -n -F 'slash commands' -- openspec/specs/mattermost-bootstrap/spec.md` finds nothing after the change, and `openspec validate --all --strict` and `devops docs check` pass.

## Existing Tool Considered

OpenSpec 2.3.0 has no delta for the Purpose of a spec that exists, so the author edits it by hand. A custom check that compares a Purpose with its requirements was rejected: the owner decision of 2026-12-01 makes `openspec validate` the only check of a plan.
