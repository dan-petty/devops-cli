# Proposal: #9566

## Why
The Kubernetes check KSV-0125 of `trivy config` trusts only the cloud registries of Azure, AWS and Google by default. Each project image comes from `ghcr.io`, so each workload of the project fails the check. Dated entries in `.trivyignore.yaml` hid these findings, and the first entry ended on 2026-12-03. The agent limit of 14 days does not let an agent renew the entries again. On 2026-12-12 the owner approved answer 1 of #9386 for KSV-0125: a Trivy data file trusts `ghcr.io`, and the KSV-0125 entries of the `ghcr.io` images go out of `.trivyignore.yaml`. #9566 is the KSV-0125 part of #9386. KSV-0048, KSV-0020 and KSV-0021 stay in #9386.

## What Changes
- Add the root file `trivy.yaml`. Its key `rego.data` gives `trivy config` the data directory `.trivy/data`, the same as the flag `--config-data`.
- Add `.trivy/data/ksv0125.yaml`. It sets `ksv0125.trusted_registries` to `ghcr.io`.
- Delete the 4 KSV-0125 entries of `.trivyignore.yaml` for the `ghcr.io` images. They named 11 manifests: the 11 manifests under `k8s/` with a Kubernetes workload and an image from `ghcr.io`. The KSV-0125 entry of the `docker.io` image of nginx stays, and its `statement` names the data file. The KSV-0048, KSV-0020 and KSV-0021 entries do not change.
- `SECURITY.md` names the data, says that the owner approves each new value, and gives the limit of the check: the check compares only the host by suffix. Thus an image of each owner on `ghcr.io` passes, and a lookalike host such as `notghcr.io` passes too.
- The scan result of a manifest changes, so the change carries a delta of `trivy-config-alerts`.

The change fits one pull request.

## Capabilities
- `trivy-config-alerts`: ADDED requirement "The config scan reads the check data of the repository".

## Impact
- `trivy config` from the root no longer reports KSV-0125 for an image from `ghcr.io`, or for an image from a host whose name ends with `ghcr.io`. An image from another registry still gets KSV-0125.
- `devops scan report`, the `Security Scan` step of CI and `trivy config .` from the root read the same data. A review gives Trivy an empty config in place of `trivy.yaml` (`src/devops_cli/security/trivy.py:162`), so a review does not read the data.
- The new manifests of the project, such as `k8s/devops/cronjob-roadmap-incident.yaml`, need no KSV-0125 entry.

## Feasibility
- Trivy 0.77.0 (`trivy --version`) reads `rego.data` from `trivy.yaml` in its working directory, and logs `Loaded file_path="trivy.yaml"`. It takes a directory there. A file path stops the scan.
- The rego of KSV-0125 (`uses_untrusted_registry.rego` of trivy-checks, in the check bundle of Trivy 0.77.0) reads `data.ksv0125.trusted_registries`. A list that is not empty replaces the default list. The rego takes the part of the image name before the first `/` and trusts it when it ends with an entry of the list.
- `uv run devops scan report -s trivy-config --format json` from the root reports 0 KSV-0125 findings and exits 0.
- A control pod gets 0 KSV-0125 findings with the data for `ghcr.io/example-other/app:1.0` and `evilghcr.io/example/app:1.0`, and 1 finding for an image from `docker.io`.
- `k8s/devops/cronjob-roadmap-incident.yaml` gets 0 KSV-0125 findings with the data and 1 without it.
- `git grep -l -E 'image: *"?ghcr\.io/' -- k8s` names 24 files. 11 of them hold a Kubernetes workload, and the deleted entries named the same 11 files. The other 13 hold an Argo `WorkflowTemplate`, which KSV-0125 does not check.

## Existing Tool Considered
Trivy, the scanner that the repository already uses, covers the need with its check data (`rego.data`, `--config-data`). The change adds data and builds no code. Build cost: none. The change deletes no internal code. It deletes the 4 KSV-0125 entries of `.trivyignore.yaml` for the `ghcr.io` images.
