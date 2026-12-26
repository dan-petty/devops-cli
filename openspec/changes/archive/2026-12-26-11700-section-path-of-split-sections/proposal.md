# Proposal: #11700

## Why

Issue #11700 reports that the pieces of a Markdown section over the token limit hold no section path. `devops ai rag query` then shows no path for them, and the context of a model has no `section` attribute. The other chunks of the same file hold both.

## What Changes

- Each piece of a split chunk keeps each field of the chunk but its id, its lines and its text. So a piece of a Markdown section holds the section path.
- `SemanticChunker.version` is 3. The fixed sample gets a section over the token limit, and the digests of the other samples stay the same.

The path of a piece is observable in a search, so the change carries a delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-index`: the fields of the pieces of a split chunk.

## Impact

- `src/devops_cli/ai/rag/chunker.py`, its tests and one line of the knowledge base.
- In this repository, 41 of the 180,200 chunks change, in 9 of the 22,670 files. Only their section path changes. No chunk comes or goes, and no text changes.
- The first run after the release reads each file again, because the version is new. It takes the vector of each chunk from the store and embeds no text (#11693). A point with no `vector_key` is from a release before #11693, and its text is embedded one time in any case.
- The change fits one pull request, and it adds no dependency.

## Feasibility

**Premise verdict:** holds

- `_split_large_chunk` in `src/devops_cli/ai/rag/chunker.py` made each piece from a list of fields, and `section_path` was not in the list.
- The chunker of version 2 over the files that an index run of this repository reads gives 41 Markdown chunks that name a heading and hold no section path. The largest file of the 9 is `CHANGELOG.md`.
- The tests for the split section fail without the change.

## Existing Tool Considered

Pydantic copies a model with new values for some fields (`model_copy`). It replaces the list of fields, so the change removes more code than it adds.
