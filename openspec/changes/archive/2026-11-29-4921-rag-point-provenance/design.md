# Design

## Decisions

- Store `commit`, `doc_class`, `generated_from`, `adr_status`, and `default_excluded` on each Qdrant point payload in `_build_chunk_point`, and project them onto `CodeChunk` in `SemanticRetriever` (`_project_search_results`) so `retrieve_context` prints them in `<chunk ...>` attributes.
- Pass the ingest head SHA from `ingest_repository` via `index_workspace(..., commit=head)`, falling back to `git rev-parse HEAD` when indexing a local git repository without an explicit `commit`.
- Classify every indexed file with `document_class()` (`devops_cli.docs.inventory`), look up `generated_from` from the #4889 map (`devops_cli.docs.generator`) for `docs/` pages, read `adr_status` with `adr_of()` (`devops_cli.roadmap.adr`) for files under `docs/adr/`, and set `default_excluded: true` for `openspec/changes/`, `docs/agent/archive/`, and `tests/fixtures/`.
- Filter out `default_excluded: true` in `_build_rag_filter_payload` via Qdrant `must_not` unless `include_excluded=True`.
- Allow `.agents` traversal in `WorkspaceIndexer.collect_files` and accept `.agents/skills/**/SKILL.md` in `_is_indexable_file` before the hidden-path check.
- Remove bundled knowledge base inclusion from `_collect_all_indexing_files`, `_resolve_indexing_target_metadata`, `index_knowledge_base`, and `ensure_knowledge_base_ready` rebuilds so knowledge base articles live only in the tree-copy project (#3917).
- Place the spec delta under `project-brain/rag-provenance` per ADR 0025 and `tests/invariants/test_living_specs.py`.

## Rejected alternatives

- Separate metadata database or post-search filtering: rejected because Qdrant already supports payload fields, `must_not` filters before vector search, and payload schema indexes.
- Recomputing git commit, doc class, or ADR status in the retriever or post-processing layer: rejected because payload indexes require the values to be indexed at upsert time.
- Unskipping all hidden folders instead of explicit `.agents/skills/**/SKILL.md` inclusion: rejected because it would index `.git/` and local tool state.
- Deduplicating bundled and tree-copy KB articles by content hash: rejected because indexing from the tree copy alone removes duplicate points and duplicate Qdrant projects at the source.
