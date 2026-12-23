# Proposal: #11119

## Why
`roadmap-sweep` and `roadmap-metrics` mount `roadmap-service-home` at `/home/devops/.data`, placing clones at `roadmap/<owner>/<name>/clone` inside the claim. `review-data` mounts the same claim at `/home/devops` but scans `/home/devops/.data/roadmap/*/*/clone`, so it misses the sweep clones and fetches no osv-scanner database.

## What Changes
Update the clone glob in `k8s/devops/workflowtemplate-review-data.yaml` from `/home/devops/.data/roadmap/*/*/clone` to `/home/devops/roadmap/*/*/clone`, leaving the output directory `/home/devops/.data/review-data` unchanged for `cronjob-scan-run.yaml`. Add `tests/k8s/test_review_data_clone_path.py` to enforce the matching PVC path.

## Capabilities
- `review-data-refresh`: `review-data` scans the clones written by `roadmap-sweep`.

## Impact
`review-data` finds the live sweep clones and fetches matching osv-scanner databases. Scan Jobs continue mounting `/repo/.data/review-data` unchanged.

## Feasibility
Confirmed in `src/devops_cli/roadmap/run.py` (`ensure_checkout`), `k8s/devops/workflowtemplate-roadmap-sweep.yaml`, `k8s/devops/workflowtemplate-roadmap-metrics.yaml`, and `k8s/devops/workflowtemplate-review-data.yaml`.

## Existing Tool Considered
Uses the existing `review-data` WorkflowTemplate and `devops review fetch-databases`. No new tool is needed.
