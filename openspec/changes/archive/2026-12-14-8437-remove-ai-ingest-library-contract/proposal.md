# Proposal: Remove the unused ai ingest and library-contract commands

Closes #8437.

## Problem

ADR 0053 deferred the removal of the four `devops ai ingest` commands (`library`, `docs`, `index-libraries`, `query-library`) until a count of use showed zero callers. A 31-day Prometheus query on `devops_cli_subcommand_duration_seconds` returned zero series for all four commands and for `devops ai audit-library-usage`, and no workflow, manifest, skill, or Makefile calls them. Removing the four contract writers leaves `devops ai audit-library-usage` and MCP resource `resource://libraries/indexed` with no input.

## Solution

- Delete `src/devops_cli/commands/ai_ingest.py`, `src/devops_cli/ai/library/`, `src/devops_cli/ai/rag/library_store.py`, and `src/devops_cli/models/library.py`.
- Remove the `ingest` sub-app mount and `audit-library-usage` command from `src/devops_cli/commands/ai.py`, and remove `resource://libraries/indexed` from `src/devops_cli/ai/mcp/server.py`.
- Remove related dry-run plans, MCP exposure/generator/confinement entries, help strings, `DEFAULT_RAG_LIBRARIES_COLLECTION`, and the `index-libraries` sentence from `RAGErrorMessages.collection_not_found`.
- Remove obsolete tests, update affected tests and the MCP tool-listing snapshot, regenerate CLI and MCP docs, update `docs/TESTING.md` and `rag_context_indexing.md`, add one dated `Status History` line to ADR 0053, and update the affected living OpenSpec specifications.

## Existing Tool Considered

The alternatives check of 2026-12-07 returned `not-applicable` (refactor). The change deletes unused code and builds none.
