# Tasks

## 1. Connect `output.syntax_theme` in the console (behavior)

- [x] 1.1 In `tests/output/test_theme_roles.py`, replace `test_syntax_theme_defaults_to_ansi_dark_and_honors_setting` with one test of two cases: the default config gives `ansi_dark`, and a config file with `output.syntax_theme: ansi_light` gives `ansi_light`. Each case records the name that `rich.syntax.Syntax.get_theme` receives from `print_syntax`, `print_syntax_panel`, `SyntaxPayload`, `MarkdownPayload`, `print_markdown` and `render_chat_response`, the last three with a fenced code block, and with no explicit theme. The case `ansi_light` fails before task 1.2.
  Verification: `$ uv run pytest -n 4 tests/output/test_theme_roles.py`
- [x] 1.2 Add `resolve_syntax_theme(theme: str | None) -> str` to `src/devops_cli/output/console.py`: the theme that the caller names, else `load_settings().output.syntax_theme`, with `load_settings` imported inside the function. Call it at `:311`, and give it as `code_theme` to the two `_RichMarkdown` calls (`:558`, `:607`), which take Rich's own default theme today. Default `theme` to `None` in `print_syntax` (`:619`) and `print_syntax_panel` (`:726`). Make `MarkdownPayload.code_theme` and `SyntaxPayload.theme` (`src/devops_cli/output/models.py:237`, `:258`) `str | None = None`, and resolve them in `render()`, with `resolve_syntax_theme` imported inside the method. Delete `DEFAULT_SYNTAX_THEME` (`src/devops_cli/config/defaults.py:456`), which no module reads then.
  Verification: `$ uv run pytest -n 4 tests/output/`
  Verification: `$ ! git grep -n DEFAULT_SYNTAX_THEME src/ tests/`

## 2. Remove the five settings with no reader (refactor)

- [x] 2.1 Remove from `src/devops_cli/config/settings.py` the fields `data.logs_dir`, `roadmap.brain.deny_bytes_max`, `roadmap.brain.jobdigest_bytes_max`, `service.poll_interval_seconds` and `service.poll_interval_idle_seconds`, the row `logs_dir` of `_DEFAULT_CHILD_DATA_PATHS` (`:1381`) and the validator `_idle_interval_not_shorter`. Remove from `src/devops_cli/config/defaults.py` the constants `DEFAULT_LOGS_DATA_DIR`, `DEFAULT_ROADMAP_BRAIN_DENY_BYTES_MAX`, `DEFAULT_ROADMAP_BRAIN_JOBDIGEST_BYTES_MAX`, `DEFAULT_SERVICE_POLL_INTERVAL_SECONDS` and `DEFAULT_SERVICE_POLL_INTERVAL_IDLE_SECONDS`. Write `DEFAULT_AUDIT_LOG_PATH` (`:46`) as `DEFAULT_DATA_DIR / CONST_LOGS_DIR_NAME / CONST_AUDIT_LOG_NAME`, and change "a tick of the Service (151 s)" in the comment at `:1111` to the schedule of the sweep (5 minutes). Keep `gitea.argocd_username`. Do not add the keys to `CONST_REMOVED_CONFIG_KEYS`: the sections `data`, `roadmap.brain` and `service` read `extra="ignore"`.
  Verification: `$ ! git grep -nw "logs_dir\|deny_bytes_max\|jobdigest_bytes_max\|poll_interval_seconds\|poll_interval_idle_seconds" src/devops_cli/config/settings.py src/devops_cli/config/defaults.py`
- [x] 2.2 Remove the `poll_interval_seconds` argument of `render_devops_configmap_content` and `_service_block` in `src/devops_cli/k8s/configmap.py` (`:66`, `:99`, `:134`, `:164`, `:241`, `:255`), with the words "the timings" of the docstring of `_service_block`, so the rendered ConfigMap holds no `service.poll_interval_seconds` key.
  Verification: `$ ! git grep -n poll_interval_seconds src/devops_cli/k8s/configmap.py`
