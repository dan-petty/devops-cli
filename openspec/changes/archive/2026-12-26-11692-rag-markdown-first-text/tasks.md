# Tasks

## 1. Behavior: the text before the first heading

- [x] 1.1 Write failing tests in `tests/ai/rag/test_semantic_chunking.py` for a first text, a long first text and short front matter, and one test that a file that starts with a heading keeps its chunks.
  - Verification: `$ uv run pytest -n 0 tests/ai/rag/test_semantic_chunking.py -k "heading or front_matter"`
- [x] 1.2 Chunk the lines before the first heading in `_chunk_tech_docs`.
  - Verification: `$ uv run pytest -n 0 tests/ai/rag/test_semantic_chunking.py`
- [x] 1.3 Raise `SemanticChunker.version` to 2 and record its digests.
  - Verification: `$ uv run pytest -n 0 tests/ai/rag/test_chunker_version.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
