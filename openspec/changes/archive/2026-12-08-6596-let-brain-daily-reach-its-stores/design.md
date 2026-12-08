# Design

## Context

See `proposal.md` - Why. Three parts of the tree meet in this change: the brain step (`src/devops_cli/roadmap/brain_upkeep.py`), the consolidate job (`src/devops_cli/roadmap/consolidate.py`) and the pod of the row (`k8s/devops/workflowtemplate-roadmap-brain.yaml`). The constraints that shape the decisions:

- The brain step and `devops roadmap consolidate` must apply one rule of judging, not two (`AGENTS.md` rule 11, fix the cause at its source).
- A pod loses `/home/devops` (`workflowtemplate-roadmap-brain.yaml:107-108`), and `valkey-roadmap` keeps the durable copy of the derived brain data (ADR 0047, `docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md:64`).
- Each key of `valkey-roadmap` has a TTL (ADR 0047 rule 5, `:55`), and the ACL user `brain` writes `~roadmap:v1:brain-*` (`src/devops_cli/k8s/cluster_secrets.py:89-91`).
- The daily run spends at most 0.10 USD (`docs/adr/0023-the-project-brain-is-a-derived-index-in-two-cache-tiers-and-two-scheduled-runs-keep-it.md:84`), the ceiling is a hard setting (`docs/adr/0048-job-limits-are-settings-with-soft-caps-and-hard-ceilings.md:52`), and the brain spends at most 1.20 USD a week (`:133` of ADR 0023).
- `roadmap.brain.mode` starts at `plan` (`src/devops_cli/config/defaults.py:1189`), and mode `on` waits for the cluster drill of #4687 (ADR 0048, `:48`).

## Goals / Non-Goals

Goals:

- The daily run judges at most 10 shortlists that have no judge result, through the job that `devops roadmap consolidate` runs.
- A judged case costs no model call in any later run, in any pod, and in either command.
- The daily run stops at its USD ceiling, and its run record holds the count of shortlists that it leaves.
- The scheduled pod reaches `valkey-roadmap` and GitHub, so a run in mode `plan` succeeds.

Non-Goals:

- The input of the repair and evaluate steps, and the plan log of mode `plan`. The triage comment of 2026-12-07 names them; the body of 2026-12-06 does not take them (see `proposal.md` - Open Questions).
- A due predicate for the brain in `due_jobs`. The issue rejects it, and this design keeps the daily schedule as the only trigger.
- A `--limit` option of the brain commands. The step judges at most `DEFAULT_ROADMAP_CONSOLIDATE_JUDGED` shortlists (`src/devops_cli/config/defaults.py:956`).

## Decisions

### 1. The brain step delegates to the consolidate job

`brain_upkeep.run_consolidate` becomes a wrapper: it resolves the mode, asserts the tier, keeps the rule merges and the shadow `brain.merge_same_need` questions, and calls `consolidate.run_consolidate(store, edges, repo=..., directory=..., today=..., tier=..., cap_usd=..., call_cost_usd=...)`. It writes the run record with `unjudged=plan.unjudged` and returns `BrainRunResult(task="consolidate", result=..., remaining_shortlists=plan.unjudged)`. `_judge_unjudged_shortlists` leaves, and so do the `shortlists` and `judge_fn` parameters. `store: RoadmapStore | None` and `edges: Edges | None` are keyword arguments of the wrapper with no default, so each caller names them. The command gives them in mode `on` and gives None in modes `off` and `plan`. The wrapper checks the tier first (exit 75 as today), then returns for modes `off` and `plan`, and then, in mode `on`, raises `ValidationError` (`devops_cli.exceptions`) when the store or the edges is None, before any work. So the step has no branch that judges nothing in mode `on`, and it raises no bare builtin exception (`ast-grep` rule `no-bare-builtin-raise`, `CONTRIBUTING.md`).

The job already holds the whole rule: `consolidation_groups(store, edges.embed)` builds the shortlists (`consolidate_shortlist.py:317`), `_obtain_judged` caps the calls at `DEFAULT_ROADMAP_CONSOLIDATE_JUDGED` and counts the rest in `state.unjudged` (`consolidate.py:636-670`), and `Plan.unjudged` holds that count (`:280`).