- [x] 2.3 Delete `tests/config/test_service_poll_intervals.py` with its row in `tests/module_durations.json`, and update each test that names a removed setting or constant. `ServiceConfig(...)` ignores an unknown argument, so a leftover argument does not fail; the search below finds it.
  - `tests/config/test_roadmap_brain_caps.py` (two rows, 21 to 19), `tests/roadmap/test_roadmap_limit_classes.py:1168-1175` (two rows), `tests/roadmap/test_roadmap_intervals.py` (18 to 17) and `tests/commands/test_config_field_validation.py:43` (one row).
  - `tests/server/test_server_service.py`: the two parameters of `_make_settings` (`:97-109`), and the unused helpers `_idle_manager` and `_pending` with their heading (`:1635-1651`) and the import `IdleRepos`.
  - `tests/github/test_service_limits.py:131`, `:153`, `tests/ai/benchmark/test_data_dir_configuration.py`, and `tests/k8s/test_k8s_configmap.py` (delete `test_render_devops_configmap_with_poll`).
  - `tests/roadmap/implement/test_roadmap_implement_deadline_settings.py:107`: take the 300 seconds of the schedule in `k8s/devops/cronworkflow-roadmap-sweep.yaml` in place of the removed constant.
  - `tests/security/test_config_declarations.py`: add a set of the five removed variables, and subtract it in the test that compares the variables with the earlier list.
  Verification: `$ ! git grep -nw "logs_dir\|deny_bytes_max\|jobdigest_bytes_max\|poll_interval_seconds\|poll_interval_idle_seconds" tests/config tests/server tests/github tests/roadmap tests/commands tests/ai/benchmark tests/k8s/test_k8s_configmap.py`
  Verification: `$ uv run pytest -n 4 tests/config tests/k8s/test_k8s_configmap.py tests/security/test_config_declarations.py tests/ai/benchmark/test_data_dir_configuration.py tests/server/test_server_service.py tests/github/test_service_limits.py tests/commands/test_config_field_validation.py tests/roadmap/test_roadmap_limit_classes.py tests/roadmap/test_roadmap_intervals.py tests/roadmap/implement/test_roadmap_implement_deadline_settings.py`
- [x] 2.4 Add `tests/config/test_every_setting_has_a_reader.py`: it collects each word (`\w+`) of the `.py` files of `src/devops_cli` other than `config/settings.py`, and takes from `_field_keys(Settings)` (`src/devops_cli/config/settings.py:4486`) each dotted key whose field name is not one of those words. It asserts that each such key is on its allowlist, and that each key of the allowlist is a declared key of `Settings`. The allowlist is a dict from dotted key to reason: `gitea.argocd_username` (the `[secret.entry.setting]` rows of `cluster-secrets.toml`), and `roadmap.stage.branch_runs`, `roadmap.implement.branch_runs` and `roadmap.refine.branch_runs` (`#11390`). Its docstring states the two limits: a setting whose field name another module uses for another purpose passes it, and it does not check the keys of a list entry, such as those of `roadmap.model_trials`.
  Verification: `$ uv run pytest -n 0 tests/config/test_every_setting_has_a_reader.py`

## 3. Remove the two CLI options with no effect (refactor)

- [x] 3.1 Remove the `--update-all` / `-u` option of `analyze_pr` (`src/devops_cli/commands/analyze.py:482-489`); keep `HELP.analyze.force`, which `:264` and `:377` read. The command is `devops ai analyze pr`.
  Verification: `$ uv run devops ai analyze pr --help | grep -- --enhanced`
  Verification: `$ ! uv run devops ai analyze pr --help | grep -- --update-all`
- [x] 3.2 Remove the `--scratch-max-age` option of `worktrees_add` (`src/devops_cli/commands/repos.py:1026-1029`); keep `HELP.repos.worktrees_scratch_max_age`, which `:1118` reads.
  Verification: `$ uv run devops repos worktrees add --help | grep -- --reclaim`
  Verification: `$ ! uv run devops repos worktrees add --help | grep -- --scratch-max-age`

## 4. Remove the eight functions with no caller (refactor)

- [x] 4.1 Delete `publish_public_insights` (`src/devops_cli/roadmap/brain_weekly.py:104`) with `project_public_insight`, `_insight_score`, `_insight_member_count` and `_insight_issue_link`. Keep `public_insights_key`, which `src/devops_cli/server/roadmap_reader.py:394` reads. In `tests/server/test_roadmap_api_insights.py`, write the insights into the hash `public_insights_key(REPO)` directly, keep the tests of the route and of the reader, and delete the tests and the parts that project entries.
  Verification: `$ ! git grep -n "publish_public_insights\|project_public_insight" src/ tests/`
  Verification: `$ uv run pytest -n 0 tests/server/test_roadmap_api_insights.py tests/roadmap/test_brain_weekly.py`
