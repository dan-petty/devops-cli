# Design

## Decisions

### Add a 3-day `.trivyignore.yaml` entry for `KSV-0013` on `k8s/devops/cronjob-repos-drift.yaml`

Add a `misconfigurations` entry in `.trivyignore.yaml` scoped to `id: KSV-0013` and `paths: [k8s/devops/cronjob-repos-drift.yaml]`, with `statement` referencing Argo CD Image Updater and `#7562`, and `expired_at: 2026-12-01` (3 days from `2026-11-28`), matching the agent limit in `SECURITY.md` ("Judging a Trivy-config Alert").

## Rejected alternatives

- **Pin a fixed image tag in `k8s/devops/cronjob-repos-drift.yaml`**: `k8s/devops/cronjob-repos-drift.yaml:36-38` and the sibling manifests (`k8s/devops/cronjob-runner.yaml:59`, `k8s/devops/cronjob-stage.yaml:89`, `k8s/devops/cronjob.yaml:49`) leave the image untagged so Argo CD Image Updater sets the digest in Application `devops`. Hardcoding a tag goes stale and conflicts with Image Updater.
- **Set `expired_at` to 90 days after merge**: `SECURITY.md` ("Judging a Trivy-config Alert") limits agent-authored `.trivyignore.yaml` entries to 3 days (renewed up to 14 days total); a longer expiry requires an owner decision.
- **Dismiss code-scanning alert `1188` in GitHub**: `SECURITY.md` ("Judging a Trivy-config Alert") forbids agents from dismissing alerts and leaves no repository record.
