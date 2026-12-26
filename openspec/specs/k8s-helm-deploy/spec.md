# k8s-helm-deploy Specification

## Purpose
Automated Helm release deployment, version verification, state recovery, and resource ownership adoption for Kubernetes stacks.

## Requirements

### Requirement: Helm version requirement
The deployment process SHALL require Helm version 3.17 or later when deploying Helm releases. If the installed Helm version is older than 3.17, deployment SHALL abort with an error message naming the installed version.

#### Scenario: Helm version meets minimum requirement
- **WHEN** the installed Helm version is 3.17.0 or later and `devops k8s deploy-stack` runs
- **THEN** the version check succeeds and deployment continues

#### Scenario: Helm version is below minimum requirement
- **WHEN** the installed Helm version is 3.16.2 and `devops k8s deploy-stack` runs
- **THEN** deployment fails with an error stating that Helm 3.17 or later is required and naming version 3.16.2

### Requirement: Release status inspection and recovery
Before `helm upgrade --install`, the deployment process SHALL read the pending releases of each namespace with one `helm list -n <namespace> --pending -o json` call, and SHALL use that result for each release of the namespace. A `pending-install` release SHALL be uninstalled with `helm uninstall --wait --cascade foreground`. A `pending-upgrade` or `pending-rollback` release SHALL be rolled back with `helm rollback`. Each recovery command SHALL carry `--timeout <T>`.

#### Scenario: One read for each namespace
- **WHEN** `devops k8s deploy-stack` deploys two releases of one namespace
- **THEN** it runs one `helm list -n <namespace> --pending -o json` call for that namespace, before the first `helm upgrade --install` of the run

#### Scenario: Pending install release is uninstalled
- **WHEN** `helm list -n <namespace> --pending -o json` reports a release with status `pending-install`
- **THEN** the system runs `helm uninstall <release> -n <namespace> --wait --cascade foreground --timeout <T>` before the `helm upgrade --install` of that release

#### Scenario: Pending upgrade release is rolled back
- **WHEN** `helm list -n <namespace> --pending -o json` reports a release with status `pending-upgrade`
- **THEN** the system runs `helm rollback <release> -n <namespace> --timeout <T>` before the `helm upgrade --install` of that release

#### Scenario: Pending rollback release is rolled back
- **WHEN** `helm list -n <namespace> --pending -o json` reports a release with status `pending-rollback`
- **THEN** the system runs `helm rollback <release> -n <namespace> --timeout <T>` before the `helm upgrade --install` of that release

#### Scenario: No pending release runs no recovery
- **WHEN** `helm list -n <namespace> --pending -o json` prints `[]` for each namespace of the selection
- **THEN** the run starts no `helm rollback` and no `helm uninstall`, and it runs the `helm upgrade --install` of each release

#### Scenario: A failed rollback stops the deployment
- **WHEN** the pending release has status `pending-upgrade` and the `helm rollback` command exits non-zero
- **THEN** `devops k8s deploy-stack` exits 1 with one error line that names the release, and it runs no `helm upgrade --install` for that release

#### Scenario: A failed uninstall stops the deployment
- **WHEN** the pending release has status `pending-install` and the `helm uninstall` command exits non-zero
- **THEN** `devops k8s deploy-stack` exits 1 with one error line that names the release, and it runs no `helm upgrade --install` for that release

#### Scenario: The list read fails
- **WHEN** `helm list -n <namespace> --pending -o json` exits non-zero, prints no output, or prints JSON that is not a list
- **THEN** `devops k8s deploy-stack` exits 1 with one error line that names the namespace, and it runs no `helm upgrade --install`

### Requirement: Helm ownership adoption
Every `helm upgrade --install` invocation SHALL include `--take-ownership` to adopt existing unmanaged Kubernetes resources without manual annotation or labeling.

#### Scenario: Upgrade command includes take-ownership
- **WHEN** `devops k8s deploy-stack` executes a Helm release install or upgrade
- **THEN** the constructed `helm upgrade --install` command arguments include `--take-ownership`

### Requirement: Kubectl version skew notification
Before deploying stack resources or applying Helm releases, the deployment process SHALL check whether the version of the `kubectl` on PATH, from `kubectl version --client -o json`, is outside the supported minor version skew of the Kubernetes API server. If a skew is detected, the deployment SHALL print a warning message naming both versions and the supported range, and continue deployment.