- [x] 4.2 Delete the module `src/devops_cli/roadmap/alert_triage.py`, whose only entry point `refresh_alert_triage` no product code calls, `tests/roadmap/test_alert_triage.py`, and `CONST_ROADMAP_ALERT_LABELS_COMMENT_MARKER` (`src/devops_cli/config/constants.py`). The tests of the incident job stay as they are.
  Verification: `$ ! git grep -n "alert_triage\|ALERT_LABELS_COMMENT_MARKER" src/ tests/`
- [x] 4.3 Delete `CommentReader` (`src/devops_cli/roadmap/item_comments.py:408`) with `_lines`, `_DATA_NOTE`, `CONST_ROADMAP_COMMENT_LINE_CHARS` and its row in `tests/roadmap/test_roadmap_limit_classes.py`, and the four `test_read_comment_*` tests of `tests/roadmap/test_roadmap_item_comments.py`. No module defines the tool `read_comment`: drop it from the docstring (`:14`) and `_REQUEST_NOTE` (`:61`) of the module, from the comments at `src/devops_cli/config/constants.py:4177`, `:4303`, `:4307` and `src/devops_cli/roadmap/request_plan.py:1008`, and from the texts of the two test modules. The tests that assert that no job offers the tool stay.
  Verification: `$ ! git grep -n "CommentReader\|CONST_ROADMAP_COMMENT_LINE_CHARS" src/ tests/`
  Verification: `$ ! git grep -nw read_comment src/`
- [x] 4.4 Delete `evaluate_trial` (`src/devops_cli/roadmap/model_trials.py:228`) with `TrialDecision`, `TrialOutcome`, `AttemptSample`, the five helpers and five constants that only it reads, and the docstring lines on the evaluation. Delete the settings that only it reads: `min_attempts`, `max_days` and `reason` of `ModelTrialConfig` (`src/devops_cli/config/settings.py:3005`) with `TrialReason`, and name the four keys that stay in the description of `roadmap.model_trials`. In `tests/roadmap/test_model_trials.py`, delete the five `test_decision_rule_*` tests and `_samples`, and drop the three keys from each trial. Keep `active_trial`, `active_shadow_trial`, `is_candidate_item` and `resolve_task_model_choice`.
  Verification: `$ ! git grep -nw "evaluate_trial\|TrialReason\|TrialDecision\|TrialOutcome\|AttemptSample" src/ tests/`
- [x] 4.5 Delete `lift_deny` (`src/devops_cli/roadmap/brain_store.py:813`) with its `__all__` entry. In `tests/roadmap/test_brain_store.py`, keep the part of the test at `:493` that shows that the curator op `restore` passes a deny, drop its `lift_deny` part, and drop the name from the `watched` set of the scan test (`:930`).
  Verification: `$ ! git grep -n "lift_deny" src/ tests/`
- [x] 4.6 Delete `check_argocd_gate` and each other function of `src/devops_cli/k8s/argocd_gate.py` except `discover_argocd_applications`, which five modules import, and its helper `_load_applications_from_file`; correct the module docstring. Delete what only the gate reads: `ArgoCDGateError` (`src/devops_cli/exceptions/k8s.py`), `holds_template_domain_value` (`src/devops_cli/k8s/template.py:70`), `CONST_K8S_PLACEHOLDER_HOST_APPLICATIONS` (`src/devops_cli/config/constants.py:1289`), and `tests/k8s/test_k8s_argocd_gate.py` with its row in `tests/module_durations.json`.
  Verification: `$ ! git grep -n "check_argocd_gate\|ArgoCDGateError\|holds_template_domain_value\|CONST_K8S_PLACEHOLDER_HOST_APPLICATIONS" src/ tests/`
