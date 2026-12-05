# Design

## Decisions

- **Built-in S3 artifact repository**: Declare ConfigMap `artifact-repositories` in `k8s/devops/artifact-repositories.yaml` under data key `default` with annotation `workflows.argoproj.io/default-artifact-repository: default` pointing at `seaweedfs-s3.object-store.svc.cluster.local:8333`, `s3ForcePathStyle: true`, `insecure: true`, `region: us-east-1`, `archiveLogs: false`, and Secret selectors referencing `object-store-argo` (`accessKey` and `secretKey`).
- **No `artifactGC`**: Leave `artifactGC` unset in ConfigMap and WorkflowTemplates because SeaweedFS hits a deletion loop on directory artifacts (`argoproj/argo-workflows#15765` / `#14565`); rely on the 7-day BucketLifecyclePolicy on `argo-artifacts` documented via YAML comment in `artifact-repositories.yaml`.
- **NetworkPolicy**: Extend `argo-workflow-egress` in `k8s/devops/networkpolicy.yaml` with egress to namespace selector `kubernetes.io/metadata.name: object-store` on TCP 8333, keeping TCP 6443 intact and limiting access to pods matching `workflows.argoproj.io/workflow`.
- **Stack deployment and verification**: Register `artifact-repositories.yaml` and `workflowtemplate-argo-artifacts-test.yaml` in `k8s/devops/kustomization.yaml` and `PRODUCT_POST_HELM_BY_STACK["devops"]` (`src/devops_cli/commands/k8s/stack_lifecycle.py`), documented in `k8s/README.md` and proved via `kubectl kustomize`, `argo lint --offline`, `kubeconform`, `kube-linter`, and `devops k8s deploy-stack --stack devops --dry-run`.

## Rejected alternatives

- Adding `artifactGC` on completion (triggers upstream SeaweedFS GC loop on directory artifacts and adds GC pods/RBAC).
- Putting `object-store` egress on `devops-default-perimeter-egress` (exposes unrelated Service/Job pods rather than only Workflow pods).
- Using HTTP or OCI artifact repository types (unsupported in Argo Workflows v4.1.7).
- Writing a pytest manifest-value assertion or legacy gate module (removed by #6080 and #7229 in favor of pre-commit and validator commands).
