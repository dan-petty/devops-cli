# k8s-environment-root Specification

## Purpose
The commands of devops-cli that read the environment tree of a cluster take its root from an option or from the project profile of an infra repo, never from a fixed folder of devops-cli, so the tree can live in another repository.

## Requirements

### Requirement: The environment tree comes from the option or the project profile
A command that reads the environment tree SHALL take its root from `--k8s-dir`, else from the profile fact `kubernetes.dir` of the repository that holds the current folder, else from the one entry of `infra.repos` whose checkout gives it. The source paths of the Applications SHALL be relative to the nearest folder at or above the root with `.git`, else to the parent of the root. With two such infra repos, or with no source, the command SHALL stop with a `ConfigurationError`.

#### Scenario: The option wins
- **WHEN** `--k8s-dir` names a copy of an environment tree outside any repository
- **THEN** the root is the copy, and the source paths are relative to its parent

#### Scenario: The profile of the current repository
- **WHEN** the current folder is in a checkout whose `.devops/project.toml` declares `[kubernetes] dir = "k8s"`
- **THEN** the root is `k8s` of that checkout

#### Scenario: One infra repo gives the tree
- **WHEN** the current repository gives no `kubernetes.dir`, and one infra repo checkout detects `k8s` from its `ansible.cfg`
- **THEN** the root is `k8s` of that checkout

#### Scenario: Two infra repos give a tree
- **WHEN** two infra repo checkouts give `kubernetes.dir`
- **THEN** the command stops and names both roots and `--k8s-dir`

#### Scenario: No source gives a tree
- **WHEN** no option, no current profile and no infra repo give a tree
- **THEN** the command stops and names `--k8s-dir`, `infra.repos` and `.devops/project.toml`

### Requirement: The commands read every path of the tree under its root
A command that reads the environment tree (the `devops k8s` stack, pin, lint and Ollama commands, `devops grafana dashboards`, `devops ai gateway render` and `devops argo`) SHALL read each file of the tree that no option of its own names under the root of the tree, such as the values files, the manifests, the gateway config, the dashboards folder and the Application folders.

#### Scenario: A copy of the tree gives the same deploy
- **WHEN** `devops k8s deploy-stack --stack all --dry-run` runs once with `--k8s-dir` at a fixture environment tree and once with `--k8s-dir` at a copy of it
- **THEN** both dry runs name the same releases, values files, manifests, kustomizations and post-Helm paths, each under its own root

#### Scenario: A copy of the tree gives the same dashboard lint
- **WHEN** `devops grafana dashboards lint --json` runs once on a fixture environment tree and once on a copy of it
- **THEN** both give the same report and exit code

#### Scenario: The default dashboard folders
- **WHEN** `devops grafana dashboards lint` runs with no path and with an environment tree in a checkout of devops-cli
- **THEN** it lints `monitoring/dashboards` of the tree and `dashboards` of the product base `k8s/devops` together

#### Scenario: A gateway render of another tree
- **WHEN** `devops ai gateway render --k8s-dir <copy>` runs with no file option
- **THEN** it reads and names the gateway config of the copy

#### Scenario: A lint with no target
- **WHEN** `devops k8s check-deprecated --dry-run` runs in a checkout whose profile declares `[kubernetes] dir = "cluster"`, and that folder holds an Application
- **THEN** the plan scans the folder `cluster` of the checkout

### Requirement: deploy-stack reads the product base apart from the tree
`devops k8s deploy-stack` and `teardown-stack` SHALL read the product base from `--product-dir`, else from `k8s/devops` of the repository that holds the current folder, and SHALL build it with Kustomize, as Argo CD builds it. When a selected stack has a product base and that folder is not a folder, the command SHALL exit 1 and name the folder and `--product-dir`. When that folder holds no kustomization, the command SHALL exit 1 and name the folder, `--product-dir` and the file.

#### Scenario: The product base stays in the checkout
- **WHEN** `devops k8s deploy-stack --stack all --k8s-dir <copy> --dry-run` runs in a checkout of devops-cli
- **THEN** the dry run names `k8s/devops` of the checkout as `product_dir`, and holds the key `product_base` with its two parts

#### Scenario: A product base with no kustomization
- **WHEN** `devops k8s deploy-stack --stack devops --dry-run --product-dir <folder>` runs on a folder that holds the files of a product base and no kustomization
- **THEN** it exits 1 and names the folder, `--product-dir` and `kustomization.yaml`

### Requirement: The names of live objects are settings
The names that devops-cli finds a live object by SHALL come from the settings `argocd.root_applications`, `gitea.applications`, `mattermost.team`, `cloudflare.access.application_name`, `cloudflare.access.allow_policy_name` and `cloudflare.access.bypass_policy_name`. Their defaults SHALL be the names of the live objects of the homelab.

