# Design

## Decisions

- Resolve the queue and the snapshot state directory with `resolve_review_data_path`, for every command. A review keeps its other shared data the same way (#972), so one rule covers all of it.
- Change only the default state directory of the snapshot module. The Service passes `service_state_dir` itself, so `schedule.json`, its other state and its own listing snapshot stay there. With a relative data directory outside devops-cli's own repository, a local `devops serve` and `devops roadmap intake` then keep two snapshots, which costs each a full listing read. The pod sets an absolute data directory, so its paths do not change.
- Read the snapshots in `run_review` from their default places, which the writers use.

## Rejected alternatives

- Make `devops store sync` read both queue files: two files keep two writers and need a merge.
- Take `devops roadmap review` out of the data part of the rule: the rule is one state for config and data, and #9959 needs the config part.
