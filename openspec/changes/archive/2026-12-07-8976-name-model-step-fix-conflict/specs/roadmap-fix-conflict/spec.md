## MODIFIED Requirements

### Requirement: The plan names what a confirmed round does
Without `--confirm`, the reason of the plan SHALL sort the conflicted paths with `is_rule_path`. It SHALL name a stop when `roadmap.fix_conflict.tier1_mode` is not `on` or `release_conflict` holds, name taking the default branch when every path passes `is_rule_path`, and name tier 1 rules plus the model conflict step when any path does not pass `is_rule_path`.

#### Scenario: The plan of a conflict that tier 1 does not settle
- **WHEN** the step runs without `--confirm` on a conflict of a source file with `tier1_mode` `on`
- **THEN** the reason does not start `Plan: stop` and names the model conflict step

#### Scenario: The plan of an archive conflict
- **WHEN** the step runs without `--confirm` on a conflict of an OpenSpec archive file (`openspec/changes/archive/x/tasks.md`) with `tier1_mode` `on`
- **THEN** the reason starts `Plan: take the default branch for these files`
