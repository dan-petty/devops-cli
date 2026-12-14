## REMOVED Requirements

### Requirement: The roadmap key bootstrap command provisions the virtual key
**Reason**: An External Secrets `Webhook` generator of `dan-petty/homelab` mints the key of the roadmap Service, and devops-cli removes `devops k8s bootstrap-roadmap-key` (#9941).
**Migration**: Change the model list, the budget or the limit of the key in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. dan-petty/homelab#1461 adds the step that gives the live key a new model.

### Requirement: The default models of the roadmap key are the models of the Service configuration
**Reason**: An External Secrets `Webhook` generator of `dan-petty/homelab` mints the key of the roadmap Service, and devops-cli removes `devops k8s bootstrap-roadmap-key` (#9941).
**Migration**: Change the model list, the budget or the limit of the key in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. dan-petty/homelab#1461 adds the step that gives the live key a new model.

### Requirement: The roadmap key bootstrap command mints no key without the model names
**Reason**: An External Secrets `Webhook` generator of `dan-petty/homelab` mints the key of the roadmap Service, and devops-cli removes `devops k8s bootstrap-roadmap-key` (#9941).
**Migration**: Change the model list, the budget or the limit of the key in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. dan-petty/homelab#1461 adds the step that gives the live key a new model.

### Requirement: The budget of the roadmap key has a reset period
**Reason**: An External Secrets `Webhook` generator of `dan-petty/homelab` mints the key of the roadmap Service, and devops-cli removes `devops k8s bootstrap-roadmap-key` (#9941).
**Migration**: Change the model list, the budget or the limit of the key in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. dan-petty/homelab#1461 adds the step that gives the live key a new model.

### Requirement: The roadmap key bootstrap command replaces a key in one run
**Reason**: An External Secrets `Webhook` generator of `dan-petty/homelab` mints the key of the roadmap Service, and devops-cli removes `devops k8s bootstrap-roadmap-key` (#9941).
**Migration**: Change the model list, the budget or the limit of the key in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. dan-petty/homelab#1461 adds the step that gives the live key a new model.

### Requirement: A failed step of a key replacement names the step and the state
**Reason**: An External Secrets `Webhook` generator of `dan-petty/homelab` mints the key of the roadmap Service, and devops-cli removes `devops k8s bootstrap-roadmap-key` (#9941).
**Migration**: Change the model list, the budget or the limit of the key in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. dan-petty/homelab#1461 adds the step that gives the live key a new model.

### Requirement: The roadmap key bootstrap command gives a stored key the model names of the Service
**Reason**: An External Secrets `Webhook` generator of `dan-petty/homelab` mints the key of the roadmap Service, and devops-cli removes `devops k8s bootstrap-roadmap-key` (#9941).
**Migration**: Change the model list, the budget or the limit of the key in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. dan-petty/homelab#1461 adds the step that gives the live key a new model.

### Requirement: The roadmap key bootstrap command removes no model name of a stored key
**Reason**: An External Secrets `Webhook` generator of `dan-petty/homelab` mints the key of the roadmap Service, and devops-cli removes `devops k8s bootstrap-roadmap-key` (#9941).
**Migration**: Change the model list, the budget or the limit of the key in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. dan-petty/homelab#1461 adds the step that gives the live key a new model.

### Requirement: The roadmap key bootstrap command names commands that exist when the live Secret differs
**Reason**: An External Secrets `Webhook` generator of `dan-petty/homelab` mints the key of the roadmap Service, and devops-cli removes `devops k8s bootstrap-roadmap-key` (#9941).
**Migration**: Change the model list, the budget or the limit of the key in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. dan-petty/homelab#1461 adds the step that gives the live key a new model.

### Requirement: A key replacement deletes the old key after the rollout
**Reason**: An External Secrets `Webhook` generator of `dan-petty/homelab` mints the key of the roadmap Service, and devops-cli removes `devops k8s bootstrap-roadmap-key` (#9941).
**Migration**: Change the model list, the budget or the limit of the key in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. dan-petty/homelab#1461 adds the step that gives the live key a new model.

### Requirement: The key bootstrap docs state the wait
**Reason**: An External Secrets `Webhook` generator of `dan-petty/homelab` mints the key of the roadmap Service, and devops-cli removes `devops k8s bootstrap-roadmap-key` (#9941).
**Migration**: Change the model list, the budget or the limit of the key in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. dan-petty/homelab#1461 adds the step that gives the live key a new model.

## MODIFIED Requirements

### Requirement: Documented gateway key of the Service and Jobs
The `devops/roadmap-service-llm-key` bullet of the Cluster Secrets section of `k8s/README.md` SHALL state that only the roadmap Service Deployment reads `DEVOPS_CLI_AI_API_KEY` from Secret `roadmap-service-llm-key`. The bullet SHALL state that the stage Job, the runner Jobs, the CronJobs, the WorkflowTemplates and the MCP server read `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` (#7075).

#### Scenario: Stage and runner Job keys in README
- **WHEN** a reader inspects the `devops/roadmap-service-llm-key` bullet of `k8s/README.md`
- **THEN** the bullet states that Deployment `devops/roadmap-service` reads `DEVOPS_CLI_AI_API_KEY` from Secret `roadmap-service-llm-key`, the stage Job and the runner Jobs read it from Secret `devops-jobs-llm-key`, and no claim says that a Job reads it from Secret `devops-cli`
