# Proposal: #8014

## Why

The advisory GHSA-ghv9-86vm-4v8m (CVE-2026-137199, critical) covers `cross-spawn` 7.0.x. `package-lock.json` held 7.0.6, so the row `audit` of `devops ci` failed on every pull request.

## What Changes

- `package.json` overrides `cross-spawn` to 7.1.0, and `package-lock.json` resolves it.
- The `openspec` stage of the `Dockerfile` deletes only the override of `style-dictionary`, so `npm prune --offline` keeps the override of `cross-spawn`.

## Capabilities

### Modified Capabilities

- `ci-dependency-audit`: The root npm lockfile holds a fixed cross-spawn

## Impact

- `@fission-ai/openspec` gets a minor release of `cross-spawn` that it does not name. It validates every item with that release.

## Feasibility

On 2026-12-01 the advisory named 7.1.0 as the fixed release. With the override, `devops ci --check --only audit` passed and OpenSpec 2.2.0 validated 475 of 475 items.

## Existing Tool Considered

The `overrides` field of npm, which `package.json` already uses. Renovate updates its entries.
