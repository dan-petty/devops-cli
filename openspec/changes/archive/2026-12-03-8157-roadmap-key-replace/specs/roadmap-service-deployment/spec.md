## MODIFIED Requirements

### Requirement: The roadmap key bootstrap command provisions the virtual key
`devops k8s bootstrap-roadmap-key` SHALL read the gateway master key from Secret `llm-gateway-secrets` in namespace `llm`. With no stored key, or with `--force`, it SHALL call `POST /key/generate` with `models`, `max_budget`, `budget_duration` and `rpm_limit` and no `key_alias`, store the key in the OS keyring as `roadmap_service.llm_key`, and apply Secret `roadmap-service-llm-key` in namespace `devops` with key `api-key`. The dry run SHALL send no request.

#### Scenario: The command bootstraps the roadmap service key
- **WHEN** `devops k8s bootstrap-roadmap-key` runs without `--dry-run` and the keyring holds no key
- **THEN** it generates a virtual key on the LiteLLM gateway, saves it to the OS keyring, pushes Secret `roadmap-service-llm-key` to namespace `devops`, and gives the key the alias `roadmap-service`

#### Scenario: Dry run makes no external modifications
- **WHEN** `devops k8s bootstrap-roadmap-key --dry-run` runs
- **THEN** it lists the steps of the run without calling the gateway, writing to the keyring, or modifying the cluster

## ADDED Requirements

### Requirement: The roadmap key bootstrap command replaces a key in one run
With `--force`, or with no stored key, `devops k8s bootstrap-roadmap-key` SHALL replace the key of the alias in this order: mint the new key, store it in the keyring, apply the Secret also when its live value differs from the keyring, delete each key that holds the alias and the key that the keyring held before the run (`POST /key/delete`), and give the new key the alias (`POST /key/update`). It SHALL read HTTP 404 of a delete request as no key to delete.

#### Scenario: A key holds the alias
- **WHEN** the command runs with `--force`, and the keyring and the live Secret hold the key that holds the alias on the gateway
- **THEN** the command exits with status 0, the keyring and the Secret hold the new key, the gateway holds one key under the alias, which is the new key, and the gateway does not hold the old key

#### Scenario: The old key stays until the Secret holds the new key
- **WHEN** the command replaces a key
- **THEN** the first request to `/key/delete` comes after the apply of the Secret and the restart of `deployment/roadmap-service`

#### Scenario: The live Secret differs from the keyring
- **WHEN** the command runs with `--force` and the live Secret holds a value that is not the stored key
- **THEN** the command exits with status 0, the Secret holds the new key, and the output does not hold `--rotate`

### Requirement: A failed step of a key replacement names the step and the state
When a step after the mint fails, `devops k8s bootstrap-roadmap-key` SHALL end with an error that names the step and what the keyring, the Secret and the gateway hold, and it SHALL run no later step. A second run with `--force` SHALL end with one key under the alias.

#### Scenario: A step after the mint fails
- **WHEN** the gateway answers HTTP 500 to `/key/delete` during a replacement
- **THEN** the command exits with a status that is not 0, the error names the step and says that the keyring and the Secret hold the new key, and the command sends no request to `/key/update`

#### Scenario: A second run after a failed run
- **WHEN** a replacement stopped after it stored the new key, and the command runs with `--force` again
- **THEN** the gateway holds one key under the alias, the key of the second run, and it does not hold the key of the failed run

### Requirement: The roadmap key bootstrap command gives a stored key the model names of the Service
With a stored key and no `--force`, `devops k8s bootstrap-roadmap-key` SHALL read the model names of the stored key with `GET /key/info`, and SHALL send `POST /key/update` with the names of the key and then each model name of the Service configuration, or of `--models`, that the key does not hold. It SHALL mint no key and change no key value. After the update it SHALL push the Secret.

#### Scenario: The Service configuration names a new model
- **WHEN** the command runs with a stored key that holds two model names, one of them a name that the Service configuration does not hold, and the Service configuration names one more model
- **THEN** `models` of the request to `/key/update` holds the two names of the key and then the new name, the keyring and the Secret hold the same key, and the command sends no request to `/key/generate` and restarts no workload

#### Scenario: The dry run with a stored key
- **WHEN** `devops k8s bootstrap-roadmap-key --dry-run` runs with a stored key
- **THEN** the output holds the model names of the Service configuration and the steps of the run, and the command sends no request

### Requirement: The roadmap key bootstrap command removes no model name of a stored key
The run of `devops k8s bootstrap-roadmap-key` with a stored key SHALL remove no model name of the key. It SHALL send no update when the key holds each name, or when the model list of the key is empty, which the gateway reads as each model. When the gateway holds no key with the stored value, it SHALL end with an error that names `--force`.

#### Scenario: The key holds each name
- **WHEN** the command runs with a stored key that holds each model name of the Service configuration
- **THEN** it sends no request to `/key/update`

#### Scenario: The key permits each model
- **WHEN** the command runs with a stored key whose model list is empty
- **THEN** it sends no request to `/key/update`

#### Scenario: The gateway does not hold the stored key
- **WHEN** the command runs with a stored key that the gateway deleted
- **THEN** it exits with a status that is not 0 and an error that names `--force`, sends no request to `/key/update` and applies no Secret

### Requirement: The roadmap key bootstrap command names commands that exist when the live Secret differs
When the push of `devops k8s bootstrap-roadmap-key` refuses a live value that differs from the keyring, the message SHALL name `devops k8s push-secrets --only devops/roadmap-service-llm-key --rotate` and `devops k8s bootstrap-roadmap-key --force`. The message of `devops k8s push-secrets` for a live value that differs SHALL name its option `--rotate`.

#### Scenario: The stored key differs from the live Secret
- **WHEN** the command runs with a stored key and no `--force`, and the live Secret holds another value
- **THEN** it exits with a status that is not 0, applies no Secret, and the message names `devops k8s push-secrets --only devops/roadmap-service-llm-key --rotate` and `devops k8s bootstrap-roadmap-key --force`

#### Scenario: The message of push-secrets
- **WHEN** `devops k8s push-secrets --only llm/qdrant-api-key` runs and the live value differs from the keyring
- **THEN** the message tells the person to run the command again with `--rotate`
