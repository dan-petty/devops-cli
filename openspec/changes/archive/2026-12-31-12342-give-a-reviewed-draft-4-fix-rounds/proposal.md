# Proposal

## Why

Issue #12342: the Service stops a pull request at its third failed review. `roadmap.review.rounds` is 3 in `k8s/devops/configmap.yaml`, and `rounds_spent` (`src/devops_cli/roadmap/steps/review_state.py`) counts the failed reviews. A draft gets 2 fix rounds, and no round works on the findings of the third review. The item then waits in Blocked.

The reviews of the 70 pull requests of the Service from 2026-12-26 to 2026-12-31 show this:

| Review | Pull requests | Mergeable |
| :--- | :--- | :--- |
| First | 70 | 47 (67 %) |
| Second | 21 | 11 (52 %) |
| Third | 10 | 3 (30 %) |

Seven items stopped at the third failed review. Their last findings were real defects with small fixes.

## What Changes

- `k8s/devops/configmap.yaml` and its copy with no credentials, `k8s/devops/configmap-sandbox.yaml`, set `roadmap.review.rounds` to 5. A draft gets 4 fix rounds.
- The comment above the setting gives the measured pass rates.
- The default of the code stays 3.
- Set `skip_specs: true` in `.openspec.yaml`, because no requirement names the value of the cluster.
- Add no test. The change is one value of a manifest, and the render proves it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- The Service starts up to 2 more fix-checks Jobs and 2 more review Jobs for a pull request that fails its third review. In the measured 6 days, that is 7 of 70 pull requests.
- A pull request that passes one of its first three reviews gets the same Jobs as before.

## Feasibility

**Premise verdict:** holds

`_planned` in `src/devops_cli/roadmap/steps/review.py` gives no fix round when `call.rounds + 1 >= roadmap.review.rounds`. The settings load accepts a value from 1 to 12, so it accepts 5. `docs/CONFIGURATION.md` states both limits.

## Existing Tool Considered

The setting `roadmap.review.rounds` exists. The change is one value of the configuration, with no new code.
