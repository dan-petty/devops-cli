# Tasks

## 1. Behavior: the guard of the Sloth page alerts

- [x] 1.1 Write failing tests in `tests/commands/test_roadmap_step_incident.py`: a later alert is judged after a failed count, 1 failed event opens nothing, and the incident names only a public repository.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py`
- [x] 1.2 Judge each alert on its own, ask for 2 failed events, and name a repository only when it is public, in `src/devops_cli/roadmap/incident.py`, and add the planned read to the dry run.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py tests/roadmap/test_roadmap_incident.py`

## 2. Documents

- [x] 2.1 Update `docs/guidelines/sre.md`, `docs/CLUSTER.md`, `k8s/README.md`, the comments of the manifests and the status history of ADR 0069.
  - Verification: `$ uv run devops docs check`

## Post-merge checks

- Pending an agent: after the release, read `kubectl -n devops logs job/<the last roadmap-incident Job>` and post the JSON line on #10343.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
