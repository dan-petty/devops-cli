# Proposal: #10244

## Why
`search_brain` gives the digest facts, the RAG docs passages, the brain index entries and the checkout hits in a fixed order (#10244). It ranks no docs passage against an index entry, so the hit that answers a question can sit behind weak ones.

## What Changes
- `search_brain` sends the top 25 docs passages and the top 25 index entries to the gateway `/v1/rerank` route in one call and gives the first 10 as one list, the limit of the digest and checkout lists. Each record keeps its `source`.
- With no rerank route, or when the call fails, reciprocal rank fusion merges the two lists, and the client logs one warning.
- The docs source now asks for 25 passages, not `ai.rag.top_k`, to fill the pool that the cross-encoder ranks.
- The digest facts stay first and the checkout hits stay last.
- `devops brain search --dry-run` also names the rerank request.

## Capabilities
- `project-brain/service`: the one ranked list, its fallback, and the number of docs passages.
- `rag-gateway-reranker`: a copy of the retriever that gives the fused order with no rerank call.

## Impact
- `devops brain search` and the `brain_search` tool give at most 10 ranked records: up to 10 docs passages with their full text, and up to 10 index entries, not each entry that matches.
- The order depends on the gateway route `/v1/rerank`. Until the gateway serves the model of `ai.rag.rerank_model`, each search uses the fusion order. `dan-petty/homelab#283` adds the route.
- Rollback: `git revert`.

## Feasibility
- Premise of the fixed order: `search_brain` in `src/devops_cli/roadmap/brain_service.py` concatenated the four tuples on `origin/main` at a0f69635e.
- Live gateway, probe of 2026-12-16 with public text: `POST /v1/rerank` with `Alibaba-NLP/gte-reranker-modernbert-base` gives HTTP 400 "Invalid model name". `GET /v1/models` lists no rerank model, `/model/info` holds no entry of mode `rerank`, and namespace `llm` runs no TEI workload. `dan-petty/homelab#283` is open, and its plan names `bge-reranker-v2-m3`, not the model of ADR 0073.
- The change can still be built as written: the item names the fallback, and tests give the route with an HTTP fake.
- The change fits one pull request.

## Existing Tool Considered
- Rerank: the gateway route of LiteLLM through `GatewayReranker` (#4972). No second client.
- Fusion: `qdrant_client.hybrid.fusion.reciprocal_rank_fusion` of the pinned `qdrant-client`. No ranking code of the project.
- The change deletes no internal code.
