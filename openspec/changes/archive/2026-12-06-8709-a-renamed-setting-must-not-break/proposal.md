# Proposal: #8709

## Why

Release v0.297.0 (#8654) replaced `service.github_app.installation_id` with the owner-keyed `service.github_app.installation_ids`, and the live ConfigMap `devops-cli-config-overrides` of dan-petty/homelab still set the old key. The `service.github_app` section ignores a key that it does not declare (`src/devops_cli/config/settings.py:1322`), so the load succeeded with an empty owner map: the Service pod crash-looped on `service.github_app.installation_ids lacks installation IDs for repository owner(s)` (`src/devops_cli/server/service.py:1502`), each stage Job failed in `prepare` (`src/devops_cli/lang/en/errors.py:76`), and no message named the old key or the file. A stale override must stop the settings load with the old key, the new key and the file.

## What Changes

- `GitHubAppConfig` sets `extra="forbid"` in place of `extra="ignore"` (`src/devops_cli/config/settings.py:1322`), so `service.github_app` refuses every key that it does not declare, the removed `installation_id` included, and refuses it also beside `installation_ids`. The existing load path turns such a key into the `ConfigurationError` of `unknown_keys.unknown_keys_error`, which gives the file, the line and the `devops config unset` command (`src/devops_cli/config/settings.py:3397`, `src/devops_cli/config/unknown_keys.py:43`). **BREAKING**: a config file or a cluster override that sets an undeclared key under `service.github_app` stops every command that loads the settings until the key is gone.
- A table of renamed keys in `src/devops_cli/config/unknown_keys.py` maps `service.github_app.installation_id` to `service.github_app.installation_ids`, and the reason line of the error names the new key: `Setting service.github_app.installation_ids replaced it.` (a new `ERRORS.config.unknown_key_renamed`, beside `unknown_key_removed` at `src/devops_cli/lang/en/errors.py:135`).
- The acceptance of the issue allows a load with a warning or a failure that names the new key and the file to change. The plan picks a hard refusal at the settings load, not the one-release alias of option 1 and not the release-path check of option 2. The old value is one integer and the new field is an owner-keyed map, so an alias cannot choose the owner, and the design of #5327 rejects keeping both keys (`openspec/changes/archive/2026-12-05-5327-owner-installation-ids/design.md:10`). The release workflow runs with `permissions: {}` and checks out no dan-petty/homelab tree (`.github/workflows/release.yml:19`), so it cannot read the overrides, and the check of option 2 has no subject. This change does not gate a release; it makes a stale key fail at once with the key and the file to change.
- `docs/CLUSTER.md:196` names the refusal in the Go-live check: an override that keeps `service.github_app.installation_id` stops the load, the message names `service.github_app.installation_ids` and the file, and the person changes the override patch in dan-petty/homelab.
- Three tests in `tests/config/test_unknown_config_keys.py` prove the refusal of the old key alone, the refusal beside the new key, and the load of the new key alone. The existing list of refusing sections (`tests/config/test_unknown_config_keys.py:98`) gains `("service", "github_app")`, so its parametrized case covers the new section too.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `config-commands`: MODIFIES "The error of a refused key names its file, its line and the command that removes it" to name `service.github_app` among the refusing sections, and "The error of a refused key gives the reason when it is known" to name the setting that replaced a renamed key. Proven by `uv run pytest -n 4 tests/config/test_unknown_config_keys.py`.
- `github-app-identity`: ADDS "The service.github_app section refuses a key that it does not declare", proven by `uv run pytest -n 4 tests/config/test_unknown_config_keys.py`.

## Impact

- Code: `src/devops_cli/config/settings.py` (the `model_config` of `GitHubAppConfig`), `src/devops_cli/config/unknown_keys.py` (the table of renamed keys and the reason of `_reason`).
- Messages: `src/devops_cli/lang/en/errors.py` (`ConfigErrorMessages.unknown_key_renamed`).
- Tests: `tests/config/test_unknown_config_keys.py`. Two tests passed the undeclared key `bot_login` to `GitHubAppConfig`, and they set `slug` now: `tests/server/test_service_manager.py` and `tests/telemetry/test_service_counter_series.py`.
- Documents: `docs/CLUSTER.md`.
- The change deletes the silent ignore of the `service.github_app` section (`extra="ignore"` at `src/devops_cli/config/settings.py:1322`). It deletes no module and no second loader, because there is one.
- No settings field is added, renamed or removed, so `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` keep their rows, and `docs/ERRORS.md` keeps its codes: a refused key raises the existing `ConfigurationError` (`CONFIGURATION_ERROR`).
- The census of the new guard is the keys of the `service.github_app` section of the two base ConfigMaps. A probe of this plan run parses `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`: each holds the 3 keys `app_id`, `installation_ids` and `slug`, and `GitHubAppConfig` declares 5 fields (`app_id`, `drift_check`, `installation_ids`, `slug`, `token_repository`), so 0 key of a base ConfigMap is unknown. `config.example.yaml` holds no `service` section. The set that the issue names is the one old key, `service.github_app.installation_id`, and the table of renamed keys holds its 1 entry, so the guard refuses it.
- The live cluster: the homelab override must carry `service.github_app.installation_ids` before this release reaches the cluster, and this change cannot enforce that order (see What Changes). The post-merge check reads the override ConfigMap and the pod.
- The change keeps `extra="ignore"` in the other settings sections. An unknown key there still loads in silence, and #4093 covers the other check of a ConfigMap key against the settings model.

## Feasibility

The premise holds against this checkout at `devops-cli 0.304.1` (`uv run devops --version`):

- `GitHubAppConfig` declares no `installation_id` field: `uv run python -c 'from devops_cli.config.settings import GitHubAppConfig; print(sorted(GitHubAppConfig.model_fields))'` prints `['app_id', 'drift_check', 'installation_ids', 'slug', 'token_repository']`.
- The old key loads in silence today. A config file that holds `service.github_app.installation_id: 42` and no `installation_ids`, loaded with `DEVOPS_CLI_CONFIG` set to it, prints `loaded 1001 {}`: no error, and an empty owner map.
- The message that the issue quotes exists in this tree: `src/devops_cli/server/service.py:1502` holds `service.github_app.installation_ids lacks installation IDs`, and `src/devops_cli/lang/en/errors.py:76` holds `has no installation ID configured for repository owner`.
- The load path already turns a refused key into the error of this plan: `src/devops_cli/config/settings.py:3397` reads `unknown_keys.refused_keys(exc)` and raises `unknown_keys.unknown_keys_error` with the override file, the project file and the global file.
- The base ConfigMaps already carry the new key: `k8s/devops/configmap.yaml:177` and `k8s/devops/configmap-sandbox.yaml:175` set `installation_ids: {}` (#8714). This change needs no part of that fix and adds no dependency on it.
- The release path cannot read the overrides: `.github/workflows/release.yml:19` sets `permissions: {}` and the file checks out no dan-petty/homelab tree.

## Existing Tool Considered

Pydantic (https://github.com/pydantic/pydantic, MIT, maintained) covers the refusal: `extra="forbid"` on a model is its own mechanism, and the load path of this repository already reads the resulting `extra_forbidden` error. Its `AliasChoices` reads an old key through a list of aliases, but it writes no deprecation warning and cannot name the new key or the file, so the project keeps that part in its own error. The custom part is small: one `model_config` value, one module-level table with 1 entry, one reason string and three tests, under 40 lines in all, about 15 minutes to write and read. No dependency is added, and no second settings loader exists. The alias of `AliasChoices` is rejected on behavior, not on cost: the old value is one integer, the new field is an owner-keyed map (`src/devops_cli/config/settings.py:1329`), and the design of #5327 rejects keeping the old key (`openspec/changes/archive/2026-12-05-5327-owner-installation-ids/design.md:10`).
