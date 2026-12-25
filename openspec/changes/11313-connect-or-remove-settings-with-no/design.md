# Design

## Context

See proposal.md — Why. The rows of #11313 are set by the issue, and each row gets one decision: connect it or remove it. Removal is the default where no open item needs the row.

The measurement of the plan, on the tree at `365a1bc3e`:

- The settings census (proposal.md — Feasibility) reads 633 declared keys and finds 6 whose field name no module uses. `vulture` 2.16 gives 2394 findings over `src` and reports 5 of the issue's 8 setting rows.
- `uv run devops ai analyze pr --help` lists `--update-all`, and the body of `analyze_pr` (`src/devops_cli/commands/analyze.py:482-490`) reads no `update_all`, while `analyze_path` (`:264`) and the third command (`:377`) do.
- `worktrees_add` (`src/devops_cli/commands/repos.py:1026-1029`) reads no `scratch_max_age`, while `worktrees prune` (`:1118`, `:1153`) does.
- Each of the eight functions has no caller in `src/`: `git grep -nw <name> -- src` prints its definition and, for three of them (`CommentReader`, `evaluate_trial`, `lift_deny`), its `__all__` entry.
- Of the sections that hold the five removed settings, none refuses an unknown key: `data`, `roadmap.brain` and `service` read `extra="ignore"` (proposal.md — Feasibility holds the probe).
- The plan was built in full in a scratch copy of the tree, and each verification command of tasks.md was run there. The build removed 2,500 lines of `src` and `tests`.

## Goals / Non-Goals

Goals: each row of the issue holds one decision and the tree matches it; the settings model holds no setting that no code reads except the `branch_runs` keys that #11390 will resolve; a test fails when a new setting arrives with no reader; the specs and module text that name removed code change in the same pull request.

