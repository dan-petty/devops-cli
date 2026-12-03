# Tasks

## 1. Behavior: the default models, the budget period and the error

- [x] 1.1 In `tests/commands/k8s/test_bootstrap_roadmap_key.py`, write tests on a Service configuration that the test writes: the request to `/key/generate` holds the model names of that configuration in `models`, with `max_budget`, `budget_duration` and `rpm_limit`; a changed configuration gives a changed list; a product base with no readable configuration ends the command with an error that names the file, with no request and no stored key; `--dry-run` prints the list, the budget and the period and sends no request; `--models` replaces the list; a `--models` value with no model name is a usage error with no request; the error of a configuration that cannot be read names the cause; the list holds the code default of a task that the file does not set; `--product-dir` names another product base
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_bootstrap_roadmap_key.py` fails before the change
- [x] 1.2 In `src/devops_cli/commands/k8s/roadmap_key_bootstrap.py`, read the model names from `configmap.yaml` of the product base with `AIConfig`, add `--product-dir` and `--budget-duration`, send `budget_duration`, print the three values in the dry run, delete the default `devops-*`, refuse a `--models` value with no model name, and name the cause in each error
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_bootstrap_roadmap_key.py`
- [x] 1.3 Regenerate the command reference
  - Verification: `$ uv run devops docs generate --check`

## 2. Documents

- [x] 2.1 In `k8s/README.md`, correct the `devops/roadmap-service-llm-key` bullet: the model list of the Service configuration, the budget for each period, `--models` for a fallback group of the gateway, the copy of the list at the mint, the dry run with a stored key, and the order of a rotation
  - Verification: `$ ! grep -n 'devops-\*' k8s/README.md src/devops_cli/commands/k8s/roadmap_key_bootstrap.py`

## Workflow follow-up

- Pending a person: the key correction of dan-petty/homelab#722 gives the key of the live Service its model list. A new mint needs the old key deleted first, because the gateway refuses a second key with the same alias.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
