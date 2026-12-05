## 1. Spec Rewrites and Removals
- [x] 1.1 Rewrite manifest, Kubernetes, and alert scenarios (`ai-spend-alerts`, `k8s-planner-run-job`, `mcp-server-image`, `mcp-server-network-policies`, `mcp-server-token`, `rag-ingest`, `roadmap-implement-job/record`, `roadmap-implement-job/selection`, `roadmap-implement-runner`, `roadmap-service-alerts`, `roadmap-service-deployment`, `roadmap-service-webhooks`)
- [x] 1.2 Rewrite Grafana dashboard scenarios (`ai-spend-pricing`, `devops-cli-dashboard`, `gateway-caller-telemetry`, `metric-instruments`, `project-metrics-dashboard`, `roadmap-service-counters`)
- [x] 1.3 Rewrite config, workflow, label, lockfile, and CSS theme scenarios (`ai-benchmark-ranking`, `branch-name-hook`, `coverage-branch-measurement`, `design-tokens`, `docs-cli-reference`, `github-pages`, `pr-hardening-audit`, `roadmap-item-labels`, `uv-malware-check`)

## 2. Verification
- [x] 2.1 Archive `6083-spec-manifest-proofs` with `uv run devops openspec archive 6083-spec-manifest-proofs`
- [x] 2.2 Run `uv run pre-commit run openspec-validate --all-files --hook-stage manual` and `uv run pre-commit run docs-check --all-files --hook-stage manual`
- [x] 2.3 Verify every changed capability holds 80 or fewer requirements and record the after-census count
