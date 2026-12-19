# Spec Delta

## ADDED Requirements

### Requirement: A missing path is an empty answer
The refine tools `list_files` and `read_file` SHALL answer with the outcome `empty`, not `error`, for a path that the commit does not hold.

#### Scenario: A directory that the commit lacks
- **WHEN** `list_files` reads a directory that the commit does not hold
- **THEN** the answer has the outcome `empty` and the error class `none`
