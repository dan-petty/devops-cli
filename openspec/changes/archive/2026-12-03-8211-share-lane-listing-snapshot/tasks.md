# Tasks

## 1. One held snapshot for each repository, and no text of the JSON in a save

Kind: behavior. Code.

Changes: `src/devops_cli/roadmap/stores/listing_snapshot.py`, `tests/roadmap/stores/test_listing_snapshot.py`, `tests/roadmap/stores/test_listing_shared.py`, `tests/server/test_service_memory.py`, `tests/conftest.py`.

- [x] 1.1 Add the failing tests: a second listing of the process gets no `load` call and the same record objects; an unchanged read gives no `save` call and a changed record gives one; the reads of two repositories do not wait for each other and the reads of one repository do; a save with a character above U+FFFF peaks under 3 times the file size; 8 lanes over 2,000 records peak under 4 times the file size
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_listing_snapshot.py tests/server/test_service_memory.py`
- [x] 1.2 Hold the snapshot of each repository under a lock in `listing_snapshot.py`, start `IncrementalListing.read` from it, skip the save of an unchanged listing, and write the bytes of `TypeAdapter(ListingSnapshot).dump_json`; reset the held snapshots around each test and in `_new_process` of the shared-tier tests
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_listing_snapshot.py tests/roadmap/stores/test_listing_shared.py tests/server/test_service_memory.py`

## 2. Documents

Kind: other. Documents.

Changes: `src/devops_cli/roadmap/run.py`, `docs/CLUSTER.md`, `docs/roadmap/intake.md`, `k8s/devops/roadmap-service/deployment.yaml`.

- [x] 2.1 Say in the text of `service_jobs`, in `docs/CLUSTER.md`, in `docs/roadmap/intake.md` and in the comment of the memory limit that the lanes of a repository share one parsed snapshot
  - Verification: `$ uv run devops docs check`
