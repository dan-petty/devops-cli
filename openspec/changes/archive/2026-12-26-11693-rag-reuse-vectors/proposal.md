# Proposal: #11693

## Why

Issue #11693 reports that a new version of the chunker makes each run embed every chunk of every file again, also a chunk whose text did not change. The collection holds 208,833 chunks, so each new version costs about 6,530 embedding requests, or at least 110 minutes at the limit of 60 requests a minute. The other repositories wait during that time.

## What Changes

- Each new point holds a `vector_key`: the digest of the service that answers, the model name and the text that the request sends, with the prompt of the model. For a direct Ollama request it also holds the context length.
- Before a run embeds a batch, it reads the vectors of the same project and files from Qdrant by this key. It embeds only the chunks whose key the store does not hold.
- Each point is still written whole. Only the vector can come from the store, and each payload field comes from the new chunk.
- A point with no `vector_key` gives no vector. So the first run after the release embeds each chunk once.
- The Valkey tier and the disk tier of the embedding cache use the same rule for the service: with `ai.gateway_enabled`, a vector belongs to the gateway and not to the configured provider.

The payload of a point and the count of the embedding requests are observable, so the change carries a delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-index`: the vector key of a point, and the reuse of a stored vector.
- `valkey-cache-tier` and `embedding-disk-cache`: the service in the key of a vector.

## Impact

- `src/devops_cli/ai/rag/indexer.py`, `qdrant.py` and `embeddings.py`, their tests, and `docs/cheatsheets/ai_and_rag.md`.
- The first run after the release embeds the whole collection once: about 6,530 requests, one or two passes of 2 hours. #11649 needs that run too, and both are in one release, so it occurs once. A later version of the chunker then costs only the chunks whose text changed.
- An edit that moves the lines of a file embeds only the new text. `CHANGELOG.md` gave 2,710 chunks on 2026-12-26, and each release moves almost all of them.
- The change fits one pull request with #11649 and #11692, and it adds no dependency.

## Feasibility

**Premise verdict:** holds

- `_embed_or_skip` in `src/devops_cli/ai/rag/indexer.py` sends the content of each chunk of a file that is not current. The Valkey tier keeps a vector for 7 days (`DEFAULT_VALKEY_EMBEDDING_TTL_SECONDS`), so it misses older text.
- The embedded text is `chunk.content` with the prompt of the model (`_apply_model_prefix`). It holds no path and no breadcrumb.
- A read-only probe of the live collection on 2026-12-26 read the vectors of 25 batches of 128 chunks by file and by a payload key with no index. The median was 0.8 seconds for each batch, and `dan-petty/devops-cli` has 1,401 batches.
- The tests of `tests/ai/rag/test_index_vector_reuse.py` fail without the reuse.

## Existing Tool Considered

The open tool is the Qdrant client: `scroll` with `with_vectors` reads the stored vectors, and the filter selects them. The change adds no cache beside the store. It costs about 2 hours of agent time to build.
