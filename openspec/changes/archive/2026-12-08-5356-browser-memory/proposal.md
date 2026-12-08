# Proposal: #5356

## Why

`docs/CLUSTER.md` stated that no one had measured the memory of `deployment/browser` in namespace `research` under 4 parallel clients on the cluster (`#5356`).

## What Changes

- Measure `deployment/browser` under 4 parallel Playwright `1.65.3` clients for 10 minutes in namespace `devops` (`bench-5356-browser`), delete the temporary Job, and record the baseline, peak, pages, versions, alerts, and limit check on `#5356`.
- Update bullet `The limits` of `docs/CLUSTER.md` with the measured peak (`2,257 Mi` on `2026-12-08`, `v1.65.2-noble`, client `1.65.3`, `202 Mi` idle) and the `<= 80%` (`>= 1.25x` peak) limit rule; no manifest changes because `4Gi` is `1.81x` the peak.
- Documentation-only change with no code behavior delta (`skip_specs: true`). Fits one pull request.

## Capabilities

None. The change has no spec delta.

## Impact

- Records validated cluster headroom for the 4-client browser server in `docs/CLUSTER.md`.

## Feasibility

Ran live 10-minute 4-client benchmark against `ws://browser.research.svc.cluster.local:3000/` on `2026-12-08` (472 screenshots, 0 errors, 0 restarts), polled `kubectl top pod` every 15 s (`202Mi` baseline, `2257Mi` peak), queried Prometheus `container_memory_working_set_bytes` (`0` under gVisor), and verified `kubectl -n research get deploy browser` limit is `4Gi` (`>= 1.25 * 2257Mi`).

## Existing Tool Considered

Playwright `1.65.3` (Apache-2.0, `in-use` per `#5356` alternatives check) drove all 4 concurrent clients, and `kubectl top` + Prometheus read memory metrics. No code is built and no internal code is deleted.
