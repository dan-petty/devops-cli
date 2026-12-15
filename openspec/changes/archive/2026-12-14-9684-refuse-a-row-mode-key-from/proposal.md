# Proposal

## Why

The override config layer can set any row mode, so an agent merge in `dan-petty/homelab` can turn a row `on` with no person merge in this repository (#9684). ADR 0048 says that the merge of a person in the product base sets a row mode, and this guard must be live before any brain row can reach `on`.

## What Changes

- The settings load SHALL refuse a row-mode key in the file that `DEVOPS_CLI_CONFIG_OVERRIDE` names. A row-mode key is the dotted key of a settings field whose type is `RowMode`. The load SHALL find the set from the `Settings` model at load time and SHALL keep no hand-written key list.
- The refusal SHALL raise `ConfigurationError` with `key` set to the dotted key, for example `roadmap.brain.mode`. The message SHALL name the override file and SHALL state the ADR 0048 rule: the merge of a person in the product base sets a row mode.
- The project file, the global file and the product base ConfigMap SHALL keep their row modes. The variable layer stays out of scope, as the known limit of the issue records.
- The generated `docs/CONFIGURATION.md` SHALL state the rule, and `k8s/README.md` SHALL state it in the section Homelab Values at Deploy Time.
- The settings load behaves differently, so a consumer observes the change and the change carries a spec delta. The delta adds one requirement to `devops-configmap-layering`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `devops-configmap-layering`: one ADDED requirement, "The override config layer cannot set a row mode". It refuses a row-mode key in the override file and keeps the project, global and product base layers unchanged.

## Impact

- Code: `src/devops_cli/config/settings.py` (the walk of the `Settings` model and the check in `setting_sources`) and `src/devops_cli/lang/en/errors.py` (the message).
- Tests: `tests/config/test_setting_sources.py`.
- Documents: `src/devops_cli/docs/generator.py`, generated `docs/CONFIGURATION.md`, and `k8s/README.md`.
- No dependency, manifest, workflow or service change.
- The change fits one pull request.

## Feasibility

- The premise holds at the plan commit. The `Settings` model holds 16 fields of type `RowMode`, and a walk of `Settings.model_fields` over the nested section models printed 16 dotted keys. The keys run from `roadmap.alternatives.adr_conflicts` to `roadmap.usage_errors.mode`, and `roadmap.brain.mode`, `roadmap.alternatives.references` and `roadmap.fix_conflict.tier1_mode` are among them. The probe command and its output are in `design.md`, section Decision 1.
- `setting_sources` (`src/devops_cli/config/settings.py:3464-3483`) builds the sources in the order variable, override, project, global. `load_settings` calls it on every load (`:3568`), and `_config_layers` returns a cached `ConfigLayers` with no key check (`:3434-3441`).
- `k8s/` holds no row-mode variable. `grep -rn "DEVOPS_CLI_ROADMAP_.*_MODE" k8s/` printed nothing. The product base ConfigMap sets the row modes (`k8s/devops/configmap.yaml:245-298`).
- The homelab patch is in `dan-petty/homelab`, not in this checkout. The issue records that the patch sets only `service.*`, `store.*` and `tf.stacks` at `dc98f40`. The post-merge check `kubectl -n devops rollout status deploy/roadmap-service` proves that the live override holds no row-mode key.
- The guard restricts each of the 16 keys in the override layer. No key is allowlisted, and each key stays allowed in the project and global layers.

## Existing Tool Considered

- pydantic-settings gives the layered settings sources and their order, and the project imports it at `src/devops_cli/config/settings.py:39`. The alternatives check of 2026-12-13 in the issue body records that searches found no tool that refuses a key in one config layer. `MappingSource` (`src/devops_cli/config/settings.py:3274-3286`) is a class of this project, not of the library, so the guard is a check of the override mapping before the sources merge.
- Cost to build, keep and fix the check: about 0.3 M tokens and 0.25 agent-day (effort S). The change deletes no code.
