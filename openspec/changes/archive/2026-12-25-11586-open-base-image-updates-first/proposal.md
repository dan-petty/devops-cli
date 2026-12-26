# Proposal: #11586

## Why

The devtools image is at 1.14.6 since 2026-12-14, and the newest release is 1.17.17. Renovate opens at most 2 pull requests in one run and takes the branches in the order `prPriority`, update type (patch before minor), title. No rule sets `prPriority`. The devtools and uv updates are minor updates with a title that starts with `fix(deps)`, so each patch update and each `chore(deps)` update goes first, and new ones arrive before the queue is empty.

## What Changes

- The rule of the base images of the root `Dockerfile`, and the rules of the groups `uv`, `node`, `python runtime` and `devtools`, set `prPriority: 1`.

## Capabilities

### Modified Capabilities

- `renovate-service`: the updates of the base images go first.

## Impact

- `.github/renovate.json`. The Service and runner images get the fixes of their base images in the next run of Renovate.
- Another update waits one run longer when an update of a base image is open to create.

## Feasibility

**Premise verdict:** holds

- `sortBranches` in `lib/workers/repository/process/sort.ts` of Renovate gives the order.
- The Dependency Dashboard (#6030) lists `renovate/devtools` and `renovate/uv` under "Rate-Limited" on 2026-12-25.
- `test_renovate_opens_the_updates_of_the_base_images_first` fails on the base.

## Existing Tool Considered

Renovate has the tool: the setting `prPriority`. The change sets it and adds no code.