Rejected: pass the shortlists of `consolidation_groups` to the old loop of `brain_upkeep.py`. The loop reads a mapping (`s.get("judged")`, `brain_upkeep.py:589`) while the builder returns `Shortlist` objects, and the judge takes a `ShortlistCase` (`consolidate_judge.py:129`, `:299`), so this path fails or needs a second adapter. Rejected: a second shortlist builder or judge in `brain_upkeep.py`. That puts one rule in two places, and the daily step would drift from the command again, which is the fault of #6596.

The rule merges stay in the wrapper: the active change #4687 requires the brain consolidate task to apply them and to ask its shadow questions (`openspec/changes/4687-brain-daily/specs/project-brain/upkeep/spec.md`, "Consolidate rules and bounds"). The wrapper gives `_ask_merge_pairs` the cap and the spend that the job reports, so the two parts of the step share one ceiling.

### 2. A judgement is a string key of `valkey-roadmap` with a TTL

`consolidate.py` gains three helpers:

- `judged_key(repo_ref, digest)` returns `repo_ref.valkey_key("brain-judged", digest)`, which is `roadmap:v1:brain-judged:<repo>:<digest>`.
- `held_judged(tier, repo_ref, digest)` reads the key with `tier.get` and validates the value with `Judged.model_validate_json`. No tier, a miss, a value of another shape and a store that does not answer all return None, so the case is judged as before (ADR 0023 section 2).
- `keep_judged(tier, repo_ref, judged)` writes `judged.model_dump_json()` with `tier.set(key, value, ex=CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS)`. That TTL is 45 days (`src/devops_cli/config/constants.py:2996`), which covers the 10-day window of #4624 with margin.

`run_consolidate` takes `tier: Any = None`, reads the store in `_obtain_judged` after the local `ctx.remembered` miss and before the call cap, and writes the key right after `ctx.remembered[case.digest] = found` (`consolidate.py:643-669`). `devops roadmap consolidate` passes `roadmap_state_tier()`, and the brain step passes the brain tier. A run with no tier keeps its behaviour today.

Rejected: keep the judgements in the local plan file only. The pod loses `/home/devops`, so each run would judge the same shortlists again, which is the fault of the issue. Rejected: name the key `brain-consolidate`. The active change #4687 asserts that a consolidate run creates no `brain-consolidate` key and no due mark (`openspec/changes/4687-brain-daily/specs/project-brain/upkeep/spec.md`), and a judgement is no due mark, so it gets a kind of its own. Rejected: a hash per case. A string key expires as one object with `SET ... EX`, and a judgement is small (one verdict, the reasons and the member actions).

The digest covers the case and the prompts (`consolidate_judge.py:140-143`), so a changed body or a changed member is a new key, and a TTL of 45 days hides no new case.

### 3. The cap of a run is USD, and the plan reports it

`consolidate.run_consolidate` takes `cap_usd: float | None = None` and `call_cost_usd: float = DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD`. `_ConsolidateState` gains `spent_usd: float = 0.0` and `spend_exceeded: bool = False`. In `_obtain_judged`, after the time budget and the call cap, a call whose cost would pass `cap_usd` sets `spend_exceeded`, counts the shortlist in `unjudged` and returns None; a call adds its cost to `spent_usd`. `Plan` gains `spent_usd: float = 0.0` and `spend_exceeded: bool = False`.

`DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD: float = 0.01` arrives in `src/devops_cli/config/defaults.py` with a row of class `kept` in `tests/roadmap/test_roadmap_limit_classes.py`: the model gateway sets the price, and no run cuts the price. Both `consolidate.run_consolidate` and `brain_upkeep.run_consolidate` take it as the default of `call_cost_usd`, so one number lives in one place.

