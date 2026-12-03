## MODIFIED Requirements

### Requirement: The roadmap key bootstrap command provisions the virtual key
`devops k8s bootstrap-roadmap-key` SHALL read the gateway master key from Secret `llm-gateway-secrets` in namespace `llm`, call `POST /key/generate` on the LLM gateway with `key_alias`, `models`, `max_budget`, `budget_duration` and `rpm_limit`, store the generated key in the OS keyring as `roadmap_service.llm_key`, and apply Secret `roadmap-service-llm-key` in namespace `devops` with key `api-key`.

#### Scenario: The command bootstraps the roadmap service key
- **WHEN** `devops k8s bootstrap-roadmap-key` runs without `--dry-run`
- **THEN** it generates a virtual key on the LiteLLM gateway, saves it to the OS keyring, and pushes Secret `roadmap-service-llm-key` to namespace `devops`

#### Scenario: Dry run makes no external modifications
- **WHEN** `devops k8s bootstrap-roadmap-key --dry-run` runs
- **THEN** it lists the planned generation, keyring storage, and Secret push without calling the gateway, writing to the keyring, or modifying the cluster

## ADDED Requirements

### Requirement: The default models of the roadmap key are the models of the Service configuration
With no `--models`, `devops k8s bootstrap-roadmap-key` SHALL send as `models` each model that the Service configuration names, with each name one time: `ai.model`, `ai.decision_model` and the model of each task of `ai.tasks`. It SHALL read the names from `configmap.yaml` of the product base, which is `k8s/devops` of the current repository unless `--product-dir` names another. `--models` SHALL replace the list.

#### Scenario: The default models are the models of the Service configuration
- **WHEN** the command mints a key with no `--models`, and `configmap.yaml` of the product base sets `ai.model`, `ai.decision_model` and the model of each task to four different names in all
- **THEN** `models` of the request to `/key/generate` holds those four names and no other name

#### Scenario: A changed Service configuration changes the list
- **WHEN** the model of one task in `configmap.yaml` changes to a new name and the command mints a key with no `--models`
- **THEN** `models` of the request holds the new name

#### Scenario: A given list replaces the default
- **WHEN** the command mints a key with `--models "example/model-a, example/model-b"` and the product base holds no `configmap.yaml`
- **THEN** `models` of the request holds `example/model-a` and `example/model-b` only

### Requirement: The roadmap key bootstrap command mints no key without the model names
When `devops k8s bootstrap-roadmap-key` needs the model names of the Service configuration and cannot read them, it SHALL end with an error that names the file and the cause. When `--models` holds no model name, it SHALL end with a usage error, because the gateway reads an empty list as each model. In both cases it SHALL send no request to the gateway, store no key and apply no Secret.

#### Scenario: The model names cannot be read
- **WHEN** the command runs with no `--models` and no stored key, and the product base holds no readable `configmap.yaml`
- **THEN** it exits with a status that is not 0 and an error that names the file and the cause, sends no request to the gateway, stores no key and applies no Secret

#### Scenario: The Service configuration holds a setting that the package refuses
- **WHEN** the command runs with no `--models` and no stored key, and the section `ai` of `configmap.yaml` holds a key that the installed package does not know
- **THEN** it exits with a status that is not 0 and an error that names the file and the setting, and sends no request to the gateway

#### Scenario: A given list holds no model name
- **WHEN** the command runs with `--models ""`
- **THEN** it exits with a usage error that names `--models`, sends no request to the gateway, stores no key and applies no Secret

### Requirement: The budget of the roadmap key has a reset period
`devops k8s bootstrap-roadmap-key` SHALL send `--budget` as `max_budget` and `--budget-duration` as `budget_duration`, the period after which the gateway resets the spend of the key. The dry run of a new key SHALL print the model list, the budget and the period.

#### Scenario: The request holds the budget and its period
- **WHEN** the command mints a key with `--budget 25 --budget-duration 30d --rpm 30`
- **THEN** the request holds `max_budget` 25, `budget_duration` `30d` and `rpm_limit` 30

#### Scenario: The dry run prints the key options
- **WHEN** `devops k8s bootstrap-roadmap-key --dry-run` runs with no stored key
- **THEN** the output holds the model list, the budget and the budget period, and the command sends no request
