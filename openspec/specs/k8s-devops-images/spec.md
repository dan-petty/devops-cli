# k8s-devops-images Specification

## Purpose

Defines how container images for `devops-cli` workloads are tagged in the shipped product base `k8s/devops` so un-overlaid applies cannot pull `:latest` while environment overlays supply release digests.

## Requirements

### Requirement: Tag on each base image
The product base `k8s/devops` SHALL name the tag `set-by-environment` on each runner, service, and MCP server image, with no digest and no `ignore-check.kube-linter.io/latest-tag` suppression.

#### Scenario: Lint and k8s gate on the base with no overlay
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files && uv run pre-commit run kubeconform --hook-stage manual --all-files` runs on `k8s/devops`
- **THEN** both rows pass with no `latest-tag` finding and every `devops-cli` image carries `:set-by-environment` and no digest

#### Scenario: Digest from the environment
- **WHEN** Kustomize renders `k8s/devops` with environment `images` entries for `service`, `runner`, and `mcp-server`
- **THEN** each container and WorkflowTemplate image receives the environment tag and `sha256` digest
