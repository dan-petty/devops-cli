# Proposal: #8217

## Why

#8039 removes the legacy stage planner. That change deletes settings that sit in strict sections of the Settings model: the tasks `stage_review`, `fix_plan` and `fix_plan_review` of `ai.tasks`, and the decision point `stage.verify_screen`. An image that stops declaring a key refuses a ConfigMap that still holds it, and the Service crash-loops (`docs/CLUSTER.md`, the crash loop after #8071). The keys must leave the ConfigMaps through git, and the release must roll before the main change merges. Argo CD self-heal reverts a hand edit of the live ConfigMap, so git is the only way.

## What Changes

- `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` lose:
  - the `ai.tasks` entries `stage_review`, `fix_plan` and `fix_plan_review`;
  - the block `roadmap.fix_plan`;
  - the decision `roadmap.decisions` `stage.verify_screen`;
  - from `roadmap.stage`: `toolset`, `verify_repair_rounds`, `verify_repair_rounds_ceiling`, `gate_returns`, `gate_return_extensions`, `max_requests` and `max_tool_calls`.
- `roadmap.stage` keeps `step_tokens` and `plan_defect_limit`. `roadmap.implement` keeps its own `max_requests` and `max_tool_calls`.
- Two sentences of `docs/CLUSTER.md` name the tasks that the template lists. They say it now.
- No behavior that the live Service or the phased stage Job observes changes, so the change has no spec delta (`skip_specs: true`). The phased stage Job reads none of the removed `roadmap.stage` keys. The three tasks resolve to the same model through `ai.model`, and the row `fix_plan` stays in the mode `plan`, which is its code default.
- The legacy paths see changed values until #8039 deletes them. The `context_window` of `stage_review`, `fix_plan` and `fix_plan_review` falls from 256000 to the code default 32768. A review run on 32768 tokens ends its tools at 24576 tokens and can fail with `WINDOW_STARVED` (#3911). The paths are `devops roadmap eval verify`, `eval stage --verify`, `devops roadmap step fix-plan --confirm` and `devops roadmap stage` with no phase. A person who runs one of them before #8039 stage 2 sets the window with the `DEVOPS_CLI_AI_TASKS` environment variable.

Left out: `dan-petty/vibes` in `service.repos`. The checked-in `configmap-overrides.yaml` is empty. The list sits in `dan-petty/homelab`, which this repository cannot change. The follow-up is dan-petty/homelab#865.

## Capabilities

### Modified Capabilities

None.

## Impact

- After the release rolls, the live ConfigMaps `devops-cli-config` and `devops-cli-config-sandbox` hold none of the removed keys, and the main change of #8039 can delete their settings.
- The legacy planner, which only `devops roadmap stage` with no phase and the eval commands still reach, uses the code defaults of the removed limits: `gate_returns` 8 to 3, `max_requests` 500 to 250, `max_tool_calls` 400 to 200, `roadmap.fix_plan` `time_budget_seconds` 7200 to 3600, `head_attempts` 4 to 2, `revisions` 6 to 3.

## Feasibility

- Each removed key was read against the code. The phased Job (`stage_job_phases.py`, `stage_agent.py`, `stage_phases.py`) reads only `step_tokens`, `plan_defect_limit` and the settings of the row. The admission policy of the stage Job requires the `--phase` argument. Only `_Planner` in `stage.py`, `stage_toolbox.py`, `stage_eval_render.py` and the eval commands read the removed keys, and each has a code default in `defaults.py`.
- Probe on the changed files: both load into `Settings`. `ai.for_task` gives `openrouter/deepseek/deepseek-v4.1-flash-1017` for the three tasks before and after. `_service_models` of the gateway key (#8175) returns the same four models before and after, so no removed task name is needed there.
- Proof after the merge, pending a person: `kubectl -n devops get cm devops-cli-config devops-cli-config-sandbox -o json | jq -r ".items[].data|tostring" | grep -c -E "stage_review|fix_plan|stage[.]verify_screen|gate_returns|gate_return_extensions|verify_repair_rounds"` prints 0, and the Argo CD Application `targetRevision` equals the release tag.

The change fits one pull request.

## Existing Tool Considered

Argo CD and `tests/k8s/test_k8s_configmap.py` (both files load into `Settings`) cover the roll-out and the check. The change builds nothing and deletes keys only.
