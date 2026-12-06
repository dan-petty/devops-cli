# Tasks

## 1. The old installation key stops the settings load

Kind: behavior.

- [x] 1.1 Add the three failing tests to `tests/config/test_unknown_config_keys.py`, after `test_portkey_url_is_refused_as_removed_key_and_absent_from_ai_config`: `test_renamed_installation_id_names_the_new_key_and_the_file` (a config file with `service.github_app.installation_id: 42` and no `installation_ids` raises `ConfigurationError` whose message holds the file path, `service.github_app.installation_id` and `service.github_app.installation_ids`), `test_renamed_installation_id_beside_the_new_key_names_the_new_key_and_the_file` (both keys give the same error) and `test_installation_ids_without_the_old_key_loads` (`installation_ids: {example-org: 42}` loads and the map is `{"example-org": 42}`), with the `_use` and `_load_error` helpers of `:33-43`. Append `("service", "github_app")` to the expected list of `test_the_sections_that_refuse_an_unknown_key_are_ai_its_tasks_and_each_task` (`:98`) and rename that test to `test_the_sections_that_refuse_an_unknown_key_are_ai_its_tasks_and_github_app`; the field order of `Settings.model_fields` puts it after the `ai` entries.
  - Verification: `$ uv run pytest -n 4 tests/config/test_unknown_config_keys.py -q`
- [x] 1.2 Replace `extra="ignore"` with `extra="forbid"` in the `model_config` of `GitHubAppConfig` (`src/devops_cli/config/settings.py:1322`) and keep the other keys of the `ConfigDict` as they are.
  - Verification: `$ uv run pytest -n 4 tests/config/test_unknown_config_keys.py -q`
- [x] 1.3 Add the table `_RENAMED_CONFIG_KEYS: Final[dict[str, str]]` to `src/devops_cli/config/unknown_keys.py`, below `_Location` (`:30`), with the one entry `"service.github_app.installation_id": "service.github_app.installation_ids"` and a docstring line, and read it first in `_reason` (`:94-102`), which returns `ERRORS.config.unknown_key_renamed.format(key=...)`. Add `unknown_key_renamed: str = " Setting {key} replaced it."` to `ConfigErrorMessages` of `src/devops_cli/lang/en/errors.py`, after `unknown_key_removed` (`:135`).
  - Verification: `$ uv run pytest -n 4 tests/config/test_unknown_config_keys.py -q`
- [x] 1.4 Run the neighbouring suites that load the settings and render the ConfigMaps, and fix what the new guard breaks.
  - Verification: `$ uv run pytest -n 4 tests/config tests/github/test_owner_installation_ids.py tests/k8s/test_k8s_configmap.py tests/commands/k8s/test_k8s_devops_stack.py -q`
- [x] 1.5 Regenerate the documents, because the change adds a message under `src/devops_cli/lang/`, and commit each generated file that changes.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 2. The cluster document names the refusal

Kind: documents.

- [x] 2.1 Append to the Go-live check paragraph of `docs/CLUSTER.md:196`, after the sentence about the empty base map, the design's three sentences: a cluster override that still sets `service.github_app.installation_id` stops the settings load, the pod or the Job reports `Unknown configuration key 'service.github_app.installation_id'` with the file and the line and the message names `service.github_app.installation_ids`, and the person changes the override patch in `dan-petty/homelab` to the new key. Keep the paragraph on its one line.
  - Verification: `$ git grep -n -F 'stops the settings load' docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run rumdl-check --files docs/CLUSTER.md`

## Workflow follow-up

- The guard over the other settings sections is no part of this change: they keep `extra="ignore"`. The related check of the example ConfigMap keys against the settings model is #4093.
- Pending an agent: after the merge, write a temporary config file whose `service.github_app` holds only `installation_id: 42`, run `DEVOPS_CLI_CONFIG=<path> uv run devops config show`, and confirm that the command exits 1 with `Unknown configuration key 'service.github_app.installation_id'` and a message that names `service.github_app.installation_ids` and that file. Post the exit code and the message in one comment on #8709.
- Pending an agent: after the release and the Argo CD sync, run `kubectl -n devops get cm devops-cli-config-overrides -o jsonpath='{.data.overrides\.yaml}'` and confirm that the override holds `service.github_app.installation_ids` and no `service.github_app.installation_id`, then run `kubectl -n devops get pods -l app.kubernetes.io/name=roadmap-service` and confirm that the pod is `Running` with 0 restarts. Post both readings in one comment on #8709.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
