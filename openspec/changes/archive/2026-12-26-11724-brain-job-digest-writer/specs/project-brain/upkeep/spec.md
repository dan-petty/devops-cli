## MODIFIED Requirements

### Requirement: Daily task sequence and bounds
The `daily` task SHALL run `repair`, `proposals`, `consolidate`, and `evaluate` in order without calling `due_jobs`, starting in `RowMode` `plan` and enforcing the hard `0.10` USD ceiling. `repair` SHALL run in full in `plan` mode. After the steps of all scopes, the command SHALL run the task `review` once (#11723). The `proposals` step SHALL run after `repair` and before `consolidate` and `evaluate`.

#### Scenario: Daily run obeys plan mode and ceiling
- **WHEN** `daily` runs with default settings or when spend reaches `0.10` USD
- **THEN** `plan` writes only derived data (the index and the job digests), planned proposal fields and run records, and reaching the USD ceiling stops before exceeding it with `result=partial`

#### Scenario: The recorded step order
- **WHEN** a test passes a recorder for each of the `repair`, `proposals`, `consolidate` and `evaluate` steps to `brain_upkeep.run_daily` with mode `on` in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** the recorded order is `repair`, `proposals`, `consolidate`, `evaluate`
