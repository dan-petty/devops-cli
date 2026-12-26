# Proposal: The ingest pod sends one embedding request at a time

## Why

WorkflowTemplate `rag-ingest` asks for one embedding request at a time with the variable `DEVOPS_CLI_AI_GATEWAY_CONCURRENCY_EMBEDDING`. No setting reads this variable, and a variable that nothing reads gives no error. So a pass sent 4 requests at once and used the request limit of the embedding key faster (#11622). The scenario of the requirement read only the manifest, so it passed.

## What Changes

- The variable `DEVOPS_CLI_AI_GATEWAY_CONCURRENCY` sets the mapping `ai.gateway_concurrency` as a JSON object. The ingest template sets it to `{"embedding": 1}`.
- A test loads the settings from the plain variables and the mounted configuration of the ingest pod, and reads the limit.
- A test refuses a `DEVOPS_CLI_*` variable of a manifest in `k8s/` that sets no setting and no credential.
- The password of the ACL user `brain` of the roadmap state becomes the credential `roadmap.state.brain_password`. Two functions read its variable outside the settings, so the new test would refuse it.

## Capabilities

### Modified Capabilities

- `rag-ingest`: the requirement states the setting that the pod loads, not the text of the manifest.
- `config-commands`: each variable of a manifest sets a setting or a credential.

## Impact

`src/devops_cli/config/settings.py`, `src/devops_cli/config/env.py`, `src/devops_cli/roadmap/brain_sync.py`, `src/devops_cli/commands/roadmap_jobs.py` and `k8s/devops/workflowtemplate-rag-ingest.yaml`. A pass takes longer when it embeds many chunks, because it sends batches of 32 chunks one after the other. The pods of the sweep read the password from the same variable as before.

## Existing Tool Considered

`kubeconform` and `kube-linter` check the schema of a manifest and know no variable of devops-cli. pydantic-settings reads the JSON text of a mapping from a variable, but this project gives each variable a declaration on its field, and three mappings already read a JSON object there. The change adds no dependency.
