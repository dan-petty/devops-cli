# Proposal: #11118

## Why
The sweep and metrics Workflows read all issues again in each run, and many runs end at their 600 s limit (#11118). #10978 moved both jobs from the Service to pods. The move lost the listing snapshot of each job and the label-time record of the metrics job.

## What Changes
- `devops roadmap sweep` and `devops roadmap metrics` give their store a `lane_listing`, in the files `listing-sweep` and `listing-metrics` of the roadmap state directory.
- `IncrementalListing` reads the open issues before the changed issues. An open issue of the snapshot that is in neither read left the repository, and goes out before anything uses or saves the listing.
- `devops roadmap metrics` gives `_run_metrics_adapter` the state directory of the repository. So the row keeps `item-label-times.json` again and reads the label events of at most 20 items a run.
- The directory check of a repository accepts a name that starts with a dot, such as `owner/.github`, as `service.repos` does. The metrics job needs the directory.

## Capabilities
- Modified: `roadmap-intake-listing`, `roadmap-explain`, `project-brain/shared-cache`.

## Impact
The two jobs send fewer GitHub requests. Each incremental read, also that of `devops roadmap intake` and of the commands that open the store of intake, sends one more request for each 100 open issues. No manifest, time limit or request budget changes. The volume holds one more file for each repository, about 40 MB for this repository.

## Feasibility
- Both WorkflowTemplates mount the claim `roadmap-service-home` at `/home/devops/.data`, and `DEVOPS_CLI_DATA_DIR` names that path.
- The store sends no request when it opens. Its first listing read runs in a step, under the sweep lock.
- With 11,200 issues and a file of 41 MB, the full read uses 270 MiB at most and the incremental read 303 MiB. The limit of the metrics pod is 1 GiB.
- On 2026-12-23, GitHub gave the next page of both listings with a cursor `after`. A cursor of a closed issue, sent with `state=open`, gave the open issues after its creation time. So the cursor is a time and an id, not an offset.

## Existing Tool Considered
The change uses `IncrementalListing`, `lane_listing`, `service_state_dir`, `item_label_times_path` and `is_repository_name`, which exist. It adds no cache and no dependency.
