# adr-records Specification Delta

## ADDED Requirements

### Requirement: ADR batch git blob reads slice raw bytes
`devops_cli.docs.adr_path_history._read_many_at` SHALL read `git cat-file --batch` stdout as raw bytes (`text=False`) before slicing by header byte length so CRLF line endings and non-UTF-8 bytes do not shift offsets of later blobs.

#### Scenario: Batch read with CRLF and non-UTF-8 blobs
- **WHEN** `_read_many_at` reads a CRLF blob, a non-UTF-8 blob, and a trailing UTF-8 blob in one batch
- **THEN** each blob decodes cleanly at its exact byte boundary and the trailing blob keeps its full content
