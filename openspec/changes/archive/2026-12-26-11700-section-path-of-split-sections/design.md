# Design

## Decisions

### A piece is a copy of the chunk

`model_copy(update=...)` keeps each field of the chunk and sets the id, the two lines, the text and its hash. A field that a later change adds to `CodeChunk` is then in each piece with no change of the split. The list of fields was the cause of the fault.

### The version goes up

The chunks of a file with a split section change, so `SemanticChunker.version` is 3, as `tests/ai/rag/test_chunker_version.py` asks. An index run then reads each file again and writes its points. The vector of a chunk depends only on its text, so the run embeds nothing.

## Rejected alternatives

- **Add `section_path` to the list of fields.** The next new field is then lost in the same way.
- **Keep version 2.** A file that stays the same would keep its points with no path.
- **Compute the path in the search.** The search holds one point and not the file, and `metadata` holds only the first and the last heading of the path.
