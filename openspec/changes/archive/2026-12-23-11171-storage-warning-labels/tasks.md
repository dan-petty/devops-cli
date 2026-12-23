# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for storage warning labels and multi-object commenting
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/roadmap/test_roadmap_incident.py -k "storage or two_claims or space_and_inode"`
- [x] 1.2 Add `persistentvolumeclaim` and `resource` to `ALLOWED_ALERT_LABELS` and keep `mountpoint` out
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/roadmap/test_roadmap_incident.py`

## 2. Documents

- [x] 2.1 Update the `incident-warning-objects` spec with the storage warning label requirement
  - Verification: `$ uv run devops openspec archive 11171-storage-warning-labels`
