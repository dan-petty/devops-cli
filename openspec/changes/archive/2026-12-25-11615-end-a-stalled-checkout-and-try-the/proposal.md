# Proposal: #11615

## Why

A checkout step can hang in `git fetch`. Nothing ends the hang, so the job reaches its time limit and GitHub cancels a check of a change that has no fault (#11615). The row `watch` of the roadmap Service then stops the delivery with the class `ci_infra`. This stopped two deliveries on 2026-12-25: `Browser` of #11580 (110 s in the checkout step) and `Tests & Coverage` of #11516 (294 s, then cancelled).

618 checkout steps of 70 runs of `ci.yml` on 2026-12-25 have two groups: 615 steps took 20 s or less (median 11 s), and three took 118 s, 189 s and 428 s. The logs of the three show that the time went into one `git fetch`, also with `--depth=1`.

## What Changes

- Each workflow that runs on a pull request and has a checkout step sets `GIT_HTTP_LOW_SPEED_LIMIT: "1000"` and `GIT_HTTP_LOW_SPEED_TIME: "30"` in its top-level `env`: `ci.yml`, `design-tokens.yml`, `docs-site.yml`, `fail-to-pass.yml`, `image-pins.yml`, `image.yml`, `pr-checks.yml`, `preview-image.yml` and `rule-pack.yml`.
- The steps `Changed-Line Coverage` of `ci.yml` and `Replay changed tests against base` of `fail-to-pass.yml` no longer run `git fetch` for the base branch. The checkout of the two jobs has `fetch-depth: 0` and gets each branch. With the limit, a slow fetch of a step fails the check, and nothing tries it again.
- Two tests in `tests/invariants/test_workflow_contracts.py` fail for a workflow of this kind that does not set the variables or has a `git fetch` of its own.

## Capabilities

- None. No spec states how a workflow gets its checkout, so `skip_specs` is `true`.

## Impact

Git ends a transfer that stays below 1000 bytes a second for 30 seconds. `actions/checkout` then tries the fetch again, three tries in all. A usual run does not change. A git command that a step runs over HTTP gets the same limit, but pre-commit removes the two variables from its own clones.

A reusable workflow does not get the `env` of its caller, so the checks that run in one, such as `Workflows / Lint`, do not change.

## Existing Tool Considered

The two variables are settings of git, and the second try is a function of `actions/checkout`. No code is necessary. The cost is about 40k tokens.
