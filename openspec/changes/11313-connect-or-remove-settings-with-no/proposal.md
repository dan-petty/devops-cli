# Proposal

## Why

Issue #11313: `src/devops_cli` holds settings, two CLI options and eight functions that are declared, documented and tested, but that no product code reads or calls. A person who sets one of those settings gets no effect and no message, and four OpenSpec requirements describe an Argo CD gate that no command, hook or workflow runs. Two of the dead settings are `service.poll_interval_seconds` and `service.poll_interval_idle_seconds`: the merge `251379f65` (`feat(roadmap): run the reconcile sweep on a cluster schedule`) moved the sweep to a cluster schedule, so the Service runs no poll loop that a poll interval could reach.

## What Changes

- Remove the five settings with no reader: `data.logs_dir`, `roadmap.brain.deny_bytes_max`, `roadmap.brain.jobdigest_bytes_max`, `service.poll_interval_seconds` and `service.poll_interval_idle_seconds`, with their default constants and the `_idle_interval_not_shorter` validator. **BREAKING**: a config file or a settings ConfigMap that still sets one of these keys loads and drops the key, and `devops config set <key>` refuses it as an unknown key. No such key stops the Service, because the sections `data`, `roadmap.brain` and `service` read `extra="ignore"`. Each live settings ConfigMap still clears the key, as the issue asks, so no live override claims an effect it does not have.
- Keep `gitea.argocd_username`. It has a reader that a search of the Python source does not show: `devops k8s push-secrets` reads the setting that a `[secret.entry.setting]` row of `cluster-secrets.toml` names. The allowlist of the new guard gives this reason.
- Stop `src/devops_cli/k8s/configmap.py` writing `service.poll_interval_seconds` into the ConfigMap.
- Connect `output.syntax_theme`: `src/devops_cli/output/console.py` and `src/devops_cli/output/models.py` take the theme of rendered syntax from the loaded settings instead of the constant `DEFAULT_SYNTAX_THEME`.
- Keep `roadmap.stage.branch_runs`, `roadmap.implement.branch_runs` and `roadmap.refine.branch_runs`. #11390 builds the reader for `refine`, makes the settings of `stage` and `implement` accept only 1, and deletes the code of `src/devops_cli/roadmap/branch_runs.py` that still has no caller. The trial #8396 adds no code and waits for #11390. The new guard names them in its allowlist.
- Remove the two options with no effect: `--update-all` of `devops ai analyze pr` and `--scratch-max-age` of `devops repos worktrees add`. **BREAKING**: a caller that passes either option now gets a usage error.
- Remove the eight functions that no product code calls, with each helper, exception, message constant and test that only they used: `publish_public_insights`, `refresh_alert_triage` (the module `roadmap/alert_triage.py`), `CommentReader`, `evaluate_trial`, `lift_deny`, `check_argocd_gate`, `import_cycle_violations` and `interface_layer_violations`.
- Remove the keys `min_attempts`, `max_days` and `reason` of an entry of `roadmap.model_trials`, which only `evaluate_trial` reads. **BREAKING**: an entry that still holds one of them stops the settings from loading. The default list is empty, and no manifest of this repository or of homelab sets an entry.
- Add `tests/config/test_every_setting_has_a_reader.py`: it walks the declared settings fields and fails when the name of a field appears nowhere in `src/devops_cli` outside `config/settings.py`, except the keys of a written allowlist: the three `branch_runs` keys (#11390) and `gitea.argocd_username` (its reader).
- Change the OpenSpec requirements and the module text that name removed code, and regenerate `docs/commands/*.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md` and `docs/ERRORS.md` with `uv run devops docs generate`.

The change carries a spec delta, because a consumer observes each removal and the connection: `devops config set data.logs_dir` becomes an unknown key, `devops config env` and `devops config show` list no removed setting, `devops ai analyze pr --update-all` and `devops repos worktrees add --scratch-max-age` become usage errors, and the rendered syntax follows `output.syntax_theme`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `config-commands`: one ADDED requirement, "A setting has a reader", for the new guard over the declared settings.
- `roadmap-service-limits`: REMOVED "A repository with no open work polls at the idle interval", which names the two removed poll settings.
- `roadmap-service-loops`: REMOVED "A poll that raises an error does not end the poll loop", which names `service.poll_interval_seconds`.
- `rag-ingest`: REMOVED "Schedule follows the poll interval" and ADDED "The rag-ingest CronWorkflow holds the three-minute schedule", so the requirement names the checked-in schedule and not a removed setting.
- `devops-configmap-layering`: MODIFIED "Layered DEVOPS_CLI_CONFIG_OVERRIDE settings source", whose scenario uses a removed setting as its example key.
- `project-brain/durable-entries`: MODIFIED "Only the accept task writes durable entries, through one writer function" and "A deny of wrong or purged refuses each rev, a deny of capacity refuses its rev, and a tombstone refuses nothing", which name `lift_deny`.
- `project-brain-insights-api`: REMOVED "Public-only insights projection", which names `publish_public_insights`, and MODIFIED "Insights API route", whose scenario names a projected entry.
- `k8s-image-pins`: REMOVED "The Argo CD gate reads the sources of another repository" and "The Argo CD gate reads a plain equals of a path build as a string", which name `check_argocd_gate`.
- `gitops-host-overrides`: REMOVED "The Argo CD gate permits the placeholder only in host fields".
- `httproute-service-discovery`: REMOVED "HTTPRoute hostnames are patched host fields".
- `roadmap-model-trials`: MODIFIED "Model trial settings", which names the three removed keys, and REMOVED the five requirements of the decision rule: "Revert on a worse candidate", "Revert on a window with no success", "Move only when the grade holds", "Local move reaches grade 80" and "Compare only after the minimum sample".

The Purpose of `gitops-host-overrides`, `project-brain-insights-api` and `roadmap-model-trials` changes too, by hand, because a delta cannot change it.

## Impact

`src/devops_cli/config/settings.py`, `config/defaults.py`, `config/constants.py`, `k8s/configmap.py`, `k8s/template.py`, `output/console.py`, `output/models.py`, `commands/analyze.py`, `commands/repos.py`, `roadmap/brain_weekly.py`, `roadmap/alert_triage.py` (deleted), `roadmap/item_comments.py`, `roadmap/model_trials.py`, `roadmap/brain_store.py`, `k8s/argocd_gate.py`, `exceptions/k8s.py`, `core/import_graph.py`, `lang/en/`; the tests of each; `docs/roadmap/stage.md` and `k8s/README.md`; the generated documents; eleven capability specs. After the merge, an agent clears the removed keys from each live settings ConfigMap.

#11324 (open) asks for one row of this issue, the deletion of `roadmap/alert_triage.py`. The row stays here, because #11313 names it. After the merge an agent closes #11324 as completed.

The change fits one pull request.

## Feasibility

**Premise verdict:** holds

One row of the issue does not hold: `gitea.argocd_username` has a reader, so it stays.

Each row of the issue was confirmed on the tree at `365a1bc3e` with the issue's own repro, `git grep -nw '<name>' -- src`:

- The settings of the table that this change removes appear only in `src/devops_cli/config/settings.py` (plus `src/devops_cli/k8s/configmap.py:241`, which writes `service.poll_interval_seconds` into the ConfigMap, and `src/devops_cli/argo/gitops.py:445`, a constructor parameter of the same name that reads no setting).
- `gitea.argocd_username` also appears only there, but the row is wrong. `_setting` (`src/devops_cli/k8s/secret_push.py:386`) reads the setting whose name a `[secret.entry.setting]` row of `cluster-secrets.toml` gives, and the row `username` of the Argo CD repository credential names this one (`tests/fixtures/cluster-secrets.toml:268`; the file of homelab holds the same row). With the field removed, `devops k8s push-secrets` fails with an `AttributeError`.
- `devops ai analyze pr` declares `update_all` at `src/devops_cli/commands/analyze.py:482` and its body never reads it; `devops repos worktrees add` declares `scratch_max_age` at `src/devops_cli/commands/repos.py:1026` and its body never reads it, while `worktrees prune` at line 1118 does.
- The eight functions appear in `src/devops_cli/` only at their definition and in `__all__`. Tests call the first six of the issue's table, and nothing calls `import_cycle_violations` and `interface_layer_violations`.

The census of the settings, run against this tree, gives 633 declared keys and 6 keys whose field name appears nowhere in `src/devops_cli` outside `config/settings.py`:

```
$ uv run python -c '
import re, pathlib
from devops_cli.config.settings import Settings, _field_keys
files = [p for p in pathlib.Path("src/devops_cli").rglob("*.py") if p != pathlib.Path("src/devops_cli/config/settings.py")]
text = "\n".join(p.read_text(encoding="utf-8") for p in files)
keys = list(_field_keys(Settings))
print(len(keys), [k for k in keys if not re.search(r"\b%s\b" % k.rsplit(".", 1)[-1], text)])
'
633 ['gitea.argocd_username', 'data.logs_dir', 'service.poll_interval_idle_seconds', 'roadmap.brain.deny_bytes_max', 'roadmap.brain.jobdigest_bytes_max', 'output.syntax_theme']
```

The census resolves a name, so it misses the two rows whose field name another module also uses: `roadmap.<job>.branch_runs` (the name of the setting is the name of `src/devops_cli/roadmap/branch_runs.py`) and `service.poll_interval_seconds` (the parameter of `src/devops_cli/argo/gitops.py:445`). The issue found both by reading. The census also cannot see a reader that a data file names, such as the one of `gitea.argocd_username`. This change decides the two rows: `branch_runs` stays for #11390, which builds the `refine` reader and deletes the code of `branch_runs.py` that still has no caller (the trial #8396 waits for #11390), and `service.poll_interval_seconds` is removed.

`output.syntax_theme` denies the console-output requirement "Syntax theme setting" today: `src/devops_cli/output/console.py:619` and `:726` default the theme to `DEFAULT_SYNTAX_THEME`, and `:311` reads `theme or DEFAULT_SYNTAX_THEME`, while no module of `src/devops_cli/output/` reads a setting. Connecting the setting makes the code meet the requirement that already exists, so that capability carries no delta.

One side detail of the issue does not hold, and it changes no row: the issue says an unknown key of a removed setting can stop the Service. The five removed settings sit in the sections `data`, `roadmap.brain` and `service`, and each of them reads `extra="ignore"` (`src/devops_cli/config/settings.py:1881` for `service`), so a key that no longer exists is dropped:

```
$ uv run python -c '
from devops_cli.config.settings import Settings
Settings(data={"zz": 1}, service={"zz": 1}, roadmap={"brain": {"zz": 1}})
print("ignored")
'
ignored
```

The sections that refuse an unknown key are `ai` and its subsections, `service.github_app`, `infra.repos` and `roadmap.model_trials` (`extra="forbid"`). No row of this issue is in one of them, but three keys of an entry of `roadmap.model_trials` go with `evaluate_trial`, and no manifest sets such an entry. So the live ConfigMap edit of the issue's acceptance criteria is cleanup, not a stop-loss, and it stays a post-merge step.

Out of scope, as the issue states: the metrics and alerts with no writer, which #11126 (open) carries.

## Existing Tool Considered

The issue asks for a check that fails when a setting has no reader, and names `vulture` first. `vulture` was measured on this tree (`uvx vulture src`, vulture 2.16) and is not adopted as the gate:

- It reports 2394 findings over `src`: 1517 `unused variable`, 516 `unused function`, 240 `unused method`, 70 `unused class`, 34 `unused attribute`. A gate on that list needs an allowlist of about 2394 entries before it passes, and `--ignore-decorators` over the 22 framework decorator patterns of this tree still leaves 344 `unused function` and 110 `unused method` rows.
- It resolves names, not fields of a settings model. It reports 5 of the 8 setting rows of the issue (`gitea.argocd_username`, `roadmap.brain.deny_bytes_max`, `roadmap.brain.jobdigest_bytes_max`, `data.logs_dir`, `output.syntax_theme`) and misses `service.poll_interval_seconds`, `service.poll_interval_idle_seconds` (read by the settings validator, so vulture counts the name used) and the three `branch_runs` fields.

No other open Python tool reads a settings model for fields that no module reads; `ruff` has no rule for a class attribute of a settings model. The gate is therefore a test that reuses the walk of `_field_keys` in `src/devops_cli/config/settings.py:4486`: about 40 lines in one test file, one hour to write, some 2000 tokens, and near zero to keep, because it reads the declared fields and needs no list of settings. Its limit is the one the census has: it finds a setting whose field name no module uses, and it misses a setting whose field name another module uses for another purpose. The allowlist holds the three `branch_runs` keys and `gitea.argocd_username`, so the known exceptions stay visible.

Internal code the change deletes, per row of the issue: the five settings fields with their five default constants, `_idle_interval_not_shorter`, `DEFAULT_SYNTAX_THEME`, the `poll_interval_seconds` argument of `render_devops_configmap_content` and `_service_block` in `src/devops_cli/k8s/configmap.py`, the two CLI options, `publish_public_insights` with `project_public_insight` and its helpers, the module `src/devops_cli/roadmap/alert_triage.py`, `CommentReader`, `evaluate_trial` with its model types, helpers and constants and the three trial keys, `lift_deny`, `check_argocd_gate` with `ArgoCDGateError` and the helpers that only it calls, and `import_cycle_violations` and `interface_layer_violations` with the helpers that only they call.
