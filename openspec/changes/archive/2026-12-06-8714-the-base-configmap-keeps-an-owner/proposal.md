# Proposal: #8714

## Why

The two base ConfigMaps hold a placeholder owner in the owner map: `k8s/devops/configmap.yaml:172-173` and `k8s/devops/configmap-sandbox.yaml:170-171` set `service.github_app.installation_ids` to `{owner: 1}`. The settings loader merges the cluster override over the base, so a cluster that names its own owner holds two entries: the real one and `owner: 1`. A probe of the plan run loads a base map of `{owner: 1}` with an override of `{example: 42}` and prints `{'owner': 1, 'example': 42}`. The startup grant check of #8654 reads `GET /app/installations/{installation_id}` for each configured owner (`src/devops_cli/github/app_installation.py:607-612`, `:536`), so it reads installation 1, GitHub answers HTTP 404, and the Service pod crash-loops. The placeholder `installation_id: 1` of the old scalar worked, because an override replaces a scalar; a map entry cannot be replaced by an override that names another key.

## What Changes

- `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` set `service.github_app.installation_ids: {}` and hold no `owner: 1` entry. The key stays visible, so a person sees that the cluster override must set it. A manifest is observable, so this change carries a delta.
- `configured_app` (`src/devops_cli/github/app_installation.py:232-238`) and `validate_service_mode` (`src/devops_cli/server/service.py:1478-1488`) give a message for the empty map that names `service.github_app.installation_ids`, the overrides file `DEVOPS_CLI_CONFIG_OVERRIDE` and ConfigMap `devops-cli-config-overrides`. Today both name only the setting: `configured_app` prints `...these settings are not set: service.github_app.installation_ids. Set them with 'devops config set'.` and `validate_service_mode` prints `Configuration error: the Service acts as a GitHub App, so service.github_app.installation_ids must be configured.` A message is observable, so this change carries a delta. The check stays where the code needs an installation, not at settings load: `installation_ids` defaults to `{}` (`src/devops_cli/config/settings.py:1325-1331`, `docs/CONFIGURATION.md:569`), so a settings load of an empty map is valid.
- A test in `tests/config/test_setting_sources.py` loads a base layer of `installation_ids: {}` and an override file that names owner `example` with installation 123456, and asserts that the merged map is exactly `{"example": 123456}`. The deep merge already gives this result, so the test pins the guarantee that the issue asks for and changes no code. The acceptance asks for a test of the base ConfigMap merged with an override; the rule of `openspec/config.yaml` for `specs` forbids a test that reads a manifest, so the test passes the base map content as a layer, and the base manifest itself is proven by the validator commands.
- `docs/CLUSTER.md` states in its Go-live check (`docs/CLUSTER.md:195`) that the base ConfigMaps set `installation_ids: {}` and that the cluster override must set `service.github_app.installation_ids`, with the example `{"example": 123456}`. The document is observable, so this change carries a delta.
- `check_installation_grant` keeps its code. It already loops over `sorted(config.installation_ids)` (`src/devops_cli/github/app_installation.py:607`) and reads the installation of each configured owner alone, so with the placeholder gone it reads no placeholder. `tests/github/test_owner_installation_ids.py:162-190` already asserts exactly `GET /app/installations/42` and `GET /app/installations/99` for two configured owners.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `devops-configmap-layering`: ADDS the requirement "The base ConfigMaps set an empty installation_ids map", proven by `uv run devops k8s lint k8s/devops` and `uv run pre-commit run kubeconform --hook-stage manual --all-files`. ADDS the requirement "A cluster override adds its owner to the empty base map", proven by `tests/config/test_setting_sources.py`. ADDS the requirement "The cluster document states that the override sets the owner map", proven by `git grep` and `uv run pre-commit run rumdl-check --files docs/CLUSTER.md`.
- `github-app-identity`: ADDS the requirement "An empty installation_ids map names the setting and the overrides file", proven by `tests/github/test_owner_installation_ids.py` for `configured_app` and for `validate_service_mode`, and by `tests/server/test_server.py` for the command. The existing requirements "The private key in the environment makes the process act as the App" and "The Service starts only as the App" keep their text; the new requirement narrows the empty-map case of each.

## Impact