#### Scenario: Skew detected before deployment
- **WHEN** `devops k8s deploy-stack` runs against a cluster whose API server minor differs from the minor of the `kubectl` on PATH by more than one
- **THEN** a warning message naming both versions and the supported range is emitted and the deployment continues

#### Scenario: No skew detected
- **WHEN** `devops k8s deploy-stack` runs against a cluster whose API server is within one minor version of the `kubectl` on PATH
- **THEN** no version skew warning is printed

### Requirement: Post-Helm custom resource CRD verification
The system SHALL check whether the cluster serves the kind of each post-Helm manifest file before executing deletion or deployment. When a cluster does not serve a post-Helm custom resource kind, `teardown-stack` SHALL skip deletion of that manifest and print a warning message. When a cluster does not serve a post-Helm custom resource kind during `deploy-stack`, the system SHALL skip applying that manifest and print a warning message.

#### Scenario: Teardown skips post-Helm manifest when CRD is not served
- **WHEN** `devops k8s teardown-stack` executes and the cluster `api-resources` does not include the manifest's kind
- **THEN** the system does not execute `kubectl delete` for that manifest, prints a warning naming the skipped manifest and unserved kind, and continues stack teardown

#### Scenario: Teardown deletes post-Helm manifest when CRD is served
- **WHEN** `devops k8s teardown-stack` executes and the cluster `api-resources` includes the manifest's kind
- **THEN** the system executes `kubectl delete -f <file> --ignore-not-found` for that manifest

#### Scenario: Deploy reports post-Helm manifest apply failure when CRD is not served
- **WHEN** `devops k8s deploy-stack` executes and the cluster `api-resources` does not include the manifest's kind
- **THEN** the system does not execute `kubectl apply` for that manifest, prints a warning naming the manifest and unserved kind, and continues stack deployment

### Requirement: deploy-stack installs each chart at the version that its Application pins
Each Helm release that `devops k8s deploy-stack` installs SHALL take its chart version from the `targetRevision` of the chart source of the Argo CD Application of the same name in the environment tree, so a cluster without Argo CD runs the same chart releases as the homelab. The code SHALL hold no chart version. A release that no Application pins SHALL stop the deploy before it touches the cluster.

#### Scenario: A chart update moves only the Application pin
- **WHEN** Renovate moves the `targetRevision` of the Application of a chart, and `deploy-stack` runs on that tree
- **THEN** the `helm upgrade --install` command of the release names the new version after `--version`, with no change of code

#### Scenario: A copy of the tree pins another version
- **WHEN** the Application `loki` of a copy of the tree pins `9.8.7`, and `devops k8s deploy-stack --stack logging --k8s-dir <copy> --dry-run` runs
- **THEN** the `helm upgrade --install` command of release `loki` holds `--version 9.8.7`

#### Scenario: No Application pins a release
- **WHEN** the tree holds no Application `loki`, and `devops k8s deploy-stack --stack logging --k8s-dir <copy> --dry-run` runs
- **THEN** the command exits 1, and the error names release `loki` and the Application folders

### Requirement: deploy-stack deploys the chat stack
The stack `chat` SHALL install Helm release `mattermost-operator`, and apply post-Helm kustomization `mattermost` of the environment tree after the Helm releases complete. The CloudNativePG operator that the `Cluster` of that kustomization needs SHALL be a release of stack `infra`.

#### Scenario: deploy-stack installs chat releases and post-helm kustomization
- **WHEN** a person runs `uv run devops k8s deploy-stack --stack chat --dry-run`
- **THEN** `helm_releases` is `mattermost-operator` with no `cloudnative-pg`, `post_helm` is the kustomization `mattermost` of the tree, and the command makes no request

### Requirement: deploy-stack installs the CloudNativePG operator with stack infra and applies the gateway database after the Helm releases
The stack `infra` SHALL install Helm release `cloudnative-pg` after `prometheus-operator-crds`. The stack `llm` SHALL apply `llm/gateway-db.yaml` of the environment tree as a post-Helm path, so the CloudNativePG CRD exists when the `Cluster` is applied. No other stack SHALL list the release.

#### Scenario: The operator has one stack and the database follows the Helm releases
- **WHEN** a test reads the stack tables of deploy-stack
- **THEN** `cloudnative-pg` is a release of stack `infra` and of no stack that holds a CloudNativePG `Cluster`, `llm/gateway-db.yaml` is a post-Helm path of stack `llm`

