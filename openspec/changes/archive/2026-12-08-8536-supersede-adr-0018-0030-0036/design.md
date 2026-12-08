# Design

## Decisions
1. **ADR numbering**: Assign the next free number on `origin/main` (`0061`) to `docs/adr/0061-agent-containers-hold-no-github-credential.md`, keeping the exact owner-approved body under the 1,000-word budget and computing its `body-hash` via `tests/invariants/test_adr_records.py`.
2. **Immutable superseded bodies**: Set `status: superseded`, `superseded-by: ["0061"]`, and add the Status History supersession line on ADRs 0018, 0030, and 0036 while keeping their existing body hashes untouched.
3. **Clean retirement of `roadmap.run_output`**: Remove the dead module, its unit test, its duration entry, and retire `openspec/specs/roadmap-run-output/spec.md` using `retire_capabilities: true` in `.openspec.yaml`, while retaining `PLANNER_TEMPLATE` and its isolation manifests/tests for `#5243`.

## Rejected alternatives
- **Editing ADR 0018, ADR 0030, or ADR 0036 in place**: Rejected by `docs/adr/README.md` (`body-hash` immutability) and ADR supersession rules.
- **Deleting the planner run Job manifests now**: Rejected because `#5243` reuses those isolation controls for the review scan Job.
