## ADDED Requirements

### Requirement: The implement job runs on the Sonnet gateway group
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set the model of `ai.tasks.implement` and the one tier of each step class of `roadmap.implement.ladder` to the hosted gateway group `claude-sonnet-5-5`. The `context_window` of the task SHALL hold the default step budget with the turn reserve.

#### Scenario: The template is read
- **WHEN** the template is validated as settings
- **THEN** the model of the task `implement` and each tier of each step class are a group of `CONST_AI_GATEWAY_HOSTED_MODELS`, and the two step classes have a ladder

#### Scenario: Each step class has the one Sonnet tier
- **WHEN** the template is validated as settings
- **THEN** the ladder of each step class holds the one tier `claude-sonnet-5-5`, and a comment above the ladder names the owner decision of 2026-11-30

#### Scenario: The window fits
- **WHEN** the window of the task `implement` is compared with the step budget plus the turn reserve
- **THEN** the window is not below the step budget plus the turn reserve

### Requirement: The job tasks of the Service template set their windows
Each job task of `k8s/devops/configmap.yaml` except `intake` and `retitle` SHALL set `context_window` 256000. Comments in the template SHALL give the reason and the end condition of each departure. The template SHALL name `claude-sonnet-5-5` only by its bare group name.

#### Scenario: The window of each job
- **WHEN** the template is read
- **THEN** the `context_window` of each job task except `intake` and `retitle` is 256000, and the template has no entry `analysis`, `verification` or `triage`

#### Scenario: The comment of the stage model is read
- **WHEN** the lines above the task `stage` in the template are read
- **THEN** they name #7909, the date 2026-11-30, the earlier Sonnet trial of #4204 and its 67 USD a week

## MODIFIED Requirements

### Requirement: The stage task has its own entry
The ConfigMap template `k8s/devops/configmap.yaml` SHALL list `stage` as its own key of `ai.tasks` with the model `claude-sonnet-5-5` and `context_window` 256000.

#### Scenario: The stage task has its own entry
- **WHEN** the `ai.tasks` section of the template is read
- **THEN** `stage` is an explicit key with the model `claude-sonnet-5-5` and `context_window` 256000

### Requirement: Each roadmap job of the Service template names its own model
The ConfigMap template `k8s/devops/configmap.yaml` SHALL name `claude-sonnet-5-5` for each plan and implement task, `local/qwen3.8:27b` for `intake` and `retitle`, and `local/qwen3-embedding:0.6b` for `embedding`. It SHALL name `openrouter/deepseek/deepseek-v4.1-flash-1017` for `ai.model` and each other task, and SHALL set no entry for `analysis`, `verification` and `triage`.

#### Scenario: The rendered template is read
- **WHEN** the ConfigMap is rendered from the repository's template and validated as settings
- **THEN** the model of `stage`, `stage_review`, `fix_plan`, `fix_plan_review`, `implement` and `implement_split` is `claude-sonnet-5-5`, the model of `intake` and `retitle` is `local/qwen3.8:27b`, the model of the task `embedding` is `local/qwen3-embedding:0.6b`, and `ai.model` and the model of each other task are `openrouter/deepseek/deepseek-v4.1-flash-1017`

## REMOVED Requirements

### Requirement: The implement job runs on a hosted gateway group
**Reason**: A scenario of it names the earlier model rule (#7909).
**Migration**: The requirement "The implement job runs on the Sonnet gateway group" replaces it.

### Requirement: The job tasks of the Service template name their windows
**Reason**: A scenario of it names the earlier model rule (#7909).
**Migration**: The requirement "The job tasks of the Service template set their windows" replaces it.