The brain step passes `cap_usd=cap - spent_usd`, where `cap` is `min(roadmap.brain.daily_cap_usd, DEFAULT_ROADMAP_BRAIN_DAILY_CAP_USD)`, as `run_evaluate` reads it today (`brain_upkeep.py:653-657`). It then gives `_ask_merge_pairs` `spent_usd=spent_usd + plan.spent_usd`, so the judge and the shadow questions share the ceiling. The step returns `partial` when `plan.spend_exceeded` or `plan.budget_exceeded` is true, and `run_daily` already turns a `partial` step into a `partial` daily run (`brain_upkeep.py:800-803`).

Rejected: a fixed 0.05 USD cap for the step. It leaves part of the daily budget unused and turns one setting into two numbers. Rejected: a cap in calls, `min(10, calls_left)`. The ceiling of ADR 0048 is USD, and a call whose price rises would pass it. Rejected: no cap. One daily run could pass 0.10 USD.

### 4. `--confirm` permits the setting, and the mode stays `plan` in the cluster

`_execute_brain_task` reads `mode: RowMode = load_settings().roadmap.brain.mode if confirm else "plan"` (`src/devops_cli/commands/roadmap_brain.py:54`), which is the gate of `devops roadmap step review` (`src/devops_cli/commands/roadmap_step_review.py:84`). `k8s/devops/configmap.yaml` sets no `roadmap.brain.mode`, so the scheduled run starts in `plan` (`src/devops_cli/config/defaults.py:1189`) and the setting is the one switch after the cluster drill. The template gives `--confirm` (`workflowtemplate-roadmap-brain.yaml:62`). The gate applies to the four tasks of the group (`daily`, `repair`, `consolidate` and `evaluate`), because they share `_execute_brain_task`, so `--confirm` alone no longer starts mode `on` for repair and evaluate either. The help text `brain_confirm` ("Apply store and GitHub writes when RowMode allows them.") stays true.

Rejected: always use the setting, as `--confirm` alone does today. A run in mode `on` spends money before the cluster drill, and ADR 0048 asks for 30 or more plan runs first. Rejected: always use mode `plan`. The scheduled run then never judges a shortlist, which is the fault of the issue.

### 5. The command builds the store and the edges, in one helper of the job module

`consolidate.py` gains `edges_for(target: str, ref: str | None = None) -> Edges`: it builds `build_consolidate_models()` with a local import and returns `Edges(judge=..., embed=embedder.embed, source=GitSource(Path.cwd(), target, ref))`. `consolidate_cmd` calls it in place of its four lines (`src/devops_cli/commands/roadmap_jobs.py:480-485`), and `_execute_brain_task` calls `get_roadmap_store(target)` and `edges_for(target)` for the tasks `daily` and `consolidate` when the mode is `on`, and gives None in the other modes. `run_daily` gains `consolidate_store: RoadmapStore | None = None` and `edges: Edges | None = None` and passes them to the step as `store` and `edges`. The command does not give the existing `store` parameter of `run_daily`: that parameter is the tracker store of repair (`tracker_store=store`, `brain_upkeep.py:745`, `:756`), and with it repair in mode `on` creates the tracker issue (`_ensure_tracker_issue`, `brain_upkeep.py:334-349`). The input of repair stays out of this change (see Open Questions). The local import keeps the import graph of `consolidate.py` as it is today.

Rejected: the brain step builds the models itself. `brain_upkeep.py` would reach the AI gateway and the checkout, and a unit test of the step would need the gateway fake. Rejected: the command patches the step. The mode gate is the only thing the command decides; the store and the edges are input.

### 6. The run record holds the count

`write_run_record` gains `unjudged: int | None = None`, which writes the field `unjudged` (it replaces the per-shortlist audit rows of the old judge loop, which never ran in production because `judge_fn` was None) beside `schema`, `task`, `result`, `mode`, `cursor` and `at` (`src/devops_cli/roadmap/brain_audit.py:216-223`). The field is additive, so the schema version of the key name does not move (ADR 0047 rule 7 is about the key name). A test reads it with `hget` on `REPO_REF.valkey_key("brain-run", "consolidate")`.

