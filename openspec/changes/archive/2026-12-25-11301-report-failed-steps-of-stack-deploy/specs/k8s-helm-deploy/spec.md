# Spec Delta

## ADDED Requirements

### Requirement: deploy-stack names a failed Helm repository, manifest file or Helm install and goes on
`devops k8s deploy-stack` SHALL go on after a failed `helm repo add`, after a failed `kubectl apply` of a manifest file and after a failed `helm upgrade --install` of a release. It SHALL print the name of the repository, of the file or of the release and the error text before the next step starts. It SHALL then print no `deployed` line and SHALL exit 1. A refused build, a refused product base, a refused kustomization and a failed Helm recovery SHALL stop the deploy.

#### Scenario: The name of a Helm repository has another URL
- **WHEN** `helm repo add qdrant <url>` exits 1 with `Error: repository name (qdrant) already exists, please specify a different name`, and `devops k8s deploy-stack --stack llm --k8s-dir <tree> --no-push-secrets` runs on a cluster without Argo CD
- **THEN** the command prints `Failed to add Helm repository qdrant: ` and that error, runs `helm repo update`, installs release `open-webui`, prints no `deployed` line and exits 1

#### Scenario: A manifest file is refused
- **WHEN** `kubectl apply -f <tree>/llm/networkpolicy.yaml` exits 1 with `refused: [/spec/ports] is not valid`, and `devops k8s deploy-stack --stack llm --k8s-dir <tree> --no-push-secrets` runs on a cluster without Argo CD
- **THEN** the command prints `Failed to apply manifest networkpolicy.yaml: refused: [/spec/ports] is not valid`, applies `<tree>/llm/valkey-devops.yaml`, starts the Helm installs, prints no `deployed` line and exits 1

#### Scenario: A rendered manifest file is refused
- **WHEN** `<tree>/llm/networkpolicy.yaml` holds `${DOMAIN}`, the same command runs with `--domain example.com`, and `kubectl apply -f -` of the rendered text exits 1 with that error
- **THEN** the output, the later steps and the exit code are those of the scenario above

#### Scenario: A Helm install fails
- **WHEN** `helm upgrade --install` of release `open-webui` exits 1 with `refused: [/spec/ports] is not valid`, and `devops k8s deploy-stack --stack llm --k8s-dir <tree> --no-push-secrets` runs on a cluster without Argo CD
- **THEN** the command prints `Failed to install open-webui: refused: [/spec/ports] is not valid`, installs release `qdrant`, runs the credentials step with `kubectl get pods -n llm -l app.kubernetes.io/name=open-webui`, prints no `deployed` line and exits 1

#### Scenario: A later step stops the deploy
- **WHEN** `helm upgrade --install` of release `mattermost-operator` exits 1 with `chart pull refused`, `kubectl apply -k <tree>/mattermost` exits 1, and `devops k8s deploy-stack --stack chat --k8s-dir <tree> --no-push-secrets` runs on a cluster without Argo CD
- **THEN** the command exits 1, and its output holds `Failed to install mattermost-operator: chart pull refused`

### Requirement: teardown-stack names a failed delete or uninstall and goes on
`devops k8s teardown-stack` SHALL go on after a failed `helm uninstall` and after a failed delete of the product base, of a build, of a path of `MANIFESTS_BY_STACK`, of a rendered ConfigMap, of a namespace or of the root kustomization. A failed render of the root kustomization is a failed delete. The command SHALL print the step and the error text before the next step starts. It SHALL then print no `torn down` line and SHALL exit 1.

#### Scenario: A manifest delete is refused
- **WHEN** `kubectl delete -f <tree>/ingress/open-webui-origins.yaml` exits 1 with `refused: [/spec/ports] is not valid`, and `devops k8s teardown-stack --stack llm --k8s-dir <tree>` runs
- **THEN** the command prints `Failed to delete manifest open-webui-origins.yaml: refused: [/spec/ports] is not valid`, deletes `<tree>/llm/networkpolicy.yaml`, prints no `torn down` line and exits 1

