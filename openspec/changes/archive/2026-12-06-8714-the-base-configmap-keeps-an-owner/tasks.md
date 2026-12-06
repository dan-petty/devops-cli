## 1. The empty map names the setting and the overrides file

Kind: behavior.

- [x] 1.1 Add the failing tests that assert the message of an empty `installation_ids` map: `test_configured_app_with_empty_installation_ids_names_the_overrides_file` and `test_validate_service_mode_with_empty_installation_ids_names_the_overrides_file` in `tests/github/test_owner_installation_ids.py`, and `test_serve_service_mode_with_empty_installation_ids_exits_1_naming_the_overrides_file` in `tests/server/test_server.py` (the pattern of `tests/server/test_server.py:364-395`, with `DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS` set to `{}`). Each test asserts that the message names `service.github_app.installation_ids`, `DEVOPS_CLI_CONFIG_OVERRIDE` and `devops-cli-config-overrides`; the `configured_app` test also asserts that `github_api.requested == []`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_owner_installation_ids.py tests/server/test_server.py -q`
- [x] 1.2 Add the constant `github_app_installation_ids_empty` to `src/devops_cli/lang/en/errors.py` after `github_app_settings_missing` (`:65-68`) and to `src/devops_cli/lang/en/messages.py` after `github_app_unset` (`:2516-2518`), with the two texts of the design. Split the empty-map case out of the missing-setting branch: in `configured_app` (`src/devops_cli/github/app_installation.py:232-238`) raise the new error when `missing == ["service.github_app.installation_ids"]` and keep `github_app_settings_missing` otherwise; in `validate_service_mode` (`src/devops_cli/server/service.py:1478-1488`) raise the new message in the same case and keep `github_app_unset` otherwise.
  - Verification: `$ uv run pytest -n 4 tests/github/test_owner_installation_ids.py tests/server/test_server.py -q`
- [x] 1.3 Regenerate the documents and commit each generated file that changes.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 2. The override adds its one owner to the empty base map

Kind: test-only edits.

- [x] 2.1 Add `test_an_override_owner_map_adds_its_one_owner_to_an_empty_base_map` to `tests/config/test_setting_sources.py` after `test_an_override_file_merges_over_project_and_global_and_preserves_nested_defaults` (`:180-207`): write a project config with `service.github_app.installation_ids: {}` and an override file with `{"example": 123456}`, set `DEVOPS_CLI_CONFIG_OVERRIDE`, call `load_settings()`, and assert that the map is exactly `{"example": 123456}`. The test reads no manifest file.
  - Verification: `$ uv run pytest -n 4 tests/config/test_setting_sources.py -q`

## 3. The base ConfigMaps hold an empty owner map

Kind: manifests.

- [x] 3.1 Replace the `installation_ids` owner entry of `k8s/devops/configmap.yaml:172-173` and `k8s/devops/configmap-sandbox.yaml:170-171` with the one line `        installation_ids: {}`, and keep the comment above `github_app` as it is.
  - Verification: `$ git grep -n -F "installation_ids: {}" -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml`
  - Verification: `$ ! git grep -n -F "owner: 1" -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml`
- [x] 3.2 Run the manifest validators over the product base.
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 4. The cluster document states that the override sets the owner map

Kind: documents.

- [x] 4.1 Append the design's sentence to the Go-live check paragraph of `docs/CLUSTER.md:195`: the base ConfigMaps set `service.github_app.installation_ids` to an empty map, so the cluster override must set it, for example `service.github_app.installation_ids: {"example": 123456}`. Keep the paragraph on its one line.
  - Verification: `$ git grep -n -F '{"example": 123456}' docs/CLUSTER.md`
  - Verification: `$ uv run pre-commit run rumdl-check --files docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the merge, the release and the Argo CD sync of Application `devops`, run `kubectl -n devops get cm devops-cli-config -o jsonpath='{.data.devops-cli\.yaml}'` and confirm that `service.github_app.installation_ids` holds the configured owner and no `owner: 1` and no temporary `owner` entry. Then run `kubectl -n devops rollout restart deployment/roadmap-service` and `kubectl -n devops get pods -l app.kubernetes.io/name=roadmap-service`: the pod must be `Running` with 0 restarts after 10 minutes, and `kubectl -n devops logs deploy/roadmap-service` must hold no `/app/installations/1` and no `HTTP 404`. The review agent posts both readings in one comment on #8714.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
