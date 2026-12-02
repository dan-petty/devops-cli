# Proposal: #7893

## Why
The product base `k8s/devops` named the `service`, `runner`, and `mcp-server` images with no tag (`ghcr.io/dan-petty/devops-cli/*`) and carried eight `ignore-check.kube-linter.io/latest-tag` annotations. Applying `k8s/devops` with no environment overlay pulled `latest`, and a Polaris 10.2.7 check reported 10 `tagNotSpecified` danger findings.

## What Changes
- Add the `:set-by-environment` tag (with no `@sha256:` digest) to every `ghcr.io/dan-petty/devops-cli/{service,runner,mcp-server}` image across all eleven manifests in `k8s/devops/`.
- Remove all eight `ignore-check.kube-linter.io/latest-tag` annotations in `k8s/devops/` so `kube-linter`'s default `latest-tag` check guards against any untagged base image.
- Update `k8s/devops/kustomizeconfig.yaml` and `docs/CLUSTER.md` to match the `:set-by-environment` base image tags.
- Update `tests/gate/k8s_checks/stage_job.py`, `tests/gate/k8s_checks/runner.py`, and `tests/gate/k8s_checks/devops_runtime.py` to enforce the `:set-by-environment` base tag, absence of `latest-tag` exceptions, and `kustomize.images` digest replacement for `service`, `runner`, and `mcp-server`.

## Capabilities
### New Capabilities
- `k8s-devops-images`: Every container image of `devops-cli` in the shipped product base `k8s/devops` carries the `:set-by-environment` tag without a digest or `latest-tag` suppression.

## Impact
- `k8s/devops/` manifests (`cronjob.yaml`, `cronjob-runner.yaml`, `cronjob-stage.yaml`, `cronjob-repos-drift.yaml`, `cronjob-openrouter-reconcile.yaml`, `mcp-server/deployment.yaml`, `roadmap-service/deployment.yaml`, `roadmap-service/cronjob-planner-run.yaml`, `workflowtemplate-devops-cli-noop.yaml`, `workflowtemplate-rag-ingest.yaml`, `workflowtemplate-infra-drift.yaml`, `kustomizeconfig.yaml`).
- Environment overlays (`kustomize.images` in Argo CD Application `devops`) continue setting `newTag: latest` and `sha256` digest without changing deployed images.
- Documentation (`docs/CLUSTER.md`) and gate tests (`tests/gate/k8s_checks/`).

## Feasibility
Confirmed against `.kube-linter.yaml` (`latest-tag` is a default check), `k8s/devops/kustomizeconfig.yaml`, `tests/gate/k8s_checks/`, and `.github/workflows/image-pins.yml` (`--managed` bypasses digest checks on the three `devops-cli` images).

## Existing Tool Considered
Renovate (`https://github.com/renovatebot/renovate`, in-use) handles release-tag pins after cutover (ADR 0040), while Kustomize `images` sets digests in environments and `kube-linter`'s built-in `latest-tag` check (`devops ci --check --only kube-linter`) enforces tagged base manifests without adding new tooling.
