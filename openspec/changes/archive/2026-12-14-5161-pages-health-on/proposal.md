## Why

Two consecutive live plan runs of `roadmap-pages-health` (`roadmap-pages-health-lx2qj` and `roadmap-pages-health-br7ll`) succeeded across all 9 `service.repos` with 100.0% precision (1/1 true positive, verified by a second-agent review on #5161). Two consecutive live plan runs of `roadmap-docs-audit` (`roadmap-docs-audit-qsrfr` and `roadmap-docs-audit-4tf9m`) succeeded across all 9 repositories but failed the >= 90% precision bar on `claims` (52.6%), `links` (0%), and `markdown-lint` (0%), tracked in #10067 and #10068.

## What Changes

- Set `roadmap.pages_health.mode: on` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`.
- Keep `roadmap.docs_audit.mode: plan` in both ConfigMaps until #10067 and #10068 merge and one more plan run meets the >= 90% precision bar.
- Update `openspec/specs/docs-audit-schedule/spec.md` to reflect `pages_health` in mode `on` and `docs_audit` in mode `plan`.

## Capabilities

### Modified Capabilities

- `docs-audit-schedule`: `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` set `roadmap.pages_health.mode` to `on` while keeping `roadmap.docs_audit.mode` in `plan`.

## Impact

- Refs #5161 (leaves #5161 open for the follow-up `docs_audit` plan run after #10067 and #10068).
