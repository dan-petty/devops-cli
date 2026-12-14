# Design: End-to-End Retrieval Eval and Paired Comparison

## Context

`pytrec_eval` and `scipy` are already direct dependencies in `pyproject.toml`. Embedding `chunks` maps inside each run fixture keeps CI scoring self-contained and offline without checking in the 16.8 MB `chunks.jsonl`.

## Decisions

- Map chunk IDs to file paths in `_deduplicate_files`, keeping each file once at the best rank of its chunks, then evaluate via `pytrec_eval.RelevanceEvaluator` with no hand-written nDCG or MRR functions.
- Compute paired 95% confidence intervals with `scipy.stats.bootstrap(..., paired=True, method="percentile", n_resamples=10000, rng=42)` and two-sided p values with `scipy.stats.permutation_test(..., permutation_type="samples", n_resamples=10000, rng=42)`.
- Isolate live eval runs in a temporary Qdrant collection created per run and deleted in a `finally` block, reusing `EmbeddingDiskCache` across runs.
