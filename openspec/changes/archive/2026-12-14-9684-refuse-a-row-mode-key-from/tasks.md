# Tasks

## 1. Refuse a row-mode key in the override layer

Kind: behavior. Reads: `src/devops_cli/config/settings.py`, `src/devops_cli/lang/en/errors.py`,
`tests/config/test_setting_sources.py`. Changes: `src/devops_cli/config/settings.py`,
`src/devops_cli/lang/en/errors.py`, `tests/config/test_setting_sources.py`.

- [x] 1.1 Add the failing tests to `tests/config/test_setting_sources.py`, after
  `test_an_override_file_merges_over_project_and_global_and_preserves_nested_defaults` (`:180`) and
  in the style of `test_an_override_file_with_invalid_value_names_the_override_file` (`:228`). Add
  `import yaml`, add `from pydantic import BaseModel`, import `RowMode` from
  `devops_cli.config.defaults`, and add two module-level helpers:
  `_nested_mapping(key: str, value: Any) -> dict[str, Any]`, which builds the nested
  mapping of a dotted key, and `_settings_row_mode_keys() -> tuple[str, ...]`, which walks
  `Settings.model_fields` over each annotation that is a `BaseModel` subclass and returns the sorted
  dotted keys of the fields whose annotation is the `RowMode` type. Test the annotation with
  `typing.get_origin(annotation) is Literal and typing.get_args(annotation) == typing.get_args(RowMode)`,
  because `annotation == RowMode` and `annotation is RowMode` fail `mypy --strict`
  (`comparison-overlap`). Then add:
  - `test_an_override_file_that_sets_a_row_mode_stops_the_load_and_names_the_key`: write
    `roadmap: {brain: {mode: "on"}}` to a file under `tmp_path`, set
    `DEVOPS_CLI_CONFIG_OVERRIDE` to it, call `reset_settings_cache()`, and assert that
    `load_settings()` raises `ConfigurationError` with `key == "roadmap.brain.mode"` and the
    override path in the message.
  - `test_the_settings_row_mode_keys_hold_the_known_keys`: assert that `_settings_row_mode_keys()`
    holds `roadmap.brain.mode`, `roadmap.alternatives.references` and
    `roadmap.fix_conflict.tier1_mode`. Assert no count, so that a new `RowMode` field needs no edit
    of the test.
  - `test_an_override_file_that_sets_each_row_mode_stops_the_load`, parametrized over
    `_settings_row_mode_keys()`: write the key with the value `on` to the override file, set
    `DEVOPS_CLI_CONFIG_OVERRIDE`, call `reset_settings_cache()`, and assert that
    `load_settings()` raises `ConfigurationError` with `key` equal to the dotted key and the
    override path in the message.
  - `test_a_project_file_keeps_a_row_mode`: clear `DEVOPS_CLI_ROADMAP_BRAIN_MODE`, call
    `config(roadmap={"brain": {"mode": "on"}})`, and assert that
    `load_settings().roadmap.brain.mode == "on"`.
  Run the command on the base. The tests `test_an_override_file_that_sets_a_row_mode_stops_the_load_and_names_the_key`
  and `test_an_override_file_that_sets_each_row_mode_stops_the_load` must fail on the base (the plan
  run saw 17 failed). `test_the_settings_row_mode_keys_hold_the_known_keys` and
  `test_a_project_file_keeps_a_row_mode` are guards: they pass on the base and must keep passing.
  Verification: `$ uv run pytest -n 4 tests/config/test_setting_sources.py -k row_mode`
- [x] 1.2 Add the message and the guard. In `src/devops_cli/lang/en/errors.py`, add
  `override_row_mode: str = "The override file {path} cannot set the row mode {key}: the merge of a
  person in the product base sets a row mode (ADR 0048)."` to `ConfigErrorMessages` beside
  `not_mapping` (`:192`). In `src/devops_cli/config/settings.py`, add
  `_row_mode_keys(model: type[BaseModel], prefix: str = "") -> Iterator[str]` and
  `_refuse_row_mode_in_override(layers: ConfigLayers) -> None` before `setting_sources` (`:3464`),
  and call `_refuse_row_mode_in_override(layers)` at the start of `setting_sources`. The guard
  calls the existing `_holds` on `layers.override` for each dotted key and raises
  `ConfigurationError(ERRORS.config.override_row_mode.format(path=layers.override_path, key=key),
  key=key)` for the first key that is present.
  Verification: `$ uv run pytest -n 4 tests/config/test_setting_sources.py && uv run mypy --strict src/devops_cli/config/settings.py`
- [x] 1.3 Confirm that the two override tests that are not row modes still pass, with the new
  tests: `test_an_override_file_merges_over_project_and_global_and_preserves_nested_defaults`
  (`:180`, an override of `ai.reference_model` and `roadmap.implement.repair_rounds`) and
  `test_an_override_owner_map_adds_its_one_owner_to_an_empty_base_map` (`:210`, an override of
  `service.github_app.installation_ids`).
  Verification: `$ uv run pytest -n 4 tests/config/test_setting_sources.py -k "override_file_merges or override_owner_map or row_mode"`

## 2. Documents

Kind: documents. Reads: `src/devops_cli/docs/generator.py`, `docs/CONFIGURATION.md`,
`k8s/README.md`. Changes: `src/devops_cli/docs/generator.py`, `docs/CONFIGURATION.md`,
`k8s/README.md`.

- [x] 2.1 Add the rule to the intro of `generate_configuration_docs`
  (`src/devops_cli/docs/generator.py:1014`), after the sentence that gives the order of the
  sources: `DEVOPS_CLI_CONFIG_OVERRIDE` cannot set a row mode, because the merge of a person in
  the product base sets a row mode (ADR 0048). Run `uv run devops docs generate`, so that the
  sentence appears in `docs/CONFIGURATION.md`.
  Verification: `$ uv run devops docs generate && uv run devops docs check && git grep -c 'cannot set a row mode' docs/CONFIGURATION.md`
- [x] 2.2 Add the same rule to the cell of the `Cluster overrides` row of the table in section
  Homelab Values at Deploy Time of `k8s/README.md` (`:502-509`): the override file cannot set a
  row mode, because the merge of a person in the product base sets a row mode (ADR 0048).
  Verification: `$ git grep -c 'cannot set a row mode' k8s/README.md && uv run pre-commit run rumdl-check --hook-stage manual --files k8s/README.md && uv run devops docs check`

## 3. Run the repository checks

- [x] 3.1 Validate the change with strict validation and correct each finding.
  Verification: `$ openspec validate 9684-refuse-a-row-mode-key-from --strict`
- [x] 3.2 Run the lint target and correct each finding.
  Verification: `$ make lint`
- [x] 3.3 Run the touched test file and the documentation check on the final tree.
  Verification: `$ uv run pytest -n 4 tests/config/test_setting_sources.py && uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with
  `uv run devops openspec archive 9684-refuse-a-row-mode-key-from`.
- Pending an agent: after the release that holds this change is live in homelab, run
  `kubectl -n devops rollout status deploy/roadmap-service` and post the result in one comment on
  #9684. The command must report that the deployment rolled out successfully, which shows that the
  live override holds no row-mode key.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change
  alters paths under `src/`.
