# Tasks

## 1. Drop the kubectl entry that hides no finding

Kind: other. Reads: `.trivyignore.yaml`, `SECURITY.md`, `Dockerfile`. Changes: `.trivyignore.yaml`.

- [x] 1.1 Delete the `CVE-2026-97054` entry from the `vulnerabilities:` list of `.trivyignore.yaml`: the kubectl v1.37.3 of the devtools image that `Dockerfile` pins is built with go1.26.11, so the entry hides no finding. Name kubectl v1.37.3, read on 2026-12-03, in the statements of the three remaining entries (`CVE-2026-56851`, `CVE-2026-78669` and `CVE-2026-78661`), and keep their `paths`, `purls` and the `expired_at: 2026-12-15` that the owner set, as `SECURITY.md` asks.
  - Verification: `$ ! git grep -n -e 'CVE-2026-97054' -e 'kubectl v1.37.2' -- .trivyignore.yaml`

## Workflow follow-up

- Pending a person: check that the `MCP Server Image` check of the pull request passes; the scan needs the image build and the Trivy database, and the CI job runs it.
- The three HIGH entries of `golang.org/x/net` and `golang.org/x/text` stay to 2026-12-15; a stable kubectl release with x/net v0.62.0 or later or x/text v0.41.0 or later is the next check: #6084.
