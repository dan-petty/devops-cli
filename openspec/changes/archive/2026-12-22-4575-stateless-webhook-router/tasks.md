# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for two-instance delivery deduplication, immediate `drain_and_stop`, `uvicorn.Server` HTTP shutdown, and stateless RL1 manifests
  - Verification: `$ uv run pytest tests/server/test_stateless_router.py -q`
- [x] 1.2 Update `deployment.yaml`, add `pdb.yaml`, simplify `drain_and_stop`, and lower `CONST_SERVICE_STOP_GRACE_SECONDS` to 85
  - Verification: `$ uv run pytest tests/server/test_stateless_router.py tests/server/test_service_metrics_server.py tests/server/test_service_start_gate.py -q`

## 2. Documents

- [x] 2.1 Remove RL1 exception from `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md`, and `k8s/README.md`, update IN1 check, and clean `role.yaml` comment
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Validate manifests with `kubeconform` and `kube-linter`
  - Verification: `$ kubectl kustomize k8s/devops > /tmp/k8s.yaml && kubeconform -strict -ignore-missing-schemas /tmp/k8s.yaml && kube-linter lint /tmp/k8s.yaml`

## 3. After release

- [x] 3.1 Tracked for post-release agent verification (comment on #4575 after deploy): delete one router pod while a unit runs and run `kubectl -n devops rollout restart deployment/roadmap-service`, verifying >= 1 available replica, `terminationGracePeriodSeconds` 85, no `roadmap-service-home` volume, no `leases` rule, and no failed webhook delivery > 0
  - Verification: `$ kubectl -n devops get deployment roadmap-service && uv run devops prometheus query 'max_over_time(devops_cli_service_webhook_delivery_failures[2h])'`
