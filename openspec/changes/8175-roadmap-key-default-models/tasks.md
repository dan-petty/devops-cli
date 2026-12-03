# Tasks

## 1. Behavior: the default models, the budget period and the error

- [x] 1.1 In `tests/commands/k8s/test_bootstrap_roadmap_key.py`, write tests on a Service configuration that the test writes: the request to `/key/generate` holds the model names of that configuration in `models`, with `max_budget`, `budget_duration` and `rpm_limit`; a changed configuration gives a changed list; a product base with no readable configuration ends the command with an error that names the file, with no request and no stored key; `--dry-run` prints the list, the budget and the period and sends no request; `--models` replaces the list
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_bootstrap_roadmap_key.py` fails before the change
- [x] 1.2 In `src/devops_cli/commands/k8s/roadmap_key_bootstrap.py`, read the model names from `configmap.yaml` of the product base with `AIConfig`, add `--product-dir` and `--budget-duration`, send `budget_duration`, print the three values in the dry run, and delete the default `devops-*`
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_bootstrap_roadmap_key.py`
- [x] 1.3 Regenerate the command reference
  - Verification: `$ uv run devops docs generate --check`

## 2. Documents

- [x] 2.1 In `k8s/README.md`, correct the `devops/roadmap-service-llm-key` bullet: the model list of the Service configuration, the budget for each period, `--models` for a fallback group of the gateway
  - Verification: `$ ! grep -n 'devops-\*' k8s/README.md src/devops_cli/commands/k8s/roadmap_key_bootstrap.py`

## Workflow follow-up

- Pending a person: mint the new key of the live Service with `devops k8s bootstrap-roadmap-key --force`, and delete the old key on the gateway.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
