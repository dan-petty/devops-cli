# Proposal: #6084

## Why

The MCP server image takes kubectl from the devtools image, and the devtools 1.9.2 tag that `Dockerfile` pins holds kubectl v1.37.3. That release is built with go1.26.11, so the Go stdlib finding `CVE-2026-97054` of `pkg:golang/stdlib@v1.26.10` is absent from the binary, and its entry in `.trivyignore.yaml` hides nothing. The three entries beside it name `golang.org/x/net` v0.57.0 and `golang.org/x/text` v0.40.0, and kubectl v1.37.3 still holds those versions, so those entries stay. The owner extended all four entries to 2026-12-15. Issue #6084 cannot be built as written: no stable kubectl release holds x/net v0.62.0 or later or x/text v0.41.0 or later.

## What Changes

- `.trivyignore.yaml` drops the `CVE-2026-97054` entry under `vulnerabilities:`. The kubectl v1.37.3 binary is built with go1.26.11, the version that holds the fix of the finding, so the entry hides no finding.
- The statements of the three remaining kubectl entries name kubectl v1.37.3 and the read date 2026-12-03. Their `paths`, `purls` and the owner's `expired_at: 2026-12-15` stay.
- The kubectl pin and the devtools image stay. devtools 1.9.2 holds kubectl v1.37.3, the newest stable release, and a newer devtools tag holds the same version.
- The change has no spec delta: the scan of the MCP server image reports the same three HIGH findings with and without the removed entry.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- `.trivyignore.yaml`, which the `MCP Server Image` check reads through the image scan action, and which starts that check on a pull request.
- The three HIGH entries of `golang.org/x/net` and `golang.org/x/text` stay until a stable kubectl release holds x/net v0.62.0 or later or x/text v0.41.0 or later.
- No tool pin, no image content and no path under `k8s/`, `src/` or `tests/` changes.

## Feasibility

- The probe lines of this run confirm the file of the change and the missing lock files: "The path `.trivyignore.yaml` is a file of the staging commit." and "The path `tools.lock` is no file of the staging commit. No commit in the history deleted or renamed it." and "The path `src/devops_cli/tools_lock/tools.lock` is no file of the staging commit."
- The same probe lines confirm `SECURITY.md` and the absent `go.mod`: "The path `SECURITY.md` is a file of the staging commit." and "The path `go.mod` is no file of the staging commit. No commit in the history deleted or renamed it."
- The image that the repository pins holds kubectl v1.37.3: line 16 of `Dockerfile`, line 10 of `.devcontainer/Dockerfile` and line 36 of `.github/workflows/rule-pack.yml` pin the devtools tag 1.9.2 with the digest `sha256:f7fa7de6e69c465bf06c9e9d66cdaf3e074211af1dccea3354c4767fa6261cf2`, and `mise.toml` and `mise.lock` of tag `v1.9.2` in `dan-petty/devtools` name kubectl 1.37.3 with the linux-amd64 sha256 `9a1b55af2795b25dd288dbef62387db9b5530087ab918d28c6ad067f2e3cb07c` of the binary below.
- The stdlib finding is gone: `/usr/local/bin/kubectl` (v1.37.3, sha256 `9a1b55af2795b25dd288dbef62387db9b5530087ab918d28c6ad067f2e3cb07c`) contains `go1.26.11` and no `go1.26.10`, and Trivy 0.77.0 on a root that holds that binary at `usr/local/bin/kubectl` reports `Total: 3 (HIGH: 3, CRITICAL: 0)` for `CVE-2026-78661`, `CVE-2026-78669` and `CVE-2026-56851`, and no `CVE-2026-97054`. The same scan with `--ignorefile .trivyignore.yaml --exit-code 1` exits 0.
- The bump cannot be built as written: `curl -sS https://dl.k8s.io/release/stable.txt` prints `v1.37.3`, the `go.mod` of `kubernetes/kubernetes` tag `v1.37.3` holds `golang.org/x/net v0.57.0` and `golang.org/x/text v0.40.0` (with `.go-version` `1.26.11`), and the releases of `kubernetes/kubernetes` name no v1.38.0 tag that is not a pre-release (`v1.38.0-beta.0` has `"prerelease": true`). So no stable kubectl holds x/net 0.62.0 or later or x/text 0.41.0 or later, and the plan deletes none of the three HIGH entries.
- The owner set 2026-12-15 for the four entries on 2026-11-21, past the 14-day limit of `SECURITY.md`. After that date the owner decides again.
- The scan of the built image is not checked in this run: the `MCP Server Image` check of the pull request scans the image with the Trivy version and the ignore file of the repository.
- The first checks that the implementation runs against the real system: `git grep -n 'CVE-2026-97054' .trivyignore.yaml` finds the entry before the change, `trivy rootfs --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --ignorefile .trivyignore.yaml --exit-code 1 <dir>` exits 0 with the three entries and exits 1 without them, and the `MCP Server Image` check of the pull request runs the same scan on the built image.

## Existing Tool Considered

Renovate (renovatebot/renovate) is the open, maintained tool, and the repository already runs it for the devtools tag in `Dockerfile`. It covers the version pin only: it reads no `go.mod` of a kubectl release and no Trivy entry, so the implementer reads the release modules and edits `.trivyignore.yaml` by hand. Trivy (aquasecurity/trivy) reads the ignore file and runs the scan. The change builds no code and adds no tool.

## Dependencies

None.
