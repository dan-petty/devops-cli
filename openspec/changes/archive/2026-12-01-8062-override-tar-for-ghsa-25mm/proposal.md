# Proposal: #8062

## Why

The advisory GHSA-25mm-r35j-6hgm (CVSS 7.1) covers `tar` 7.5.24: `UnpackSync` never completes a sync-stream extraction after a failing entry. The advisory came on 2026-12-01 at 19:27 UTC. `package-lock.json` held 7.5.24, so the row `audit` of `devops ci` failed on every pull request. The fixed release is 8.0.0, and the newest is 8.0.4.

## What Changes

- `package.json` overrides `tar` to 8.0.4, and `package-lock.json` resolves it. The four packages that only 7.x needed leave the lock file.

## Capabilities

### Modified Capabilities

- `ci-dependency-audit`: The root npm lockfile holds a fixed tar

## Impact

- The package `skills` 1.8.1, which `@fission-ai/openspec` needs, asks for `tar` `^7.5.22` and gets 8.0.4.

## Feasibility

- With the override, `osv-scanner` finds no issue in `package-lock.json`, and OpenSpec 2.2.0 validates 453 of 453 specs.
- `skills` imports `tar` as a namespace and calls `tar.x` and `tar.ReadEntry`. Both exist in 8.0.4, and `tar.x` extracts a test archive.

## Existing Tool Considered

The `overrides` field of npm, which `package.json` already uses for `cross-spawn`. Renovate updates its entries. No release of `skills` asks for `tar` 8, and no ignore is allowed because a fix exists.
