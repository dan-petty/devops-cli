# Tasks

## 1. Engine

- [x] 1.1 Split `refine_one_item` into `read_round`, `draft_round`, `decide_round`, `review_round` and `finish_round`, and run each refine test with a JSON file between the stages
  - Verification: `$ uv run pytest -q -n 4 tests/roadmap/refine`
- [x] 1.2 Plan a deferred part in three steps with `intake_replay`
  - Verification: `$ uv run pytest -q tests/roadmap/intake/test_roadmap_intake_replay.py`
- [x] 1.3 Chain the tally of the attempt over the phases
  - Verification: `$ uv run pytest -q tests/roadmap/test_roadmap_attempt_context.py`

## 2. Phases

- [x] 2.1 Write the failing tests of the guard, the reads of the outputs, the writes and the equal result, then add `refine_phases` and `unit_writes`
  - Verification: `$ uv run pytest -q tests/roadmap/refine/test_roadmap_refine_phases.py`
- [x] 2.2 Add `--phase` and `--work` to `devops roadmap refine`
  - Verification: `$ uv run pytest -q tests/roadmap/refine/test_roadmap_refine_job_item.py`

## 3. Cluster

- [x] 3.1 Run the five phases in WorkflowTemplate `roadmap-refine`, with the Argo volume read only in each init container
  - Verification: `$ uv run pytest -q tests/k8s/test_roadmap_refine_template.py tests/k8s/test_retry_init_container.py`
- [x] 3.2 Extend the rules of `roadmap-service-jobs` to the container `judge`
  - Verification: `$ uv run pytest -q tests/k8s/test_devops_jobs_llm_key.py`
- [x] 3.3 Read the result lines of the container `judge`
  - Verification: `$ uv run pytest -q tests/k8s tests/roadmap -k "dashboard or loki or grades"`

## 4. Documents

- [x] 4.1 Describe the phases in `docs/roadmap/refine.md`, `docs/roadmap/jobs.md`, `docs/roadmap/job-success.md`, `k8s/README.md` and ADR 0061, name the exclusion of the alert in target T5 of `docs/guidelines/kubernetes.md`, and generate the command reference
  - Verification: `$ uv run devops docs check`
