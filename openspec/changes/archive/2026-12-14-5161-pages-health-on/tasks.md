## 1. Enable pages_health mode after plan-run trial

- [x] 1.1 Set `roadmap.pages_health.mode` to `on` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`, keeping `roadmap.docs_audit.mode` in `plan`.
- [x] 1.2 Update tests and `docs-audit-schedule` spec to verify `pages_health` is `on` and `docs_audit` is `plan`.
