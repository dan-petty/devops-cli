# Proposal: #11390

## Why
`roadmap.<job>.branch_runs` had no reader: `src/devops_cli/roadmap/branch_runs.py` planned Workflows that no row submitted (#5533, #7930). An experiment on the gain of more than one attempt (AW-J5, #8396) needs a job that reads the value. Refine is that job, because it pushes no branch.

## What Changes
- `roadmap.refine.branch_runs` above 1 makes that number of proposals in one unit. The container `agent` makes them at the same time, `read` checks each with code, and `judge` compares the proposals that passed and takes one.
- The default 1 keeps the prompts, the writes and the Workflow of a unit.
- `roadmap.stage.branch_runs` and `roadmap.implement.branch_runs` refuse a value above 1.
- `devops roadmap eval grades --by branch_runs` compares the values.
- `src/devops_cli/roadmap/branch_runs.py` goes, because it has no caller.
- The texts of the stage unit give the present rule of the alert `KubePodNotReady` (#11671).

## Capabilities

### Modified Capabilities
- `roadmap-branch-runs`: which job reads the setting.
- `roadmap-refine-phases`: the proposal runs, the comparison and the late run.
- `roadmap-refine-pods`: the slots of the lane and the proposal runs.
- `roadmap-job-grades`: the split by `branch_runs`.

## Impact
- `src/devops_cli/roadmap/refine/`, `src/devops_cli/roadmap/phases/parallel.py` (new), `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/config/settings.py`.
- No manifest changes its fields. A person sets the value 2 later (#8396).

## Feasibility
**Premise verdict:** holds, with another form of the Workflow.

The issue asks for one Workflow with two proposal runs and one judge step. Since #10265 the unit is one pod with five phases, so the runs are threads of the container `agent` and the judge step is the container `judge`. See D1.

## Existing Tool Considered
The Python standard library gives the threads and the context copies, and `withParam` of Argo Workflows gives parallel pods. D1 says why the change does not use the second one. pydantic-evals and the experiments of Langfuse compare models offline, and they do not choose a result in a unit.
