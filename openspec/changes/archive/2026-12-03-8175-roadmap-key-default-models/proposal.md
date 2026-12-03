# Proposal: #8175

## Why

`devops k8s bootstrap-roadmap-key` mints the virtual key of the roadmap Service on the LLM gateway (#8175). The default of `--models` is `devops-*`. The Service configuration names no `devops-*` model, so the gateway refuses each model call of the Service with HTTP 403 when a person mints the key with the defaults. The default budget of 50 USD has no reset period. The Service spent 23.06 USD in 7 days at the gateway, so a key with the defaults stops again after about 15 days.

## What Changes

- The default of `--models` is each model that the Service configuration names: `ai.model`, `ai.decision_model` and the model of each task of `ai.tasks`. The command reads the names from `configmap.yaml` of the product base (`k8s/devops`), which is the source of ConfigMap `devops-cli-config`. The option `--product-dir` names another product base, as it does for `deploy-stack`.
- When the command cannot read the names, it ends with an error that names the file and the cause. It sends no request and mints no key.
- A `--models` value with no model name is a usage error, because the gateway reads an empty list as each model.
- The new option `--budget-duration` has the default `7d`. The command sends it as `budget_duration`, so the gateway resets the spend of the key after each period. The default budget stays 50 USD, which is about 2.2 times the measured spend of 23.06 USD in 7 days.
- `--dry-run` prints the model list, the budget and the period.
- The hand-written default `devops-*` goes.
- `k8s/README.md` and the generated command reference give the new defaults.
- The options and the output of a command are observable, so the change carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-deployment`: the requirement "The roadmap key bootstrap command provisions the virtual key" names the fields of the request. Three new requirements give the default model list, the error when the names cannot be read, and the budget period.

## Impact

- Code: `src/devops_cli/commands/k8s/roadmap_key_bootstrap.py`
- Tests: `tests/commands/k8s/test_bootstrap_roadmap_key.py`
- Documents: `k8s/README.md`, `docs/commands/k8s.md` (generated)
- The change fits one pull request.
- No test and no check mints a key. A person runs the command with `--force` to replace a live key.

## Feasibility

- The defect is in the code: `roadmap_key_bootstrap.py` gives `--models` the default `"devops-*"`, and `_generate_virtual_key` posts `key_alias`, `max_budget`, `rpm_limit` and `models` with no `budget_duration`.
- The set "each model that the Service configuration names" has 4 members in `k8s/devops/configmap.yaml`. The count is from `uv run devops k8s bootstrap-roadmap-key --force --dry-run`, which prints the list and sends no request. The file names a called model only in the section `ai`: `ai.reference_model`, `ai.reference_embedding_model` and `ai.price_overrides` name prices, and no call uses them.
- The gateway runs LiteLLM 1.112.1. In that version, the text of `generate_key_fn` in `litellm/proxy/management_endpoints/key_management_endpoints.py` gives the four options: `models` ("if empty, key is allowed to call all models"), `max_budget`, `budget_duration` ("Budget is reset at the end of specified duration. If not set, budget is never reset", with the forms `30s`, `30m`, `30h` and `30d`) and `rpm_limit`.
- Model access: `_can_object_call_model` in `litellm/proxy/auth/auth_checks.py` permits a request when the list of the key holds the requested name or the group that a router alias gives for that name ("allow if either is in allowed models"). The Service sends each name as its configuration writes it, so a key that lists these names permits each call.
- Router fallback: `litellm/proxy/auth/fallback_model_access.py` says that the gateway tries a router fallback only when the key could request the fallback group directly, unless `general_settings.enforce_fallback_model_access` is `false`. A fallback group that only the gateway configuration names is not in the default list. For such a group, the gateway skips the fallback and returns the error of the first group. A person adds the group with `--models`.

## Existing Tool Considered

The key options of LiteLLM cover the need: `models`, `max_budget`, `budget_duration` and `rpm_limit` of `POST /key/generate`. The settings model `AIConfig` of the package reads the model names from the Service configuration. The change builds no list, no gate and no retry. It deletes the hand-written default `devops-*`.