### Requirement: deploy-stack dry run lists the Helm repository commands
The dry run of `devops k8s deploy-stack` SHALL list, in the key `helm_commands` of its `details`, each `helm repo add <name> <url>` command of the selected stacks, in order, and then `helm repo update`, as argument lists. It SHALL list none of them for a stack without a repository. The dry run SHALL run no `helm` command.

#### Scenario: The logging stack dry run lists the repository add and update
- **WHEN** `devops k8s deploy-stack --stack logging --dry-run` runs
- **THEN** the first two entries of `details.helm_commands` are `["helm", "repo", "add", "grafana-community", "https://grafana-community.github.io/helm-charts"]` and `["helm", "repo", "update"]`

### Requirement: deploy-stack dry run lists the Helm upgrade commands
The dry run of `devops k8s deploy-stack` SHALL list, in `details.helm_commands` after the repository commands, one `helm upgrade --install` command for each release of the selected stacks, in the order of the real run. Each command SHALL carry the release name, the chart, the version, the namespace and `--values <file>` for each values file, in the order of the Application. It SHALL carry `--kube-context <context>` when a context is set, and `--wait --timeout <timeout>` when the run waits.

#### Scenario: The logging stack dry run lists the loki upgrade with chart and version
- **WHEN** `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --context ctx-example --dry-run` runs on a fixture tree
- **THEN** the last entry of `details.helm_commands` is `["helm", "upgrade", "--install", "--take-ownership", "loki", "grafana-community/loki", "--version", <the targetRevision of Application loki>, "--namespace", "logging", "--values", "<tmp>/env/logging/loki-values.yaml", "--kube-context", "ctx-example", "--wait", "--timeout", "10m"]`

#### Scenario: A dry run with no wait lists no wait flag
- **WHEN** `devops k8s deploy-stack --stack logging --context ctx-example --no-wait --dry-run` runs
- **THEN** the last entry of `details.helm_commands` holds neither `--wait` nor `--timeout`

#### Scenario: The prometheus release gets the environment values, then the product alert rules
- **WHEN** `devops k8s deploy-stack --stack infra --k8s-dir <tmp>/env --dry-run` runs on a tree whose Applications pin each chart of stack `infra`, and the chart source of Application `prometheus` lists `$values/env/monitoring/prometheus-values.yaml` and then `$values/env/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** the `helm upgrade` command of release `prometheus` names `<tmp>/env/monitoring/prometheus-values.yaml`, then `<tmp>/env/devops/monitoring/prometheus-rules-values.yaml`, each after `--values`, and the version that its Application pins

### Requirement: The Helm commands of a deploy-stack dry run are those of the real run
The `helm repo` and `helm upgrade` commands in `details.helm_commands` of a `devops k8s deploy-stack` dry run SHALL be built by the builders that the real run uses, so that the real run starts the same argument lists, in the same order, for the same options on Helm 3 and a cluster without unready nodes. The dry run reads no node state. For a DaemonSet release on a cluster with unready nodes, the real run omits `--wait` and the dry run lists it.

#### Scenario: The real run starts the commands that the dry run lists
- **WHEN** `devops k8s deploy-stack --stack logging --context ctx-example --no-wait --no-push-secrets` runs against a process double that answers Helm 3.17.0 and a ready cluster, and the same command runs with `--dry-run`
- **THEN** the `helm repo` and `helm upgrade` commands that the process double recorded equal `details.helm_commands` of the dry run

### Requirement: deploy-stack dry run lists the Helm commands as for Helm 3
The dry run of `devops k8s deploy-stack` SHALL NOT run `helm version`. It SHALL list each `helm upgrade --install` command without `--force-conflicts`, the flag that the real run adds on Helm 4 or later.

#### Scenario: The dry run starts no process
- **WHEN** `devops k8s deploy-stack --stack logging --dry-run` runs against a process double
- **THEN** the double records no `helm` command and `details.helm_commands` holds no `--force-conflicts`

### Requirement: deploy-stack installs cert-manager and the Barman Cloud plugin with stack infra after the operator
The stack `infra` SHALL install Helm release `cert-manager` in namespace `cert-manager`, and Helm release `plugin-barman-cloud` in the namespace of release `cloudnative-pg`, after both `cloudnative-pg` and `cert-manager`. No other stack SHALL list the three releases. Argo CD SHALL sync Application `plugin-barman-cloud` in a later sync wave than Application `cert-manager`.

#### Scenario: The plugin follows the operator and cert-manager in stack infra
- **WHEN** a person runs `uv run devops k8s deploy-stack --stack infra --dry-run`
- **THEN** `helm_releases` lists `cloudnative-pg` and `cert-manager` before `plugin-barman-cloud`, and the Helm command of `plugin-barman-cloud` names namespace `cnpg-system`, the namespace of `cloudnative-pg`
- **AND** the dry run of each other stack lists none of the three releases

#### Scenario: Argo CD syncs the plugin after cert-manager
- **WHEN** Argo CD syncs Application `cluster`, and a person runs `kubectl -n argocd get applications cert-manager plugin-barman-cloud`
- **THEN** both Applications are `Synced` and `Healthy`, and the sync of `plugin-barman-cloud` reports no missing cert-manager resource

### Requirement: deploy-stack gives each chart the values files of its Application
Each Helm release that `devops k8s deploy-stack` installs SHALL take its values files from `helm.valueFiles` of the chart source of the Argo CD Application of the same name in the environment tree, in their order, so a cluster without Argo CD installs each chart with the values that Argo CD syncs. The code SHALL hold no list of values files. A values file `$<ref>/<path>` SHALL name the file `<path>` of the source of the Application whose `ref` is `<ref>`.

#### Scenario: A values template of another repository comes before the environment values
- **WHEN** the chart source of Application `loki` of a tree `<tmp>/env` lists `$infra/helm/loki/values.yaml` and then `$values/env/logging/loki-values.yaml`, its `infra` source is `https://example.com/infra.git` at `v1.0.0`, its `values` source is the repository of the tree, and `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --dry-run` runs
- **THEN** the `helm upgrade --install` command of release `loki` gives `--values <fetch>/helm/loki/values.yaml` and then `--values <tmp>/env/logging/loki-values.yaml`

