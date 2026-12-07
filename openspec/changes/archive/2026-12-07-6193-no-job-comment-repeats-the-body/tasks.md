# Tasks

## 1. The check (behavior)

- [x] 1.1 Write the failing test in `tests/roadmap/stores/test_job_comment_writer.py`: a job comment with a content line of the body fails, and structure passes. Add the check to `InMemoryRoadmapStore.job_comment`.
  - Verification: `$ uv run pytest tests/roadmap/stores/test_job_comment_writer.py -q`
- [x] 1.2 Fix each job that the check finds: the alternatives comment holds no reference section and no source that the block lists.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_alternatives.py tests/roadmap/test_roadmap_alternatives_references.py -q`

## 2. The incident job (behavior)

- [x] 2.1 Write the failing test of three runs of an active alarm in `tests/roadmap/test_roadmap_incident.py`, and post the repeat comment as an EVENT with the fact `class_key` only, with no summary and no run time.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_incident.py -q`

## 3. The documents (documents)

- [x] 3.1 State the rules in `docs/roadmap/alternatives.md` and the three capabilities, and validate the change artifacts.
  - Verification: `$ uv run devops docs check && uv run devops openspec validate 6193-no-job-comment-repeats-the-body --strict`
