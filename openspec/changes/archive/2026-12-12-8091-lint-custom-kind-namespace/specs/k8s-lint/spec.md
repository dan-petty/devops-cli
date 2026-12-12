## MODIFIED Requirements

### Requirement: A folder path source keeps the objects that the function would change
The lint MUST NOT send a Namespace or a ClusterRoleBinding to the `set-namespace` function: the function renames a Namespace to the namespace of its config and gives that namespace to the subjects of a ClusterRoleBinding, and Argo CD does neither. A `metadata.annotations` key with a null value counts as an empty mapping.

#### Scenario: A Namespace and a ClusterRoleBinding stay out
- **WHEN** The lint renders a folder path source that holds a Namespace `team`, a ClusterRoleBinding with a ServiceAccount subject in `team`, and a ServiceAccount with no namespace, and the process double answers as the real function does
- **THEN** the `ResourceList` of the call holds only the ServiceAccount, and the render holds the Namespace `team` and the subject in `team` unchanged

#### Scenario: A cluster role in a mixed folder
- **WHEN** The lint renders a folder path source that holds a ServiceAccount with no namespace and a ClusterRole
- **THEN** the render holds the ServiceAccount in the destination namespace and the ClusterRole with no namespace

#### Scenario: Null annotations
- **WHEN** The lint renders a folder path source that holds a ServiceAccount whose `metadata.annotations` has no value
- **THEN** the `ResourceList` of the call holds that ServiceAccount, and the render holds it with the destination namespace

## ADDED Requirements

### Requirement: A folder path source reads the scope of a custom kind from its CRD
The lint SHALL read `spec.group`, `spec.names.kind` and `spec.scope` of each CRD in the folder, give the destination namespace itself to a custom resource of a `Namespaced` kind without a function call, and leave a custom resource of a `Cluster` kind, or of a kind with no CRD in the folder, without a namespace.

#### Scenario: A namespaced custom kind
- **WHEN** The lint renders a folder path source that holds a CRD with `spec.scope: Namespaced` and a custom resource of its kind with no namespace, and the destination namespace is `web`
- **THEN** the render holds the custom resource with `metadata.namespace: web`, and the `ResourceList` of the function call, if any, does not hold it, and `uv run pytest tests/k8s/test_image_pins.py -k custom_kind` passes

#### Scenario: A cluster-scoped custom kind and a custom kind with no CRD
- **WHEN** The lint renders a folder path source that holds a CRD with `spec.scope: Cluster` and a custom resource of its kind, or a custom resource whose kind no CRD in the folder defines
- **THEN** the render holds the custom resource with no `metadata.namespace`, and `uv run pytest tests/k8s/test_image_pins.py -k custom_kind` passes
