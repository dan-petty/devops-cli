# Proposal: #10744

## Why
The `artifacts` kind wrote to `reports-private`, which allows anonymous GET. A report of a private repository had no per-object authentication.

## What Changes
The `artifacts` kind uses the bucket `artifacts`, which has no anonymous read. `_require_artifacts_bucket` allows only that bucket. The setting description names how to read an artifact.

## Capabilities
Modified: artifact publication to the content store.

## Impact
A publish needs the bucket `artifacts` (homelab#1843, live). A reader uses `devops store get artifacts <key>` with their own store credentials. `devops store url` refuses this kind.

## Feasibility
`store/kinds.py` names the bucket. `resolve_web_url` in `store/ops.py` refuses a private kind. `devops store get` reads an object with the credentials of the user.

## Existing Tool Considered
The existing `devops store get` command and the guard of `store/sessions.py`. No new code path.
