# Tasks

## 1. The implement line of a failed Job with no result

Kind: behavior.

- [x] 1.1 Write failing tests: a killed Job of a closed item logs `class=oom infra=true` and
  counts its class, and a Job that left no result logs no tool counts and no repair rounds of an
  earlier Job
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_job_result.py tests/roadmap/implement/test_roadmap_implement_submit.py`
- [x] 1.2 Give a failed Job with no result the class of its end, and clear the tool counts and
  the repair rounds of an earlier Job in the write that records a new Job
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_job_result.py tests/roadmap/implement/test_roadmap_implement_submit.py`

## 2. The refine line names each failed check

Kind: behavior.

- [x] 2.1 Write a failing test: the line names `missing_source`, `unanswered_question`,
  `investigation_stopped` and `judge_refused`, and a form check keeps its line
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_job_result.py`
- [x] 2.2 Name each failed check of a job failure in `failed_<n>`
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_job_result.py`

## 3. A dry run of a fix Job writes no line

Kind: behavior.

- [x] 3.1 Write failing tests: a fix-checks Job and a fix-conflict Job that ended `planned` write
  no result line and keep their outcome
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py`
- [x] 3.2 Write no result line for the outcome `planned`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py`

## 4. Documents

Kind: other.

- [x] 4.1 State the rules in `docs/roadmap/job-success.md`, add the row `fix_conflict`, and
  correct the statements of `docs/CLUSTER.md` and `docs/ROADMAP_WORKFLOW.md` that the change
  makes wrong
  - Verification: `$ uv run devops ci --check --only docs,openspec`

## Workflow follow-up

- The failure class of a fix-checks Job that ended with a result line: #8188.

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