- [x] 4.7 Delete `import_cycle_violations` and `interface_layer_violations` (`src/devops_cli/core/import_graph.py:209`, `:269`) with the code that only they reach: `verify_acyclic_imports`, `_orient_cycle`, `_is_commands_import_allowed`, `_is_commands_target`, `_statement_commands_targets`, `_all_imports`, the constants `_COMMANDS_PACKAGE`, `_COMMANDS_PREFIX` and `_MAIN_MODULE`, the field `ImportGraph.locations`, and the words on cycles and layers in the module docstring. Keep `build_import_graph`, `module_name` and `is_type_checking_guard`.
  Verification: `$ ! git grep -n "import_cycle_violations\|interface_layer_violations\|verify_acyclic_imports" src/ tests/`
- [x] 4.8 Delete the message `MESSAGES.serve.poll_failed` with its comment (`src/devops_cli/lang/en/messages.py:2837`), which no module reads.
  Verification: `$ ! git grep -n "poll_failed" src/ tests/`
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_store.py tests/roadmap/test_roadmap_item_comments.py tests/roadmap/test_roadmap_limit_classes.py tests/roadmap/test_model_trials.py tests/roadmap/test_roadmap_incident.py tests/k8s tests/ai/test_project_digest.py tests/lang`

## 5. Fix the documents and the spec purposes (documents)

- [x] 5.1 Drop from `docs/roadmap/stage.md:103` the sentence on the tool `read_comment`, and from the row "Cluster overrides" of `k8s/README.md:666` the key `service.poll_interval_seconds`.
  Verification: `$ ! git grep -n "read_comment\|service.poll_interval_seconds" docs/roadmap/stage.md k8s/README.md`
- [x] 5.2 Edit the Purpose of three specs, which a delta cannot change: `gitops-host-overrides` drops the Argo CD gate and keeps `devops k8s deploy-stack`, `project-brain-insights-api` drops the projection and keeps the route and the dashboard row, and `roadmap-model-trials` drops the statistical evaluation.
  Verification: `$ uv run pre-commit run openspec-validate --all-files`
- [x] 5.3 Run `uv run devops docs generate` and commit what it changes: `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/ERRORS.md`, `docs/commands/ai.md` and `docs/commands/repos.md`.
  Verification: `$ uv run devops docs check`
  Verification: `$ ! git grep -nw "logs_dir\|deny_bytes_max\|jobdigest_bytes_max\|poll_interval_seconds\|poll_interval_idle_seconds" docs/CONFIGURATION.md docs/ENV_VARS.md`

## 6. Integration check (checks)

- [x] 6.1 Run the repository gates over the finished branch and fix what they report.
  Verification: `$ make lint`
  Verification: `$ make test-openspec`
  Verification: `$ uv run pytest -n 4 tests/config tests/output tests/docs tests/core tests/commands`

## Workflow follow-up

- An item filed with `devops roadmap intake` covers the requirement that this change leaves: the second requirement of `openspec/specs/roadmap-service-loops/spec.md` on a poll loop that no module of `src/devops_cli/server/` runs.
- An item filed with `devops roadmap intake` covers the read route `GET /api/v1/roadmap/repos/{owner}/{name}/insights`, which serves the key `roadmap:v1:brain-insight-public:<owner>/<name>` that no module writes.
- An item filed with `devops roadmap intake` covers `RequestForm` (`src/devops_cli/roadmap/item_comments.py:263`), which only tests read, and the text of `docs/roadmap/stage.md:103` on the request that it wrote.
- Pending an agent: after the merge, check the three acceptance criteria of #11324, which asks for task 4.2 alone, and close it as completed with a comment that names the pull request. The delivery does not carry `Closes #11324`: `devops pr ready` asks for an archived change of each issue that a pull request closes.
- Pending an agent: after the merge, run `kubectl -n devops get configmap devops-cli-config-overrides devops-cli-config -o yaml`. Remove each of the keys `data.logs_dir`, `roadmap.brain.deny_bytes_max`, `roadmap.brain.jobdigest_bytes_max`, `service.poll_interval_seconds` and `service.poll_interval_idle_seconds` from the homelab manifest that sets it, together with the text of the homelab README and of the homelab spec `devops-cli-overrides`, which requires `service.poll_interval_seconds`. Keep `gitea.argocd_username`. The review agent posts in one comment the command output that shows none of the five keys, and no `roadmap.model_trials` entry with `min_attempts`, `max_days` or `reason`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
