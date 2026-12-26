# Tasks

## 1. The live gold set, its score and the gate

- [x] 1.1 Add the failing tests: `devops roadmap eval resolve` without `--replay` calls the live answerer for each of the 58 answer cases and the 10 owner cases with the title and body of the item of the case; one wrong answer gives 57 of 58 and passes the bar, and 7 wrong answers give 51 of 58 and fail it; a spend that reaches the cap of the gold run stops the run before the next case and prints the spend; a replay run and a live run each write their mode, model, version, time and spend; the real answer step of a case reads its base commit
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_eval_resolve.py tests/roadmap/test_roadmap_resolve_eval.py`
- [x] 1.2 Add `GoldItem` with `title` and `body`, add `items: dict[int, GoldItem]` to `GoldSet` and require an item for each case item number; record the 58 titles and bodies in `tests/fixtures/roadmap_eval/resolve/gold_answers.json`, with the job record and the refine block taken out and each text passed through `redact_text`; add the test that no body holds the answer of its case, a refine block or a job record
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_eval.py -k "gold_set or body"`
- [x] 1.3 Add `live_answerers`, `CONST_ROADMAP_RESOLVE_GOLD_RUN_CAP_USD` and the run of the cases to `src/devops_cli/roadmap/resolve_eval.py`; delete the replay fallback and the parameter `answerer`; use `OfflineSources` of `src/devops_cli/roadmap/resolve_phases.py` as the reader; compare the class, the file of the source and, with `refutes`, the content of the answer; count an owner case with no result as `owner_failed`; print the way the score was made, each miss and the refusal of the gate; update the help of the command in `src/devops_cli/lang/en/help.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_eval.py tests/commands/test_roadmap_eval_resolve.py`
- [x] 1.4 Add `GoldScoreProvenance`, `provenance` and `owner_failed` to `GoldScore` in `src/devops_cli/roadmap/resolve_measure.py`, add the refusal messages to `src/devops_cli/lang/en/messages.py`, and refuse in `gold_gate_problem` a replay score, a score that lacks a mark, a score of another model than the configured model of the task `refine`, and a score with an owner case that has no result; write `src/devops_cli/roadmap/gold_score.json` from the output of a replay run; update the tests of the gate, and give the live run of `tests/roadmap/test_roadmap_resolve.py` an open gate
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_resolve.py`

## 2. The plan of the publish phase

- [x] 2.1 Add the failing tests in `tests/roadmap/test_roadmap_resolve_phases.py`: `publish_resolve` in mode `plan` prints the question, the class, the result, the answer and the source ref of an answered item; it names an item whose answer run stopped and prints its questions with their class and source; it drops an entry that names no question of the private state; each run makes no write in the store
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_phases.py`
- [x] 2.2 Add `ResolveItemState` to `ResolveRepoState` of `src/devops_cli/roadmap/resolve_phases.py` and write it in `prepare_resolve`; add `ResolveAnswerEntryInput` and the field `answers` to `ResolveItemResult` and fill it in `agent_resolve` from the `ItemAnswers` of `answer_item`; build each `ResolvedItemPlan` in `publish_resolve` from the state of the item and the entries that name a question of it; name a stopped answer run in `render_resolve_plan`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_phases.py`

## 3. Documents

- [x] 3.1 Regenerate the command reference and check the documents
  - Verification: `$ uv run devops docs generate` then `$ uv run devops docs check`

## Workflow follow-up

- The first live run of the gold set, the write of its score into `src/devops_cli/roadmap/gold_score.json` and the switch of `roadmap.resolve.mode` to `"on"` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` are work of #11433 (open): after the release, one live run of the gold set at the bar, or the failure classes below it.
- Pending an agent: after the merge, run `uv run python -c "from devops_cli.roadmap.resolve_measure import live_run_problem; print(live_run_problem())"` in the checkout root and post its line in one comment on #11402. The line names the replay mode of the packaged score, so the gate refuses mode `on` with the packaged score of the merged tree.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
