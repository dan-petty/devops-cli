# Tasks

## 1. Connect `output.syntax_theme` in the console (behavior)

- [ ] 1.1 Change `tests/output/test_theme_roles.py`: with a config file that sets `output.syntax_theme: ansi_light`, `print_syntax`, `print_syntax_panel`, `SyntaxPayload` and `MarkdownPayload` rendered with no explicit theme use `ansi_light`, and with the default config they use `ansi_dark`. Drop the assertion that `MarkdownPayload(content="# Hi").code_theme` equals `DEFAULT_SYNTAX_THEME`.
  Verification: `$ uv run pytest -n 4 tests/output/test_theme_roles.py`
- [ ] 1.2 Add `resolve_syntax_theme(theme: str | None) -> str` to `src/devops_cli/output/console.py`: the theme the caller names, else `load_settings().output.syntax_theme`. Call it at `console.py:311`, and default `theme` to `None` in `print_syntax` (`:619`) and `print_syntax_panel` (`:726`). Make `MarkdownPayload.code_theme` and `SyntaxPayload.theme` (`src/devops_cli/output/models.py:237`, `:258`) `str | None = None` and resolve them in `render()`. No module of `src/devops_cli/output/` reads `DEFAULT_SYNTAX_THEME` then.
  Verification: `$ uv run pytest -n 4 tests/output/`
  Verification: `$ ! git grep -n DEFAULT_SYNTAX_THEME src/devops_cli/output`

## 2. Remove the six settings with no reader (refactor)

- [ ] 2.1 Remove from `src/devops_cli/config/settings.py` the fields `data.logs_dir`, `gitea.argocd_username`, `roadmap.brain.deny_bytes_max`, `roadmap.brain.jobdigest_bytes_max`, `service.poll_interval_seconds` and `service.poll_interval_idle_seconds` with the `_brain_cap` calls of the two brain caps, the validator `_idle_interval_not_shorter` and its `@model_validator`, and from `src/devops_cli/config/defaults.py` the constants `DEFAULT_SERVICE_POLL_INTERVAL_SECONDS`, `DEFAULT_SERVICE_POLL_INTERVAL_IDLE_SECONDS` and `DEFAULT_LOGS_DATA_DIR`. Do not add the keys to `CONST_REMOVED_CONFIG_KEYS`: the sections `data`, `gitea`, `roadmap.brain`, `service` and `output` read `extra="ignore"`.
  Verification: `$ ! git grep -nw "logs_dir\|argocd_username\|deny_bytes_max\|jobdigest_bytes_max\|poll_interval_seconds\|poll_interval_idle_seconds" src/devops_cli/config/settings.py src/devops_cli/config/defaults.py`
- [ ] 2.2 Remove the `poll_interval_seconds` argument of `render_devops_configmap_content` and `_service_block` in `src/devops_cli/k8s/configmap.py` (`:66`, `:99`, `:134`, `:164`, `:241`, `:255`), so the rendered ConfigMap holds no `service.poll_interval_seconds` key.
  Verification: `$ ! git grep -n poll_interval_seconds src/devops_cli/k8s/configmap.py`
  Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_configmap.py`
- [ ] 2.3 Delete `tests/config/test_service_poll_intervals.py`, and update each test that names a removed setting or constant: `tests/k8s/test_k8s_configmap.py`, `tests/security/test_config_declarations.py` (add the removed variables to its set of removed variables), `tests/ai/benchmark/test_data_dir_configuration.py`, `tests/server/test_server_service.py` (`_make_settings` at `:99-111`), `tests/roadmap/implement/test_roadmap_implement_deadline_settings.py:107`, `tests/roadmap/test_roadmap_service_idle.py`.
  Verification: `$ uv run pytest -n 4 tests/config tests/k8s/test_k8s_configmap.py tests/security/test_config_declarations.py tests/ai/benchmark/test_data_dir_configuration.py tests/server/test_server_service.py tests/roadmap/implement/test_roadmap_implement_deadline_settings.py tests/roadmap/test_roadmap_service_idle.py`
- [ ] 2.4 Add `tests/config/test_every_setting_has_a_reader.py`: for each dotted key of `_field_keys(Settings)` (`src/devops_cli/config/settings.py:4490`) it searches every `.py` file of `src/devops_cli` other than `config/settings.py` for the field name as a whole word, and asserts that each key with no match is a key of its allowlist. The allowlist is a dict from dotted key to reason and holds `roadmap.stage.branch_runs`, `roadmap.implement.branch_runs` and `roadmap.refine.branch_runs` with the reason `#11390`; a second assertion requires each allowlist key to be a declared key of `Settings`. Its docstring states the limit: the guard resolves a name, so a setting whose field name another module uses for another purpose passes it.
  Verification: `$ uv run pytest -n 4 tests/config/test_every_setting_has_a_reader.py`

