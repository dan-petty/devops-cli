# Proposal: #7778

## Why

Trivy reports `KSV-0013` at `MEDIUM` severity on `k8s/devops/cronjob-openrouter-reconcile.yaml` (code-scanning alert `1383`, #7778) because the `openrouter-reconcile` container sets `image: ghcr.io/dan-petty/devops-cli/runner` with no tag. The manifest omits the tag on purpose because Argo CD Image Updater sets the image digest in Application `devops` (`k8s/devops/cronjob-openrouter-reconcile.yaml:19-20`). Under `SECURITY.md` ("Judging a Trivy-config Alert"), when a manifest fix breaks the deployment model, an agent adds a 3-day entry to `.trivyignore.yaml`. Closes #7778.

## What Changes

- Add one `misconfigurations` entry to `.trivyignore.yaml` for rule `KSV-0013` and path `k8s/devops/cronjob-openrouter-reconcile.yaml`.
- Set `statement` to `Untagged runner image; Argo CD Image Updater sets digest in Application devops (#7778)`.
- Set `expired_at` to `2026-12-02` (3 days from `2026-11-29`, per `SECURITY.md`).
- No consumer-observable command, option, or spec requirement changes (`skip_specs: true`).

## Capabilities

None (`skip_specs: true`). The change modifies no `src/` code and adds no consumer-facing behavior.

## Impact

- `trivy config --ignorefile .trivyignore.yaml` and `devops scan report --scanner trivy-config` suppress `KSV-0013` on `k8s/devops/cronjob-openrouter-reconcile.yaml` until `2026-12-02`.
- Closes code-scanning alert `1383` on `main` after merge when `Security Scan` runs.
- Fits in one pull request.

## Feasibility

- `trivy config --ignorefile .trivyignore.yaml k8s/devops/` on `origin/main` reports `KSV-0013 (MEDIUM)` at `cronjob-openrouter-reconcile.yaml:57-107`.
- `devops gh api /repos/dan-petty/devops-cli/code-scanning/alerts/1383` reports `state: "open"`, `rule: "KSV-0013"`.
- `k8s/devops/cronjob-openrouter-reconcile.yaml:19-20` documents `ignore-check.kube-linter.io/latest-tag`: Argo CD Image Updater sets the image digest in Application `devops`.

## Existing Tool Considered

Aqua Trivy (`trivy config`), installed and run by `devops scan report` (`TrivyConfigScanner` in `src/devops_cli/security/trivy.py:223-248`) and the CI `Security Scan` workflow, covers `KSV-0013` detection and `.trivyignore.yaml` suppression. No custom code is built or deleted.
