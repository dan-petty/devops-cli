# Design

## Decisions
- One `sweep` lock per repository (`~roadmap:v1:lock:sweep:*`) fails closed with exit 75 when another run holds it.
- Deterministic workflow names per 5-minute tick prevent duplicate sweep pods from concurrent webhook deliveries.
- `metrics` runs as its own `CronWorkflow` so GitHub and Cloudflare status pages are fetched once across all `service.repos`.
- `roadmap-sweep-egress` uses explicit positive `podSelector.matchLabels` (`app.kubernetes.io/component: roadmap-sweep`).
- `sweep` and `metrics` declare `@dry_run_class("request-plan")` with `--dry-run` so the dry-run ratchet stays clean.
- `k8s/devops/configmap-sandbox.yaml` flips `roadmap.split.mode` to `"on"` to match `k8s/devops/configmap.yaml`.

## Rejected alternatives
- Keep `RepoWorker` and `rows_lease_of_pod` alongside the CronWorkflow: violates ADR 0077 and leaves two schedulers running.
- Use `NotIn` selectors in `networkpolicy-egress.yaml`: fails open for unknown components; positive match labels fail closed.
