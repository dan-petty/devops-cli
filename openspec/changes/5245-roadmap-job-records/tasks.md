# Tasks

## 1. Records

- [x] 1.1 Add ADR 0047 (#5245), ADR 0048 (#5246) and ADR 0049 (#5502). Together they supersede ADR 0021, and each body has 1,000 words or fewer.
  - Verification: `$ uv run devops ci test tests/invariants/test_adr_records.py`
- [x] 1.2 Set `status: superseded` and `superseded-by` on ADR 0021, set `amended-by` on ADR 0009, ADR 0023 and ADR 0025, add one dated Status History line to each, and generate the index.
  - Verification: `$ uv run devops ci test tests/invariants/test_adr_records.py`

## 2. Citations

- [x] 2.1 Move each citation of ADR 0021 in `src/` and `tests/` to the record in force, and set the count of records and tokens in the comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`.
  - Verification: `$ uv run devops ci test tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_adr.py`

- [x] 2.2 Make the class `spend caps` of `OWNER_ONLY_CLASSES` quote ADR 0048, and test that each quote is in a source that no later record supersedes.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_resolve.py`

## 3. Documents

- [x] 3.1 Add `docs/roadmap/jobs.md`, move the citations of ADR 0021 in the documents, and remove the due mark from the documents that describe it as live.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- #8237 moves the wait between two fix-plan attempts and the free evictions into `RoadmapFixPlanConfig`.
- #5504 builds `due_jobs`, and #4563 builds the shared window and the exit 75 of a coordination key.
- Pending a person: the merge accepts ADR 0047, ADR 0048 and ADR 0049 (`docs/adr/README.md`, Approval, step 3).
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
