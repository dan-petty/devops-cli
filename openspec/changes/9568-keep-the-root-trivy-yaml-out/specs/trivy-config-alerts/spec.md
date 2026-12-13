## MODIFIED Requirements

### Requirement: The config scan reads the check data of the repository
The root file `trivy.yaml` SHALL give `trivy config` the data directory `.trivy/data` with the key `rego.data`, so that each `trivy config` run from the root reads the same check data. The file `.trivy/data/ksv0125.yaml` SHALL set `ksv0125.trusted_registries` to `ghcr.io`, and `.trivyignore.yaml` SHALL hold no KSV-0125 entry for an image from `ghcr.io`.

#### Scenario: An image from ghcr.io passes KSV-0125
- **WHEN** `trivy config` runs from the root of the repository on a manifest with an image from `ghcr.io`, as in the live check `uv run devops scan report -s trivy-config --format json`
- **THEN** the output holds no KSV-0125 finding for that image

#### Scenario: An image from another registry fails KSV-0125
- **WHEN** `trivy config` runs from the root of the repository on a manifest with an image from `docker.io`
- **THEN** the output holds a KSV-0125 finding for that image
