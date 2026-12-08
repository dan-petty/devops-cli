# Tasks

## 1. The consolidate job reads and keeps judgements, and stops at its cap

- [x] 1.1 Write the failing tests in `tests/roadmap/test_roadmap_consolidate.py`, named `test_a_judgement_is_kept_in_the_store_with_a_ttl`, `test_a_run_in_a_fresh_folder_reads_the_store`, `test_the_cap_stops_the_judge` and `test_a_run_with_no_cap_judges_ten`: a run of `run_consolidate` with the `roadmap_state_valkey` fixture and a fresh data folder, which asserts one `roadmap:v1:brain-judged:<repo>:<digest>` key for each judged shortlist and a TTL above 0 on each of them, read with `FakeValkey(server=valkey_server)`; the same run again after the plan file and the progress file are removed, which asserts no judge call for a judged case; a run with `cap_usd=0.05` and `call_cost_usd=0.01` over 12 shortlists with no judge result, which asserts 5 judge calls, `spent_usd` at `pytest.approx(0.05)`, `spend_exceeded` true and `unjudged` 7; and a run with no cap over the same 12 shortlists, which asserts 10 judge calls, `spent_usd` at `pytest.approx(0.10)`, `spend_exceeded` false and `unjudged` 2.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_consolidate.py -k "store or cap"`

- [x] 1.2 Add `judged_key`, `held_judged`, `keep_judged` and `edges_for` to `src/devops_cli/roadmap/consolidate.py`, with `tier`, `cap_usd` and `call_cost_usd` on `run_consolidate`, `spent_usd` and `spend_exceeded` on `_ConsolidateState` and on `Plan`, the store read in `_obtain_judged`, and the store write after it, as decisions 2, 3 and 5 of design.md write them. Add `DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD` to `src/devops_cli/config/defaults.py` and its row of class `kept` to the table of `tests/roadmap/test_roadmap_limit_classes.py`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_consolidate.py tests/roadmap/test_roadmap_limit_classes.py`

- [x] 1.3 Make `consolidate_cmd` pass `tier=roadmap_state_tier()` to the job and build its edges with `edges_for` in `src/devops_cli/commands/roadmap_jobs.py`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_consolidate_cmd.py`

## 2. The daily run judges the shortlists and counts the rest

- [x] 2.1 Write the failing tests in `tests/commands/test_roadmap_brain.py`, named `test_daily_judges_ten_shortlists_and_counts_the_rest`, `test_a_second_daily_run_judges_the_rest_only`, `test_the_daily_ceiling_stops_the_judge`, `test_the_mode_gate_makes_no_judge_call` and `test_a_run_by_hand_reads_the_daily_judgements`, with the `roadmap_store` and `roadmap_state_valkey` fixtures, `brain_upkeep.open_brain_tiers` patched to that tier, `consolidate.edges_for` patched to `Edges` with a scripted judge of the form of `Judge` in `tests/roadmap/test_roadmap_consolidate.py:94-103`, an `embed` of `deterministic_embedding` and a fake source, `DEVOPS_CLI_ROADMAP_BRAIN_MODE=on` and 24 open items in 12 pairs whose two bodies are the same: `devops roadmap brain daily --repo example/roadmap --confirm`, which asserts at most 10 judge calls, the `unjudged` field of the run record of the consolidate task at `2`, and exit 0; the same run again after the plan file and the progress file are removed, which asserts judge calls for the 2 shortlists with no judge result only and `unjudged` at `0`; the same run with `roadmap.brain.daily_cap_usd` at 0.05 USD, which asserts at most 5 judge calls, `unjudged` at `7` and result `partial`; the same run with no `--confirm`, and the same run with `--confirm` and `DEVOPS_CLI_ROADMAP_BRAIN_MODE=plan`, which each assert 0 judge calls and no `brain-judged` key; and a run of `devops roadmap consolidate --repo example/roadmap` after the daily run, which asserts no judge call for a case that the daily run judged.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py -k "judges or second or ceiling or mode or hand"`

- [x] 2.2 Add `unjudged: int | None = None` to `write_run_record` in `src/devops_cli/roadmap/brain_audit.py`, which writes the field when it is not None.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py -k judges`

- [x] 2.3 Rewrite `brain_upkeep.run_consolidate` as the wrapper of `consolidate.run_consolidate` in `src/devops_cli/roadmap/brain_upkeep.py`, with `store` and `edges` as keyword arguments with no default and the `ValidationError` of mode `on` when one of them is None, give `run_daily` the `consolidate_store` and `edges` parameters and pass them to the step as `store` and `edges`, and delete `_judge_unjudged_shortlists` with its `shortlists` and `judge_fn` parameters and the `unjudged` list of the wrapper, as decisions 1 and 5 of design.md write them. Then rewrite the four tests of `tests/roadmap/test_roadmap_brain_daily.py` that call the step to the new seams, keeping the subject of each: the daily ceiling (`test_hard_daily_usd_ceiling_refused_above_default_and_stops_at_ceiling`) and the rules and the absent due marks (`test_consolidate_rules_bounds_judge_and_no_due_marks`), which pass a shortlist mapping and a judge today, and the SIGTERM, exit 75 and audit recovery (`test_crash_recovery_sigterm_exit_0_valkey_refused_exit_75_audit_and_metrics`) and the modes and bounds (`test_consolidate_and_evaluate_modes_and_bounds`), which call the step with no store and no edges. Delete only the cases that assert the shortlist mapping loop. Add one case that asserts the `ValidationError` of a run in mode `on` with no store.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_brain_daily.py tests/commands/test_roadmap_brain.py`

