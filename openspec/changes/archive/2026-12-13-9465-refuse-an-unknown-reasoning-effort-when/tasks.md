# Tasks

## 1. Refuse an unknown reasoning effort in the settings type

Kind: behavior. Reads: `src/devops_cli/config/settings.py`,
`tests/config/test_config_file_value_errors.py`. Changes: `src/devops_cli/config/settings.py`,
`tests/config/test_reasoning_effort.py`.

- [x] 1.1 Add `tests/config/test_reasoning_effort.py` with the failing tests. Build `Settings` with
  `Settings.model_validate({"ai": {"reasoning_effort": "lwo"}})` and with
  `Settings.model_validate({"ai": {"tasks": {"refine": {"reasoning_effort": "lwo"}}}})`, and assert
  that each call raises `ValidationError` whose location is the dotted key and whose message lists
  `none`, `minimal`, `low`, `medium`, `high`, `xhigh` and `max`. Write a config file with each key
  and call `load_settings`, and assert that each call raises `ConfigurationError` with `.key` equal
  to the dotted key. Assert that `set(get_args(AIReasoningEffort))` equals the members of
  `openai.types.shared.ReasoningEffort`. The config-file case follows
  `tests/config/test_config_file_value_errors.py` and calls `reset_settings_cache()` after the
  write.
  - Verification: `$ uv run pytest -n 4 tests/config/test_reasoning_effort.py`
- [x] 1.2 Add `AIReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]` to `src/devops_cli/config/settings.py`. Annotate `AITaskOverride.reasoning_effort` (`:850`) and `AIConfig.reasoning_effort` (`:1104`) as `AIReasoningEffort | None`. Keep the existing default `None`.
  - Verification: `$ uv run pytest -n 4 tests/config/test_reasoning_effort.py tests/config/test_settings.py tests/config/test_config_file_value_errors.py`

## 2. Prove each accepted level reaches a gateway model

Kind: test-only. Reads: `src/devops_cli/ai/pydantic_ai_bridge.py`,
`tests/ai/test_pydantic_ai_profiles_and_providers.py`. Changes:
`tests/ai/test_pydantic_ai_profiles_and_providers.py`.

- [x] 2.1 Add a parametrized test to `tests/ai/test_pydantic_ai_profiles_and_providers.py` that
  sets `ai.tasks.refine.reasoning_effort` to each member of
  `openai.types.shared.ReasoningEffort`. Reuse `_remote_settings`, `_TASK_EFFORT_MODEL` and the
  `remote_bridge` fixture, build the task settings with
  `settings.model_copy(update={"ai": settings.ai.for_task("refine")})`, and call
  `resolve_pydantic_ai_model(_TASK_EFFORT_MODEL, settings=task_settings)`. Assert that
  `resolved.settings["openai_reasoning_effort"]` equals the member.
  - Verification: `$ uv run pytest -n 4 tests/ai/test_pydantic_ai_profiles_and_providers.py`

## 3. Name the accepted levels in the generated configuration docs

Kind: behavior. Reads: `src/devops_cli/config/settings.py`,
`src/devops_cli/docs/generator.py`, `src/devops_cli/config/env.py`,
`tests/docs/test_docs.py`. Changes: `src/devops_cli/config/settings.py`, `docs/CONFIGURATION.md`,
`docs/ENV_VARS.md`, `tests/docs/test_docs.py`.

- [x] 3.1 Add a failing test to `tests/docs/test_docs.py` with the `generator` fixture. Render
  `generator.generate_configuration_docs()` and
  `generator.render_env_vars_markdown(get_all_env_var_specs())`. Assert that each member of
  `openai.types.shared.ReasoningEffort` appears in each rendered page.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py`
- [x] 3.2 Change the description of `AIConfig.reasoning_effort` to `AI reasoning effort level (none, minimal, low, medium, high, xhigh or max)`. Run `uv run devops docs generate` to rewrite `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`. Commit the two generated pages.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py && uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with
  `uv run devops openspec archive 9465-refuse-an-unknown-reasoning-effort-when`.
- Pending an agent: run `uv run pytest -n 4 tests/config/test_reasoning_effort.py` after the merge
  and post the pass count, or the failing test id and its assertion, in one comment on #9465.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change
  alters paths under `src/`.
