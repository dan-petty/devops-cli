# Design

## Context

See `proposal.md` for the fault and its cause. This section holds the state that shapes the fix.

- `GitHubAppConfig` (`src/devops_cli/config/settings.py:1314`) sets `extra="ignore"` (`:1322`) and declares `app_id`, `installation_ids`, `slug`, `token_repository` and `drift_check`. The section therefore accepts any key and drops it, so the old `installation_id` left no trace in the loaded settings.
- `load_settings` already owns the error of a refused key: it catches the pydantic `ValidationError`, collects the `extra_forbidden` entries with `unknown_keys.refused_keys` (`src/devops_cli/config/unknown_keys.py:33`), and raises `unknown_keys.unknown_keys_error` with the override file, the project file and the global file (`src/devops_cli/config/settings.py:3397-3403`). `unknown_keys_error` writes one line for each key: the dotted key, the file and line that `round_trip.find` locates, an optional reason, and the `devops config unset` command (`src/devops_cli/config/unknown_keys.py:43-67`).
- The reason of a line comes from `_reason` (`src/devops_cli/config/unknown_keys.py:94`). It reads the table `CONST_REMOVED_CONFIG_KEYS` (`src/devops_cli/config/constants.py:65`, 2 entries) and the set `CONST_AI_SERVING_SETTINGS` (`:71`), and otherwise returns no text. The line template is `ERRORS.config.unknown_key` (`src/devops_cli/lang/en/errors.py:131`), and a reason starts with a space and ends with a period, as `unknown_key_removed` does (`:135`).
- The settings sources that the load merges are the config files and the declared variables: `SettingVariables` walks the keys of `setting_variables()` alone (`src/devops_cli/config/settings.py:3073`), so an old variable sets no key.
- `devops config unset` edits the active file and loads no settings (`src/devops_cli/commands/config.py:404-418`), so the command that the error names works while the key stops the load.
- The cluster merges `devops-cli-config` (or its sandbox copy) with the override ConfigMap `devops-cli-config-overrides`, which the pod reads through the path that `DEVOPS_CLI_CONFIG_OVERRIDE` names (`k8s/devops/configmap-overrides.yaml`, `k8s/README.md:470`). The load reads the override as its first file, so the error of an old key names that file.
- The tests of the refused key live in `tests/config/test_unknown_config_keys.py`: `_use` and `_load_error` write and load a file under `isolate_devops_cli_config` (`:33-43`), and `_refusing_sections` walks the model tree for sections whose `extra` is `forbid` (`:46-56`), with one test that pins the list (`:98`) and one parametrized test that writes `no_such_key` into each (`:123`).

## Goals / Non-Goals

**Goals:**

- The old `service.github_app.installation_id` stops the settings load and the message names `service.github_app.installation_ids` and the file that holds the old key.
- The section refuses a key that it does not declare, also beside a declared key, so the next rename of a key of this section fails the same way.
- One load path and one error path: no second loader and no alias.

**Non-Goals:**

- No release-path check of the overrides of dan-petty/homelab. `.github/workflows/release.yml:19` sets `permissions: {}` and the file checks out no tree of that repository, so the check has no subject without new cross-repo access.
- No alias or fallback that reads the old scalar. The old value is one integer and the new field is a map keyed by owner (`src/devops_cli/config/settings.py:1329`), and the design of #5327 rejects keeping the old key (`openspec/changes/archive/2026-12-05-5327-owner-installation-ids/design.md:10`).
- No guard over the other settings sections in this change. They keep `extra="ignore"`. #4093 covers the other check of a ConfigMap key against the settings model.
- No check of a stale variable. `DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_ID` sets no key and stays ignored (`src/devops_cli/config/settings.py:3073`); the cluster reads the ConfigMap, which is a file.

## Decisions

### The guard is `extra="forbid"` on `GitHubAppConfig`

One value at `src/devops_cli/config/settings.py:1322` makes the section refuse each key it does not declare, and the existing load path turns the pydantic `extra_forbidden` error into the `ConfigurationError` with the file and the line. No new error class, no new source, no new branch in the loader. The pydantic error of a nested model gives the location `("service", "github_app", "<key>")`, which is the dotted key that `refused_keys` builds.

### The rename reason is a table in `unknown_keys.py`

`_RENAMED_CONFIG_KEYS: Final[dict[str, str]]` holds `{"service.github_app.installation_id": "service.github_app.installation_ids"}`, and `_reason` reads it before the removed-key table. `ERRORS.config.unknown_key_renamed` holds `" Setting {key} replaced it."`, so the line reads:

```
Unknown configuration key 'service.github_app.installation_id' at <file>:5. Setting service.github_app.installation_ids replaced it. Remove it with: devops config unset service.github_app.installation_id
```

