# Proposal: #10601

## Why
Only the Jobs that `launch()` creates write a run record (#4589). The Workflows that the Service submits for stage, implement, alternatives and intake leave no record, so a person and a dashboard cannot see their row, item, duration or end state.

## What Changes
`ClusterJobs.create_workflow` takes a `created` callback that gets the uid of the create response. The 5 submit sites pass `workflow_start_recorder`. `reconcile_runs` lists the Workflows of the row as well as its Jobs and writes the end time and the phase, or `gone`.

## Capabilities
New capability: `service-workflow-run-record`.

## Impact
New records under the keys of #4589. No key, index, TTL or route changes. The counts and the links come with #10602.

## Feasibility
`ClusterJob.uid` is already set for Workflows by `list_workflows`, and the fake API returns a uid for a created custom object.

## Existing Tool Considered
None. The change reuses the record writer of #4589.
