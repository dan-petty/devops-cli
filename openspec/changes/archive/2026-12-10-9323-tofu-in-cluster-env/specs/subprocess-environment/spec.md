## ADDED Requirements

### Requirement: In-cluster OpenTofu child gets the API server variables

The child environment that `tf_child_env` builds for a root with `backend "kubernetes"` SHALL hold `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` from the environment when `KUBE_IN_CLUSTER_CONFIG` is `true` or `1`. It MUST NOT hold them for a root with no `backend "kubernetes"`, or when `KUBE_IN_CLUSTER_CONFIG` has another value. The child still gets no `KUBE_TOKEN` and no `KUBE_HOST`, and `DEFAULT_ALLOWED_ENV_VARS` does not hold the two names.

#### Scenario: In-cluster root with a Kubernetes backend

- **WHEN** the environment holds `KUBE_IN_CLUSTER_CONFIG=true`, `KUBERNETES_SERVICE_HOST=192.0.2.1`, `KUBERNETES_SERVICE_PORT=443`, `KUBE_TOKEN` and `KUBE_HOST`, and `build_subprocess_env` gets `tf_child_env` of a root with `backend "kubernetes"`
- **THEN** the child environment holds `KUBERNETES_SERVICE_HOST=192.0.2.1` and `KUBERNETES_SERVICE_PORT=443`, and holds neither `KUBE_TOKEN` nor `KUBE_HOST`

#### Scenario: Root with no Kubernetes backend

- **WHEN** the environment holds the same variables, and `build_subprocess_env` gets `tf_child_env` of a root with `backend "local"`
- **THEN** the child environment holds neither `KUBERNETES_SERVICE_HOST` nor `KUBERNETES_SERVICE_PORT`

#### Scenario: In-cluster configuration off

- **WHEN** the environment holds `KUBE_IN_CLUSTER_CONFIG=false` and the two API server variables, and `tf_child_env` runs for a root with `backend "kubernetes"`
- **THEN** the result holds neither `KUBERNETES_SERVICE_HOST` nor `KUBERNETES_SERVICE_PORT`
