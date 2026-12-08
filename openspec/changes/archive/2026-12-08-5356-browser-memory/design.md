# Design

## Decisions

- Measure under RuntimeClass `gvisor` via a temporary bounded Job in namespace `devops` labeled `app.kubernetes.io/name: devops-cli-job` and `browser-client: "true"`, using the higher of `kubectl top pod` 15 s samples and Prometheus `max_over_time(container_memory_working_set_bytes)`.
- Keep the live `1Gi` request and `4Gi` limit unchanged because `4096 Mi / 2257 Mi = 1.81` keeps the measured peak (~55.1%) well within the 80% ceiling.

## Rejected alternatives

- Raising the limit in `k8s/research/kustomization.yaml`: unnecessary because `4Gi` already exceeds `1.25x` (`2821.25 Mi`).
- Installing VPA in recommendation mode: adds a cluster controller for one Deployment and would reflect current low idle traffic rather than 4 parallel clients.
