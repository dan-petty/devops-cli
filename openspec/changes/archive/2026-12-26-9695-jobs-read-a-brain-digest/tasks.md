# Tasks

## 1. The digest of a run

Kind: behavior. Changes: `src/devops_cli/roadmap/phases/brain.py` (new), `src/devops_cli/roadmap/hash_share.py` (new), `src/devops_cli/roadmap/brain_jobdigest.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, `src/devops_cli/roadmap/implement/implement_phases.py`, `src/devops_cli/config/settings.py`.

- [x] 1.1 Write the tests of the reader, the rank, the cap, the data blocks, the holdout and a store that fails or hangs.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/phases/test_roadmap_phase_brain.py` (the tests fail before task 1.2)
- [x] 1.2 Read, rank and write the digest in `prepare`, and name it in the task.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/phases/test_roadmap_phase_brain.py tests/roadmap/test_brain_jobdigest.py`
- [x] 1.3 Give each new constant its limit class.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_limit_classes.py`

## 2. The proposals of a run

Kind: behavior. Changes: `src/devops_cli/roadmap/phases/brain.py`, `src/devops_cli/roadmap/phases/publish.py`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/implement/implement_report.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/telemetry/instruments.py`.

- [x] 2.1 Write the tests of the wrapper, the send, the refusal, the record and the result line.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/phases/test_roadmap_phase_publish_branch.py tests/roadmap/implement/test_roadmap_implement_job_result.py` (the tests fail before task 2.2)
- [x] 2.2 Hand over, send, refuse and log the proposals of each engine.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/phases tests/roadmap/stage tests/roadmap/implement`

## 3. The documents

Kind: docs. Changes: `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/TELEMETRY.md`, `docs/roadmap/job-success.md`, `SECURITY.md`, `.agents/skills/project-brain/SKILL.md`, `.claude/skills/project-brain/SKILL.md`, `.kilocode/skills/project-brain/SKILL.md`.

- [x] 3.1 Name the digest, the proposals file, the settings, the counters and the record key.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that holds this change runs in the cluster, wait for the end of one implement run and of one stage run of each engine that runs. Then run `uv run devops k8s logs -q '{namespace="devops", container=~"service|publish|main"} |~ "roadmap job result: job=(stage|implement) .*brain_arm=|brain_propose"' --since 48h --limit 200 --format json` and post in one comment on #9695, for each of these runs, whether the engine writes `.brain/proposals.jsonl`, and the arm, the exposed ids and the counts of its result line. A `brain_propose` line with the origin `job` from the pod of the run, or a `brain_unsent` or `brain_dropped` above 0, shows that it writes the file.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
