# Design

## Decisions

- **Exclude the kinds Namespace and ClusterRoleBinding by name.**: The real run changes only these two cluster-scoped kinds, and every other cluster-scoped kind that it knows stays as sent. A set of two names in `image_pins.py` is the smallest control. A test with a double that behaves as the real function fails when either kind reaches it.
- **Treat null `metadata.annotations` as an empty mapping.**: Kubernetes reads `annotations:` with no value as an empty mapping. The step builds the annotation map with the index key from that mapping.
- **Run the function with `DEFAULT_DOCKER_TIMEOUT_SECONDS`.**: The constant (300 s) exists for container engine calls. The 30 minute subprocess timeout stays for the other calls of the module.
- **State the custom resource limit in the help and in the spec.**: The function gives a namespace only to a kind that it knows. The design of #7899 defers custom kinds to #8091.

## Rejected alternatives

- **Read the scope of each kind from the cluster API.**: The lint runs with no cluster.
- **Exclude each cluster-scoped kind that the function knows.**: The real run shows that only Namespace and ClusterRoleBinding change, so a longer list adds code that nothing needs.