#### Scenario: The defaults
- **WHEN** no source sets the six settings
- **THEN** they are `[bootstrap, cluster]`, `[gitea, gitea-manifests]`, `homelab`, `Homelab Ingress`, `Allow homelab authorized emails` and `homelab-public-ip-bypass`

#### Scenario: The root Application that gitops sync syncs
- **WHEN** `argocd.root_applications` is `[root, apps-of-apps]` and `devops argo cd gitops sync --dry-run` runs with no `--app-name`
- **THEN** the plan syncs `apps-of-apps`

#### Scenario: The Access names of the settings
- **WHEN** the settings name the application `Example Ingress` and the policies `Allow example emails` and `example-bypass`
- **THEN** the dry run of `devops cloudflare access apps sync` creates the application and the two policies with those names

#### Scenario: The Gitea Applications of the settings
- **WHEN** `gitea.applications` is `[forge]`
- **THEN** the dry run of `devops k8s doctor --stack gitea` reads the Application `forge` and no other Application

### Requirement: A command refuses a tree that does not hold what it reads
A command that needs a folder, an Application or a path of its own tables that the environment tree does not hold SHALL stop with a `ConfigurationError` that names the tree, the path, `--k8s-dir` and `infra.repos`. A command over the Argo CD Applications SHALL stop the same way when `argocd/apps` and `argocd/bootstrap` hold no Application. No command SHALL read another file in place of a missing one, or report success on such a tree.

#### Scenario: A tree with no Application
- **WHEN** `devops k8s lint`, `image-pins`, `catalog`, `check-deprecated`, `deploy-stack`, `teardown-stack` or `bootstrap`, also in a dry run, or `devops argo cd gitops drift` runs on a tree that holds only the folder `devops`
- **THEN** it exits non-zero and names `argocd/apps`, `--k8s-dir` and `infra.repos`

#### Scenario: A tree with no file that the command reads
- **WHEN** `devops k8s ollama prune --dry-run`, `devops ai gateway render`, `devops argo cd applications bootstrap-gitops --dry-run` or `devops grafana dashboards sync --dry-run` runs on such a tree
- **THEN** it exits non-zero and names the missing file or folder, `--k8s-dir` and `infra.repos`

#### Scenario: A tree that lacks a file of a stack
- **WHEN** `devops k8s deploy-stack` or `teardown-stack` runs, also in a dry run, on a tree with its Applications that lacks the root kustomization, or a manifest, a kustomization or a post-Helm path of a selected stack
- **THEN** it exits non-zero and names the missing path, and lists no path that is not there

#### Scenario: A checkout of devops-cli with no infra repo
- **WHEN** `devops k8s lint` runs with no `--k8s-dir` and no `infra.repos` in a checkout of devops-cli
- **THEN** it exits non-zero, because the checkout declares no `kubernetes.dir`

### Requirement: A watched path with nothing is not reported clean
`devops argo cd gitops drift` and `watch --once` SHALL stop with a `ConfigurationError` that names each watched path that holds no manifest and shows no change of one.

#### Scenario: A missing or empty folder
- **WHEN** the command runs with `--path` at a folder that holds a manifest and a folder that is missing or empty
- **THEN** it exits non-zero and does not report a clean tree

#### Scenario: A folder that lost its manifests
- **WHEN** `devops argo cd gitops drift --path <folder>` runs after each manifest of the saved baseline left the folder
- **THEN** it exits 0 and reports each one as deleted

#### Scenario: A deletion that removed the folder
- **WHEN** git holds the deletion of the last manifest of a watched folder, the folder is gone and no baseline is saved
- **THEN** the deletion is reported

#### Scenario: A refused watch
- **WHEN** `devops argo cd gitops watch --once` refuses a watched path
- **THEN** the saved baseline does not change, so a later run reports the drift of the other paths

### Requirement: Environment resolution does not inspect git status
`resolve_environment` SHALL return the `EnvironmentTree` from `infra.repos` without running local git status or upstream checks, writing stderr warnings, or raising `ConfigurationError` on behind, dirty, or `core.bare=true` checkouts.

#### Scenario: Dirty or behind infra checkout succeeds
- **WHEN** `resolve_environment` or `devops k8s push-secrets --dry-run` runs with an `infra.repos` checkout that has uncommitted changes, untracked files, or commits behind upstream
- **THEN** `resolve_environment` returns `EnvironmentTree(tree.root, tree.repo)` with zero `git` subprocess calls, zero warnings on stderr, and no `ConfigurationError`

