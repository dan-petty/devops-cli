## ADDED Requirements

### Requirement: An ignore entry past the agent limit names the owner decision
An entry of `.trivyignore.yaml` whose `expired_at` is past the agent limit of 14 days SHALL name the owner decision in its `statement`, with the date of the decision and the issue that records it. Each `statement` SHALL be a quoted YAML scalar, so that YAML reads its full text.

#### Scenario: Each statement holds the full owner decision
- **WHEN** an agent runs `uv run python -c "import yaml; print(yaml.safe_load(open('.trivyignore.yaml')))"` from the root of the repository
- **THEN** the `statement` of each KSV-0020, KSV-0021, KSV-0048 and KSV-0125 entry ends with `owner decision 2026-12-12 on #9386: renew to 2027-03-12`

### Requirement: The renewed entries end on the owner date
The KSV-0020, KSV-0021 and KSV-0048 entries of the `roadmap-service` manifests and the KSV-0125 entry of `k8s/devops/browser-relay/deployment.yaml` SHALL end on 2027-03-12, the date of the owner decision of 2026-12-12 on #9386.

#### Scenario: The scan hides the renewed findings until the owner date
- **WHEN** an agent runs the live check `uv run devops scan report --scanner trivy --scanner trivy-config --format json` from the root of the repository before 2027-03-10
- **THEN** the command exits 0, its `expiring_ignores` list is empty, and its findings hold no KSV-0020, KSV-0021 or KSV-0048 finding for the 3 files of the `roadmap-service` entries and no KSV-0125 finding for `k8s/devops/browser-relay/deployment.yaml`

#### Scenario: A scan with no ignore file shows the findings
- **WHEN** `trivy config .` runs from the root of the repository with `--ignorefile /dev/null`
- **THEN** the output holds KSV-0020 and KSV-0021 for the 2 `roadmap-service` workloads, KSV-0048 for `k8s/devops/roadmap-service/role.yaml` and KSV-0125 for `k8s/devops/browser-relay/deployment.yaml`
