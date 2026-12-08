# Proposal

## Why

The daily brain run judges no consolidate shortlist, so the open shortlists of the project brain never get a judge result. #4687 asked the daily run to judge at most 10 shortlists that were not judged before with the existing judge, and to judge the 82 open shortlists within 10 days. The delivered code does not do this (#6596):

- **No shortlist and no judge.** `run_daily` calls the consolidate step as `run_consolidate(repo, mode=active_mode, tier=tier, now=moment)` (`src/devops_cli/roadmap/brain_upkeep.py:771`), and `_judge_unjudged_shortlists` returns 0 judged when its `judge_fn` is None (`brain_upkeep.py:494`). `git grep -n "shortlists=\|judge_fn=" -- src` finds 0 caller that gives them.
- **The template runs mode `plan`.** The template `roadmap-brain` runs `devops roadmap brain daily` with no `--confirm` (`k8s/devops/workflowtemplate-roadmap-brain.yaml:62`), and the command then uses mode `plan` (`src/devops_cli/commands/roadmap_brain.py:54`), where `run_daily` stops before its first step (`brain_upkeep.py:731`). The setting `roadmap.brain.mode` says that it sets the mode of `brain-daily` (`src/devops_cli/config/settings.py:1946-1949`), and the command never reads it.
- **The pod keeps no judge result.** `/home/devops` is an `emptyDir` (`workflowtemplate-roadmap-brain.yaml:107-108`), and `devops roadmap consolidate` keeps each judgement in a local plan file and a local progress file (`src/devops_cli/roadmap/consolidate.py:306-313`) and reads earlier judgements only from them (`consolidate.py:760-764`). A pod loses the files, so each run would judge the same shortlists again.
- **No record holds the count.** The run record holds the schema, task, result, mode, cursor and time only (`src/devops_cli/roadmap/brain_audit.py:216-223`).
- **The scheduled run fails, and the missing `--repo` is the confirmed cause of exit 1.** The first scheduled run of `brain-daily`, on 2026-12-06 at 02:30 UTC, failed. The template passes no `--repo` (`workflowtemplate-roadmap-brain.yaml:77`). `_execute_brain_task` resolves the repository first (`_target`, `src/devops_cli/commands/roadmap_brain.py:54`), and `_target` falls back to the git origin of the current folder (`src/devops_cli/commands/roadmap_shared.py:34-40`). The pod holds no checkout, so the command prints `Cannot resolve the repository; pass --repo owner/name.` and exits 1 before it opens a store. This matches the log: exit code 1 after 0.09 s. Run `devops roadmap brain daily --confirm` in a folder with no checkout to see it. The template `roadmap-usage-errors` passes `--repo`. The missing label, password and egress rule below are additional requirements: after the repository resolves, the pod could not reach its stores either. The template gives the pod no label `valkey-client: "true"`, no password of a `valkey-roadmap` user and no GitHub App key (`workflowtemplate-roadmap-brain.yaml:32-38`, `:69-87`). The policy `valkey-ingress` of the shared Valkey base admits only the pods of namespace `devops` with that label, on TCP 6379 (`k8s/devops/valkey-roadmap/kustomization.yaml:9-10`), and `docs/CLUSTER.md:346` names the Service pod as the only pod with it. The command opens both Valkey tiers before it reads the mode (`src/devops_cli/commands/roadmap_brain.py:56`), so a run in mode `plan` needs the store too. Every brain task stops, not only consolidate.

No due predicate in `due_jobs` is necessary. The index sync repairs a missing or old marker (`src/devops_cli/roadmap/brain_index.py:248-253`, `src/devops_cli/roadmap/brain_sync.py:11-15`), one daily run spends at most 0.10 USD (`docs/adr/0023-the-project-brain-is-a-derived-index-in-two-cache-tiers-and-two-scheduled-runs-keep-it.md:84`, `docs/adr/0048-job-limits-are-settings-with-soft-caps-and-hard-ceilings.md:52`) and the brain spends at most 1.20 USD a week (ADR 0023, `:133`). A second consolidate run in one day breaks that weekly bound, so shortlists that a run leaves wait for the next daily run.

Three documents are out of date: `docs/roadmap/jobs.md:15` and ADR 0047 (`docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md:64`) say that `due_jobs` makes a brain task due, and `docs/roadmap/consolidate.md:75-76` says that #4687 plans a daily consolidate step.

## What Changes

