# Tasks

## 1. Behavior: the section path of a piece

- [x] 1.1 Write failing tests: each piece of a split Markdown section holds the fields of the section, and a new version that changes only a section path embeds nothing
  - Verification: `$ uv run pytest -n 0 tests/ai/rag/test_semantic_chunking.py tests/ai/rag/test_index_vector_reuse.py -k "split_markdown or only_a_section"`
- [x] 1.2 Copy the chunk for each piece in `_split_large_chunk`
  - Verification: `$ uv run pytest -n 0 tests/ai/rag/test_semantic_chunking.py`
- [x] 1.3 Raise `SemanticChunker.version` to 3, and add a section over the token limit to the samples
  - Verification: `$ uv run pytest -n 0 tests/ai/rag/test_chunker_version.py`