The table has one reader, `_reason` of the same module, so it stays a private module-level table there and does not move to `config/constants.py` ([CONTRIBUTING.md](../../../CONTRIBUTING.md), "Closed Lists and Standard Parsers"). It is separate from `CONST_REMOVED_CONFIG_KEYS` because that table holds a release, not a replacement key, and `_reason` gives one reason per key.

### The three tests live in `tests/config/test_unknown_config_keys.py`

The acceptance asks for a load of a config file, and this file holds the fixture and the two helpers that write and load one (`:33-43`). `tests/config/test_settings.py` builds models in code and loads no file (`:1-15`), so the test of the new key alone would need a second copy of `_use`. The three tests are:

- `test_renamed_installation_id_names_the_new_key_and_the_file`: the old key alone raises `ConfigurationError`, and the message holds the file, `service.github_app.installation_id` and `service.github_app.installation_ids`.
- `test_renamed_installation_id_beside_the_new_key_names_the_new_key_and_the_file`: both keys raise the same error.
- `test_installation_ids_without_the_old_key_loads`: the new key alone loads, and `service.github_app.installation_ids` is `{"example-org": 42}`.

The list of `_refusing_sections()` gains `("service", "github_app")` at its end, because `service` is the field after `ai` in `Settings.model_fields` (`uv run python -c` prints `21 24` for the two indices). The parametrized case then writes `no_such_key` under `service.github_app` and asserts the full dotted key and its line, which covers the new guard of every key of the section.

### The cluster document names the refusal

`docs/CLUSTER.md:196` holds the Go-live check of the ConfigMaps and already names `service.github_app.installation_ids` and the override patch. Three sentences there state the refusal:

```
A cluster override that still sets `service.github_app.installation_id` stops the settings load. The pod or the Job reports `Unknown configuration key 'service.github_app.installation_id'` with the file and the line, and the message names `service.github_app.installation_ids`. Change the override patch in `dan-petty/homelab` to the new key.
```

`devops docs check` resolves the code spans of the paragraph, and `dan-petty/homelab` already appears in it.

## Rejected alternatives

- **Read the old key for one release and log a warning (option 1 of the issue).** The old value is one integer, and the new field is a map keyed by owner (`src/devops_cli/config/settings.py:1329`), so the alias cannot choose the owner for the message `service.github_app.installation_ids lacks installation IDs for repository owner(s)` (`src/devops_cli/server/service.py:1502`). The design of #5327 rejects keeping the old key: "rejected under AGENTS Rule 8 ... to keep one canonical configuration surface without fallback ambiguity" (`openspec/changes/archive/2026-12-05-5327-owner-installation-ids/design.md:10`). A warning also leaves the pod running with an empty map, which is the crash loop of the issue.
- **A check in the release path that reads the overrides of dan-petty/homelab (option 2 of the issue).** `.github/workflows/release.yml:19` sets `permissions: {}`, and no job of that file checks out dan-petty/homelab: `git grep -n "homelab" -- .github/workflows` prints nothing. The check would need a new cross-repo token and a new checkout of a private repository in the release job, which SECURITY.md rule 18 keeps out of the release path.
- **A `model_validator` on `GitHubAppConfig` that names the new key.** `unknown_keys.refused_keys` reads only the errors of the type `extra_forbidden` (`src/devops_cli/config/unknown_keys.py:33-40`), so an error of a validator reaches `_config_file_error` and reports the section `service.github_app` with no line and no `devops config unset` command.
- **A second loader or a legacy model that reads the old key.** It is a second configuration path to keep, and #5327 removed the old field on purpose (`openspec/changes/archive/2026-12-05-5327-owner-installation-ids/proposal.md`).

## Risks / Trade-offs

- A stale override still stops the Service: the pod exits with the message and restarts. → The message now names the new key and the file at the first restart, and `docs/CLUSTER.md` names the override patch to change. The release order stays a person step.
- A config file that holds a key of `service.github_app` that this repository does not declare stops every command that loads the settings, which is stricter than today. → The base ConfigMaps hold 3 keys and all 3 are declared (probe of the proposal), and `devops config unset <key>` works while the load fails (`src/devops_cli/commands/config.py:404-418`).
- An old variable `DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_ID` stays ignored. → It sets no key today (`src/devops_cli/config/settings.py:3073`), and the cluster reads the ConfigMap. A guard over the variables is no part of this item.

## Migration Plan

The homelab override must carry `service.github_app.installation_ids` before this release reaches the cluster. This change cannot enforce that order; it makes the failure of a stale key immediate and named. A person changes the override patch in dan-petty/homelab, Argo CD syncs it, and the person restarts the Service with `kubectl -n devops rollout restart deployment/roadmap-service`. No rollback is needed: a config file with the new key loads in both the old and the new release.

## Open Questions

None.
