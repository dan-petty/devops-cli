## MODIFIED Requirements

### Requirement: Dry run
The catalog command SHALL make zero requests and run no `helm` with `--dry-run`, and SHALL print for each chart source the `helm template` command built by the shared command builder that `application_renders` uses (including `releaseName`, OCI `oci://<repoURL>/<chart>` without `--repo`, `--namespace`, `--skip-tests`, and `--values`).

#### Scenario: Dry run
- **WHEN** the test runs `devops k8s catalog --dry-run --k8s-dir <fixture>` with a fake client and a fake subprocess
- **THEN** no request and no subprocess call is recorded, and the command lists each chart with the exact `helm template` command that `application_renders` yields
