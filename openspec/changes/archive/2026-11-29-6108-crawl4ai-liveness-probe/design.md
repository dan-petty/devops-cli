# Design

## Decisions
- Configure `livenessProbe` on `/health` port `11235` with `periodSeconds: 20`, `timeoutSeconds: 10`, and `failureThreshold: 3` (doubling the 5 s readiness timeout across 3 consecutive failures = 60 s tolerance for slow renders), gated after `startupProbe`.
- Drop `ignore-check.kube-linter.io/no-liveness-probe` so `kube-linter` continuously validates the probe.

## Rejected alternatives
- Leaving the exception annotation in place until load measurement (#6320): leaves hung `crawl4ai` pods unrecovered by kubelet.
