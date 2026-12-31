# Tasks

## 1. The repair round

Kind: behavior.

- [x] 1.1 Write the tests of the due rule, the limits, the close, the modes and the read of the row
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_renovate_repair.py`
- [x] 1.2 Add `renovate_repair.py`, the settings and the call in `watch_round`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_renovate_repair.py tests/roadmap/test_roadmap_watch_row.py`

## 2. The job that it replaces

Kind: deletion.

- [x] 2.1 Delete the command `renovate-artifacts`, its module, its tests and its workflow
  - Verification: `$ ! git grep -n -e renovate_artifacts -e renovate-artifacts src/ tests/ .github/`

## 3. The mode of the cluster

Kind: manifest.

- [x] 3.1 Set the mode `on` in `k8s/devops/configmap.yaml`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 4. Documents

Kind: documentation.

- [x] 4.1 Describe the round in `docs/SDLC.md` and `docs/roadmap/jobs.md`, and generate the reference pages
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: 14 days after the release, count the issues of the round and how many ended with a merged fix, and post the result on #12236.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
