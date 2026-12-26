---
status: accepted
date: 2026-12-14
decision-makers: [owner]
issue: 4970
tracker: 4961
kind: tool
body-hash: a31022e71931bfb2a7d5be6755c7652cc49dffb609c97fa439fd74224bd5ab38
---

# Retrieval uses Qdrant hybrid search, Qwen3, and TEI reranking

## Context and Problem Statement

The RAG retrieval path needs strong recall on both exact code identifiers and natural-language questions without adding an unmaintained server or exhausting cluster GPU memory (#4961). Ollama has no rerank endpoint (ollama#3368). Trial #4968 proved on the 62-query project eval set that Qdrant hybrid dense plus BM25 RRF fusion (#4971) lifts nDCG@10 from 0.3926 to 0.5979 (`+0.2053`, p = 0.0002), and adding cross-encoder reranking over the hybrid pool lifts natural-language nDCG@10 further while running cleanly on a shared Ampere GPU.

## Decision Drivers

- Measurable nDCG@10 gain on the 62-query retrieval eval set (`p < 0.05` on natural-language queries).
- Apache-2.0 or permissive open-source license and active upstream maintenance.
- Standard HTTP API behind the LiteLLM gateway so CLI callers stay backend-agnostic.
- Safe VRAM co-residency on the cluster RTX 3090 GPU alongside the 48 GiB chat tier (`ollama-48gib`).

## Considered Options

- **Qdrant hybrid RRF (#4971), Qwen3-Embedding-0.6B on Ollama, and Text Embeddings Inference 1.10.1 with `Alibaba-NLP/gte-reranker-modernbert-base` (rev `f7481e60`, float16) behind LiteLLM `huggingface/` rerank**: chosen.
- **Text Embeddings Inference 1.10.1 with `BAAI/bge-reranker-v2-m3` (rev `953dc6f6`, float16)**: rejected, because `gte-reranker-modernbert-base` gave higher natural-language nDCG@10 (`+0.1444` at p = 0.0004 vs `+0.1020` at p = 0.0165) and lower latency (`p95 = 131.3 ms` vs `202.2 ms` idle) in #4968.
- **Infinity**: rejected, because v3 has a non-permissive license and v2 cannot load Qwen3 and counts characters as tokens.
- **Ollama for reranking**: rejected, because Ollama has no rerank endpoint (ollama#3368).
- **llama.cpp `llama-server`**: rejected, because #4968 measured p95 1,572 to 2,276 ms on a Pascal P6000.
- **Moving Qwen3 embeddings from Ollama to TEI now**: deferred until `dan-petty/homelab#286` deploys the TEI embedding service.

## Decision Outcome

Chosen option: "Qdrant hybrid RRF (#4971), Qwen3-Embedding-0.6B on Ollama, and Text Embeddings Inference 1.10.1 with `Alibaba-NLP/gte-reranker-modernbert-base` (rev `f7481e60`, float16) behind LiteLLM `huggingface/` rerank", because every layer passed the #4968 stop test and RTX 3090 co-residency soak.

1. **Hybrid retrieval (#4971).** Qdrant stores named `dense` vectors and `qdrant/bm25` sparse vectors and fuses candidate pools with Reciprocal Rank Fusion (RRF).
2. **Embedder.** `Qwen3-Embedding-0.6B` (pinned revision `97b0c614`) remains served by Ollama through LiteLLM until `dan-petty/homelab#286` moves embeddings to TEI.
3. **Cross-encoder reranker.** Hugging Face Text Embeddings Inference (TEI) 1.10.1 serves `Alibaba-NLP/gte-reranker-modernbert-base` at revision `f7481e60` in `float16` behind the LiteLLM `huggingface/` rerank provider (`dan-petty/homelab#283`). Float16 matched float32 with Spearman rho >= 0.999994. Trial #4968 also evaluated `BAAI/bge-reranker-v2-m3` at revision `953dc6f6` (`+0.1020` NL nDCG@10, p = 0.0165), which passed the stop test but trailed `gte-reranker-modernbert-base` (`+0.1444`, p = 0.0004).
4. **GPU constraint.** TEI does not support Pascal (cc 6.1) or Volta (cc 7.0) GPUs. The reranker therefore shares an Ampere RTX 3090 GPU with the 48 GiB chat tier (`ollama-48gib`). In the 1-hour Phase F co-residency soak (#4968), 8,786 reranks (`p50 = 195.0 ms`, `p95 = 304.0 ms`) and 1,008 concurrent `qwen3.8:27b` generations completed with 0 errors, 0 OOMs, peak VRAM 17,121 MiB, and minimum free VRAM 7,025 MiB.

### Consequences

- Good, because natural-language nDCG@10 rises `+0.1444` over hybrid RRF with sub-310 ms p95 latency under load.
- Good, because pinning TEI 1.10.1 and Hugging Face commit `f7481e60` makes rollouts reproducible and Apache-2.0 compliant.
- Bad, because TEI requires Ampere or newer GPUs and shares VRAM with the 48 GiB chat tier, requiring GPU memory alerting (`dan-petty/homelab#283`).

### Confirmation

`tests/invariants/test_adr_records.py`, `tests/roadmap/test_roadmap_adr.py`, `uv run devops docs check`, and the paired retrieval evaluation harness in `tests/ai/benchmark/test_retrieval_eval.py` (#5496, #6287) confirm this decision.

## Leaving the Tool

Interface: LiteLLM OpenAI-compatible `/v1/embeddings` and `/v1/rerank` HTTP routes (`huggingface/` provider) plus Qdrant HTTP query API, isolated in `src/devops_cli/ai/rag/` (`query.py`, `indexer.py`, and gateway rerank caller in #4972).

Revisit when: TEI loses upstream maintenance or Ampere GPU support, VRAM co-residency triggers OOM or GPU memory alerts, or a newer Apache-2.0 reranker beats `gte-reranker-modernbert-base` by at least `+0.03` nDCG@10 (`p < 0.05`) on the #5496 eval set.

Exit cost: about 0.15 M tokens and 2 hours to swap the cluster manifest (`dan-petty/homelab#283`), update the LiteLLM `model_list` entry, and supersede this ADR; CLI code changes only if the gateway `/v1/rerank` contract changes.

## More Information

- Tracker: #4961 (retrieval stack), #4968 (TEI GPU trial and soak report), #4971 (Qdrant hybrid RRF), #5496 (retrieval eval set), #6287 (live RRF verification), #4972 (CLI rerank caller).
- Homelab manifests and alerts: `dan-petty/homelab#283` (TEI reranker), `dan-petty/homelab#286` (TEI embeddings).
- Deferred `MANIFESTS_BY_STACK` path update waits on the merge of `dan-petty/homelab#283`.

## Status History

- 2026-12-15: Fact out of date: item 1 names the sparse qdrant/bm25 vector; the collection holds a dense vector and a content text index (#9901).
- 2026-12-26: Fact out of date: `deploy-stack` now names the manifest files of both TEI servers (#7365, #11795).
