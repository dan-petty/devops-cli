# Design

## Decisions
The seam is the `created` callback of `create_workflow`, as `create` has it, so a dry run writes no record. A Workflow end has no termination message, so its record holds no counts until #10602. The deadline comes from `spec.activeDeadlineSeconds`; a Workflow with none writes no `deadline_seconds`.

## Rejected alternatives
Read the uid in each submit site: rejected, `create_workflow` returns only the name and 5 sites would repeat the read.
