# Proposal: #9574

## Why
A Renovate pull request for a Python pin that another package caps fails `renovate/artifacts`, because `uv` finds no solution for `uv.lock`. `.github/renovate.json` skips each such release by hand: `fastmcp` `!=4.2.6, !=4.2.7, !=4.2.8` (#8849, #9248), `opentelemetry-*` `!=1.46.0, !=1.46.1` and `!=0.67b0, !=0.67b1` (#8844), and `tenacity` `<9.2.0`. Each new release needs one more clause (`fastmcp` 4.2.9 now), and a person must remove a rule when the cap lifts. A range cap in place of the list is no fix: it holds a pin back, with known vulnerabilities in the old release, after the cap lifts.

## What Changes
- `.github/renovate.json` sets `prCreation: "status-success"` and `internalChecksAsSuccess: true` for the `pep621` manager, and `statusCheckWhen.artifactError: "always"` for the file. Renovate makes the branch, runs `uv lock`, and opens the pull request only when `renovate/artifacts` is green.
- The rules that skip releases of `fastmcp`, `fastmcp-slim`, `opentelemetry-api`, `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-common` and `tenacity`, and the `allowedVersions` of the two beta packages, go away. The groups and `ignoreUnstable: false` stay.
- `pyproject.toml` and `uv.lock` stay unchanged.

## Capabilities
Modified: two requirements of `renovate-service`. They required a skip rule with `!=<version>` clauses; they now require that an update `uv` cannot lock opens no pull request, and that no rule names a skipped release.

## Impact
Renovate opens no more pull requests for `fastmcp` 4.2.9, `opentelemetry-api` and `opentelemetry-sdk` 1.46.1, and `tenacity` 9.2.1 until `uv` can lock them. The branches stay, and Renovate runs them again on each run, so the pull request opens when the cap lifts. All `pep621` updates, security fixes too, open one Renovate run later than before, because Renovate opens the pull request on a run after it set the status. An update held for a long time shows on the Dependency Dashboard as a branch with no pull request.

## Feasibility
- `renovate-config-validator --strict --no-global .github/renovate.json` (Renovate 44.239.2) exits `0`.
- A local Renovate run (`--platform=local --dry-run=lookup`) finds `pyproject.toml` with the `pep621` manager and proposes `fastmcp` 4.2.9, `opentelemetry-api` 1.46.1 and `tenacity` 9.2.1 with the skip rules gone.
- `uv lock` on a copy of `main` with `fastmcp==4.2.9` or `tenacity==9.2.1` exits `1`: "your project's requirements are unsatisfiable". So these updates fail `renovate/artifacts` and the hold applies.
- The Renovate documentation says that `status-success` opens the pull request only if all tests pass, that `renovate/artifacts` is the status of an artifact error, and that `statusCheckWhen.artifactError: "always"` sets it green on success. The CI of this repository runs on `pull_request` and `main` only, so a Renovate branch holds no other status.
- Not provable before the merge: that Renovate opens a pull request for a good update. After the merge, the first Renovate run must open the pull requests of the other `pep621` updates.

## Existing Tool Considered
Renovate `prCreation`, `statusCheckWhen` and `internalChecksAsSuccess` cover the need with no new code. A script that reads the caps of the installed packages and writes `allowedVersions` was rejected: Renovate runs the resolver (`uv lock`) on each branch already.
