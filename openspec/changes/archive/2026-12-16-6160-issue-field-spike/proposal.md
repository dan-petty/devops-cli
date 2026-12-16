# Proposal: #6160

## Why

ADR 0042 defers GitHub issue types and issue fields until a spike checks them on a user repository.

## What Changes

- `docs/ROADMAP_WORKFLOW.md` gets the record of the spike.
- ADR 0042 gets one dated line in its `Status History`.

## Capabilities

### New Capabilities

- `roadmap-issue-field-record`: the record of the issue-field spike.

## Impact

Documents only. The labels hold the state of an Item as before.

## Feasibility

Checked on 2026-12-16:

- `uv run devops gh api /user --include` gave `X-Oauth-Scopes: gist, read:org, repo, user, workflow`.
- `createIssueField` with the node ID of the user account gave a field ID, so GitHub accepts a field for a personal account.
- GitHub made issue types and issue fields generally available on repositories of personal accounts on 2026-11-11 (GitHub changelog of that date).

## Existing Tool Considered

`devops gh api graphql` and `devops gh app-token` send each request of the spike. The change builds no code.
