## ADDED Requirements

### Requirement: An agent pod under gVisor shares its large volumes in the sandbox
The template of `roadmap-stage` SHALL set the annotations `dev.gvisor.spec.mount.<volume>.share: pod`, `.type: bind` and `.options: rw` for the volumes `run`, `agent-tmp` and `agent-home`. The template `agent` of `roadmap-implement` SHALL set them for the volumes `tmp` and `home`. No template SHALL set them for a volume that is a claim.

#### Scenario: The committed templates
- **WHEN** `kubectl kustomize k8s/devops` renders the two WorkflowTemplates
- **THEN** the render holds the three annotations for each of the five volumes, and none for the claim `run` of `roadmap-implement`

#### Scenario: Pending an agent after the release
- **WHEN** an agent reads the trace of the first unit of `roadmap-stage` after the release
- **THEN** the unit ended Succeeded, and its longest `pre-commit` run took less than 93 s
