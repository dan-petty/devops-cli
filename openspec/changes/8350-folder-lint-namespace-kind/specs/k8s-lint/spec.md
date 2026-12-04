## ADDED Requirements

### Requirement: A folder path source keeps the objects that the function would change
The lint MUST NOT send a Namespace or a ClusterRoleBinding to the `set-namespace` function: the function renames a Namespace to the namespace of its config and gives that namespace to the subjects of a ClusterRoleBinding, and Argo CD does neither. A `metadata.annotations` key with a null value counts as an empty mapping. Scope limit: the function gives a namespace only to a kind that it knows, so a custom resource of a kind that it does not know stays without a namespace in the render.

#### Scenario: A Namespace and a ClusterRoleBinding stay out
- **WHEN** The lint renders a folder path source that holds a Namespace `team`, a ClusterRoleBinding with a ServiceAccount subject in `team`, and a ServiceAccount with no namespace, and the process double answers as the real function does
- **THEN** the `ResourceList` of the call holds only the ServiceAccount, and the render holds the Namespace `team` and the subject in `team` unchanged

#### Scenario: A cluster role in a mixed folder
- **WHEN** The lint renders a folder path source that holds a ServiceAccount with no namespace and a ClusterRole
- **THEN** the render holds the ServiceAccount in the destination namespace and the ClusterRole with no namespace

#### Scenario: Null annotations
- **WHEN** The lint renders a folder path source that holds a ServiceAccount whose `metadata.annotations` has no value
- **THEN** the `ResourceList` of the call holds that ServiceAccount, and the render holds it with the destination namespace