### Requirement: The bootstrap applies the AppProjects of the tree first
`devops argo cd applications bootstrap-gitops` SHALL apply the file `appprojects.yaml` beside the root Application of the environment tree before that Application, through the apply path of the Application, when the folder holds it. A folder with no such file SHALL keep the single apply of the root Application.

#### Scenario: A tree with both files
- **WHEN** the command runs on a tree that holds `k8s/argocd/bootstrap/appprojects.yaml` and `k8s/argocd/bootstrap/bootstrap.yaml`, against the cluster fake that records each custom resource call
- **THEN** the cluster fake receives the AppProject apply before it receives the Application apply

#### Scenario: A tree without the projects file
- **WHEN** the command runs on a tree that holds `k8s/argocd/bootstrap/bootstrap.yaml` and no `k8s/argocd/bootstrap/appprojects.yaml`, against the cluster fake
- **THEN** the cluster fake receives one custom resource apply, and it is for the root Application

### Requirement: The bootstrap plan lists the AppProjects request first
`plan_argocd_bootstrap_gitops` SHALL build one `kubectl apply -f` request for each manifest that the bootstrap applies, the AppProjects file before the root Application. The dry run of the command SHALL list the requests in that order and send none of them.

#### Scenario: The plan of a folder with both files
- **WHEN** `plan_argocd_bootstrap_gitops` runs on a folder with both files
- **THEN** the plan holds two requests, and the request of `appprojects.yaml` comes first

#### Scenario: The plan of a folder without the projects file
- **WHEN** `plan_argocd_bootstrap_gitops` runs on a folder that holds `bootstrap.yaml` and no `appprojects.yaml`
- **THEN** the plan holds one request, and it names `bootstrap.yaml`

#### Scenario: The dry run of a tree with both files
- **WHEN** `devops argo cd applications bootstrap-gitops --dry-run` runs on a tree with both files
- **THEN** the output lists the AppProjects apply before the Application apply, and it sends no request

### Requirement: The product base is built with Kustomize
`devops k8s deploy-stack` SHALL build the folder of the product base of a selected stack with `kubectl kustomize` and SHALL apply each object of that build.

#### Scenario: A file that only the kustomization names
- **WHEN** a dry run of `devops k8s deploy-stack --stack devops --dry-run --product-dir <fixture>` runs on a fixture product base whose `kustomization.yaml` names one ConfigMap file that no constant of the module names
- **THEN** the plan lists the ConfigMap under `details.product_base.before_helm`

#### Scenario: The dry run builds the folder with no route to a host
- **WHEN** a dry run of `devops k8s deploy-stack --stack devops --dry-run --product-dir <fixture>` runs on a fixture product base with only local files, and then a real run on the same fixture
- **THEN** the dry run starts `kubectl kustomize` with the environment with no route to a host of the requirement "The stack dry runs build each folder with no route to a host that is not a loopback address" of `k8s-helm-deploy`, and the real run starts it with the normal environment

#### Scenario: A build that fails in a dry run
- **WHEN** the fixture product base names a remote base at `192.0.2.1`, so that its build fails with no route to a host
- **THEN** the dry run exits 0, lists no object under `details.product_base`, and gives the error of kubectl as one line under `details.product_base_failure`

### Requirement: The deploy keeps the order of the Kustomize build
`devops k8s deploy-stack` MUST apply the objects of the build of the product base in the order that the build gives them.

#### Scenario: A Middleware before the Ingress that names it
- **WHEN** a dry run of `devops k8s deploy-stack --stack devops --dry-run --product-dir <fixture>` runs on a fixture product base whose `kustomization.yaml` names the Ingress before the Middleware and whose `sortOptions` puts the kind `Middleware` first
- **THEN** the plan lists the Middleware before the Ingress under `details.product_base.before_helm`

### Requirement: The kustomization orders the base for the two order rules
`k8s/devops/kustomization.yaml` SHALL set `sortOptions.legacySortOptions.orderFirst` to the default Kustomize kinds with `NetworkPolicy` added after `PriorityClass`, and `orderLast` to `MutatingWebhookConfiguration` and `ValidatingWebhookConfiguration`. Argo CD SHALL build the same order, because it builds the same file.

#### Scenario: The order of the build of the base
- **WHEN** `uv run devops kustomize build k8s/devops` runs
- **THEN** it exits 0, the list `orderFirst` holds the 16 default kinds and the added kind (a custom `orderFirst` replaces the Kustomize defaults), and each PriorityClass and each NetworkPolicy comes before each Deployment and each CronJob
- **AND** each ServiceAccount, each ConfigMap, each PersistentVolumeClaim and each Service comes before each Deployment

