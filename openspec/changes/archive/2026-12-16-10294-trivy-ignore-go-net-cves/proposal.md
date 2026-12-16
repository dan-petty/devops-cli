# Proposal: Ignore the Go library CVEs of gh, helm and kubectl for 3 days

## Why

The jobs `Service Image` and `Runner Image` fail on each pull request that rebuilds an image (#10294). Trivy names 5 HIGH findings in `usr/local/bin/gh`, `usr/local/bin/helm` and `usr/local/bin/kubectl`: CVE-2026-97044, CVE-2026-97047, CVE-2026-97048, CVE-2026-97049 and CVE-2026-97053. They are in `golang.org/x/net` and in the Go standard library of the binaries. The fix is in `golang.org/x/net` 0.64.0 and in Go 1.26.12 or 1.27.5. No released version of the three tools holds it, so no bump solves the finding.

## What Changes

- `.trivyignore.yaml`: five entries under `vulnerabilities:`, one for each CVE. Each entry names the three binaries (or two, when the CVE is in the standard library only) in `paths` and the vulnerable package versions in `purls`. Each ends on 2026-12-19, 3 days ahead (`SECURITY.md`, section "A Finding with No Fix").
- `skip_specs: true`: the change alters no behavior that a consumer observes.
- The tracking issue #10305 asks for the bump and the removal of the entries.

## Capabilities

None.

## Impact

The image scans of the Service, MCP server and Runner images pass for these 5 findings until 2026-12-19. They hide no finding of another binary, another package version or another CVE. After that date Trivy applies no entry, and the scans fail again unless a person or agent renews the entries with new evidence or the tools hold the fix.

## Feasibility

The premise was confirmed on 2026-12-16:

- The failed run 49796472530 of `CI Quality Gate` names the 5 findings in the job logs, with the installed versions `golang.org/x/net` v0.63.0 (`gh`) and v0.62.0 (`helm`, `kubectl`), and `stdlib` v1.27.4 (`helm`) and v1.26.11 (`kubectl`).
- The newest releases are `gh` v2.107.0 (2026-12-10), `helm` v4.3.3 (2026-12-06) and `kubectl` v1.37.4 (2026-12-09). Their `go.mod` files hold `golang.org/x/net` v0.63.0, v0.62.0 and v0.62.0. The newest tag of `golang.org/x/net` is v0.65.0.
- `dan-petty/devtools` v1.16.2 pins the same three tool versions as v1.14.6, which the `Dockerfile` of this repository uses.

## Existing Tool Considered

Trivy has the ignore file `.trivyignore.yaml` with `expired_at`, and the image scan action reads it. This change adds entries and no code. An update of the tools is no option: no released version has the fix.
