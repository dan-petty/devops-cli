## ADDED Requirements

### Requirement: The implement job runs on a hosted gateway group
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set the model of `ai.tasks.implement` and the one tier of each step class of `roadmap.implement.ladder` to a hosted gateway group. The `context_window` of the task SHALL hold the default step budget with the turn reserve.

#### Scenario: The template is read
- **WHEN** the template is validated as settings
- **THEN** the model of the task `implement` and each tier of each step class are a group of `CONST_AI_GATEWAY_HOSTED_MODELS`, and the two step classes have a ladder

#### Scenario: Each step class has the one DeepSeek tier
- **WHEN** the template is validated as settings
- **THEN** the ladder of each step class holds the one tier `openrouter/deepseek/deepseek-v4.1-flash-1017`, and a comment above the ladder says that a Sonnet tier is a later trial

#### Scenario: The window fits
- **WHEN** the window of the task `implement` is compared with the step budget plus the turn reserve
- **THEN** the window is not below the step budget plus the turn reserve

### Requirement: The job tasks of the Service template name their windows
Each job task of `k8s/devops/configmap.yaml` except `intake` and `retitle` SHALL set `context_window` 256000. Comments in the template SHALL give the reason and the end condition of each departure. The template SHALL NOT name `claude-sonnet-5-5` for any chat slot.

#### Scenario: The window of each job
- **WHEN** the template is read
- **THEN** the `context_window` of each job task except `intake` and `retitle` is 256000, and the template has no entry `analysis`, `verification` or `triage`

#### Scenario: The comment of the trial is read
- **WHEN** the lines above the task `stage` in the template are read
- **THEN** they name #4369, the date 2026-11-10, 67 USD a week, #3874 and Sonnet as a later trial

## MODIFIED Requirements

### Requirement: The stage task has its own entry
The ConfigMap template `k8s/devops/configmap.yaml` SHALL list `stage` as its own key of `ai.tasks` with the model `openrouter/deepseek/deepseek-v4.1-flash-1017` and `context_window` 256000.

#### Scenario: The stage task has its own entry
- **WHEN** the `ai.tasks` section of the template is read
- **THEN** `stage` is an explicit key with the model `openrouter/deepseek/deepseek-v4.1-flash-1017` and `context_window` 256000

### Requirement: Each roadmap job of the Service template names its own model
The ConfigMap template `k8s/devops/configmap.yaml` SHALL name `openrouter/deepseek/deepseek-v4.1-flash-1017` for `ai.model`, for the task `chat` and for each job task except `intake` and `retitle`, and `local/qwen3.8:27b` for these two tasks. It SHALL name `local/qwen3-embedding:0.6b` for the task `embedding`, and SHALL set no entry for the tasks `analysis`, `verification` and `triage`.

#### Scenario: The rendered template is read
- **WHEN** the ConfigMap is rendered from the repository's template and validated as settings
- **THEN** `ai.model` and the model of each task except `embedding`, `intake` and `retitle` are `openrouter/deepseek/deepseek-v4.1-flash-1017`, the model of `intake` and `retitle` is `local/qwen3.8:27b`, and the model of the task `embedding` is `local/qwen3-embedding:0.6b`

## REMOVED Requirements

### Requirement: The implement job runs on the Sonnet gateway group
**Reason**: #8028 moves the jobs off Claude Sonnet.
**Migration**: The requirement "The implement job runs on a hosted gateway group" replaces it.

### Requirement: The job tasks of the Service template set their windows
**Reason**: #8028 moves the jobs off Claude Sonnet.
**Migration**: The requirement "The job tasks of the Service template name their windows" replaces it.

### Requirement: The Claude tasks of the Service template run at high effort
**Reason**: #8028 moves the jobs off Claude Sonnet.
**Migration**: None. The six tasks name DeepSeek and set no effort.
