# valkey-roadmap-acl Specification

## Purpose

Ensure the `sweep` ACL user in `valkey-roadmap` can read and write the roadmap state keys written by `roadmap-sweep` and `roadmap-metrics`.

## Requirements

### Requirement: Sweep user writes roadmap state keys
The `sweep` user in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` SHALL hold read and write access to `roadmap:v1:sched:*`, `roadmap:v1:release:*`, `roadmap:v1:item:*`, `roadmap:v1:items:*`, `roadmap:v1:run:*`, and `roadmap:v1:runs:*`, plus `+rename` after `-@dangerous`, without holding `~roadmap:v1:*`.

#### Scenario: Sweep writes all six state key kinds and renames open-items set
- **WHEN** `sweep` writes `sched`, `release`, `item`, `items` (with `RENAME`), `run`, and `runs` keys on `valkey-roadmap`
- **THEN** Valkey permits each command and the ACL contract test passes
