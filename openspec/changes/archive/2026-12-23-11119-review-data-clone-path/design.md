# Design

## Decisions
Fix only the clone scan glob to `/home/devops/roadmap/*/*/clone`. Keep the PVC mount at `/home/devops` so `DEVOPS_CLI_DATA_DIR` and `/home/devops/.data/review-data` stay aligned with `cronjob-scan-run.yaml`.

## Rejected alternatives
Changing the PVC mount path of `review-data` to `/home/devops/.data` would break its output directory path `/home/devops/.data/review-data` unless `cronjob-scan-run.yaml` and existing cache data were moved too.
