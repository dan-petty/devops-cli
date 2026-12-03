# Proposal: #8157

## Why

`devops k8s bootstrap-roadmap-key` cannot replace the gateway key of the roadmap Service, and it cannot correct the model list of a key (#8157, #8192).

- `--force` sends `key_alias` to `POST /key/generate`. The gateway refuses a second key with the same alias with HTTP 400, so `--force` stops before it writes the keyring while the old key is on the gateway.
- After a mint, the push refuses a live Secret that differs from the keyring. Its hint names `--rotate`, an option of `devops k8s push-secrets` that this command does not have.
- The key holds a copy of the model list from the time of the mint. A model that the Service configuration names later gets HTTP 403 from the gateway, and no command gives the key the new name (#8192).

On 2026-12-03 these three defects kept a key that permitted no model of the Service in use: each refine, alternatives and review round failed with HTTP 403.

## What Changes

- With `--force`, or with no stored key, the command replaces the key in one run. It mints the new key with no alias, stores it in the keyring, writes the Secret in the replace mode of `push-secrets --rotate` with its restart of the Deployment, deletes each key that holds the alias and the key that the keyring held before the run, and then gives the new key the alias. The old key works until the Secret holds the new key.
- A step that fails after the mint ends the command with an error that names the step and the state that stays. A second run with `--force` is safe.
- With a stored key and no `--force`, the command adds to the stored key each model name of the Service configuration, or of `--models`, that the key does not hold (`GET /key/info`, `POST /key/update`). The key value stays, the command removes no name, and no workload restarts. Then it pushes the Secret as before.
- The message of a live value that differs names `devops k8s push-secrets --only devops/roadmap-service-llm-key --rotate` and `devops k8s bootstrap-roadmap-key --force`. The message of `devops k8s push-secrets` stays as it is.
- The dry run prints the steps of the run and sends no request.

The command, its options and its messages are observable, so the change has a spec delta.

## Capabilities

- `roadmap-service-deployment`: the requirement of the key bootstrap command changes, and two requirements are new (the model names of a stored key, the message of a live value that differs).

## Impact

- `src/devops_cli/commands/k8s/roadmap_key_bootstrap.py`: the replace flow and the model names of a stored key.
- `src/devops_cli/k8s/secret_push.py`: the caller of a push gives the action that the message of a differing live value names.
- `k8s/README.md`: the `devops/roadmap-service-llm-key` bullet. The generated command reference.
- A person runs the command. No test and no check mints a key.

The change fits one pull request. One pull request delivers #8157 and #8192, because both change `roadmap_key_bootstrap.py`.

## Feasibility

The gateway is LiteLLM 1.112.1 (`k8s/llm/gateway/deployment.yaml` of `dan-petty/homelab`). The premise was confirmed in three ways.

- The wheel `litellm-1.112.1` from PyPI, file `litellm/proxy/management_endpoints/key_management_endpoints.py`: `_enforce_unique_key_alias` raises HTTP 400 `Key with alias '<alias>' already exists. Unique key aliases across all keys are required.`, and `_common_key_generation_helper` calls it for each `/key/generate` request. `update_key_fn` (`POST /key/update`) takes `key` and the options `models`, `max_budget`, `budget_duration`, `rpm_limit` and `key_alias`, and it checks the alias against each other key only. `delete_key_fn` (`POST /key/delete`) takes `keys` or `key_aliases`, reads `key_aliases` only when `keys` is empty, and answers HTTP 404 `No keys found` when no key matches. `info_key_fn` (`GET /key/info`) takes `key` as the plain key or its SHA-256 hash, answers HTTP 404 for an unknown key, and gives `status` `deleted` for a deleted key.
- The LiteLLM documentation of virtual keys shows `POST /key/update` with `key` in the body and `GET /key/info?key=`, and says that key rotation with `/key/{key}/regenerate` needs an Enterprise license.
- A run on the pinned gateway image with a throwaway database and a throwaway master key: the command of the base gets HTTP 400 on `--force` while a key holds the alias. The command of this change replaces the key, the old key gets HTTP 401, one key holds the alias, and a run with a stored key adds a model name and keeps the key value.

`git show origin/main:src/devops_cli/commands/k8s/roadmap_key_bootstrap.py` shows the three defects in the code: `key_alias` in the payload of `_generate_virtual_key`, `PushMode.PUSH` with no `rotate` in `_push_roadmap_secret`, and a run with a stored key that sends no request to the gateway.

## Existing Tool Considered

The key endpoints of LiteLLM are the tool: `/key/generate`, `/key/update`, `/key/delete` and `/key/info`. The push of the Secret is the existing `run_push` with `PushOptions(rotate=True)`, the mode of `devops k8s push-secrets --rotate`. The change adds no retry, no second list of model names and no key store.

`POST /key/{key}/regenerate` with `grace_period` replaces a key value in one request and keeps the old value for a period. It was not used: `regenerate_key_fn` of LiteLLM 1.112.1 refuses the request without an Enterprise license (`Regenerating Virtual Keys is an Enterprise feature`).

Internal code that the change deletes: the `key_alias` field of the `/key/generate` payload, and the rotation steps of `k8s/README.md` that a person did manually (delete the old key, or give another `--alias`).
