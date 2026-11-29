## MODIFIED Requirements

### Requirement: The pod holds two writable volumes and two read-only ones
The pod SHALL mount `emptyDir` `home` at `/home/devops` and `emptyDir` `tmp` at `/tmp`, each with a size limit. It SHALL mount projected ConfigMaps `devops-cli-config-sandbox` and `devops-cli-config-overrides` at `/config` read only and claim `roadmap-service-home` at `/repo` read only, and it SHALL hold no other volume.

#### Scenario: A writable path outside the two volumes
- **WHEN** a Job of the template adds an `emptyDir` volume, renames `sources[1]`, or sets `readOnly: false` on the claim
- **THEN** the admission policy refuses the Job

### Requirement: deploy-stack renders the credential-free sandbox ConfigMap
On a native cluster without Argo CD, `devops k8s deploy-stack --stack devops` SHALL render and apply ConfigMap `devops-cli-config-sandbox` from the active config after applying `k8s/devops/` manifests and `devops-cli-config`; on an Argo CD cluster, it SHALL skip imperative ConfigMap writes so Argo CD manages checked-in ConfigMaps via GitOps.

#### Scenario: Deploy the devops stack on a native cluster
- **WHEN** deploy-stack runs for the devops stack on a native cluster
- **THEN** the command applies checked-in manifests first and then sends `devops-cli-config` and `devops-cli-config-sandbox` on stdin

#### Scenario: Deploy the devops stack on an Argo CD-managed cluster
- **WHEN** deploy-stack runs for the devops stack on a cluster that Argo CD manages
- **THEN** the command skips imperative ConfigMap writes and lets Argo CD sync checked-in `devops-cli-config*`