## 3. Remove the two CLI options with no effect (refactor)

- [ ] 3.1 Remove the `--update-all` / `-u` option of `analyze_pr` (`src/devops_cli/commands/analyze.py:482-490`), with any `HELP` entry only it reads; keep `HELP.analyze.force`, which `:264` and `:377` read.
  Verification: `$ ! uv run devops analyze pr --help | grep -- --update-all`
- [ ] 3.2 Remove the `--scratch-max-age` option of `worktrees_add` (`src/devops_cli/commands/repos.py:1026-1029`); keep `HELP.repos.worktrees_scratch_max_age`, which `:1118` reads.
  Verification: `$ ! uv run devops repos worktrees add --help | grep -- --scratch-max-age`
- [ ] 3.3 Regenerate the command documents: run `uv run devops docs generate`, then commit the regenerated `docs/commands/*.md`.
  Verification: `$ uv run devops docs check`
  Verification: `$ uv run pytest -n 4 tests/commands tests/git/test_agent_worktrees_and_scratch_prune.py`

## 4. Remove the eight functions with no caller (refactor)

- [ ] 4.1 Delete `publish_public_insights` (`src/devops_cli/roadmap/brain_weekly.py:104`) with `project_public_insight` and the helpers only it calls (`_insight_score`, `_insight_member_count`, `_insight_issue_link`), the imports only they used, and the tests only they reach in `tests/roadmap/test_brain_weekly.py`. Keep `public_insights_key`, which `src/devops_cli/server/roadmap_reader.py:394` reads.
  Verification: `$ ! git grep -n "publish_public_insights\|project_public_insight" src/ tests/`
- [ ] 4.2 Delete the module `src/devops_cli/roadmap/alert_triage.py`, whose only entry point `refresh_alert_triage` no product code calls, with `tests/roadmap/test_alert_triage.py` and the row of that test module in `tests/module_durations.json` if it has one; delete `CONST_ROADMAP_ALERT_LABELS_COMMENT_MARKER` from `src/devops_cli/config/constants.py` when the grep shows no other reader.
  Verification: `$ ! git grep -n "alert_triage\|refresh_alert_triage" src/ tests/`
- [ ] 4.3 Delete `CommentReader` (`src/devops_cli/roadmap/item_comments.py:408`) with its `__all__` entry and the tests only it reaches, and drop the sentence about the tool `read_comment` from the module docstring at `:14`.
  Verification: `$ ! git grep -n "CommentReader" src/ tests/`
- [ ] 4.4 Delete `evaluate_trial` (`src/devops_cli/roadmap/model_trials.py:228`) with its `__all__` entry, the model types only it returns (`TrialDecision`, `TrialOutcome`, `AttemptSample`), the helpers and constants only they use, the module docstring lines that name it, and the tests only it reaches; keep `resolve_task_model_choice` and `active_shadow_trial`.
  Verification: `$ ! git grep -nw "evaluate_trial" src/ tests/`
- [ ] 4.5 Delete `lift_deny` (`src/devops_cli/roadmap/brain_store.py:813`) with its `__all__` entry, and drop it from the `watched` set of the scan test at `tests/roadmap/test_brain_store.py:930`; delete the tests that call it.
  Verification: `$ ! git grep -n "lift_deny" src/ tests/`
