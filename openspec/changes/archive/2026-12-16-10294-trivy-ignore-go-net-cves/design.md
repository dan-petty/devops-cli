# Design

## Decisions

- **One entry for each CVE.** The `id` is the key of a Trivy entry. Five entries keep the statement and the end date of each finding in one place.
- **`paths` and `purls` both narrow the entry.** `paths` names the Trivy target of each binary. `purls` names the package with its version, such as `pkg:golang/golang.org/x/net@v0.62.0`. A new version of the tool, with a new package version, is not hidden, and no other binary is hidden.
- **3 days.** `expired_at: 2026-12-19`, as `SECURITY.md` says for a finding with no fix. Renewal needs new evidence that the newest releases still hold the finding.
- **CVE-2026-97048, CVE-2026-97049 and CVE-2026-97053 name `helm` and `kubectl` only.** The `gh` binary holds the standard library of Go 1.27.5, so Trivy names no finding of it for these CVEs.
- **The tracking issue is #10305.** #10294 is the item that the pull request closes: the failed image scans.

## Rejected alternatives

- **Update the tools.** The newest releases hold the vulnerable versions, so no update solves the finding.
- **Turn off `ignore-unfixed` or lower the severity.** SECURITY.md forbids it.
- **Ignore the CVE in each binary with no version.** It would hide the finding in a later release of the tool.