- [x] 2.4 Read the mode of `roadmap.brain.mode` behind `--confirm` in `_execute_brain_task`, and build the store with `get_roadmap_store` and the edges with `consolidate.edges_for` for the tasks `daily` and `consolidate` when the mode is `on`, and give None in the other modes, as decisions 4 and 5 of design.md write them. Give the store to `run_daily` as `consolidate_store`, not as `store`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py`

- [x] 2.5 Regenerate the generated documentation of the changed command.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 3. The brain-daily pod reaches its stores

- [x] 3.1 Add `--repo dan-petty/devops-cli` and `--confirm` to the args, the label `valkey-client: "true"` to `podMetadata.labels` and to the labels of the template, and the three env entries of the Service pod to `k8s/devops/workflowtemplate-roadmap-brain.yaml`, and update its header comment. Change the comment above `roadmap.state` in `k8s/devops/configmap.yaml` to name the pod of `roadmap-brain` as a second client, with no change to a setting.
  Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
  Verification: `$ ! git grep -n "Only the Service pod has" k8s/devops/configmap.yaml`
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py -k without_repo` (a run with no `--repo` outside a checkout exits 1, so the template must pass it)

- [x] 3.2 Add `k8s/devops/networkpolicy-roadmap-brain.yaml` with the egress rule of design.md decision 7, and list it in `k8s/devops/kustomization.yaml`.
  Verification: `$ uv run devops k8s lint k8s/devops && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 4. The documents name the schedule, the daily step and the client pods

- [x] 4.1 Change `docs/roadmap/jobs.md:15` to name the schedule of `brain-daily` only.
  Verification: `$ ! git grep -n "due_jobs. names repair or consolidate" docs/roadmap/jobs.md`

- [x] 4.2 Change the plan-memory bullet of `docs/roadmap/consolidate.md:45-46` to name the judgement store of `valkey-roadmap` and its TTL, and the paragraph at `:75-76` to name the daily step of `brain-daily` in place of the plan of #4687.
  Verification: `$ ! git grep -n "plans a daily consolidate step" docs/roadmap/consolidate.md`

- [x] 4.3 Change `docs/CLUSTER.md:340` ("The roadmap Service pod is its one client"), `:345` ("No other pod has the password") and `:346` ("and no other pod has it") to name the pod of `roadmap-brain` as a second client, its password of the user `brain`, and `roadmap-brain-egress` as its egress policy. Change the sentence "The roadmap Service pod is the one client" of `k8s/README.md` (section valkey-roadmap) in the same way.
  Verification: `$ ! git grep -n -e "and no other pod has it" -e "Service pod is its one client" -e "No other pod has the password" docs/CLUSTER.md && ! git grep -n "Service pod is the one client" k8s/README.md`

- [x] 4.4 Add the dated `Fact out of date` line for the `due_jobs` sentence of section Derived insights at the end of the Status History of `docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md`.
  Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py && uv run devops docs check`

## 5. The whole change passes the checks of the repository

- [x] 5.1 Run the checks that the repository runs over every file, and the tests of the packages that the change touches.
  Verification: `$ make lint`
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py tests/commands/test_roadmap_consolidate_cmd.py tests/roadmap/test_roadmap_brain_daily.py tests/roadmap/test_roadmap_consolidate.py tests/roadmap/test_roadmap_limit_classes.py tests/invariants/test_adr_records.py`

## Workflow follow-up

- Pending a person: merge the pull request, so that Argo CD syncs the WorkflowTemplate and the egress policy from `main`.
- Pending a person: take the release steps, which publish the image that the `roadmap-brain` pod pulls.
- Done by an agent on 2026-12-08, with no log cause: the Loki log of `{service_name="roadmap-brain"}` and the trace of the run of 2026-12-08 hold only `Command 'devops roadmap brain daily' failed with exit code 1`, after 0.09 s, with no message. The Workflow events show `main: Error (exit code 1)` and `retryStrategy.expression evaluated to false`, so the run did not retry. The CronWorkflow records 3 failed runs and 0 succeeded. The cause that the log does not show is confirmed by the code and by a run: the template passed no `--repo`, the pod holds no checkout, and the command exits 1 with `Cannot resolve the repository` before it opens a store (`devops roadmap brain daily --confirm` in a folder with no checkout does the same). The manifests give further requirements: the template held no label `valkey-client: "true"`, no password of a `valkey-roadmap` user and no GitHub App key, and the policy `valkey-ingress-roadmap` admits only the labelled pods. The first scheduled run after the merge and the release shows if the change is enough.
- Pending an agent: after the release, run `argo submit -n devops --from cronwf/brain-daily` with `roadmap.brain.mode` at `plan`, then `argo get -n devops @latest` and `uv run devops k8s logs -n devops -q '{service_name="roadmap-brain"}' --since 1h --limit 200`, and post one comment on the issue that names the Workflow, its `Succeeded` phase and the absence of a Valkey or GitHub authentication or connection error in its log; a second agent checks the result.
- Pending a person: after the cluster drill of #4687 passes, merge the pull request that sets `roadmap.brain.mode: "on"` in `k8s/devops/configmap.yaml`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change alters paths under `src/`.
