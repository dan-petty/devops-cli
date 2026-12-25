# gitops-host-overrides Specification

## Purpose
How devops-cli treats the hosts and the environment values that Argo CD sets on the Applications of the environment tree: `devops k8s deploy-stack` writes no override on a cluster that Argo CD manages.

## Requirements

### Requirement: deploy-stack writes no Application override
On a cluster that Argo CD manages, `devops k8s deploy-stack` SHALL NOT patch an Argo CD Application, and SHALL NOT need a domain.

#### Scenario: Deploy of the infra stack
- **WHEN** `deploy-stack --stack infra` runs with no domain on a cluster that Argo CD manages
- **THEN** it exits 0 and writes no object
