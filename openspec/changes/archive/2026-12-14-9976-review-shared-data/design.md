# Design

## Decisions

- Resolve the queue and the snapshot state directory with `resolve_review_data_path`, for every command. A review keeps its other shared data the same way (#972), so one rule covers all of it.
- Change only the default state directory of the snapshot module. The Service keeps `schedule.json` and its other state in `service_state_dir`, which no review reads.
- Read the snapshots in `run_review` from their default places, which the writers use.

## Rejected alternatives

- Make `devops store sync` read both queue files: two files keep two writers and need a merge.
- Take `devops roadmap review` out of the data part of the rule: the rule is one state for config and data, and #9959 needs the config part.