#### Scenario: A ConfigMap delete is refused
- **WHEN** `kubectl delete configmap devops-cli-config -n devops --ignore-not-found` exits 1 with an error text, and `devops k8s teardown-stack --stack devops --k8s-dir <tree>` runs
- **THEN** the command prints `Failed to delete ConfigMap devops/devops-cli-config: <error>`, deletes ConfigMap `devops-cli-config-sandbox`, prints no `torn down` line and exits 1

#### Scenario: A Helm uninstall fails
- **WHEN** `helm uninstall qdrant` exits 1, one time with an error text and one time with no text, and `devops k8s teardown-stack --stack llm --k8s-dir <tree>` runs
- **THEN** the command prints a line that starts with `Failed to uninstall qdrant:` and holds the error text, or `exit code 1`, uninstalls release `open-webui`, prints no `torn down` line and exits 1

#### Scenario: A namespace delete is refused
- **WHEN** `kubectl delete namespace argocd --ignore-not-found` exits 1 with an error text, and `devops k8s teardown-stack --stack infra --k8s-dir <tree>` runs
- **THEN** the command prints `Failed to delete namespace argocd: <error>`, deletes namespace `otel`, prints no `torn down` line and exits 1

#### Scenario: The render or the delete of the root kustomization fails
- **WHEN** `kubectl kustomize <tree>` exits 1 one time and `kubectl delete -f - --ignore-not-found` of its objects exits 1 one time, each with an error text, and `devops k8s teardown-stack --stack all --k8s-dir <tree>` runs each time
- **THEN** the command prints a line that starts with `Failed to delete the root kustomization: ` and holds the error text, prints no `torn down` line and exits 1

#### Scenario: The deletes of a build and of the product base are refused
- **WHEN** `kubectl delete -f - --ignore-not-found` exits 1 with an error text, and `devops k8s teardown-stack --stack devops --k8s-dir <tree>` runs
- **THEN** the command prints `Failed to delete the build of Application agents` and `Failed to delete the product base: <error>`, prints no `torn down` line and exits 1

### Requirement: An absent target and a Namespace that always stays are no failed step of the teardown
`devops k8s teardown-stack` SHALL give `--ignore-not-found` to each `kubectl delete`. It SHALL take a `helm uninstall` whose error ends with `release: not found` as done. It SHALL NOT give `--ignore-not-found` to Helm, because Helm then also ends with status 0 when the cluster refuses the read of the release. It SHALL leave the Namespaces `default`, `kube-system` and `kube-public` out of the delete of the root kustomization, because the API server never deletes them.

#### Scenario: The stack is gone
- **WHEN** no release and no object of stack `logging` exists, `helm uninstall` exits 1 with `release: not found`, `kubectl delete` exits 0 only with `--ignore-not-found`, and `devops k8s teardown-stack --stack logging --k8s-dir <tree>` runs
- **THEN** the command prints no failed step, prints `Kubernetes stack (logging) torn down.` and exits 0

#### Scenario: The cluster refuses the read of a Helm release
- **WHEN** `helm uninstall qdrant` exits 1 with `failed to query with labels: secrets is forbidden`, and `devops k8s teardown-stack --stack llm --k8s-dir <tree>` runs
- **THEN** the command prints a line that starts with `Failed to uninstall qdrant:` and holds the error text, prints no `torn down` line and exits 1

#### Scenario: The root kustomization holds Namespaces that always stay
- **WHEN** the root kustomization of `<tree>` holds the Namespaces `devops`, `default`, `kube-system` and `kube-public`, and `devops k8s teardown-stack --stack all --k8s-dir <tree>` runs
- **THEN** `kubectl delete -f - --ignore-not-found` gets only the Namespace `devops`, and the command prints `Kubernetes stack (all) torn down.` and exits 0
