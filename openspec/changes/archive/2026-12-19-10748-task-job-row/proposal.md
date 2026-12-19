# Proposal: #10748

## Why
The Service has no row for the `task` job. An open item with the label `type/task` has no job that works it (#10722). This is step 1 of 3: the row and its due check, with no agent and no write.

## What Changes
- `ServiceRow.TASK`, a read-only token set for it, and the row `task` in the due table.
- A due check that takes one open `type/task` item that is `status/ready`, holds no `owner/*` claim and is not stopped.
- A submit helper and a Workflow factory for WorkflowTemplate `roadmap-task`, on the pattern of intake.
- The command `devops roadmap step task`, which ends with the result `planned` and makes no model call and no write.
- Settings `roadmap.task.mode` (default `off`), `token_budget` and `time_limit_minutes`.
- The budget of label sets of one primed counter rises from 2,000 to 2,500, because a 19th row makes 2,052.

## Capabilities
- `roadmap-task-row` (new).

## Impact
The Service poll, the settings and the telemetry document. The mode is `off`, so no Workflow is made until a person sets another mode.

## Feasibility
`Item.is_task` exists (#10722), and `claim_labels` and `has_person_cause` give the claim and stop tests. `intake_submit.py` and `cluster_job.py` give the submit pattern.

## Existing Tool Considered
Argo Workflows, already in use for the other rows. No new tool.