Rejected: a metric only. A metric aggregates over runs and does not hold the count of one run. Rejected: a log line only. The run record is the auditable record of a run.

### 7. The pod gets the access of the Service pod, and one egress rule

The template passes `--repo dan-petty/devops-cli`, as `roadmap-usage-errors` does. The pod holds no checkout, so the command cannot read the repository from a git origin, and without `--repo` it exits 1 before it opens a store (`_target`, `src/devops_cli/commands/roadmap_shared.py:34-40`). This was the confirmed cause of the three failed runs (exit code 1 after 0.09 s). The label, the three env entries and the egress rule below are additional requirements: they let the pod reach its stores after the repository resolves.

`workflowtemplate-roadmap-brain.yaml` gains `valkey-client: "true"` in `podMetadata.labels` and in the labels of the template, and three env entries of the Service pod (`k8s/devops/roadmap-service/deployment.yaml:105-109`, `:122-126`, `:132-140`): `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `DEVOPS_CLI_VALKEY_PASSWORD` from key `VALKEY_SWEEP_PASSWORD` and `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from key `brain` of Secret `valkey-roadmap-auth`, the last two `optional: true`.

The policy `devops-default-perimeter-egress` (`k8s/devops/networkpolicy.yaml`) selects the brain pod, because its `app.kubernetes.io/name` is `devops-cli-job`, and it admits port 6379 to namespace `llm` only. So the pod needs a rule of its own: a new `k8s/devops/networkpolicy-roadmap-brain.yaml` that holds the NetworkPolicy `roadmap-brain-egress`, with `podSelector` on `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: roadmap-brain`, egress to the pods with `app.kubernetes.io/name: valkey` of namespace `devops` on TCP 6379, in the form of `roadmap-service-egress` (`k8s/devops/roadmap-service/networkpolicy-egress.yaml`). `k8s/devops/kustomization.yaml` lists it. The cache tier `valkey-devops` in namespace `llm` needs no new rule: the default perimeter admits TCP 6379 to namespace `llm`, and the job pods of `workflowtemplate-roadmap-resolve.yaml` reach it with the same labels and the same `VALKEY_SWEEP_PASSWORD` key.

Four texts name the Service pod as the only client of `valkey-roadmap`, and this change makes them wrong: `docs/CLUSTER.md:340` ("The roadmap Service pod is its one client"), `docs/CLUSTER.md:345` ("No other pod has the password"), `docs/CLUSTER.md:346` ("and no other pod has it") and the comment above `roadmap.state` in `k8s/devops/configmap.yaml:198-200` ("Only the Service pod has that variable, the label valkey-client: \"true\" and an egress rule to the store, so no other pod reaches it"). The change names the pod of `roadmap-brain` as the second client in each of them (`AGENTS.md` rule 8).

Rejected: run the brain in the Service pod. It couples the daily schedule to the Service and breaks the isolation of the row. Rejected: no store access, with the mode gate as the fix. The command opens both Valkey tiers before it reads the mode (`src/devops_cli/commands/roadmap_brain.py:56`), so a plan run stops too. Rejected: widen `devops-default-perimeter-egress`. It selects every job pod of the namespace, so one row would open the store to all of them.

### 8. The tests fake the gateway, the store and the Valkey, not the functions under test

The test of the daily command in `tests/commands/test_roadmap_brain.py` uses the `roadmap_store` and `roadmap_state_valkey` fixtures, patches `brain_upkeep.open_brain_tiers` to that tier, and patches `consolidate.edges_for` to return an `Edges` whose judge is a scripted judge, whose `embed` is `deterministic_embedding` over each text, and whose source is a fake source. The scripted judge records each `ShortlistCase` and answers, as `Judge` of `tests/roadmap/test_roadmap_consolidate.py:94-103` does, so the test counts judge calls and needs no gateway. The tests of the job in `tests/roadmap/test_roadmap_consolidate.py` pass the same edges to `run_consolidate` directly. The TTL test reads the keys with a `FakeValkey(server=valkey_server)` and asserts a TTL above 0 on each `brain-judged` key. A test compares `spent_usd` with `pytest.approx`, because a sum of ten 0.01 USD calls is not exactly 0.10 in a float.

