## 1. Tests First

- [x] 1.1 Add failing unit/CLI/k8s/alert tests for OpenRouter daily reconciliation, Secret row, CronJob, NetworkPolicy, and Prometheus alert

## 2. Implementation

- [x] 2.1 Implement Prometheus gateway spend reader, OpenRouter activity reader, and tolerance comparison in `src/devops_cli/ai/spend/openrouter_reconcile.py`
- [x] 2.2 Register `reconcile-openrouter` in `src/devops_cli/commands/ai_cost.py` and help text
- [x] 2.3 Add Secret `devops/openrouter-activity` in `src/devops_cli/k8s/cluster_secrets.py`, CronJob and NetworkPolicy in `k8s/devops/`, Prometheus alert rule, and `k8s/README.md` / CLI docs updates

## 3. Verification

- [x] 3.1 Verify targeted pytest suites, `devops ci --check --no-cache --only lint,format,typecheck,docs,k8s,openspec,test-tree`, and `fail-to-pass --base origin/main`
