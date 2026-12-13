## ADDED Requirements

### Requirement: An auto-sync keeps the visibility that the store holds
`RAGDriftDetector.detect_and_sync(auto_sync=True)` SHALL index the drifted workspace with the visibility that the store records for the project. A project that the store does not hold SHALL be indexed as `private`. A point that holds `public` is visible to every task until an ingest pass reads the visibility of the repository. A read of the stored state that fails SHALL count as an unknown visibility. The run SHALL index the project as `private` and log a warning.

#### Scenario: A project that the store holds as private
- **WHEN** the store holds `app.py` of a project with `visibility` `private`, the workspace gets a file `new.py`, and `detect_and_sync(auto_sync=True)` runs
- **THEN** the points of `app.py` and `new.py` both hold `visibility` `private`

#### Scenario: A project that the store does not hold
- **WHEN** the store holds no point of the project, and `detect_and_sync(auto_sync=True)` runs on a workspace with `app.py`
- **THEN** each point of the collection holds `visibility` `private`

#### Scenario: A read of the stored state that fails
- **WHEN** the read of the stored state of the project fails with `QdrantClientError`, and `detect_and_sync(auto_sync=True)` runs on a workspace with `app.py`
- **THEN** each point of the collection holds `visibility` `private`, and the log holds a warning that names the project

### Requirement: A failed count of the points of a project is an error
The drift check SHALL raise `QdrantClientError` when the count of the points of the project fails. A failed count SHALL NOT read as a count of zero.

#### Scenario: A count that fails
- **WHEN** `count_points` fails with `QdrantClientError` during `detect_drift`
- **THEN** `detect_drift` raises that error, and `devops ai rag drift` exits 1 with the error
