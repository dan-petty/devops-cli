# Tasks

## 1. Comment for each new warning object

Kind: behavior. Reads: `src/devops_cli/roadmap/incident.py`, `tests/roadmap/test_roadmap_incident.py`. Changes: the same files.

- [x] 1.1 Write the failing tests first in `tests/roadmap/test_roadmap_incident.py`: the allowlisted `job_name`, a comment for a new object with no repeat, no comment for a new episode, and one comment for each of two new objects.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_incident.py -k "job_name or new_warning or new_episode_of_a_known"`
- [x] 1.2 Add `job_name` to `ALLOWED_ALERT_LABELS`, give `IncidentSignal` the `object_labels`, and write the comment of each new object in `_publish_incident_signals`.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_incident.py`
