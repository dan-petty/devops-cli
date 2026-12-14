# retrieval-eval-set Specification

## Purpose

Defines the pinned 78-query retrieval evaluation set, self-contained run fixtures, `pytrec_eval` file-level scoring, SciPy paired bootstrap and permutation comparison, and temporary-collection evaluation runner for RAG retrieval changes.

## Requirements

### Requirement: Pinned retrieval eval set and study fixtures
The repository SHALL check in `tests/fixtures/kb_gold_set/evalset.json` pinned to corpus commit `92087179` with 24 `issue_fix`, 18 `census_question`, 20 `exact_identifier`, and at least 15 `code_behaviour` queries, plus self-contained `b0.json`, `b0prod.json`, and `b2.json` run fixtures with embedded `chunks` maps.

#### Scenario: Eval set and study fixtures load and validate offline
- **WHEN** tests load `evalset.json`, `b0.json`, `b0prod.json`, and `b2.json` with network sockets blocked
- **THEN** `evalset.json` holds commit `92087179` and all four kinds with integer grades, each run holds at most 100 hits per query (30 for `b0prod.json`), and B0, B0prod, and B2 score 0.386, 0.393, and 0.567 nDCG@10 within 0.001

### Requirement: File-level pytrec_eval scoring and SciPy paired comparison
`retrieval_eval.py` SHALL compute file-level recall@5, recall@10, MRR@10, and nDCG@10 with `pytrec_eval` for `all`, `natural_language`, and each query kind with no hand-written nDCG or MRR function, and SHALL compare two runs with `scipy.stats.bootstrap(paired=True, n_resamples=10000, rng=42)` and `scipy.stats.permutation_test(permutation_type="samples", n_resamples=10000, rng=42)`.

#### Scenario: Paired comparison of B2 against B0
- **WHEN** a test compares `b0.json` and `b2.json` with `compare_retrieval_runs`
- **THEN** the B2-minus-B0 nDCG@10 delta is +0.181 within 0.001 with lower 95% confidence bound above 0 and exact pinned SciPy arguments

### Requirement: Temporary Qdrant eval runner through production seams
`retrieval_eval_runner.py` SHALL build a temporary Qdrant collection through `EmbeddingsEngine` with cache reuse, query through `SemanticRetriever` and the rerank seam, write a self-contained run file, and delete the temporary collection in a `finally` block.

#### Scenario: Temporary collection cleanup and cache reuse
- **WHEN** a test runs `run_retrieval_eval` twice against `FakeQdrantClient` with an `EmbeddingDiskCache`
- **THEN** both runs delete their temporary collection, call all three production seams, and the second run makes zero new embedding requests

### Requirement: Chunker change exact_identifier paired comparison
The repository SHALL check in `tests/fixtures/kb_gold_set/run_chunker_before.json` (`3a13aba21^` chunker on the `main` query path) beside `run_main.json`, and an offline test SHALL verify the `exact_identifier` nDCG@10 of both arms and their paired mean delta within 0.001.

#### Scenario: Offline chunker comparison confirms exact_identifier did not fall
- **WHEN** `tests/ai/benchmark/test_retrieval_eval.py` scores `run_chunker_before.json` and `run_main.json` on the 62 study queries with no network access
- **THEN** `exact_identifier` nDCG@10 is `0.5953` before, `0.7807` after, and the mean delta is `+0.1855` (`95% CI [+0.0835, +0.2946]`, `p < 0.01`)

### Requirement: Retrieval eval tests import SciPy lazily
`tests/ai/benchmark/test_retrieval_eval.py` SHALL import `scipy` inside test functions rather than at module level so repo-wide `ruff check` (`TID253`) passes.

#### Scenario: Ruff check passes on retrieval eval tests
- **WHEN** `uv run ruff check` runs on the repository
- **THEN** it exits 0 with no `banned-module-level-imports` error in `tests/ai/benchmark/test_retrieval_eval.py`
