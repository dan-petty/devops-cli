## ADDED Requirements

### Requirement: Chunker change exact_identifier paired comparison
The repository SHALL check in `tests/fixtures/kb_gold_set/run_chunker_before.json` (`3a13aba21^` chunker on the `main` query path) beside `run_main.json`, and an offline test SHALL verify the `exact_identifier` nDCG@10 of both arms and their paired mean delta within 0.001.

#### Scenario: Offline chunker comparison confirms exact_identifier did not fall
- **WHEN** `tests/ai/benchmark/test_retrieval_eval.py` scores `run_chunker_before.json` and `run_main.json` on the 62 study queries with no network access
- **THEN** `exact_identifier` nDCG@10 is `0.5953` before, `0.7807` after, and the mean delta is `+0.1855` (`95% CI [+0.0835, +0.2946]`, `p < 0.01`)
