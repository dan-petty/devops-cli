## ADDED Requirements

### Requirement: Projected config volume mounts devops-cli-config-overrides
The projected `config` volume of `WorkflowTemplate` `roadmap-implement` (`k8s/devops/workflowtemplate-roadmap-implement.yaml`) SHALL mount ConfigMaps `devops-cli-config` and `devops-cli-config-overrides`.

#### Scenario: WorkflowTemplate config volume names both layered ConfigMaps
- **WHEN** `tests/k8s/test_k8s_cluster_job.py::test_workflowtemplate_roadmap_implement_manifest_contract` inspects `spec.volumes` of `k8s/devops/workflowtemplate-roadmap-implement.yaml`
- **THEN** the `config` projected volume lists `devops-cli-config` and `devops-cli-config-overrides`
