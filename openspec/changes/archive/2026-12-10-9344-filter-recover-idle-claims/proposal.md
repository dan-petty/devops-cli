# Proposal: #9344

## Why

`recover_checkouts` (`src/devops_cli/roadmap/checkout.py:472`) passes `[item_of(issue) for issue in issues]` to `recover_idle_claims` instead of `select_items(issues)` (#9344). When an issue excluded by `select_items` (such as a `<!-- devops roadmap onboard -->` issue or an issue without a `priority/*` label) holds an aged `owner/agent` claim, `recover_idle_claims` calls `apply_claim`, which calls `store.item(number)` (`select_items([found])`) and raises `RoadmapClaimError: #<n> is not an item of the roadmap.`. This crashed every 5-minute `recover` round on `dan-petty/homelab` and fired critical alert `RoadmapServiceRoundsPage6h`.

## What Changes

- Pass `select_items(issues)` from `recover_checkouts` to `recover_idle_claims` in `src/devops_cli/roadmap/checkout.py` (matching `store.open_items()`).
- Add a fail-to-pass regression test in `tests/roadmap/test_roadmap_idle_claims.py` covering an onboard issue (`<!-- devops roadmap onboard -->`) with an aged `owner/agent` claim.

This change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-checkout-recovery`: limits idle-claim recovery in `recover_checkouts` to roadmap items returned by `select_items(issues)`.

## Impact

- `src/devops_cli/roadmap/checkout.py`
- `tests/roadmap/test_roadmap_idle_claims.py`

## Feasibility

Confirmed in live `roadmap-service` logs (`dan-petty/homelab#674`, `RoadmapClaimError: #674 is not an item of the roadmap.`) and reproduced offline in `tests/roadmap/test_roadmap_idle_claims.py`.

## Existing Tool Considered

Reuses the existing `select_items` filter from `devops_cli.roadmap.stores.store`. No new dependency and no deleted internal code.
