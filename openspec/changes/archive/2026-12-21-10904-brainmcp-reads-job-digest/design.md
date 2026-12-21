# Design

## Decisions

- Give `brainmcp` a read selector (`%R~`) on `roadmap:v1:brain-jobdigest*`, and no write selector. `MEMORY USAGE` is a read command, and `sweep` already holds the same read selector. The caps of a proposal must count each brain hash toward the total of 16 MiB, so the measure keeps the job digest.
- Guard the cause with a fast unit test that compares each key of `measure_hashes` with the selectors of the `brainmcp` line. A new kind of brain hash that the measure reads and the ACL does not admit then fails before merge. The recorded ACL scenario proves the same on a real server.

## Rejected alternatives

- Measure the job digest only for users that may read it. The total cap would then count less than the store holds, and the `jobdigest` series of `devops_cli_brain_hash_bytes` would be missing.
- Let a cycle send the gauges that it could read when one key fails. The pipeline fails as a whole, and a partial cycle would hide a wrong ACL.
- A test that the `mcp serve` process exports each metric that it records, as the issue proposed. The local run shows that the process exports its metrics; the cycle recorded none.