- Manifests: `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`.
- Code: `src/devops_cli/github/app_installation.py`, `src/devops_cli/server/service.py`.
- Messages: `src/devops_cli/lang/en/errors.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/github/test_owner_installation_ids.py`, `tests/server/test_server.py`, `tests/config/test_setting_sources.py`.
- Documents: `docs/CLUSTER.md`.
- No setting is added, changed or removed, so `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` keep their rows. No generated document changes, because `docs/ERRORS.md` is generated from the exception classes of `src/devops_cli/exceptions/base.py` and not from the message catalogs; the implement step still runs `uv run devops docs generate` and `uv run devops docs check` in the message group.
- The live cluster: after Argo CD syncs the two ConfigMaps and the override carries the real owner, the Service pod starts and its startup check reads only the configured installation. The base alone holds no installation, so a cluster with no override refuses the Service start with the message that names the override. The issue says homelab added a temporary entry for the owner `owner` to keep the Service up until this change lands; that entry lives in the homelab repository and this change does not touch it, and the post-merge check reads whether it is gone.
- The set of base ConfigMaps that the issue names is the two files above. `git grep -n -F "owner: 1" -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` prints 2 lines, one in each file, and `git grep -n "installation_ids" -- k8s/` prints only the 2 keys of those files. The change removes both placeholder entries and allowlists no member.

## Feasibility

The premise holds against this checkout, at `devops-cli 0.301.1` (`uv run devops --version`) and `kubectl` client v1.37.3:

- The placeholders are where the issue says: `sed -n 172,173p k8s/devops/configmap.yaml` prints `        installation_ids:` and `          owner: 1`, and `sed -n 170,171p k8s/devops/configmap-sandbox.yaml` prints the same two lines.
- The merge keeps both entries. A probe of the plan run writes a base file with `installation_ids: {owner: 1}` and an override file with `{example: 42}`, sets `DEVOPS_CLI_CONFIG` and `DEVOPS_CLI_CONFIG_OVERRIDE`, and prints `dict(load_settings().service.github_app.installation_ids)` as `{'owner': 1, 'example': 42}`. The same probe with `installation_ids: {}` in the base prints `{'example': 42}`.
- An empty map loads with no error: `GitHubAppConfig.installation_ids` has `default_factory=dict` (`src/devops_cli/config/settings.py:1325-1331`), and `docs/CONFIGURATION.md:569` gives the default `{}`.
- The current messages name the setting and no override: a probe of the plan run with an empty map prints `configured_app: ConfigurationError | The environment holds DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY, so this process acts as a GitHub App, but these settings are not set: service.github_app.installation_ids. Set them with 'devops config set'.` and `validate_service_mode: ValidationError | Configuration error: the Service acts as a GitHub App, so service.github_app.installation_ids must be configured.`
- The startup check reads each configured owner: `src/devops_cli/github/app_installation.py:607` holds `for owner in sorted(config.installation_ids):`, and `:536` holds `path = f"/app/installations/{target.installation_id}"`. A placeholder in the map is therefore a configured owner and is read.
- The cluster reaches the override through the file that the deployment mounts: `k8s/devops/roadmap-service/deployment.yaml:138-140` sets `DEVOPS_CLI_CONFIG_OVERRIDE=/config/overrides.yaml`, and `:228-234` projects ConfigMap `devops-cli-config-overrides` into `/config`.
- The merge test belongs in `tests/config/test_setting_sources.py`, not in `tests/k8s/test_k8s_configmap.py`: `grep -c override tests/k8s/test_k8s_configmap.py` prints 0, and the existing override test is `tests/config/test_setting_sources.py:180`. The folder under `tests/` mirrors the package under `src/devops_cli/config/`.
- The validator commands exist and pass on the base: `uv run devops k8s lint k8s/devops` prints `✓ Kube-linter audit passed: no security warnings.`, and `kubeconform -v` prints `v0.8.0`.
- Not checked, because it needs the live cluster: the crash-loop log of 2026-12-05 20:09Z and the content of the live override ConfigMap. The issue gives both, and the plan depends on neither.

## Existing Tool Considered

The alternatives check of 2026-12-05 in the issue gives the verdict `none` and names no tool. It found only generic YAML tools such as Kustomize. No tool removes the project's placeholder owner entry, merges the base ConfigMap with a cluster override, or validates the settings map, so the fix stays in the repository. This change builds no tool: it edits 2 manifest lines, 2 message constants, 2 error branches and 4 test cases, which costs about 2 hours of agent time and under 50k tokens to build, and a manifest entry and a message cost nothing to keep. It deletes no internal code; it deletes the 2 placeholder entries of the base ConfigMaps.
