# Proposal: #8342

## Why

Job `openrouter-reconcile-29939117` in namespace `devops` ended in Error on 2026-12-04. Two causes sit one behind the other. Secret `devops/openrouter-activity` does not exist, so the command printed "OpenRouter API key is not configured". After a push of that Secret, the next failure is HTTP 403: the Secret row adopts the inference key of the gateway (`llm/llm-gateway-secrets openrouter-api-key`), and `GET /api/v1/activity` needs a management key ([OpenRouter docs](https://openrouter.ai/docs/guides/overview/auth/management-api-keys)). A read with the keyring value of `openrouter.api_key`, which is that gateway key, returned `HTTP 403 Forbidden` on 2026-12-04. Closes #8342.

## What Changes

- Add the credential `openrouter.management_key` (keyring `openrouter_management_key`, variable `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY`).
- `ai spend reconcile-openrouter` reads that credential, not `openrouter.api_key`. Its error names the management key.
- Secret row `devops/openrouter-activity` holds `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY` and adopts no gateway key. The CronJob reads the new key name.
- MODIFIED requirement "Activity request" of `openrouter-spend-reconcile`, the new requirements "Management key Secret" and "The inference key is no reconciliation key", and the removed requirement "Reconciliation key".

## Capabilities

### Modified Capabilities

- `openrouter-spend-reconcile`

## Impact

- Live steps after the merge (Agent Steps, SECURITY.md): a person creates the management key in the OpenRouter dashboard and types it at the hidden prompt of `devops config set openrouter.management_key`. An agent then runs `devops k8s push-secrets --only devops/openrouter-activity --plan`, the push, and one Job from the CronJob.
- Until then the Job keeps ending in Error, and the existing alert on `kube_job_status_failed` stays the signal.

## Feasibility

- `devops k8s push-secrets --only devops/openrouter-activity --plan` on 2026-12-04: `would create`.
- `kubectl -n devops get secret openrouter-activity`: `NotFound`.
- A GET of the activity endpoint with the keyring value of `openrouter.api_key`: `HTTP 403 Forbidden`.

## Existing Tool Considered

The OpenRouter management keys and the existing keyring and `push-secrets` mechanism cover the need. No new code path beyond one credential row.
