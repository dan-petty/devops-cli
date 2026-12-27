## MODIFIED Requirements

### Requirement: Point provenance fields
The indexer SHALL write the ingest commit and the class of the section to `commit` and `doc_class` on each point payload: `decision` for a decision section of an archived OpenSpec change, else the `document_class()` value of the file. It SHALL write the `#4889` source path to `generated_from` for generated `docs/` pages, and the parsed `adr_status` for files under `docs/adr/`.

#### Scenario: Fixture point provenance and superseded ADR
- **WHEN** a fixture repository with a fixed ingest commit contains source files, a generated page named by `generated_from`, and a superseded ADR under `docs/adr/`
- **THEN** each indexed point payload carries `commit`, `doc_class`, `generated_from` for the generated page, and `adr_status` equal to `superseded` for the ADR.
