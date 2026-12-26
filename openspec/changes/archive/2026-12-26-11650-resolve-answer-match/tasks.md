# Tasks

## 1. The match judge and its planted pairs

- [x] 1.1 Add the failing tests of the match judge: the four planted pairs and their verdicts, a judge with one verdict for all texts, the texts that the judge gets, its spend record, the cap before each request, a request that reached no server, and a reply with no verdict
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_resolve_match.py`
- [x] 1.2 Add `request_capabilities` to `src/devops_cli/ai/client/factory.py`, the rubric `src/devops_cli/ai/tasks/roadmap_resolve_match.md`, and `judge_match`, `PLANTED_PAIRS` and `wrong_planted_pairs` in `src/devops_cli/roadmap/resolve_match.py`
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_resolve_match.py tests/ai/client`

## 2. The match rule and the score file

- [x] 2.1 Add the failing tests of the scorer: more detail, another class and another file match; another fact, and a quote that the base commit does not hold, miss; a wrong planted pair stops the run and writes no score; a replay compares the texts and asks no judge; the score file holds the text, the class, the sources and the reason
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_resolve_eval.py tests/commands/test_roadmap_eval_resolve.py tests/ai/test_one_model_many_event_loops.py`
- [x] 2.2 Compare the answers with the match judge in `src/devops_cli/roadmap/resolve_eval.py`; add `GoldCaseResult` and `GoldCaseSource` to `src/devops_cli/roadmap/resolve_measure.py`; delete the comparison of the class and the file, the result `WRONG_SOURCE`, and the call of the challenger for the match
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_resolve_eval.py tests/commands/test_roadmap_eval_resolve.py tests/ai/test_one_model_many_event_loops.py`

## 3. The four gold cases

- [x] 3.1 Give `ans_8570_6_k_tool`, `ans_8540_12_k_tool`, `ans_8476_7_k_rec` and `ans_8648_1_k_bp` an answer and a source that the tree at their `base_commit` holds, and keep 58 answer cases
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_resolve_eval.py -k "gold_set or gold_sources"`

## 4. Documents

- [x] 4.1 Regenerate the command reference and check the documents
  - Verification: `$ uv run devops docs generate` then `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that ships this change, and no earlier than the next day, run `devops roadmap eval resolve` one time. Post the score, the spend and the classes of the missed cases on #4780. Below 52 of 58, `roadmap.resolve.mode` stays `plan`. At the bar, #4780 decides the switch, and a score that goes into `src/devops_cli/roadmap/gold_score.json` leaves `cases` out.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
