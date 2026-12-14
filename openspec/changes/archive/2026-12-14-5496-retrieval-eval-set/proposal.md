# Change: Retrieval Eval Set and Paired Run Comparison

## Why

The repository lacked an end-to-end retrieval eval set and paired statistical scorer to measure embedding, chunker, and fusion changes through production seams.

## What Changes

- Check in `tests/fixtures/kb_gold_set/evalset.json` pinned to corpus commit `92087179` with the 62 study queries (24 `issue_fix`, 18 `census_question`, 20 `exact_identifier`) and 16 `code_behaviour` questions.
- Check in self-contained study run fixtures `b0.json`, `b0prod.json`, and `b2.json` with embedded `chunks` maps (without checking in `chunks.jsonl`).
- Add `src/devops_cli/ai/benchmark/retrieval_eval.py` computing file-level recall@5, recall@10, MRR@10, and nDCG@10 with `pytrec_eval`, and paired comparisons with `scipy.stats.bootstrap(paired=True, n_resamples=10000, rng=42)` and `scipy.stats.permutation_test(permutation_type="samples", n_resamples=10000, rng=42)`.
- Add `src/devops_cli/ai/benchmark/retrieval_eval_runner.py` indexing the pinned corpus into a temporary Qdrant collection (deleted in `finally`) via `EmbeddingsEngine` with disk cache reuse, `SemanticRetriever`, and a rerank seam.
- Check in the two live production query runs (`main` and `3665d88e4^`) and compare them in the pull request body.

## Impact

- Affected specs: `retrieval-eval-set` (new).
- Affected code: `src/devops_cli/ai/benchmark/retrieval_eval.py`, `src/devops_cli/ai/benchmark/retrieval_eval_runner.py`.
- Affected tests and fixtures: `tests/ai/benchmark/test_retrieval_eval.py`, `tests/fixtures/kb_gold_set/{evalset,b0,b0prod,b2,run_main,run_pre_rrf}.json`.
