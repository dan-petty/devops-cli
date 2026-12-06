# Design

## Context

See `proposal.md` for the motivation. The constraints that shape the approach:

- The settings loader deep-merges the override file over the base file. A probe of the plan run loads a base map of `{owner: 1}` with an override of `{example: 42}` and prints `{'owner': 1, 'example': 42}`; the same probe with a base map of `{}` prints `{'example': 42}`. So the placeholder entry is the whole cause, and no merge code changes.
- `installation_ids` is a `dict[str, int]` with `default_factory=dict` (`src/devops_cli/config/settings.py:1325-1331`), and `docs/CONFIGURATION.md:569` gives the default `{}`. An empty map is a valid setting, so the settings load must not refuse it.
- Two code paths refuse the empty map today: `configured_app` (`src/devops_cli/github/app_installation.py:232-238`) for a process that needs an installation, and `validate_service_mode` (`src/devops_cli/server/service.py:1478-1488`) for `devops serve --service`. Both name only `service.github_app.installation_ids`.
- The cluster reaches the override through `DEVOPS_CLI_CONFIG_OVERRIDE=/config/overrides.yaml` and the projected ConfigMap `devops-cli-config-overrides` (`k8s/devops/roadmap-service/deployment.yaml:138-140`, `:228-234`).
- A test under `tests/` never asserts a value of a manifest (`openspec/config.yaml`, rules of `specs`). The manifest is proven by the validator commands that the repository already runs.

## Goals / Non-Goals

**Goals:**

- The base ConfigMaps hold no owner entry, and the merged map holds exactly the owner that the override names.
- A person who reads the refusal of an empty map learns the setting, the file and the ConfigMap that set it.
- The startup grant check reads the installation of each configured owner alone.

**Non-Goals:**

- No change to the merge code, to `GitHubAppConfig` validation, to the default of `installation_ids`, or to `check_installation_grant`.
- No guard that reads `k8s/devops/configmap.yaml` in a test.
- No change to the `installation_ids` rows of `docs/CONFIGURATION.md` or `docs/ENV_VARS.md`: the setting keeps its name, type and default.

## Decisions

- **Both base ConfigMaps set `installation_ids: {}` and keep the key.** `k8s/devops/configmap.yaml:172-173` and `k8s/devops/configmap-sandbox.yaml:170-171` become one line each: `        installation_ids: {}`. The key stays visible because a person who reads the base must see that the cluster override sets it. The value `{}` loads as the model default, and `render_devops_configmap_content` replaces the whole `service` section from the active settings (`src/devops_cli/k8s/configmap.py:146-152`), so the render path of `devops k8s deploy-stack` is unchanged.
- **The empty map gets one new message in each catalog, raised only when it is the only setting that is missing.** In `configured_app`, replace the single `if config.app_id is None or not config.installation_ids or config.slug is None:` branch with `if missing:` and two raises: when `missing == ["service.github_app.installation_ids"]`, raise `ConfigurationError` with the new `ERRORS.git.github_app_installation_ids_empty`; else keep `ERRORS.git.github_app_settings_missing` with `missing[0]` as the key. In `validate_service_mode`, do the same split with `MESSAGES.serve.github_app_installation_ids_empty` and `MESSAGES.serve.github_app_unset`. The split keeps the existing behavior when `app_id` or `slug` is also missing, so the scenario "The key is in the environment and an App setting is not set" still names `service.github_app.app_id` and `service.github_app.installation_ids`, and `tests/server/test_server.py:364-395` still reads all three names.
- **The message names the setting, `DEVOPS_CLI_CONFIG_OVERRIDE` and ConfigMap `devops-cli-config-overrides`.** The new constant in `src/devops_cli/lang/en/errors.py`, after `github_app_settings_missing` (`:65-68`), is:

  ```
  github_app_installation_ids_empty: str = (
      "The environment holds {key_env}, so this process acts as a GitHub App, but "
      "service.github_app.installation_ids is empty. Set it with 'devops config set "
      "service.github_app.installation_ids'; in a cluster, the overrides file "
      "DEVOPS_CLI_CONFIG_OVERRIDE (ConfigMap devops-cli-config-overrides) sets it."
  )
  ```

  The new constant in `src/devops_cli/lang/en/messages.py`, after `github_app_unset` (`:2516-2518`), is:

  ```
  github_app_installation_ids_empty: str = (
      "Configuration error: service.github_app.installation_ids is empty. In a cluster, the "
      "overrides file DEVOPS_CLI_CONFIG_OVERRIDE (ConfigMap devops-cli-config-overrides) sets it; "
      "elsewhere, set it with 'devops config set service.github_app.installation_ids'."
  )
  ```

  Both texts name a command that a workstation can run, so a workstation that never sets the override variable still reads an action.
