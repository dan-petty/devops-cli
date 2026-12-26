# Proposal

## Why

Issue #11664: the metrics row holds the traffic of each repository for 60 minutes (#4118), but it holds it in the memory of the process. Since #11126 each round of the row runs in a new pod, so nothing is held. Each round sends the read of the repository and the four traffic reads again.

## What Changes

- A pod that sends the ACL user `sweep` holds its complete traffic reads in the cache Valkey `valkey-devops` too, under `valkey:roadmap:v1:traffic:<owner>/<name>`, for 60 minutes. The next pod sends those values and sends no request for them.
- While that Valkey does not answer, a pod reads the traffic from GitHub, as now. A read that failed in part is not held.
- A process of another ACL user or of none, such as a workstation, holds its reads in its memory, as now.
- The brain counters get the store `traffic`.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-metrics-dashboard`: the pods of the metrics row share one read of the traffic in each hour.

## Impact

- `src/devops_cli/github/metrics.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md` and the tests.
- `docs/CLUSTER.md` says that the row reads the traffic at most 1 time an hour. The change makes that text true again, so the text stays.
- No new dependency, setting, ACL grant or message. The change deletes no internal code.

## Feasibility

**Premise verdict:** holds

- `_traffic_reads` in `src/devops_cli/github/metrics.py` is a `TTLCache` of the module, and `cronworkflow-roadmap-metrics.yaml` starts a pod every 15 minutes. The new test of two rounds fails on `origin/main`: the second round sends the 5 reads again.
- The ACL user `sweep` of `valkey-devops`, which the metrics pod sends, holds `~valkey:roadmap:*` with `+@all -@dangerous` (`DEVOPS_CACHE_VALKEY_ACL_TEMPLATE`), so the pod can write the key.
- The third criterion of the issue does not hold with this change alone. In 3 hours to 2026-12-25 23:00 UTC, each repository had about 34 requests an hour with the status `none`. About 22 were traffic reads and 12 were 3 other reads of each round: `.github/labels.yml`, `openspec/changes` and the visibility of the repository. With the hold, 4 or 5 of the traffic reads stay in an hour, so the sum is 16 or 17, and the limit is 15. The change for #11680, in the same pull request, takes away the first two of the other reads, so the sum is about 9.

## Existing Tool Considered

`TieredMapping` of the project (`src/devops_cli/valkey/tiered.py`), over the Valkey client that the project has, covers the need: a memory tier, a shared tier with a TTL, and a circuit breaker.
