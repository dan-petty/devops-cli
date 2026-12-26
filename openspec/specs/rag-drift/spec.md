# rag-drift Specification

## Purpose
The drift check that compares the working tree and the Qdrant points of one project, and the project name that the check reads for its points, its cache entries and its report.

## Requirements

### Requirement: Drift takes the project name of the repo option
`devops ai rag drift` SHALL compare the project that the option `--repo owner/name` names when the user gives it, and the name of the directory that it runs in otherwise.

#### Scenario: Drift runs outside the checkout
- **WHEN** The user runs `devops ai rag drift` with the option `--repo owner/name` from a directory that holds another name
- **THEN** The report names the project owner/name and reads its points and its cache entries.

### Requirement: The drift check reports only the tree and the git head

`RAGDriftDetector.detect_drift` SHALL read the files of the tree, the index cache and the git head only. It SHALL make no scroll for a `devops-cli-kb` point and SHALL compare no knowledge-base digest. `RAGDriftReport` SHALL hold no `kb_drift`, `installed_kb_digest` or `recorded_kb_digest` field, and the JSON of `devops ai rag drift`, which the MCP tool `ai_rag_drift` runs, SHALL hold none of those keys.

#### Scenario: A store with no knowledge-base point and a clean tree

- **WHEN** a test indexes a tree of one file with `FakeQdrantClient`, adds no `devops-cli-kb` point, and calls `RAGDriftDetector.detect_drift`
- **THEN** the report holds `drift_score` 0.0, `git_commit_drift` false, no stale file and no new file, and the gauge `devops_cli_rag_drift_detected` is 0

#### Scenario: The JSON of the drift check

- **WHEN** `devops ai rag drift --format json` runs on a tree that holds no drift
- **THEN** the command exits 0 and its JSON object holds no `kb_drift`, `installed_kb_digest` or `recorded_kb_digest` key

### Requirement: An auto-sync keeps the visibility that the store holds
`RAGDriftDetector.detect_and_sync(auto_sync=True)` SHALL index the drifted workspace with the `visibility` of the first point of the project. A project that the store does not hold SHALL be indexed as `private`. A point that holds `public` is visible to every task until an ingest pass reads the visibility of the repository. A read of that point that fails SHALL count as an unknown visibility. The run SHALL index the project as `private` and log a warning.

#### Scenario: A project that the store holds as private
- **WHEN** the store holds `app.py` of a project with `visibility` `private`, the workspace gets a file `new.py`, and `detect_and_sync(auto_sync=True)` runs
- **THEN** the points of `app.py` and `new.py` both hold `visibility` `private`

#### Scenario: A project that the store does not hold
- **WHEN** the store holds no point of the project, and `detect_and_sync(auto_sync=True)` runs on a workspace with `app.py`
- **THEN** each point of the collection holds `visibility` `private`

#### Scenario: A read of the stored state that fails
- **WHEN** the read of the visibility of the project fails with `QdrantClientError`, and `detect_and_sync(auto_sync=True)` runs on a workspace with `app.py`
- **THEN** each point of the collection holds `visibility` `private`, and the log holds a warning that names the project

### Requirement: A failed count of the points of a project is an error
The drift check SHALL raise `QdrantClientError` when the count of the points of the project fails. A failed count SHALL NOT read as a count of zero.

#### Scenario: A count that fails
- **WHEN** `count_points` fails with `QdrantClientError` during `detect_drift`
- **THEN** `detect_drift` raises that error, and `devops ai rag drift` exits 1 with the error

### Requirement: Drift reads the chunker version as the index run does
The drift check SHALL report a file as stale when its cached state holds an older chunker version, or no version. It SHALL NOT report a file that a later chunker version indexed.

#### Scenario: A file of an earlier chunker version
- **WHEN** a file is indexed, the version of the chunker goes up, and `detect_and_sync` runs with `auto_sync`
- **THEN** the report before the sync names the file as stale, the sync indexes it again, and a check with the earlier version reports no drift
