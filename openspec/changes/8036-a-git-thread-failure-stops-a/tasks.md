# Tasks

## 1. Give a failed local thread or process start the class ci_infra

Kind: behavior. Reads: `src/devops_cli/roadmap/failure.py`, `tests/roadmap/test_roadmap_failure.py`. Changes: `src/devops_cli/roadmap/failure.py`, `tests/roadmap/test_roadmap_failure.py`.
Adds: `_LOCAL_START_FAILURE`

- [ ] 1.1 Add three cases to `FROM_THE_JOB` of `tests/roadmap/test_roadmap_failure.py` first, so `test_the_classifier_maps_each_excerpt_to_its_class` fails: a case that calls `classify_failure` with `git add -A failed: unable to create threaded lstat: Resource temporarily unavailable` and expects `ci_infra`, a case with `git add -A failed: fork failed: Resource temporarily unavailable` that expects `ci_infra`, and a case with `provider returned 429: temporarily unavailable` that expects `provider`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_failure.py` fails on the base
- [ ] 1.2 Add the constant `_LOCAL_START_FAILURE` to `src/devops_cli/roadmap/failure.py` with the pattern `unable to create threaded lstat|cannot fork|fork failed|pthread_create|can't start new thread`. Add one rule for `FailureClass.CI_INFRA` with that pattern to `_CAUSE_RULES`, before the provider rule and after the parser rule. Add the three cases to `FROM_THE_JOB` of `tests/roadmap/test_roadmap_failure.py`, and name the new rule before the provider rule in the ordered rule list of the module docstring
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_failure.py` passes

## 2. Name the new rule in the failure-class section

Kind: other. Reads: `docs/ROADMAP_WORKFLOW.md`. Changes: `docs/ROADMAP_WORKFLOW.md`.

- [ ] 2.1 In the section The failure classes of `docs/ROADMAP_WORKFLOW.md`, add one sentence above the table: a stop whose text names a failed thread or process start of a local command takes `ci_infra` and not `provider`, whatever the words `temporarily unavailable` of its text
  - Verification: `$ uv run devops ci docs` passes
- [ ] 2.2 Edit the failure-class section of `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 1: A stop whose cause is a failed thread or process start of a local command does not take the class `provider`.
- Pending person: The cause of the limit in the runner Job is found, and `git add -A` runs there., The cause lives in the live runner host and its manifest, and no tool of this run reads the cluster. The refine block of the issue body moves that work to the item #8054, and a person reads the runner Job.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
