# Proposal: #4015

## Why
Two research stores exist on `main`. `devops research ingest` writes curated notices and documents into Qdrant `ResearchStore` (`devops_research`), while `research_lookup` and `research_grep` read and write a separate local SQLite file (`src/devops_cli/roadmap/ask_index.py`). The SQLite index matches only exact question text, leaves ingested pages unread, ignores `roadmap.research.answer_expiry_days`, and contradicts ADR 0028. No command runs `measure_research`, and ADR 0028 still names `ripgrep` even though no code runs `ripgrep`.

## What Changes
- Connect `research_lookup` and `research_grep` (`src/devops_cli/roadmap/ask_tools.py`) to Qdrant `ResearchStore` (`src/devops_cli/ai/research/store.py`) and delete `src/devops_cli/roadmap/ask_index.py` and `tests/roadmap/test_roadmap_ask_index.py`.
- Read `roadmap.research.answer_expiry_days` in `build_research_store`, add `create_collection=False` support so the roadmap Service never tries to create `devops_research`, and match live stored pages in memory with Python `re`.
- Degrade gracefully in `research_lookup` and `research_grep` when no Qdrant key is configured, Qdrant refuses the token (HTTP 401/403), or the collection does not exist.
- Declare `pyjwt==2.15.1` in `pyproject.toml`, add a `QdrantJwtSource` derived secret source in `src/devops_cli/k8s/cluster_secrets.py`, and add Secret `devops/qdrant-research-token` holding an HS256 JWT scoped to `rw` on `devops_research` only.
- Wire `DEVOPS_CLI_QDRANT_API_KEY` on `k8s/devops/roadmap-service/deployment.yaml` from Secret `qdrant-research-token` with `optional: true`, and correct the stale comment in `k8s/devops/networkpolicy-rag-ingest.yaml`.
- Add `devops research measure` in `src/devops_cli/commands/research.py` running `measure_research` over up to 10 `recorded_questions`.
- Write ADR 0066 superseding ADR 0028, update ADR 0028 front matter and `Status History`, move ADR 0028 code/test citations to ADR 0066, and update `docs/roadmap/refine.md`, `docs/roadmap/alternatives.md`, `SECURITY.md`, `k8s/README.md`, and generated docs.

## Capabilities
### Modified Capabilities
- `roadmap-ask-tools`: Store-first lookup and in-memory grep over Qdrant `ResearchStore`, graceful degradation on missing key/token refusal/missing collection, and `devops research measure` CLI command.
- `research-store`: Configurable expiry from `roadmap.research.answer_expiry_days`, non-creating mode for collection-scoped tokens, and live-page payload scrolling.

## Impact
- Runtime code: `src/devops_cli/ai/research/store.py`, `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/roadmap/ask_tools.py`, `src/devops_cli/commands/research.py`, `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/k8s/secret_push.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/config/constants.py`.
- Removed files: `src/devops_cli/roadmap/ask_index.py`, `tests/roadmap/test_roadmap_ask_index.py`.
- Dependencies: direct pin `pyjwt==2.15.1` (already locked in `uv.lock`).
- Manifests & docs: `k8s/devops/roadmap-service/deployment.yaml`, `k8s/devops/networkpolicy-rag-ingest.yaml`, `docs/adr/0066-research-tools-use-qdrant-and-scoped-tokens.md`, `docs/adr/0028-a-research-agent-composes-open-tools-and-a-research-index.md`, `docs/roadmap/refine.md`, `docs/roadmap/alternatives.md`, `SECURITY.md`, `k8s/README.md`, generated reference docs.

## Feasibility
Confirmed against `origin/main`: `ResearchStore` (`src/devops_cli/ai/research/store.py`), `FakeQdrantClient` (`tests/support/fakes/qdrant.py`), `FakeEmbedder` (`tests/support/fakes/embeddings.py`), `measure_research` (`src/devops_cli/roadmap/research_measure.py`), `DerivedSource` (`src/devops_cli/k8s/cluster_secrets.py`), and `pyjwt==2.15.1` in `uv.lock` are all present on `main`. `k8s/devops/networkpolicy.yaml:77-86` already allows TCP 6333 egress to namespace `llm`.

## Existing Tool Considered
Qdrant (`qdrant-client==1.20.0`, Apache-2.0) and `PyJWT` (`pyjwt==2.15.1`, MIT) are already locked and maintained. Qdrant stores one point per `source_url`, supports `expiry` range filters and sweeps, and validates HS256 collection-scoped JWTs. Python `re` handles in-memory line matching because Qdrant has no payload regex filter. No store or crypto library is built from scratch.
