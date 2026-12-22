# Spec delta: rag-ingest

## ADDED Requirements

### Requirement: A recorded visibility is true for each point
A recorded visibility SHALL mean that each point of the project holds it. A rewrite of the visibility SHALL remove the recorded value first, and SHALL record the new one only after the rewrite succeeds. `WorkspaceIndexer.index_workspace` SHALL remove the recorded value before it writes points of the project with another visibility.

#### Scenario: A rewrite that stops midway before the repository flips back
- **WHEN** a repository is recorded private, a pass reads it as public and its `set_payload` fails after it changed one point, and the next pass reads it as private
- **THEN** no visibility is recorded after the first pass, and the next pass sets each point to `private`

#### Scenario: Points of a pass that failed
- **WHEN** a pass stores a public point of a new repository and then fails, and the next pass reads the repository as private
- **THEN** the next pass sets that point to `private`

#### Scenario: An index run with another visibility
- **WHEN** a pass recorded `owner/repo` as private, and `index_workspace` stores a changed file of `owner/repo` with `visibility` `public`
- **THEN** no visibility is recorded for `owner/repo`, and the next ingest pass that reads it as private sets each point to `private`

## MODIFIED Requirements

### Requirement: Visibility read and payload updates
The visibility read SHALL use `run_gh`, public SHALL count as public, and any other value SHALL count as private. If the recorded value is another one or absent, the run SHALL rewrite `visibility` on the points via `set_payload`. A failed write, of the visibility or of the stored state of the repository, SHALL raise `QdrantClientError` and fail the pass of that repository. A point that keeps `public` is visible to every task. The next pass SHALL try again.

#### Scenario: Visibility request and update
- **WHEN** A repository recorded public is read as private
- **THEN** The run updates the existing points with `visibility: private` via `set_payload`

#### Scenario: A pass that changes one file
- **WHEN** a repository is recorded public and is read as public, and one of its files changed
- **THEN** the pass indexes that file and sends no `set_payload`

#### Scenario: A write that fails
- **WHEN** `update_points_visibility` calls a `set_payload` that fails with `QdrantClientError`
- **THEN** it raises that error, and it sends the write to the collection `devops_rag` only

#### Scenario: A repository that turned private and whose write fails
- **WHEN** the points of a repository hold `public`, GitHub reports the repository as private, and the `set_payload` call fails
- **THEN** the pass raises `RagIngestError` whose message names the repository and the failure, and the points still hold `public`. After the store recovers, the next pass sets each point to `private`

#### Scenario: A state write that fails
- **WHEN** the pass of a repository indexes its files and the metadata write that stores `head`, `branch` and `visibility` fails with `QdrantClientError`
- **THEN** `write_project_state` raises that error and the pass of that repository fails. The next pass finds no new `head` and compares the files again

### Requirement: Removed repository cleanup
The pass SHALL delete the recorded state and then the points of each `owner/name` project held in the vector store that `service.repos` does not list, and MUST touch no other project.

#### Scenario: Removed repository beside a workstation project
- **WHEN** the vector store holds points for `owner/gone`, `owner/kept`, and a workstation project, `service.repos` lists only `owner/kept`, and the pass runs with a new empty data folder
- **THEN** the pass deletes the points of `owner/gone` through `delete_points_by_project` in the collection and keeps every point of `owner/kept` and the workstation project

#### Scenario: Filtered pass keeps unconfigured subset out of deletion
- **WHEN** `service.repos` lists `owner/a` and `owner/b`, `--repo owner/a` filters the pass, and the store holds points for both
- **THEN** the pass deletes no points for `owner/b`

#### Scenario: A removed repository that comes back
- **WHEN** the cleanup removed `owner/gone`, and `service.repos` lists it again at the same head
- **THEN** the pass finds no recorded state and indexes the repository

### Requirement: Atomic state write
The pass SHALL record `head`, `branch` and `visibility` in the metadata of the collection, as one object under the name of the project. It SHALL record `head` only after `index_workspace` returns. A purge of the points of a project SHALL remove the recorded state of that project first. No point SHALL hold `head` or `branch`.

