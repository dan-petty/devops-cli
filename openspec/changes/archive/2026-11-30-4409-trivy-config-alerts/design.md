# Design

## Decisions
- Fix DS-0026 with `HEALTHCHECK NONE`. Kubernetes runs no health check of Docker, and the probes of `k8s/devops` check the Service and the MCP server. The runner image runs Jobs to their end. `smoke.Dockerfile` has no stage that runs as a container.
- Add one ignore entry for each rule, with all its paths, and not one entry for each file. The 8 workloads share one YAML anchor for KSV-0020, KSV-0021 and KSV-0125, so the 3 entries cannot name different files.
- Each new entry expires 3 days after 2026-11-30, as `SECURITY.md` "A Finding with No Fix" sets. The 2 earlier KSV-0013 entries (#7562, #7778) keep their dates.

## Rejected alternatives
- Set `runAsUser` and `runAsGroup` above 10000 (KSV-0020, KSV-0021). The images own their home and cache files as 1000:1000, so a different user breaks the workloads.
- Trust `ghcr.io` with `--config-data` for KSV-0125. The check compares only the host of the registry, so it then trusts every image on `ghcr.io`.
- Set `automountServiceAccountToken: false` on the Deployment spec (KSV-0036). The field is not part of the Deployment API.
- Fix the scan so that the SARIF keeps one result for each file. The fingerprint of a Trivy result has no path. Issue #7875 tracks that defect.
