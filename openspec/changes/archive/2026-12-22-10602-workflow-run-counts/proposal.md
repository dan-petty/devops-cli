# Proposal: #10602

## Why
Run records for finished Argo Workflows stored `ended_at` and `state` but skipped model-call counts, because `_listed_workflow` ignored `status.outputs.parameters`, `run_record._end_fields` returned early for Workflows, and the four Service WorkflowTemplates did not declare a `counts` output parameter.

## What Changes
- Extract `counts_json` from Argo Workflow `status.outputs.parameters` (`name: "counts"`) in `src/devops_cli/k8s/cluster_job_api.py`.
- Validate and record `RunCounts` from `job.counts_json` in `src/devops_cli/roadmap/run_record.py` (logging a warning on invalid output while still writing `ended_at` and `state`).
- Declare the `counts` output parameter (`valueFrom.path: /tmp/counts.json`, `default: ""`) on `stage`, `implement` (`publish`), `alternatives`, and `intake` (`intake-scoped`, `intake-batch`) WorkflowTemplates. All four already set `service.instance.id={{workflow.name}}`.
- Add unit tests in `tests/roadmap/test_run_record.py`.

## Capabilities
- `service-workflow-run-record`: Workflow run records capture `RunCounts` from Argo output parameters.

## Impact
- Run records for finished Service Workflows now expose `requests`, `input_tokens`, `output_tokens`, `tool_calls`, `stop_reason`, and `limit`.

## Feasibility
Confirmed against HEAD: all four WorkflowTemplates already set `OTEL_RESOURCE_ATTRIBUTES=service.instance.id={{workflow.name}}`, and `RunCounts` already exists in `src/devops_cli/roadmap/phases/run_counts.py`.

## Existing Tool Considered
Argo Workflows `outputs.parameters` (in-use).
