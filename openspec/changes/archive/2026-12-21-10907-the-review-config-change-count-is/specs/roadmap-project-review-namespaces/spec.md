## ADDED Requirements

### Requirement: The Service ConfigMap changes are read from its resourceVersion only in the review of namespace devops
The self-improvement section SHALL count the changes of the ConfigMap `devops-cli-config` with `max(changes(kube_configmap_metadata_resource_version{namespace="devops", namespace=~"{namespaces}", configmap="devops-cli-config"}[{range}]))`. With no namespace in the review, it SHALL send no ConfigMap read. A count above 0 SHALL add the config change row `live-configmap` with the count.

#### Scenario: The review of namespace devops shows the count
- **WHEN** the self-improvement section runs with the namespace `devops`, and the fixture Prometheus answers the ConfigMap query with 3
- **THEN** the sent query holds `kube_configmap_metadata_resource_version` and `namespace=~"devops"`, and the config changes hold the row `live-configmap` with the changes 3

#### Scenario: Another review adds no row
- **WHEN** the section runs with the namespace `homelab-ns`, and then with no namespace and a reason
- **THEN** the first query holds `namespace=~"homelab-ns"` and gets no series, the second run sends no ConfigMap query, and neither run adds a config change row

#### Scenario: The dry run plans the read in the namespaces of the review
- **WHEN** the dry run plans the self-improvement reads with the namespaces `devops|llm`
- **THEN** the planned read of `self_improvement.config_changes` holds `namespace=~"devops|llm"`
- **AND** its condition says that the review has namespaces
