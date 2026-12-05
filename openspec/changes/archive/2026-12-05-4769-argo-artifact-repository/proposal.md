# Proposal: Use the store as the Argo artifact repository (#4769)

## Why

Argo Workflows in namespace `devops` has no artifact repository, so a Workflow step cannot pass a file or directory output artifact to the next step. Argo Workflows v4.1.7 has no HTTP or OCI artifact repository field, and bucket `argo-artifacts` with Secret `object-store-argo` already runs in the SeaweedFS store (`dan-petty/homelab`).

## What Changes

- Add `k8s/devops/artifact-repositories.yaml` defining ConfigMap `artifact-repositories` with annotation `workflows.argoproj.io/default-artifact-repository: default` pointing to bucket `argo-artifacts` on `seaweedfs-s3.object-store.svc.cluster.local:8333` (`s3ForcePathStyle: true`, `insecure: true`, `region: us-east-1`, `archiveLogs: false`) with Secret `object-store-argo`.
- Add `k8s/devops/workflowtemplate-argo-artifacts-test.yaml` defining `argo-artifacts-test` to pass both a file output artifact and a directory output artifact (`archive: none`) between two steps, copying `ttlStrategy` and `podGC` from `workflowtemplate-devops-cli-noop.yaml`.
- Update `k8s/devops/networkpolicy.yaml` (`argo-workflow-egress`) to allow egress from Workflow pods to namespace `object-store` on TCP port 8333 while keeping TCP port 6443.
- Register both new files in `k8s/devops/kustomization.yaml`, `PRODUCT_POST_HELM_BY_STACK["devops"]` (`src/devops_cli/commands/k8s/stack_lifecycle.py`), and `k8s/README.md`.

## Capabilities

- `argo-workflow-templates`: Default S3 artifact repository configuration, Workflow egress to `object-store` TCP 8333, and the `argo-artifacts-test` verification template.

## Impact

- Enables multi-step Argo Workflows in namespace `devops` to exchange file and directory artifacts via the SeaweedFS S3 gateway without adding controller pods or `artifactGC` jobs.

## Feasibility

Verified `object-store-argo` (`k8s/devops-store.yaml`), bucket `argo-artifacts`, and SeaweedFS S3 Service `seaweedfs-s3.object-store.svc.cluster.local:8333` in `dan-petty/homelab`, and verified `argo lint --offline` and `k8s/devops/kustomization.yaml` in this checkout.

## Existing Tool Considered

Built-in S3 artifact repository in `argoproj/argo-workflows` v4.1.7 on top of SeaweedFS (ADR 0034). No custom repository code or sidecar is built.
