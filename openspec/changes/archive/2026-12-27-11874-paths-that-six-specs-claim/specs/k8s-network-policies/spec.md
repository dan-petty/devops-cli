## ADDED Requirements

### Requirement: Egress to SearXNG on TCP 8080
In namespace `devops`, only the four policies of `k8s/devops/networkpolicy-research.yaml` with a name that starts with `searxng-` SHALL give egress to SearXNG in namespace `research` on TCP 8080. They SHALL select the pod of the roadmap Service and the Workflow pods `roadmap-alternatives`, `roadmap-refine` and `roadmap-task`.

#### Scenario: The rendered policies name the four clients
- **WHEN** a person runs `kubectl kustomize k8s/devops` and reads the egress rules to namespace `research` on TCP 8080
- **THEN** only `searxng-clients`, `searxng-alternatives-clients`, `searxng-refine-clients` and `searxng-task-clients` hold one
- **AND** none of them selects the label `app.kubernetes.io/component: roadmap-stage` or the pod of a runner Job
