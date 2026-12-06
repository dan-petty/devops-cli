## MODIFIED Requirements

### Requirement: deploy-stack reads the product base apart from the tree
`devops k8s deploy-stack` and `teardown-stack` SHALL read the product base from `--product-dir`, else from `k8s/devops` of the repository that holds the current folder, and SHALL build it with Kustomize, as Argo CD builds it. When a selected stack has a product base and that folder is not a folder, the command SHALL exit 1 and name the folder and `--product-dir`. When that folder holds no kustomization, the command SHALL exit 1 and name the folder, `--product-dir` and the file.

#### Scenario: The product base stays in the checkout
- **WHEN** `devops k8s deploy-stack --stack all --k8s-dir <copy> --dry-run` runs in a checkout of devops-cli
- **THEN** the dry run names `k8s/devops` of the checkout as `product_dir`, and holds the key `product_base` with its two parts

#### Scenario: A product base with no kustomization
- **WHEN** `devops k8s deploy-stack --stack devops --dry-run --product-dir <folder>` runs on a folder that holds the files of a product base and no kustomization
- **THEN** it exits 1 and names the folder, `--product-dir` and `kustomization.yaml`

## ADDED Requirements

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
`k8s/devops/kustomization.yaml` SHALL set `sortOptions.legacySortOptions.orderFirst` to `PriorityClass`, `NetworkPolicy` and `Middleware`, so the build puts each PriorityClass and each NetworkPolicy before the Deployments and the CronJobs, and Middleware `roadmap-service-rate-limit` before Ingress `roadmap-service` that names it. Argo CD SHALL build the same order, because it builds the same file.

#### Scenario: The order of the build of the base
- **WHEN** `uv run devops kustomize build k8s/devops` runs
- **THEN** it exits 0, each PriorityClass and each NetworkPolicy comes before each Deployment and each CronJob, and `Middleware` `roadmap-service-rate-limit` comes before `Ingress` `roadmap-service`

### Requirement: The objects of a chart kind go after the Helm step
`devops k8s deploy-stack` SHALL apply each object of the build of the product base whose kind comes from the CRDs of a chart of the stack after the Helm releases of the selection, and each other object before them. It SHALL warn with `MESSAGES.k8s.post_helm_apply_failed` and skip the objects of a kind that the cluster does not serve.

#### Scenario: A WorkflowTemplate of the product base
- **WHEN** a dry run of `devops k8s deploy-stack --stack devops --dry-run --product-dir <fixture>` runs on a fixture product base that holds a WorkflowTemplate and a ConfigMap
- **THEN** the plan lists the ConfigMap under `details.product_base.before_helm` and the WorkflowTemplate under `details.product_base.after_helm`

#### Scenario: A cluster without the chart of the kind
- **WHEN** `devops k8s deploy-stack --stack devops` runs on a cluster that serves no `argoproj.io` kind
- **THEN** the command warns for each unserved kind, applies each other object, and exits 0

### Requirement: The teardown deletes the build of the product base in reverse
`devops k8s teardown-stack` SHALL delete the objects of the build of the product base in the reverse order of the applies of `deploy-stack`: the objects of a chart kind first, then the objects that `deploy-stack` applies before the Helm step, each part in reverse. A dry run SHALL list them under `details.product_base_deletes`, in the order of the deletes, and SHALL give the error of a failed build under `details.product_base_failure`.

#### Scenario: The teardown of the fixture product base
- **WHEN** a dry run of `devops k8s teardown-stack --stack devops --dry-run --product-dir <fixture>` runs on the fixture product base of the deploy test
- **THEN** the plan lists the objects under `details.product_base_deletes` in the reverse order of `details.product_base` of the deploy dry run

### Requirement: The module holds no list of the files of the product base
`src/devops_cli/commands/k8s/stack_lifecycle.py` MUST hold no list of the files of the product base. The kustomization of the base SHALL be the one copy of that set, so a new file needs no line of the module.

#### Scenario: The two removed constants
- **WHEN** a test reads the attributes of the module `devops_cli.commands.k8s.stack_lifecycle`
- **THEN** the module holds neither `PRODUCT_MANIFESTS_BY_STACK` nor `PRODUCT_POST_HELM_BY_STACK`

### Requirement: The documents name the build of the product base
`k8s/README.md` and `docs/CLUSTER.md` SHALL name `k8s/devops/kustomization.yaml` as the source of the product base and the Kustomize build that `deploy-stack` makes of it. Neither document SHALL name `PRODUCT_MANIFESTS_BY_STACK` or `PRODUCT_POST_HELM_BY_STACK`.

#### Scenario: The registration rule of the product base
- **WHEN** `git grep -n "PRODUCT_MANIFESTS_BY_STACK\|PRODUCT_POST_HELM_BY_STACK" k8s/README.md docs/CLUSTER.md` runs
- **THEN** it prints nothing and exits non-zero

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
