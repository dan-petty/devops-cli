# Proposal: #10354

## Why
The preview stack of `k8s/preview` cannot start (#10354). Its ConfigMap sets `service.preview: true` and `service.repos: []`. `validate_service_mode` refuses an empty `service.repos` before it reads `service.preview`, so the Service exits 1 and the pod goes to `CrashLoopBackOff`.

## What Changes
- `validate_service_mode` returns for preview mode before it checks `service.repos`. The Service starts in preview with an empty list.
- Outside preview, the Service still refuses an empty `service.repos`.

## Capabilities
- Modified: `service-preview-mode`.

## Impact
The preview Service of `k8s/preview` starts. No setting, manifest or dependency changes. The change fits one pull request and deletes no code.

## Feasibility
On `main` at `391237873`, `devops serve --service` with the `devops-cli.yaml` text of `k8s/preview/configmap.yaml` exits 1 and prints `Configuration error: service.repos must configure at least one target repository.` Preview mode needs no repository: `ServiceManager.start` returns before it starts a round when `service.preview` is true (`src/devops_cli/server/service.py`).

## Existing Tool Considered
No external tool applies. The defect is the order of two checks in project code.