### Requirement: deploy-stack fetches the values files of another repository before it touches the cluster
`devops k8s deploy-stack` SHALL read a values file of the source that is the `origin` of the checkout of the tree in that checkout. It SHALL fetch the repository of another source at its `targetRevision` before the deploy touches the cluster, and SHALL keep the fetched files until the Helm releases are installed. A dry run SHALL fetch nothing and SHALL list, in `details.source_fetches`, each git command of the fetches that the real run makes.

#### Scenario: The dry run lists the fetch of the values template
- **WHEN** the Application `loki` of a tree `<tmp>/env` names `$infra/helm/loki/values.yaml`, its `infra` source is `https://example.com/infra.git` at `v1.0.0`, and `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --dry-run` runs
- **THEN** `details.source_fetches` gives the `git init` of `<fetch>`, the shallow `git fetch` of `https://example.com/infra` at `v1.0.0` and the checkout of `FETCH_HEAD`, and the command starts no git fetch

### Requirement: deploy-stack applies the builds of the path sources of the Applications of each stack
`devops k8s deploy-stack` SHALL build each path source of each Argo CD Application that `APPLICATIONS_BY_STACK` names for a selected stack, with Kustomize. A source of the `origin` of the checkout of the tree SHALL read the checkout, and a source of another repository SHALL be fetched at its `targetRevision` before the deploy touches the cluster. The deploy SHALL apply each build that holds an object with `kubectl apply -f -` before the charts.

#### Scenario: The build of a path source with a component is applied before the charts
- **WHEN** the tree `<tmp>/env` holds the Application `logging` with the path source `env/logging`, whose kustomization takes the local component `env/components/perimeter`, `kubectl kustomize` of `<tmp>/env/logging` gives two NetworkPolicies, and `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --no-push-secrets` runs on a cluster without Argo CD
- **THEN** the deploy starts `kubectl apply -f -` with the build as input before the `helm upgrade` of release `loki`

### Requirement: deploy-stack stops when the cluster refuses a build
When `kubectl apply -f -` of a build exits with an error, `devops k8s deploy-stack` SHALL exit 1 with the reason of kubectl, and SHALL install no chart.

#### Scenario: A refused build stops the deploy before the charts
- **WHEN** the tree `<tmp>/env` holds the Application `logging` of the scenario above, kubectl refuses `kubectl apply -f -` with `admission denied`, and `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --no-push-secrets` runs on a cluster without Argo CD
- **THEN** the command exits 1, prints `admission denied`, and starts no `helm upgrade`

### Requirement: teardown-stack deletes the builds of the path sources
`devops k8s teardown-stack` SHALL build the same path sources as `deploy-stack`, and SHALL delete each build that holds an object with `kubectl delete -f - --ignore-not-found`, in the reverse order of the deploy, before the manifest paths and the Helm uninstalls. When kubectl refuses a delete, the teardown SHALL print the reason and go on. When a build fails, the teardown SHALL exit 1 with the reason before it deletes an object or uninstalls a chart.