1. The consolidate step of `devops roadmap brain daily` delegates to the existing job `consolidate.run_consolidate` (`src/devops_cli/roadmap/consolidate.py:729`). That job builds the shortlists of the open items (`consolidation_groups`, `src/devops_cli/roadmap/consolidate_shortlist.py:317`), judges them with the existing judge (`build_consolidate_models`, `src/devops_cli/roadmap/consolidate_judge.py:425`) and counts the shortlists that it leaves (`Plan.unjudged`, `consolidate.py:280`). `brain_upkeep.run_consolidate` becomes a thin wrapper: it keeps the rule merges and the shadow `brain.merge_same_need` questions, and it loses the shortlist loop and its `shortlists` and `judge_fn` parameters.
2. `consolidate.run_consolidate` keeps each judgement in `valkey-roadmap` under `roadmap:v1:brain-judged:<repo>:<digest>` with a TTL, and reads it there before a model call. The daily run and `devops roadmap consolidate` read the same keys, so a run by hand makes no model call for a case that the daily run judged, and a pod that lost its files judges no case twice. A store that does not answer is a miss.
3. `consolidate.run_consolidate` takes a USD cap and the price of one judge call, and reports in the plan what it spent and whether the cap stopped it. The daily step passes the remaining ceiling of the setting `roadmap.brain.daily_cap_usd`, which is at most 0.10 USD, so the judge stops before the next call would pass the ceiling. `devops roadmap consolidate` passes no cap.
4. The run record of the consolidate step holds the count of shortlists with no judge result, in a new field `unjudged`.
5. `devops roadmap brain daily` and `devops roadmap brain consolidate` build the roadmap store and the edges of the job when the mode is `on`, so the step has its shortlists and its judge. `--confirm` permits the mode of the setting `roadmap.brain.mode`, as `devops roadmap step review` does (`src/devops_cli/commands/roadmap_step_review.py:84`), and with no `--confirm` the mode stays `plan`.
6. The WorkflowTemplate `roadmap-brain` gives `--repo` (the cause of exit 1), `--confirm`, the pod label `valkey-client: "true"`, `DEVOPS_CLI_VALKEY_PASSWORD` of the cache tier, `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from key `brain` of Secret `valkey-roadmap-auth` (the ACL user `brain` writes `~roadmap:v1:brain-*`, `src/devops_cli/k8s/cluster_secrets.py:89-91`) and the GitHub App key of the Service pod. A new egress policy gives the pod a path to `valkey-roadmap` on TCP 6379, which the default perimeter of namespace `devops` does not.
7. `docs/roadmap/jobs.md:15` names only the schedule of `brain-daily`, `docs/roadmap/consolidate.md` names the daily step and the store of the judge results, `docs/CLUSTER.md:340`, `:345` and `:346`, `k8s/README.md` (section valkey-roadmap) and the comment above `roadmap.state` in `k8s/devops/configmap.yaml` name both client pods (and `:346` both egress policies), and ADR 0047 gets a dated `Fact out of date` line for its `due_jobs` sentence.

Rejected: a due rule in `due_jobs` that starts a second consolidate run in one day, because it breaks the weekly bound of ADR 0023. Rejected: a second shortlist builder or judge in `brain_upkeep.py`, because then one rule lives in two places. Rejected: local plan files in the pod, because the pod loses them after each run. Rejected: `--confirm` with no check of the setting, because then the setting has no effect and the switch after the cluster drill has no configuration gate.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/upkeep`: the daily consolidate step judges at most 10 shortlists of the existing job, the command reads `roadmap.brain.mode` behind `--confirm`, the run record holds the count of shortlists with no judge result, and the `roadmap-brain` pod reaches its stores. The active change #4687 creates this capability, so this change adds requirements to it and writes no Purpose of its own.
- `roadmap-consolidate-plan`: a run reads and keeps each judgement in `valkey-roadmap` with a TTL, and stops at a USD cap.

## Impact

- `src/devops_cli/roadmap/brain_upkeep.py`: `run_consolidate` delegates to the job, `run_daily` gains `consolidate_store` and `edges` and passes them to the step, and the shortlist loop and its two parameters leave.
- `src/devops_cli/roadmap/consolidate.py`: the judgement store of `valkey-roadmap` with its TTL, the USD cap of a run, and the two new plan fields.
- `src/devops_cli/roadmap/brain_audit.py`: the `unjudged` field of the run record.
- `src/devops_cli/commands/roadmap_brain.py`: the mode gate on `roadmap.brain.mode`, and the store and the edges of the two tasks that judge.
- `src/devops_cli/commands/roadmap_jobs.py`: `consolidate_cmd` passes the tier of the roadmap state.
- `src/devops_cli/config/defaults.py`: the price of one judge call, read by both the job and the step.
- `k8s/devops/workflowtemplate-roadmap-brain.yaml`: `--repo`, `--confirm`, the client label, and the three Secret keys.
- `k8s/devops/networkpolicy-roadmap-brain.yaml` (new) and `k8s/devops/kustomization.yaml`: the egress of the pod to `valkey-roadmap`.
- `k8s/devops/configmap.yaml`: the comment above `roadmap.state` names the second client pod. No setting changes.
- `docs/roadmap/jobs.md`, `docs/roadmap/consolidate.md`, `docs/CLUSTER.md` and ADR 0047: the schedule, the daily step, the judge-result store, the client pods and the stale `due_jobs` sentence.
- `tests/commands/test_roadmap_brain.py`, `tests/roadmap/test_roadmap_brain_daily.py`, `tests/roadmap/test_roadmap_consolidate.py` and `tests/roadmap/test_roadmap_limit_classes.py`: the daily step, the judgement store, the cap, the mode gate, and the price of one call.

