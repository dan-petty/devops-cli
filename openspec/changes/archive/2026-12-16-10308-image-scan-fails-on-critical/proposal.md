# Proposal: Image scans fail the job on CRITICAL findings, not on HIGH

## Why

A HIGH finding in a tool binary that an image only carries fails the jobs `Service Image` and `Runner Image` on each pull request that rebuilds an image (#10308). On 2026-12-16 a new Go release and a new `golang.org/x/net` release did this to `gh`, `helm` and `kubectl`, and no released version of the tools had the fix (#10294, #10305). The owner decided on 2026-12-16: "we should fail on critical instead of high".

## What Changes

- `.github/actions/image-scan/action.yml`: the scan step writes the SARIF for HIGH and CRITICAL findings with exit code 0. A new last step, `Fail on a CRITICAL finding`, reads the cache of the scan and fails with the `exit-code` input on a CRITICAL finding that has a fix.
- `.trivyignore.yaml`: the five entries of #10294 go, because the gate no longer needs them. Code scanning then lists their HIGH findings.
- `SECURITY.md` (row of the Trivy image scan in the exceptions table) and `docs/guidelines/production-readiness.md` (SEC-8): they name the CRITICAL gate.
- Specs: `ci-image-scan` and `mcp-server-image` name the CRITICAL gate.

## Capabilities

- Modified: `ci-image-scan`, `mcp-server-image`.

## Impact

A job fails only when an image holds a fixed CRITICAL finding that the ignore file does not list. HIGH findings stay in the SARIF and in the job log, so code scanning keeps its alerts and an agent judges each within 14 days (`SECURITY.md`). The Runner, DevContainer and rescan jobs stay report-only (exit code 0). The ignore rules of `SECURITY.md` stay: an agent never ignores a CRITICAL finding.

## Feasibility

The premise was checked on 2026-12-16 with Trivy 0.77.0, the version that the action pins. A scan of `ghcr.io/dan-petty/devtools:1.14.6`, the image of the `Dockerfile`, with `--severity HIGH,CRITICAL --ignore-unfixed` gave 388 HIGH and 2 CRITICAL findings. The three targets `gh`, `helm` and `kubectl` held HIGH findings only. The CRITICAL ones are in `gitleaks` (CVE-2025-68121) and `kube-linter` (CVE-2026-33186).

## Existing Tool Considered

Trivy has `--severity` and `--exit-code`. A second pass over the cache costs about 1 s, as the print step shows, and needs no new tool. One scan with `--severity CRITICAL` would drop the HIGH findings from the SARIF and from code scanning, so it is no option.
