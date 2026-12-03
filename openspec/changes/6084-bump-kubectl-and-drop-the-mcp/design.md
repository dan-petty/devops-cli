# Design

## Decisions

- **Delete the stdlib entry**: The kubectl v1.37.3 binary that the pinned devtools image holds is built with go1.26.11, and Trivy 0.77.0 reports no `CVE-2026-97054` on it. `SECURITY.md` asks for the bump of the pin when a fix exists, and the pin already holds the fix, so the entry goes.
- **Keep the three HIGH entries**: The same Trivy run reports `CVE-2026-56851`, `CVE-2026-78669` and `CVE-2026-78661` as HIGH on the binary, and `SECURITY.md` forbids the deletion of an entry for a finding that holds. No stable kubectl release holds `golang.org/x/net` v0.62.0 or later or `golang.org/x/text` v0.41.0 or later.
- **Keep the devtools pin at 1.9.2**: `Dockerfile:16`, `.devcontainer/Dockerfile:10` and `.github/workflows/rule-pack.yml:36` already pin `ghcr.io/dan-petty/devtools:1.9.2@sha256:f7fa7de6e69c465bf06c9e9d66cdaf3e074211af1dccea3354c4767fa6261cf2`. Tag `v1.9.2` names `kubectl = "1.37.3"` in its `mise.toml`, so a newer devtools tag changes no kubectl module.
- **Name kubectl v1.37.3 in the three statements**: `SECURITY.md` asks an entry to name the package and the pinned version. The statements name v1.37.2, a release that the image no longer holds, so they get the version of the pinned image and the read date.
- **Keep the owner's expiry of 2026-12-15**: `SECURITY.md` keeps the date that the owner names, and the owner set that date for the four kubectl entries. The change renews nothing and shortens nothing.
- **Ship no spec delta**: The removed entry hides no finding, so the `MCP Server Image` check reports the same three HIGH findings before and after the change, and the requirements of the living specs stay true.

## Rejected alternatives

- **Bump kubectl to the v1.38.0-beta.0 pre-release**: It is a pre-release: the release list of kubernetes/kubernetes names `"prerelease": true` for the tag, and `https://dl.k8s.io/release/stable.txt` prints v1.37.3. The project takes the stable kubectl of the devtools image.
- **Take a newer devtools tag for the kubectl bump**: devtools v1.10.4 of 2026-12-03 names `kubectl = "1.37.3"` too, and that release is the newest stable kubectl, so the bump changes no module and costs a new image digest in three files.
- **Delete the three HIGH entries now**: Trivy 0.77.0 on the kubectl v1.37.3 binary reports `CVE-2026-56851`, `CVE-2026-78669` and `CVE-2026-78661` as HIGH when the ignore file is absent, and the `mcp-server` target copies that binary from the devtools stage, so the `MCP Server Image` check would fail.
- **Build a project tool that reads the go.mod of a kubectl release**: Renovate covers the pin only, and a reader of the release modules costs tokens to build, keep and fix for a check that a person runs once per release. The alternatives check of the issue names Renovate as the in-use tool.

## Security

The change removes one ignore entry that hides no finding and keeps the three HIGH entries to the owner's date of 2026-12-15. It adds no exception, no secret and no new host, and it loosens no scan.
