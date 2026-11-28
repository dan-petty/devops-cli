# rag-index Delta Specification

## ADDED Requirements

### Requirement: Module-level statements are chunked
The Python chunker SHALL place the module-level statements that follow the preamble into chunks of the configured token size.

#### Scenario: 300 constant lines after the imports
- **WHEN** a Python module has 300 lines of constant assignments after its import block
- **THEN** each of the 300 constant names appears in the text of a chunk

### Requirement: Python source line coverage
The Python chunker SHALL cover at least 0.98 of the lines of the repository's Python source files, and at least 0.95 of the lines of `constants.py` and `defaults.py`.

#### Scenario: Coverage over the repository source
- **WHEN** the chunker chunks every Python file under `src/`
- **THEN** the ratio of covered lines is at least 0.98 overall, and at least 0.95 for `constants.py` and for `defaults.py`

### Requirement: One size unit for the line window
The line-window chunker SHALL measure `ai.rag.chunk_size` and `ai.rag.chunk_overlap` in tokens of the chunker's `count_chunk_tokens`, and the description of `ai.rag.chunk_size` SHALL state that unit.

#### Scenario: A 512-token window
- **WHEN** the chunker chunks a file with `ai.rag.chunk_size` set to 512 and `ai.rag.chunk_overlap` set to 64
- **THEN** every chunk holds at most 512 tokens as `count_chunk_tokens` counts them, and the description of `ai.rag.chunk_size` names tokens

### Requirement: Line-window chunks stay under the embedding token cap
The line-window chunker MUST clamp its window to `CONST_RAG_MAX_CHUNK_TOKENS`, so that no line-window chunk exceeds the 8,192-token cap before the token split step.

#### Scenario: A configured window larger than the cap
- **WHEN** the chunker chunks a file with `ai.rag.chunk_size` set to 16,000 and `ai.rag.chunk_overlap` set to 1,600
- **THEN** no chunk holds more than 8,192 tokens, and the token split step has no chunk to split
