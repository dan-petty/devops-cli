## ADDED Requirements

### Requirement: Prepare writes the agent input to the shared volume
The prepare phase SHALL read the item with the token of its job row and SHALL write `state/state.json` and, for non-skip items, `work/input.json` to the shared `emptyDir`.

#### Scenario: One alternatives item in the prepare phase
- **WHEN** `prepare_alternatives` runs over one non-skip alternatives item with the shared `emptyDir` set
- **THEN** it writes `work/input.json` holding the item number, title, and request text and writes `state/state.json`

### Requirement: Agent phase refuses an App key or a GitHub token
The alternatives agent phase SHALL stop before its model call with a typed error naming the variable when `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `GH_TOKEN`, or `GITHUB_TOKEN` is set in its environment.

#### Scenario: The App key and a GitHub token in the agent environment
- **WHEN** `agent_alternatives` runs with `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and `GH_TOKEN` set
- **THEN** it raises `RoadmapAlternativesError` naming both variables before any model call

### Requirement: Agent phase writes the typed result to the shared volume
The alternatives agent phase SHALL run with no GitHub store, make no GitHub request, and write its typed `AlternativesReply` result to `out/result.json` in the shared `emptyDir`.

#### Scenario: One alternatives reply from the agent phase
- **WHEN** `agent_alternatives` runs over `work/input.json` with a scripted `AlternativesReply`
- **THEN** it writes `out/result.json` holding that reply and makes no GitHub request

### Requirement: Publish validates the typed result and enforces caps
The publish phase MUST validate `out/result.json` as data against `AlternativesReply` before any write, MUST refuse proposals targeting another item or an undeclared write kind, and SHALL cap each declared write kind while logging one line naming `kind`, `cap`, and `count`.

#### Scenario: Invalid result, cross-item proposal, undeclared kind, and cap exceeded
- **WHEN** `publish_alternatives` reads an invalid result file, or `CappedAlternativesPublisher` receives a cross-item comment, an undeclared kind, or one comment over its cap
- **THEN** invalid results raise `PhaseOutputError` with zero GitHub writes, cross-item and undeclared proposals are refused, and capped kinds apply up to the cap and log `kind`, `cap`, and `count`

### Requirement: Admission policy enforces credential-free agent containers on roadmap WorkflowTemplates
ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL refuse any `roadmap-*` WorkflowTemplate in namespace `devops` whose `agent` container uses `envFrom` or reads any Secret key other than `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` (`api-key`).

#### Scenario: Validating roadmap WorkflowTemplates at admission
- **WHEN** `roadmap-service-jobs` evaluates `roadmap-alternatives` and a `roadmap-*` WorkflowTemplate whose `agent` reads `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` or sets `envFrom`
- **THEN** `roadmap-alternatives` is admitted and both violating templates are refused
