## ADDED Requirements

### Requirement: An auto-sync keeps the visibility that the store holds
`RAGDriftDetector.detect_and_sync(auto_sync=True)` SHALL index the drifted workspace with the visibility that the store records for the project. A project that the store does not hold SHALL be indexed as `private`, because a point that holds `public` is visible to every task until an ingest pass reads the visibility of the repository.

#### Scenario: A project that the store holds as private
- **WHEN** the store holds `app.py` of a project with `visibility` `private`, a file `new.py` is added to the workspace, and `detect_and_sync(auto_sync=True)` runs
- **THEN** the points of `app.py` and `new.py` both hold `visibility` `private`

#### Scenario: A project that the store does not hold
- **WHEN** the store holds no point of the project, and `detect_and_sync(auto_sync=True)` runs on a workspace with `app.py`
- **THEN** each point of the collection holds `visibility` `private`