#### Scenario: Failed run records no state
- **WHEN** the indexer raises an error after embedding part of a repository
- **THEN** no metadata write records the new `head` and the next run embeds the files that were not stored

#### Scenario: A pass records the head in the store
- **WHEN** `ingest_repository` indexes `owner/name` at head `abc123` with a new empty data folder
- **THEN** the metadata of the collection holds the key `owner/name` with `head` `abc123`, the keys of the other projects stay, and no `repos/owner/name/state.json` exists

#### Scenario: A refill that fails
- **WHEN** the points of a repository are gone, and the pass that indexes them again fails after one file
- **THEN** no `head` is recorded, and the next pass indexes the other files

### Requirement: Head check with ls-remote
The pass SHALL read the default branch and head with `git ls-remote --symref <remote> HEAD`, and MUST skip cloning and indexing when the stored head equals the remote head and `points_intact` is true. `points_intact` SHALL be false when a `head` is recorded, the data folder holds no count of the project and the store holds no point of it.

#### Scenario: Second run at the same head
- **WHEN** a second pass runs in a new empty data folder at the head recorded in the vector store and `points_intact` returns true
- **THEN** the pass makes no `git clone`, runs no `index_workspace`, and returns `IngestResult.skipped` as `True`

#### Scenario: Re-index when points are not intact
- **WHEN** a pass runs with stored head `abc123` and `points_intact` returns `False`
- **THEN** the pass clones and calls `index_workspace` with `force=True`

#### Scenario: Points that are gone in a new data folder
- **WHEN** a pass runs in a new empty data folder at the recorded head, and the store holds no point of the repository
- **THEN** the pass indexes the repository again

### Requirement: A payload write raises a typed error on every failure
`QdrantClient.set_payload` and `QdrantClient.update_collection_metadata` SHALL raise on every failure. An HTTP 404 SHALL give `QdrantCollectionNotFoundError`, decided on the status code. Each other failure SHALL give `QdrantClientError`, whatever the text of the answer says. `update_points_visibility` and `write_project_state` SHALL raise these errors, and no failed write SHALL return a value.

#### Scenario: A missing collection
- **WHEN** `set_payload` or `update_collection_metadata` runs against `serving_qdrant()` that answers HTTP 404
- **THEN** it raises `QdrantCollectionNotFoundError` that holds the collection name

#### Scenario: Another status with the same words
- **WHEN** Qdrant answers a `set_payload` call with HTTP 400, 401, 403 or 500 and a body that says "Not found" and "404"
- **THEN** it raises `QdrantClientError` and the error is no `QdrantCollectionNotFoundError`

#### Scenario: The writes of a pass
- **WHEN** `set_payload` fails during `update_points_visibility`, and `update_collection_metadata` fails during `write_project_state`
- **THEN** each function raises the error of the failure

### Requirement: A failed read of the project state fails the pass
`read_project_state` SHALL raise `QdrantClientError` when Qdrant fails the read. A collection that does not exist and a project with no recorded state SHALL give an empty state. A failed read SHALL fail the pass of that repository, and the pass SHALL exit 75 when the cause is transient. A failed read SHALL NOT read as a project with no recorded visibility.

#### Scenario: A read that fails
- **WHEN** the read of the state of a repository fails with an HTTP 500 `QdrantClientError`, and GitHub reports the repository as private
- **THEN** the pass raises `RagIngestError` with exit code 1 that names the repository, and the pass indexes no file of that repository

#### Scenario: A read that fails with a transient cause
- **WHEN** the read of the state of the only repository fails with `QdrantClientError` whose cause is an answer of HTTP 503
- **THEN** the pass raises `RagIngestError` with exit code 75

#### Scenario: A collection or a project that the store does not hold
- **WHEN** `read_project_state` reads a collection that does not exist, and then a collection whose metadata holds no key of the project
- **THEN** each call returns an empty state and raises no error