#### Scenario: The teardown deletes the build before the chart
- **WHEN** the tree `<tmp>/env` holds the Application `logging` of the scenario above, and `devops k8s teardown-stack --stack logging --k8s-dir <tmp>/env` runs on a cluster without Argo CD
- **THEN** the teardown starts `kubectl delete -f - --ignore-not-found` with the build as input before the `helm uninstall` of release `loki`

#### Scenario: A failed build stops the teardown
- **WHEN** the tree `<tmp>/env` holds the Application `logging` of the scenario above, `kubectl kustomize` of `<tmp>/env/logging` exits 1 with `missing resource`, and `devops k8s teardown-stack --stack logging --k8s-dir <tmp>/env` runs on a cluster without Argo CD
- **THEN** the command exits 1, prints `missing resource`, and starts no `kubectl delete` and no `helm` command

### Requirement: deploy-stack stops on an Application that the tree does not hold
When the tree holds no Application of a name that `APPLICATIONS_BY_STACK` gives for a selected stack, `devops k8s deploy-stack` and `devops k8s teardown-stack` SHALL exit 1 and name the Application before they touch the cluster.

#### Scenario: A tree with no Application of the table
- **WHEN** the tree `<tmp>/env` holds the Application `loki` and no Application `logging`, and `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --dry-run` runs
- **THEN** the command exits 1 and names the Application `logging`

### Requirement: The stack commands build no path out of the repository of the source
When the `path` of a path source goes out of the folder of its repository, `devops k8s deploy-stack` and `devops k8s teardown-stack` SHALL exit 1 and name the path before they build a folder or touch the cluster, because Argo CD builds no such path. So a dry run reads no folder outside the checkout.

#### Scenario: A path source out of the repository stops the dry runs
- **WHEN** the path source of the Application `logging` of the tree `<tmp>/repo/env` is `../outside`, the folder `<tmp>/outside` holds a kustomization, and `devops k8s deploy-stack` and `devops k8s teardown-stack` run with `--stack logging --k8s-dir <tmp>/repo/env --dry-run`
- **THEN** each command exits 1, names `../outside`, and starts no `kubectl kustomize`

### Requirement: The deploy-stack dry run lists the objects of each build
The dry run of `devops k8s deploy-stack` SHALL build each path source of the checkout as a local read. It SHALL list in `details.path_sources`, in the order of the deploy, the key `<application>: <path>` of each build with its objects: `<kind> <namespace>/<name>`, or `<kind> <name>` for an object with no namespace in the build. The dry run of `devops k8s teardown-stack` SHALL list the same entries in `details.path_source_deletes`, in the order of the deletes.

#### Scenario: The dry run lists the objects of the build of a component
- **WHEN** the tree `<tmp>/env` holds the Application `logging` with the path source `env/logging`, `kubectl kustomize` of `<tmp>/env/logging` gives the NetworkPolicy `logging/loki-perimeter` and the NetworkPolicy `logging/default-deny` of the component, and `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --dry-run` runs
- **THEN** `details.path_sources` is the one entry `logging: env/logging` with `NetworkPolicy logging/loki-perimeter` and `NetworkPolicy logging/default-deny`, and the command starts `kubectl kustomize` only as a local read

#### Scenario: The teardown dry run lists the builds in the order of the deletes
- **WHEN** the Application `logging` of the tree `<tmp>/env` has the path sources `env/logging` and `env/extra`, and `devops k8s deploy-stack` and `devops k8s teardown-stack` run with `--stack logging --k8s-dir <tmp>/env --dry-run`
- **THEN** `details.path_sources` gives `logging: env/logging` and then `logging: env/extra`, and `details.path_source_deletes` gives `logging: env/extra` and then `logging: env/logging`

### Requirement: The deploy-stack dry run fetches no path source of another repository
For a path source of another repository, the dry run of `devops k8s deploy-stack` SHALL fetch nothing and build nothing. It SHALL list the fetch in `details.source_fetches`, and SHALL give `null` as the objects of the source in `details.path_sources`.

#### Scenario: The dry run lists the fetch of a path source
- **WHEN** the path source of the Application `logging` of the tree `<tmp>/env` is `k8s/logging` of `https://example.com/infra.git` at `v1.0.0`, and `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --dry-run` runs
- **THEN** the entry of `details.path_sources` gives `null` as its objects, `details.source_fetches` lists the fetch of `https://example.com/infra` at `v1.0.0`, and the command starts no git fetch and no `kubectl kustomize`

