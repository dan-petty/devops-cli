## MODIFIED Requirements

### Requirement: Admission policy enforces credential-free agent containers on roadmap WorkflowTemplates
ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL refuse any `roadmap-*` WorkflowTemplate in namespace `devops` whose container `agent` or `judge` in `initContainers`, `container` or `containerSet.containers` uses `envFrom` or reads any Secret key other than `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` (`api-key`).

#### Scenario: Validating roadmap WorkflowTemplates at admission
- **WHEN** `roadmap-service-jobs` evaluates `roadmap-alternatives`, `roadmap-refine`, `roadmap-resolve` and `roadmap-stage` and a `roadmap-*` WorkflowTemplate whose container `agent` or `judge` reads `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` or sets `envFrom` in each of the `initContainers` and `containerSet.containers` shapes
- **THEN** the four `roadmap-*` WorkflowTemplates are admitted and each violating template is refused

#### Scenario: Validate the admission policy
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs on the changed `k8s/devops/roadmap-service/admissionpolicy.yaml`
- **THEN** the command exits 0 and validates the policy with the `containerSet` rule
