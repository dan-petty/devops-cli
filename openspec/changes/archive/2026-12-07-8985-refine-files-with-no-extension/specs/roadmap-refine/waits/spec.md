## ADDED Requirements

### Requirement: Refine cites and watches files with no extension
`devops roadmap refine` SHALL recognize repository paths with no extension in whole-string fields (`block_paths`, answer sources), in free text (`text_paths`, `cited_paths`) when enclosed in code spans or containing `/`, and SHALL accept only git `blob` objects when verifying answer sources or collecting cited files while retaining `#6444` tree filtering for waits.

#### Scenario: Files with no extension are watched, cited, and verified only as blobs
- **WHEN** free text cites `Dockerfile`, `Makefile`, or `.devcontainer/Dockerfile` in code spans, or a proposal cites `Dockerfile:2` or `Makefile` in `block_paths` or sources, while `src` is a directory
- **THEN** `text_paths`, `_block_paths`, `cited_paths`, `_collect_cited_files`, and `_is_valid_source` include valid files with no extension, ignore bare unquoted words, and reject `src` as a source or cited file
