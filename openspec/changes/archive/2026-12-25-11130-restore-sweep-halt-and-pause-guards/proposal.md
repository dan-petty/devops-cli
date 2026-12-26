# Proposal: #11130

## Why

#10978 moved the rows of the roadmap Service to the Workflows `roadmap-sweep` and `roadmap-metrics`, and three stop guards had no caller after it:

- **The identity halt.** No code wrote the halt of a refused identity, and no run read it. The next sweep sent requests with the refused identity 5 minutes later.
- **The maintenance pause.** A sweep read the pause one time, at its start. A sweep that already ran could create units after the pause started. The pause also stopped the full sweep, so no run read the end of a unit during a pause. The design of #7454 rejected that effect.
- **The lost lock.** A sweep that lost its Valkey lock went on, and a second sweep could start on the same clone.

## What Changes

- A sweep or a metrics run that gets a refused identity writes the halt of the installation to `valkey-roadmap` and one error line, and ends.
- Each run reads the halt before the rows of a repository. With a halt, it sends no GitHub request for the repository, writes one warning and ends with status 0.
- A sweep with `--skip-if-paused` runs its rows during the maintenance pause and creates no Job and no Workflow. The rows read the pause before each create. The metrics Workflow runs during the pause, because it creates no unit.
- The review launcher creates nothing during the pause, and no longer logs a failed round for it.
- Before each row, the sweep checks that it owns its lock. When it does not, it ends the work on the repository with status 1.
- `RoadmapSweepStalled` no longer reads the time of a paused run, because a sweep during the pause sends its success time.

## Capabilities

### Modified Capabilities

- `roadmap-sweep`: the halt, the pause and the lost lock in a run of the sweep and of the metrics.
- `roadmap-service-limits`: which runs a refused identity stops, and what starts them again.
- `roadmap-maintenance-pause`: what a scheduled sweep does during the pause.
- `roadmap-service-alerts`: `RoadmapSweepStalled` during the pause.
- `metric-instruments`: the run that sends the time of a pause.

## Impact

- Source: `src/devops_cli/roadmap/sweep.py`, `src/devops_cli/roadmap/shared_state.py`, `src/devops_cli/roadmap/review_row.py`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/commands/roadmap_shared.py` and the texts.
- Manifests: `workflowtemplate-roadmap-metrics.yaml` has no `--skip-if-paused`, and the rule `RoadmapSweepStalled` has one condition less. The ACL user `sweep` already writes `roadmap:v1:halt:*`, so no secret changes.
- No setting and no metric changes.
- After the release, a halt needs one command to end: `devops roadmap halt --clear --confirm`. No restart of the Service is necessary.

## Feasibility

**Premise verdict:** holds

- On the base, 10 cases of `tests/commands/test_roadmap_sweep_guards.py` fail: the halt, the paused rows and the lost lock.

## Existing Tool Considered

The guards exist in the project: `SharedState`, `service_poll_context` and the `owned` command of the valkey-py lock. The change calls them and adds no dependency. Cost to build: about 40,000 tokens.
