## ADDED Requirements

### Requirement: CronJob pod runs as a user above 10000
The `research-sweep` pod SHALL run as user ID and group ID 10001 with `fsGroup` 10001, so that the IaC scan of the repository reports no KSV-0020 and no KSV-0021 for `k8s/devops/cronjob-research-sweep.yaml` and `.trivyignore.yaml` holds no entry of those rules for it. The service image SHALL start the clone and the sweep as that user with a read-only root filesystem and no capability.

#### Scenario: The IaC scan reports no user ID finding
- **WHEN** `trivy config --ignorefile /dev/null --format json -q k8s/devops/cronjob-research-sweep.yaml` runs on the branch
- **THEN** the report holds no finding of KSV-0020 and no finding of KSV-0021

#### Scenario: The pod steps run as user 10001
- **WHEN** `podman run --user 10001:10001 --read-only --cap-drop ALL` starts the service image with `/tmp`, `/home/devops` and `/work` as writable `tmpfs` volumes and runs `repos clone` and then `research sweep --root /work/repos/dan-petty/devops-cli`
- **THEN** both commands exit 0
