# Proposal: #11649

## Why

Issue #11649 reports that a change of the chunker does not reach a file whose content did not change. An index run compares only the hash of the content, so it keeps the chunks that an earlier chunker made. `rag-ingest` also skips a whole repository at an unchanged head commit. The only way out was to delete the points of a repository, and a search then found nothing in it until the next pass ended.

## What Changes

- `SemanticChunker` gets a version number, and each point holds the version that made it (`chunker_version`), beside `file_hash` and `file_chunks`.
- A file is current when the content hash matches and the stored version is not older than the version of the release. The cache file, the store and the drift check use one function for it.
- The record of an ingested head holds the version too, so a pass at an unchanged head indexes again after a chunker change.
- A run stores the new points of a file first, and then deletes the points of the file that are not new. The purge before the embedding goes away.
- A file that gives no chunk any more loses its points, also when no other file changed.
- A test holds the digests of the chunks of a fixed sample for the version, so a change of the chunks with no new version fails.

The points, the skip of a file and the drift report are observable, so the change carries a delta for three capabilities.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-index`: the chunker version in the skip of a file, the order of the store and the delete, and the fixed sample.
- `rag-ingest`: the chunker version in the record of the head and in the skip of a repository.
- `rag-drift`: a file of an older chunker version is stale.

## Impact

- `src/devops_cli/ai/rag/chunker.py`, `indexer.py`, `ingest.py`, `drift.py` and `qdrant.py`, their tests, and `docs/cheatsheets/ai_and_rag.md`.
- Points of the releases before this change hold no version, so the first pass embeds each file once. The collection held 208,833 chunks of 28,528 files on 2026-12-25. That is about 6,530 requests of 32 chunks. At the limit of 60 requests a minute it takes at least 110 minutes, so one or two passes of 2 hours. A later version costs only the chunks whose text changed (#11693).
- The change fits one pull request and adds no dependency.

## Feasibility

**Premise verdict:** holds

- `_scan_single_file_for_indexing` in `src/devops_cli/ai/rag/indexer.py` compares the cached value with the hash of the content only, and `ingest_repository` in `src/devops_cli/ai/rag/ingest.py` compares the head only.
- The template `rag-ingest` mounts its data folder as an `emptyDir` (`k8s/devops/workflowtemplate-rag-ingest.yaml`). So the cache file ends with the pod. The payload of the points and the metadata of the collection in Qdrant stay.
- The tests of `tests/ai/rag/test_index_chunker_version.py` fail with the comparison of the hash only.

## Existing Tool Considered

The alternatives check of 2026-12-25 in the body of #11649 records the verdict `none`: no maintained library covers this skip of the project's own indexer. The change costs about 2 hours of agent time to build, and one line in a test for each later version. It deletes `_purge_obsolete_points`.