- **The merge case is a settings test in `tests/config/test_setting_sources.py`.** It writes a project config with `service.github_app.installation_ids: {}` and an override file with `{"example": 123456}`, sets `DEVOPS_CLI_CONFIG_OVERRIDE`, calls `load_settings()`, and asserts `== {"example": 123456}`. It copies the shape of `test_an_override_file_merges_over_project_and_global_and_preserves_nested_defaults` (`tests/config/test_setting_sources.py:180-207`). It does not read the manifest, so the manifest requirement is proven by `uv run devops k8s lint k8s/devops` and `uv run pre-commit run kubeconform --hook-stage manual --all-files` alone.
- **The Service start case is a CLI test in `tests/server/test_server.py`.** It sets `DEVOPS_CLI_SERVICE_REPOS`, calls `_set_github_app` (`tests/server/test_server.py:341-361`), then sets `DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS` to `{}`, invokes `serve_app` with `--service` as `tests/server/test_server.py:364-395` does, and asserts exit code 1 and the three names in the output. The empty-map check runs before the webhook secret is read (`src/devops_cli/server/service.py:1487-1488`, `:1515-1520`), so the test sets no secret.
- **`check_installation_grant` keeps its code.** It loops over `sorted(config.installation_ids)` (`src/devops_cli/github/app_installation.py:607`) and reads `GET /app/installations/{installation_id}` for each entry (`:536`), and `tests/github/test_owner_installation_ids.py:162-190` asserts exactly two reads for two configured owners. With the placeholder gone from the base, no configured owner is a placeholder.
- **`docs/CLUSTER.md:195` gets one sentence at the end of the Go-live check paragraph.** The paragraph holds one line per paragraph, so append to that line:

  ```
  The base ConfigMaps set `service.github_app.installation_ids` to an empty map, so the cluster override must set it, for example `service.github_app.installation_ids: {"example": 123456}`.
  ```

  The example uses the `example` owner form, so the document holds no private owner and no real installation ID.
- **No generated document changes.** `docs/ERRORS.md` is generated from the exception classes of `src/devops_cli/exceptions/base.py` (`src/devops_cli/docs/generator.py:75`), and the new constants are catalog entries that no generator reads. The message group still runs `uv run devops docs generate` and commits any file that changes, as the repository rule asks for a change under `src/devops_cli/lang/`.

## Rejected alternatives

- **Refuse the empty map when the settings load, with a validator on `GitHubAppConfig.installation_ids`.** Rejected: the field declares `default_factory=dict` (`src/devops_cli/config/settings.py:1325-1331`) and `docs/CONFIGURATION.md:569` declares the default `{}`, so a load-time refusal contradicts the declared default and stops every command that never needs an installation, such as a workstation that only reads the configuration. A probe of the plan run loads the empty map with no error, which is the behavior that the issue asks to keep.
- **Omit the `installation_ids` key from the base ConfigMaps.** Rejected: the model default is `{}` (`src/devops_cli/config/settings.py:1325-1331`), so omission and an empty map load the same, but an omitted key hides from a person that the cluster override must set it. `k8s/devops/configmap-overrides.yaml:1-4` already tells a consumer to patch the App identifiers into the override, and the visible key keeps that instruction next to the setting.
- **Name only `service.github_app.installation_ids` in the message, as `github_app_settings_missing` does.** Rejected: the setting reaches a pod only from the override file (`k8s/devops/roadmap-service/deployment.yaml:138-140`, `:228-234`), so the setting name alone does not tell a person where to write the owner. A probe of the plan run prints the old message, which holds `Set them with 'devops config set'.` and names neither the variable nor the ConfigMap.
- **Put the merge test in `tests/k8s/test_k8s_configmap.py`, as the refine step of the issue proposed.** Rejected: `grep -c override tests/k8s/test_k8s_configmap.py` prints 0, and the existing override merge test is `tests/config/test_setting_sources.py:180`, so the file that the refine step names holds no merge case. The folder under `tests/` mirrors the package under test (`src/devops_cli/config/`), which is the repository rule of `openspec/config.yaml`.
- **Make the merge test read `k8s/devops/configmap.yaml` and assert its map.** Rejected: the rules of `specs` in `openspec/config.yaml` say that no test asserts a value of a manifest or a config file and that a manifest scenario names a validator command. The manifest is proven by `uv run devops k8s lint k8s/devops` and `uv run pre-commit run kubeconform --hook-stage manual --all-files`, and the test proves the merge semantics.
- **Add a guard test that fails when the placeholder returns to the base ConfigMaps.** Rejected: such a test reads the manifest, which the same rule forbids, and the cause is fixed at its source by the manifest change. The existing `test_multi_owner_grant_check_reads_every_installation_at_service_start` pins the reads of the configured owners.

## Risks / Trade-offs

- **A cluster with no override refuses the Service start instead of crash-looping.** That is the intended behavior, and the message names the override. The document sentence tells a person what to write, and the existing base already required the App settings.
- **The live cluster keeps the placeholder until Argo CD syncs the base ConfigMap.** The Service keeps crash-looping until the sync, as it does today. The homelab override already carries the real owner, so the sync is the fix, and the post-merge check reads the synced ConfigMap.
- **The new message names a variable that a workstation may not set.** The message also gives `devops config set service.github_app.installation_ids`, so the workstation has an action.
- **The homelab override may keep the temporary `owner` entry that the issue describes.** It lives in the homelab repository, which this change does not touch. The post-merge check reads the live map, so a remaining entry is reported rather than hidden, and with the base empty the Service reads only the entries of the override.

## Migration Plan

Merge the pull request, then release the Service image. Argo CD syncs `devops-cli-config` and `devops-cli-config-sandbox` with the empty map, and the override carries the real owner. `kubectl -n devops rollout restart deployment/roadmap-service` starts a pod whose startup check reads only the real installation. Rollback of the manifest alone brings the placeholder back and the crash-loop with it, so a rollback reverts the whole change.

## Open Questions

None.
