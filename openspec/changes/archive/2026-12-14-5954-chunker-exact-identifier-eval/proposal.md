## Why

#4967 (`3a13aba21`) changed `src/devops_cli/ai/rag/chunker.py` to include module-level statements in chunks and measure line windows in tokens, and required a paired comparison confirming `exact_identifier` nDCG@10 did not fall.

## What Changes

- Check in the live paired "before" run (`tests/fixtures/kb_gold_set/run_chunker_before.json`, differing from `run_main.json` only in `src/devops_cli/ai/rag/chunker.py` from `3a13aba21^`).
- Add an offline comparison test in `tests/ai/benchmark/test_retrieval_eval.py` asserting `exact_identifier` nDCG@10 before (`0.5953`), after (`0.7807`), and mean delta (`+0.1855`, 95% CI `[+0.0835, +0.2946]`, `p = 0.0028`).

## Capabilities

### Modified Capabilities
- `retrieval-eval-set`: Add the `#5954` chunker comparison run fixture and offline paired check.

## Impact

- `tests/fixtures/kb_gold_set/run_chunker_before.json`
- `tests/ai/benchmark/test_retrieval_eval.py`
