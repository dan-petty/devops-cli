# Design

## Decisions
- The close lives in `incident.py` and runs after the signals of `run_incident_job`.
- A failed Prometheus read raises, so a broken read closes nothing.
- The `Watchdog` query guards the read.

## Rejected alternatives
- Close in the stage job only: it runs on Ready items only.
