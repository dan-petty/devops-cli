# Design

## Decisions

- Record the entire #4961 retrieval stack in ADR 0073 (`docs/adr/0073-retrieval-stack.md`) with `kind: tool` and plain-text `Interface:`, `Revisit when:`, and `Exit cost:` paragraphs under `## Leaving the Tool`.
- Choose TEI 1.10.1 with `Alibaba-NLP/gte-reranker-modernbert-base` at `f7481e60` (float16) over `BAAI/bge-reranker-v2-m3` (`953dc6f6`) based on the #4968 trial (`+0.1444` vs `+0.1020` NL nDCG@10, `p95 = 131.3 ms` vs `202.2 ms`).
- Defer the `MANIFESTS_BY_STACK` path line until `dan-petty/homelab#283` merges.

## Rejected alternatives

- **Use issue number 4970 as the ADR number:** ADR filenames use the next sequential record number (0073).
- **Adopt `BAAI/bge-reranker-v2-m3`:** Passed the stop test but had lower NL gain and higher latency than `gte-reranker-modernbert-base`.
- **Adopt Infinity, Ollama, or llama.cpp `llama-server`:** Rejected for license/Qwen3/tokenization limits, missing rerank endpoint, and P6000 latency respectively.
