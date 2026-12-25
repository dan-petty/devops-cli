# Proposal: #11437

## Why

A roadmap sweep uses most of its Python time to read the keys of the job records (#11437). The key type of `JobRecord` was a union of 18 enums. For each key, Pydantic called one enum after the other, and each enum that does not hold the key raises. An issue holds about 45 keys, and dan-petty/devops-cli has 5,000 issues.

A job pays this cost when it reads the listing snapshot, and again at each call of `GitHubRoadmapStore.items()`. In the sweep of 2026-12-25 01:11 UTC, 46 of 180 CPU-seconds were in these enum calls. The sweep ended at its deadline of 600 seconds, and the rows after that point did not run.

## What Changes

- The key type of `JobRecord` is a tagged union. A table from each key to its enum selects the enum with one lookup, for the validation and for the serialization.
- The list of the enums is in one place. The set of the known keys comes from the same table.

## Capabilities

### Modified Capabilities

- `roadmap-intake-listing`: the cost to read one key of a job record.

## Impact

- Source: `src/devops_cli/roadmap/stores/store.py`.
- CPU time, measured with the records of 121 real issues, copied to 5,000 issues:

| Operation | Before | After |
| --- | --- | --- |
| Read of the snapshot | 14.4 s | 0.5 s |
| One call of `items()` | 3.4 s | 0.4 s |

- Each key reads to the same enum member as before, and the JSON of a record does not change. The schema key of the snapshot stays.
- No setting, command, metric, prompt or manifest changes.
- After the release, the CPU time of a sweep of dan-petty/devops-cli goes on #11437. A usual sweep used 85 to 140 CPU-seconds before.

## Feasibility

**Premise verdict:** holds

- `test_a_read_of_a_full_record_calls_no_enum_that_does_not_hold_the_key` fails on the base.

## Existing Tool Considered

Pydantic has the tool: a union with a callable `Discriminator` and a `Tag` for each member. The change adds no dependency and no parser. Internal code deleted: the second list of the 18 enums.
