## 1. Fixtures

- [x] 1.1 Check in `evalset.json` (62 study queries + 16 `code_behaviour` queries pinned to `92087179`) and `b0.json`, `b0prod.json`, `b2.json` with embedded `chunks` maps and zero private data.

## 2. Scorer and Runner

- [x] 2.1 Implement `src/devops_cli/ai/benchmark/retrieval_eval.py` with `pytrec_eval` and `scipy.stats` paired comparisons.
- [x] 2.2 Implement `src/devops_cli/ai/benchmark/retrieval_eval_runner.py` with temporary Qdrant collection cleanup and cache reuse.
- [x] 2.3 Verify unit tests, 98.8% coverage, ruff, mypy, and deptry.

## 3. Live Paired Runs

- [x] 3.1 Generate and check in live runs at `main` (`run_main.json`) and `3665d88e4^` (`run_pre_rrf.json`), compare in the PR body, and file an issue for the `exact_identifier` regression (`-0.0818`).
- [x] 3.2 Generate and check in the `#5954` chunker-before live run (`run_chunker_before.json` at `3a13aba21^`) and offline comparison test confirming `exact_identifier` nDCG@10 rose (`+0.1855`).
