## Purpose

The OpenTofu child that `devops tf` starts: the environment that its root needs on top of the filtered environment, and the error lines that a command shows when the child fails.

## ADDED Requirements

### Requirement: In-cluster tofu gets the API server variables

The environment that `tf_child_env` builds for a root that declares `backend "kubernetes"` SHALL hold `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT`, each with the value that the environment of the process holds, when `KUBE_IN_CLUSTER_CONFIG` holds a value that OpenTofu reads as true (`true` or `1`).

#### Scenario: A true in-cluster setting
- **WHEN** a test calls `tf_child_env` for a root with `backend "kubernetes"` and the environment `KUBE_IN_CLUSTER_CONFIG=true`, `KUBERNETES_SERVICE_HOST=192.0.2.1` and `KUBERNETES_SERVICE_PORT=443`
- **THEN** the returned environment holds `KUBERNETES_SERVICE_HOST=192.0.2.1` and `KUBERNETES_SERVICE_PORT=443`

#### Scenario: The other true spelling
- **WHEN** a test calls `tf_child_env` for the same root and the environment `KUBE_IN_CLUSTER_CONFIG=1`, `KUBERNETES_SERVICE_HOST=192.0.2.1` and `KUBERNETES_SERVICE_PORT=443`
- **THEN** the returned environment holds `KUBERNETES_SERVICE_HOST=192.0.2.1` and `KUBERNETES_SERVICE_PORT=443`

### Requirement: A false in-cluster setting keeps the API server variables out

The environment that `tf_child_env` builds MUST NOT hold `KUBERNETES_SERVICE_HOST` or `KUBERNETES_SERVICE_PORT` when `KUBE_IN_CLUSTER_CONFIG` holds a value that OpenTofu reads as false, such as `false` or `0`, or a value that it refuses.

#### Scenario: A false in-cluster setting
- **WHEN** a test calls `tf_child_env` for a root with `backend "kubernetes"` and the environment `KUBE_IN_CLUSTER_CONFIG=false`, `KUBERNETES_SERVICE_HOST=192.0.2.1` and `KUBERNETES_SERVICE_PORT=443`
- **THEN** the returned environment holds neither `KUBERNETES_SERVICE_HOST` nor `KUBERNETES_SERVICE_PORT`

### Requirement: A root with no Kubernetes backend keeps the API server variables out

The environment that `tf_child_env` builds MUST NOT hold `KUBERNETES_SERVICE_HOST` or `KUBERNETES_SERVICE_PORT` for a root that does not declare `backend "kubernetes"`, and the ambient filter of `run_subprocess` MUST keep both names out of a child that no caller names them for.

#### Scenario: A root with `backend "local"`
- **WHEN** a test calls `tf_child_env` for a root with `backend "local"` and the environment `KUBE_IN_CLUSTER_CONFIG=true`, `KUBERNETES_SERVICE_HOST=192.0.2.1` and `KUBERNETES_SERVICE_PORT=443`
- **THEN** the returned environment holds neither `KUBERNETES_SERVICE_HOST` nor `KUBERNETES_SERVICE_PORT`

#### Scenario: The filtered environment of a child
- **WHEN** a test builds the environment of a child with `build_subprocess_env` under that same environment
- **THEN** the built environment holds neither `KUBERNETES_SERVICE_HOST` nor `KUBERNETES_SERVICE_PORT`

### Requirement: A failed tofu child shows its error lines

`devops tf init` and `devops tf plan` SHALL show the error lines of a tofu child that exits non-zero, or the stdout of that child when it writes no stderr, and SHALL exit with the status of that child, in place of the report of the process runner.

#### Scenario: A tofu child that writes an error line
- **WHEN** a test runs `devops tf init` and `devops tf plan` with a process fake whose `tofu` writes `Error: unable to load in-cluster configuration` to stderr and exits 1
- **THEN** the output of each command holds `Error: unable to load in-cluster configuration` and the command exits 1

#### Scenario: A plan that reports changes
- **WHEN** a test runs `devops tf plan` with `-detailed-exitcode` against a process fake whose `tofu plan` writes `Plan: 1 to add, 0 to change, 0 to destroy.` to stdout and exits 2
- **THEN** the output holds `Plan: 1 to add, 0 to change, 0 to destroy.` and the command exits 2
