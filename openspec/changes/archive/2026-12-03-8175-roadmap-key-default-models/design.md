# Design

## Decisions

- **One source for the model list.** The command reads `configmap.yaml` of the product base, the file from which `deploy-stack` renders ConfigMap `devops-cli-config` and which Argo CD applies. `resolve_product_root` finds the product base, as it does for `deploy-stack`, and `--product-dir` names another one.
- **The settings model reads the names.** `AIConfig` validates the section `ai` of the file. The list is `ai.model`, `ai.decision_model` and the model of each field of `AITasksConfig`, sorted, with each name one time. So the list also holds the code default of a task that the file does not set, such as `review`, and a new task joins the list with no change to the command.
- **The file is read only for a new key.** A run that finds a stored key and gets no `--force` only pushes the Secret. It reads no file, and its dry run prints no key options.
- **`--models` replaces the list.** It is the way to give a group that only the gateway knows, such as a fallback group. A value with no model name is a usage error, because the gateway reads an empty list as each model.
- **Each error names the file and the cause.** The causes are: no file, text that is not YAML, no section `ai`, and a setting that `AIConfig` refuses. `load_yaml` of `src/devops_cli/config/yaml_errors.py` reports text that is not YAML with its line and column, and quotes no text of the file.
- **The key holds a copy of the list.** The gateway stores the list at the mint. A later model change of a Service task needs a new mint, else the gateway refuses the calls of the new model with HTTP 403. `k8s/README.md` says so. #8192 tracks an update of the key in place or a check.
- **The default list holds no fallback group.** Only the gateway configuration names a fallback group, and #8175 asks for the names of the Service configuration from one source. `k8s/README.md` gives the two ways to permit a fallback group. dan-petty/homelab#860 tracks the gateway setting `general_settings.enforce_fallback_model_access`.
- **The budget is 50 USD for each 7 days.** The period has the length of the measured window, so the two numbers compare directly: 50 USD against a spend of 23.06 USD. A key that reaches the budget stops for at most 7 days. `--budget` and `--budget-duration` change the numbers.
- **The gateway checks the form of the period.** The command sends the text of `--budget-duration` as it is. A refused value ends the command with the status and the text of the gateway.

## Rejected alternatives

- **Read the live ConfigMap from the cluster.** `k8s/README.md` says that `--dry-run` "makes no request at all, not even those reads". A dry run could then not print the model list, which #8175 requires.
- **A key with no model list.** LiteLLM reads an empty `models` as "key is allowed to call all models". `CONST_AI_GATEWAY_HOSTED_MODELS` in `src/devops_cli/config/constants.py` names 8 hosted groups of the gateway, and the Service configuration names 1 of them. #8175 asks for the list of the Service.
- **The settings of the workstation (`load_settings`).** They give the models of the person: `DEFAULT_AI_MODEL` in `src/devops_cli/config/defaults.py` is `qwen3.8:27b`, and the Service configuration sets `ai.model` to a hosted model.
- **Ask the gateway for the fallback groups at mint time.** The fallbacks are in `router_settings.fallbacks` of the gateway configuration, which is not in this repository. The command would send one more request for each model, and a dry run could print no result, because it sends 0 requests.
- **A period of 30 days.** 23.06 USD in 7 days is about 99 USD in 30 days. A budget of 50 USD would stop the key after about 15 days of each period.