### Requirement: The stack dry runs build each folder with no route to a host that is not a loopback address
The dry runs of `devops k8s deploy-stack` and `devops k8s teardown-stack` SHALL start `kubectl kustomize` with no route to a host that is not a loopback address: `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` and their lower-case names point to the closed port `127.0.0.1:9`, `NO_PROXY` and `no_proxy` are empty, and `GIT_ALLOW_PROTOCOL=file`, `GIT_SSH_COMMAND=false`, `GIT_TERMINAL_PROMPT=0` and `GIT_CONFIG_NOSYSTEM=1` keep git to local repositories. A real run SHALL use the normal environment.

#### Scenario: Only a dry-run build gets the environment with no route
- **WHEN** the tree `<tmp>/env` holds the Application `logging` with the path source `env/logging`, and `devops k8s deploy-stack` and `devops k8s teardown-stack` run with `--stack logging --k8s-dir <tmp>/env`, first with `--dry-run` and then on a cluster without Argo CD
- **THEN** each dry run starts `kubectl kustomize` with the environment above, and each real run starts it with no environment of its own

#### Scenario: A remote target fails the dry-run build at once
- **WHEN** the kustomization of `env/logging` names a remote target at `192.0.2.1`: a remote base by an https URL, a `git::` URL, an ssh URL or the SCP form, a remote base by a path on `github.com`, the `path` of a PatchTransformer inline, in a local file of `transformers` or in `patches`, or a file or an env file with `?ref=main` of a ConfigMapGenerator, and `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --dry-run` runs with the real `kubectl kustomize`
- **THEN** the build fails within 30 seconds, far below the TCP connect timeout of an address with no route, with the `proxyconnect` error of Go or with a refused git transport, and the command exits 0, gives `null` as the objects of `logging: env/logging`, and lists `logging: env/logging` in `details.kustomize_fetches` with that error

#### Scenario: A folder with only local bases and components
- **WHEN** the path source `env/logging` takes only the local component `../components/perimeter`, and `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --dry-run` runs
- **THEN** the command builds the folder with `kubectl kustomize` as a local read, and `details.kustomize_fetches` is empty

### Requirement: The stack dry runs download an http or https URL of a loopback address
Go sends an http or https request to `localhost` or to a loopback address with no proxy (`golang.org/x/net/http/httpproxy`), and no environment key changes this. So the stack dry runs download each http or https URL of a loopback address, also of a remote base, which Kustomize first loads as a file. Such a request can reach a `kubectl port-forward` or a tunnel to a cluster. A git remote at any address, a loopback address included, SHALL fail the dry-run build with a refused transport.

#### Scenario: A file at a loopback address
- **WHEN** a server of the test at `127.0.0.1` gives the ConfigMap `loki-extra`, the kustomization of `env/logging` names its URL, and `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --dry-run` runs with the real `kubectl kustomize`
- **THEN** the command exits 0, lists `ConfigMap loki-extra` as the objects of `logging: env/logging`, and `details.kustomize_fetches` is empty

#### Scenario: A git remote at a loopback address fails the dry-run build
- **WHEN** the kustomization of `env/logging` names the remote base `ssh://git@127.0.0.1/example/infra.git//k8s/loki?ref=main`, and `devops k8s deploy-stack --stack logging --k8s-dir <tmp>/env --dry-run` runs with the real `kubectl kustomize`
- **THEN** the build fails with the refused transport `ssh`, and the command exits 0 and lists `logging: env/logging` in `details.kustomize_fetches` with that error

### Requirement: The stack dry runs list a failed build and go on
When a build of a path source fails in the dry run of `devops k8s deploy-stack` or `devops k8s teardown-stack`, the dry run SHALL give `null` as its objects, SHALL list the key of the build in `details.kustomize_fetches` with the error of kubectl as one line, from its prefix `error:` (followed by a space) to its end, and SHALL go on. The real run SHALL stop on a failed build, as before.

#### Scenario: A failed dry-run build is listed and the dry runs go on
- **WHEN** `kubectl kustomize` of `<tmp>/env/logging` exits 1 with a warning of Kustomize and then the error of kubectl over several lines, and `devops k8s deploy-stack` and `devops k8s teardown-stack` run with `--stack logging --k8s-dir <tmp>/env --dry-run`
- **THEN** both commands exit 0, give `null` as the objects of `logging: env/logging`, and list `logging: env/logging` in `details.kustomize_fetches` with the error of kubectl as one line, which ends with the cause

