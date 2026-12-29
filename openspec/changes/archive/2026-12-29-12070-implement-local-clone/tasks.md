# Tasks

## 1. Agent phase

- [x] 1.1 Copy the clone to the data folder, and put the issue branch back at each end of the run
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_phases.py -k local_clone`
- [x] 1.2 Set the folder of the copy in the agent phase of a runner
  - Verification: `$ uv run pytest tests/commands/test_roadmap_implement_phases.py -k data_folder`

## 2. Documents

- [x] 2.1 Describe the copy in `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`
