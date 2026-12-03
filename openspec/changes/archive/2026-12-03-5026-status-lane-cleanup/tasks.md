# Tasks

## 1. Behavior

- [x] 1.1 Add the failing tests of the cleanup step: age rule, live unit, lease on a moved tip, App-only rules, plan without `--confirm`, dry run with no request, one judgement of a closed plan and the gauge
  - Verification: `$ uv run devops ci test tests/roadmap/steps/test_roadmap_step_cleanup.py`
- [x] 1.2 Add `steps/cleanup.py`, `read_cleanup_round`, the tip of a `Removal`, the lease on its delete, the `cleanup` row and the command
  - Verification: `$ uv run devops ci test tests/roadmap/steps/test_roadmap_step_cleanup.py tests/roadmap/test_roadmap_status_rows.py`
- [x] 1.3 Run no cleanup in the stage row and add the test that records the three reads
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_submit.py tests/roadmap/stage/test_roadmap_stage_orphan.py`

## 2. Alert

- [x] 2.1 Add the gauge, the alert `RoadmapIssueTwoBranches` and its promtool test
  - Verification: `$ uv run devops ci --check --only k8s`

## 3. Documents

- [x] 3.1 Update the stage, cluster and telemetry documents and regenerate the command documents
  - Verification: `$ uv run devops docs generate --check`

## Workflow follow-up

- The live proof of 24 h after the release is #5996.
- Candidate branches `<branch>-<i>` are #5533.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
