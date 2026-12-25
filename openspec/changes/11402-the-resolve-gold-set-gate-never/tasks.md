# Tasks

## 1. The live gold set, its score and the gate

- [ ] 1.1 Add the failing tests: `devops roadmap eval resolve` without `--replay` calls the injected live answerer for each of the 58 answer cases with the `base_commit` and the title and body of the item of the case; one wrong answer gives 57 of 58 and fails the bar; a spend that reaches `roadmap.resolve.run_cap_usd` stops the run before the next case and prints the spend; a replay run and a live run each write their mode, model, version, time and spend; the gate refuses a score marked `replay` and a score with no provenance; the gold set holds a title and a body for each of the 58 items it names, and a gold set with an item whose body is empty loads and passes an empty body to the answer step
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_eval.py tests/commands/test_roadmap_eval_resolve.py tests/roadmap/test_roadmap_resolve_answer.py`
- [ ] 1.2 Add `GoldItem` with `title` and `body`, add `items: dict[int, GoldItem]` to `GoldSet` and require an item for each case item number, and record the 58 item titles and bodies in `tests/fixtures/roadmap_eval/resolve/gold_answers.json` from `uv run devops gh api repos/dan-petty/devops-cli/issues/<number> --jq '{title: .title, body: (.body // "")}'`; record a `null` issue body as `""`; give the gold-set case its item title and body in `evaluate_gold_set`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_eval.py`
- [ ] 1.3 Add `GoldScoreProvenance` and `provenance` to `GoldScore` in `src/devops_cli/roadmap/resolve_measure.py`, add the refusal messages to `src/devops_cli/lang/en/messages.py`, and refuse in `gold_gate_problem` a score whose provenance is absent, whose mode is not `live`, or whose model, version or time is empty; update the tests of `gold_gate_problem` and `live_run_problem` in `tests/roadmap/test_roadmap_resolve_answer.py` and the docstring of the module
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_resolve_eval.py`
- [ ] 1.4 Add `live_answerer` to `src/devops_cli/roadmap/resolve_eval.py` and give `evaluate_gold_set` its `answerer_factory`; without `--replay` and with no answerer, build one `SpendCap` of `roadmap.resolve.run_cap_usd` and one `AgentAnswerer` of the task `refine` for each case at `case.base_commit`; catch `SpendCapReachedError` in the case task, stop the later cases, add `spend_usd`, `stopped` and `cases_run` to `GoldEvalReport`, and print the mode, model, version, time and spend in `render_resolve_score`; delete the `ReplayAnswerer` fallback at `resolve_eval.py:209-212`, keep `ReplayAnswerer` for `--replay`, and update the help text of `--replay` in `src/devops_cli/lang/en/help.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_eval.py tests/commands/test_roadmap_eval_resolve.py`
- [ ] 1.5 Rewrite `src/devops_cli/roadmap/gold_score.json` as the record of the replay run that made it: `mode` `replay`, no model, the version of the release, the time of the rewrite and `spend_usd` `0.0`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_answer.py -k live_run`

## 2. The plan of the publish phase

- [ ] 2.1 Add the failing tests in `tests/roadmap/test_roadmap_resolve_phases.py`: `publish_resolve` in mode `plan` prints the question, the class, the result, the answer and the source ref of an answered item, and prints each question with its class and source when the answer run of the item stopped, with no new write in the store
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_phases.py`
- [ ] 2.2 Add `ResolveItemState` to `ResolveRepoState` of `src/devops_cli/roadmap/resolve_phases.py` and write it in `prepare_resolve`; add `ResolveAnswerEntryInput` and the field `answers` to `ResolveItemResult` and fill it in `agent_resolve` from the `ItemAnswers` of `answer_item`; build the questions and the `ItemAnswers` of each `ResolvedItemPlan` in `publish_resolve` from the state of the item and the entries that name a question of it
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_phases.py`

## 3. Documents

- [ ] 3.1 Regenerate the command reference and check the documents
  - Verification: `$ uv run devops docs generate` then `$ uv run devops docs check`

## Workflow follow-up

- The write of a live score into `src/devops_cli/roadmap/gold_score.json` and the switch of `roadmap.resolve.mode` to `"on"` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` are work of #11433 (open): after the release, one live run of the gold set at the bar, or the failure classes below it.
- Pending an agent: after the merge, run `uv run python -c "from devops_cli.roadmap.resolve_measure import live_run_problem; print(live_run_problem())"` in the checkout root and post its line in one comment on #11402. The line names the replay mode of the packaged score, so the gate refuses mode `on` with the packaged score of the merged tree.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
