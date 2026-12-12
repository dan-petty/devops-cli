# Design

## Decisions
- Give the data through the root file `trivy.yaml` with the key `rego.data`. Trivy reads `trivy.yaml` from its working directory, so `devops scan report`, the `Security Scan` step of CI and `trivy config .` all read the data with no change of the code.
- Set `rego.data` to the directory `.trivy/data`. Trivy 0.77.0 reads each JSON and YAML file below the directory. A file path stops the scan.
- Set `ksv0125.trusted_registries` to `ghcr.io` only. The key holds a host, and the rego reads no owner and no image name, so no narrower value exists. The owner accepted the wider trust on 2026-12-12 with answer 1 of #9386.
- Keep the KSV-0125 entry of the `docker.io` image of nginx. That image is not from `ghcr.io`, and the data does not cover it.

## Rejected alternatives
- Renew the dated KSV-0125 entries: the first entry ended on 2026-12-03, and the agent limit of 14 days ends on 2026-12-13 (#9386). A renewal only moves the date to the limit.
- Give the data with `--config-data <file>` in `src/devops_cli/security/trivy.py`: Trivy 0.77.0 stops on a file path, and the flag in the code does not reach `trivy config .` by hand. The root `trivy.yaml` reaches each run from the root.
- Set `ghcr.io/dan-petty` as the value: the rego of KSV-0125 (`policies/kubernetes/policies/uses_untrusted_registry.rego` of trivy-checks, rules `container_image_from_untrusted_registry` and `is_registry_trusted`) sets `registry` to `split(container.image, "/")[0]` and trusts it when `endswith(registry, trusted)`. Thus a value with an owner matches no image. A control pod proves that the check reads no owner: with the data `ghcr.io`, `ghcr.io/example-other/app:1.0` gets 0 KSV-0125 findings.