Non-Goals: the metrics and alerts with no writer (#11126, open); the other requirement of `roadmap-service-loops` that describes a poll loop; any change to the read route `GET /api/v1/roadmap/repos/{owner}/{name}/insights`; a vulture hook or any CI row (see Decisions).

## Decisions

### Remove the five settings and stop writing the poll interval

`data.logs_dir`, `roadmap.brain.deny_bytes_max`, `roadmap.brain.jobdigest_bytes_max`, `service.poll_interval_seconds` and `service.poll_interval_idle_seconds` leave `Settings`, with the validator `_idle_interval_not_shorter` and the five `DEFAULT_*` constants their defaults take. `DEFAULT_AUDIT_LOG_PATH` (`src/devops_cli/config/defaults.py:46`) is built from `DEFAULT_LOGS_DATA_DIR`, so it takes the path parts directly and keeps its value. `render_active_devops_configmap` (`src/devops_cli/k8s/configmap.py:241`) and `render_devops_configmap_content` (`:130`, `:134`, `:164`, `:241`, `:255`) and `_service_block` (`:63`, `:66`, `:99`) drop the `poll_interval_seconds` argument, so the ConfigMap holds no `service.poll_interval_seconds` key.

`service.poll_interval_seconds` is the writing side of a setting whose reading side went with the merge `251379f65`: no module of `src/devops_cli/server/` runs a poll loop (`grep -n "def " src/devops_cli/server/service.py` prints `_probe_loop` and `_hold_rows`, and `_last_poll` at `:473` is never read), and the message `MESSAGES.serve.poll_failed` (`src/devops_cli/lang/en/messages.py:2838`) has no caller.

The other three settings have no reader and no open item asks for one: `data.logs_dir`, and the two brain caps that `#9691` added with no reader.

The five keys are not added to `CONST_REMOVED_CONFIG_KEYS` (`src/devops_cli/config/constants.py:65`): that table is read only for the keys of a section that refuses an unknown key (`src/devops_cli/config/unknown_keys.py`), and these three sections read `extra="ignore"`.

### Keep `gitea.argocd_username`

The issue lists the setting as one with no reader. A build that removed it broke `devops k8s push-secrets`: `_setting` (`src/devops_cli/k8s/secret_push.py:386`) reads with `dotted_get` the setting that a `[secret.entry.setting]` row names, and such a row names `gitea.argocd_username` (`tests/fixtures/cluster-secrets.toml:268`). So the setting stays, and the allowlist of the guard names this reader. The guard does not read the data files, because the `cluster-secrets.toml` in use is in another repository.

### Keep `branch_runs` and name it in the allowlist

`roadmap.stage.branch_runs`, `roadmap.implement.branch_runs` and `roadmap.refine.branch_runs` stay (`src/devops_cli/config/settings.py:1656`, `:1728`, `:2678`). #11390 builds the reader for the job `refine`, makes the settings of `stage` and `implement` accept only 1, and deletes the code of `src/devops_cli/roadmap/branch_runs.py` that still has no caller. The trial #8396 adds no code and waits for #11390. The allowlist of the new guard holds the three keys with the reason `#11390`.

### Connect `output.syntax_theme` in the console

`src/devops_cli/output/console.py` gets one resolver, `resolve_syntax_theme(theme: str | None) -> str`: the theme that the caller names, else `load_settings().output.syntax_theme`. The three places that default the theme today — `:311` (`theme or DEFAULT_SYNTAX_THEME`), `:619` (`print_syntax`) and `:726` (`print_syntax_panel`) — default to `None` and call it, and `MarkdownPayload.code_theme` and `SyntaxPayload.theme` (`src/devops_cli/output/models.py:237`, `:258`) become `str | None = None` and resolve in `render()`. Two more places render code with no theme at all, so they take Rich's own default `monokai`: the Markdown of `print_markdown` (`src/devops_cli/output/console.py:558`) and of `render_chat_response` (`:607`). They call the resolver too. The settings field holds its default as a literal (`src/devops_cli/config/settings.py:3577`), so `DEFAULT_SYNTAX_THEME` has no reader then and goes.

The capability `console-output` already holds the requirement "Syntax theme setting" (`openspec/specs/console-output/spec.md:64`: `ansi_dark` by default, `ansi_light` when `output.syntax_theme` selects it), and the code denies it today. The change adds no delta for that capability.

`output.syntax_theme` keeps its declaration: no `Variable()` marker and no `Field(description=...)` (`src/devops_cli/config/settings.py:3577`), so it stays a config-file setting and `tests/security/test_config_declarations.py:574` keeps its variable set as it is.

### Remove the two options and the eight functions

`--update-all` of `analyze_pr` and `--scratch-max-age` of `worktrees_add` go, with their `HELP` entries only where nothing else reads them. `HELP.analyze.force` stays (`src/devops_cli/commands/analyze.py:264`, `:377`) and `HELP.repos.worktrees_scratch_max_age` stays (`src/devops_cli/commands/repos.py:1118`).

Each removed function takes with it the code that only it uses and the tests that only it reaches. The implementer deletes a name only when `git grep -nw <name> -- src tests` shows no other reader than the removed code:

- `publish_public_insights` (`src/devops_cli/roadmap/brain_weekly.py:104`): `project_public_insight` and its helpers `_insight_score`, `_insight_member_count`, `_insight_issue_link`. `public_insights_key` stays, because `src/devops_cli/server/roadmap_reader.py:394` reads it.
- `refresh_alert_triage` (`src/devops_cli/roadmap/alert_triage.py:108`): every other name of the module is used only there, so the module, `tests/roadmap/test_alert_triage.py` and `CONST_ROADMAP_ALERT_LABELS_COMMENT_MARKER` (`src/devops_cli/config/constants.py`) go. #11324 asks for this deletion alone, with the evidence that a call of the module gives wrong comments.
- `CommentReader` (`src/devops_cli/roadmap/item_comments.py:408`): the class, its `__all__` entry, `_lines`, `_DATA_NOTE` and `CONST_ROADMAP_COMMENT_LINE_CHARS`. Six other texts of `src` name the tool `read_comment`, and no module defines that tool, so the texts drop it. One of them is `_REQUEST_NOTE` (`:61`), which only `RequestForm` gives. No job uses `RequestForm`, so no prompt changes. `docs/roadmap/stage.md:103` describes the tool, so that sentence goes too.
- `evaluate_trial` (`src/devops_cli/roadmap/model_trials.py:228`): the function, its model types, helpers and constants, and the keys `min_attempts`, `max_days` and `reason` of a trial, which only it reads (see the next decision).
- `lift_deny` (`src/devops_cli/roadmap/brain_store.py:813`): the function and its `__all__` entry. No module clears a deny today (`src/devops_cli/roadmap/brain_store.py:449`, the `restore` op, only passes the deny check), so no behavior changes. The one test that calls it is also the one proof that `restore` passes a deny, so that half of the test stays.
- `check_argocd_gate` (`src/devops_cli/k8s/argocd_gate.py:325`): the function, `_check_tree`, `_check_application`, `_check_path_source`, `_check_rendered_doc_placeholders`, `_check_helm_source`, `_host_fields`, `_data_fields`, `_env_fields`, `find_template_domain_occurrences`, `_json_pointer_escape`, `discover_path_applications`, and outside the module `ArgoCDGateError` (`src/devops_cli/exceptions/k8s.py`), `holds_template_domain_value` (`src/devops_cli/k8s/template.py:70`) and `CONST_K8S_PLACEHOLDER_HOST_APPLICATIONS`, which only the gate reads. `discover_argocd_applications` stays: five modules import it (`src/devops_cli/k8s/image_pins.py:74`, `k8s/catalog.py:27`, `k8s/environment.py:132`, `commands/k8s/stack_lifecycle.py:55`, `github/onboard/service_rows.py:537`).
- `import_cycle_violations` and `interface_layer_violations` (`src/devops_cli/core/import_graph.py:209`, `:269`): the two functions with `_is_commands_import_allowed`, `_is_commands_target`, `_statement_commands_targets` and `_all_imports`, and with `verify_acyclic_imports` and `_orient_cycle`, whose one caller is `import_cycle_violations`. Only these functions read the field `ImportGraph.locations`, so it goes. `build_import_graph` stays for `src/devops_cli/ai/project_digest.py`, and `module_name` for `src/devops_cli/docs/generator.py`.

### Remove the decision rule of the model trials with its settings

`evaluate_trial` is the one reader of `min_attempts`, `max_days` and `reason` of `ModelTrialConfig` (`src/devops_cli/config/settings.py:3005`). The function goes, because no open item asks for the rule and the issue removes a row in that case. The three keys go with it. If they stayed, this change would make three settings with no reader, and the new guard could not find them: `_field_keys` stops at a list, so it gives `roadmap.model_trials` and no key of an entry.

Five requirements of `roadmap-model-trials` describe the rule and go. The routing, the shadow record and the result line of a trial stay. The result line names the model, and `devops roadmap eval grades --by-model` gives the grade of each model from these lines. `ModelTrialConfig` refuses an unknown key, so an entry that holds a removed key stops the settings from loading. The default list is empty, and no manifest of this repository or of homelab sets an entry. `statsmodels` and `scipy` stay dependencies: other modules import them.

### A test, not a vulture hook, fails for a setting with no reader

The issue asks for a check that fails when a setting has no reader, and names `vulture` first. The proposal — Existing Tool Considered holds the measurement that rejects it as the gate: 2394 findings on `src`, 344 unused functions left after the 22 framework decorator patterns of this tree, and 5 of the issue's 8 setting rows found. The entry of #1871 in `CHANGELOG.md` (0.2.39) records an earlier trial with the same result.

`tests/config/test_every_setting_has_a_reader.py` holds the guard. For each dotted key of `_field_keys(Settings)` (`src/devops_cli/config/settings.py:4486`), it searches every `.py` file of `src/devops_cli` other than `config/settings.py` for the field name as a whole word, and it fails when the set of keys with no match is not a subset of the allowlist. A second assertion requires each allowlist key to be a declared key of `Settings`, so an entry cannot outlive its setting. The allowlist is a dict from dotted key to reason. It holds the three `branch_runs` keys with `#11390`, and `gitea.argocd_username` with the data file that reads it.

The guard's docstring states its limit, which is the census's limit: it resolves a name, so a setting whose field name another module uses for another purpose passes it. It also does not check the keys of a list entry. The two rows the census misses today are in that limit: `branch_runs` and `service.poll_interval_seconds`.

### The live ConfigMaps

The issue asks to clear each removed key from each live settings ConfigMap before the release that removes the setting. The task is a post-merge agent step (`SECURITY.md` — Agent steps: an agent does each step that a command can do, and `kubectl` reads of the cluster are such a step). A second agent checks the result against the acceptance criteria and posts one comment on the item. The probe in the proposal shows that a leftover key cannot stop the Service, because the three sections read `extra="ignore"`; the edit removes a key that claims an effect it does not have. The homelab manifest sets `service.poll_interval_seconds`, and the homelab spec `devops-cli-overrides` requires it, so that spec changes in the same pull request.

### #11324 closes after the merge

#11324 (open) asks for the deletion of `alert_triage.py`, which is one row of #11313. The row stays in this change, because one pull request then settles each row. The delivery does not carry `Closes #11324`: `devops pr ready` asks for an archived change folder of each issue that a pull request closes (`archives_its_change`, `src/devops_cli/roadmap/grounding.py`), and a second folder would hold a copy of task 4.2. An agent closes #11324 after the merge.

## Rejected alternatives

- **Connect the five settings to product code.** Evidence: no open item asks for any of them, and the issue names no user of `data.logs_dir`, the two brain caps or the two poll intervals; the sweep that a poll interval would schedule runs on a cron schedule since `251379f65`. Connecting them adds product code with no current need.
- **Keep `branch_runs` out of the work, or remove it.** Evidence: `#11390` builds the reader for `refine`, makes the settings of `stage` and `implement` accept only 1, and deletes the code of `branch_runs.py` that still has no caller; `#8396` adds no code and waits for `#11390`. Removing the keys here blocks #11390; connecting them now builds a reader that #11390 owns.
- **Remove `output.syntax_theme`.** Evidence: `openspec/specs/console-output/spec.md:64` requires the syntax highlighter to use `ansi_light` when `output.syntax_theme` selects it, so removal breaks an existing requirement and removes a documented setting. Connecting it costs one resolver in `src/devops_cli/output/console.py`.
- **Connect the two options.** Evidence: `analyze_pr` (`src/devops_cli/commands/analyze.py:482`) has no file whose metadata it regenerates, and `repos worktrees add` (`src/devops_cli/commands/repos.py:1026`) prunes nothing: the prune command at `:1118` reads `--scratch-max-age`. No open item asks for either.
- **Connect `publish_public_insights` to the weekly aggregate run.** Evidence: the route reads the key (`src/devops_cli/server/roadmap_reader.py:394`) and the dashboard panel reads the route, so a caller would give the route data. The item's own decision is remove, and no open item asks for the route's data; the route keeps serving the key and returns an empty list while no writer exists.
- **Keep `evaluate_trial` for an item of its own.** Evidence: a search of the open issues for `evaluate_trial` finds #11313 only, so the item would have no user, and the code and its three settings would stay with no caller.
- **Keep `check_argocd_gate` and add a caller.** Evidence: `git grep -nw check_argocd_gate -- src tests` prints no caller outside its own test, and the gate fetches git sources of other repositories and runs `kubectl kustomize`, so it cannot run as a pre-commit hook; a CI row for it is a new gate that no item asks for.
- **Adopt `vulture` as a pre-commit hook with an allowlist.** Evidence: `uvx vulture src` (vulture 2.16) prints 2394 findings; the allowlist is that long and it still misses 3 of the 8 setting rows.
- **Add `Variable()` and a description to `output.syntax_theme`.** Evidence: `tests/security/test_config_declarations.py:574` holds the exact set of declared variables, so a variable is a second edit beyond connecting the setting, and the setting works from a config file as it is declared at `src/devops_cli/config/settings.py:3577`.

## Risks / Trade-offs

- [The guard resolves names, so a setting whose name another module uses passes] → Its docstring states the limit, and the allowlist keeps the known instances visible; any future guard that reads the settings model by field stays open.
- [Deleting `alert_triage.py` and the gate helpers removes more than the row names] → Each deletion is gated by `git grep -nw <name> -- src tests`, and the tasks require the grep to print no other reader.
- [A live ConfigMap keeps a removed key] → The key is ignored by its section, so the Service loads, and the post-merge agent step clears it.
- [An entry of `roadmap.model_trials` holds `min_attempts`, `max_days` or `reason`] → The settings do not load, and the error names the key. No manifest sets an entry today, and the post-merge step reads the live ConfigMaps for one.
- [The generated documents drift from the removed options and settings] → The tasks regenerate them with `uv run devops docs generate` and verify with `uv run devops docs check`.

## Migration Plan

One pull request: the settings, the writer, the console resolver, the two options, the eight functions, the guard, the specs, the module text and the generated documents together. Rollback is a revert of the one commit: no data moves, and a config file that still holds a removed key loads before and after.

## Open Questions

- `openspec/specs/roadmap-service-loops/spec.md` holds a second requirement on the poll loop, "A stop ends the poll loop with no poll and no error record". It names no removed setting, so this change leaves it. An item filed with `devops roadmap intake` covers it. The message `MESSAGES.serve.poll_failed` has no reader, and task 4.8 deletes it.
