## MODIFIED Requirements

### Requirement: The product base builds valkey-roadmap from the shared Valkey base
The folder `k8s/devops/valkey-roadmap` SHALL build the Valkey base of dan-petty/infra with the components `valkey-persistence`, `valkey-exporter` and `valkey-acl`, each pinned at the same release tag with `?ref=`. The repository SHALL hold no copy of the base and no Deployment of the store. `k8s/devops/kustomization.yaml` SHALL list the folder, and the build SHALL hold a Deployment and a Service with the name `valkey-roadmap` in namespace `devops`.

#### Scenario: The build of the product base
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- **THEN** the check builds `k8s/devops` with the folder `valkey-roadmap`, and passes

#### Scenario: The images of the store resolve
- **WHEN** a person runs `uv run devops k8s image-pins k8s/devops/valkey-roadmap`
- **THEN** the command resolves the image of Valkey and the image of the exporter in their registries, and exits 0

### Requirement: Only labelled pods of namespace devops reach valkey-roadmap
The network policies of the store SHALL admit to TCP 6379 only the pods of namespace `devops` with the label `valkey-client: "true"`, and to TCP 9121 only the pods of namespace `monitoring`. The pod of the store SHALL get no egress: `devops-default-perimeter-ingress` and `devops-default-perimeter-egress` SHALL NOT select a pod with the label `app.kubernetes.io/name: valkey`.

#### Scenario: The policies of the build
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- **THEN** both rows pass: each policy of the build has one type, and a policy selects the pod of the store

#### Scenario: A pod of another namespace
- **WHEN** after the merge a person starts a pod in a namespace other than `devops` and connects to `valkey-roadmap.devops.svc.cluster.local` on TCP 6379
- **THEN** the connection gets no answer
