# Proposal: #11650

## Why

The gold-set scorer of `devops roadmap eval resolve` fails answers that say the same as the gold answer (#11650). It wants an equal class, an equal file, and no refutation of the answer with the gold answer as its only quote. The live run of 2026-12-25 got 4 of 58. One reader of the 52 saved answers of a second run found 40 answers that say the same as the gold answer, and the scorer counted 4 of them. The prompt of the challenger asks "Does the answer add a claim that no quote holds?", so each correct detail that the gold answer leaves out counts against the answer.

Four gold answers also tell what a change will do, and no tree at their `base_commit` holds that.

The owner chose option A on #11650: compare what the two texts say, permit more detail, keep the source check, and show the class and the file.

## What Changes

- A match judge decides whether a live answer gives the same decision or fact as its gold answer. It is `LLMJudge` of `pydantic-evals` with the rubric `src/devops_cli/ai/tasks/roadmap_resolve_match.md`, on the model of the task `refine`.
- The class and the file of an answer decide no match. The command prints them when they are not the ones of the gold answer. The result `WRONG_SOURCE` goes away.
- The check that each quote is in its source at the `base_commit` stays, and an answer with no such source misses.
- Before the first gold case, the judge must be right on four planted pairs: same, more detail, opposite and other subject. A wrong verdict stops the run with the name of the pair, and the run writes no score.
- The score file holds the text, the class and the sources of each answer, and the reason of the judge.
- `--replay` compares the two texts after each run of spaces becomes one space, and it asks no judge.
- The four gold cases `ans_8570_6_k_tool`, `ans_8540_12_k_tool`, `ans_8476_7_k_rec` and `ans_8648_1_k_bp` get an answer that the tree at their `base_commit` holds. The gold set keeps 58 answer cases.
- The bar stays 52 of 58, and `roadmap.resolve.mode` stays `plan`.

The output and the messages of a devops command change, so the change carries a spec delta on `roadmap-resolve`.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-resolve`: a gold answer matches by what it says, planted pairs test the match judge before a live run, the score file holds the text and the sources of each answer, and each gold answer tells what the tree at its base commit holds.

## Impact

- Source: `src/devops_cli/roadmap/resolve_match.py` (new), `src/devops_cli/roadmap/resolve_eval.py`, `src/devops_cli/roadmap/resolve_measure.py`, `src/devops_cli/ai/client/factory.py`, the rubric `src/devops_cli/ai/tasks/roadmap_resolve_match.md` (new), and the roadmap messages and help of `src/devops_cli/lang/en/`.
- Data: four cases of `tests/fixtures/roadmap_eval/resolve/gold_answers.json`.
- Tests: `tests/roadmap/test_roadmap_resolve_match.py` (new), `tests/roadmap/test_roadmap_resolve_eval.py`, `tests/commands/test_roadmap_eval_resolve.py`, `tests/ai/test_one_model_many_event_loops.py`, and the fake `tests/support/resolve_gold.py`.
- Documentation: `devops docs generate` writes `docs/commands/roadmap.md` from the help of the command.
- Cost of a run: the live run of 2026-12-25 cost 0.21 USD. The judge adds four planted pairs and at most one verdict for each of the 58 answers. On `openrouter/deepseek/deepseek-v4.1-flash-1214`, four pairs cost about 0.0006 USD and 52 verdicts cost 0.014 USD. The cap of 1.00 USD stays.
- Privacy: the score file is in the data directory, which git ignores, and no code sends it to another place. The gold set names items of one public repository only, and the answer step reads only the checkout at the `base_commit`.

## Feasibility

**Premise verdict:** holds

Confirmed on `origin/main` `9a35bac77`:

- `_entry_outcome_label` of `src/devops_cli/roadmap/resolve_eval.py:232-248` compares the class, then the file, then calls `answerer.refutes(entry.answer or "", [case.answer])`.
- `git grep MD043 93ea70f817312b11bb92c103fda7164d117d6e0a -- . ':!openspec/changes'` finds no hook, and the old gold answer of `ans_8476_7_k_rec` named one.
- `uv.lock` holds `pydantic-evals` 2.83.0. `LLMJudge` takes a model object, an input, an output and an expected output (`pydantic_evals/evaluators/common.py:229`).
- The live judge got 20 of 20 verdicts on the planted pairs of this change right in 5 rounds, and 64 of 64 on earlier forms of the pairs in 16 rounds. On the 52 saved answers of the second run of 2026-12-25 and the gold answers of this change, it matched 45 and then 47. Both counts are below 52, and this is no gold run.

## Existing Tool Considered

`pydantic-evals` covers the comparison, as the alternatives check of #11650 records (verdict `in-use`). The change uses its `LLMJudge`. The library has no planted pairs and no check of a quote in its source, so the change adds four pairs and keeps `verify_source`.

The change deletes the comparison of the class and the file, the result `WRONG_SOURCE`, and the use of the challenger as a match judge.
