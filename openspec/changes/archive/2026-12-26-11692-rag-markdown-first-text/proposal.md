# Proposal: #11692

## Why

Issue #11692 reports that the Markdown chunker makes no chunk for the text before the first heading. Front matter, a leading comment, a badge line or an introduction above the first heading is in no chunk, so a search cannot find it. #11516 closed the same gap for scripts.

## What Changes

- The text before the first heading of a Markdown file gets line-window chunks, with no section path.
- When that text holds no letter and no digit, it goes into the chunk of the first heading. This is the opening `---` of short front matter, which CommonMark reads as a rule and a heading.
- `SemanticChunker.version` is 2, and the fixed sample records the digests of that version, with a new sample for short front matter.

The chunks of a file are observable in a search, so the change carries a delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-index`: the lines of a Markdown file that are in a chunk.

## Impact

- `src/devops_cli/ai/rag/chunker.py` and its tests.
- 191 of the 15,712 Markdown files of this repository get other chunks: 80 files get a chunk for their text, and in 111 files the first chunk gets the opening `---`. The count is from both versions of the chunker over the files that `git ls-files` lists.
- Version 2 is in one release with version 1 (#11649), so the first run after the release embeds the collection once and not twice. With the vectors that #11693 reuses, version 2 alone would cost 191 texts in this repository.
- The change fits one pull request with #11649 and #11693, and it adds no dependency.

## Feasibility

**Premise verdict:** holds

- `_chunk_tech_docs` in `src/devops_cli/ai/rag/chunker.py` starts its loop at `section_starts[0]` and never reads the lines before it.
- 989 lines of the 191 files are in no chunk before the change, and none after it.
- The tests of `tests/ai/rag/test_semantic_chunking.py` for the first text fail without the change.

## Existing Tool Considered

The change uses `markdown-it-py`, which finds the headings already, and the line-window chunker of the project. Its cost is a few lines and less than an hour of agent time to build.
