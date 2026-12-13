# Design

## Context

See `proposal.md` for the motivation. The loader reads the pin of each cap from `_SETTING_OF` (`src/devops_cli/roadmap/soft_cap_defaults.py:26`) with `getattr(section, field) if field in section.model_fields_set` (`:80`), where `section` is `settings.roadmap.<job>` and `field` is the second half of the tuple. The map holds 3 entries and `soft_cap_signals()` gives `('fix_conflict.soft_cap_rounds', 'implement.repair_rounds', 'refine.max_tries')`. The step calls `soft_cap_value("implement.repair_rounds", _HARD_CAP_ROUNDS)` (`src/devops_cli/roadmap/steps/fix_checks.py:399`), and `_HARD_CAP_ROUNDS = 5` (`:362`). `RoadmapFixChecksConfig` (`src/devops_cli/config/settings.py:2103`) holds `mode`, `evaluate`, `evaluate_sample` and `max_wait_minutes`, and sets `extra="ignore"` (`:2109`). The file entry of the signal is `value=3.0 default=3.0 ceiling=12.0 job='implement'` (`src/devops_cli/roadmap/soft_cap_defaults.json`).

## Goals / Non-Goals

**Goals:**

- One setting for the soft cap of the step fix-checks, named after the step, with the default 3.
- The agent of an implement or fix-checks Job keeps `roadmap.implement.repair_rounds`, and the cluster keeps its value of 6.
- A live Service whose `roadmap.implement.repair_rounds` is 6 extends the round at 3 and again at 4, and writes one `decision` line each time.
- The hard cap of 5 stays in the code, and no setting passes it.

**Non-Goals:**

- No rename of the decision point `implement.repair_rounds`, of its cuts file `soft_cap_repair_rounds_cuts.json` or of its default mode in `roadmap.decisions`.
- No new value in the Service ConfigMap: the file sets no value for the new setting.
- No change to the file ceiling of 12.0, to the weekly fit or to the hard cap.
- No change to the step's rounds under the default of 3: `soft_cap_value` gives 3 before and after, and the existing round tests keep their result.

## Decisions

### 1. The new setting is `roadmap.fix_checks.soft_cap_rounds`, with the default 3

`RoadmapFixChecksConfig` gets `soft_cap_rounds: Annotated[int, Variable()] = Field(default=DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS, description=..., ge=1)`, beside `max_wait_minutes` (`src/devops_cli/config/settings.py:2116`). The name follows `roadmap.fix_conflict.soft_cap_rounds` (`src/devops_cli/config/settings.py:2081`): the job of the section, then the cap. `DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS: int = 3` goes in `src/devops_cli/config/defaults.py`, beside `DEFAULT_ROADMAP_FIX_CHECKS_MAX_WAIT_MINUTES` (`:1223`). The bound is `ge=1`, as the bound of `roadmap.fix_conflict.soft_cap_rounds` is (the row of `docs/CONFIGURATION.md:673` says `Bounds: >= 1`).

The default is 3, which equals the file value of the signal, so a Service that sets no value keeps the soft cap of 3 and the step behaves as it does today. The hard cap of 5 leaves room for an extension at round 3 and again at round 4.

### 2. The signal keeps its name and the map changes one entry

`_SETTING_OF` gives `("fix_checks", "soft_cap_rounds")` for the signal `implement.repair_rounds` (`src/devops_cli/roadmap/soft_cap_defaults.py:29`). The signal name is the name of the decision point: it is a key of `DEFAULT_ROADMAP_DECISIONS` (`src/devops_cli/config/defaults.py:1248`), the name of the cuts file `soft_cap_repair_rounds_cuts.json`, and the name that the `decision` line carries (`src/devops_cli/roadmap/decision_point.py:93`). The step keeps its call `soft_cap_value("implement.repair_rounds", _HARD_CAP_ROUNDS)` with no change, because the signal name is the key of the map and not the setting.

The loader needs no change: it resolves the section `fix_checks` and the field `soft_cap_rounds` through `model_fields_set`, so the new field pins the cap as soon as it exists.

### 3. The hard cap stays in the code

`_HARD_CAP_ROUNDS = 5` (`src/devops_cli/roadmap/steps/fix_checks.py:362`) stays the second argument of `soft_cap_value` (`:399`), and `soft_cap_value` returns the lower of the pin, the file ceiling and that argument (`src/devops_cli/roadmap/soft_cap_defaults.py:81`). A pin of 9 therefore gives 5 with no new guard, and a config value above 5 is a soft cap of 5.

### 4. The file `soft_cap_defaults.json` does not change

The entry of the signal already holds `value` 3.0, `default` 3.0 and `ceiling` 12.0. The default of the setting equals `default`, which the fit test asserts (`tests/roadmap/test_roadmap_outcome_fit.py:488`). The ceiling stays 12.0: the hard cap of 5 clamps first, and the weekly fit that could raise the value to 5 has no caller in the tree (`git grep -n "run_weekly_outcome_fit(" -- src ':!src/devops_cli/roadmap/outcome_fit.py'` prints nothing), so no run moves the value today. A later issue that wires the fit lowers the ceiling of this signal.

### 5. The cluster sets no value, and the comment names the setting

The block `roadmap.fix_checks` of `k8s/devops/configmap.yaml:251` gains a comment that names `roadmap.fix_checks.soft_cap_rounds`, the default of 3 and the hard cap of 5, and sets no key. The Service keeps `roadmap.implement.repair_rounds: 6` (`k8s/devops/configmap.yaml:316`) for the agent. A value of 5 or of 6 in the new setting would make the soft cap equal the hard cap, which is the fault that #9492 reports.

### 6. The description and the documents lose the second meaning