### Requirement: The objects of a chart kind go after the Helm step
`devops k8s deploy-stack` SHALL apply each object of the build of the product base whose kind comes from the CRDs of a chart of the stack after the Helm releases of the selection, and each other object before them. It SHALL warn with `MESSAGES.k8s.post_helm_apply_failed` and skip the objects of a kind that the cluster does not serve.

#### Scenario: A WorkflowTemplate of the product base
- **WHEN** a dry run of `devops k8s deploy-stack --stack devops --dry-run --product-dir <fixture>` runs on a fixture product base that holds a WorkflowTemplate and a ConfigMap
- **THEN** the plan lists the ConfigMap under `details.product_base.before_helm` and the WorkflowTemplate under `details.product_base.after_helm`

#### Scenario: A cluster without the chart of the kind
- **WHEN** `devops k8s deploy-stack --stack devops` runs on a cluster that serves no `argoproj.io` kind
- **THEN** the command warns for each unserved kind, applies each other object, and exits 0

### Requirement: The teardown deletes the build of the product base in reverse
`devops k8s teardown-stack` SHALL delete the objects of the build of the product base in the reverse order of the applies of `deploy-stack`: first the objects of a chart kind, then the others, each part in reverse. It SHALL warn and skip the objects of a chart kind that `kubectl api-resources` does not list. A dry run SHALL list each object under `details.product_base_deletes`, in the order of the deletes, and SHALL give the error of a failed build under `details.product_base_failure`.

#### Scenario: The teardown of the fixture product base
- **WHEN** a dry run of `devops k8s teardown-stack --stack devops --dry-run --product-dir <fixture>` runs on the fixture product base of the deploy test
- **THEN** the plan lists the objects under `details.product_base_deletes` in the reverse order of `details.product_base` of the deploy dry run

#### Scenario: The teardown of a cluster without the chart of the kind
- **WHEN** the product base holds a CronWorkflow and a ConfigMap, the cluster does not serve the kind `CronWorkflow`, and `devops k8s teardown-stack --stack devops --k8s-dir <tree> --product-dir <product>` runs
- **THEN** the command warns that the cluster does not serve kind `CronWorkflow`, starts no delete of it, deletes the ConfigMap and exits 0

#### Scenario: Another API group is down
- **WHEN** `kubectl api-resources` prints the row of the kind `CronWorkflow` and exits 1, because an API group that the kind does not need is down, and the same command runs
- **THEN** the command deletes the CronWorkflow and the ConfigMap, prints no warning that the cluster does not serve the kind, and exits 0

### Requirement: The module holds no list of the files of the product base
`src/devops_cli/commands/k8s/stack_lifecycle.py` MUST hold no list of the files of the product base. The kustomization of the base SHALL be the one copy of that set, so a new file needs no line of the module.

#### Scenario: The constants of the product base
- **WHEN** a test reads the attributes of the module `devops_cli.commands.k8s.stack_lifecycle`
- **THEN** the module holds `PRODUCT_BASE_STACKS`, `PRODUCT_BASE_POST_HELM_KINDS` and `PRODUCT_OPTION`, and no other attribute whose name starts with `PRODUCT_`

### Requirement: The documents name the build of the product base
`k8s/README.md` and `docs/CLUSTER.md` SHALL name `k8s/devops/kustomization.yaml` as the source of the product base and the Kustomize build that `deploy-stack` makes of it. Neither document SHALL name a constant of the module that lists the files of the product base.

#### Scenario: The registration rule of the product base
- **WHEN** an operator greps `k8s/README.md` and `docs/CLUSTER.md` for a constant of the module that lists the files of the product base
- **THEN** the command prints no line

#### Scenario: The documents name the kustomization
- **WHEN** `git grep -n "k8s/devops/kustomization.yaml" k8s/README.md docs/CLUSTER.md` runs
- **THEN** it prints a line of `k8s/README.md` and a line of `docs/CLUSTER.md`

#### Scenario: The docs check passes
- **WHEN** `uv run devops docs check` runs
- **THEN** it exits 0, because each path that the two sentences name in a code span is one that the repository tracks

### Requirement: The documents name the dry run of a remote product base
`k8s/README.md` SHALL say that the dry run of a product base that names a remote base lists the failure and no object, because a dry run sends no request. It SHALL name `uv run devops kustomize build k8s/devops` as the build that gives the objects of the real base.

#### Scenario: The note of the dry run
- **WHEN** `grep -n "product_base_failure" k8s/README.md` runs
- **THEN** it prints a line of `k8s/README.md`
