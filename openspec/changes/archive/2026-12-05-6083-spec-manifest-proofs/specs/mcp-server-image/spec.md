## MODIFIED Requirements

### Requirement: Default Docker build stays on service
The `service` stage SHALL stay the last stage of the `Dockerfile`.

#### Scenario: Service stage is last
- **WHEN** `uv run pre-commit run hadolint --all-files --hook-stage manual` lints `Dockerfile` and `docker build .` builds the default target
- **THEN** `hadolint` exits 0 and the default last stage is `service` after `mcp-server`

### Requirement: Each image of this repository in k8s has a publish job
Each value of the keys `image` and `imageName` under `k8s/` that starts with `ghcr.io/dan-petty/devops-cli/` SHALL name an image that a job of `publish.yml` attests.

#### Scenario: Manifest names an unpublished image
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run actionlint --all-files --hook-stage manual` validate `k8s/devops` and `.github/workflows/publish.yml`
- **THEN** every `ghcr.io/dan-petty/devops-cli/<name>` image reference in `k8s/` has an attesting job in `publish.yml`