- `src/devops_cli/config/settings.py:1652` drops "It is also the soft cap of the rounds of the step fix-checks". The rest of the description of the agent rounds stays.
- The module docstring of the step (`src/devops_cli/roadmap/steps/fix_checks.py:9`) says that the soft cap is `roadmap.fix_checks.soft_cap_rounds` rounds, 3 by default.
- `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` are generated: `uv run devops docs generate` writes the new row and the shortened description, and the hook `docs-check` (`uv run devops docs check`, `.pre-commit-config.yaml:293`) proves that the files match.
- `docs/roadmap/decision-points.md:83` names `roadmap.fix_checks.soft_cap_rounds` as the count of the band `continue`.

### 7. The tests sit in the modules that mirror the code

The round cases go in `tests/roadmap/steps/test_roadmap_step_fix_checks.py`, which holds the fixture `world` (`:149`) and the case of the round at 3 (`:1242`). A new module under `tests/roadmap/` would carry its own copy of that fixture or import a fixture from another test module. The loader cases go in `tests/roadmap/test_roadmap_soft_cap_points.py`, which holds the pin cases (`:83` and `:90`), and the settings cases go in a new `tests/config/test_fix_checks_soft_cap_rounds.py`, which mirrors `src/devops_cli/config/settings.py`. `tests/roadmap/phases/test_roadmap_phase_agent.py` holds the case of the agent rounds (`:191`).

The new limit has two inventories that fail until it is named: `LIMITS` in `tests/roadmap/test_roadmap_limit_classes.py` classifies each `DEFAULT_*` limit of `src/devops_cli/config/defaults.py` (`test_every_numeric_limit_of_the_roadmap_jobs_has_a_class`, `:1070`), and the exact set of variables in `tests/security/test_config_declarations.py:503` must hold `DEVOPS_CLI_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS`, which goes in `_VARIABLES_OF_LATER_SETTINGS` (`:137`) with the comment `# #9492`.

## Rejected alternatives

- **Keep `roadmap.implement.repair_rounds` as the pin**: the Service sets it to 6 (`k8s/devops/configmap.yaml:316`), and `soft_cap_value("implement.repair_rounds", 5, settings=Settings(roadmap={"implement": {"repair_rounds": 6}}))` prints `5`, which is the hard cap. The branch at round 3 never runs, which is the fault of #9492.
- **Set the new setting to 5 in the ConfigMap**: the soft cap would equal the hard cap, so `current_rounds < soft_cap` holds only for rounds below 5 and the hard cap stops the step at 5 first. No round extends.
- **Set the new setting to 6 in the ConfigMap**: the pin is clamped to 5 by `_HARD_CAP_ROUNDS`, so it gives the same dead cap as the value 5.
- **Default the setting to 5 or to 6**: both give a soft cap equal to the hard cap. The default 3 leaves the extension at rounds 3 and 4.
- **Add `roadmap.fix_checks.repair_rounds` for the step**: the step runs the hook rounds under the agent setting, and a second round count in the same section adds a setting that no code reads.
- **Rename the signal and the point to `fix_checks.soft_cap_rounds`**: the name is a key of `DEFAULT_ROADMAP_DECISIONS` (`src/devops_cli/config/defaults.py:1248`), the name of the cuts file `soft_cap_repair_rounds_cuts.json` and the name that each `decision` line carries (`src/devops_cli/roadmap/decision_point.py:93`). The rename would touch the registry, the cuts data, the telemetry documents and the dashboards, and #9492 asks for one setting.
- **Lower the file ceiling of the signal from 12.0 to 5.0**: the hard cap clamps first, so the ceiling changes no value that `soft_cap_value` returns today, and the weekly fit that could raise the value has no caller (`git grep -n "run_weekly_outcome_fit(" -- src ':!src/devops_cli/roadmap/outcome_fit.py'` prints nothing). It stays a separate decision for the change that wires the fit.
- **A new test module `tests/roadmap/test_fix_checks_soft_cap.py`**: the fixture `world` (`tests/roadmap/steps/test_roadmap_step_fix_checks.py:149`) builds the pull request, the check runs and the log of the round, and a module outside `tests/roadmap/steps/` cannot use it without a copy or an import of another test module. The tasks rule of `openspec/config.yaml` mirrors the package of the code: `src/devops_cli/roadmap/steps/fix_checks.py` to `tests/roadmap/steps/test_roadmap_step_fix_checks.py`.

## Risks / Trade-offs

- A person who reads `roadmap.implement.repair_rounds` as the soft cap of fix-checks sees the old meaning in an older release note or in the archived change of #9116. The description of the setting, the generated pages and `docs/roadmap/decision-points.md` name the new setting, and the archived documents stay as the record of their time.
- The file ceiling of 12.0 stays above the hard cap of 5. A future weekly fit could raise the file value to 5, where the branch stops. No caller runs the fit today (`git grep -n "run_weekly_outcome_fit(" -- src ':!src/devops_cli/roadmap/outcome_fit.py'` prints nothing).
- A Service that sets the new setting to 5 or more loses the extension, and the load accepts the value because `ge=1` holds. The description of the field names the hard cap of 5, and the comment of the ConfigMap names it too.
- The step writes one more `decision` line for each extended round in the live Service. That is the change of behavior that #9492 asks for, and the line is the input of the weekly fit.

## Migration Plan

No data migration. The Service ConfigMap sets no value for the new setting, so the deployed Service keeps the soft cap of 3 that the file gives, and the round at 3 extends from the first round after the release. A revert of the pull request restores the pin on `roadmap.implement.repair_rounds`, and the Service returns to the soft cap of 5 with no extension.

## Open Questions

None.