### Requirement: A native deploy applies no GPU feature discovery
`devops k8s deploy-stack` of the stacks `infra` and `all` SHALL apply the kustomization `monitoring` of the environment tree and SHALL NOT apply a kustomization `gpu-feature-discovery`.

#### Scenario: Dry run of the infra stack
- **WHEN** a person runs `devops k8s deploy-stack --stack infra --k8s-dir <tree> --dry-run`
- **THEN** the listed kustomizations after the root one are `<tree>/monitoring` only

### Requirement: deploy-stack installs the store with stack infra
`devops k8s deploy-stack --stack infra` SHALL add the chart repository `seaweedfs-operator`, SHALL install release `seaweedfs-operator` into namespace `object-store` after release `cert-manager`, and SHALL apply `object-store` as the sole post-Helm path of `POST_HELM_BY_STACK["infra"]` after the charts (without requiring `argo-workflows/workflowtemplate-version.yaml`). No other stack SHALL list the release.

#### Scenario: The stack tables
- **WHEN** a test reads `HELM_REPOS_BY_STACK`, `HELM_RELEASES_BY_STACK` and `POST_HELM_BY_STACK`
- **THEN** stack `infra` holds the repository, the release in `object-store` after `cert-manager`, and `POST_HELM_BY_STACK["infra"]` equals `(Path("object-store"),)` with no `workflowtemplate-version.yaml`, and no other stack holds the release

### Requirement: deploy-stack installs Loki from the open-source chart
The `logging` stack of `devops k8s deploy-stack` SHALL add the repository `https://grafana-community.github.io/helm-charts` as `grafana-community`, and SHALL install chart `grafana-community/loki` into namespace `logging` at the version that Application `loki` of the environment tree pins.

#### Scenario: A dry run of the logging stack
- **WHEN** `devops k8s deploy-stack --stack logging --k8s-dir <tree> --dry-run` runs on a fixture tree
- **THEN** its `helm_commands` add the repository `grafana-community` and install `grafana-community/loki` into namespace `logging` with the `targetRevision` of Application `loki`

### Requirement: The stack commands read a plain equals of a path build as a string
`devops k8s deploy-stack` and `devops k8s teardown-stack` SHALL load the Kustomize build of a path source with the shared safe loader, which reads a plain scalar `=` as the string `"="`, as Kubernetes reads it.

#### Scenario: The dry run lists a build that holds a plain equals
- **WHEN** the dry run of `devops k8s deploy-stack` builds a path source whose build holds a NetworkPolicy and a CustomResourceDefinition whose enum lists `- =` and `- =~`
- **THEN** the command exits 0, and `details.path_sources` lists the NetworkPolicy and the CustomResourceDefinition of the build

### Requirement: Stack commands refuse an environment tree missing an Application values file
Both `devops k8s deploy-stack` and `devops k8s teardown-stack` (in dry-run and real modes) SHALL validate every Argo CD Application chart source in `EnvironmentTree.application_dirs` before collecting targets or running kubectl or helm, and MUST raise `ConfigurationError` naming every missing values file inside `EnvironmentTree.root`.

#### Scenario: Missing in-tree values files in dry run and real mode
- **WHEN** Application chart sources name two absent values files under the environment tree and a test runs `deploy-stack` or `teardown-stack` with or without `--dry-run`
- **THEN** the command stops with `ConfigurationError`, names both absent paths, and runs no kubectl or helm call

### Requirement: Outside-tree and non-origin values files are skipped offline
The values-file check SHALL skip any values file resolving outside `EnvironmentTree.root` or referencing a non-origin `$<ref>` source without fetching external repositories.

#### Scenario: Absent outside path and non-origin ref pass with present in-tree file
- **WHEN** Application chart sources name an absent `$other/helm/values.yaml`, an absent path outside the environment tree root, and a present in-tree values file
- **THEN** the values-file check passes without error and without fetching any external repository

### Requirement: deploy-stack installs trivy-operator with stack infra
The stack `infra` SHALL list `aquasecurity` at `https://aquasecurity.github.io/helm-charts/` and release `trivy-operator` (`aquasecurity/trivy-operator`, namespace `trivy-system`) without a `version` key. The chart version SHALL come from the `trivy-operator` Application in `--k8s-dir`. No `trivy-operator` or `trivy-system` entry SHALL be added to Applications, manifests, or teardown namespaces.

