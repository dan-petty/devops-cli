## ADDED Requirements

### Requirement: kubeconform accepts extra schema locations
The kubeconform runner in `src/devops_cli/security/kubeconform.py` (`KubeconformScanner.build_command` and `run_kubeconform_validation`) SHALL accept extra `schema_locations` values and append `-schema-location <value>` arguments for each entry.

#### Scenario: The runner passes the default and a pinned catalog
- **WHEN** the runner is called with `schema_locations=("default", "https://raw.githubusercontent.com/datreeio/CRDs-catalog/<40-char-sha>/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json")`
- **THEN** the constructed kubeconform command contains `-strict`, `-schema-location default`, and `-schema-location` with the pinned catalog URL
