## Context
Issue #6083 removes static file-read scenarios from `openspec/specs/` across non-doc, non-stage, non-`ci-*` capabilities without adding any test, source file, or workflow check.

## Goals / Non-Goals
- Goals:
  - Replace every in-scope manifest, config, dashboard, CSS theme/token, and workflow scenario proof with an existing `.pre-commit-config.yaml` hook, `uv run devops <group>` command, `promtool`, or live `kubectl get` command.
  - Remove static file-value or comment restatement requirements/scenarios that have no command proof.
  - Keep every changed capability at or below 80 requirements.
- Non-Goals:
  - Do not modify `openspec/specs/roadmap-stage/*`, `openspec/specs/roadmap-stage-eval`, or `openspec/specs/ci-*`.
  - Do not modify `#7564` document/prompt/skill scenarios (`docs/DESIGN.md`, `docs/TELEMETRY.md`, `docs/CLUSTER.md`, `k8s/README.md`, `README.md`, `SECURITY.md`, knowledge base articles, or skills).
  - Do not modify scenarios whose tests run Python source code (`INSTRUMENTS`, `CLUSTER_SECRETS`, `HELM_REPOS_BY_STACK`, MCP schemas, etc.).

## Decisions
- Proof selection follows issue #6083 priority: `.pre-commit-config.yaml` hook ID (`uv run pre-commit run <hook-id> --all-files --hook-stage manual`), `uv run devops <group>` CLI command (`devops grafana dashboards lint`, `devops docs site build --strict`, `devops k8s deploy-stack --dry-run`, `devops gh label sync --dry-run`, `devops gh label list`), `promtool check rules` / `promtool test rules`, or live `kubectl get` / `kubectl kustomize`.
- Existing tools considered: `openspec` applies `MODIFIED` and `REMOVED` deltas; `openspec-validate` and `docs-check` pre-commit hooks verify all edited specs and docs stay valid.
