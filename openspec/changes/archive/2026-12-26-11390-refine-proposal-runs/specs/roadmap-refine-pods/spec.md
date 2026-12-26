## ADDED Requirements

### Requirement: One unit holds its proposal runs in one Workflow and one slot
The row `refine` SHALL submit the same Workflow for each value of `roadmap.refine.branch_runs`. In the manifests of this repository, the slots of the lane `refine` times the value of `roadmap.refine.branch_runs` SHALL be 2 or less.

#### Scenario: Two runs in the ConfigMap
- **WHEN** a change sets `roadmap.refine.branch_runs` to 2 in `k8s/devops/configmap.yaml` and leaves `refine: "2"` in `k8s/devops/configmap-roadmap-limits.yaml`
- **THEN** `tests/k8s/test_roadmap_refine_template.py` fails and names the slots and the runs
