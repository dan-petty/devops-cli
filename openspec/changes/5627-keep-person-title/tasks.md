# Tasks

## 1. The title change read (behavior)

- [ ] 1.1 Write the failing tests: `last_title_rename` returns the newest change with `by_person` true for a `User` actor and false for a `Bot` actor, and the query selects `actor`.
  - Verification: `$ uv run devops ci test tests/roadmap/stores/test_roadmap_github_store_history.py`
- [ ] 1.2 Add `actor { __typename }` to `_RENAMES_QUERY`, add `TitleRename` and `last_title_rename` to the store and the in-memory store, and remove `last_renamed_at`.
  - Verification: `$ uv run devops ci test tests/roadmap/stores/test_roadmap_github_store_history.py`

## 2. The retitle decision (behavior)

- [ ] 2.1 Write the failing test: a job comment and a refine next-step comment after a person rename, then a body edit, leave the title and write `retitle.skipped` with no fault; a rename by a `Bot` actor with an unlisted type writes `retitle.fault`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_retitle_type.py tests/roadmap/test_roadmap_retitle_skip.py`
- [ ] 2.2 Make the retitle step decide the person edit from `by_person`, remove `person_changed_title`, `_is_job_comment` and the message `retitle_reason_person_edit`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_retitle_type.py tests/roadmap/test_roadmap_retitle_skip.py`

## 3. The intake rewrite (behavior)

- [ ] 3.1 Write the failing test: intake keeps the title of a placed item whose `retitle.checked` is not the hash of its current title, body and `stage.pr` mark, and rewrites it when the mark is current.
  - Verification: `$ uv run devops ci test tests/roadmap/intake/test_roadmap_intake_retitle_fault.py`
- [ ] 3.2 Read `retitle.fault` for a placed item only when `retitle.checked` equals `skip_hash(item)`, and set the checked mark in the existing placed-item fixture.
  - Verification: `$ uv run devops ci test tests/roadmap/intake/test_roadmap_intake_retitle_fault.py`

## 4. The spec and the documents (documents)

- [ ] 4.1 Apply the spec delta to `openspec/specs/roadmap-retitle/spec.md` through the archive of this change, and describe the actor rule and the mark check in `docs/roadmap/intake.md` under the retitle step.
  - Verification: `$ uv run devops docs check`
- [ ] 4.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec check`
