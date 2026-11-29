# Proposal: #4921

## Why

The RAG point payload (`src/devops_cli/ai/rag/indexer.py`) carries no commit SHA and no document class, so retrieved hits cannot form ADR 0025 citations, records under `openspec/changes/`, `docs/agent/archive/`, or test fixtures cannot be filtered out by default, and superseded ADRs appear current. In addition, directory traversal skips hidden folders including `.agents/skills/`, and bundled knowledge base indexing writes the knowledge base into Qdrant a second time alongside the repository tree copy (#3917).

## What Changes

- Record `commit`, `doc_class`, `generated_from`, `adr_status`, and `default_excluded` provenance fields on indexed RAG chunks (`src/devops_cli/ai/rag/models.py`, `src/devops_cli/ai/rag/indexer.py`, `src/devops_cli/ai/rag/ingest.py`) and declare Qdrant payload indexes (`CONST_RAG_PAYLOAD_INDEXES`).
- Print `commit`, `doc_class`, `generated_from`, and `adr_status` in `SemanticRetriever.retrieve_context` and exclude `default_excluded: true` points in `_build_rag_filter_payload` by default (`src/devops_cli/ai/rag/retriever.py`).
- Explicitly include `.agents/skills/**/SKILL.md` in `WorkspaceIndexer.collect_files` and `_is_indexable_file` while keeping other hidden directories excluded.
- Remove bundled knowledge base indexing from `_collect_all_indexing_files`, `_resolve_indexing_target_metadata`, `WorkspaceIndexer.index_knowledge_base`, and `kb_sync.ensure_knowledge_base_ready` so knowledge base documents exist only under the repository tree-copy project (#3917).
- Document the RAG provenance fields, default exclusions, skill inclusion, and tree-copy-only knowledge base source in `k8s/README.md` and `ARCHITECTURE.md`.

## Capabilities

### New Capabilities

- `project-brain/rag-provenance`: RAG chunk provenance fields (`commit`, `doc_class`, `generated_from`, `adr_status`), default search exclusions (`default_excluded`), `.agents/skills/**/SKILL.md` indexing, and tree-copy-only knowledge base indexing.

### Modified Capabilities

- None.

## Impact

- Code: `src/devops_cli/ai/rag/models.py`, `src/devops_cli/ai/rag/indexer.py`, `src/devops_cli/ai/rag/ingest.py`, `src/devops_cli/ai/rag/retriever.py`, `src/devops_cli/ai/rag/kb_sync.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/help.py`
- Docs: `k8s/README.md`, `ARCHITECTURE.md`, generated CLI reference if help changes
- Tests: `tests/ai/rag/test_rag_point_provenance.py` and existing KB/filter RAG tests aligned to single-source KB and default exclusions

## Feasibility

- Checked `src/devops_cli/ai/rag/indexer.py`, `ingest.py`, `retriever.py`, `src/devops_cli/docs/inventory.py` (`document_class`), `src/devops_cli/docs/generator.py` (`generated_from`), `src/devops_cli/roadmap/adr.py` (`adr_of`), and `tests/invariants/test_living_specs.py` (requires nested `project-brain/<area>` capability). Dependencies #4884, #4889, and #3917 are merged on `origin/main`.

## Existing Tool Considered

Uses Qdrant payload fields, `must_not` filters, and payload schema indexes on the existing collections via `qdrant/qdrant` and `qdrant-client`, plus existing internal helpers (`document_class`, `generated_from`, `adr_of`). About 150 lines of product code plus tests and docs; estimated cost ~150k tokens and ~3 hours.