#### Scenario: Deploy-stack tables hold aquasecurity and trivy-operator
- **WHEN** a test reads `HELM_REPOS_BY_STACK['infra']['aquasecurity']`, `HELM_RELEASES_BY_STACK['infra']`, `APPLICATIONS_BY_STACK['infra']`, `MANIFESTS_BY_STACK['infra']`, and `_teardown_namespaces`
- **THEN** `HELM_REPOS_BY_STACK['infra']['aquasecurity']` is `https://aquasecurity.github.io/helm-charts/`, `HELM_RELEASES_BY_STACK['infra']` has a `trivy-operator` entry with chart `aquasecurity/trivy-operator`, namespace `trivy-system`, and no `version` key, and the Application, manifest, and teardown tables hold neither `trivy-operator` nor `trivy-system`

#### Scenario: Release lookup uses the Application version
- **WHEN** a test writes a temporary environment tree with a `trivy-operator` Application at `targetRevision` `0.38.1` and runs `uv run devops k8s deploy-stack --stack infra --dry-run --k8s-dir <dir>`
- **THEN** the command exits 0 and its output lists version `0.38.1` for release `trivy-operator`

### Requirement: SECURITY.md records trivy-system TCP 443 egress
`SECURITY.md` SHALL hold a TCP 443 egress row from namespace `trivy-system` to `mirror.gcr.io` and the scanned image registries.

#### Scenario: Docs check accepts the egress record
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs
- **THEN** the docs check exits 0 and `SECURITY.md` holds a row naming `trivy-system`, `mirror.gcr.io`, and TCP 443

### Requirement: Helm operation time limit
`devops k8s deploy-stack` SHALL accept `--timeout` only as a Go duration of more than zero, and SHALL give each `helm upgrade`, `helm rollback` and `helm uninstall` child process a timeout of three times the value of `--timeout` plus 120 seconds.

#### Scenario: A refused timeout value
- **WHEN** `devops k8s deploy-stack` runs with `--timeout 0`, `--timeout -5m` or `--timeout nope`
- **THEN** it exits 2 with a usage error that names the option, before it starts any child process

#### Scenario: Helm gets Go duration units only
- **WHEN** `devops k8s deploy-stack --timeout 1d` runs
- **THEN** each `helm upgrade --install`, `helm rollback` and `helm uninstall` command that carries `--timeout` carries `--timeout 24h`, and no Helm command carries a unit that Go refuses

#### Scenario: The default timeout bounds each child
- **WHEN** `devops k8s deploy-stack` runs with the default `--timeout 10m`
- **THEN** the timeout of each `helm upgrade`, `helm rollback` and `helm uninstall` child process is 1,920 s

### Requirement: deploy-stack names a failed Helm repository, manifest file or Helm install and goes on
`devops k8s deploy-stack` SHALL go on after a failed `helm repo add`, after a failed `kubectl apply` of a manifest file and after a failed `helm upgrade --install` of a release. It SHALL print the name of the repository, of the file or of the release and the error text before the next step starts. It SHALL then print no `deployed` line and SHALL exit 1. A refused build, a refused product base, a refused kustomization and a failed Helm recovery SHALL stop the deploy.

#### Scenario: The name of a Helm repository has another URL
- **WHEN** `helm repo add qdrant <url>` exits 1 with `Error: repository name (qdrant) already exists, please specify a different name`, and `devops k8s deploy-stack --stack llm --k8s-dir <tree> --no-push-secrets` runs on a cluster without Argo CD
- **THEN** the command prints `Failed to add Helm repository qdrant:` and that error, runs `helm repo update`, installs release `open-webui`, prints no `deployed` line and exits 1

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
- **THEN** the command prints a line that starts with `Failed to delete the root kustomization:` and holds the error text, prints no `torn down` line and exits 1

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

### Requirement: deploy-stack applies the TEI servers with stack llm
The stack `llm` SHALL apply `llm/tei-embedding.yaml` of the environment tree before the Helm releases. It SHALL apply `llm/tei-reranker.yaml` as a post-Helm path, because the file also holds a `PodMonitor`.

#### Scenario: The dry run lists both files
- **WHEN** `devops k8s deploy-stack --stack llm --k8s-dir <tree> --dry-run` runs on an environment tree that holds both files
- **THEN** the command exits 0, `details.manifests` lists `<tree>/llm/tei-embedding.yaml`, and the list of the post-Helm paths holds `<tree>/llm/tei-reranker.yaml`