12 shortlists come from 24 open items in 12 pairs whose two bodies are the same: two items with one body give one vector, so the twin is the nearest item and `assign_groups` places each pair as one group (`src/devops_cli/roadmap/consolidate_shortlist.py:296-313`). The bodies differ from pair to pair, so no pair is nearer than its twin.

Rejected: count the calls of a `model_fake`. The gateway fake answers the embedding route with one vector for every text (`tests/support/embedding_replies.py:65-76`), so every item is equally near every other and the tie rule gives fewer than 12 groups. Rejected: patch `run_consolidate` in the test. Then the test asserts the wiring and not the rule, and the call cap, the store and the TTL would have no coverage.

## Risks / Trade-offs

- **The pod holds no checkout, so a citation reads as missing.** `GitSource` fails soft: a folder that is no clone logs one warning and every cited `path:line` reads as missing (`src/devops_cli/roadmap/consolidate.py:130-146`). → A group keeps the evidence of its tools and the reasons of the judge, and `--apply` reads the plan on a workstation with a checkout. The daily step still proposes its groups.
- **A new client pod is refused for its first seconds.** The policy controller learns the pod after it starts, so its first read is a miss and the breaker of the tier keeps the store off for 60 seconds (`docs/CLUSTER.md:346`). → The run judges up to 10 shortlists and keeps no result of that first run; the next daily run judges them again, and the weekly bound of ADR 0023 holds because one run is one run. The retry policy retries exit 75 only, and this run exits 0.
- **One run judges 10 of 82 shortlists.** The 82 open shortlists need 9 daily runs, so the 10-day window of #4624 holds with 1 day of margin. → A run that stops early keeps its results in the store, and the next run continues.
- **The judgement of a shortlist is keyed by its digest.** A changed body or a changed member is a new case and a new call. → That is the rule of the job today (`consolidate_judge.py:140-143`), and the TTL of 45 days hides no new case.
- **`spent_usd` in the plan is a new field of a local file.** A reader of an older plan file gets the default 0.0. → `Plan` holds a default for both new fields, so an older file validates.

## Migration Plan

1. The pull request merges, and Argo CD syncs the WorkflowTemplate and the new NetworkPolicy from `main`. `roadmap.brain.mode` stays absent from `k8s/devops/configmap.yaml`, so the daily run starts in `plan`.
2. An agent reads the Loki log of the failed run of 2026-12-06 (service `roadmap-brain`) before the template changes, and the log of the first plan-mode run after the release, and posts one comment on the issue.
3. The cluster drill of #4687 passes. Then a pull request sets `roadmap.brain.mode: "on"` in `k8s/devops/configmap.yaml`, and a person merges it. The next daily run judges up to 10 shortlists.

Rollback: set `roadmap.brain.mode` back to `plan` in `k8s/devops/configmap.yaml`, which stops every judge call of the scheduled run and needs no revert of the code. The `brain-judged` keys then expire in 45 days. To close the store path of the pod as well, revert the template, the policy and its `kustomization.yaml` entry in one pull request.

## Open Questions

- **The input of repair and evaluate.** The daily run still gives repair no blocks, links or tracker store and evaluate no entries (`src/devops_cli/commands/roadmap_brain.py:62-68`), so a run in mode `on` changes nothing there. The store that the command builds for the consolidate step goes to `consolidate_store`, not to the tracker store of repair, so repair creates no tracker issue in this change. The triage comment of 2026-12-07 names the gap and the plan log of mode `plan`. Undecided: whether #4693 takes them, because it changes the same command, module and template.
- **The stale due-marks bullet of ADR 0023.** Its bullet "The due marks" (`docs/adr/0023-the-project-brain-is-a-derived-index-in-two-cache-tiers-and-two-scheduled-runs-keep-it.md:78`) says that the sweep creates the runs of `brain-repair` and `brain-consolidate`. That was false before this change, and the issue names ADR 0047 only. Undecided: which item amends ADR 0023.
