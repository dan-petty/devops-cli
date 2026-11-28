# Proposal: #7562

## Why

Trivy reports `KSV-0013` at `MEDIUM` severity on `k8s/devops/cronjob-repos-drift.yaml` (code-scanning alert `1188`, #7562) because the `repos-drift` container sets `image: ghcr.io/dan-petty/devops-cli/runner` without a tag. The manifest omits the tag intentionally because Argo CD Image Updater sets the image digest in Application `devops`, as documented in `k8s/devops/cronjob-repos-drift.yaml:36-38`. Per `SECURITY.md` ("Judging a Trivy-config Alert"), when fixing the manifest conflicts with the workload deployment model, an agent adds a 3-day entry to `.trivyignore.yaml`. Closes #7562.

## What Changes

- Add one `misconfigurations` entry to `.trivyignore.yaml` for rule `KSV-0013` and path `k8s/devops/cronjob-repos-drift.yaml`.
- Set `statement` to `Untagged runner image; Argo CD Image Updater sets digest in Application devops (#7562)`.
- Set `expired_at` to `2026-12-01` (3 days from `2026-11-28`, per `SECURITY.md`).
- No consumer-observable command, option, or spec requirement changes (`skip_specs: true`).

## Capabilities

None (`skip_specs: true`). The change modifies no `src/` code and adds no consumer-facing behavior.

## Impact

- `trivy config --ignorefile .trivyignore.yaml` and `devops scan report --scanner trivy-config` suppress `KSV-0013` on `k8s/devops/cronjob-repos-drift.yaml` until `2026-12-01`.
- Closes code-scanning alert `1188` on `main` after merge when `Security Scan` runs.
- Fits in one pull request.

## Feasibility

- `trivy config --ignorefile .trivyignore.yaml k8s/devops/cronjob-repos-drift.yaml` on `origin/main` reports `KSV-0013 (MEDIUM): Container 'repos-drift' of CronJob 'repos-drift' should specify an image tag` at `k8s/devops/cronjob-repos-drift.yaml:78-141`.
- `uv run devops gh api repos/dan-petty/devops-cli/code-scanning/alerts/1188` reports `state: "open"`, `rule.id: "KSV-0013"`.
- `k8s/devops/cronjob-repos-drift.yaml:36-38` documents `ignore-check.kube-linter.io/latest-tag`: Argo CD Image Updater sets the image digest in Application `devops`.

## Existing Tool Considered

Aqua Trivy (`trivy config`), already installed and run by `devops scan report` and the CI `Security Scan` workflow (`TrivyConfigScanner` in `src/devops_cli/security/trivy.py:223-248`), covers `KSV-0013` detection and `.trivyignore.yaml` suppression. No custom code is built or deleted.