## Open Questions

- **The daily run gives repair and evaluate no input.** The command gives each task the repository, the mode and the tiers only (`src/devops_cli/commands/roadmap_brain.py:62-68`), so repair rebuilds nothing and evaluate scores 0 entries. The triage comment of 2026-12-07 on #6596 names this gap and the plan log of mode `plan`. The body of 2026-12-06 does not take them, so this change leaves them. Undecided: whether #4693, which changes the same command, module and template, takes them.
- **ADR 0023 keeps a stale sentence about the due marks.** Its bullet "The due marks" says that `brain-repair` and `brain-consolidate` are set and that the sweep creates the runs (`docs/adr/0023-the-project-brain-is-a-derived-index-in-two-cache-tiers-and-two-scheduled-runs-keep-it.md:78`). That sentence was already false before this change, and the issue names ADR 0047 only. Undecided: which item amends ADR 0023.

## Feasibility

Each premise of the issue holds in the tree of this plan:

- `git grep -n "shortlists=\|judge_fn=" -- src` finds 0 caller, `brain_upkeep.py:494` returns 0 judged with no `judge_fn`, and `brain_upkeep.py:771` passes neither.
- `k8s/devops/workflowtemplate-roadmap-brain.yaml:62` holds `args: ["roadmap", "brain", "daily"]` with no `--confirm`, and `src/devops_cli/commands/roadmap_brain.py:54` sets `mode: RowMode = "on" if confirm else "plan"`. `git grep -n "roadmap.brain.mode" -- src` finds the declaration (`settings.py:1946-1949`) and `_resolve_mode` (`brain_upkeep.py:82`), and no command reaches `_resolve_mode` with no mode, so the setting has no effect today.
- The `emptyDir` at `workflowtemplate-roadmap-brain.yaml:107-108` holds `/home/devops`, and `DEVOPS_CLI_DATA_DIR` of the template is `/home/devops/.data` (`:79-80`), where `plan_path` and `_progress_path` write (`consolidate.py:306-313`).
- The pod labels of the template (`:32-38`, `:48-54`) hold no `valkey-client`, the env of the main container (`:69-88`) holds no `DEVOPS_CLI_VALKEY_PASSWORD`, no `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` and no GitHub App key, and the Service pod holds all three (`k8s/devops/roadmap-service/deployment.yaml:35`, `:105-109`, `:122-126`, `:132-140`).
- The default perimeter `devops-default-perimeter-egress` (`k8s/devops/networkpolicy.yaml`) selects the brain pod, because its `app.kubernetes.io/name` is `devops-cli-job`, and it admits port 6379 to namespace `llm` only, so it gives no path to the pod of `valkey-roadmap` in namespace `devops`. The egress rule of item 6 is therefore needed, and `roadmap-service-egress` is its form.
- `roadmap.brain.mode` defaults to `plan` (`src/devops_cli/config/defaults.py:1189`) and `k8s/devops/configmap.yaml` sets no `roadmap.brain.mode`, so a run after this change still starts in `plan` until a pull request sets the key.
- `roadmap_state_tier()` fails soft: it returns None with no `roadmap.state.url`, and a read of a tier whose breaker is open is a miss (`src/devops_cli/valkey/cache.py:401-412`). `ValkeyCacheTier.set` takes `ex` in seconds (`cache.py:148`), and `CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS` is 3,888,000 s (`src/devops_cli/config/constants.py:2996`).
- The ACL user `brain` writes `~roadmap:v1:brain-*` (`src/devops_cli/k8s/cluster_secrets.py:89-91`), so the key `roadmap:v1:brain-judged:<repo>:<digest>` is inside its pattern, and `brain_repair` deletes only the kinds `brain-orphan`, `brain-old`, a `brain-proposal` in a final state and a `brain-insight` in a final state (`brain_upkeep.py:232-259`), so a `brain-judged` key survives a repair.
- `DEFAULT_ROADMAP_CONSOLIDATE_JUDGED` is 10 (`src/devops_cli/config/defaults.py:956`), and ADR 0047 rule 5 asks a TTL for each key (`docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md:55`).
- The `roadmap-brain` template passes the admission policy, which requires `activeDeadlineSeconds`, `podGC` and `ttlStrategy` only (`k8s/devops/admissionpolicy-workflowtemplate.yaml`), so an env entry and a label pass it.
- The issue records `kubectl get cronworkflow brain-daily -n devops` at 1 failed and 0 succeeded on 2026-12-06. The log of the 3 failed runs (2026-12-06, 2026-12-07 and 2026-12-08) holds one line each: the command exited with code 1, after 0.09 s, with no message. The log holds no message, so the cause is confirmed by the code and by a run of the command in a folder with no checkout (the missing `--repo`, which gives exit 1 at once), and the manifests above give the further requirements; see the evidence in the Workflow follow-up of tasks.md.

