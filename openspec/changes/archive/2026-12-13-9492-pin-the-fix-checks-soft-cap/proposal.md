# Proposal

## Why

The Service ConfigMap sets `roadmap.implement.repair_rounds` to 6 (`k8s/devops/configmap.yaml:316`). That one setting does two jobs: it gives the agent of an implement or fix-checks Job its hook-repair rounds (`src/devops_cli/roadmap/phases/agent.py:477`), and it pins the soft cap of the step fix-checks (`src/devops_cli/roadmap/steps/fix_checks.py:399`). The hard cap of the step is 5 (`src/devops_cli/roadmap/steps/fix_checks.py:362`). So the live soft cap is 5, and the hard cap stops the step at round 5 before the soft-cap branch runs. The decision point `implement.repair_rounds` therefore extends no round in the live Service, and it writes no `decision` line and no `decision outcome` line (#9492).

## What Changes

- Add the setting `roadmap.fix_checks.soft_cap_rounds` to `RoadmapFixChecksConfig` (`src/devops_cli/config/settings.py:2103`): an `int` with the default 3, `ge=1`, and a description that names the hard cap of 5. Add `DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS: int = 3` to `src/devops_cli/config/defaults.py`, beside `DEFAULT_ROADMAP_FIX_CHECKS_MAX_WAIT_MINUTES` (`:1223`).
- Point the pin of the signal `implement.repair_rounds` at the new setting: the entry of `_SETTING_OF` (`src/devops_cli/roadmap/soft_cap_defaults.py:29`) becomes `("fix_checks", "soft_cap_rounds")`. The signal keeps its name, its file value of 3.0 and its ceiling of 12.0, so `src/devops_cli/roadmap/soft_cap_defaults.json` does not change. The map holds 3 entries today and holds 3 after the change; `soft_cap_signals()` gives `('fix_conflict.soft_cap_rounds', 'implement.repair_rounds', 'refine.max_tries')` before and after.
- Remove the sentence "It is also the soft cap of the rounds of the step fix-checks" from the description of `roadmap.implement.repair_rounds` (`src/devops_cli/config/settings.py:1652`). Say where the soft cap comes from in the module docstring of the step (`src/devops_cli/roadmap/steps/fix_checks.py:9`).
- Name the new setting, its default of 3 and the hard cap of 5 in the comment of `roadmap.fix_checks` in `k8s/devops/configmap.yaml:251`, and set no value for it there. The default of 3 lets the point extend round 3 and again round 4.
- Regenerate `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` with `uv run devops docs generate`, and change the band line of the point in `docs/roadmap/decision-points.md:83` from `roadmap.implement.repair_rounds` to `roadmap.fix_checks.soft_cap_rounds`.
- Tests: a new module `tests/config/test_fix_checks_soft_cap_rounds.py` for the field, its default and its variable; the round cases in `tests/roadmap/steps/test_roadmap_step_fix_checks.py`; the loader cases in `tests/roadmap/test_roadmap_soft_cap_points.py`; the variable in `tests/security/test_config_declarations.py`; the new limit in `tests/roadmap/test_roadmap_limit_classes.py`; the file default in `tests/roadmap/test_roadmap_outcome_fit.py`; and a case of 6 hook-repair rounds in `tests/roadmap/phases/test_roadmap_phase_agent.py`.
- The step stops at a different round, it writes a `decision` line where it wrote none, the settings load holds a new key and the generated settings pages change. A consumer observes each of them, so the change carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-soft-cap-points`: one MODIFIED requirement and two ADDED requirements. The MODIFIED requirement `Each cap takes its value from one loader` gives the fix-checks cap the pin `roadmap.fix_checks.soft_cap_rounds`, and its scenario that pinned with `roadmap.implement.repair_rounds` now pins with the new setting. The ADDED requirement `The fix-checks soft cap reads the setting of the step` holds the round-3 `decision` line under an agent count of 6 and the pin of 4. The ADDED requirement `The agent takes its hook-repair rounds from its own setting` holds the 6 hook-repair rounds of the agent.
- `roadmap-fix-checks`: one MODIFIED requirement and one ADDED requirement. The MODIFIED requirement `The step admits only bot pull requests and enforces bounds` takes its soft cap from `roadmap.fix_checks.soft_cap_rounds`. The ADDED requirement `The cluster ConfigMap names the soft cap setting` holds the comment of `k8s/devops/configmap.yaml`.

## Impact

- Code: `src/devops_cli/config/settings.py` (one field, one description), `src/devops_cli/config/defaults.py` (one constant), `src/devops_cli/roadmap/soft_cap_defaults.py` (one mapping entry), `src/devops_cli/roadmap/steps/fix_checks.py` (the module docstring only: the signal that the call names is the same).
- Tests: `tests/config/test_fix_checks_soft_cap_rounds.py` (new), `tests/roadmap/steps/test_roadmap_step_fix_checks.py`, `tests/roadmap/test_roadmap_soft_cap_points.py`, `tests/roadmap/test_roadmap_outcome_fit.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/roadmap/phases/test_roadmap_phase_agent.py`, `tests/security/test_config_declarations.py`.
- Documents: `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` (generated), `docs/roadmap/decision-points.md` (hand-written).
- Manifest: `k8s/devops/configmap.yaml` (a comment only, no value).
- No dependency, no API and no service change. The agent keeps its hook-repair rounds, and the cluster keeps `roadmap.implement.repair_rounds` at 6.

## Feasibility

- The premise holds on the branch at `38c17575b`, with `uv run python` (Python 3.15.3, pydantic 2.14.4):
  - `soft_cap_value("implement.repair_rounds", 5, settings=Settings(roadmap={"implement": {"repair_rounds": 6}}))` gives `5`. The same call with no set value gives `3`.
  - `load_soft_cap_defaults().signals["implement.repair_rounds"]` gives `value=3.0 default=3.0 ceiling=12.0 job='implement'`.
  - `Settings().roadmap.fix_checks.model_fields` gives `['evaluate', 'evaluate_sample', 'max_wait_minutes', 'mode']`, so the section holds no `soft_cap_rounds`.
  - `Settings(roadmap={"fix_checks": {"soft_cap_rounds": 4}}).roadmap.fix_checks.model_fields_set` gives `set()`. The model sets `extra="ignore"` (`src/devops_cli/config/settings.py:2109`), so a config that names the key today loads and changes nothing.
- `soft_cap_value` reads the pin with `getattr(section, field) if field in section.model_fields_set` (`src/devops_cli/roadmap/soft_cap_defaults.py:80`). A section `fix_checks` and a field `soft_cap_rounds` therefore pin the cap with no other change in the loader.
- The hard cap stays in the code: `_HARD_CAP_ROUNDS = 5` (`src/devops_cli/roadmap/steps/fix_checks.py:362`) is the second argument of the call at `:399`, so the loader clamps a pin of 9 to 5 with no edit.
- The dependency is met. #9116 is closed as completed in the issue snapshot, and its code is in the tree (`soft_cap_defaults.py`, `soft_cap_points.py`).
- The comment of the ConfigMap has a check. The hook `kubeconform` (`.pre-commit-config.yaml:340`) renders `k8s/devops`, and `uv run pre-commit run kubeconform --hook-stage manual --all-files` prints `kubeconform (rendered product base k8s/devops)...........................Passed` on the branch. `kubectl` is at `/usr/local/bin/kubectl`.

## Existing Tool Considered

The alternatives check of 2026-12-12 in the issue body gives the verdict `none` with no tool: its two searches found only unrelated CSS and web-development pages. Pydantic is already the settings model and needs no new tool for one field. The need is one key in the soft-cap defaults map, one field in `RoadmapFixChecksConfig`, one constant and one comment in the ConfigMap. The change builds that: about 6 lines of code, 2 test modules and about 5 test cases, about 9,000 tokens to build, about 2,000 tokens a year to keep and fix, in under 2 hours.

The change deletes no module. It deletes one sentence of the description of `roadmap.implement.repair_rounds` (`src/devops_cli/config/settings.py:1652`) and the tuple `("implement", "repair_rounds")` of `_SETTING_OF` (`src/devops_cli/roadmap/soft_cap_defaults.py:29`).

This change fits one pull request.
