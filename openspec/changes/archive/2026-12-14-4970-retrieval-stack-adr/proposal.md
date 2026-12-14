# Proposal: #4970

## Why

Tracker #4961 requires an architecture decision record capturing the full RAG retrieval stack after the #4968 TEI GPU trial passed its stop test and 1-hour RTX 3090 co-residency soak.

## What Changes

- Add MADR 4 record `docs/adr/0073-retrieval-stack.md` (`issue: 4970`, `tracker: 4961`, `kind: tool`, `decision-makers: [owner]`, `status: accepted`, `body-hash`) covering Qdrant hybrid RRF (#4971), `Qwen3-Embedding-0.6B` on Ollama, Hugging Face TEI 1.10.1 with `Alibaba-NLP/gte-reranker-modernbert-base` (`f7481e60`, float16), the `BAAI/bge-reranker-v2-m3` (`953dc6f6`) trial results, rejected alternatives (Infinity, Ollama, llama.cpp `llama-server`), GPU limits, and `Leaving the Tool`.
- Regenerate `docs/adr/README.md` with ADR 0073 and update the ADR count/token comment on `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` in `src/devops_cli/config/constants.py`.

## Capabilities

- Architecture decision record catalog (`docs/adr/`).

## Impact

- Adds ADR 0073 and updates `docs/adr/README.md` and the token-headroom comment in `src/devops_cli/config/constants.py`.
- `MANIFESTS_BY_STACK` path update remains deferred to a separate follow-up issue once `dan-petty/homelab#283` merges.

## Feasibility

- Confirmed #4968 closed with passing stop test and Phase F soak report on #4961.
- Confirmed ADR 0073 is the next free number on `origin/main` and no other ADR pull request is open.

## Existing Tool Considered

Hugging Face Text Embeddings Inference 1.10.1 (Apache-2.0, verdict `in-use`) with `Alibaba-NLP/gte-reranker-modernbert-base` (Apache-2.0) behind the LiteLLM `huggingface/` rerank provider. This change adds only the ADR text, index row, and token-budget comment (estimated 0.10M tokens and 1 hour).
