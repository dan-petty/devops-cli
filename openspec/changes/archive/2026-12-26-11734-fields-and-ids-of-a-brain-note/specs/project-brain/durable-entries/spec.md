# Spec Delta

## ADDED Requirements

### Requirement: A record with a note has schema 2, and each other record has schema 1
A record that names a note SHALL have schema 2 and SHALL hold the optional fields `valid_from`, `review_by` and `security`, and `repository` in `provenance`. A record with no note SHALL hold none of them and SHALL have schema 1. An entry of schema 2 SHALL keep that schema after a proposal of schema 1. `brain show` SHALL give each field of a note.

#### Scenario: Note and plain write
- **WHEN** a test accepts a note with each field and a write of `brain add` with no option of a note, and shows both
- **THEN** the first hit holds the repository, the harness, the adapter, both dates and the mark `security`, and the second hit holds the fields that it held before