## Existing Tool Considered

The alternatives check of 2026-12-08 in the body of #6596 records the verdict `none`: its searches found no open, maintained tool or library for the need, only generic reference pages. The change wires the tools that the project already uses: the existing consolidate job and judge, `valkey-py` (in `uv.lock`), Argo CronWorkflows and the WorkflowTemplate of the row. No new tool and no new dependency.

Cost to build: about 40,000 tokens and about 3 hours elapsed. Cost to keep: the step is one delegation and one key of the store, so the upkeep is the review of a change of the consolidate job's signature and of the template.

Internal code that the change deletes: `_judge_unjudged_shortlists` and its `shortlists` and `judge_fn` parameters (`src/devops_cli/roadmap/brain_upkeep.py:481-513`, `:544-546`), and the `unjudged` list of the wrapper (`:589`). Four tests of `tests/roadmap/test_roadmap_brain_daily.py` call the step with its parameters of today. Two pass a shortlist mapping and a judge (`test_hard_daily_usd_ceiling_refused_above_default_and_stops_at_ceiling` at `:152`, `test_consolidate_rules_bounds_judge_and_no_due_marks` at `:482`). Two call the step with no store and no edges (`test_crash_recovery_sigterm_exit_0_valkey_refused_exit_75_audit_and_metrics` at `:630`, `test_consolidate_and_evaluate_modes_and_bounds` at `:771`), so they must name `store` and `edges`. The change rewrites the four tests to the new seams and deletes only their shortlist cases.

## Workflow

- Pending a person: merge the pull request, so that Argo CD syncs the new WorkflowTemplate and the egress policy from `main`. SECURITY.md Agent Steps leaves a merge with a person.
- Pending a person: take the release steps, which publish the image that the `roadmap-brain` pod pulls, because SECURITY.md Agent Steps leaves a release with a person.
- Pending an agent: after the release, start one `brain-daily` run in mode `plan` and post its result in one comment on the issue.
- Pending a person: merge the pull request that sets `roadmap.brain.mode` to `on` after the cluster drill of #4687 passes.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change alters paths under `src/`.

## Dependencies

None for the build. #4687 is closed and live since 2026-12-05. #4693 builds after this item, because it changes the same command, module and template.

## Acceptance Criteria

- A test runs `devops roadmap brain daily --confirm` with `roadmap.brain.mode: on`, a fake store and fake edges that give 12 shortlists with no judge result, a fake judge and a fake `valkey-roadmap`: the judge gets at most 10 calls, and the consolidate run record holds the count 2.
- A second daily run on the same fake `valkey-roadmap`, with the local plan and progress files removed, makes no judge call for the 10 judged cases and judges the 2 other shortlists.
- Each judge result key in the fake `valkey-roadmap` has a TTL.
- `devops roadmap consolidate` with the same fake `valkey-roadmap` makes no judge call for a case that the daily run judged.
- With no `--confirm`, or with `roadmap.brain.mode: plan`, the daily run makes no judge call.
- `docs/roadmap/jobs.md:15` names no `due_jobs` trigger for `brain-daily`, `docs/roadmap/consolidate.md` names the daily step, and ADR 0047 has a dated `Fact out of date` line for its `due_jobs` sentence. `uv run devops docs check` and `uv run pytest -n 0 tests/invariants/test_adr_records.py` pass.
- After the release, one `brain-daily` run in mode `plan` succeeds, and its log shows no Valkey or GitHub authentication or connection error.
- After the cluster drill of #4687 passes, a pull request sets `roadmap.brain.mode` to `on` in `k8s/devops/configmap.yaml`, and the open shortlists then hold a judge result within 10 days.
