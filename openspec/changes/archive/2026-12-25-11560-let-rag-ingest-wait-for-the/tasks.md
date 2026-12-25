# Tasks

## 1. The engine of the scheduled ingest waits on the embedding rate limit

Kind: behavior.

- [x] 1.1 Add tests that fail on the base in `tests/ai/rag/test_rag_component_wiring.py` and the new `tests/commands/test_ai_rag_ingest_rate_limit.py`: the engine that the ingest pass resolves has `wait_for_rate_limit` true and the engine that `devops ai rag index` resolves has `wait_for_rate_limit` false; `devops ai rag ingest`, run through the `cli` fixture with `gh_edge` and a scripted `git clone` that writes the files, for a repository of three one-chunk files against a fake gateway that answers HTTP 200 to the dimension probe POST, HTTP 429 with `Retry-After: 60` to the first two embedding POSTs of the batch and HTTP 200 to the third, exits 0, the three batch POSTs each hold the same three texts, `ClockFake` records two waits of 60 s, and the index holds one point for each file
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_rag_component_wiring.py tests/commands/test_ai_rag_ingest_rate_limit.py`
- [x] 1.2 Add the test of the down gateway in `tests/commands/test_ai_rag_ingest_rate_limit.py`: a repository of 100 one-chunk files, `ai.gateway_concurrency.embedding` at 1, a fake gateway that answers HTTP 200 to the dimension probe POST and to the embedding POST of the first batch and HTTP 503 to each later embedding POST of a batch; the command exits 75, the pass sends 7 embedding POSTs of batches, and the index holds the points of the 32 files of the first batch only
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_rag_ingest_rate_limit.py -k down`
- [x] 1.3 Add the read-only property `wait_for_rate_limit` to `EmbeddingsEngine` in `src/devops_cli/ai/rag/embeddings.py`, which returns `self._wait_for_rate_limit`
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_providers.py tests/roadmap/test_brain_service.py`
- [x] 1.4 Add the keyword `wait_for_rate_limit: bool = False` to `resolve_rag_components` in `src/devops_cli/ai/rag/indexer.py` and forward it to `create_embedder`
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_rag_component_wiring.py`
- [x] 1.5 Pass `wait_for_rate_limit=True` at the two builder sites of `src/devops_cli/ai/rag/ingest.py`: `ingest_repository` and `_build_default_indexer`
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_rag_ingest_rate_limit.py tests/ai/rag/test_rag_ingest.py tests/commands/test_rag.py tests/commands/test_ai_rag_commands.py`

## 2. Comments and documents

Kind: other.

- [x] 2.1 Update the comment on the batch attempts in `src/devops_cli/ai/rag/indexer.py:71-78` and the comment on the wait setting in `src/devops_cli/ai/rag/embeddings.py:511-513`: the scheduled ingest asks for the wait on the gateway embedding request limit, and manual `devops ai rag index` keeps the default of no wait
  - Verification: `$ uv run pre-commit run ruff-check --all-files`
- [x] 2.2 Update the `RagIngestBehind` row of the Alerting table in `k8s/README.md` and the paragraph of **RAG ingest (`rag-ingest`)** there: a pass that meets the gateway embedding request limit waits the `Retry-After` delay and embeds the batch in the same pass, so the alert means a pass that did not reach a repository in two schedule periods
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/commands/test_ai_rag_ingest_rate_limit.py tests/ai/rag/test_rag_component_wiring.py` on `main` and post one comment on #11560 with the number of tests that passed.
- The `Request limit` section of `k8s/README.md` in dan-petty/homelab says that an index run does not wait; it changes after the release, and the body of #11560 names dan-petty/homelab#2326 for that edit, which this repository cannot read.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
