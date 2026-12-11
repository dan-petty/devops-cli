# Proposal: #6084

## Why
`.trivyignore.yaml` hides three findings of the pinned kubectl: CVE-2026-56851 in `golang.org/x/text` v0.40.0, and CVE-2026-78669 and CVE-2026-78661 in `golang.org/x/net` v0.57.0. The entries end on 2026-12-15, after the owner extended them past the limit of 14 days. The devtools image that `Dockerfile` and `.devcontainer/Dockerfile` pin now holds a newer kubectl, so the entries hide nothing that the fixed modules still have.

## What Changes
- Delete the three entries and the `vulnerabilities:` section of `.trivyignore.yaml`. The section held no other entry.
- The image-scan job of the pull request scans the MCP server image with no kubectl suppression. This is the proof.

## Capabilities
None. The change keeps no requirement of any capability, so `skip_specs` is true.

## Impact
The scan of the MCP server image fails when the kubectl of the devtools image still holds a vulnerable module. SECURITY.md keeps the steps to add a `vulnerabilities:` entry later.

## Feasibility
`Dockerfile:16` pins `ghcr.io/dan-petty/devtools:1.12.3`, and the MCP server image copies `/usr/local/bin/kubectl` from that stage. The refined issue records kubectl v1.37.4 with `golang.org/x/net` v0.62.0 and `golang.org/x/text` v0.43.0 in the devtools image of 2026-12-10. A local read of the pinned image failed, because the shared container storage of this machine holds a layer with a bad checksum. The scan of the pull request is the check.

## Existing Tool Considered
Renovate moves the devtools image pin and builds nothing here. It cannot delete entries of `.trivyignore.yaml`, so the deletion is by hand. Build cost: none.
