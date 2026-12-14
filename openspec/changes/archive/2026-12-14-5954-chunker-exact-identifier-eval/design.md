## Context

Both arms run the identical `main` (`7046a9030`) RAG query path, pinned corpus (`92087179`), eval set (`evalset.json`), embeddings (`qwen3-embedding:0.6b`), and Qdrant collection settings, differing only in `src/devops_cli/ai/rag/chunker.py` (`3a13aba21^` vs `main`).

## Decisions

- **Reuse `run_main.json` as the "after" arm**: No commit modified `chunker.py` after `3a13aba21`, so `run_main.json` at `7046a9030` is an exact "after" arm.
- **No regression issue needed**: `exact_identifier` nDCG@10 rose by `+0.1855` (`95% CI [+0.0835, +0.2946]`, `p = 0.0028`).
