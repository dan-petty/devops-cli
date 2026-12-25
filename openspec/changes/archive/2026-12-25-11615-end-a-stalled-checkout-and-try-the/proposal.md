# Proposal: #11615

## Why

A checkout step can hang in `git fetch`. Nothing ends the hang, so the job reaches its time limit and GitHub cancels a check of a change that has no fault (#11615). The row `watch` of the roadmap Service then stops the delivery with the class `ci_infra`. This stopped two deliveries on 2026-12-25: `Browser` of #11580 (110 s in the checkout step) and `Tests & Coverage` of #11516 (294 s, then cancelled).

618 checkout steps of 70 runs of `ci.yml` on 2026-12-25 have two groups: 615 steps took 20 s or less (median 11 s), and three took 118 s, 189 s and 428 s. The logs of the three show that the time went into one `git fetch`, also with `--depth=1`.

## What Changes

- Each workflow that runs on a pull request and has a checkout step sets `GIT_HTTP_LOW_SPEED_LIMIT: "1000"` and `GIT_HTTP_LOW_SPEED_TIME: "30"` in its top-level `env`: `ci.yml`, `design-tokens.yml`, `docs-site.yml`, `fail-to-pass.yml`, `image-pins.yml`, `image.yml`, `pr-checks.yml`, `preview-image.yml` and `rule-pack.yml`.
- A test in `tests/invariants/test_workflow_contracts.py` fails for a workflow of this kind that does not set them.

## Capabilities

- None. No spec states how a workflow gets its checkout, so `skip_specs` is `true`.

## Impact

Git ends a transfer that stays below 1000 bytes a second for 30 seconds. `actions/checkout` then tries the fetch again, three tries in all. A usual run does not change. Each other git command of these jobs over HTTP gets the same limit.

A reusable workflow does not get the `env` of its caller, so the check `Workflows / Lint` does not change.

## Existing Tool Considered

The two variables are settings of git, and the second try is a function of `actions/checkout`. No code is necessary. The cost is about 40k tokens.
