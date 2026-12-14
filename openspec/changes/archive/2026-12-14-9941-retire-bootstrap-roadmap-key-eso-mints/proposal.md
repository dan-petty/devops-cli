# Proposal: #9941

## Why

`devops k8s bootstrap-roadmap-key` mints a LiteLLM virtual key that no workload reads. dan-petty/homelab#1277 moved the key of the roadmap Service to an External Secrets `Webhook` generator in `k8s/llm/service-keys.yaml` of `dan-petty/homelab`. The generator mints the key one time, with its own model list, budget and requests-per-minute limit. The ExternalSecret `devops/roadmap-service-llm-key` copies key `api-key` from `llm/roadmap-service-llm-key`. Since #9841, the push table holds no row for that Secret.

The command still mints a second key with the alias `roadmap-service`, and stores it in keyring `roadmap_service_llm_key`. It adds model names to that key, not to the live key. With `--force`, it writes Secret `devops/roadmap-service-llm-key`, which External Secrets owns. The owner chose on 2026-12-14 to retire the command.

## What Changes

- Remove `devops k8s bootstrap-roadmap-key` and its tests.
- Remove the managed credential `roadmap_service.llm_key` and its variable `DEVOPS_CLI_ROADMAP_SERVICE_LLM_KEY`.
- k8s/README.md (Cluster Secrets) tells that the generator of `dan-petty/homelab` mints the key, and names the two files of `dan-petty/homelab` that hold it. The bullet names the Secret that the Jobs read. docs/CLUSTER.md names the generator as the example of a key of its own.
- The generated command and variable references lose the command and the variable.

## Capabilities

- Modified: `roadmap-service-deployment` (11 requirements of the command are removed). The requirement of the documented gateway key names Secret `devops-jobs-llm-key`, which the Jobs read.
- Modified: `cluster-secrets-loader` (the requirement of product rows no longer names the command).

## Impact

- A person or agent can no longer mint or change the roadmap Service key with devops-cli. homelab owns the key. dan-petty/homelab#1461 adds the step that gives the live key a new model.
- A keyring entry `roadmap_service_llm_key` stays on a workstation until an agent deletes it, after the old key is deleted from the gateway.
- This change fits one pull request. It shares the pull request of #9857, because both change k8s/README.md.

## Feasibility

- Cluster, read only, 2026-12-14: the ExternalSecret `devops/roadmap-service-llm-key` uses SecretStore `llm-service-keys` (provider `kubernetes`, remote namespace `llm`) and is synced. The ExternalSecret `llm/roadmap-service-llm-key` uses the `Webhook` generator `roadmap-service-llm-key` with `refreshPolicy: CreatedOnce` and creation policy `Owner`.
- The generator body sets no `key_alias`. So a delete of the alias `roadmap-service` does not touch the live key, if the gateway confirms that the live key has no alias.
- The Service log of 24 hours shows no HTTP 401 or 403 from the gateway.

## Existing Tool Considered

- External Secrets (Apache-2.0, maintained) already mints the key with its `Webhook` generator. This change removes custom code and builds nothing.
