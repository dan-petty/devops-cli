# Design

## Decisions

- Add a scoped, 3-day `.trivyignore.yaml` entry for rule `KSV-0013`, path `k8s/devops/cronjob-openrouter-reconcile.yaml`, `statement: Untagged runner image; Argo CD Image Updater sets digest in Application devops (#7778)`, and `expired_at: 2026-12-02`, matching `SECURITY.md` ("Judging a Trivy-config Alert") and `.trivyignore.yaml` (`#7562`).

## Rejected alternatives

- Adding a fixed image tag or `:latest` to `k8s/devops/cronjob-openrouter-reconcile.yaml` conflicts with Argo CD Image Updater digest tracking (`:latest` also still fails `KSV-0013`).
- Dismissing alert `1383` through the GitHub REST API leaves no expiring repository record (`SECURITY.md`).
