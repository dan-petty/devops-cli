# Tasks

## 1. behavior: the live check of a release

- [x] 1.1 Add `tests/roadmap/test_release_check.py` for the release that is due, each check and the line, then `src/devops_cli/roadmap/release_check.py`.
  Verification: `$ uv run pytest -n 3 tests/roadmap/test_release_check.py`
- [x] 1.2 Add `tests/commands/test_roadmap_step_release_check.py` for the modes, the line, the issue and a failed read, then the step, the command, the settings and the messages.
  Verification: `$ uv run pytest -n 3 tests/commands/test_roadmap_step_release_check.py`

## 2. manifests: the schedule

- [x] 2.1 Add CronJob `roadmap-release-check`, its egress policy and `roadmap.release_check.mode: plan` in the two ConfigMaps.
  Verification: `$ uv run devops k8s lint k8s/devops`

## 3. documents

- [x] 3.1 Describe the check in `docs/CLUSTER.md`, the files in `k8s/README.md`, and the command and the settings in the generated references.
  Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after dan-petty/homelab admits the pods, run `kubectl -n devops create job --from=cronjob/roadmap-release-check release-check-manual`. Its log holds one JSON line with 8 checks for the last release, or `idle`.
- Pending a person: set `roadmap.release_check.max_error_lines` from a week of measured values, then mode `on`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