- [ ] 4.6 Delete `check_argocd_gate` (`src/devops_cli/k8s/argocd_gate.py:325`) with `_check_tree`, `_check_application`, `_check_path_source`, `_check_rendered_doc_placeholders`, `_check_helm_source`, `_host_fields`, `_data_fields`, `_env_fields`, `find_template_domain_occurrences`, `_json_pointer_escape` and `discover_path_applications`, `ArgoCDGateError` in `src/devops_cli/exceptions/k8s.py`, the messages only they read in `src/devops_cli/lang/en/messages.py`, and `tests/k8s/test_k8s_argocd_gate.py` with its row in `tests/module_durations.json`. Keep `discover_argocd_applications`, which four modules import.
  Verification: `$ ! git grep -n "check_argocd_gate\|ArgoCDGateError" src/ tests/`
- [ ] 4.7 Delete `import_cycle_violations` and `interface_layer_violations` (`src/devops_cli/core/import_graph.py:209`, `:269`) with `_is_commands_import_allowed`, `_is_commands_target`, `_statement_commands_targets` and `_all_imports`; keep `build_import_graph` and `verify_acyclic_imports`.
  Verification: `$ ! git grep -n "import_cycle_violations\|interface_layer_violations" src/ tests/`
- [ ] 4.8 Delete the message keys that only the removed code read, including `MESSAGES.serve.poll_failed` (`src/devops_cli/lang/en/messages.py:2811`), and regenerate the documents: run `uv run devops docs generate` and commit what changes.
  Verification: `$ uv run devops docs check`
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_weekly.py tests/roadmap/test_brain_store.py tests/roadmap/test_roadmap_item_comments.py tests/roadmap/test_model_trials.py tests/k8s tests/ai/test_project_digest.py tests/lang`

## 5. Fix the module text, the spec purpose and the generated documents (documents)

- [ ] 5.1 Drop from `docs/roadmap/stage.md:103` the sentence that describes the tool `read_comment`, which no module of `src/devops_cli` defines.
  Verification: `$ ! git grep -n read_comment docs/roadmap/stage.md`
- [ ] 5.2 Edit the Purpose of `openspec/specs/gitops-host-overrides/spec.md` so it no longer names the Argo CD gate, which this change deletes; the delta of this change removes that capability's only requirement.
  Verification: `$ uv run pre-commit run openspec-validate --all-files`
- [ ] 5.3 Confirm the generated documents name no removed setting or option, running `uv run devops docs generate` when they do.
  Verification: `$ ! git grep -n "logs_dir\|argocd_username\|deny_bytes_max\|jobdigest_bytes_max\|poll_interval\|update-all\|scratch-max-age" docs/`

## 6. Integration check (checks)

- [ ] 6.1 Run the repository gates over the finished branch and fix what they report.
  Verification: `$ make lint`
  Verification: `$ make test-openspec`
  Verification: `$ uv run pytest -n 4 tests/config tests/output tests/k8s tests/roadmap/test_brain_weekly.py tests/roadmap/test_brain_store.py`

## Workflow follow-up

- An item filed with `devops roadmap intake` covers the two items this change leaves: the second requirement of `openspec/specs/roadmap-service-loops/spec.md` on a poll loop that no module of `src/devops_cli/server/` runs, and the message `MESSAGES.serve.poll_failed`, which no module reads.
- An item filed with `devops roadmap intake` covers the read route `GET /api/v1/roadmap/repos/{owner}/{name}/insights`, which serves the key `roadmap:v1:brain-insight-public:<owner>/<name>` that no writer fills after this change.
- Pending an agent: after the merge and before the release that ships this change, run `kubectl -n devops get configmap devops-cli-config-overrides devops-cli-config -o yaml` for each live settings ConfigMap, remove any of the keys `data.logs_dir`, `gitea.argocd_username`, `roadmap.brain.deny_bytes_max`, `roadmap.brain.jobdigest_bytes_max`, `service.poll_interval_seconds` and `service.poll_interval_idle_seconds` from the homelab manifest that renders that ConfigMap, and sync; the review agent posts in one comment the command output lines that show none of the six keys in each ConfigMap.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
