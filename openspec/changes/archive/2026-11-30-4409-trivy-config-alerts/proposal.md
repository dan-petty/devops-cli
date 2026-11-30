# Proposal: #4409

## Why
On 2026-11-30, 8 `Trivy-config` code scanning alerts are open on `main`: KSV-01010, KSV-0013, KSV-0020, KSV-0021, KSV-0036, KSV-0048, KSV-0125 and DS-0026, all MEDIUM or LOW (#4409). The SARIF of `devops scan report` keeps one result for each rule, so each alert stands for all the files that hold its finding. `trivy config` finds 46 results in 14 files. When an ignore entry hides one file, the alert moves to the next file, as with KSV-0013 in #7562 and #7778.

## What Changes
- Add `HEALTHCHECK NONE` to `Dockerfile`, `.devcontainer/Dockerfile`, `smoke.Dockerfile` and the harbor task `Dockerfile`. A comment tells why each image has no health check. This fixes DS-0026.
- Add dated `.trivyignore.yaml` entries that expire on 2026-12-03 for the findings that a safe edit cannot fix. Each entry names its paths and its reason: KSV-0013, KSV-0020, KSV-0021 and KSV-0125 in the 8 project workloads of `k8s/devops`, KSV-01010 in the 2 ConfigMaps, KSV-0036 in the roadmap Service Deployment and KSV-0048 in its Role.

## Capabilities
- No capability changes. The change edits configuration only.

## Impact
- `uv run devops scan report --scanner trivy-config --fail-on low` exits 0. The next CI scan of `main` closes the 8 alerts.
- The entries expire on 2026-12-03. Then the scan reports the findings again, and an agent renews the entries, at most to 2026-12-14. After that date, the owner decides.
- Alerts 240, 263, 264 and 265 are older than 14 days, so the owner confirms their entries in the review (`SECURITY.md`, "Judging a Trivy-config Alert").

## Feasibility
- `devops gh api 'repos/dan-petty/devops-cli/code-scanning/alerts?state=open&tool_name=Trivy-config'` on 2026-11-30 listed alerts 1387, 1386, 1385, 1384, 265, 264, 263 and 240.
- Trivy 0.76.2 `trivy config` with the skip dirs of `TrivyConfigScanner` reported 46 failed checks before the change and 0 after it.
- The rego of DS-0026 accepts any `HEALTHCHECK` instruction. The rego of KSV-0036 reads `spec.automountServiceAccountToken` of the Deployment, not of its pod template. The pod template sets the value to `false`. The rego of KSV-01010 matches `key:` in the key `valkey:`.

## Existing Tool Considered
Trivy (`aquasecurity/trivy`) runs the scan and reads `.trivyignore.yaml` with `id`, `paths`, `statement` and `expired_at`. The `HEALTHCHECK NONE` instruction of Docker records that an image has no health check. The change builds no tool and deletes no internal code.
